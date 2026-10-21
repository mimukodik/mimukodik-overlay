"""Fakes and builders for the stage-2 GitHub tests (BER-980).

The leading underscore keeps this module out of host discovery and out of pytest collection.

``GhStore`` holds GitHub payloads keyed by repository and pull request number (and by head sha for
workflow runs). It is filled from the real ``s2_gh_*`` fixtures and from the ``s2_derived_*`` fixtures,
which are small instruction files: ``_derived_from`` names the fixture they start from, and the
other keys change it. See ``derive`` for the keys, and ``fixtures/README.md`` for what each file
changes and why.

Two fakes read the store:

- ``FakeGitHub`` mirrors the methods of ``GitHubClient`` and records every call. Its ``merge_pull``
  raises ``AssertionError`` unless the store allows a merge (``GhStore.allow_merge``), so a test that
  must not merge fails loudly on the attempt. ``update_branch`` does the same with ``GhStore.allow_update``.
- ``GhWireTransport`` is a transport that answers the GitHub URLs from the store (with ``per_page`` and
  ``page``), so the real ``GitHubClient`` runs over it and a test can read every request it made.
"""

from __future__ import annotations

import copy
import dataclasses
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from _mi_issue_forge_fakes import load_fixture
from mi_issue_forge.github import (
    GhComment,
    GitHubError,
    GitHubNotFound,
    MergeResult,
    PrFile,
    PullRequest,
    Repo,
    UpdateResult,
    WorkflowRun,
    parse_file,
    parse_pull,
    parse_workflow_run,
)

OWNER = "mimukodik"
TOKEN_LOGIN = "pixi-mimukodik"  # the login ``GET /user`` answers in the fake (not a real credential)

# The real payloads, by (repo, pull request number): (pr fixture, files fixture or None, runs fixture or None)
REAL = {
    ("mi-bolt", 424): ("s2_gh_pr_mibolt424_open_draft.json", "s2_gh_files_mibolt424.json", "s2_gh_runs_mibolt424.json"),
    ("mi-bolt", 420): ("s2_gh_pr_mibolt420_merged.json", "s2_gh_files_mibolt420.json", "s2_gh_runs_mibolt420.json"),
    ("mi-bolt", 423): ("s2_gh_pr_mibolt423_closed_unmerged.json", "s2_gh_files_mibolt423.json", "s2_gh_runs_mibolt423.json"),
    ("berek", 235): ("s2_gh_pr_berek235_merged.json", "s2_gh_files_berek235.json", "s2_gh_runs_berek235.json"),
    (
        "mimukodik-overlay",
        92,
    ): ("s2_gh_pr_overlay92_merged.json", "s2_gh_files_overlay92.json", "s2_gh_runs_overlay92.json"),
    ("porta", 206): ("s2_gh_pr_porta206_merged.json", "s2_gh_files_porta206.json", "s2_gh_runs_porta206.json"),
    (
        "agent-native",
        264,
    ): ("s2_gh_pr_agentnative264_merged.json", "s2_gh_files_agentnative264.json", "s2_gh_runs_agentnative264.json"),
}
REPOS = {"mi-bolt": "s2_gh_repo_mibolt.json", "porta": "s2_gh_repo_porta.json"}


# --- conversation and patch builders (BER-980 E19 redesign: D-49, D-54) ------------------------------------------


def ghc(author: str | None, body: str, created_at: str = "2026-10-20T10:00:00Z", html_url: str = "") -> GhComment:
    """A pull request comment as the program reads it (``GitHubClient.pr_conversation``)."""
    return GhComment(author, created_at, body, html_url)


def raw_comment(author: str | None, body: str, created_at: str = "2026-10-20T10:00:00Z", html_url: str = "") -> dict[str, Any]:
    """A comment as GitHub sends it: an issue comment, a review comment or (with ``submitted_at``) a review."""
    return {"user": {"login": author} if author else None, "created_at": created_at, "body": body, "html_url": html_url}


