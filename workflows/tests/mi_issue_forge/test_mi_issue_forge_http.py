"""Header shapes per credential, URL encoding, GraphQL error mapping, the real transport."""

from __future__ import annotations

import asyncio
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from _mi_issue_forge_fakes import OTHER_HUMAN_ID, PIXI_ID, PORTA_BASE, FakeTransport, load_fixture, make_cfg

import mi_issue_forge.clients as http

CFG = make_cfg()


def call(coro):
    return asyncio.run(coro)


def ok(data):
    return 200, {"data": data}


def linear(cfg=CFG, transport=None):
    transport = transport or FakeTransport()
    return LinearHolder(transport, http.LinearClient(transport, cfg))


class LinearHolder:
    def __init__(self, transport, client):
        self.transport = transport
        self.client = client


# --- headers ---------------------------------------------------------------------------------


def test_app_inject_sends_no_authorization_header() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"teams": {"nodes": []}}))
    call(h.client.teams(["BER"]))
    headers = h.transport.requests[0]["headers"]
    assert "Authorization" not in headers and headers["Content-Type"] == "application/json"


def test_app_bearer_placeholder_sends_bearer_name(monkeypatch) -> None:
    cfg = make_cfg(linear_app_auth="bearer_placeholder")
    monkeypatch.setenv(cfg.linear_app_token_placeholder, cfg.linear_app_token_placeholder)
    h = linear(cfg)
    h.transport.script("POST", CFG.linear_api_url, ok({"teams": {"nodes": []}}))
    call(h.client.teams(["BER"]))
    assert h.transport.requests[0]["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_LINEAR_APP_TOKEN"


def test_prompt_comment_is_written_as_the_app_without_a_personal_key(monkeypatch) -> None:
    monkeypatch.delenv("MI_ISSUE_FORGE_LINEAR_USER_KEY", raising=False)
    h = linear()
    h.transport.script(
        "POST",
        CFG.linear_api_url,
        ok({"commentCreate": {"success": True, "comment": {"id": "c1", "createdAt": "2026-10-18T16:18:35.139Z", "user": {"id": "u1"}}}}),
    )
    created = call(h.client.create_comment("issue-1", "@pixi hi\n", prompt=True))
    sent = h.transport.requests[0]
    assert "Authorization" not in sent["headers"]  # the Console injects the app credential
    assert sent["json"]["operationName"] == "CreatePromptComment"
    assert sent["json"]["variables"] == {"issueId": "issue-1", "body": "@pixi hi\n"}
    assert (created.id, created.user_id) == ("c1", "u1")


def test_program_comment_uses_the_plain_operation() -> None:
    h = linear()
    h.transport.script(
        "POST",
        CFG.linear_api_url,
        ok({"commentCreate": {"success": True, "comment": {"id": "c2", "createdAt": "2026-10-18T16:18:35.139Z", "user": {"id": "u1"}}}}),
    )
    call(h.client.create_comment("issue-1", "text"))
    assert h.transport.requests[0]["json"]["operationName"] == "CreateComment"


def test_porta_sends_bearer_name(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/api/session/", (200, {"ok": True, "interrupted": False}))
    result = call(http.PortaClient(transport, CFG).interrupt("linear:i:c:c", "s1"))
    assert transport.requests[0]["url"] == f"{PORTA_BASE}/api/session/linear%3Ai%3Ac%3Ac/interrupt"
    assert transport.requests[0]["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_PORTA_KEY"
    assert result == http.InterruptResult(200, False, None)


def test_porta_base_url_is_the_full_dns_name() -> None:
    # The principal-JWT inject rule matches only the host berek-centaur-api-rs, and iron-proxy
    # matches hosts exactly, so the full name keeps the replace-mode key (Q3).
    assert CFG.porta_api_base_url == "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"


def test_porta_base_url_falls_back_to_the_environment_when_unset(monkeypatch) -> None:
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000/")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", "http://api:8000/api/session/", (200, {"ok": True, "interrupted": False}))
    call(http.PortaClient(transport, make_cfg(porta_api_base_url=None)).interrupt("linear:i:c:c", "s1"))
    assert transport.requests[0]["url"] == "http://api:8000/api/session/linear%3Ai%3Ac%3Ac/interrupt"


def test_porta_base_url_constant_wins_over_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", "https://alias.example/", (200, {"ok": True, "interrupted": True, "execution_id": "e"}))
    result = call(http.PortaClient(transport, make_cfg(porta_api_base_url="https://alias.example")).interrupt("linear:i:c:c", "s"))
    assert result == http.InterruptResult(200, True, "e")


def test_credential_missing_is_raised_before_sending(monkeypatch) -> None:
    monkeypatch.delenv("MI_ISSUE_FORGE_PORTA_KEY", raising=False)
    monkeypatch.delenv("MI_ISSUE_FORGE_LINEAR_APP_TOKEN", raising=False)
    monkeypatch.delenv("CENTAUR_API_URL", raising=False)
    bearer = linear(make_cfg(linear_app_auth="bearer_placeholder"))
    with pytest.raises(http.CredentialMissing, match="MI_ISSUE_FORGE_LINEAR_APP_TOKEN"):
        bearer.client.ensure_credential()
    with pytest.raises(http.CredentialMissing, match="MI_ISSUE_FORGE_LINEAR_APP_TOKEN"):
        call(bearer.client.create_comment("i", "b", prompt=True))
    assert bearer.transport.requests == []
    app = linear()
    app.client.ensure_credential()  # inject mode needs no environment variable
    with pytest.raises(http.CredentialMissing, match="CENTAUR_API_URL"):
        call(http.PortaClient(FakeTransport(), make_cfg(porta_api_base_url=None)).interrupt("linear:i:c:c", "s"))
    with pytest.raises(http.CredentialMissing, match="MI_ISSUE_FORGE_PORTA_KEY"):
        call(http.PortaClient(FakeTransport(), CFG).interrupt("linear:i:c:c", "s"))


# --- GraphQL ---------------------------------------------------------------------------------------


def test_issue_core_reads_label_names_for_the_team_type_label_match() -> None:
    h = linear()
    issue = {
        "id": "i1", "identifier": "BER-1", "createdAt": "2026-10-18T10:00:00.000Z",
        "team": {"id": "t"}, "state": {"id": "s", "type": "triage", "name": "Triage"},
        "labels": {"nodes": [{"id": "l1", "name": "Bug"}, {"id": "l2"}]},
        "creator": None, "botActor": None, "delegate": None,
    }
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": issue}))
    core = call(h.client.issue_core("BER-1"))
    assert core.label_ids == {"l1", "l2"} and core.label_names == {"l1": "Bug"}
    assert "labels{nodes{id name}}" in http.ISSUE_CORE


def test_issue_core_reads_the_description_for_the_heading_check() -> None:
    h = linear()
    issue = {
        "id": "i1", "identifier": "BER-1", "createdAt": "2026-10-18T10:00:00.000Z",
        "team": {"id": "t"}, "state": {"id": "s", "type": "triage", "name": "Triage"},
        "labels": {"nodes": []}, "creator": None, "botActor": None, "delegate": None,
        "description": "## Summary\ntext",
    }
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": issue}), ok({"issue": {**issue, "description": None}}))
    assert call(h.client.issue_core("BER-1")).description == "## Summary\ntext"
    assert call(h.client.issue_core("BER-1")).description == ""
    assert " description}}" in http.ISSUE_CORE


def test_operation_name_and_variables_are_sent() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": None}))
    with pytest.raises(http.LinearError):
        call(h.client.issue_core("BER-1"))
    sent = h.transport.requests[0]["json"]
    assert sent["operationName"] == "IssueCore"
    assert sent["query"] == http.ISSUE_CORE and sent["variables"] == {"id": "BER-1"}
    assert h.transport.requests[0]["timeout"] == CFG.http_timeout_seconds


def test_every_document_names_its_operation() -> None:
    documents = {
        "Teams": http.TEAMS, "Labels": http.LABELS, "ListNew": http.LIST_NEW,
        "ListInProgress": http.LIST_IN_PROGRESS, "IssueCore": http.ISSUE_CORE,
        "IssueHistory": http.ISSUE_HISTORY, "IssueComments": http.ISSUE_COMMENTS,
        "SessionTerminal": http.SESSION_TERMINAL, "IssueByIdentifier": http.ISSUE_BY_IDENTIFIER,
        "UpdateLabels": http.UPDATE_LABELS, "SetState": http.SET_STATE,
        "CreateRelation": http.CREATE_RELATION, "CreateComment": http.CREATE_COMMENT,
        "CreatePromptComment": http.CREATE_PROMPT_COMMENT,
    }
    for name, document in documents.items():
        assert document.split("(")[0].split()[-1] == name
        assert document.count("{") == document.count("}"), name
    assert http.CREATE_COMMENT.replace("CreateComment", "X") == http.CREATE_PROMPT_COMMENT.replace(
        "CreatePromptComment", "X"
    )


def _activity(second, typename, body=None, user=None, signal=None):
    content = {"__typename": typename} | ({"body": body} if body is not None else {})
    return {
        "createdAt": f"2026-10-19T20:00:{second:02d}.000Z",
        "signal": signal,
        "user": {"id": user} if user else None,
        "content": content,
    }


def _page(nodes, cursor=None, status="complete"):
    info = {"hasNextPage": cursor is not None, "endCursor": cursor}
    return ok({"agentSession": {"id": "s1", "status": status, "activities": {"pageInfo": info, "nodes": nodes}}})


def test_session_terminal_reads_all_pages() -> None:
    h = linear()
    first = [
        _activity(1, "AgentActivityThoughtContent", user=PIXI_ID),
        _activity(2, "AgentActivityResponseContent", "Type: Bug", PIXI_ID),
        _activity(3, "AgentActivityPromptContent", "why?", OTHER_HUMAN_ID),
    ]
    second = [
        _activity(4, "AgentActivityThoughtContent", user=PIXI_ID),
        _activity(5, "AgentActivityResponseContent", "Because.", PIXI_ID),
    ]
    h.transport.script("POST", CFG.linear_api_url, _page(first, "c1"), _page(second))
    s = call(h.client.session_terminal("s1"))
    assert (s.id, s.status, s.terminal_kind, s.terminal_body) == ("s1", "complete", "response", "Type: Bug")
    variables = [r["json"]["variables"] for r in h.transport.requests]
    assert variables == [{"id": "s1", "after": None}, {"id": "s1", "after": "c1"}]


def test_session_terminal_too_many_pages_raises() -> None:
    h = linear()
    page = _page([_activity(1, "AgentActivityThoughtContent")], "c")
    h.transport.script("POST", CFG.linear_api_url, *[page] * http.MAX_PAGES)
    with pytest.raises(http.LinearError, match="too many activities"):
        call(h.client.session_terminal("s1"))
    assert len(h.transport.requests) == http.MAX_PAGES


def test_session_terminal_missing_session_raises() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"agentSession": None}))
    with pytest.raises(http.LinearError, match="agent session not found"):
        call(h.client.session_terminal("s1"))


