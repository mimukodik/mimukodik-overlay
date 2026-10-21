"""The stage-2 GitHub client: headers, reads, pagination, the merge body, errors, the wire (BER-980)."""

from __future__ import annotations

import asyncio
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from _mi_issue_forge_fakes import FIXTURES, FakeTransport, make_cfg
from _mi_issue_forge_github_fakes import (
    REAL,
    REPOS,
    FakeGitHub,
    GhStore,
    GhWireTransport,
    derive,
    synthetic_merge,
)

import mi_issue_forge.clients as clients
import mi_issue_forge.github as gh
from mi_issue_forge.github import GitHubClient, GitHubError, GitHubNotFound

CFG = make_cfg()
BASE = "https://api.github.com/repos/mimukodik"
PAGE_FULL = gh.PER_PAGE


def call(coro):
    return asyncio.run(coro)


def real_client(store: GhStore | None = None, log=None):
    store = store or GhStore.real()
    wire = GhWireTransport(store)
    return GitHubClient(wire, CFG, log=log), wire, store


# --- headers -----------------------------------------------------------------------------------


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_headers_exact() -> None:
    client, wire, _ = real_client()
    call(client.pull("mi-bolt", 424))
    assert wire.requests[0]["headers"] == {
        "Authorization": "Bearer GITHUB_TOKEN",
        "User-Agent": "mi-issue-forge",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    assert wire.requests[0]["json"] is None


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_put_headers_add_the_content_type_and_nothing_else() -> None:
    store = GhStore.real()
    store.allow()
    client, wire, _ = real_client(store)
    call(client.merge_pull("mi-bolt", 424, "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a", "merge"))
    put = wire.requests[0]
    assert put["method"] == "PUT"
    assert put["headers"] == {**client.headers(), "Content-Type": "application/json"}


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_the_placeholder_is_the_configured_literal() -> None:
    assert CFG.github_token_placeholder == "GITHUB_TOKEN"
    client = GitHubClient(GhWireTransport(GhStore()), make_cfg(github_token_placeholder="OTHER_NAME"))
    assert client.headers()["Authorization"] == "Bearer OTHER_NAME"


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_no_header_or_body_is_logged() -> None:
    store = GhStore.real()
    store.allow()
    lines = []
    client, _, _ = real_client(store, log=lambda event, **fields: lines.append((event, fields)))
    sha = "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"
    call(client.pull("mi-bolt", 424))
    call(client.pull_files("mi-bolt", 424))
    call(client.workflow_runs("mi-bolt", sha))
    call(client.repo("mi-bolt"))
    call(client.viewer_login())
    call(client.merge_pull("mi-bolt", 424, sha, "merge"))
    assert [e for e, _ in lines] == ["mi_issue_forge_github_call"] * 6
    assert all(set(f) == {"method", "path_kind", "status"} for _, f in lines)
    assert [f["path_kind"] for _, f in lines] == ["pull", "pull_files", "workflow_runs", "repo", "user", "merge"]
    text = json.dumps(lines)
    assert "GITHUB_TOKEN" not in text and sha not in text and "mimukodik" not in text and "424" not in text


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_the_module_never_prints_or_logs_on_its_own() -> None:
    text = Path(gh.__file__).read_text(encoding="utf-8")
    assert "print(" not in text and "import logging" not in text


# --- reads -------------------------------------------------------------------------------------


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_pull_parses_real_open_draft() -> None:
    client, wire, _ = real_client()
    pr = call(client.pull("mi-bolt", 424))
    assert wire.requests[0]["url"] == f"{BASE}/mi-bolt/pulls/424"
    assert (pr.repo, pr.number, pr.state, pr.draft, pr.merged) == ("mi-bolt", 424, "open", True, False)
    assert (pr.mergeable, pr.mergeable_state) == (True, "clean")
    assert pr.head_sha == "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"
    assert (pr.head_ref, pr.base_ref) == ("greg/bolt-6-halloween-demo-seed", "main")
    assert (pr.additions, pr.deletions, pr.changed_files) == (90, 2, 4)
    assert pr.merged_by is None and pr.html_url == "https://github.com/mimukodik/mi-bolt/pull/424"
    assert pr.body.startswith("Related to BOLT-6")


@pytest.mark.rule("D-11", "E7")
def test_pull_parses_a_merged_pr_with_its_merger() -> None:
    client, _, _ = real_client()
    pr = call(client.pull("berek", 235))
    assert (pr.state, pr.merged, pr.merged_by, pr.base_ref) == ("closed", True, "eggp", "main")
    assert pr.merge_commit_sha and len(pr.merge_commit_sha) == 40
    assert "## Rollout" in pr.body


@pytest.mark.rule("MF-5", "E7_E8_WAIT")
def test_pull_mergeable_null_stays_none() -> None:
    store = GhStore()
    store.add_pr("mi-bolt", 424, "s2_derived_pr_mergeable_null.json")
    pr = call(real_client(store)[0].pull("mi-bolt", 424))
    assert pr.mergeable is None and pr.mergeable_state == "unknown"
    assert pr.state == "open" and pr.draft is False


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_every_real_pr_parses() -> None:
    client, _, store = real_client()
    for (repo, number) in REAL:
        pr = call(client.pull(repo, number))
        assert pr.number == number and pr.repo == repo and len(pr.head_sha) == 40


@pytest.mark.rule("MF-8", "MF-9")
def test_files_paginate() -> None:
    store = GhStore()
    store.add_pr("mi-bolt", 5, "s2_derived_pr_open_ready.json")
    store.files[("mi-bolt", 5)] = derive("s2_derived_files_multipage_page1.json") + derive(
        "s2_derived_files_multipage_page2.json"
    )
    client, wire, _ = real_client(store)
    files = call(client.pull_files("mi-bolt", 5))
    assert len(files) == 112 and len({f.filename for f in files}) == 112
    assert [r["url"] for r in wire.requests] == [
        f"{BASE}/mi-bolt/pulls/5/files?per_page=100&page=1",
        f"{BASE}/mi-bolt/pulls/5/files?per_page=100&page=2",
    ]
    assert files[0].filename == ".agents/skills/mibolt-project-map/references/coverage-register.md"
    assert files[0].previous_filename is None and (files[0].additions, files[0].deletions) == (1, 1)


@pytest.mark.rule("MF-8", "MF-9")
def test_files_a_short_page_stops_and_a_full_page_asks_once_more() -> None:
    store = GhStore()
    store.add_pr("mi-bolt", 5, "s2_derived_pr_open_ready.json")
    store.files[("mi-bolt", 5)] = derive("s2_derived_files_multipage_page1.json")  # exactly 100
    client, wire, _ = real_client(store)
    assert len(call(client.pull_files("mi-bolt", 5))) == 100
    assert wire.methods == ["GET", "GET"]  # page 1 was full, page 2 came back empty
    client, wire, _ = real_client()
    assert len(call(client.pull_files("mi-bolt", 424))) == 4
    assert wire.methods == ["GET"]


@pytest.mark.rule("MF-8", "MF-9")
def test_files_keep_previous_filename() -> None:
    transport = FakeTransport()
    transport.script(
        "GET", BASE, (200, [{"filename": "new/a.py", "previous_filename": "old/a.py", "additions": 1, "deletions": 0}])
    )
    files = call(GitHubClient(transport, CFG).pull_files("berek", 1))
    assert files[0].previous_filename == "old/a.py"


@pytest.mark.rule("MF-8", "MF-9")
def test_files_stop_at_the_page_cap() -> None:
    transport = FakeTransport()
    full = [{"filename": f"f{i}", "additions": 0, "deletions": 0} for i in range(100)]
    transport.script("GET", BASE, *[(200, full)] * gh.FILES_MAX_PAGES)
    files = call(GitHubClient(transport, CFG).pull_files("berek", 1))
    assert len(files) == 100 * gh.FILES_MAX_PAGES and len(transport.requests) == gh.FILES_MAX_PAGES


@pytest.mark.rule("MF-6", "D-25")
def test_workflow_runs_paginate_by_total_count() -> None:
    # real: the 6 runs of agent-native#264 come in one page of per_page=100
    store = GhStore.real()
    sha = store.prs[("agent-native", 264)]["head"]["sha"]
    client, wire, _ = real_client(store)
    runs = call(client.workflow_runs("agent-native", sha))
    assert len(runs) == 6 and len(wire.requests) == 1
    assert wire.requests[0]["url"] == f"{BASE}/agent-native/actions/runs?head_sha={sha}&per_page=100&page=1"
    assert {(r.status, r.conclusion) for r in runs} == {("completed", "success")}
    # derived: the 9 runs of mi-bolt#423 as 5 + 4, total_count 9 on both pages
    transport = FakeTransport()
    transport.script(
        "GET",
        BASE,
        (200, derive("s2_derived_runs_mibolt423_page1.json")),
        (200, derive("s2_derived_runs_mibolt423_page2.json")),
    )
    runs = call(GitHubClient(transport, CFG).workflow_runs("mi-bolt", "8b47bd1" + "0" * 33))
    assert len(runs) == 9 and [r["url"][-6:] for r in transport.requests] == ["page=1", "page=2"]


@pytest.mark.rule("MF-6", "D-25", "D-11")
def test_workflow_runs_stop_on_an_empty_page_and_zero_runs_is_empty() -> None:
    client, wire, store = real_client()
    sha = store.prs[("berek", 235)]["head"]["sha"]
    assert call(client.workflow_runs("berek", sha)) == [] and len(wire.requests) == 1
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"total_count": 99, "workflow_runs": [{"name": "a", "status": "queued"}]}), (200, {"total_count": 99, "workflow_runs": []}))
    runs = call(GitHubClient(transport, CFG).workflow_runs("berek", "a" * 40))
    assert [(r.name, r.status, r.conclusion) for r in runs] == [("a", "queued", None)]