def parse_file_with_patch(item: Any) -> PrFile:
    """``parse_file`` plus the ``patch`` of the raw entry (D-49). The fakes use it, so they give a patch whether or not
    the client's own ``parse_file`` reads one yet."""
    found = parse_file(item)
    patch = item.get("patch") if isinstance(item, dict) else None
    return dataclasses.replace(found, patch=patch) if isinstance(patch, str) else found


# --- derived fixtures ---------------------------------------------------------------------------


def _deep_merge(base: Any, patch: Any) -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        out = dict(base)
        for key, value in patch.items():
            out[key] = _deep_merge(base.get(key), value) if key in base else copy.deepcopy(value)
        return out
    return copy.deepcopy(patch)


def derive(name: str) -> Any:
    """A fixture by file name. A real or synthetic file is returned as it is. A derived file holds
    ``_derived_from`` (another fixture, derived or real) and these keys, applied in this order:

    - ``copy_keys_from`` ``{file, keys}``: those top-level keys copied from another fixture;
    - ``patch``: a deep merge into the pull request object (``null`` sets ``None``);
    - ``runs_patch`` ``{run id: fields}``: fields set on the workflow run with that id (exactly one has it);
    - ``rename`` ``{old: new}``: ``filename`` of a file entry;
    - ``strip``: keys removed from every file entry;
    - ``repeat`` ``n``: the file list repeated to ``n`` entries (entry ``i >= len`` gets the path prefix
      ``copy<i div len>/``);
    - ``slice`` ``[a, b]``: the file list, or ``workflow_runs``, cut to ``[a:b]`` (``total_count`` stays).

    ``_changed`` is prose for the reader and is ignored here.
    """
    doc = load_fixture(name)
    if not isinstance(doc, dict) or "_derived_from" not in doc:
        return doc
    out = copy.deepcopy(derive(doc["_derived_from"]))
    if "copy_keys_from" in doc:
        source = derive(doc["copy_keys_from"]["file"])
        for key in doc["copy_keys_from"]["keys"]:
            out[key] = copy.deepcopy(source[key])
    if "patch" in doc:
        out = _deep_merge(out, doc["patch"])
    for run_id, fields in doc.get("runs_patch", {}).items():
        runs = [r for r in out["workflow_runs"] if str(r["id"]) == run_id]
        assert len(runs) == 1, f"{name}: {run_id!r} must name exactly one run"
        runs[0].update(copy.deepcopy(fields))
    if "rename" in doc:
        for entry in out:
            entry["filename"] = doc["rename"].get(entry["filename"], entry["filename"])
        assert {e["filename"] for e in out} >= set(doc["rename"].values()), f"{name}: a rename matched nothing"
    for key in doc.get("strip", ()):
        for entry in out:
            entry.pop(key, None)
    if "repeat" in doc:
        base = out
        out = []
        for i in range(doc["repeat"]):
            entry = copy.deepcopy(base[i % len(base)])
            if i >= len(base):
                entry["filename"] = f"copy{i // len(base)}/{entry['filename']}"
            out.append(entry)
    if "slice" in doc:
        a, b = doc["slice"]
        if isinstance(out, list):
            out = out[a:b]
        else:
            out["workflow_runs"] = out["workflow_runs"][a:b]
    return out


def synthetic_merge(name: str) -> tuple[int, Any]:
    doc = load_fixture(name)
    return doc["status"], doc["body"]


# --- the store ----------------------------------------------------------------------------------


