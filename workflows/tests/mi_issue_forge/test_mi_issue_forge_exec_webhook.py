"""Stage 2 (BER-980), the webhook run: a takeover of a running stage-2 issue interrupts Pixi.

Only the program's own latest stage-2 prompt session is interrupted. A move to a started or unstarted
state never counts (the Linear GitHub automation moves the issue to In Review as the PR author or as an
integration: BER-973, MIM-505, MIM-486); a move to a completed, canceled, duplicate or backlog state does,
and so does Triage (D-5).
"""

from __future__ import annotations

import copy
import asyncio
from types import SimpleNamespace

import pytest
from _mi_issue_forge_exec_fakes import (
    AM, BUG, CR, EXE, FIX, IMPL, NH, add_xprompt, ctx_for, impl_reply, program_labels, todo_issue,
)
from _mi_issue_forge_fakes import (
    FORMER_KEY_OWNER_ID, LABELS, OTHER_HUMAN_ID, PIXI_ID, PROGRAM_ID, FakePorta, Store, install, load_fixture,
    run_webhook_body,
)
from _mi_issue_forge_exec_fetch_fakes import ConversationFailsGitHub, mention, store_with_conversation
from _mi_issue_forge_github_fakes import FakeGitHub, GhStore, ghc
from _support import FakeContext

import mi_issue_forge.execute as execute
import mi_issue_forge.run as run_module
from mi_issue_forge.exec_logic import ExecDecision, NeedGitHub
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
    add_xprompt(store, issue, "pr_review", ctx_for("pr_review"), status="active")
    add_xprompt(store, issue, "fix", ctx_for("fix"), status="complete", reply="x")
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
    store.add_prompt(issue, "elaborate", status="active")
    body = body_for(issue, old=[LABELS.elaborating], new=[LABELS.needs_human])
    result, porta, _ = webhook(monkeypatch, store, body, ONLY_ISSUE_IDS=frozenset({"x"}), EXECUTE_ONLY_ISSUE_IDS=frozenset({issue.id}))
    skipped(result, porta, "issue_not_allowed")  # passed the first filter on the execute list only


# --- what the program puts back is no takeover (D-27, D-37) ----------------------------------------------------


@pytest.mark.rule("D-27")
def test_w_the_programs_own_put_back_never_interrupts(monkeypatch) -> None:
    """BER-993: the program puts pixi-needs-human back (E19_NEEDS_COMMENT) on an issue whose last Pixi session
    is still unfinished: that label change is the program's own, so Pixi is not interrupted."""
    store = Store()
    issue, prompt = running(store)
    put_back = body_for(issue, old=[BUG, EXE], new=[BUG, EXE, NH], actor=PROGRAM_ID)
    result, porta, _ = webhook(monkeypatch, store, put_back)
    skipped(result, porta, "program_actor")


@pytest.mark.rule("D-62")
def test_w_the_programs_own_done_never_interrupts(monkeypatch) -> None:
    """BER-980 D-62: the Done the program writes after its automatic merge is the program's own move, not a person's closing."""
    store = Store()
    issue, prompt = running(store)
    body = body_for(issue, old=None, new=[BUG, EXE, IMPL], state="completed", actor=PROGRAM_ID)
    result, porta, _ = webhook(monkeypatch, store, body)
    skipped(result, porta, "program_actor")


# --- the fetch of the optional reads (D-54, D-50, TECH-26) ---------------------------------------------------


def exec_for(github, *, login="pixi-mimukodik"):
    ctx = FakeContext()
    clients = SimpleNamespace(github=github)
    return SimpleNamespace(rs=SimpleNamespace(clients=clients, ctx=ctx), cfg=SimpleNamespace(pixi_github_login=login)), ctx


def fetch(github, need, prior=None, **kw):
    ex, ctx = exec_for(github, **kw)
    return asyncio.run(execute._fetch_view(ex, need, prior)), ctx


@pytest.mark.rule("D-54")
def test_mentions_are_read_and_only_pixi_mentions_are_kept() -> None:
    """BER-1016, mi-bolt#524: an engineer writes @pixi-mimukodik on the pull request; Pixi's own comment, a lookalike
    login and an e-mail address are no mentions."""
    asked = mention("an-engineer", "please look again", login="PIXI-mimukodik")
    pixis_own = ghc("pixi-mimukodik", "I see, @pixi-mimukodik will fix it")
    lookalike = ghc("a-dev", "@pixi-mimukodik-bot is a different login")
    email = ghc("a-dev", "write to name@pixi-mimukodik.example")
    plain = ghc("a-dev", "looks good")
    github = FakeGitHub(store_with_conversation(plain, asked, pixis_own, lookalike, email, repo="mi-bolt", number=524))
    view, ctx = fetch(github, NeedGitHub("mi-bolt", 524, mentions=True, optional=True))
    assert view.mentions == (asked,) and view.mentions_checked is True and view.unreadable is False
    assert view.pr is not None and view.repo is not None
    assert [c for c in github.calls if c[0] == "pr_conversation"] == [("pr_conversation", "mi-bolt", 524)]
    assert ctx.logs == []


