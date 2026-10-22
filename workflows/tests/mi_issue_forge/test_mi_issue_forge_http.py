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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_app_inject_sends_no_authorization_header() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"teams": {"nodes": []}}))
    call(h.client.teams(["BER"]))
    headers = h.transport.requests[0]["headers"]
    assert "Authorization" not in headers and headers["Content-Type"] == "application/json"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_app_bearer_placeholder_sends_bearer_name(monkeypatch) -> None:
    cfg = make_cfg(linear_app_auth="bearer_placeholder")
    monkeypatch.setenv(cfg.linear_app_token_placeholder, cfg.linear_app_token_placeholder)
    h = linear(cfg)
    h.transport.script("POST", CFG.linear_api_url, ok({"teams": {"nodes": []}}))
    call(h.client.teams(["BER"]))
    assert h.transport.requests[0]["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_LINEAR_APP_TOKEN"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_program_comment_uses_the_plain_operation() -> None:
    h = linear()
    h.transport.script(
        "POST",
        CFG.linear_api_url,
        ok({"commentCreate": {"success": True, "comment": {"id": "c2", "createdAt": "2026-10-18T16:18:35.139Z", "user": {"id": "u1"}}}}),
    )
    call(h.client.create_comment("issue-1", "text"))
    assert h.transport.requests[0]["json"]["operationName"] == "CreateComment"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_porta_sends_bearer_name(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/api/session/", (200, {"ok": True, "interrupted": False}))
    result = call(http.PortaClient(transport, CFG).interrupt("linear:i:c:c", "s1"))
    assert transport.requests[0]["url"] == f"{PORTA_BASE}/api/session/linear%3Ai%3Ac%3Ac/interrupt"
    assert transport.requests[0]["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_PORTA_KEY"
    assert result == http.InterruptResult(200, False, None)


# --- the execution-result route -----------------------------------------------------------------------------------


EXEC_RESULT_URL = f"{PORTA_BASE}/api/session/linear%3Aissue-1%3Ac%3Acomment-1/execution-result"


def porta_result(monkeypatch, *responses):
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    transport = FakeTransport()
    transport.script("GET", f"{PORTA_BASE}/api/session/", *responses)
    result = call(http.PortaClient(transport, CFG).execution_result("linear:issue-1:c:comment-1", "agent-9"))
    return transport, result


@pytest.mark.rule("D-99")
def test_execution_result_asks_for_the_first_turn_of_the_session_with_the_bearer_name(monkeypatch) -> None:
    body = {
        "thread_key": "linear:issue-1:c:comment-1", "idempotency_key": "session-agent-9", "execution_id": "exe-2",
        "first_execution_id": "exe-1", "status": "completed", "completed_at": "2026-10-22T10:00:00Z",
        "result_text": "Type: Bug\n",
    }
    transport, result = porta_result(monkeypatch, (200, body))
    sent = transport.requests[0]
    assert sent["method"] == "GET" and sent["json"] is None
    # the colons of the thread key and the key are quoted; the key is session-{agentSessionId}
    assert sent["url"] == f"{EXEC_RESULT_URL}?idempotency_key=session-agent-9"
    assert sent["headers"] == {"Authorization": "Bearer MI_ISSUE_FORGE_PORTA_KEY"}
    assert sent["timeout"] == CFG.http_timeout_seconds
    assert result == http.ExecutionResult(200, "completed", "Type: Bug\n", "exe-2")  # the text is not trimmed or changed


@pytest.mark.rule("D-99")
def test_execution_result_quotes_a_session_id_that_is_not_url_safe(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("GET", f"{PORTA_BASE}/api/session/", (404, {"error": "no execution"}))
    call(http.PortaClient(transport, CFG).execution_result("linear:i:c:c", "a b&c"))
    assert transport.requests[0]["url"].endswith("/execution-result?idempotency_key=session-a%20b%26c")


@pytest.mark.rule("D-99")
@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, {"status": "running", "result_text": None, "execution_id": "e"}, http.ExecutionResult(200, "running", None, "e")),
        (200, {"status": "queued", "result_text": None}, http.ExecutionResult(200, "queued", None, None)),
        (200, {"status": "failed", "result_text": None, "execution_id": "e"}, http.ExecutionResult(200, "failed", None, "e")),
        (200, {"status": "cancelled", "result_text": None}, http.ExecutionResult(200, "cancelled", None, None)),
        (200, {"status": "completed", "result_text": None, "execution_id": "e"}, http.ExecutionResult(200, "completed", None, "e")),
        (200, {"status": "completed", "result_text": 7}, http.ExecutionResult(200, "completed", None, None)),
        (200, "not json", http.ExecutionResult(200, None, None, None)),
        (400, {"error": "blank key"}, http.ExecutionResult(400, None, None, None)),
        (403, {"error": "denied"}, http.ExecutionResult(403, None, None, None)),
        (404, {"error": "none"}, http.ExecutionResult(404, None, None, None)),
        (413, {"error": "too long: 2000000"}, http.ExecutionResult(413, None, None, None)),
        (503, {"error": "shutting down"}, http.ExecutionResult(503, None, None, None)),
    ],
)
def test_execution_result_maps_every_status_to_a_result_and_never_raises_for_http(monkeypatch, status, body, expected) -> None:
    _transport, result = porta_result(monkeypatch, (status, body))
    assert result == expected


@pytest.mark.rule("D-99")
def test_execution_result_raises_transport_error_for_a_network_failure(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")

    class Down:
        async def request(self, *args, **kwargs):
            raise http.TransportError("URLError")

    with pytest.raises(http.TransportError):
        call(http.PortaClient(Down(), CFG).execution_result("linear:i:c:c", "s"))


@pytest.mark.rule("D-99")
def test_execution_result_needs_the_credential_before_it_sends(monkeypatch) -> None:
    monkeypatch.delenv("MI_ISSUE_FORGE_PORTA_KEY", raising=False)
    monkeypatch.delenv("CENTAUR_API_URL", raising=False)
    transport = FakeTransport()
    with pytest.raises(http.CredentialMissing, match="MI_ISSUE_FORGE_PORTA_KEY"):
        call(http.PortaClient(transport, CFG).execution_result("linear:i:c:c", "s"))
    with pytest.raises(http.CredentialMissing, match="CENTAUR_API_URL"):
        call(http.PortaClient(transport, make_cfg(porta_api_base_url=None)).execution_result("linear:i:c:c", "s"))
    assert transport.requests == []


@pytest.mark.rule("D-99")
def test_the_interrupt_and_the_read_share_one_thread_key() -> None:
    assert http.prompt_thread_key("issue-1", "comment-1") == "linear:issue-1:c:comment-1"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_porta_base_url_is_the_full_dns_name() -> None:
    # The principal-JWT inject rule matches only the host berek-centaur-api-rs, and iron-proxy
    # matches hosts exactly, so the full name keeps the replace-mode key (Q3).
    assert CFG.porta_api_base_url == "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_porta_base_url_falls_back_to_the_environment_when_unset(monkeypatch) -> None:
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000/")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", "http://api:8000/api/session/", (200, {"ok": True, "interrupted": False}))
    call(http.PortaClient(transport, make_cfg(porta_api_base_url=None)).interrupt("linear:i:c:c", "s1"))
    assert transport.requests[0]["url"] == "http://api:8000/api/session/linear%3Ai%3Ac%3Ac/interrupt"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_porta_base_url_constant_wins_over_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", "https://alias.example/", (200, {"ok": True, "interrupted": True, "execution_id": "e"}))
    result = call(http.PortaClient(transport, make_cfg(porta_api_base_url="https://alias.example")).interrupt("linear:i:c:c", "s"))
    assert result == http.InterruptResult(200, True, "e")


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_operation_name_and_variables_are_sent() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": None}))
    with pytest.raises(http.LinearError):
        call(h.client.issue_core("BER-1"))
    sent = h.transport.requests[0]["json"]
    assert sent["operationName"] == "IssueCore"
    assert sent["query"] == http.ISSUE_CORE and sent["variables"] == {"id": "BER-1"}
    assert h.transport.requests[0]["timeout"] == CFG.http_timeout_seconds


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_every_document_names_its_operation() -> None:
    documents = {
        "Teams": http.TEAMS, "Labels": http.LABELS, "ListNew": http.LIST_NEW,
        "ListInProgress": http.LIST_IN_PROGRESS, "IssueCore": http.ISSUE_CORE,
        "GitAutomationStates": http.GIT_AUTOMATION_STATES, "IssueHistory": http.ISSUE_HISTORY, "IssueComments": http.ISSUE_COMMENTS,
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.rule("D-15")
def test_v5_with_nobody_in_the_thread_the_read_stops_on_the_page_with_the_newest_answer() -> None:
    """BER-980 V5: Linear returns the newest activity first, so the reply is on page 1. When no person replied
    under the prompt comment the read stops there (one request, not up to twenty)."""
    h = linear()
    newest = [
        _activity(9, "AgentActivityResponseContent", "Type: Bug", PIXI_ID),
        _activity(8, "AgentActivityActionContent", user=PIXI_ID),
    ]
    h.transport.script("POST", CFG.linear_api_url, _page(newest, "c1"), _page([_activity(1, "AgentActivityThoughtContent")]))
    s = call(h.client.session_terminal("s1", human_in_thread=False))
    assert (s.status, s.terminal_kind, s.terminal_body) == ("complete", "response", "Type: Bug")
    assert len(h.transport.requests) == 1


@pytest.mark.rule("D-15")
def test_v5_a_person_in_the_thread_reads_every_page_as_before() -> None:
    h = linear()
    first = [_activity(9, "AgentActivityResponseContent", "Later answer", PIXI_ID)]
    second = [_activity(5, "AgentActivityPromptContent", "why?", OTHER_HUMAN_ID), _activity(4, "AgentActivityResponseContent", "Type: Bug", PIXI_ID)]
    h.transport.script("POST", CFG.linear_api_url, _page(first, "c1"), _page(second))
    call(h.client.session_terminal("s1"))  # default: human_in_thread=True
    assert len(h.transport.requests) == 2
    h.transport.script("POST", CFG.linear_api_url, _page(first, "c1"), _page(second))
    call(h.client.session_terminal("s1", human_in_thread=True))
    assert len(h.transport.requests) == 4


@pytest.mark.rule("D-15")
def test_v5_a_human_prompt_activity_on_the_page_read_makes_it_read_on_even_without_a_reply_comment() -> None:
    """The self-check: a person who wrote without a reply comment still shows up as a human prompt activity."""
    h = linear()
    first = [
        _activity(9, "AgentActivityResponseContent", "Later answer", PIXI_ID),
        _activity(8, "AgentActivityPromptContent", "and this?", OTHER_HUMAN_ID),
    ]
    second = [_activity(4, "AgentActivityResponseContent", "Type: Bug", PIXI_ID)]
    h.transport.script("POST", CFG.linear_api_url, _page(first, "c1"), _page(second))
    s = call(h.client.session_terminal("s1", human_in_thread=False))
    assert len(h.transport.requests) == 2
    assert s.terminal_body == "Type: Bug"  # the same answer the full read picks


@pytest.mark.rule("D-15")
def test_v5_the_kind_the_status_prefers_decides_when_to_stop() -> None:
    h = linear()
    # an errored session: the newest page holds only a response, the error is further back -> read on
    first = [_activity(9, "AgentActivityResponseContent", "partial", PIXI_ID)]
    second = [_activity(4, "AgentActivityErrorContent", "boom", PIXI_ID)]
    h.transport.script("POST", CFG.linear_api_url, _page(first, "c1", "error"), _page(second, None, "error"))
    s = call(h.client.session_terminal("s1", human_in_thread=False))
    assert len(h.transport.requests) == 2 and s.terminal_kind == "error"
    # a running session has no preferred kind: it is read to the end
    h2 = linear()
    h2.transport.script("POST", CFG.linear_api_url, _page(first, "c1", "active"), _page(second, None, "active"))
    call(h2.client.session_terminal("s1", human_in_thread=False))
    assert len(h2.transport.requests) == 2


@pytest.mark.rule("D-15")
def test_v5_the_cap_still_raises_when_the_answer_is_never_found() -> None:
    h = linear()
    page = _page([_activity(1, "AgentActivityThoughtContent")], "c")
    h.transport.script("POST", CFG.linear_api_url, *[page] * http.MAX_PAGES)
    with pytest.raises(http.LinearError, match="too many activities"):
        call(h.client.session_terminal("s1", human_in_thread=False))


@pytest.mark.rule("D-15")
def test_v5_issue_comments_carry_the_authors_of_the_replies_under_each_comment() -> None:
    nodes = [
        {"id": "c1", "createdAt": "2026-10-20T10:00:00.000Z", "parentId": None, "body": "prompt", "user": {"id": PIXI_ID},
         "agentSession": {"id": "s1", "status": "complete"}},
        {"id": "r1", "createdAt": "2026-10-20T10:05:00.000Z", "parentId": "c1", "body": "a person", "user": {"id": OTHER_HUMAN_ID}, "agentSession": None},
        {"id": "r2", "createdAt": "2026-10-20T10:06:00.000Z", "parentId": "c1", "body": "pixi", "user": {"id": PIXI_ID}, "agentSession": None},
        {"id": "c2", "createdAt": "2026-10-20T10:10:00.000Z", "parentId": None, "body": "prompt 2", "user": {"id": PIXI_ID},
         "agentSession": {"id": "s2", "status": "complete"}},
    ]
    payload = {"data": {"issue": {"comments": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}}}}
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, payload))
    comments, _cut = call(h.client.issue_comments("issue"))
    assert [(c.id, set(c.reply_user_ids)) for c in comments] == [("c1", {OTHER_HUMAN_ID, PIXI_ID}), ("c2", set())]


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_session_terminal_too_many_pages_raises() -> None:
    h = linear()
    page = _page([_activity(1, "AgentActivityThoughtContent")], "c")
    h.transport.script("POST", CFG.linear_api_url, *[page] * http.MAX_PAGES)
    with pytest.raises(http.LinearError, match="too many activities"):
        call(h.client.session_terminal("s1"))
    assert len(h.transport.requests) == http.MAX_PAGES


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_session_terminal_missing_session_raises() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"agentSession": None}))
    with pytest.raises(http.LinearError, match="agent session not found"):
        call(h.client.session_terminal("s1"))


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
@pytest.mark.parametrize("status", [200, 400])
def test_input_error_maps_to_linear_input_error(status) -> None:
    fixture = load_fixture("p9_exclusive_error.json")
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (status, fixture["response"]))
    with pytest.raises(http.LinearInputError, match="not exclusive"):
        call(h.client.update_labels("issue-1", ["a"], []))
    assert h.transport.requests[0]["json"]["variables"] == {"id": "issue-1", "add": ["a"], "remove": []}


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_swap_response_is_accepted() -> None:
    fixture = load_fixture("p9_swap_ok.json")
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, fixture["response"]))
    assert call(h.client.update_labels("issue-1", ["new"], ["old"])) == []  # the probe selected names, not ids


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_issue_by_identifier_treats_not_found_as_missing() -> None:
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, {"errors": [{"message": "Entity not found: Issue", "extensions": {"code": "INPUT_ERROR"}}]}))
    assert call(h.client.issue_by_identifier("BER-77")) is None
    h.transport.script("POST", CFG.linear_api_url, ok({"issue": {"id": "i", "identifier": "BER-5", "createdAt": "2026-10-18T10:00:00.000Z", "state": {"type": "backlog"}}}))
    target = call(h.client.issue_by_identifier("BER-5"))
    assert (target.id, target.state_type) == ("i", "backlog")


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_thread_key_is_url_encoded_with_empty_safe_set(monkeypatch) -> None:
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "k")
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/", (200, {"ok": True, "interrupted": True, "execution_id": "e"}))
    call(http.PortaClient(transport, CFG).interrupt("linear:abc/def:c:ghi", "s1"))
    assert transport.requests[0]["url"] == f"{PORTA_BASE}/api/session/linear%3Aabc%2Fdef%3Ac%3Aghi/interrupt"


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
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


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_urllib_transport_round_trip(server) -> None:
    transport = http.UrllibTransport()
    status, body = call(transport.request("POST", server + "/ok", {"Authorization": "tok", "Content-Type": "application/json"}, {"a": 1}, 5))
    assert (status, body) == (200, {"data": {"ok": True}})
    assert Handler.seen[0]["auth"] == "tok" and json.loads(Handler.seen[0]["body"]) == {"a": 1}
    assert call(transport.request("POST", server + "/bad", {}, {}, 5)) == (400, {"errors": [{"message": "x"}]})
    assert call(transport.request("POST", server + "/text", {}, {}, 5)) == (200, "not json")


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_urllib_transport_raises_transport_error_on_network_failure(monkeypatch) -> None:
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(urllib.request, "_opener", None)
    with pytest.raises(http.TransportError):
        call(http.UrllibTransport().request("POST", "http://127.0.0.1:9/", {}, {}, 2))


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_the_http_module_never_logs_or_prints() -> None:
    source = http.__file__
    text = open(source, encoding="utf-8").read()
    assert "print(" not in text and "import logging" not in text and ".log(" not in text