@dataclass
class GhStore:
    prs: dict[tuple[str, int], Any] = field(default_factory=dict)  # raw payloads
    files: dict[tuple[str, int], list[Any]] = field(default_factory=dict)
    runs: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)  # (repo, head sha) -> payload
    repos: dict[str, Any] = field(default_factory=dict)
    # BER-980 D-54: what people wrote on a pull request. ``conversations`` is what ``FakeGitHub.pr_conversation`` returns;
    # ``conversation_raw`` ({"issue_comments", "review_comments", "reviews"} -> raw entries) is what the wire answers.
    conversations: dict[tuple[str, int], list[GhComment]] = field(default_factory=dict)
    conversation_raw: dict[tuple[str, int], dict[str, list[Any]]] = field(default_factory=dict)
    # BER-985 D-71: what the code-changes check of E1 reads. ``commits`` ({(repo, branch): raw}), ``compares``
    # ({(repo, base sha, head sha): raw}; a request names the base by a prefix of it) and ``contents``
    # ({(repo, ref, path): raw}); ``drift_errors`` ({"commit" | "compare" | "contents": (status, body)}) makes that
    # read answer the given status instead.
    commits: dict[tuple[str, str], Any] = field(default_factory=dict)
    compares: dict[tuple[str, str, str], Any] = field(default_factory=dict)
    contents: dict[tuple[str, str, str], Any] = field(default_factory=dict)
    drift_errors: dict[str, tuple[int, Any]] = field(default_factory=dict)
    # BER-985 D-84: the commits a head is behind its base ({(repo, head sha): n}, 0 when not set) and the heads whose compare
    # read answers 503 ({(repo, head sha)})
    behind: dict[tuple[str, str], int] = field(default_factory=dict)
    compare_fail: set[tuple[str, str]] = field(default_factory=set)
    login: str = TOKEN_LOGIN
    allow_merge: bool = False
    merge_response: tuple[int, Any] = (200, {"sha": "6" * 40, "merged": True, "message": "Pull Request successfully merged"})
    merge_calls: list[tuple[str, int, str, str]] = field(default_factory=list)
    # BER-985 D-91: the program's own queue. ``git_commits`` ({(repo, sha): parent shas}) is what ``GET .../git/commits/{sha}``
    # answers; ``on_base`` ({(repo, sha): bool}, False when not set) is whether a commit is in the base branch's history
    # (``on_branch``); the raw compares the update check reads (R...N, R...B, B...R) are in ``compares``. ``update_response``
    # is the answer of ``update-branch``; ``allow_update`` lets it through, ``update_calls`` records (repo, number, sha).
    # ``vouch_fail`` ("commit_parents", "on_branch", "compare") makes that read answer 503.
    git_commits: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    on_base: dict[tuple[str, str], bool] = field(default_factory=dict)
    update_response: tuple[int, Any] = (202, {"message": "Updating pull request branch.", "url": "https://api.github.com/repos/x/y/pulls/1"})
    allow_update: bool = False
    update_calls: list[tuple[str, int, str]] = field(default_factory=list)
    vouch_fail: set[str] = field(default_factory=set)

    def add_pr(self, repo: str, number: int, pr: str, files: str | None = None, runs: str | None = None) -> None:
        """Put a PR in the store from fixture names (real or derived)."""
        raw = derive(pr)
        if raw["number"] != number:  # a derived PR stored under another number keeps number and url in step
            raw["number"] = number
            raw["html_url"] = re.sub(r"/pull/\d+$", f"/pull/{number}", raw["html_url"])
        self.prs[(repo, number)] = raw
        if files is not None:
            self.files[(repo, number)] = derive(files)
        if runs is not None:
            self.runs[(repo, raw["head"]["sha"])] = derive(runs)

    def set_runs(self, repo: str, head_sha: str, runs: str) -> None:
        self.runs[(repo, head_sha)] = derive(runs)

    def allow(self, response: str = "s2_synthetic_merge_ok.json") -> None:
        """Let ``merge_pull`` through, answering from a synthetic fixture."""
        self.allow_merge = True
        self.merge_response = synthetic_merge(response)

    @classmethod
    def real(cls) -> GhStore:
        """Every real fixture, under the repository and number it was captured from."""
        store = cls()
        for (repo, number), (pr, files, runs) in REAL.items():
            store.add_pr(repo, number, pr, files, runs)
        for repo, fixture in REPOS.items():
            store.repos[repo] = derive(fixture)
        return store

    def happy(self, repo: str = "mi-bolt", number: int = 431) -> GhStore:
        """An open, ready, mergeable PR with 3 passing GitHub Actions runs, clean files, 92 lines in 4 files."""
        self.add_pr(
            repo, number, "s2_derived_pr_open_ready.json", "s2_derived_files_clean.json", "s2_gh_runs_mibolt424.json"
        )
        self.repos.setdefault(repo, derive("s2_gh_repo_mibolt.json"))
        return self