@pytest.mark.rule("MF-6", "D-25")
def test_workflow_runs_beyond_the_cap_are_an_error_not_a_partial_list() -> None:
    transport = FakeTransport()
    page = {"total_count": 10_000, "workflow_runs": [{"name": "x", "status": "completed", "conclusion": "success"}]}
    transport.script("GET", BASE, *[(200, page)] * gh.WORKFLOW_RUNS_MAX_PAGES)
    with pytest.raises(GitHubError):
        call(GitHubClient(transport, CFG).workflow_runs("berek", "a" * 40))


@pytest.mark.rule("MF-6", "D-25")
def test_parse_workflow_run_reads_the_fields_the_gate_needs() -> None:
    ci = next(r for r in derive("s2_gh_runs_porta206.json")["workflow_runs"] if r["name"] == "CI")
    run = gh.parse_workflow_run(ci)
    assert run.run_attempt == 2 and run.workflow_id == 329524925
    assert run.started_at == "2026-10-19T09:40:49Z" and ci["created_at"] != ci["run_started_at"]  # the latest attempt's start
    assert (run.status, run.conclusion) == ("completed", "success")
    bare = gh.parse_workflow_run({"name": "x"})
    assert (bare.workflow_id, bare.started_at, bare.conclusion, bare.run_id) == (None, "", None, 0)
    with pytest.raises(GitHubError):
        gh.parse_workflow_run("nope")


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_workflow_runs_rejects_a_bad_sha() -> None:
    transport = FakeTransport()
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).workflow_runs("mi-bolt", "../x"))
    assert transport.requests == []


@pytest.mark.rule("MF-6", "D-25")
def test_every_captured_check_run_comes_from_github_actions() -> None:
    # the evidence for reading workflow runs instead of check runs (a fine-grained token cannot read check runs)
    paths = sorted(FIXTURES.glob("s2_gh_checks_*.json"))
    assert len(paths) == 6
    slugs = {c["app"]["slug"] for p in paths for c in json.loads(p.read_text(encoding="utf-8"))["check_runs"]}
    assert slugs == {"github-actions"}


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_repo_default_branch_real_porta_deploy() -> None:
    client, wire, _ = real_client()
    porta = call(client.repo("porta"))
    assert (porta.name, porta.default_branch, porta.archived) == ("porta", "deploy", False)
    assert call(client.repo("mi-bolt")).default_branch == "main"
    call(client.repo("porta"))
    assert len(wire.requests) == 2  # the second porta read came from the cache


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_viewer_login() -> None:
    client, wire, _ = real_client()
    assert call(client.viewer_login()) == "pixi-mimukodik"
    assert wire.requests[0]["url"] == "https://api.github.com/user"
    transport = FakeTransport()
    transport.script("GET", "https://api.github.com/user", (200, {"id": 1}))
    with pytest.raises(GitHubError):
        call(GitHubClient(transport, CFG).viewer_login())


# --- merge -------------------------------------------------------------------------------------


@pytest.mark.rule("E7", "D-3")
def test_merge_body_and_method() -> None:
    transport = FakeTransport()
    status, body = synthetic_merge("s2_synthetic_merge_ok.json")
    transport.script("PUT", BASE, (status, body))
    sha = "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"
    result = call(GitHubClient(transport, CFG).merge_pull("mi-bolt", 424, sha, CFG.merge_method))
    request = transport.requests[0]
    assert request["method"] == "PUT" and request["url"] == f"{BASE}/mi-bolt/pulls/424/merge"
    assert request["json"] == {"merge_method": "merge", "sha": sha}
    assert json.dumps(request["json"], separators=(",", ":")) == f'{{"merge_method":"merge","sha":"{sha}"}}'
    assert (result.status, result.merged, result.sha) == (200, True, "6dcb09b5b57875f334f61aebed695e2e4193db5e")
    assert result.message == "Pull Request successfully merged"


@pytest.mark.rule("E7", "E8")
@pytest.mark.parametrize(
    "name, status, text",
    [
        ("s2_synthetic_merge_405.json", 405, "Pull Request is not mergeable"),
        ("s2_synthetic_merge_409.json", 409, "Head branch was modified. Review and try the merge again."),
    ],
)
def test_merge_non_200_returns_message(name, status, text) -> None:
    transport = FakeTransport()
    transport.script("PUT", BASE, synthetic_merge(name))
    result = call(GitHubClient(transport, CFG).merge_pull("mi-bolt", 424, "a" * 40, "merge"))
    assert (result.status, result.merged, result.sha, result.message) == (status, False, None, text)


