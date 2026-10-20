"""Stage 2 (BER-980), the webhook run: a takeover of a running stage-2 issue interrupts Pixi.

Only the program's own latest stage-2 prompt session is interrupted. A move to a started or unstarted
state never counts (the Linear GitHub automation moves the issue to In Review as the PR author or as an
integration: BER-973, MIM-505, MIM-486); a move to a completed, canceled, duplicate or backlog state does,
and so does Triage (D-5).
"""

from __future__ import annotations

import copy
import json

import pytest
from _mi_issue_forge_exec_fakes import (
    AM, BUG, CR, EXE, FIX, IMPL, NH, XLABEL_ID, add_xprompt, ctx_for, impl_reply, program_labels, todo_issue, xprompts_of,
)
from _mi_issue_forge_fakes import (
    FORMER_KEY_OWNER_ID, LABELS, OTHER_HUMAN_ID, PIXI_ID, PROGRAM_ID, FakePorta, Store, install, load_fixture,
    run_webhook_body,
)
from _mi_issue_forge_github_fakes import FakeGitHub, GhStore
from _support import FakeContext

import mi_issue_forge.execute as execute
import mi_issue_forge.run as run_module
from mi_issue_forge.prompts import PromptFilesError

SKIP = LABELS.skip
EVENT_MS = 1792407045762  # the fixture's event time (a live Linear delivery); the store's prompts are older
NOW_S = EVENT_MS / 1000 + 5
FIXTURE = "p6_webhook_issue_update.json"
IN_REVIEW_FIXTURE = "s2_synthetic_webhook_state_in_review.json"


def running(store, status="active", label=IMPL, kind="implement"):
    """A Todo/started issue in a stage-2 working state with Pixi running on the program's latest prompt."""
    issue = todo_issue(store, state="started")
    program_labels(store, issue, add=[label])
    prompt = add_xprompt(store, issue, kind, status=status)
    return issue, prompt


def body_for(issue, *, old, new, state=None, from_state=None, actor=OTHER_HUMAN_ID, fixture=FIXTURE):
    body = copy.deepcopy(load_fixture(fixture))
    body.pop("_synthetic", None)
    body["actor"] = {"id": actor, "type": "user"} if actor else None
    if actor is None:
        del body["actor"]
    body["data"]["id"] = issue.id
    body["data"]["identifier"] = issue.identifier
    body["data"]["labelIds"] = list(new)
    body["updatedFrom"] = {}
    if old is not None:
        body["updatedFrom"]["labelIds"] = list(old)
    if state is not None:
        body["data"]["state"] = {"id": "s-new", "name": "<state>", "type": state}
        body["data"]["stateId"] = "s-new"
        body["updatedFrom"]["stateId"] = "s-old"
    else:
        body["data"].pop("state", None)
    body["updatedFrom"]["updatedAt"] = body["data"]["updatedAt"]
    return body


def webhook(monkeypatch, store, body, *, execute_on=True, porta=None, ctx=None, **overrides):
    porta = porta or FakePorta()
    store.exec_labels_present = True
    github = FakeGitHub(GhStore())
    install(monkeypatch, store, porta, github, EXECUTE_ENABLED=execute_on, **overrides)
    monkeypatch.setattr(run_module, "_now", lambda: NOW_S)
    ctx = ctx or FakeContext()
    return run_webhook_body(ctx, body), porta, ctx


def interrupted(result, porta, issue, prompt):
    assert result == {"version": 1, "mode": "webhook", "interrupted": True, "status": 200}
    assert porta.calls == [(f"linear:{issue.id}:c:{prompt.id}", prompt.session.id)]


def skipped(result, porta, reason):
    assert result == {"version": 1, "mode": "webhook", "skipped": reason}
    assert porta.calls == []


# --- what interrupts ---------------------------------------------------------------------------------


@pytest.mark.rule("E17")
def test_w_flow_label_change_interrupts(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR])  # a person swapped the working label
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E17")
def test_w_removing_the_working_label_interrupts(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE]))
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E16")
def test_w_skip_added_interrupts(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, IMPL, SKIP]))
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E16")
def test_w_execute_removed_interrupts(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, IMPL]))
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E18")
@pytest.mark.parametrize("state_type", ["completed", "canceled", "duplicate", "backlog"])
def test_w_done_canceled_duplicate_backlog_interrupt(monkeypatch, state_type) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=None, new=[BUG, EXE, IMPL], state=state_type))
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E18")
def test_w_done_interrupts(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="completed")
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E18", "D-5")
def test_w_back_to_triage_interrupts_d5(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=None, new=[BUG, EXE, IMPL], state="triage"))
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E18")
def test_w_the_state_type_is_read_when_the_body_has_none(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="started")
    del body["data"]["state"]  # only stateId and updatedFrom.stateId: the type needs one read
    issue.state_type = "completed"
    issue.state_id = "whatever"
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)
    assert store.reads.count("IssueCore") == 1


