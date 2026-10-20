"""GitHub client for mi-issue-forge stage 2 (BER-980): reads of a pull request, and one merge call.

It runs on the shared transport of ``clients.py`` (``UrllibTransport`` honours ``HTTPS_PROXY`` and
``SSL_CERT_FILE``). The ``Authorization`` header carries the literal placeholder
``GITHUB_TOKEN_PLACEHOLDER``; the iron proxy swaps it for the token on the wire, so no secret is ever
in this process (like the Linear and Porta placeholders). Neither headers nor request or answer
bodies are logged; the only log line is ``mi_issue_forge_github_call`` with the method, a path kind
and the status.

The client reads the pull request, its files, the check runs of the head commit, the repository
and the token's own login. It never reads the combined status endpoint, which is always
``pending`` with 0 entries in these repos (LIVE-17); the decision is made from check runs.

``merge_pull`` is the one and only call that writes. It is reached from one place in the program
(``execute.py``, behind ``if cfg.auto_merge``), and a test checks that. The transport does not return
the ``Link`` header, so lists are paged with ``per_page`` and ``page``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mi_issue_forge.clients import Transport
from mi_issue_forge.config import Config

API_VERSION = "2022-11-28"
USER_AGENT = "mi-issue-forge"
PER_PAGE = 100
FILES_MAX_PAGES = 30  # GitHub lists at most 3000 files of a pull request
CHECK_RUNS_MAX_PAGES = 10  # 1000 check runs; the most seen is 48 (agent-native#264)

_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_MERGE_METHODS = ("merge", "squash", "rebase")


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


@dataclass(frozen=True)
class CheckRun:
    name: str
    status: str  # queued | in_progress | completed | ...
    conclusion: str | None  # None until completed


@dataclass(frozen=True)
class Repo:
    name: str
    default_branch: str
    archived: bool


@dataclass(frozen=True)
class MergeResult:
    status: int
    merged: bool
    sha: str | None
    message: str


def _text(value: Any, default: str = "") -> str:
    return value if isinstance(value, str) else default


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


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
    return PrFile(
        filename=item["filename"],
        previous_filename=previous if isinstance(previous, str) else None,
        additions=_int(item.get("additions")),
        deletions=_int(item.get("deletions")),
    )


def parse_check_run(item: Any) -> CheckRun:
    if not isinstance(item, dict):
        raise GitHubError(200, "unexpected check run entry")
    conclusion = item.get("conclusion")
    return CheckRun(
        name=_text(item.get("name")),
        status=_text(item.get("status")),
        conclusion=conclusion if isinstance(conclusion, str) else None,
    )


class GitHubClient:
    """Typed GitHub calls through the shared transport. Reads raise ``GitHubError``; the merge call does not."""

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
        if not _REPO_RE.match(repo) or repo in (".", ".."):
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

    async def check_runs(self, repo: str, sha: str) -> list[CheckRun]:
        """The check runs of a commit, paged until ``total_count`` is reached or a page is empty.

        More than ``CHECK_RUNS_MAX_PAGES`` pages raise ``GitHubError``: the list would be incomplete,
        and a gate must not decide on an incomplete list.
        """
        if not _SHA_RE.match(sha):
            raise ValueError(f"not a commit sha: {sha!r}")
        runs: list[CheckRun] = []
        for page in range(1, CHECK_RUNS_MAX_PAGES + 1):
            url = self._repo_url(repo, f"/commits/{sha}/check-runs") + f"?per_page={PER_PAGE}&page={page}"
            body = await self._get("check_runs", url)
            items = body.get("check_runs") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise GitHubError(200, "unexpected check runs answer")
            runs.extend(parse_check_run(item) for item in items)
            total = body.get("total_count")
            if not items or (isinstance(total, int) and len(runs) >= total):
                return runs
        raise GitHubError(200, f"more than {CHECK_RUNS_MAX_PAGES} pages of check runs")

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

    async def viewer_login(self) -> str:
        """The login the token acts as (``GET /user``); only the idempotent real-mode E7 asks."""
        base = self.cfg.github_api_url.rstrip("/")
        body = await self._get("user", f"{base}/user")
        login = _login(body)
        if login is None:
            raise GitHubError(200, "no login in answer")
        return login

    # --- the one write ---------------------------------------------------------------------

    async def merge_pull(self, repo: str, number: int, sha: str, method: str) -> MergeResult:
        """``PUT .../pulls/{n}/merge`` with exactly ``{"merge_method": method, "sha": sha}``.

        ``sha`` makes GitHub refuse the merge (409) when a commit arrived after the review. An HTTP
        status never raises: 200 is merged, any other status (405, 409, 422, ...) comes back as
        ``merged=False`` with GitHub's message. ``TransportError`` propagates.
        """
        if method not in _MERGE_METHODS:
            raise ValueError(f"not a merge method: {method!r}")
        if not _SHA_RE.match(sha):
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