@pytest.mark.rule("E7", "E8")
def test_merge_non_json_answer_does_not_raise() -> None:
    transport = FakeTransport()
    transport.script("PUT", BASE, (502, "<html>bad gateway</html>"))
    result = call(GitHubClient(transport, CFG).merge_pull("mi-bolt", 424, "a" * 40, "merge"))
    assert (result.status, result.merged) == (502, False) and result.message.startswith("<html>")


@pytest.mark.rule("E7", "E8")
def test_merge_refuses_bad_arguments_before_any_request() -> None:
    transport = FakeTransport()
    client = GitHubClient(transport, CFG)
    for repo, sha, method in [
        ("mi-bolt/../x", "a" * 40, "merge"),
        ("mi-bolt", "not-a-sha", "merge"),
        ("mi-bolt", "a" * 40, "fast-forward"),
    ]:
        with pytest.raises(ValueError):
            call(client.merge_pull(repo, 1, sha, method))
    assert transport.requests == []


# --- errors ------------------------------------------------------------------------------------


@pytest.mark.rule("E25", "D-10")
def test_404_is_not_found() -> None:
    client, _, _ = real_client()
    with pytest.raises(GitHubNotFound) as info:
        call(client.pull("mi-bolt", 99999))
    assert info.value.status == 404 and isinstance(info.value, GitHubError)
    assert info.value.message == "Not Found"


@pytest.mark.rule("E25", "D-10")
@pytest.mark.parametrize("status", [401, 403, 429, 500, 502, 503])
def test_5xx_is_github_error(status) -> None:
    transport = FakeTransport()
    transport.script("GET", BASE, (status, {"message": "x" * 500}))
    with pytest.raises(GitHubError) as info:
        call(GitHubClient(transport, CFG).pull("mi-bolt", 1))
    assert info.value.status == status and not isinstance(info.value, GitHubNotFound)
    assert len(info.value.message) == 200  # cut


@pytest.mark.rule("E25", "D-10")
def test_a_surprising_200_body_is_an_error() -> None:
    transport = FakeTransport()
    transport.script("GET", BASE, (200, "<html>"), (200, {"nope": 1}), (200, [1]), (200, {}))
    client = GitHubClient(transport, CFG)
    for method in (
        lambda: client.pull("mi-bolt", 1),
        lambda: client.pull_files("mi-bolt", 1),
        lambda: client.workflow_runs("mi-bolt", "a" * 40),
        lambda: client.repo("mi-bolt"),
    ):
        with pytest.raises(GitHubError):
            call(method())


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_transport_error_propagates() -> None:
    class Broken:
        async def request(self, *args):
            raise clients.TransportError("TimeoutError")

    client = GitHubClient(Broken(), CFG)
    for coro in (client.pull("mi-bolt", 1), client.pull_files("mi-bolt", 1), client.merge_pull("mi-bolt", 1, "a" * 40, "merge")):
        with pytest.raises(clients.TransportError):
            call(coro)


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_a_repository_name_cannot_change_the_path() -> None:
    client = GitHubClient(FakeTransport(), CFG)
    for bad in ("", "..", ".", "a/b", "a b", "a?x=1", "a#b"):
        with pytest.raises(ValueError):
            call(client.pull(bad, 1))


# --- the wire ----------------------------------------------------------------------------------


@pytest.mark.rule("MF-6", "D-25")
def test_status_endpoint_never_called() -> None:
    store = GhStore.real()
    client, wire, _ = real_client(store)
    for (repo, number) in REAL:
        pr = call(client.pull(repo, number))
        call(client.pull_files(repo, number))
        call(client.workflow_runs(repo, pr.head_sha))
    for repo in REPOS:
        call(client.repo(repo))
    assert wire.requests and all("/status" not in r["url"] and "/statuses" not in r["url"] for r in wire.requests)
    assert set(wire.methods) == {"GET"}
    source = Path(gh.__file__).read_text(encoding="utf-8")
    assert "/status" not in source  # the module does not even know the path
    assert "check-runs" not in source  # nor the check-runs endpoint (403 for a fine-grained token)
    assert all("check-runs" not in r["url"] for r in wire.requests)
    status = json.loads((FIXTURES / "s2_gh_status_mibolt424.json").read_text(encoding="utf-8"))
    assert (status["state"], status["total_count"], status["statuses"]) == ("pending", 0, [])  # why


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_every_endpoint_has_the_documented_shape() -> None:
    client, wire, store = real_client()
    sha = "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"
    call(client.pull("mi-bolt", 424))
    call(client.pull_files("mi-bolt", 424))
    call(client.workflow_runs("mi-bolt", sha))
    call(client.repo("mi-bolt"))
    assert [r["url"] for r in wire.requests] == [
        f"{BASE}/mi-bolt/pulls/424",
        f"{BASE}/mi-bolt/pulls/424/files?per_page=100&page=1",
        f"{BASE}/mi-bolt/actions/runs?head_sha={sha}&per_page=100&page=1",
        f"{BASE}/mi-bolt",
    ]


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_api_url_and_owner_come_from_the_config() -> None:
    transport = FakeTransport()
    transport.script("GET", "http://example.test/api/repos/someone/r/pulls/1", (404, {"message": "Not Found"}))
    cfg = make_cfg(github_api_url="http://example.test/api/", github_owner="someone")
    with pytest.raises(GitHubNotFound):
        call(GitHubClient(transport, cfg).pull("r", 1))