# --- what does not ------------------------------------------------------------------------------------------


@pytest.mark.rule("E18")
@pytest.mark.parametrize("state_type", ["started", "unstarted"])
def test_w_a_started_or_unstarted_move_never_counts(monkeypatch, state_type) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, ctx = webhook(monkeypatch, store, body_for(issue, old=None, new=[BUG, EXE, IMPL], state=state_type))
    skipped(result, porta, "exec_irrelevant")


@pytest.mark.rule("E18")
def test_w_in_review_by_pr_author_does_not(monkeypatch) -> None:
    # BER-973: Triage to In Review, by the person whose pull request it is (a human actor), 2026-10-19 18:52:23.
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="started", actor=FORMER_KEY_OWNER_ID, fixture=IN_REVIEW_FIXTURE)
    result, porta, ctx = webhook(monkeypatch, store, body)
    skipped(result, porta, "exec_irrelevant")
    assert [f for e, f in ctx.logs if e == "mi_issue_forge_webhook_skipped"][0]["reason"] == "exec_irrelevant"


@pytest.mark.rule("E18")
def test_w_in_review_by_github_integration_does_not(monkeypatch) -> None:
    # MIM-486: In Progress to In Review with actor null and botActor {integration, github}, 2026-10-07 18:49:02.
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="started", actor=None, fixture=IN_REVIEW_FIXTURE)
    body["data"]["botActor"] = {"id": "6a157958-3177-4dc7-bcee-c2267554e710", "type": "integration", "subType": "github", "name": "GitHub"}
    result, porta, _ = webhook(monkeypatch, store, body)
    skipped(result, porta, "exec_irrelevant")


@pytest.mark.rule("E18", "D-5")
def test_w_the_real_triage_move_of_ber_973_is_a_takeover(monkeypatch) -> None:
    # BER-973: In Review back to Triage by a person, 2026-10-19 19:25:24 (the real actor shape).
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="triage", actor="c04af407-c5ca-4338-9606-db67fbf0f1dc")
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)


@pytest.mark.rule("E17")
def test_w_a_team_label_is_irrelevant(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, IMPL, "team-label"]))
    skipped(result, porta, "irrelevant")


@pytest.mark.rule("E17")
def test_w_pixi_execute_added_while_running_is_irrelevant(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, IMPL], new=[BUG, IMPL, EXE]))
    skipped(result, porta, "exec_irrelevant")


@pytest.mark.rule("E16")
def test_w_skip_removed_is_irrelevant(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL, SKIP], new=[BUG, EXE, IMPL]))
    skipped(result, porta, "exec_irrelevant")  # that is no takeover; the round decides (E16 off the label)


@pytest.mark.rule("E17")
def test_w_the_programs_and_pixis_own_changes_are_skipped(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    for actor, reason in ((PROGRAM_ID, "program_actor"), (PIXI_ID, "pixi_actor")):
        result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR], actor=actor))
        skipped(result, porta, reason)


@pytest.mark.rule("E17")
def test_w_a_finished_session_is_not_interrupted(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    store.finish_session(prompt.id, "complete", "response", impl_reply())
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, AM], new=[BUG, EXE]))
    skipped(result, porta, "no_active_session")  # a person taking a gate label off is a round's work (E19/E21)


@pytest.mark.rule("E17")
def test_w_only_the_latest_stage2_prompt_is_interrupted(monkeypatch) -> None:
    store = Store()
    issue, first = running(store, status="complete")
    program_labels(store, issue, add=[CR], remove=[IMPL])
    second = add_xprompt(store, issue, "pr_review", ctx_for("pr_review"), status="active")
    third_other = add_xprompt(store, issue, "fix", ctx_for("fix"), status="complete", reply="x")
    # the newest prompt is a finished fix; make the review the active one by adding a newer active prompt
    newest = add_xprompt(store, issue, "fix", ctx_for("fix", round=2), status="active")
    result, porta, _ = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, CR], new=[BUG, EXE, FIX]))
    interrupted(result, porta, issue, newest)


@pytest.mark.rule("E17")
def test_w_an_event_before_the_prompt_does_not_interrupt(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR])
    store.advance(10**9)
    add_xprompt(store, issue, "implement", status="active")  # the newest prompt is written after the event
    result, porta, ctx = webhook(monkeypatch, store, body)
    skipped(result, porta, "event_before_prompt")