def test_session_terminal_parses_prompt_user_and_signal() -> None:
    fixture = load_fixture("synthetic_session_human_followup.json")
    nodes = fixture["data"]["agentSession"]["activities"]["nodes"]
    assert {n["content"]["__typename"] for n in nodes} >= {"AgentActivityThoughtContent", "AgentActivityActionContent"}
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, fixture))
    s = call(h.client.session_terminal("s1"))
    # The human prompt ends the closing burst, so the later answer to it is not read.
    assert (s.status, s.terminal_kind, s.terminal_body) == ("complete", "response", "Type: Bug")
    nodes[3]["signal"] = "stop"  # the same prompt as a Stop press is not a human message: read as before
    h.transport.script("POST", CFG.linear_api_url, (200, fixture))
    assert call(h.client.session_terminal("s1")).terminal_body == "Because it crashes."
    nodes[3]["signal"] = None
    nodes[3]["user"] = None  # no user counts as human
    h.transport.script("POST", CFG.linear_api_url, (200, fixture))
    assert call(h.client.session_terminal("s1")).terminal_body == "Type: Bug"


@pytest.mark.parametrize("status", [200, 400])
def test_input_error_maps_to_linear_input_error(status) -> None:
    fixture = load_fixture("p9_exclusive_error.json")
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (status, fixture["response"]))
    with pytest.raises(http.LinearInputError, match="not exclusive"):
        call(h.client.update_labels("issue-1", ["a"], []))
    assert h.transport.requests[0]["json"]["variables"] == {"id": "issue-1", "add": ["a"], "remove": []}