# --- stage 2 (BER-980): the additions to the client ------------------------------------------------------------


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_exec_documents_name_their_operation_and_fields() -> None:
    assert http.LIST_EXECUTE.split("(")[0].split()[-1] == "ListExecute"
    assert http.LIST_EXECUTE.count("{") == http.LIST_EXECUTE.count("}")
    # Done and Canceled issues that still carry pixi-execute must stay out of the list
    assert 'state:{type:{in:["unstarted","started"]}}' in http.LIST_EXECUTE
    assert "labels:{some:{id:{eq:$execute}}}" in http.LIST_EXECUTE
    assert "state{type}" in http.LIST_EXECUTE and "createdAt" in http.LIST_EXECUTE
    assert "endedAt" in http.SESSION_TERMINAL_EXEC
    assert "user{id name}" in http.ISSUE_COMMENTS_EXEC
    # the two stage-2 reads differ from stage 1's only by the new field
    assert http.ISSUE_COMMENTS_EXEC.replace("user{id name}", "user{id}") == http.ISSUE_COMMENTS
    assert http.SESSION_TERMINAL_EXEC.replace(" endedAt", "") == http.SESSION_TERMINAL
    for doc in (http.ISSUE_COMMENTS_EXEC, http.SESSION_TERMINAL_EXEC):
        assert doc.count("{") == doc.count("}")


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_list_execute_reads_state_labels_and_orders_oldest_first() -> None:
    nodes = [
        {"id": "i2", "identifier": "BER-2", "createdAt": "2026-10-19T12:00:00.000Z", "state": {"type": "started"},
         "labels": {"nodes": [{"id": "x"}, {"id": "y"}]}},
        {"id": "i1", "identifier": "BER-1", "createdAt": "2026-10-19T10:00:00.000Z", "state": {"type": "unstarted"},
         "labels": {"nodes": [{"id": "x"}]}},
    ]
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"issues": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}}))
    refs = call(h.client.list_execute("team-1", "execute-label"))
    assert [(r.identifier, r.state_type, sorted(r.label_ids)) for r in refs] == [
        ("BER-1", "unstarted", ["x"]), ("BER-2", "started", ["x", "y"]),
    ]
    request = h.transport.requests[0]["json"]
    assert request["operationName"] == "ListExecute"
    assert request["variables"] == {"teamId": "team-1", "execute": "execute-label", "after": None}


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_list_execute_too_many_pages_raises() -> None:
    h = linear()
    page = ok({"issues": {"pageInfo": {"hasNextPage": True, "endCursor": "c"}, "nodes": []}})
    h.transport.script("POST", CFG.linear_api_url, *[page] * http.MAX_PAGES)
    with pytest.raises(http.LinearError, match="too many pixi-execute issues"):
        call(h.client.list_execute("team-1", "execute-label"))


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_comment_author_name_is_read() -> None:
    nodes = [
        {"id": "c1", "createdAt": "2026-10-20T10:00:00.000Z", "parentId": None, "body": "Keep the label.",
         "user": {"id": OTHER_HUMAN_ID, "name": "Gábor Harangozó"}, "agentSession": None},
        {"id": "c2", "createdAt": "2026-10-20T10:01:00.000Z", "parentId": None, "body": "synced", "user": None,
         "agentSession": None},
    ]
    payload = {"data": {"issue": {"comments": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}}}}
    h = linear()
    h.transport.script("POST", CFG.linear_api_url, (200, payload))
    comments, _cut = call(h.client.issue_comments("issue"))
    assert h.transport.requests[0]["json"]["query"] == http.ISSUE_COMMENTS  # stage 2 off: stage 1's read
    assert [(c.user_id, c.user_name) for c in comments] == [(OTHER_HUMAN_ID, "Gábor Harangozó"), (None, None)]


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_session_terminal_reads_ended_at() -> None:
    h = linear()
    page = _page([_activity(1, "AgentActivityResponseContent", "Verdict: Approve", PIXI_ID)])
    page[1]["data"]["agentSession"]["endedAt"] = "2026-10-20T10:41:12.000Z"
    h.transport.script("POST", CFG.linear_api_url, page)
    s = call(h.client.session_terminal("s1"))
    assert s.ended_at.isoformat() == "2026-10-20T10:41:12+00:00"
    h.transport.script("POST", CFG.linear_api_url, _page([_activity(1, "AgentActivityResponseContent", "x", PIXI_ID)]))
    assert call(h.client.session_terminal("s1")).ended_at is None  # a running session has no end yet


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_stage_2_switch_chooses_the_extended_reads() -> None:
    on = make_cfg(execute_enabled=True)
    h = linear(on)
    payload = {"data": {"issue": {"comments": {"pageInfo": {"hasNextPage": False}, "nodes": []}}}}
    h.transport.script("POST", on.linear_api_url, (200, payload))
    call(h.client.issue_comments("issue"))
    h.transport.script("POST", on.linear_api_url, _page([_activity(1, "AgentActivityResponseContent", "x", PIXI_ID)]))
    call(h.client.session_terminal("s1"))
    sent = [r["json"] for r in h.transport.requests]
    assert [(q["operationName"], q["query"]) for q in sent] == [
        ("IssueComments", http.ISSUE_COMMENTS_EXEC), ("SessionTerminal", http.SESSION_TERMINAL_EXEC),
    ]
    off = linear()  # EXECUTE_ENABLED False: the requests of stage 1
    off.transport.script("POST", CFG.linear_api_url, (200, payload))
    call(off.client.issue_comments("issue"))
    off.transport.script("POST", CFG.linear_api_url, _page([_activity(1, "AgentActivityResponseContent", "x", PIXI_ID)]))
    call(off.client.session_terminal("s1"))
    assert [r["json"]["query"] for r in off.transport.requests] == [http.ISSUE_COMMENTS, http.SESSION_TERMINAL]