# --- FakeGitHub: the client's methods over the store ---------------------------------------------


class FakeGitHub:
    """Mirrors ``GitHubClient`` and records every call as a tuple (method name first)."""

    def __init__(self, store: GhStore) -> None:
        self.store = store
        self.calls: list[tuple[Any, ...]] = []

    async def pull(self, repo: str, number: int) -> PullRequest:
        self.calls.append(("pull", repo, number))
        raw = self.store.prs.get((repo, number))
        if raw is None:
            raise GitHubNotFound("Not Found")
        return parse_pull(repo, copy.deepcopy(raw))

    async def pull_files(self, repo: str, number: int) -> list[PrFile]:
        self.calls.append(("pull_files", repo, number))
        if (repo, number) not in self.store.prs:
            raise GitHubNotFound("Not Found")
        return [parse_file_with_patch(item) for item in self.store.files.get((repo, number), [])]

    async def pr_conversation(self, repo: str, number: int) -> list[GhComment]:
        self.calls.append(("pr_conversation", repo, number))
        if (repo, number) not in self.store.prs:
            raise GitHubNotFound("Not Found")
        return list(self.store.conversations.get((repo, number), []))

    async def workflow_runs(self, repo: str, sha: str) -> list[WorkflowRun]:
        self.calls.append(("workflow_runs", repo, sha))
        payload = self.store.runs.get((repo, sha))
        return [parse_workflow_run(item) for item in payload["workflow_runs"]] if payload else []

    async def repo(self, name: str) -> Repo:
        self.calls.append(("repo", name))
        raw = self.store.repos.get(name)
        if raw is None:
            raise GitHubNotFound("Not Found")
        return Repo(name=name, default_branch=raw["default_branch"], archived=raw.get("archived") is True)

    async def viewer_login(self) -> str:
        self.calls.append(("viewer_login",))
        return self.store.login

    # BER-985 D-71: the three reads of the code-changes check run through the real client over the wire fake, so the
    # parsing of the answers is the program's own.
    def _wire_client(self):
        from _mi_issue_forge_fakes import make_cfg

        from mi_issue_forge.github import GitHubClient

        return GitHubClient(GhWireTransport(self.store), make_cfg())

    async def branch_head(self, repo: str, branch: str) -> str:
        self.calls.append(("branch_head", repo, branch))
        return await self._wire_client().branch_head(repo, branch)

    async def compare(self, repo: str, base: str, head: str):
        self.calls.append(("compare", repo, base, head))
        return await self._wire_client().compare(repo, base, head)

    async def compare_behind(self, repo: str, base: str, head_sha: str) -> int:
        self.calls.append(("compare_behind", repo, base, head_sha))
        if (repo, head_sha) in self.store.compare_fail:
            raise GitHubError(503, "Service Unavailable")
        return self.store.behind.get((repo, head_sha), 0)

    async def file_text(self, repo: str, path: str, ref: str):
        self.calls.append(("file_text", repo, path, ref))
        return await self._wire_client().file_text(repo, path, ref)

    async def commit_parents(self, repo: str, sha: str) -> tuple[str, ...]:
        self.calls.append(("commit_parents", repo, sha))
        return await self._wire_client().commit_parents(repo, sha)

    async def on_branch(self, repo: str, sha: str, branch: str) -> bool:
        self.calls.append(("on_branch", repo, sha, branch))
        return await self._wire_client().on_branch(repo, sha, branch)

    async def update_branch(self, repo: str, number: int, expected_head_sha: str) -> UpdateResult:
        self.calls.append(("update_branch", repo, number, expected_head_sha))
        if not self.store.allow_update:
            raise AssertionError("update-branch in a test that forbids it")
        self.store.update_calls.append((repo, number, expected_head_sha))
        status, body = self.store.update_response
        return UpdateResult(status, status == 202, str(body.get("message", "")) if isinstance(body, dict) else "no message")

    async def merge_pull(self, repo: str, number: int, sha: str, method: str) -> MergeResult:
        self.calls.append(("merge_pull", repo, number, sha, method))
        if not self.store.allow_merge:
            raise AssertionError("merge in a test that forbids it")
        self.store.merge_calls.append((repo, number, sha, method))
        status, body = self.store.merge_response
        merged = status == 200 and body.get("merged") is True
        return MergeResult(status, merged, body.get("sha") if merged else None, str(body.get("message", "")))