# --- the shared transport, on a real socket ----------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def _answer(self, code: int, payload) -> None:
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _record(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.seen.append({"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body})
        return body

    def do_GET(self):  # noqa: N802
        self._record()
        raw = (FIXTURES / "s2_gh_pr_mibolt424_open_draft.json").read_text(encoding="utf-8")
        self._answer(200, json.loads(raw))

    def do_PUT(self):  # noqa: N802
        self._record()
        status, body = synthetic_merge("s2_synthetic_merge_409.json")
        self._answer(status, body)

    def log_message(self, *args):  # keep the test output quiet
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(urllib.request, "_opener", None)
    Handler.seen = []
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    thread.join()


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_the_client_runs_on_the_shared_urllib_transport(server) -> None:
    cfg = make_cfg(github_api_url=server)
    client = GitHubClient(clients.UrllibTransport(), cfg)
    pr = call(client.pull("mi-bolt", 424))
    assert pr.number == 424 and pr.head_ref == "greg/bolt-6-halloween-demo-seed"
    result = call(client.merge_pull("mi-bolt", 424, pr.head_sha, "merge"))
    assert (result.status, result.merged) == (409, False)
    get, put = Handler.seen
    assert get["path"] == "/repos/mimukodik/mi-bolt/pulls/424" and put["path"] == "/repos/mimukodik/mi-bolt/pulls/424/merge"
    for seen in (get, put):
        h = {k.lower(): v for k, v in seen["headers"].items()}
        assert h["authorization"] == "Bearer GITHUB_TOKEN" and h["user-agent"] == "mi-issue-forge"
        assert h["accept"] == "application/vnd.github+json" and h["x-github-api-version"] == "2022-11-28"
    assert json.loads(put["body"]) == {"merge_method": "merge", "sha": pr.head_sha}
    assert {k.lower(): v for k, v in put["headers"].items()}["content-type"] == "application/json"


# --- the fakes and the fixtures themselves -----------------------------------------------------


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_fake_github_mirrors_the_client_methods() -> None:
    fake = FakeGitHub(GhStore.real())
    for name in ("pull", "pull_files", "workflow_runs", "repo", "viewer_login", "merge_pull"):
        assert callable(getattr(fake, name)) and callable(getattr(GitHubClient, name))
    real_pr = call(real_client()[0].pull("mi-bolt", 424))
    assert call(fake.pull("mi-bolt", 424)) == real_pr
    with pytest.raises(GitHubNotFound):
        call(fake.pull("mi-bolt", 1))
    assert call(fake.workflow_runs("berek", "0" * 40)) == []


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_fake_merge_raises_unless_the_store_allows_it() -> None:
    store = GhStore.real()
    fake = FakeGitHub(store)
    with pytest.raises(AssertionError, match="merge in a test that forbids it"):
        call(fake.merge_pull("mi-bolt", 424, "a" * 40, "merge"))
    wire = GhWireTransport(store)
    with pytest.raises(AssertionError, match="merge in a test that forbids it"):
        call(GitHubClient(wire, CFG).merge_pull("mi-bolt", 424, "a" * 40, "merge"))
    store.allow()
    assert call(fake.merge_pull("mi-bolt", 424, "a" * 40, "merge")).merged is True
    assert store.merge_calls == [("mi-bolt", 424, "a" * 40, "merge")]


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_derived_fixtures_change_what_the_readme_says() -> None:
    ready = derive("s2_derived_pr_open_ready.json")
    real = derive("s2_gh_pr_mibolt424_open_draft.json")
    assert (real["draft"], ready["draft"]) == (True, False) and ready["head"]["ref"] == "greg/ber-1-halloween-demo-seed"
    assert ready["head"]["sha"] == real["head"]["sha"] and ready["number"] == real["number"]  # the rest is untouched
    assert derive("s2_derived_pr_mergeable_null.json")["mergeable"] is None
    assert "## Rollout" in derive("s2_derived_pr_open_rollout.json")["body"]
    assert derive("s2_derived_pr_open_too_many_files.json")["changed_files"] == 21
    assert derive("s2_derived_pr_base_mismatch.json")["base"]["ref"] == "release"
    assert derive("s2_derived_pr_head_moved.json")["head"]["sha"] != real["head"]["sha"]
    running = [r for r in derive("s2_derived_runs_in_progress.json")["workflow_runs"] if r["status"] != "completed"]
    assert [(r["name"], r["conclusion"]) for r in running] == [("CI", None)]
    failed = [r for r in derive("s2_derived_runs_failed.json")["workflow_runs"] if r["conclusion"] == "failure"]
    assert [r["name"] for r in failed] == ["CI"]
    newer = derive("s2_derived_runs_newer_success.json")["workflow_runs"]
    assert sorted((r["name"], r["run_number"], r["conclusion"]) for r in newer if r["conclusion"] == "failure") == [
        ("CI", 176, "failure"), ("Candidate Build", 15, "failure"),
    ]
    queued = [r for r in derive("s2_derived_runs_queued_newest.json")["workflow_runs"] if r["status"] == "queued"]
    assert [(r["name"], r["run_number"]) for r in queued] == [("Preview Deployment", 9)]
    pages = derive("s2_derived_runs_mibolt423_page1.json"), derive("s2_derived_runs_mibolt423_page2.json")
    assert [len(p["workflow_runs"]) for p in pages] == [5, 4] and {p["total_count"] for p in pages} == {9}
    assert len(derive("s2_derived_files_clean.json")) == 4
    assert derive("s2_derived_files_forbidden.json")[0]["filename"] == ".github/workflows/ci.yml"
    page1, page2 = derive("s2_derived_files_multipage_page1.json"), derive("s2_derived_files_multipage_page2.json")
    assert (len(page1), len(page2)) == (100, 12) and "patch" not in page1[0]
    assert not {f["filename"] for f in page1} & {f["filename"] for f in page2}


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_every_derived_fixture_points_at_an_existing_fixture_and_the_readme_lists_it() -> None:
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    names = sorted(p.name for p in FIXTURES.glob("s2_derived_*.json"))
    assert len(names) == 16
    for name in names:
        doc = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
        assert (FIXTURES / doc["_derived_from"]).is_file(), name
        assert doc.get("_changed"), name
        assert name in readme and doc["_derived_from"] in readme, name
        derive(name)  # resolves without an error


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_real_and_synthetic_fixtures_are_listed_and_marked() -> None:
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for path in sorted(FIXTURES.glob("s2_gh_*.json")):
        assert path.name in readme, path.name
    for path in sorted(FIXTURES.glob("s2_synthetic_merge_*.json")):
        assert "_synthetic" in json.loads(path.read_text(encoding="utf-8")), path.name
        assert path.name in readme


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_real_fixtures_hold_no_credential() -> None:
    for path in FIXTURES.glob("s2_gh_*.json"):
        text = path.read_text(encoding="utf-8")
        for marker in ("ghp_", "github_pat_", "ghs_", "gho_", "BEGIN PRIVATE KEY"):
            assert marker not in text, (path.name, marker)


# --- BER-980 E19 redesign: the patch of a file (D-49) and the conversation of a pull request (D-54) -------------------


@pytest.mark.rule("D-49")
def test_pull_files_keep_the_patch_and_none_when_github_sends_none() -> None:
    patch = "@@ -1 +1 @@\n-a\n+b"
    transport = FakeTransport()
    transport.script(
        "GET",
        BASE,
        (
            200,
            [
                {"filename": "a.ts", "additions": 1, "deletions": 1, "patch": patch},
                {"filename": "big.bin", "additions": 0, "deletions": 0},  # large or binary: GitHub sends no patch
                {"filename": "x.ts", "additions": 0, "deletions": 0, "patch": 7},
            ],
        ),
    )
    files = call(GitHubClient(transport, CFG).pull_files("berek", 1))
    assert [f.patch for f in files] == [patch, None, None]
    assert gh.PrFile("a.ts", None, 1, 0).patch is None


@pytest.mark.rule("D-49")
def test_real_files_answers_still_parse_with_their_patches() -> None:
    store = GhStore.real()
    client, _, _ = real_client(store)
    for (repo, number) in REAL:
        files = call(client.pull_files(repo, number))
        raw = store.files[(repo, number)]
        assert [f.patch for f in files] == [x.get("patch") if isinstance(x.get("patch"), str) else None for x in raw]


def _conversation_store(issue: list, review: list, reviews: list):
    from _mi_issue_forge_github_fakes import GhStore

    store = GhStore.real().happy("mi-bolt", 431)
    store.conversation_raw[("mi-bolt", 431)] = {"issue_comments": issue, "review_comments": review, "reviews": reviews}
    return store


@pytest.mark.rule("D-54")
def test_github_pr_conversation_pages_three_lists() -> None:
    from _mi_issue_forge_github_fakes import raw_comment

    issue = [raw_comment("anna", f"c{i}", html_url=f"i{i}") for i in range(PAGE_FULL + 5)]  # 2 pages
    review = [raw_comment("bela", f"r{i}") for i in range(PAGE_FULL)]  # exactly 1 full page: asks once more
    reviews = [dict(raw_comment(None, "three"), submitted_at="2026-10-20T10:02:00Z", created_at=None)]
    client, wire, _ = real_client(_conversation_store(issue, review, reviews))
    found = call(client.pr_conversation("mi-bolt", 431))
    assert [c.body for c in found] == [f"c{i}" for i in range(PAGE_FULL + 5)] + [f"r{i}" for i in range(PAGE_FULL)] + ["three"]
    assert found[0].author == "anna" and found[0].html_url == "i0" and found[0].created_at == "2026-10-20T10:00:00Z"
    assert (found[-1].author, found[-1].created_at) == (None, "2026-10-20T10:02:00Z")  # a review: submitted_at; deleted user
    root = f"{BASE}/mi-bolt"
    assert [r["url"] for r in wire.requests] == [
        f"{root}/issues/431/comments?per_page=100&page=1",
        f"{root}/issues/431/comments?per_page=100&page=2",
        f"{root}/pulls/431/comments?per_page=100&page=1",
        f"{root}/pulls/431/comments?per_page=100&page=2",
        f"{root}/pulls/431/reviews?per_page=100&page=1",
    ]


@pytest.mark.rule("D-54")
def test_pr_conversation_reads_only_with_get_under_the_repository() -> None:
    from _mi_issue_forge_github_fakes import raw_comment

    client, wire, _ = real_client(_conversation_store([raw_comment("anna", "hi")], [], []))
    call(client.pr_conversation("mi-bolt", 431))
    assert set(wire.methods) == {"GET"}
    assert all(r["url"].startswith(f"{BASE}/mi-bolt/") for r in wire.requests)
    assert all(r["headers"]["Authorization"] == "Bearer " + CFG.github_token_placeholder for r in wire.requests)


@pytest.mark.rule("D-54")
def test_pr_conversation_with_empty_lists_and_bodiless_reviews() -> None:
    client, wire, _ = real_client(_conversation_store([], [], []))
    assert call(client.pr_conversation("mi-bolt", 431)) == []
    assert wire.methods == ["GET", "GET", "GET"]
    transport = FakeTransport()
    transport.script("GET", BASE, (200, []), (200, []), (200, [{"user": {"login": "bela"}, "submitted_at": "t", "body": None}]))
    found = call(GitHubClient(transport, CFG).pr_conversation("berek", 3))
    assert [(c.author, c.body, c.created_at, c.html_url) for c in found] == [("bela", "", "t", "")]


@pytest.mark.rule("D-54")
def test_pr_conversation_beyond_the_cap_is_an_error_not_a_partial_list() -> None:
    transport = FakeTransport()
    full = [{"user": {"login": "a"}, "created_at": "t", "body": "x", "html_url": "u"}] * PAGE_FULL
    transport.script("GET", BASE, *[(200, full)] * gh.CONVERSATION_MAX_PAGES)
    with pytest.raises(GitHubError, match="pages of conversation"):
        call(GitHubClient(transport, CFG).pr_conversation("berek", 1))
    assert len(transport.requests) == gh.CONVERSATION_MAX_PAGES


@pytest.mark.rule("D-54")
@pytest.mark.parametrize(
    "answer, exc",
    [((404, {"message": "Not Found"}), GitHubNotFound), ((500, "boom"), GitHubError), ((403, {"message": "rate"}), GitHubError)],
)
def test_pr_conversation_errors_raise_for_the_optional_caller(answer, exc) -> None:
    transport = FakeTransport()
    transport.script("GET", BASE, answer)
    with pytest.raises(exc):
        call(GitHubClient(transport, CFG).pr_conversation("berek", 1))


@pytest.mark.rule("D-54")
def test_pr_conversation_rejects_a_surprising_answer_and_a_bad_repository() -> None:
    for answer in ({"message": "x"}, [1]):
        transport = FakeTransport()
        transport.script("GET", BASE, (200, answer))
        with pytest.raises(GitHubError):
            call(GitHubClient(transport, CFG).pr_conversation("berek", 1))
    transport = FakeTransport()
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).pr_conversation("../x", 1))
    assert transport.requests == []


@pytest.mark.rule("D-54")
def test_pr_conversation_logs_only_the_kind_and_the_status() -> None:
    from _mi_issue_forge_github_fakes import raw_comment

    logged: list = []
    client, _, _ = real_client(_conversation_store([raw_comment("anna", "secret text")], [], []))
    client.log = lambda event, **kw: logged.append((event, kw))
    call(client.pr_conversation("mi-bolt", 431))
    assert logged == [("mi_issue_forge_github_call", {"method": "GET", "path_kind": "pr_conversation", "status": 200})] * 3


@pytest.mark.rule("D-54")
def test_fake_github_hands_over_the_configured_conversation() -> None:
    from _mi_issue_forge_github_fakes import FakeGitHub, ghc

    store = GhStore.real().happy("mi-bolt", 431)
    store.conversations[("mi-bolt", 431)] = [ghc("anna", "one")]
    assert call(FakeGitHub(store).pr_conversation("mi-bolt", 431)) == [ghc("anna", "one")]


# --- BER-985 D-71: the reads of the code-changes check -----------------------------------------------------------------

DRIFT_FEATURE_FLAGS = "templates/plan/shared/feature-flags.ts"


def drift_client(**kw):
    from _mi_issue_forge_github_fakes import add_drift_data

    store = add_drift_data(GhStore())
    client, wire, _ = real_client(store)
    return client, wire, store


@pytest.mark.rule("D-71")
def test_branch_head_compare_file_text_parse_the_recorded_answers() -> None:
    import base64

    from _mi_issue_forge_github_fakes import DRIFT_HEAD

    client, wire, _ = drift_client()
    assert call(client.branch_head("agent-native", "main")) == DRIFT_HEAD
    compared = call(client.compare("agent-native", "02570dca", DRIFT_HEAD))
    assert compared.status == "ahead" and compared.truncated is False and len(compared.files) == 25
    assert compared.files[0] == gh.CompareFile(
        ".changeset/fixed-model-note-number-locale.md", None, "added", "5d17f91f20773f28b461026298aec3de9c4d9136"
    )
    text = call(client.file_text("agent-native", DRIFT_FEATURE_FLAGS, DRIFT_HEAD))
    assert text.gone is False and text.too_large is False and 'key: "planReadMode"' in (text.text or "")
    urls = [r["url"] for r in wire.requests]
    assert urls == [
        f"{BASE}/agent-native/commits/main",
        f"{BASE}/agent-native/compare/02570dca...{DRIFT_HEAD}",
        f"{BASE}/agent-native/contents/{DRIFT_FEATURE_FLAGS}?ref={DRIFT_HEAD}",
    ]
    assert set(wire.methods) == {"GET"}
    # the recorded window holds the real lines where it is not blank: the whole real file decodes to the same text there
    real = json.loads((FIXTURES / "s2_gh_contents_agentnative_feature_flags.json").read_text(encoding="utf-8"))
    whole = base64.b64decode(real["content"]).decode("utf-8").split("\n")
    shown = (text.text or "").split("\n")
    assert len(shown) == len(whole) and [l for l in shown if l] and all(a in ("", b) for a, b in zip(shown, whole))


@pytest.mark.rule("D-71")
def test_file_text_gone_too_large_and_wrong_shapes() -> None:
    from _mi_issue_forge_github_fakes import DRIFT_HEAD

    client, _wire, store = drift_client()
    assert call(client.file_text("agent-native", "no/such/file.ts", DRIFT_HEAD)) == gh.FileText(None, gone=True)  # 404
    for body in ([{"name": "a"}], {"type": "symlink"}, {"type": "submodule"}):  # a directory, a link, a submodule
        transport = FakeTransport()
        transport.script("GET", BASE, (200, body))
        assert call(GitHubClient(transport, CFG).file_text("agent-native", "p", "r")) == gh.FileText(None, gone=True)
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"type": "file", "encoding": "none", "content": "", "size": 2_000_000}))
    assert call(GitHubClient(transport, CFG).file_text("agent-native", "p", "r")) == gh.FileText(None, too_large=True)
    for body in ({"type": "file", "encoding": "base64", "content": 5}, {"type": "file", "encoding": "utf-8", "content": "x"}):
        transport = FakeTransport()
        transport.script("GET", BASE, (200, body))
        with pytest.raises(GitHubError):
            call(GitHubClient(transport, CFG).file_text("agent-native", "p", "r"))
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"type": "file", "encoding": "base64", "content": "!!notbase64"}))
    with pytest.raises(GitHubError):
        call(GitHubClient(transport, CFG).file_text("agent-native", "p", "r"))
    # bytes that are not UTF-8 are read with replacement characters: one binary file does not spoil the check
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"type": "file", "encoding": "base64", "content": "/9j/"}))
    assert call(GitHubClient(transport, CFG).file_text("agent-native", "p", "r")).text is not None