# The sha256 of every stage-1 GraphQL document as it is on origin/main (the live stage 1, BER-980): a
# changed byte in one of them changes the requests that go to Linear on the live teams, whatever the
# stage-2 switch says. Change a document on purpose only together with this table.
# BER-980 (2026-10-20 decisions): no hash changed. J5 changes the ``$names`` variable of the Labels request
# (10 -> 19 names), not the LABELS document; V5 changes the loop that reads a session, not SESSION_TERMINAL
# (Linear already returns activities newest first), so look for the change in the requests, not here.
STAGE_1_DOCUMENT_SHA256 = {
    "TEAMS": "abbc02b418a35e1b6c67091a9958f242ef5ecce6027c3481f25160b350277bc3",
    "VIEWER": "9f21f4f4ce077cace30ad12fdcebde724b00b00dbd68369875666e40ef18c462",
    "LABELS": "6c96bc17bcffc0f56fd9a54a1fb518e87ebf7bcd3c0aba669cbeff38eeec0727",
    "LIST_NEW": "8acaa65a22b74f19d456378f07a4eeb17b752af17293388fbb4a1b55f3c953c2",
    "LIST_IN_PROGRESS": "d047feed8bbd7621d476072a9cf7990339c6f13ad5d9a1860a95abe647c1fd88",
    "ISSUE_CORE": "cc2e0d0497f5852957f583324498c26c0569c329523e61e8bc4dcb9587cbc6f0",
    "ISSUE_HISTORY": "f4ea1b1c796fda545750ff9c0f9f939d166b23db97d3902193813cbcedfd1686",
    "ISSUE_COMMENTS": "a91647fb8a73adabd623cf0ca8738fed66aea8649497d83d55e0beb40e3b0804",
    "SESSION_TERMINAL": "5e85bf59ccdb5c2c1fcdfd7ea368d4c9da46f6a88e93cef7f14147266ffa7769",
    "ISSUE_BY_IDENTIFIER": "60d79633c2733b9cf23e97b621d9ccda4081371ba1225e06bf0ee5d8c1671b91",
    "UPDATE_LABELS": "db79e93b16833c0fa4062628d09e69341ff9e554deca9bc9bfd425f5d4f7b2fe",
    "SET_STATE": "a8bfe3cf1a831872277929b01ab6c827fb577211cd6817c40b5fe05c9e7d0211",
    "CREATE_RELATION": "2a4575b873cd7f2565c6f00a7190a83012bf1e206e9b3d47c0320e80c7a41c6f",
    "_COMMENT_MUTATION": "42da52526e69a31cf93a14e5e0d62b027e8d8bfafcb449e1a7fa22af7b1b46b4",
}


@pytest.mark.no_rule("HTTP and GraphQL client plumbing")
def test_the_stage_1_documents_are_byte_for_byte_the_ones_of_origin_main() -> None:
    import hashlib

    for name, digest in STAGE_1_DOCUMENT_SHA256.items():
        assert hashlib.sha256(getattr(http, name).encode()).hexdigest() == digest, name