# --- the switch, stage 1 and the allowlists --------------------------------------------------------------------


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_disabled_path_identical(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR])
    result, porta, _ = webhook(monkeypatch, store, body, execute_on=False)
    # A stage-2 prompt is invisible to stage 1: no active session, exactly as before this change.
    skipped(result, porta, "irrelevant")
    store2 = Store()
    issue2, prompt2 = running(store2)
    body2 = body_for(issue2, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR, LABELS.needs_human])  # a stage-1 label in the diff
    result, porta, _ = webhook(monkeypatch, store2, body2, execute_on=False)
    skipped(result, porta, "no_active_session")
    assert "Labels" in store2.reads and "ListExecute" not in store2.reads


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_disabled_path_asks_for_the_stage1_names_only(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    webhook(monkeypatch, store, body_for(issue, old=[BUG], new=[BUG, EXE]), execute_on=False)
    (args,) = [a for op, a in store.read_args if op == "Labels"]
    assert len(args["names"]) == 10


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_stage1_rules_unchanged_when_latest_is_stage1(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[LABELS.elaborating])
    prompt = store.add_prompt(issue, "elaborate", status="active")
    # a human flow change interrupts, as before
    body = body_for(issue, old=[LABELS.elaborating], new=[LABELS.needs_human])
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)
    # a state change interrupts, whatever the type (stage 1 rule: any status change)
    body = body_for(issue, old=None, new=[LABELS.elaborating], state="started")
    result, porta, _ = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)
    # a stage-2 label alone does not stop a stage-1 run
    body = body_for(issue, old=[LABELS.elaborating], new=[LABELS.elaborating, EXE])
    result, porta, _ = webhook(monkeypatch, store, body)
    skipped(result, porta, "irrelevant")


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_unreadable_exec_files_fall_back_to_stage1(monkeypatch) -> None:
    def unreadable(data_dir):
        raise PromptFilesError("execute/fix.en.md missing")

    monkeypatch.setattr("mi_issue_forge.exec_prompts.load_exec_texts", unreadable)
    store = Store()
    issue = store.add_issue("BER-1", labels_=[LABELS.elaborating])
    prompt = store.add_prompt(issue, "elaborate", status="active")
    body = body_for(issue, old=[LABELS.elaborating], new=[LABELS.needs_human])
    result, porta, ctx = webhook(monkeypatch, store, body)
    interrupted(result, porta, issue, prompt)  # stage 1 still works, nothing raised
    assert any(e == "mi_issue_forge_error" and f["error"] == "exec_prompt_files_unreadable" for e, f in ctx.logs)
    # and a stage-2 prompt is then unknown to the webhook, as with the switch off
    store2 = Store()
    issue2, prompt2 = running(store2)
    result, porta, _ = webhook(monkeypatch, store2, body_for(issue2, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR, NH]))
    skipped(result, porta, "no_active_session")


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_missing_exec_labels_leave_only_the_stage1_set(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    store.hidden_labels = {"pixi-fixing"}
    result, porta, ctx = webhook(monkeypatch, store, body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, IMPL, SKIP]))
    assert result["skipped"] == "exec_labels_unavailable" and porta.calls == []
    assert any(e == "mi_issue_forge_error" and f["error"] == "exec_label_mismatch" for e, f in ctx.logs)


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_the_stage_of_the_latest_prompt_decides_the_allowlist(monkeypatch) -> None:
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR])
    # stage 1's list excludes the issue, stage 2's includes it: a stage-2 prompt is interrupted
    result, porta, _ = webhook(monkeypatch, store, body, ONLY_ISSUE_IDS=frozenset({"x"}), EXECUTE_ONLY_ISSUE_IDS=frozenset({issue.id}))
    interrupted(result, porta, issue, prompt)
    # stage 2's list excludes it, stage 1's includes it: a stage-2 prompt is not interrupted
    result, porta, _ = webhook(monkeypatch, store, body, ONLY_ISSUE_IDS=frozenset({issue.id}), EXECUTE_ONLY_ISSUE_IDS=frozenset({"x"}))
    skipped(result, porta, "issue_not_allowed")
    # neither list includes it: nothing is read at all
    store3 = Store()
    issue3, _ = running(store3)
    result, porta, _ = webhook(monkeypatch, store3, body_for(issue3, old=[BUG, EXE, IMPL], new=[BUG, EXE, CR]),
                               ONLY_ISSUE_IDS=frozenset({"x"}), EXECUTE_ONLY_ISSUE_IDS=frozenset({"y"}))
    skipped(result, porta, "issue_not_allowed")
    assert store3.reads == []


@pytest.mark.no_rule("webhook switch between the stage-1 and stage-2 label sets and allowlists (plumbing)")
def test_w_stage1_prompt_needs_the_stage1_allowlist(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[LABELS.elaborating])
    prompt = store.add_prompt(issue, "elaborate", status="active")
    body = body_for(issue, old=[LABELS.elaborating], new=[LABELS.needs_human])
    result, porta, _ = webhook(monkeypatch, store, body, ONLY_ISSUE_IDS=frozenset({"x"}), EXECUTE_ONLY_ISSUE_IDS=frozenset({issue.id}))
    skipped(result, porta, "issue_not_allowed")  # passed the first filter on the execute list only