def test_swap_response_is_accepted() -> None:
    fixture = load_fixture("p9_swap_ok.json")
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, fixture["response"]))
    assert call(h.client.update_labels("issue-1", ["new"], ["old"])) == []  # the probe selected names, not ids


def test_other_errors_map_to_linear_error() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, {"errors": [{"message": "boom", "extensions": {"code": "INTERNAL"}}]}))
    with pytest.raises(http.LinearError) as caught:
        call(h.client.teams(["BER"]))
    assert not isinstance(caught.value, http.LinearInputError) and caught.value.message == "boom"
    h.transport.script("POST", CFG.linear_api_url, (502, "<html>bad gateway</html>"))
    with pytest.raises(http.LinearError) as caught:
        call(h.client.teams(["BER"]))
    assert caught.value.status == 502
    h.transport.script("POST", CFG.linear_api_url, (200, {"data": None}))
    with pytest.raises(http.LinearError):
        call(h.client.teams(["BER"]))


def test_issue_by_identifier_treats_not_found_as_missing() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, {"errors": [{"message": "Entity not found: Issue", "extensions": {"code": "INPUT_ERROR"}}]}))
    assert call(h.client.issue_by_identifier("BER-77")) is None
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": {"id": "i", "identifier": "BER-5", "createdAt": "2026-10-18T10:00:00.000Z", "state": {"type": "backlog"}}}))
    target = call(h.client.issue_by_identifier("BER-5"))
    assert (target.id, target.state_type) == ("i", "backlog")


