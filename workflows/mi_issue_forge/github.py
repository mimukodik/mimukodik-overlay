"""GitHub client for mi-issue-forge stage 2 (BER-980): reads of a pull request, and one merge call.

It runs on the shared transport of ``clients.py`` (``UrllibTransport`` honours ``HTTPS_PROXY`` and
``SSL_CERT_FILE``). The ``Authorization`` header carries the literal placeholder
``GITHUB_TOKEN_PLACEHOLDER``; the iron proxy swaps it for the token on the wire, so no secret is ever
in this process (like the Linear and Porta placeholders). Neither headers nor request or answer
bodies are logged; the only log line is ``mi_issue_forge_github_call`` with the method, a path kind
and the status.

The client reads the pull request, its files, the GitHub Actions workflow runs of the head commit,
the repository, the token's own login and, for the code-changes check at E1 (D-71), a branch's commit, a comparison
of two commits and a file at a ref. It never reads the combined status endpoint, which is
always ``pending`` with 0 entries in these repos (LIVE-17), nor the check runs endpoint: a
fine-grained personal access token has no Checks permission (403, ``checks=read``), and every check
run in these repositories comes from GitHub Actions, so the decision is made from workflow runs
(they need Actions: Read-only). A check written by another GitHub App is not seen; the later
GitHub App token (D-23) can switch back to check runs.

``merge_pull`` and ``update_branch`` are the only calls that write. Each is reached from one place in the program
(``execute.py``, behind ``if cfg.auto_merge``), and a test checks that. The transport does not return
the ``Link`` header, so lists are paged with ``per_page`` and ``page``.

DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest): the program has its own merge queue. GitHub's merge queue
is not available on the Free plan for private repositories (BER-988), so before a real merge the program updates a
branch that is behind its base (``update_branch``), lets CI run on the new head and merges only a head it can vouch
for. ``commit_parents``, ``on_branch`` and the three-dot ``compare`` are the reads that vouching needs.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from mi_issue_forge.clients import Transport
from mi_issue_forge.config import Config

API_VERSION = "2022-11-28"
USER_AGENT = "mi-issue-forge"
PER_PAGE = 100
FILES_MAX_PAGES = 30  # GitHub lists at most 3000 files of a pull request
# DECISION (BER-980 E19 redesign, user 2026-10-20): D-54 reads the conversation of a pull request every round, so the
# read is bounded: at most 10 pages (1000 entries) of each of the three lists. More is an error, not a partial list.
CONVERSATION_MAX_PAGES = 10
COMPARE_FILES_CAP = 300  # GitHub lists at most 300 files of a comparison
WORKFLOW_RUNS_MAX_PAGES = 10  # 1000 runs, also GitHub's own cap for a head_sha search; the most seen is 9 (mi-bolt#423)

_REPO_RE = re.compile(r"[A-Za-z0-9._-]+")
_SHA_RE = re.compile(r"[0-9a-fA-F]{7,64}")
_MERGE_METHODS = ("merge", "squash", "rebase")


def safe_repo_name(name: str) -> bool:
    """BER-985 D-91 (task #121): a repository name is only letters, digits, ``.``, ``_`` and ``-``, and not ``.`` or
    ``..``. A full match: a ``$`` anchor would let a final line break through."""
    return _REPO_RE.fullmatch(name) is not None and name not in (".", "..")


def safe_repo_path(path: str) -> bool:
    """BER-985 D-91 (task #121): a path inside a repository, as the contents endpoint takes it. Refused: an empty path,
    a leading ``/``, a ``\\`` or ``%`` anywhere, a character that is not printable (control, format, bidi and line
    separators; a plain space stays), and any segment that is empty, ``.`` or ``..`` (so ``a//b`` and a trailing ``/``
    too). A leading ``.`` in a name (``.github``) is a normal file name and passes."""
    if not path or path.startswith("/") or "\\" in path or "%" in path:
        return False
    if not all(ch.isprintable() for ch in path):
        return False
    return all(segment not in ("", ".", "..") for segment in path.split("/"))


class GitHubError(RuntimeError):
    """A GitHub answer that is not a success. ``message`` is GitHub's own, cut to 200 characters."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"github status {status}: {message}")
        self.status = status
        self.message = message


class GitHubNotFound(GitHubError):
    """404: no such pull request or repository, or the token cannot see it."""

    def __init__(self, message: str = "not found") -> None:
        super().__init__(404, message)


@dataclass(frozen=True)
class PullRequest:
    repo: str
    number: int
    state: str  # "open" | "closed"
    draft: bool
    merged: bool
    mergeable: bool | None  # None while GitHub has not computed it
    mergeable_state: str
    head_sha: str
    head_ref: str
    base_ref: str
    body: str
    additions: int
    deletions: int
    changed_files: int
    merge_commit_sha: str | None
    merged_by: str | None
    html_url: str


@dataclass(frozen=True)
class PrFile:
    filename: str
    previous_filename: str | None
    additions: int
    deletions: int
    # BER-980 D-49: the file's diff as GitHub sends it, None when GitHub sends none (a large or binary file) or
    # when the caller did not read it. ``parse_file`` fills it in from the ``patch`` key of the files answer.
    patch: str | None = None


@dataclass(frozen=True)
class GhComment:
    """BER-980 D-54: one comment of a pull request's conversation: an issue comment, a review comment or a review body.
    ``author`` is the login, None for a deleted user."""

    author: str | None
    created_at: str  # ISO-8601 UTC, as GitHub sends it
    body: str
    html_url: str


@dataclass(frozen=True)
class WorkflowRun:
    run_id: int  # "id"; a re-run keeps it
    workflow_id: int | None  # None when absent (synthetic test entries)
    name: str  # the workflow's name, shown in reasons
    path: str  # ".github/workflows/ci.yml"; second de-duplication key
    event: str  # pull_request | pull_request_target | push | ...; informational, not a key
    status: str  # requested | queued | pending | waiting | in_progress | completed
    conclusion: str | None  # None until completed
    run_number: int
    run_attempt: int
    started_at: str  # "run_started_at" (the latest attempt), else "created_at", else ""; ISO-8601 UTC


@dataclass(frozen=True)
class Repo:
    name: str
    default_branch: str
    archived: bool


@dataclass(frozen=True)
class CompareFile:
    filename: str
    previous_filename: str | None
    status: str  # added | removed | modified | renamed | ...
    # BER-985 D-90: the blob SHA GitHub computes from the file's bytes at the head of the comparison; None when GitHub
    # sends none (a removed file may carry the old one) or the entry is synthetic
    sha: str | None = None


@dataclass(frozen=True)
class Compare:
    """BER-985 D-71: the files that differ between two commits. ``truncated``: GitHub lists at most 300 files, so a
    file the list does not hold may still have changed. BER-985 D-90 adds what the update check reads: ``merge_base``
    (the commit GitHub's three-dot compare starts from) and the two counts, None when GitHub does not send them."""

    status: str
    files: tuple[CompareFile, ...]
    truncated: bool
    merge_base: str | None = None
    ahead_by: int | None = None
    behind_by: int | None = None


@dataclass(frozen=True)
class FileText:
    """BER-985 D-71: one file of a repository at a ref. ``text`` is None when the file is gone (no such path, or a
    directory, a link, a submodule) or too large for the contents answer (over 1 MB)."""

    text: str | None
    gone: bool = False
    too_large: bool = False


@dataclass(frozen=True)
class MergeResult:
    status: int
    merged: bool
    sha: str | None
    message: str


@dataclass(frozen=True)
class UpdateResult:
    """BER-985 D-90: GitHub's answer to ``update-branch``. ``accepted`` is only the documented 202; any other status
    (403, 404, 422, ...) is ``accepted=False`` with GitHub's own message."""

    status: int
    accepted: bool
    message: str


def _text(value: Any, default: str = "") -> str:
    return value if isinstance(value, str) else default


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _login(user: Any) -> str | None:
    login = user.get("login") if isinstance(user, dict) else None
    return login if isinstance(login, str) and login else None


def _message(body: Any) -> str:
    """GitHub's ``message`` field, or the cut start of a non-JSON answer; never a header or URL."""
    if isinstance(body, dict):
        message = body.get("message")
        return message[:200] if isinstance(message, str) else "no message"
    return body[:200] if isinstance(body, str) and body else "no message"


def parse_pull(repo: str, body: Any) -> PullRequest:
    if not isinstance(body, dict):
        raise GitHubError(200, "unexpected pull request answer")
    head = body.get("head") if isinstance(body.get("head"), dict) else {}
    base = body.get("base") if isinstance(body.get("base"), dict) else {}
    mergeable = body.get("mergeable")
    number = body.get("number")
    if not isinstance(number, int) or not isinstance(head.get("sha"), str):
        raise GitHubError(200, "unexpected pull request answer")
    return PullRequest(
        repo=repo,
        number=number,
        state=_text(body.get("state")),
        draft=body.get("draft") is True,
        merged=body.get("merged") is True,
        mergeable=mergeable if isinstance(mergeable, bool) else None,
        mergeable_state=_text(body.get("mergeable_state")),
        head_sha=head["sha"],
        head_ref=_text(head.get("ref")),
        base_ref=_text(base.get("ref")),
        body=_text(body.get("body")),
        additions=_int(body.get("additions")),
        deletions=_int(body.get("deletions")),
        changed_files=_int(body.get("changed_files")),
        merge_commit_sha=body.get("merge_commit_sha") if isinstance(body.get("merge_commit_sha"), str) else None,
        merged_by=_login(body.get("merged_by")),
        html_url=_text(body.get("html_url")),
    )


def parse_file(item: Any) -> PrFile:
    if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
        raise GitHubError(200, "unexpected file entry")
    previous = item.get("previous_filename")
    # DECISION (BER-980 E19 redesign, user 2026-10-20): the Risk basis quote is checked against the diff (D-49), so the
    # file's patch is kept. GitHub sends none for a large or binary file; that stays None, not an empty string.
    patch = item.get("patch")
    return PrFile(
        filename=item["filename"],
        previous_filename=previous if isinstance(previous, str) else None,
        additions=_int(item.get("additions")),
        deletions=_int(item.get("deletions")),
        patch=patch if isinstance(patch, str) else None,
    )


def parse_workflow_run(item: Any) -> WorkflowRun:
    if not isinstance(item, dict):
        raise GitHubError(200, "unexpected workflow run entry")
    conclusion = item.get("conclusion")
    workflow_id = item.get("workflow_id")
    return WorkflowRun(
        run_id=_int(item.get("id")),
        workflow_id=workflow_id if isinstance(workflow_id, int) and not isinstance(workflow_id, bool) else None,
        name=_text(item.get("name")),
        path=_text(item.get("path")),
        event=_text(item.get("event")),
        status=_text(item.get("status")),
        conclusion=conclusion if isinstance(conclusion, str) else None,
        run_number=_int(item.get("run_number")),
        run_attempt=_int(item.get("run_attempt")),
        started_at=_text(item.get("run_started_at")) or _text(item.get("created_at")),
    )


class GitHubClient:
    """Typed GitHub calls through the shared transport. Reads raise ``GitHubError``; the two writes do not."""

    def __init__(
        self,
        transport: Transport,
        cfg: Config,
        log: Callable[..., None] | None = None,
    ) -> None:
        self.transport = transport
        self.cfg = cfg
        self.log = log  # ``ctx.log``-shaped; set by the stage-2 pass, None in tests that do not need it
        self._repos: dict[str, Repo] = {}  # cached for the round (one client per round)

    # --- plumbing --------------------------------------------------------------------------

    def headers(self, *, with_body: bool = False) -> dict[str, str]:
        headers = {
            "Authorization": "Bearer " + self.cfg.github_token_placeholder,
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }
        if with_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _repo_url(self, repo: str, tail: str = "") -> str:
        if not safe_repo_name(repo):
            raise ValueError(f"not a repository name: {repo!r}")
        base = self.cfg.github_api_url.rstrip("/")
        return f"{base}/repos/{self.cfg.github_owner}/{repo}{tail}"

    def _logged(self, method: str, kind: str, status: int) -> None:
        if self.log is not None:
            self.log("mi_issue_forge_github_call", method=method, path_kind=kind, status=status)

    async def _get(self, kind: str, url: str) -> Any:
        status, body = await self.transport.request(
            "GET", url, self.headers(), None, self.cfg.http_timeout_seconds
        )
        self._logged("GET", kind, status)
        if status == 404:
            raise GitHubNotFound(_message(body))
        if status != 200:
            raise GitHubError(status, _message(body))
        return body

    # --- reads -----------------------------------------------------------------------------

    async def pull(self, repo: str, number: int) -> PullRequest:
        """The pull request. ``mergeable`` stays ``None`` when GitHub has not computed it yet."""
        body = await self._get("pull", self._repo_url(repo, f"/pulls/{int(number)}"))
        return parse_pull(repo, body)

    async def pull_files(self, repo: str, number: int) -> list[PrFile]:
        """All files of the pull request, ``per_page=100`` until a short page (GitHub caps the list at 3000).

        A full last page is not an error: the size check reads ``PullRequest.changed_files``.
        """
        files: list[PrFile] = []
        for page in range(1, FILES_MAX_PAGES + 1):
            url = self._repo_url(repo, f"/pulls/{int(number)}/files") + f"?per_page={PER_PAGE}&page={page}"
            body = await self._get("pull_files", url)
            if not isinstance(body, list):
                raise GitHubError(200, "unexpected files answer")
            files.extend(parse_file(item) for item in body)
            if len(body) < PER_PAGE:
                break
        return files

    # DECISION (BER-980 option A, user 2026-10-20): the CI signal is the GitHub Actions workflow runs, not
    # the check runs. A fine-grained PAT has no Checks permission (the check runs endpoint answers 403,
    # ``x-accepted-github-permissions: checks=read``); ``/actions/runs`` needs Actions: Read-only. Every
    # check run in our repositories comes from the github-actions app, so the runs carry the same signal.
    # Known limitation: a check written by another GitHub App is not seen (none exist today); the later
    # GitHub App token (D-23) can switch back.
    async def workflow_runs(self, repo: str, sha: str) -> list[WorkflowRun]:
        """The GitHub Actions workflow runs of a commit (every event, every workflow).

        Paged until ``total_count`` is reached or a page is empty. A re-run attempt is not a second
        entry: the list shows the latest attempt of each run id. More than ``WORKFLOW_RUNS_MAX_PAGES``
        pages raise ``GitHubError``: the list would be incomplete, and a gate must not decide on an
        incomplete list. The client returns every run; keeping the newest run of each workflow is the
        gate's job (``merge_gate.newest_per_workflow``).
        """
        if not _SHA_RE.fullmatch(sha):
            raise ValueError(f"not a commit sha: {sha!r}")
        runs: list[WorkflowRun] = []
        for page in range(1, WORKFLOW_RUNS_MAX_PAGES + 1):
            url = self._repo_url(repo, "/actions/runs") + f"?head_sha={sha}&per_page={PER_PAGE}&page={page}"
            body = await self._get("workflow_runs", url)
            items = body.get("workflow_runs") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise GitHubError(200, "unexpected workflow runs answer")
            runs.extend(parse_workflow_run(item) for item in items)
            total = body.get("total_count")
            if not items or (isinstance(total, int) and len(runs) >= total):
                return runs
        raise GitHubError(200, f"more than {WORKFLOW_RUNS_MAX_PAGES} pages of workflow runs")

    async def repo(self, name: str) -> Repo:
        """``default_branch`` and ``archived``; cached for the life of this client (one round)."""
        cached = self._repos.get(name)
        if cached is not None:
            return cached
        body = await self._get("repo", self._repo_url(name))
        if not isinstance(body, dict) or not isinstance(body.get("default_branch"), str):
            raise GitHubError(200, "unexpected repository answer")
        found = Repo(name=name, default_branch=body["default_branch"], archived=body.get("archived") is True)
        self._repos[name] = found
        return found

    # DECISION (BER-985 D-71, owner 2026-10-21 "Változáslista + idézetkeresés"): the reads of the code-changes check at
    # E1. All three are reads; a failure is an error the caller lives with (the check is optional).
    async def branch_head(self, repo: str, branch: str) -> str:
        """The commit a branch points at (``GET .../commits/{branch}``)."""
        body = await self._get("branch_head", self._repo_url(repo, "/commits/" + quote(branch, safe="/")))
        sha = body.get("sha") if isinstance(body, dict) else None
        if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
            raise GitHubError(200, "unexpected commit answer")
        return sha

    async def compare(self, repo: str, base: str, head: str) -> Compare:
        """The files that differ between two commits (``GET .../compare/{base}...{head}``), one call."""
        for sha in (base, head):
            if not _SHA_RE.fullmatch(sha):
                raise ValueError(f"not a commit sha: {sha!r}")
        body = await self._get("compare", self._repo_url(repo, f"/compare/{base}...{head}"))
        items = body.get("files") if isinstance(body, dict) else None
        if not isinstance(body, dict) or not isinstance(items, list) or not isinstance(body.get("status"), str):
            raise GitHubError(200, "unexpected compare answer")
        files = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
                raise GitHubError(200, "unexpected compare file entry")
            previous = item.get("previous_filename")
            blob = item.get("sha")
            files.append(
                CompareFile(
                    item["filename"],
                    previous if isinstance(previous, str) else None,
                    _text(item.get("status")),
                    blob if isinstance(blob, str) and blob else None,
                )
            )
        base = body.get("merge_base_commit")
        merge_base = base.get("sha") if isinstance(base, dict) and isinstance(base.get("sha"), str) else None
        return Compare(
            body["status"],
            tuple(files),
            len(files) >= COMPARE_FILES_CAP,
            merge_base,
            _count(body.get("ahead_by")),
            _count(body.get("behind_by")),
        )

    # DECISION (BER-985, owner 2026-10-21 18:29 Budapest, D-90): measured only, before AUTO_MERGE. How far behind its base
    # a pull request is goes into the shadow verdict; what to do about it (a merge queue, a branch update) is decided
    # later (18:33 override: the final solution is a later unit). The read is one call, and a caller lives without it.
    async def compare_behind(self, repo: str, base: str, head_sha: str) -> int:
        """How many commits ``base`` has that ``head_sha`` lacks: ``behind_by`` of ``GET .../compare/{base}...{head}``.
        ``per_page=1`` keeps the commit list short; ``behind_by`` does not depend on it."""
        if not _SHA_RE.fullmatch(head_sha):
            raise ValueError(f"not a commit sha: {head_sha!r}")
        url = self._repo_url(repo, f"/compare/{quote(base, safe='/')}...{head_sha}") + "?per_page=1"
        body = await self._get("compare", url)
        behind = body.get("behind_by") if isinstance(body, dict) else None
        if not isinstance(behind, int) or isinstance(behind, bool) or behind < 0:
            raise GitHubError(200, "unexpected compare answer")
        return behind

    # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest): the two reads of the update check (``merge_gate.vouch_update``).
    # Both are plain GETs; a failure is a read failure the caller treats like any other (never "cannot vouch").
    async def commit_parents(self, repo: str, sha: str) -> tuple[str, ...]:
        """The parent commits of a commit (``GET .../git/commits/{sha}``), in GitHub's order (first parent first)."""
        if not _SHA_RE.fullmatch(sha):
            raise ValueError(f"not a commit sha: {sha!r}")
        body = await self._get("commit_parents", self._repo_url(repo, f"/git/commits/{sha}"))
        parents = body.get("parents") if isinstance(body, dict) else None
        if not isinstance(parents, list):
            raise GitHubError(200, "unexpected commit answer")
        found = []
        for item in parents:
            parent = item.get("sha") if isinstance(item, dict) else None
            if not isinstance(parent, str) or not _SHA_RE.fullmatch(parent):
                raise GitHubError(200, "unexpected commit answer")
            found.append(parent)
        return tuple(found)

    async def on_branch(self, repo: str, sha: str, branch: str) -> bool:
        """True when the commit is in the history of the branch: ``behind_by`` of ``GET .../compare/{sha}...{branch}`` is
        0 (the commit has nothing the branch lacks). ``per_page=1`` keeps the commit list short."""
        if not _SHA_RE.fullmatch(sha):
            raise ValueError(f"not a commit sha: {sha!r}")
        url = self._repo_url(repo, f"/compare/{sha}...{quote(branch, safe='/')}") + "?per_page=1"
        body = await self._get("compare", url)
        behind = body.get("behind_by") if isinstance(body, dict) else None
        if not isinstance(behind, int) or isinstance(behind, bool) or behind < 0:
            raise GitHubError(200, "unexpected compare answer")
        return behind == 0

    async def file_text(self, repo: str, path: str, ref: str) -> FileText:
        """A file at a ref (``GET .../contents/{path}?ref=``, the JSON form). No such path, a directory, a link or a
        submodule is ``gone``; a file over 1 MB (``encoding`` "none") is ``too_large``. Never reads a header."""
        # DECISION (BER-985 D-91, task #121): defence in depth. The code-changes check already refuses such a path; the
        # client refuses it again, because ``quote(path, safe="/")`` keeps ``..`` segments and the URL would leave the
        # repository's contents.
        if not safe_repo_path(path):
            raise ValueError(f"not a repository path: {path!r}")
        url = self._repo_url(repo, "/contents/" + quote(path, safe="/")) + "?ref=" + quote(ref, safe="")
        try:
            body = await self._get("file_text", url)
        except GitHubNotFound:
            return FileText(None, gone=True)
        if not isinstance(body, dict) or body.get("type") != "file":
            return FileText(None, gone=True)
        if body.get("encoding") == "none":
            return FileText(None, too_large=True)
        content = body.get("content")
        if body.get("encoding") != "base64" or not isinstance(content, str):
            raise GitHubError(200, "unexpected contents answer")
        try:
            return FileText(base64.b64decode(content).decode("utf-8", errors="replace"))
        except binascii.Error as exc:
            raise GitHubError(200, "the file content is not base64") from exc

    # DECISION (BER-980 E19 redesign, user 2026-10-20): two Pixis on one pull request (D-54). The program reads what
    # people wrote on the pull request to see an @-mention of Pixi. Three GET lists, each paged to a short page.
    async def pr_conversation(self, repo: str, number: int) -> list[GhComment]:
        """Everything written on the pull request: the issue comments, the review comments and the review bodies,
        in this order (each list as GitHub sends it, oldest first). Each list is paged with ``per_page=100`` until a
        short page. A list longer than ``CONVERSATION_MAX_PAGES`` pages raises ``GitHubError``: a half-read
        conversation could miss the mention, and the caller reads this as optional (it logs and goes on).
        An entry with no ``body`` (an approving review with no text) comes back with an empty body; a deleted user is
        ``author=None``. Reads only: three GETs under ``/repos/<owner>/<repo>``."""
        number = int(number)
        found: list[GhComment] = []
        for tail in ("/issues/{n}/comments", "/pulls/{n}/comments", "/pulls/{n}/reviews"):
            for page in range(1, CONVERSATION_MAX_PAGES + 1):
                url = self._repo_url(repo, tail.format(n=number)) + f"?per_page={PER_PAGE}&page={page}"
                body = await self._get("pr_conversation", url)
                if not isinstance(body, list):
                    raise GitHubError(200, "unexpected conversation answer")
                for item in body:
                    if not isinstance(item, dict):
                        raise GitHubError(200, "unexpected conversation entry")
                    found.append(
                        GhComment(
                            author=_login(item.get("user")),
                            created_at=_text(item.get("created_at")) or _text(item.get("submitted_at")),
                            body=_text(item.get("body")),
                            html_url=_text(item.get("html_url")),
                        )
                    )
                if len(body) < PER_PAGE:
                    break
            else:
                raise GitHubError(200, f"more than {CONVERSATION_MAX_PAGES} pages of conversation")
        return found

    async def viewer_login(self) -> str:
        """The login the token acts as (``GET /user``); only the idempotent real-mode E7 asks."""
        base = self.cfg.github_api_url.rstrip("/")
        body = await self._get("user", f"{base}/user")
        login = _login(body)
        if login is None:
            raise GitHubError(200, "no login in answer")
        return login

    # --- the writes ------------------------------------------------------------------------

    async def merge_pull(self, repo: str, number: int, sha: str, method: str) -> MergeResult:
        """``PUT .../pulls/{n}/merge`` with exactly ``{"merge_method": method, "sha": sha}``.

        ``sha`` makes GitHub refuse the merge (409) when a commit arrived after the review. An HTTP
        status never raises: 200 is merged, any other status (405, 409, 422, ...) comes back as
        ``merged=False`` with GitHub's message. ``TransportError`` propagates.
        """
        if method not in _MERGE_METHODS:
            raise ValueError(f"not a merge method: {method!r}")
        if not _SHA_RE.fullmatch(sha):
            raise ValueError(f"not a commit sha: {sha!r}")
        url = self._repo_url(repo, f"/pulls/{int(number)}/merge")
        status, body = await self.transport.request(
            "PUT",
            url,
            self.headers(with_body=True),
            {"merge_method": method, "sha": sha},
            self.cfg.http_timeout_seconds,
        )
        self._logged("PUT", "merge", status)
        merged = status == 200 and isinstance(body, dict) and body.get("merged") is True
        merged_sha = body.get("sha") if isinstance(body, dict) and isinstance(body.get("sha"), str) else None
        return MergeResult(status=status, merged=merged, sha=merged_sha, message=_message(body))

    # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest): the program's own merge queue. GitHub merges the base
    # into the pull request branch; ``expected_head_sha`` makes it refuse (422) when the head is not the one the program
    # saw. The call needs a proxy right (BER-986); a refusal comes back as a status, not as an exception.
    async def update_branch(self, repo: str, number: int, expected_head_sha: str) -> UpdateResult:
        """``PUT .../pulls/{n}/update-branch`` with exactly ``{"expected_head_sha": sha}``.

        GitHub answers 202 when it starts the update. An HTTP status never raises: any other status (403, 404, 422, ...)
        comes back as ``accepted=False`` with GitHub's message. ``TransportError`` propagates, like ``merge_pull``.
        """
        if not _SHA_RE.fullmatch(expected_head_sha):
            raise ValueError(f"not a commit sha: {expected_head_sha!r}")
        url = self._repo_url(repo, f"/pulls/{int(number)}/update-branch")
        status, body = await self.transport.request(
            "PUT", url, self.headers(with_body=True), {"expected_head_sha": expected_head_sha}, self.cfg.http_timeout_seconds
        )
        self._logged("PUT", "update_branch", status)
        return UpdateResult(status=status, accepted=status == 202, message=_message(body))