# --- the wire: a transport that answers GitHub URLs from the store -------------------------------

_PULL = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)$")
_FILES = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)/files$")
_MERGE = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)/merge$")
_UPDATE = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)/update-branch$")  # BER-985 D-91
_ISSUE_COMMENTS = re.compile(r"^/repos/mimukodik/([^/]+)/issues/(\d+)/comments$")
_REVIEW_COMMENTS = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)/comments$")
_REVIEWS = re.compile(r"^/repos/mimukodik/([^/]+)/pulls/(\d+)/reviews$")
_RUNS = re.compile(r"^/repos/mimukodik/([^/]+)/actions/runs$")
_REPO = re.compile(r"^/repos/mimukodik/([^/]+)$")
_GIT_COMMIT = re.compile(r"^/repos/mimukodik/([^/]+)/git/commits/([0-9a-fA-F]+)$")  # BER-985 D-91: the parents of a commit
_COMMIT = re.compile(r"^/repos/mimukodik/([^/]+)/commits/(.+)$")
_ON_BRANCH = re.compile(r"^/repos/mimukodik/([^/]+)/compare/([0-9a-f]{40})\.\.\.(.+)$")  # BER-985 D-91: a sha, then a branch name
_COMPARE = re.compile(r"^/repos/mimukodik/([^/]+)/compare/([0-9a-f]+)\.\.\.([0-9a-f]+)$")
_COMPARE_BEHIND = re.compile(r"^/repos/mimukodik/([^/]+)/compare/(.+)\.\.\.([0-9a-fA-F]+)$")  # BER-985 D-84: a branch name as base
_CONTENTS = re.compile(r"^/repos/mimukodik/([^/]+)/contents/(.+)$")