def test_pagination_collects_every_page_and_flags_a_cut_off() -> None:
    def page(ids, more):
        return ok({"issues": {"pageInfo": {"hasNextPage": more, "endCursor": "c"}, "nodes": [{"id": i, "identifier": i} for i in ids]}})

    h = linear()
    h.transport.script("POST", CFG.linear_api_url, page(["a", "b"], True), page(["c"], False))
    refs = call(h.client.list_in_progress("team", ["f1"]))
    assert [r.id for r in refs] == ["a", "b", "c"]
    assert [r["json"]["variables"].get("after") for r in h.transport.requests] == [None, "c"]
    endless = linear()
    endless.transport.script("POST", CFG.linear_api_url, *[page(["x"], True)] * http.MAX_PAGES)
    with pytest.raises(http.LinearError):
        call(endless.client.list_in_progress("team", ["f1"]))


def test_comments_parse_the_probe_shape_and_keep_only_top_level() -> None:
    fixture = load_fixture("p2_comments_list.json")
    nodes = fixture["data"]["issue"]["comments"]["nodes"]
    nodes.append({**nodes[0], "id": "reply-1", "parentId": "bfb999f4-94bd-40ea-85d7-271633b834aa"})
    for n in nodes:
        n.setdefault("body", "text")
    payload = {"data": {"issue": {"comments": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}}}}
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, payload))
    comments, cut = call(h.client.issue_comments("issue"))
    assert cut is False
    assert [c.id for c in comments] == [
        "bfb999f4-94bd-40ea-85d7-271633b834aa",
        "6bf6c636-c89e-435e-bef1-ecc278db4123",
        "bcd28e85-ed83-4c21-99c7-d83f60ea434f",
    ]
    assert comments[0].session is None  # p1: the app comment opened no session
    assert comments[1].session.status == "active"


# --- thread key encoding and result parsing -------------------------------------------------------


def test_thread_key_is_url_encoded_with_empty_safe_set(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/", (200, {"ok": True, "interrupted": True, "execution_id": "e"}))
    call(http.PortaClient(transport, CFG).interrupt("linear:abc/def:c:ghi", "s1"))
    assert transport.requests[0]["url"] == f"{PORTA_BASE}/api/session/linear%3Aabc%2Fdef%3Ac%3Aghi/interrupt"


@pytest.mark.parametrize("status", [403, 404, 500])
def test_porta_errors_do_not_raise(monkeypatch, status) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/", (status, {"error": "caller is not authorized for this route"}))
    result = call(http.PortaClient(transport, CFG).interrupt("linear:i:c:c", "s"))
    assert result == http.InterruptResult(status, False, None)


# --- the real transport against a local server -------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        Handler.seen.append(
            {"path": self.path, "auth": self.headers.get("Authorization"), "body": self.rfile.read(length)}
        )
        if self.path == "/bad":
            payload, code = b'{"errors":[{"message":"x"}]}', 400
        elif self.path == "/text":
            payload, code = b"not json", 200
        else:
            payload, code = b'{"data":{"ok":true}}', 200
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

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


def test_urllib_transport_round_trip(server) -> None:
    transport = http.UrllibTransport()
    status, body = call(transport.request("POST", server + "/ok", {"Authorization": "tok", "Content-Type": "application/json"}, {"a": 1}, 5))
    assert (status, body) == (200, {"data": {"ok": True}})
    assert Handler.seen[0]["auth"] == "tok" and json.loads(Handler.seen[0]["body"]) == {"a": 1}
    assert call(transport.request("POST", server + "/bad", {}, {}, 5)) == (400, {"errors": [{"message": "x"}]})
    assert call(transport.request("POST", server + "/text", {}, {}, 5)) == (200, "not json")


def test_urllib_transport_raises_transport_error_on_network_failure(monkeypatch) -> None:
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(urllib.request, "_opener", None)
    with pytest.raises(http.TransportError):
        call(http.UrllibTransport().request("POST", "http://127.0.0.1:9/", {}, {}, 2))


def test_the_http_module_never_logs_or_prints() -> None:
    source = http.__file__
    text = open(source, encoding="utf-8").read()
    assert "print(" not in text and "import logging" not in text and ".log(" not in text