@pytest.mark.rule("D-71")
def test_file_text_quotes_the_path_and_the_ref() -> None:
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"type": "file", "encoding": "base64", "content": "eA=="}))
    assert call(GitHubClient(transport, CFG).file_text("agent-native", "dir with space/a#b?.ts", "feature/x")).text == "x"
    assert transport.requests[0]["url"] == f"{BASE}/agent-native/contents/dir%20with%20space/a%23b%3F.ts?ref=feature%2Fx"


@pytest.mark.rule("D-92")
def test_safe_repo_path_table() -> None:
    safe = ["a/b.py", ".github/workflows/ci.yml", "src/x-y_z@2.ts", "dir with space/a.ts", "a..b/c", "..a/b", "a/b.."]
    unsafe = [
        "", "/etc/passwd", "../x", "a/../b", "a/./b", "a//b", "a/", "a\\b", "a%2e%2e/b", "a\nb", "a\u202eb", "a\x7fb", "..", ".",
        "a/..", "a\tb", "a\u2028b", "a\u200bb",
    ]
    assert all(gh.safe_repo_path(p) for p in safe)
    assert not any(gh.safe_repo_path(p) for p in unsafe)
    assert all(gh.safe_repo_name(n) for n in ("mi-bolt", "a.b", "...", ".github"))
    assert not any(gh.safe_repo_name(n) for n in ("", ".", "..", "a/b", "x%2Fy", "mi-bolt\n", "a b"))