class GhWireTransport:
    """The transport protocol over a ``GhStore``. It records every request (method, url, headers, json)."""

    def __init__(self, store: GhStore) -> None:
        self.store = store
        self.requests: list[dict[str, Any]] = []

    @property
    def methods(self) -> list[str]:
        return [r["method"] for r in self.requests]

    async def request(
        self, method: str, url: str, headers: dict[str, str], json_body: Any | None, timeout: float
    ) -> tuple[int, Any]:
        self.requests.append({"method": method, "url": url, "headers": dict(headers), "json": json_body})
        parsed = urlparse(url)
        path, query = parsed.path, parse_qs(parsed.query)
        page = int(query.get("page", ["1"])[0])
        per_page = int(query.get("per_page", ["30"])[0])
        window = slice((page - 1) * per_page, page * per_page)
        if method == "PUT":
            if match := _UPDATE.match(path):
                if not self.store.allow_update:
                    raise AssertionError("update-branch in a test that forbids it")
                self.store.update_calls.append((match.group(1), int(match.group(2)), json_body["expected_head_sha"]))
                return self.store.update_response
            match = _MERGE.match(path)
            if not match:
                raise AssertionError(f"unexpected PUT {path}")
            if not self.store.allow_merge:
                raise AssertionError("merge in a test that forbids it")
            self.store.merge_calls.append((match.group(1), int(match.group(2)), json_body["sha"], json_body["merge_method"]))
            return self.store.merge_response
        if method != "GET":
            raise AssertionError(f"unexpected {method} {path}")
        if path == "/user":
            return 200, {"login": self.store.login}
        for pattern, key in ((_ISSUE_COMMENTS, "issue_comments"), (_REVIEW_COMMENTS, "review_comments"), (_REVIEWS, "reviews")):
            if match := pattern.match(path):
                ref = (match.group(1), int(match.group(2)))
                if ref not in self.store.prs:
                    return 404, {"message": "Not Found"}
                return 200, self.store.conversation_raw.get(ref, {}).get(key, [])[window]
        if match := _GIT_COMMIT.match(path):
            if "commit_parents" in self.store.vouch_fail:
                return 503, {"message": "Service Unavailable"}
            parents = self.store.git_commits.get((match.group(1), match.group(2)))
            if parents is None:
                return 404, {"message": "Not Found"}
            return 200, {"sha": match.group(2), "parents": [{"sha": p} for p in parents]}
        if match := _ON_BRANCH.match(path):
            if not re.fullmatch(r"[0-9a-fA-F]{7,64}", match.group(3)):
                if "on_branch" in self.store.vouch_fail:
                    return 503, {"message": "Service Unavailable"}
                n = 0 if self.store.on_base.get((match.group(1), match.group(2)), False) else 1
                return 200, {"status": "identical" if n == 0 else "diverged", "ahead_by": 0, "behind_by": n, "total_commits": 0, "commits": [], "files": []}
        if match := _COMMIT.match(path):
            if "commit" in self.store.drift_errors:
                return self.store.drift_errors["commit"]
            raw = self.store.commits.get((match.group(1), unquote(match.group(2))))
            return (200, raw) if raw is not None else (404, {"message": "Not Found"})
        if match := _COMPARE.match(path):
            if "compare" in self.store.drift_errors:
                return self.store.drift_errors["compare"]
            if "compare" in self.store.vouch_fail:
                return 503, {"message": "Service Unavailable"}
            repo, base, head = match.groups()
            for (r, full_base, full_head), raw in self.store.compares.items():
                if r == repo and full_base.startswith(base) and full_head.startswith(head):
                    return 200, raw
            return 404, {"message": "No common ancestor between the commits"}
        if match := _COMPARE_BEHIND.match(path):
            repo, head = match.group(1), match.group(3)
            if (repo, head) in self.store.compare_fail:
                return 503, {"message": "Service Unavailable"}
            n = self.store.behind.get((repo, head), 0)
            return 200, {
                "status": "behind" if n else "identical", "ahead_by": 0, "behind_by": n, "total_commits": 0, "commits": [],
                "files": [],
            }
        if match := _CONTENTS.match(path):
            if "contents" in self.store.drift_errors:
                return self.store.drift_errors["contents"]
            raw = self.store.contents.get((match.group(1), query["ref"][0], unquote(match.group(2))))
            return (200, raw) if raw is not None else (404, {"message": "Not Found"})
        if match := _FILES.match(path):
            files = self.store.files.get((match.group(1), int(match.group(2))))
            return (200, files[window]) if files is not None else (404, {"message": "Not Found"})
        if match := _PULL.match(path):
            raw = self.store.prs.get((match.group(1), int(match.group(2))))
            return (200, raw) if raw is not None else (404, {"message": "Not Found"})
        if match := _RUNS.match(path):
            payload = self.store.runs.get((match.group(1), query["head_sha"][0]), {"total_count": 0, "workflow_runs": []})
            return 200, {"total_count": payload["total_count"], "workflow_runs": payload["workflow_runs"][window]}
        if match := _REPO.match(path):
            raw = self.store.repos.get(match.group(1))
            return (200, raw) if raw is not None else (404, {"message": "Not Found"})
        raise AssertionError(f"unexpected GET {path}")