@pytest.mark.rule("D-54")
def test_mentions_are_read_once_and_a_gate_read_keeps_them() -> None:
    github = FakeGitHub(store_with_conversation(mention(), repo="mi-bolt", number=524))
    ex, _ = exec_for(github)
    first = asyncio.run(execute._fetch_view(ex, NeedGitHub("mi-bolt", 524, mentions=True), None))
    again = asyncio.run(execute._fetch_view(ex, NeedGitHub("mi-bolt", 524, gate=True, mentions=True), first))
    assert again.mentions == first.mentions and again.gate_loaded is True
    assert [c[0] for c in github.calls].count("pr_conversation") == 1
    without = asyncio.run(execute._fetch_view(ex, NeedGitHub("mi-bolt", 524), None))
    assert without.mentions_checked is False and without.mentions == ()


@pytest.mark.rule("D-54")
def test_mentions_read_failure_does_not_stop_the_step() -> None:
    """BER-1016, mi-bolt#524: GitHub answers 502 on the conversation: only a log line, the view is marked unreadable
    and keeps the pull request, no GhTransient (so no E25)."""
    github = ConversationFailsGitHub(store_with_conversation(mention(), repo="mi-bolt", number=524))
    view, ctx = fetch(github, NeedGitHub("mi-bolt", 524, mentions=True, optional=True))
    assert view.unreadable is True and view.mentions_checked is False and view.mentions == ()
    assert view.pr is not None and view.pr.number == 524
    [(event, fields)] = ctx.logs
    assert event == "mi_issue_forge_exec_mentions_unchecked"
    assert (fields["read"], fields["status"], fields["number"]) == ("pr_conversation", 502, 524)


@pytest.mark.rule("D-54")
def test_a_required_conversation_read_failure_is_still_a_github_problem() -> None:
    github = ConversationFailsGitHub(store_with_conversation(mention(), repo="mi-bolt", number=524))
    with pytest.raises(execute.GhTransient) as caught:
        fetch(github, NeedGitHub("mi-bolt", 524, mentions=True))
    assert caught.value.problem.read == "pr_conversation"


@pytest.mark.rule("D-50")
def test_e18_optional_pull_read_failure_is_a_log_line_only() -> None:
    """TECH-26: the would-merge check reads the pull request once; a GitHub failure there leaves the label."""

    class PullFails(FakeGitHub):
        async def pull(self, repo, number):
            raise execute.GitHubError(503, "down")

    view, ctx = fetch(PullFails(GhStore().happy("mi-bolt", 524)), NeedGitHub("mi-bolt", 524, optional=True))
    assert view.unreadable is True and view.pr is None and view.mentions_checked is False
    [(event, fields)] = ctx.logs
    assert event == "mi_issue_forge_exec_would_merge_unchecked" and fields["status"] == 503


@pytest.mark.rule("D-50")
def test_an_optional_pull_404_is_still_no_pull_request() -> None:
    view, ctx = fetch(FakeGitHub(GhStore().happy("mi-bolt", 524)), NeedGitHub("mi-bolt", 999, optional=True))
    assert view.pr is None and view.unreadable is False and ctx.logs == []


@pytest.mark.rule("D-54")
def test_a_view_with_a_required_failure_before_keeps_what_was_read() -> None:
    """An optional ask on a view that already holds the pull request: the failure marks it, nothing is lost."""
    github = ConversationFailsGitHub(store_with_conversation(repo="mi-bolt", number=524))
    ex, _ = exec_for(github)
    first = asyncio.run(execute._fetch_view(ex, NeedGitHub("mi-bolt", 524, gate=True), None))
    again = asyncio.run(execute._fetch_view(ex, NeedGitHub("mi-bolt", 524, mentions=True, optional=True), first))
    assert again.unreadable is True and again.gate_loaded is True and again.pr == first.pr


# --- a re-check without Pixi takes no running slot (TECH-18 i) ------------------------------------------------


def _start_with(monkeypatch, decision, running):
    async def decided(ex, snap, eprompts, decide):
        return decision

    async def applied(ex, snap, eprompts, d, budgeted=False):
        return True, None

    monkeypatch.setattr(execute, "_decide_or_stop", decided)
    monkeypatch.setattr(execute, "apply_exec_decision", applied)
    ex = SimpleNamespace(running=running, rs=SimpleNamespace(now=0), review_method=SimpleNamespace(path="en/code-review.md"))
    cand = SimpleNamespace(snap=None, eprompts=[])
    asyncio.run(execute._handle_start(ex, cand))
    return ex.running


@pytest.mark.rule("E19")
def test_e19_recheck_that_writes_no_prompt_takes_no_slot(monkeypatch) -> None:
    """BER-995, mi-bolt#452: every running slot is taken; the re-check puts pixi-needs-human back (no prompt)."""
    put_back = ExecDecision("E19", "E4_PR_CHECK", add=frozenset({"nh"}))
    assert _start_with(monkeypatch, put_back, running=3) == 3


@pytest.mark.rule("E19")
def test_e19_decision_that_writes_a_prompt_takes_a_slot(monkeypatch) -> None:
    starts = ExecDecision("E19", "E19_TO_CODE_REVIEW", add=frozenset({"cr"}), prompt=SimpleNamespace())
    assert _start_with(monkeypatch, starts, running=1) == 2