@pytest.mark.rule("D-92")
def test_file_text_refuses_an_unsafe_path_before_any_request() -> None:
    transport = FakeTransport()
    client = GitHubClient(transport, CFG)
    for bad in ("../../etc/passwd", "a/../b", "/abs", "a//b", "a%2e%2e/b", "a\\b", "a\nb", ""):
        with pytest.raises(ValueError):
            call(client.file_text("agent-native", bad, "main"))
    assert transport.requests == []


@pytest.mark.rule("D-92")
def test_repo_and_sha_checks_are_full_matches() -> None:
    """A ``$`` anchor matches before a final line break, so ``mi-bolt\\n`` and a sha with a trailing line break got through."""
    transport = FakeTransport()
    client = GitHubClient(transport, CFG)
    with pytest.raises(ValueError):
        call(client.pull("mi-bolt\n", 1))
    for bad_sha in ("a" * 40 + "\n", "a" * 40 + " "):
        with pytest.raises(ValueError):
            call(client.workflow_runs("mi-bolt", bad_sha))
        with pytest.raises(ValueError):
            call(client.compare("mi-bolt", bad_sha, "b" * 40))
        with pytest.raises(ValueError):
            call(client.compare_behind("mi-bolt", "main", bad_sha))
        with pytest.raises(ValueError):
            call(client.merge_pull("mi-bolt", 1, bad_sha, "merge"))
    assert transport.requests == []


@pytest.mark.rule("D-71")
def test_branch_head_quotes_the_branch_name_and_keeps_its_slashes() -> None:
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"sha": "a" * 40}))
    assert call(GitHubClient(transport, CFG).branch_head("agent-native", "release/v 1#2")) == "a" * 40
    assert transport.requests[0]["url"] == f"{BASE}/agent-native/commits/release/v%201%232"


@pytest.mark.rule("D-71")
def test_compare_marks_a_full_list_as_possibly_cut_short_and_rejects_surprises() -> None:
    entries = [{"filename": f"f{i}.ts", "status": "modified"} for i in range(300)]  # GitHub's own cap of a comparison's list
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"status": "ahead", "files": entries}))
    full = call(GitHubClient(transport, CFG).compare("agent-native", "a" * 7, "b" * 40))
    assert full.truncated is True
    transport.script("GET", BASE, (200, {"status": "identical", "files": []}))
    assert call(GitHubClient(transport, CFG).compare("agent-native", "a" * 7, "b" * 40)).truncated is False
    renamed = {"status": "ahead", "files": [{"filename": "n.ts", "previous_filename": "o.ts", "status": "renamed"}]}
    transport.script("GET", BASE, (200, renamed))
    assert call(GitHubClient(transport, CFG).compare("agent-native", "a" * 7, "b" * 40)).files == (
        gh.CompareFile("n.ts", "o.ts", "renamed"),
    )
    for body in ([], {"files": []}, {"status": "ahead"}, {"status": "ahead", "files": [1]}):
        transport.script("GET", BASE, (200, body))
        with pytest.raises(GitHubError):
            call(GitHubClient(transport, CFG).compare("agent-native", "a" * 7, "b" * 40))
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).compare("agent-native", "../x", "b" * 40))
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).compare("agent-native", "a" * 7, "main"))


@pytest.mark.rule("D-71")
@pytest.mark.parametrize("answer, exc", [((404, {"message": "Not Found"}), GitHubNotFound), ((502, "bad gateway"), GitHubError)])
def test_branch_head_and_compare_errors_raise(answer, exc) -> None:
    for name, args in (("branch_head", ("agent-native", "main")), ("compare", ("agent-native", "a" * 7, "b" * 40))):
        transport = FakeTransport()
        transport.script("GET", BASE, answer)
        with pytest.raises(exc):
            call(getattr(GitHubClient(transport, CFG), name)(*args))
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"sha": "not a sha"}))
    with pytest.raises(GitHubError):
        call(GitHubClient(transport, CFG).branch_head("agent-native", "main"))


