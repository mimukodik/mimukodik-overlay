"""Webhook runs: takeover detection and the Porta interrupt. They never write to Linear."""

from __future__ import annotations

import copy

import pytest
from _mi_issue_forge_fakes import (
    BER_TEAM_ID,
    LABELS,
    PIXI_ID,
    PROGRAM_ID,
    TEAM_BUG_LABEL_ID,
    FakePorta,
    FakeTransport,
    Store,
    install,
    load_fixture,
    make_cfg,
    run_webhook_body,
)
from _support import FakeContext

import mi_issue_forge
import mi_issue_forge_http as http
import mi_issue_forge_run as run_module

EL, NH = LABELS.elaborating, LABELS.needs_human
SKIP = LABELS.skip


def body_for(issue, **patch):
    body = copy.deepcopy(load_fixture("synthetic_webhook_issue_update.json"))
    body["data"]["id"] = issue.id
    body["data"]["identifier"] = issue.identifier
    body["data"]["labelIds"] = [NH]
    body["updatedFrom"] = {"labelIds": [EL]}
    for key, value in patch.items():
        body[key] = value
    return body


def running_issue(store, status="active"):
    issue = store.add_issue("BER-1", labels_=[EL])
    prompt = store.add_prompt(issue, "elaborate", status=status)
    return issue, prompt


def webhook(monkeypatch, store, body, porta=None, **overrides):
    porta = porta or FakePorta()
    install(monkeypatch, store, porta, **overrides)
    return run_webhook_body(FakeContext(), body), porta


def test_interrupts_on_human_flow_change_with_exact_wire_shape(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    transport = FakeTransport()
    transport.script(
        "POST",
        "http://api:8000/api/session/",
        (200, {"ok": True, "interrupted": True, "execution_id": "exe_1", "thread_key": "x"}),
    )
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    porta = http.PortaClient(transport, make_cfg())
    result, _ = webhook(monkeypatch, store, body_for(issue), porta=porta)
    assert result == {"version": 1, "mode": "webhook", "interrupted": True, "status": 200}
    (request,) = transport.requests
    assert request["method"] == "POST"
    assert request["url"] == (
        f"http://api:8000/api/session/linear%3A{issue.id}%3Ac%3A{prompt.id}/interrupt"
    )
    assert request["json"] == {
        "reason": "Stopped on request.",
        "expected_idempotency_key": f"session-{prompt.session.id}",
    }
    assert request["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_PORTA_KEY"


def test_interrupt_goes_to_the_latest_prompt_thread(monkeypatch) -> None:
    store = Store()
    issue, first = running_issue(store, status="complete")
    second = store.add_prompt(issue, "review", "Bug", status="pending")
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["interrupted"] is True
    assert porta.calls == [(f"linear:{issue.id}:c:{second.id}", second.session.id)]


def test_interrupts_when_skip_is_added(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL, SKIP]
    body["updatedFrom"] = {"labelIds": [EL]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


def test_interrupts_on_a_state_change(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL]
    body["updatedFrom"] = {"stateId": "fb49557c-182a-4406-ad08-6ac163eb1e6b"}
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.parametrize(
    ("actor", "reason"),
    [
        ({"id": PROGRAM_ID, "type": "application"}, "program_actor"),
        ({"id": PIXI_ID, "type": "user"}, "pixi_actor"),
    ],
)
def test_no_interrupt_for_program_or_pixi_actor(monkeypatch, actor, reason) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue, actor=actor))
    assert result == {"version": 1, "mode": "webhook", "skipped": reason}
    assert porta.calls == []


def test_no_interrupt_without_a_session(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[EL])
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []
    store.add_prompt(issue, "elaborate", status=None)  # a prompt that opened no session
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []


@pytest.mark.parametrize("status", ["complete", "error", "awaitingInput"])
def test_no_interrupt_for_a_finished_session(monkeypatch, status) -> None:
    store = Store()
    issue, _ = running_issue(store, status=status)
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []


def test_no_interrupt_for_a_description_only_edit(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["updatedFrom"] = {"description": "old text", "updatedAt": "2026-10-18T12:00:00.000Z"}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "irrelevant" and porta.calls == []
    assert store.reads == []  # decided from the payload alone


def test_no_interrupt_for_another_label_only(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL, TEAM_BUG_LABEL_ID]
    body["updatedFrom"] = {"labelIds": [EL]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "irrelevant" and porta.calls == []


def test_no_interrupt_for_another_team_or_event(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    other_team = body_for(issue)
    other_team["data"]["teamId"] = "00000000-0000-4000-8000-0000000000aa"
    assert webhook(monkeypatch, store, other_team)[0]["skipped"] == "other_team"
    assert webhook(monkeypatch, store, body_for(issue, action="create"))[0]["skipped"] == "not_issue_update"
    assert webhook(monkeypatch, store, body_for(issue, type="Comment"))[0]["skipped"] == "not_issue_update"


def test_disabled_does_nothing(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    porta = FakePorta()
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: pytest.fail("no clients while disabled"))
    assert mi_issue_forge.ENABLED is False
    assert run_webhook_body(FakeContext(), body_for(issue)) == {"version": 1, "skipped": "disabled"}
    assert porta.calls == [] and store.reads == []


def test_interrupt_disabled(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), INTERRUPT_ENABLED=False)
    assert result["skipped"] == "interrupt_disabled" and porta.calls == []


def test_fence_none_omits_key(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    transport = FakeTransport()
    transport.script("POST", "http://api:8000/", (200, {"ok": True, "interrupted": True}))
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000")
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    porta = http.PortaClient(transport, make_cfg(interrupt_fence="none"))
    webhook(monkeypatch, store, body_for(issue), porta=porta, INTERRUPT_FENCE="none")
    assert transport.requests[0]["json"] == {"reason": "Stopped on request."}


def test_porta_403_returns_not_interrupted(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), porta=FakePorta(status=403))
    assert result == {"version": 1, "mode": "webhook", "interrupted": False, "status": 403}
    assert len(porta.calls) == 1


def test_never_writes_linear(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    webhook(monkeypatch, store, body_for(issue))
    webhook(monkeypatch, store, body_for(issue, actor={"id": PROGRAM_ID}))
    assert store.calls == []
    assert BER_TEAM_ID in mi_issue_forge.TEAM_IDS.values()


def test_a_missing_credential_is_returned_not_raised(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    monkeypatch.delenv("MI_ISSUE_FORGE_PORTA_KEY", raising=False)
    monkeypatch.setenv("CENTAUR_API_URL", "http://api:8000")
    porta = http.PortaClient(FakeTransport(), make_cfg())
    result, _ = webhook(monkeypatch, store, body_for(issue), porta=porta)
    assert result["error"] == "CredentialMissing"
    assert result["detail"] == "MI_ISSUE_FORGE_PORTA_KEY"