# --- BER-985 D-71: recorded data for the code-changes check ---------------------------------------------------------

DRIFT_REPO = "agent-native"
DRIFT_BASE = "02570dcad9f7e2d5a474b430caaa03c602a0fbb6"  # the commit the description was read at (full form)
DRIFT_HEAD = "70359acb7104fc2062051f186196d8f3f595e3d6"  # main when it was recorded


def add_drift_data(store: GhStore, repo: str = DRIFT_REPO) -> GhStore:
    """The real commit, comparison and file answers of ``fixtures/README.md`` (Stage 2: the code-changes check)."""
    store.repos[repo] = {"default_branch": "main", "archived": False}
    store.commits[(repo, "main")] = load_fixture("s2_gh_commit_agentnative_main.json")
    store.compares[(repo, DRIFT_BASE, DRIFT_HEAD)] = load_fixture("s2_gh_compare_agentnative_02570dca.json")
    for path, raw in load_fixture("s2_gh_contents_agentnative_cited.json").items():
        store.contents[(repo, DRIFT_HEAD, path)] = copy.deepcopy(raw)
    return store


def edit_file(store: GhStore, path: str, edit, repo: str = DRIFT_REPO) -> None:
    """Change the text of a recorded file (``edit`` gets and returns the list of its lines)."""
    import base64

    raw = store.contents[(repo, DRIFT_HEAD, path)]
    lines = edit(base64.b64decode(raw["content"]).decode("utf-8").split("\n"))
    raw["content"] = base64.b64encode("\n".join(lines).encode("utf-8")).decode("ascii")


def mark_changed(store: GhStore, *paths: str, repo: str = DRIFT_REPO) -> None:
    """List ``paths`` among the files the comparison says changed."""
    raw = store.compares[(repo, DRIFT_BASE, DRIFT_HEAD)]
    for path in paths:
        raw["files"].append({"sha": "0" * 40, "filename": path, "status": "modified", "additions": 1, "deletions": 1})


# --- BER-985 D-91: the program's own queue (an updated branch) -----------------------------------------------------------------

UPDATE_BASE_TIP = "b" * 40  # the base branch's tip the update merged in (the second parent)
UPDATE_MERGE_BASE = "a" * 40  # where the reviewed head and the base tip diverged
UPDATE_NEW_HEAD = "d" * 40  # the merge commit GitHub made


def blob(name: str, tag: str = "") -> str:
    """A deterministic blob sha for a file name (and a tag, to make other bytes)."""
    import hashlib

    return hashlib.sha1(f"{name}\0{tag}".encode()).hexdigest()


def _entry(name: str, status: str = "modified", tag: str = "", previous: str | None = None) -> dict[str, Any]:
    entry = {"sha": blob(name, tag), "filename": name, "status": status, "additions": 1, "deletions": 1}
    if previous is not None:
        entry["previous_filename"] = previous
    return entry


def _compare_raw(files: list[dict[str, Any]], *, merge_base: str, ahead: int, behind: int, status: str = "ahead") -> dict[str, Any]:
    return {
        "status": status, "ahead_by": ahead, "behind_by": behind, "total_commits": ahead,
        "merge_base_commit": {"sha": merge_base}, "commits": [], "files": files,
    }