@pytest.mark.rule("D-71")
def test_drift_reads_log_only_the_kind_and_the_status() -> None:
    from _mi_issue_forge_github_fakes import DRIFT_HEAD

    logged: list = []
    client, _wire, _store = drift_client()
    client.log = lambda event, **kw: logged.append((event, kw))
    call(client.branch_head("agent-native", "main"))
    call(client.compare("agent-native", "02570dca", DRIFT_HEAD))
    call(client.file_text("agent-native", DRIFT_FEATURE_FLAGS, DRIFT_HEAD))
    call(client.file_text("agent-native", "gone.ts", DRIFT_HEAD))
    assert logged == [
        ("mi_issue_forge_github_call", {"method": "GET", "path_kind": "branch_head", "status": 200}),
        ("mi_issue_forge_github_call", {"method": "GET", "path_kind": "compare", "status": 200}),
        ("mi_issue_forge_github_call", {"method": "GET", "path_kind": "file_text", "status": 200}),
        ("mi_issue_forge_github_call", {"method": "GET", "path_kind": "file_text", "status": 404}),
    ]


@pytest.mark.no_rule("GitHub client plumbing (headers, paging, parsing, fakes, fixtures)")
def test_fake_github_has_the_drift_reads_of_the_client() -> None:
    for name in ("branch_head", "compare", "file_text"):
        assert callable(getattr(FakeGitHub(GhStore()), name)) and callable(getattr(GitHubClient, name))


# --- BER-985 D-84: how far a pull request is behind its base ---------------------------------------------------------------------


@pytest.mark.rule("D-84")
def test_compare_behind_reads_behind_by() -> None:
    sha = "a1b2c3d4" * 5
    records: list[tuple[str, dict]] = []
    client, wire, store = real_client(log=lambda event, **fields: records.append((event, fields)))
    store.behind[("mi-bolt", sha)] = 4
    assert call(client.compare_behind("mi-bolt", "main", sha)) == 4
    assert [r["url"] for r in wire.requests] == [f"{BASE}/mi-bolt/compare/main...{sha}?per_page=1"]
    assert wire.requests[0]["method"] == "GET" and wire.requests[0]["json"] is None
    assert records == [("mi_issue_forge_github_call", {"method": "GET", "path_kind": "compare", "status": 200})]
    # a head that is not behind is 0, not an error
    assert call(client.compare_behind("mi-bolt", "main", "b" * 40)) == 0


@pytest.mark.rule("D-84")
def test_compare_behind_quotes_the_base() -> None:
    sha = "a1b2c3d4" * 5
    client, wire, _ = real_client()
    call(client.compare_behind("mi-bolt", "release/2026 10", sha))
    assert wire.requests[0]["url"] == f"{BASE}/mi-bolt/compare/release/2026%2010...{sha}?per_page=1"


@pytest.mark.rule("D-84")
@pytest.mark.parametrize("answer", [{"behind_by": "3"}, {}, {"behind_by": -1}, {"behind_by": True}, {"behind_by": 2.5}, ["behind_by"]])
def test_compare_behind_odd_answer_raises(answer) -> None:
    sha = "a1b2c3d4" * 5
    transport = FakeTransport()
    transport.script("GET", f"{BASE}/mi-bolt/compare/main...{sha}?per_page=1", (200, answer))
    with pytest.raises(GitHubError):
        call(GitHubClient(transport, CFG).compare_behind("mi-bolt", "main", sha))
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).compare_behind("mi-bolt", "main", "not a sha"))
    assert len(transport.requests) == 1  # the bad sha asked nothing


@pytest.mark.rule("D-84")
def test_compare_behind_a_refusal_is_a_github_error() -> None:
    sha = "a1b2c3d4" * 5
    client, _wire, store = real_client()
    store.compare_fail.add(("mi-bolt", sha))
    with pytest.raises(GitHubError) as info:
        call(client.compare_behind("mi-bolt", "main", sha))
    assert info.value.status == 503


# --- BER-985 D-91: the program's own queue: the update call and the reads that vouch for its result ---------------------------

SHA_R = "1" * 40


@pytest.mark.rule("D-91")
def test_update_branch_puts_only_expected_head_sha() -> None:
    records: list[tuple[str, dict]] = []
    transport = FakeTransport()
    transport.script("PUT", BASE, (202, {"message": "Updating pull request branch.", "url": "https://api.github.com/x"}))
    result = call(GitHubClient(transport, CFG, log=lambda event, **f: records.append((event, f))).update_branch("mi-bolt", 431, SHA_R))
    (request,) = transport.requests
    assert request["method"] == "PUT" and request["url"] == f"{BASE}/mi-bolt/pulls/431/update-branch"
    assert request["json"] == {"expected_head_sha": SHA_R}
    assert request["headers"] == {**GitHubClient(transport, CFG).headers(), "Content-Type": "application/json"}
    assert (result.status, result.accepted, result.message) == (202, True, "Updating pull request branch.")
    assert records == [("mi_issue_forge_github_call", {"method": "PUT", "path_kind": "update_branch", "status": 202})]


@pytest.mark.rule("D-91")
@pytest.mark.parametrize(
    "status, body, text",
    [
        (403, {"message": "Resource not accessible by personal access token"}, "Resource not accessible by personal access token"),
        (404, {"message": "Not Found"}, "Not Found"),
        (422, {"message": "Validation Failed", "errors": ["expected head sha didn't match current head ref."]}, "Validation Failed"),
        (500, "<html>boom</html>", "<html>boom</html>"),
        (200, {"message": "odd"}, "odd"),  # only the documented 202 counts as accepted
    ],
)
def test_update_branch_never_raises_on_a_status(status, body, text) -> None:
    transport = FakeTransport()
    transport.script("PUT", BASE, (status, body))
    result = call(GitHubClient(transport, CFG).update_branch("mi-bolt", 431, SHA_R))
    assert (result.status, result.accepted, result.message) == (status, False, text)


@pytest.mark.rule("D-91")
def test_update_branch_message_is_cut_to_200() -> None:
    transport = FakeTransport()
    transport.script("PUT", BASE, (422, {"message": "x" * 500}))
    assert len(call(GitHubClient(transport, CFG).update_branch("mi-bolt", 431, SHA_R)).message) == 200


@pytest.mark.rule("D-91")
def test_update_branch_transport_error_propagates() -> None:
    class Down:
        async def request(self, *a, **k):
            raise clients.TransportError("down")

    with pytest.raises(clients.TransportError):
        call(GitHubClient(Down(), CFG).update_branch("mi-bolt", 431, SHA_R))


@pytest.mark.rule("D-91")
def test_update_branch_checks_repo_and_sha_first() -> None:
    transport = FakeTransport()
    client = GitHubClient(transport, CFG)
    for repo, sha in (("..", SHA_R), ("mi-bolt/x", SHA_R), ("mi-bolt", "nope"), ("mi-bolt", SHA_R + "\n"), ("mi-bolt", "")):
        with pytest.raises(ValueError):
            call(client.update_branch(repo, 431, sha))
    assert transport.requests == []


