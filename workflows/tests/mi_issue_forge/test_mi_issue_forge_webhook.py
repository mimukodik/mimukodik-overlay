"""Webhook runs: takeover detection and the Porta interrupt. They never write to Linear."""

from __future__ import annotations

import copy
from datetime import timedelta

import pytest
from _mi_issue_forge_fakes import (
    BER_TEAM_ID,
    LABELS,
    MIM_TEAM_ID,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PORTA_BASE,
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

import mi_issue_forge.workflow as entry
import mi_issue_forge.clients as http
import mi_issue_forge.run as run_module
from mi_issue_forge.logic import webhook_event_fields

EL, NH = LABELS.elaborating, LABELS.needs_human
SKIP = LABELS.skip

# The fixture's event time (a live Linear delivery, recorded in a probe). The store's prompts are created at
# 10:00 on the 18th, so the event is after them; ``webhook`` runs at a fake "now" five seconds after
# the event unless told otherwise.
FIXTURE = "p6_webhook_issue_update.json"
EVENT_MS = 1792407045762
EVENT_S = EVENT_MS / 1000
NOW_S = EVENT_S + 5


def body_for(issue, **patch):
    body = copy.deepcopy(load_fixture(FIXTURE))
    body["actor"]["id"] = OTHER_HUMAN_ID  # the fixture's own actor is the program app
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


def webhook(monkeypatch, store, body, porta=None, now=NOW_S, ctx=None, **overrides):
    porta = porta or FakePorta()
    install(monkeypatch, store, porta, **overrides)
    monkeypatch.setattr(run_module, "_now", lambda: now)
    return run_webhook_body(ctx or FakeContext(), body), porta


def skip_logs(ctx):
    return [fields for event, fields in ctx.logs if event == "mi_issue_forge_webhook_skipped"]


def body_at(issue, event_time, **patch):
    """A body whose action took place at ``event_time`` and was delivered at once."""
    body = body_for(issue, **patch)
    body["createdAt"] = event_time.isoformat().replace("+00:00", "Z")
    body["data"]["updatedAt"] = body["createdAt"]
    body["webhookTimestamp"] = int(event_time.timestamp() * 1000)
    return body


def untouched(store, porta):
    """Nothing was asked of Linear or Porta."""
    assert porta.calls == [] and store.reads == [] and store.calls == []


@pytest.mark.rule("S1-13")
def test_interrupts_on_human_flow_change_with_exact_wire_shape(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    transport = FakeTransport()
    transport.script(
        "POST",
        f"{PORTA_BASE}/api/session/",
        (200, {"ok": True, "interrupted": True, "execution_id": "exe_1", "thread_key": "x"}),
    )
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    porta = http.PortaClient(transport, make_cfg())
    result, _ = webhook(monkeypatch, store, body_for(issue), porta=porta)
    assert result == {"version": 1, "mode": "webhook", "interrupted": True, "status": 200}
    (request,) = transport.requests
    assert request["method"] == "POST"
    assert request["url"] == (
        f"{PORTA_BASE}/api/session/linear%3A{issue.id}%3Ac%3A{prompt.id}/interrupt"
    )
    assert request["json"] == {
        "reason": "Stopped on request.",
        "expected_idempotency_key": f"session-{prompt.session.id}",
    }
    assert request["headers"]["Authorization"] == "Bearer MI_ISSUE_FORGE_PORTA_KEY"


@pytest.mark.rule("S1-13")
def test_interrupt_goes_to_the_latest_prompt_thread(monkeypatch) -> None:
    store = Store()
    issue, first = running_issue(store, status="complete")
    second = store.add_prompt(issue, "review", "Bug", status="pending")
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["interrupted"] is True
    assert porta.calls == [(f"linear:{issue.id}:c:{second.id}", second.session.id)]


@pytest.mark.rule("S1-12")
def test_interrupts_when_skip_is_added(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL, SKIP]
    body["updatedFrom"] = {"labelIds": [EL]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.rule("S1-14")
def test_interrupts_on_a_state_change(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL]
    body["updatedFrom"] = {"stateId": "fb49557c-182a-4406-ad08-6ac163eb1e6b"}
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.rule("S1-13")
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


@pytest.mark.rule("S1-13")
def test_the_programs_team_type_label_removal_does_not_interrupt(monkeypatch) -> None:
    # Row 3 of the program: pixi-elaborating -> plan-review + pixi-feature, and the team's Bug off.
    store = Store()
    issue, _ = running_issue(store)
    pr, feature = LABELS.plan_review, LABELS.types["Feature"]
    body = body_for(issue, actor={"id": PROGRAM_ID, "type": "application"})
    body["data"]["labelIds"] = [pr, feature]
    body["updatedFrom"] = {"labelIds": [EL, TEAM_BUG_LABEL_ID]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "program_actor" and porta.calls == []
    # Even from a person, the removal of a team type label alone is not a takeover.
    body = body_for(issue)
    body["data"]["labelIds"] = [EL]
    body["updatedFrom"] = {"labelIds": [EL, TEAM_BUG_LABEL_ID]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "irrelevant" and porta.calls == []


@pytest.mark.rule("S1-13")
def test_no_interrupt_without_a_session(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[EL])
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []
    store.add_prompt(issue, "elaborate", status=None)  # a prompt that opened no session
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []


@pytest.mark.rule("S1-13")
@pytest.mark.parametrize("status", ["complete", "error", "awaitingInput"])
def test_no_interrupt_for_a_finished_session(monkeypatch, status) -> None:
    store = Store()
    issue, _ = running_issue(store, status=status)
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []


@pytest.mark.rule("S1-13")
def test_no_interrupt_for_a_description_only_edit(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["updatedFrom"] = {"description": "old text", "updatedAt": "2026-10-18T12:00:00.000Z"}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "irrelevant" and porta.calls == []
    assert store.reads == []  # decided from the payload alone


@pytest.mark.rule("S1-13")
def test_no_interrupt_for_another_label_only(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["data"]["labelIds"] = [EL, TEAM_BUG_LABEL_ID]
    body["updatedFrom"] = {"labelIds": [EL]}
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "irrelevant" and porta.calls == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_no_interrupt_for_another_team_or_event(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    other_team = body_for(issue)
    other_team["data"]["teamId"] = "00000000-0000-4000-8000-0000000000aa"
    assert webhook(monkeypatch, store, other_team)[0]["skipped"] == "other_team"
    assert webhook(monkeypatch, store, body_for(issue, action="create"))[0]["skipped"] == "not_issue_update"
    assert webhook(monkeypatch, store, body_for(issue, type="Comment"))[0]["skipped"] == "not_issue_update"


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_second_teams_event_is_not_skipped_as_another_team(monkeypatch) -> None:
    store = Store(team_keys=("BER", "MIM"))
    issue = store.add_issue("MIM-1", labels_=[EL], team="MIM")
    store.add_prompt(issue, "elaborate", status="active")
    body = body_for(issue)
    body["data"]["teamId"] = MIM_TEAM_ID
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_no_interrupt_for_an_issue_outside_the_probe_allowlist(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    other = store.add_issue("BER-2", labels_=[EL])
    store.add_prompt(other, "elaborate", status="active")
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body_for(issue), ctx=ctx, ONLY_ISSUE_IDS=frozenset({other.id}))
    assert result == {"version": 1, "mode": "webhook", "skipped": "issue_not_allowed"}
    untouched(store, porta)
    # An empty allowlist lets no issue through either.
    result, porta = webhook(monkeypatch, store, body_for(issue), ONLY_ISSUE_IDS=frozenset())
    assert result["skipped"] == "issue_not_allowed"
    untouched(store, porta)


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_an_allowlisted_issue_is_interrupted_as_before(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), ONLY_ISSUE_IDS=frozenset({issue.id}))
    assert result["interrupted"] is True
    assert porta.calls == [(f"linear:{issue.id}:c:{prompt.id}", prompt.session.id)]


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_disabled_does_nothing(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    porta = FakePorta()
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: pytest.fail("no clients while disabled"))
    monkeypatch.setattr(entry, "ENABLED", False)
    assert run_webhook_body(FakeContext(), body_for(issue)) == {"version": 1, "skipped": "disabled"}
    assert porta.calls == [] and store.reads == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_interrupt_disabled(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), INTERRUPT_ENABLED=False)
    assert result["skipped"] == "interrupt_disabled" and porta.calls == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_fence_none_omits_key(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    transport = FakeTransport()
    transport.script("POST", f"{PORTA_BASE}/", (200, {"ok": True, "interrupted": True}))
    monkeypatch.setenv("MI_ISSUE_FORGE_PORTA_KEY", "MI_ISSUE_FORGE_PORTA_KEY")
    porta = http.PortaClient(transport, make_cfg(interrupt_fence="none"))
    webhook(monkeypatch, store, body_for(issue), porta=porta, INTERRUPT_FENCE="none")
    assert transport.requests[0]["json"] == {"reason": "Stopped on request."}


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_porta_403_returns_not_interrupted(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), porta=FakePorta(status=403))
    assert result == {"version": 1, "mode": "webhook", "interrupted": False, "status": 403}
    assert len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_never_writes_linear(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    webhook(monkeypatch, store, body_for(issue))
    webhook(monkeypatch, store, body_for(issue, actor={"id": PROGRAM_ID}))
    assert store.calls == []
    assert BER_TEAM_ID in entry.TEAM_IDS.values()


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_missing_credential_is_returned_not_raised(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    monkeypatch.delenv("MI_ISSUE_FORGE_PORTA_KEY", raising=False)
    porta = http.PortaClient(FakeTransport(), make_cfg())
    result, _ = webhook(monkeypatch, store, body_for(issue), porta=porta)
    assert result["error"] == "CredentialMissing"
    assert result["detail"] == "MI_ISSUE_FORGE_PORTA_KEY"


# --- replay guard: freshness and event-after-prompt ----------------------------------------------


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_the_fixture_carries_the_event_time() -> None:
    body = load_fixture(FIXTURE)
    assert "_synthetic" not in body
    assert body["webhookTimestamp"] == EVENT_MS
    assert body["createdAt"] == "2026-10-19T10:50:45.150Z" == body["data"]["updatedAt"]


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_the_fixture_has_the_shape_captured_live() -> None:
    captured = load_fixture("p6_webhook_event_fields.json")
    human, app = captured
    assert webhook_event_fields(load_fixture(FIXTURE)) == app
    for key in ("actor_keys", "body_keys", "data_keys", "updated_from_keys"):
        assert human[key] == app[key]
    assert human["actor_id"] != app["actor_id"] and app["actor_id"] == PROGRAM_ID


@pytest.mark.rule("S1-13")
def test_the_programs_own_flow_label_change_never_interrupts(monkeypatch) -> None:
    # The fixture as-is: the program app removing pixi-elaborating (round row 12, R12_SKIP).
    store = Store()
    issue, _ = running_issue(store)
    body = load_fixture(FIXTURE)
    assert body["actor"]["id"] == PROGRAM_ID and EL in body["updatedFrom"]["labelIds"]
    body["data"]["id"], body["data"]["identifier"] = issue.id, issue.identifier
    result, porta = webhook(monkeypatch, store, body)
    assert result == {"version": 1, "mode": "webhook", "skipped": "program_actor"}
    assert porta.calls == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_replayed_event_older_than_the_window_is_skipped_without_any_call(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S + 601, ctx=ctx)
    assert result == {"version": 1, "mode": "webhook", "skipped": "stale_webhook"}
    untouched(store, porta)
    assert skip_logs(ctx) == [{"reason": "stale_webhook", "issue": "BER-1", "age_s": 601.0}]


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_an_event_exactly_at_the_window_edge_still_interrupts(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S + 600)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_the_window_comes_from_the_module_constant(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S + 120, WEBHOOK_MAX_AGE_SECONDS=60)
    assert result["skipped"] == "stale_webhook"
    untouched(store, porta)
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S + 120, WEBHOOK_MAX_AGE_SECONDS=300)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
@pytest.mark.parametrize("value", [None, "1792407045762", True, [1792407045762], float("nan"), float("inf")])
def test_a_missing_or_non_numeric_webhook_timestamp_is_skipped(monkeypatch, value) -> None:
    store = Store()
    issue, _ = running_issue(store)
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body_for(issue, webhookTimestamp=value), ctx=ctx)
    assert result == {"version": 1, "mode": "webhook", "skipped": "no_webhook_timestamp"}
    untouched(store, porta)
    assert skip_logs(ctx) == [{"reason": "no_webhook_timestamp", "issue": "BER-1"}]  # no age to report


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_webhook_timestamp_too_large_for_a_float_is_skipped_not_raised(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue, webhookTimestamp=10**400))
    assert result == {"version": 1, "mode": "webhook", "skipped": "no_webhook_timestamp"}
    untouched(store, porta)


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_body_without_the_webhook_timestamp_key_is_skipped(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    del body["webhookTimestamp"]
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "no_webhook_timestamp"
    untouched(store, porta)


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_timestamp_from_the_future_beyond_sixty_seconds_is_skipped(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S - 61, ctx=ctx)
    assert result["skipped"] == "future_webhook"  # not "stale": the sender's clock is ahead
    untouched(store, porta)
    assert skip_logs(ctx) == [{"reason": "future_webhook", "issue": "BER-1", "age_s": -61.0}]
    result, porta = webhook(monkeypatch, store, body_for(issue), now=EVENT_S - 60)  # clock skew is tolerated
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_float_millisecond_timestamp_is_accepted(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    result, porta = webhook(monkeypatch, store, body_for(issue, webhookTimestamp=EVENT_S * 1000 + 0.5))
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.rule("S1-13")
def test_an_event_before_the_latest_prompt_is_skipped_without_a_porta_call(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    prompt_time = store.comment(prompt.id).created_at
    body = body_at(issue, prompt_time - timedelta(seconds=30))  # an old takeover, fresh delivery
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body, now=body["webhookTimestamp"] / 1000 + 5, ctx=ctx)
    assert result == {"version": 1, "mode": "webhook", "skipped": "event_before_prompt"}
    assert porta.calls == [] and store.calls == []
    assert skip_logs(ctx) == [{"reason": "event_before_prompt", "issue": "BER-1", "age_s": 5.0}]


@pytest.mark.rule("S1-13")
def test_a_linear_retry_of_an_old_event_after_the_prompt_still_interrupts(monkeypatch) -> None:
    """Linear retries a failed delivery with a fresh webhookTimestamp but the original createdAt."""
    store = Store()
    issue, prompt = running_issue(store)
    prompt_time = store.comment(prompt.id).created_at
    event_time = prompt_time + timedelta(seconds=30)  # after the prompt
    body = body_at(issue, event_time)
    now_s = event_time.timestamp() + 2 * 3600  # createdAt is two hours old ...
    body["webhookTimestamp"] = int((now_s - 5) * 1000)  # ... but this delivery is five seconds old
    result, porta = webhook(monkeypatch, store, body, now=now_s)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.rule("S1-13")
def test_an_event_at_the_same_instant_as_the_prompt_is_not_after_it(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    prompt_time = store.comment(prompt.id).created_at
    body = body_at(issue, prompt_time)
    result, porta = webhook(monkeypatch, store, body, now=prompt_time.timestamp() + 5)
    assert result["skipped"] == "event_before_prompt" and porta.calls == []
    body = body_at(issue, prompt_time + timedelta(seconds=1))
    result, porta = webhook(monkeypatch, store, body, now=prompt_time.timestamp() + 5)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.rule("S1-13")
def test_a_takeover_before_a_newer_prompt_does_not_stop_the_newer_session(monkeypatch) -> None:
    store = Store()
    issue, old = running_issue(store, status="complete")
    takeover_time = store.comment(old.id).created_at + timedelta(milliseconds=500)  # after the old prompt
    newer = store.add_prompt(issue, "review", "Bug", status="active")
    assert store.comment(newer.id).created_at > takeover_time
    body = body_at(issue, takeover_time)
    result, porta = webhook(monkeypatch, store, body, now=takeover_time.timestamp() + 5)
    assert result["skipped"] == "event_before_prompt" and porta.calls == []


@pytest.mark.rule("S1-13")
def test_the_no_active_session_skip_still_comes_first(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store, status="complete")
    result, porta = webhook(monkeypatch, store, body_for(issue))
    assert result["skipped"] == "no_active_session" and porta.calls == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
@pytest.mark.parametrize("value", ["not a date", "2026-10-19T10:50:45", 1792407045, ""])
def test_a_bad_event_time_is_skipped_before_any_linear_call(monkeypatch, value) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue, createdAt=value)  # present but unusable: no fallback to data.updatedAt
    ctx = FakeContext()
    result, porta = webhook(monkeypatch, store, body, ctx=ctx)
    assert result == {"version": 1, "mode": "webhook", "skipped": "no_event_time"}
    untouched(store, porta)
    assert skip_logs(ctx) == [{"reason": "no_event_time", "issue": "BER-1", "age_s": 5.0}]


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_no_event_time_when_both_fields_are_missing(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    del body["createdAt"], body["data"]["updatedAt"]
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "no_event_time"
    untouched(store, porta)


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_the_event_time_falls_back_to_data_updated_at(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    body = body_for(issue)
    del body["createdAt"]
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1
    prompt_time = store.comment(prompt.id).created_at
    body["data"]["updatedAt"] = (prompt_time - timedelta(seconds=1)).isoformat()  # +00:00 form
    result, porta = webhook(monkeypatch, store, body)
    assert result["skipped"] == "event_before_prompt" and porta.calls == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_the_top_level_created_at_wins_over_data_updated_at(monkeypatch) -> None:
    store = Store()
    issue, prompt = running_issue(store)
    prompt_time = store.comment(prompt.id).created_at
    body = body_for(issue)
    body["data"]["updatedAt"] = (prompt_time - timedelta(hours=1)).isoformat()
    result, porta = webhook(monkeypatch, store, body)
    assert result["interrupted"] is True and len(porta.calls) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_a_skip_log_falls_back_to_the_issue_id_and_survives_a_missing_identifier(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue, webhookTimestamp=None)
    del body["data"]["identifier"]
    ctx = FakeContext()
    webhook(monkeypatch, store, body, ctx=ctx)
    assert skip_logs(ctx) == [{"reason": "no_webhook_timestamp", "issue": issue.id}]
    del body["data"]["id"]
    ctx = FakeContext()
    webhook(monkeypatch, store, body, ctx=ctx)
    assert skip_logs(ctx) == [{"reason": "no_webhook_timestamp"}]


def event_logs(ctx):
    return [fields for event, fields in ctx.logs if event == "mi_issue_forge_webhook_event"]


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_logs_one_event_line_before_any_skip(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    body = body_for(issue)
    body["actor"] = {"id": "app-1", "type": "application", "name": "Program"}
    ctx = FakeContext()
    result, _ = webhook(monkeypatch, store, body, ctx=ctx, INTERRUPT_ENABLED=False)
    assert result["skipped"] == "interrupt_disabled"
    (fields,) = event_logs(ctx)
    assert ctx.logs[0][0] == "mi_issue_forge_webhook_event"
    assert fields == {
        "issue": "BER-1",
        "actor_id": "app-1",
        "actor_type": "application",
        "actor_keys": ["id", "name", "type"],
        "body_keys": sorted(body),
        "data_keys": sorted(body["data"]),
        "updated_from_keys": ["labelIds"],
        "label_ids": [NH],
        "old_label_ids": [EL],
        "state_id": body["data"]["stateId"],
        "webhook_timestamp": body["webhookTimestamp"],
        "created_at": body["createdAt"],
    }


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_event_line_is_logged_once_on_an_interrupting_run(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    ctx = FakeContext()
    result, _ = webhook(monkeypatch, store, body_for(issue), ctx=ctx)
    assert result["interrupted"] is True
    assert len(event_logs(ctx)) == 1


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_event_fields_never_carry_text_values() -> None:
    body = {
        "type": "Issue",
        "actor": {"id": "a1", "name": "Secret Name", "email": "x@example.com", "url": "https://u.example/x"},
        "data": {"id": "i1", "title": "Secret Title", "description": "Secret Body", "labelIds": ["l1"]},
        "updatedFrom": {"title": "Old Title"},
    }
    fields = webhook_event_fields(body)
    blob = repr(fields)
    for text in ("Secret Name", "x@example.com", "u.example", "Secret Title", "Secret Body", "Old Title"):
        assert text not in blob
    assert fields["actor_keys"] == ["email", "id", "name", "url"]
    assert fields["data_keys"] == ["description", "id", "labelIds", "title"]
    assert fields["updated_from_keys"] == ["title"]
    assert fields["issue"] == "i1" and fields["label_ids"] == ["l1"]
    assert "old_label_ids" not in fields and "state_id" not in fields


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_event_fields_keep_scalars_only() -> None:
    body = {
        "actor": {"id": {"name": "Secret Name"}, "type": "user"},
        "data": {"id": "i1", "stateId": ["Secret State"], "labelIds": ["l1", {"name": "Secret Label"}]},
        "webhookTimestamp": 1792405490000,
    }
    fields = webhook_event_fields(body)
    assert "Secret" not in repr(fields)
    assert "actor_id" not in fields and "state_id" not in fields
    assert fields["actor_type"] == "user" and fields["label_ids"] == ["l1"]
    assert fields["webhook_timestamp"] == 1792405490000


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
@pytest.mark.parametrize("bad", [None, "x", 5, [1], {}])
def test_event_fields_tolerate_missing_or_non_dict_parts(bad) -> None:
    fields = webhook_event_fields({"actor": bad, "data": bad, "updatedFrom": bad})
    assert fields["actor_keys"] == [] and fields["data_keys"] == [] and fields["updated_from_keys"] == []
    assert fields["body_keys"] == ["actor", "data", "updatedFrom"]
    assert set(fields) == {"actor_keys", "body_keys", "data_keys", "updated_from_keys"}
    assert webhook_event_fields(bad)["body_keys"] == []


@pytest.mark.no_rule("webhook plumbing (switches, event time, fixtures, logging)")
def test_no_event_line_for_a_disallowed_issue_or_another_team(monkeypatch) -> None:
    store = Store()
    issue, _ = running_issue(store)
    other = store.add_issue("BER-2", labels_=[EL])
    ctx = FakeContext()
    webhook(monkeypatch, store, body_for(issue), ctx=ctx, ONLY_ISSUE_IDS=frozenset({other.id}))
    other_team = body_for(issue)
    other_team["data"]["teamId"] = "00000000-0000-4000-8000-0000000000aa"
    webhook(monkeypatch, store, other_team, ctx=ctx)
    assert event_logs(ctx) == []