def simulate_update(
    store: GhStore,
    repo: str,
    number: int,
    *,
    gained: tuple[str, ...] = ("docs/base-change.md", "src/base-only.py"),
    own: tuple[str, ...] = ("src/pr-change.py",),
    base_tip: str = UPDATE_BASE_TIP,
    new_head: str = UPDATE_NEW_HEAD,
    merge_base: str = UPDATE_MERGE_BASE,
    on_base: bool = True,
    parents: str = "merge",  # merge | one | three | swapped
    extra_file: str | None = None,  # an evil merge: a file the base did not change
    other_bytes: str | None = None,  # an evil merge: this gained file has other bytes in the new head
    left_out: str | None = None,  # an evil merge: this gained file is missing from the new head's changes
    reverted: str | None = None,  # an evil merge: this own file shows in the new head's changes (the review's change reverted)
    reviewed_in_head: bool = True,
    cut: bool = False,
) -> str:
    """What GitHub holds after ``update-branch`` on the PR: the merge commit ``new_head`` (parents: the reviewed head and
    the base tip), the base tip on the base branch, and the three comparisons the update check reads. The pull
    request's head becomes ``new_head``; its runs are none until the test sets them. Each keyword turns one thing
    into what an evil or odd merge would look like. Returns the new head."""
    raw = store.prs[(repo, number)]
    reviewed = raw["head"]["sha"]
    gained_entries = [_entry(n) for n in gained]
    own_entries = [_entry(n) for n in own]
    added = [dict(e) for e in gained_entries]
    if extra_file:
        added.append(_entry(extra_file))
    if other_bytes:
        added = [_entry(other_bytes, "evil") if e["filename"] == other_bytes else e for e in added]
    if left_out:
        added = [e for e in added if e["filename"] != left_out]
    if reverted:
        added.append(_entry(reverted))
    if cut:
        added += [_entry(f"filler/{i}.txt") for i in range(300)]
        gained_entries += [_entry(f"filler/{i}.txt") for i in range(300)]
    store.git_commits[(repo, new_head)] = {
        "merge": [reviewed, base_tip], "one": [reviewed], "three": [reviewed, base_tip, "e" * 40], "swapped": [base_tip, reviewed],
    }[parents]
    store.on_base[(repo, base_tip)] = on_base
    store.compares[(repo, reviewed, new_head)] = _compare_raw(
        added, merge_base=reviewed if reviewed_in_head else merge_base, ahead=2, behind=0 if reviewed_in_head else 1
    )
    store.compares[(repo, reviewed, base_tip)] = _compare_raw(gained_entries, merge_base=merge_base, ahead=len(gained), behind=1, status="diverged")
    store.compares[(repo, base_tip, reviewed)] = _compare_raw(own_entries, merge_base=merge_base, ahead=1, behind=len(gained), status="diverged")
    raw["head"]["sha"] = new_head
    return new_head


# --- a small review for the gate -----------------------------------------------------------------


@dataclass(frozen=True)
class FakeReview:
    """Anything with ``verdict``, ``risk``, ``risk_basis``, ``needs_person`` and ``needs_person_basis`` fits the gate's
    ``ReviewView`` protocol."""

    verdict: str = "Approve"
    risk: str = "LOW"
    risk_basis: tuple[str, ...] = (
        "- `status: draft` (frontend/src/app/x.ts) — a label change, no behaviour",
        "- `+2 lines` (backend/README.md) — documentation only",
    )
    # BER-985 D-81: the second classifier's value and its quote (the default is a clean "no")
    needs_person: str | None = "no"
    needs_person_basis: str | None = "`\"enabled\": true,` (data/catalog/catalog.json) — catalogue data only"


__all__ = [
    "UPDATE_BASE_TIP",
    "UPDATE_MERGE_BASE",
    "UPDATE_NEW_HEAD",
    "blob",
    "simulate_update",
    "DRIFT_BASE",
    "DRIFT_HEAD",
    "DRIFT_REPO",
    "FakeGitHub",
    "FakeReview",
    "GhStore",
    "GhWireTransport",
    "GitHubError",
    "add_drift_data",
    "derive",
    "edit_file",
    "ghc",
    "mark_changed",
    "parse_file_with_patch",
    "raw_comment",
    "synthetic_merge",
]