@pytest.mark.rule("D-91")
def test_commit_parents_reads_the_git_commit() -> None:
    parent_b = "2" * 40
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"sha": "d" * 40, "parents": [{"sha": SHA_R, "url": "u"}, {"sha": parent_b}]}))
    assert call(GitHubClient(transport, CFG).commit_parents("mi-bolt", "d" * 40)) == (SHA_R, parent_b)
    assert transport.requests[0]["url"] == f"{BASE}/mi-bolt/git/commits/{'d' * 40}"
    assert transport.requests[0]["method"] == "GET" and transport.requests[0]["json"] is None
    for body in ({"parents": [{"sha": "x"}]}, {"parents": "no"}, {}, [], {"parents": [{"sha": SHA_R + "\n"}]}, {"parents": [None]}):
        transport = FakeTransport()
        transport.script("GET", BASE, (200, body))
        with pytest.raises(GitHubError):
            call(GitHubClient(transport, CFG).commit_parents("mi-bolt", "d" * 40))
    with pytest.raises(ValueError):
        call(GitHubClient(transport, CFG).commit_parents("mi-bolt", "d" * 40 + "\n"))


@pytest.mark.rule("D-91")
def test_on_branch_is_true_only_for_behind_by_zero() -> None:
    sha = "b" * 40
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"behind_by": 0, "ahead_by": 3}), (200, {"behind_by": 2, "ahead_by": 0}),
                     (200, {"behind_by": 1, "ahead_by": 0}))
    client = GitHubClient(transport, CFG)
    assert call(client.on_branch("mi-bolt", sha, "release/2026 10")) is True
    assert call(client.on_branch("mi-bolt", sha, "main")) is False
    assert call(client.on_branch("mi-bolt", sha, "main")) is False  # one commit the branch lacks is already not on it
    assert transport.requests[0]["url"] == f"{BASE}/mi-bolt/compare/{sha}...release/2026%2010?per_page=1"
    for body in ({"behind_by": "0"}, {}, {"behind_by": -1}, {"behind_by": True}, {"ahead_by": 0}, []):
        transport = FakeTransport()
        transport.script("GET", BASE, (200, body))
        with pytest.raises(GitHubError):
            call(GitHubClient(transport, CFG).on_branch("mi-bolt", sha, "main"))


@pytest.mark.rule("D-91")
def test_compare_keeps_blob_sha_merge_base_and_counts() -> None:
    body = {
        "status": "diverged", "ahead_by": 2, "behind_by": 3, "merge_base_commit": {"sha": "a" * 40},
        "files": [
            {"filename": "a.py", "status": "modified", "sha": "c" * 40},
            {"filename": "b.py", "previous_filename": "old.py", "status": "renamed", "sha": "d" * 40},
            {"filename": "gone.py", "status": "removed"},
        ],
    }
    transport = FakeTransport()
    transport.script("GET", BASE, (200, body))
    found = call(GitHubClient(transport, CFG).compare("mi-bolt", "1" * 40, "2" * 40))
    assert (found.merge_base, found.ahead_by, found.behind_by, found.truncated) == ("a" * 40, 2, 3, False)
    assert found.files == (
        gh.CompareFile("a.py", None, "modified", "c" * 40),
        gh.CompareFile("b.py", "old.py", "renamed", "d" * 40),
        gh.CompareFile("gone.py", None, "removed", None),
    )
    # an answer without the new fields keeps working (the drift reads): the fields are None
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"status": "ahead", "files": [{"filename": "a.py", "status": "added"}]}))
    plain = call(GitHubClient(transport, CFG).compare("mi-bolt", "1" * 40, "2" * 40))
    assert (plain.merge_base, plain.ahead_by, plain.behind_by) == (None, None, None) and plain.files[0].sha is None
    # a bad count is None, not an error
    transport = FakeTransport()
    transport.script("GET", BASE, (200, {"status": "ahead", "files": [], "ahead_by": "2", "behind_by": True, "merge_base_commit": "x"}))
    odd = call(GitHubClient(transport, CFG).compare("mi-bolt", "1" * 40, "2" * 40))
    assert (odd.merge_base, odd.ahead_by, odd.behind_by) == (None, None, None)


@pytest.mark.rule("D-91")
def test_fake_github_and_the_wire_serve_a_simulated_update() -> None:
    """The fakes: ``simulate_update`` writes the merge commit, its parents and the three comparisons; the real client reads
    them over the wire fake, and the fake client records its calls like the client's."""
    from _mi_issue_forge_github_fakes import UPDATE_BASE_TIP, UPDATE_MERGE_BASE, UPDATE_NEW_HEAD, blob, simulate_update

    store = GhStore().happy()
    reviewed = store.prs[("mi-bolt", 431)]["head"]["sha"]
    new = simulate_update(store, "mi-bolt", 431)
    assert new == UPDATE_NEW_HEAD and store.prs[("mi-bolt", 431)]["head"]["sha"] == new
    client, wire, _ = real_client(store)
    assert call(client.commit_parents("mi-bolt", new)) == (reviewed, UPDATE_BASE_TIP)
    assert call(client.on_branch("mi-bolt", UPDATE_BASE_TIP, "main")) is True
    added = call(client.compare("mi-bolt", reviewed, new))
    gained = call(client.compare("mi-bolt", reviewed, UPDATE_BASE_TIP))
    own = call(client.compare("mi-bolt", UPDATE_BASE_TIP, reviewed))
    assert added.merge_base == reviewed and added.behind_by == 0 and added.files == gained.files
    assert gained.merge_base == UPDATE_MERGE_BASE and [f.filename for f in own.files] == ["src/pr-change.py"]
    assert gained.files[0].sha == blob("docs/base-change.md")
    # the update call itself: refused unless allowed
    fake = FakeGitHub(store)
    with pytest.raises(AssertionError):
        call(fake.update_branch("mi-bolt", 431, new))
    store.allow_update = True
    assert call(fake.update_branch("mi-bolt", 431, new)).accepted is True
    assert store.update_calls == [("mi-bolt", 431, new)]
    call(client.update_branch("mi-bolt", 431, new))
    assert store.update_calls[-1] == ("mi-bolt", 431, new) and wire.methods[-1] == "PUT"
    # an unknown commit is a 404; a failing read is a 503
    with pytest.raises(GitHubNotFound):
        call(client.commit_parents("mi-bolt", "9" * 40))
    store.vouch_fail |= {"commit_parents", "on_branch", "compare"}
    for coro in (client.commit_parents("mi-bolt", new), client.on_branch("mi-bolt", UPDATE_BASE_TIP, "main"), client.compare("mi-bolt", reviewed, new)):
        with pytest.raises(GitHubError) as info:
            call(coro)
        assert info.value.status == 503


@pytest.mark.rule("D-91")
def test_fake_github_mirrors_the_new_client_methods() -> None:
    for name in ("commit_parents", "on_branch", "update_branch"):
        assert callable(getattr(FakeGitHub(GhStore()), name)) and callable(getattr(GitHubClient, name))
