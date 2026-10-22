"""The program moves the status of an issue only forward (the owner's rule, 2026-10-21 03:41 Budapest).

The rule, word for word: "Nem kell tul komplex csak elore haladas van, tehat ha pixi elindul a vegrehajtassal inprogress-be kell
rakni, ebbol csak user rakhatja visszafele barmelyik statuszba. Ha elkezdodott a review akkor review-ba keruljon az issue es
visszafele csak a user rakhatja. Ha auto-merg(majd ha be lesz kotve) merge-i akkor done-ba keruljon es csak user mozgathatja
vissza."

Three events move it: the implement prompt (the team state named "In Progress"), the review prompt ("In Review") and the program's
own merge ("Done", only with AUTO_MERGE on). The names are the setting STATUS_STATE_NAMES; the program looks for a state of exactly
that name in the issue's own team. A person's state, a started state no event names, and every state at or after the event are
left alone; a person moving the issue back is moved forward again at the next event.
"""

from __future__ import annotations

import dataclasses

import _mi_issue_forge_fakes as fakes
import pytest
from _mi_issue_forge_exec_fakes import (
    AM, AUTO, BUG, CR, EXE, IMPL, POST, WOULD, XL, add_xprompt, decide_start, gh_view, golden_store, happy_store, human,
    impl_reply, kind_of, pixi_replies, prog, program_labels, push_commit, sim_reply, todo_issue, writes, xprompts_of, xsnap,
)
from _mi_issue_forge_exec_reply_fakes import at_label, decide
from _mi_issue_forge_fakes import (
    DONE_ID, IN_PROGRESS_ID, IN_REVIEW_ID, MIM_STATE_ID_BY_TYPE, MIM_TEAM, STATE_ID_BY_NAME, STATE_TYPE_BY_ID, TEAM, Store,
)
from test_mi_issue_forge_exec_round import go

from mi_issue_forge import workflow
from mi_issue_forge.config import config_from_module
from mi_issue_forge.exec_logic import forward_status_move

pytestmark = pytest.mark.rule("D-62")

# The owner's names, and a team's states as ``id -> (name, type)``: both teams of the workspace have these.
NAMES = {"start": "In Progress", "review": "In Review", "merge": "Done"}
STATES = {
    "triage": ("Triage", "triage"), "backlog": ("Backlog", "backlog"), "todo": ("Todo", "unstarted"),
    "ongoing": ("Ongoing", "started"), "wait": ("Wait / Blocked", "started"), "ip": ("In Progress", "started"),
    "ir": ("In Review", "started"), "done": ("Done", "completed"), "canceled": ("Canceled", "canceled"),
    "dup": ("Duplicate", "duplicate"),
}


def here(state_id: str) -> tuple[str, str]:
    return state_id, STATES[state_id][1]


def move(state_id: str, event: str, states=STATES, names=NAMES) -> str | None:
    return forward_status_move(states, names, *here(state_id), event).state_id


def put_state(store: Store, issue, state_id: str, actor: str | None = None) -> None:
    """A person (or ``actor``) puts the issue into the state ``state_id``."""
    from _mi_issue_forge_fakes import OTHER_HUMAN_ID

    before = frozenset(issue.label_ids)
    from_state = issue.state_type
    issue.state_id = state_id
    issue.state_type = STATE_TYPE_BY_ID[state_id]
    store._record(issue, actor or OTHER_HUMAN_ID, before, before, from_state, issue.state_type)


def set_states(store: Store) -> list[str]:
    return [a["state_id"] for op, a in store.calls if op == "SetState"]


def without_states(monkeypatch, *names: str) -> None:
    """The baseline team has no state of the given names."""
    kept = {i: v for i, v in TEAM.states.items() if v[0] not in names}
    monkeypatch.setitem(fakes.TEAMS_BY_KEY, "BER", dataclasses.replace(TEAM, states=kept))


def none_logs(ctx) -> list[dict]:
    return [f for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_none"]


# --- the setting ---------------------------------------------------------------------------------------------------------------


def test_the_setting_holds_the_owners_words_and_the_config_reads_it() -> None:
    assert workflow.STATUS_STATE_NAMES == NAMES
    assert config_from_module(workflow).status_state_names == NAMES


@pytest.mark.parametrize("bad", [{"start": "In Progress", "review": "In Review"}, {**NAMES, "merge": ""}, {**NAMES, "extra": "x"}])
def test_a_setting_without_a_name_for_each_event_fails_the_configuration(monkeypatch, bad) -> None:
    monkeypatch.setattr(workflow, "STATUS_STATE_NAMES", bad)
    with pytest.raises(ValueError):
        config_from_module(workflow)


# --- the order of the events, and the state of each (forward_status_move) ------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "event", "goes_to"),
    [
        ("todo", "start", "ip"), ("todo", "review", "ir"), ("todo", "merge", "done"),
        ("ip", "start", None), ("ip", "review", "ir"), ("ip", "merge", "done"),
        ("ir", "start", None), ("ir", "review", None), ("ir", "merge", "done"),
        ("done", "start", None), ("done", "review", None), ("done", "merge", None),
    ],
)
def test_the_event_moves_the_issue_only_when_it_is_later_than_the_present_state(state, event, goes_to) -> None:
    assert move(state, event) == goes_to


@pytest.mark.parametrize(("state", "event"), [("ir", "start"), ("ir", "review"), ("ip", "start"), ("done", "review")])
def test_the_program_never_moves_an_issue_backwards(state, event) -> None:
    assert move(state, event) is None


def test_a_state_at_or_after_the_event_says_why_it_stays() -> None:
    assert forward_status_move(STATES, NAMES, "ip", "started", "start").why == "already"
    assert forward_status_move(STATES, NAMES, "ir", "started", "start").why == "behind_current"
    assert forward_status_move(STATES, NAMES, "todo", "unstarted", "start").why == "moved"


@pytest.mark.parametrize("state", ["triage", "backlog", "canceled", "dup", "done"])
@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_triage_backlog_canceled_duplicate_and_done_are_never_touched(state, event) -> None:
    got = forward_status_move(STATES, NAMES, *here(state), event)
    assert got.state_id is None and got.why in ("not_movable", "already")


@pytest.mark.parametrize("state", ["ongoing", "wait"])
@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_a_started_state_no_event_names_counts_as_before_start(state, event) -> None:
    got = forward_status_move(STATES, NAMES, *here(state), event)
    assert (got.state_id, got.why) == ({"start": "ip", "review": "ir", "merge": "done"}[event], "moved")


@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_a_team_without_the_named_state_is_left_and_the_reason_is_no_state(event) -> None:
    states = {i: v for i, v in STATES.items() if v[0] != NAMES[event]}
    got = forward_status_move(states, NAMES, "todo", "unstarted", event)
    assert got.state_id is None and got.why == "no_state"
    assert forward_status_move({}, NAMES, "todo", "unstarted", event).why == "no_state"


def test_the_name_must_match_exactly() -> None:
    states = {**STATES, "ip": ("in progress", "started"), "ir": ("In Review ", "started")}
    assert forward_status_move(states, NAMES, "todo", "unstarted", "start").why == "no_state"
    assert forward_status_move(states, NAMES, "todo", "unstarted", "review").why == "no_state"


def test_the_target_is_found_by_the_name_not_by_the_position_or_the_type() -> None:
    # Ongoing comes first among the started states, but only the named one is the target
    assert move("todo", "start") == "ip" and move("todo", "start", names={**NAMES, "start": "Ongoing"}) == "ongoing"


def test_a_state_that_two_events_name_counts_as_the_later_event() -> None:
    names = {"start": "In Progress", "review": "In Progress", "merge": "Done"}
    assert move("ip", "start", names=names) is None and move("ip", "review", names=names) is None
    assert move("ip", "merge", names=names) == "done"


def test_a_state_the_team_does_not_list_counts_as_before_start() -> None:
    assert forward_status_move(STATES, NAMES, "gone", "started", "review").state_id == "ir"
    assert move("todo", "start") == "ip"
    assert forward_status_move(STATES, NAMES, "gone", "unstarted", "start").state_id == "ip"


@pytest.mark.parametrize("event", ["start", "review"])
def test_start_and_review_never_move_to_a_completed_state(event) -> None:
    names = {**NAMES, event: "Done"}
    got = forward_status_move(STATES, names, "todo", "unstarted", event)
    assert (got.state_id, got.why) == (None, "wrong_target_type")
    assert move("ip", event, names=names) is None
    assert move("todo", "merge", names=names) == "done"  # only the merge event reaches a completed state


def test_the_merge_event_does_not_move_to_a_started_state() -> None:
    assert forward_status_move(STATES, {**NAMES, "merge": "In Review"}, "ip", "started", "merge").why == "wrong_target_type"


# --- the three events, end to end against the fakes --------------------------------------------------------------------------


def test_the_implement_prompt_puts_a_todo_issue_to_in_progress_after_the_prompt(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    assert writes(store) == ["UpdateLabels", "CreatePromptComment", "SetState"]
    assert set_states(store) == [IN_PROGRESS_ID] and issue.state_id == IN_PROGRESS_ID


def test_the_review_prompt_puts_the_issue_to_in_review(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)  # implement: In Progress
    pixi_replies(store, xprompts_of(store, issue)[-1], impl_reply())
    go(monkeypatch, store)  # review
    assert [kind_of(c) for c in xprompts_of(store, issue)] == ["implement", "pr_review"]
    assert set_states(store) == [IN_PROGRESS_ID, IN_REVIEW_ID] and issue.state_id == IN_REVIEW_ID


def test_an_issue_that_is_further_along_than_the_target_is_left_alone(monkeypatch) -> None:
    # Linear's own automation put it to In Review when the pull request opened: the review prompt moves nothing
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    put_state(store, issue, IN_REVIEW_ID, actor=None)
    go(monkeypatch, store)
    assert [kind_of(c) for c in xprompts_of(store, issue)] == ["implement", "pr_review"]
    assert "SetState" not in writes(store) and issue.state_id == IN_REVIEW_ID


def test_a_retried_implement_prompt_does_not_pull_an_issue_back_from_in_review(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", status="none")
    put_state(store, issue, IN_REVIEW_ID)
    store.advance(16 * 60)
    go(monkeypatch, store)
    assert writes(store) == ["CreatePromptComment"] and issue.state_id == IN_REVIEW_ID


@pytest.mark.parametrize("event", ["start", "review"])
def test_a_team_without_the_named_state_is_not_moved_and_the_log_says_what_was_found(monkeypatch, event) -> None:
    without_states(monkeypatch, NAMES[event])
    store = Store()
    issue = todo_issue(store)
    if event == "review":
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply=impl_reply())
    before = issue.state_id
    result, ctx, _ = go(monkeypatch, store)
    assert len(xprompts_of(store, issue)) == (1 if event == "start" else 2)  # the prompt is posted all the same
    assert "SetState" not in writes(store) and issue.state_id == before and result["execute"]["errors"] == []
    (fields,) = none_logs(ctx)
    assert fields["status_event"] == event and fields["why"] == "no_state"
    assert fields["found"] == ",".join(n for n, _t in fakes.TEAMS_BY_KEY["BER"].states.values())
    assert NAMES[event] not in fields["found"].split(",") and "Todo" in fields["found"].split(",")


@pytest.mark.parametrize("event", ["start", "review"])
def test_a_start_or_review_name_of_a_completed_state_moves_nothing_and_auto_merge_off_stays_away_from_done(monkeypatch, event) -> None:
    store = Store()
    issue = todo_issue(store)
    if event == "review":
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply=impl_reply())
    before = issue.state_id
    result, ctx, _ = go(monkeypatch, store, STATUS_STATE_NAMES={**NAMES, event: "Done"})
    assert "SetState" not in writes(store) and issue.state_id == before and issue.state_type != "completed"
    assert result["execute"]["errors"] == []
    assert [f["why"] for f in none_logs(ctx)] == ["wrong_target_type"]


@pytest.mark.parametrize("name", ["Wait / Blocked", "Ongoing"])
def test_a_wait_blocked_or_ongoing_issue_is_moved_like_a_todo_one(monkeypatch, name) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    put_state(store, issue, STATE_ID_BY_NAME[name])  # no event names it: it counts as before start
    result, ctx, _ = go(monkeypatch, store)
    assert [kind_of(c) for c in xprompts_of(store, issue)] == ["implement", "pr_review"]
    assert set_states(store) == [IN_REVIEW_ID] and issue.state_id == IN_REVIEW_ID
    assert none_logs(ctx) == [] and result["execute"]["errors"] == []


@pytest.mark.parametrize(("name", "goes_to"), [("Wait / Blocked", IN_PROGRESS_ID), ("In Review", IN_REVIEW_ID)])
def test_the_implement_prompt_moves_wait_blocked_to_in_progress_and_never_pulls_in_review_back(monkeypatch, name, goes_to) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", status="none")
    put_state(store, issue, STATE_ID_BY_NAME[name])
    store.advance(16 * 60)
    go(monkeypatch, store)
    assert issue.state_id == goes_to
    assert set_states(store) == ([] if name == "In Review" else [IN_PROGRESS_ID])


def test_the_target_is_the_state_of_the_issues_own_team(monkeypatch) -> None:
    # the second team of the fakes has one state per type: its started state is renamed, so only a name match finds the target
    states = {i: (("In Progress", t) if t == "started" else (n, t)) for i, (n, t) in MIM_TEAM.states.items()}
    monkeypatch.setitem(fakes.TEAMS_BY_KEY, "MIM", dataclasses.replace(MIM_TEAM, states=states))
    store = Store(team_keys=("BER", "MIM"))
    ber, mim = todo_issue(store, "BER-1"), todo_issue(store, "MIM-1", team="MIM")
    go(monkeypatch, store)
    assert ber.state_id == IN_PROGRESS_ID
    assert mim.state_id == MIM_STATE_ID_BY_TYPE["started"] != IN_PROGRESS_ID


@pytest.mark.parametrize("name", ["Done", "Canceled", "Duplicate", "Backlog"])
def test_done_canceled_duplicate_and_backlog_are_never_moved(monkeypatch, name) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", status="none")
    store.advance(16 * 60)
    state_id = STATE_ID_BY_NAME[name]
    if name == "Duplicate":
        issue.duplicate_of.append("other")
    put_state(store, issue, state_id, actor=None)
    go(monkeypatch, store)
    assert "SetState" not in writes(store) and issue.state_id == state_id


def test_a_person_who_moved_it_back_sees_it_moved_forward_again_at_the_next_event_only(monkeypatch) -> None:
    """The story: review 1 asks for changes (In Review). The person moves the issue back to In Progress. The fix prompt is no
    one of the three events, so the issue stays where the person put it; the next review prompt moves it to In Review again."""
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    go(monkeypatch, store, gh)  # implement
    pixi_replies(store, xprompts_of(store, issue)[-1], sim_reply(xprompts_of(store, issue)[-1]))
    go(monkeypatch, store, gh)  # review 1
    assert issue.state_id == IN_REVIEW_ID
    put_state(store, issue, IN_PROGRESS_ID)  # the person
    pixi_replies(store, xprompts_of(store, issue)[-1], sim_reply(xprompts_of(store, issue)[-1], verdict="Changes requested"))
    go(monkeypatch, store, gh)  # fix 1
    assert kind_of(xprompts_of(store, issue)[-1]) == "fix" and issue.state_id == IN_PROGRESS_ID
    latest = xprompts_of(store, issue)[-1]
    push_commit(gh)
    pixi_replies(store, latest, sim_reply(latest))
    go(monkeypatch, store, gh)  # review 2
    assert kind_of(xprompts_of(store, issue)[-1]) == "pr_review" and issue.state_id == IN_REVIEW_ID


# --- Done: only the program's own merge, only with AUTO_MERGE on ---------------------------------------------------------


def approved(store):
    from test_mi_issue_forge_exec_round import approved_issue

    return approved_issue(store)[0]


def test_the_programs_own_merge_puts_the_issue_to_done_and_it_is_the_program_that_did_it(monkeypatch) -> None:
    store = Store()
    issue = approved(store)
    gh = golden_store()
    gh.allow()
    result, ctx, _github = go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert issue.label_ids == {BUG, AUTO, POST}
    assert set_states(store) == [DONE_ID] and issue.state_id == DONE_ID
    assert result["execute"]["errors"] == []
    assert gh.merge_calls


@pytest.mark.parametrize("overrides", [{}, {"AUTO_MERGE_SHADOW": False}, {"DRY_RUN": True, "AUTO_MERGE": True}])
def test_without_a_real_merge_the_issue_never_reaches_done(monkeypatch, overrides) -> None:
    store = Store()
    issue = approved(store)
    gh = golden_store()  # a merge would raise
    before = issue.state_id
    go(monkeypatch, store, gh, **overrides)
    assert "SetState" not in writes(store) and issue.state_id == before


def test_a_refused_merge_does_not_put_the_issue_to_done(monkeypatch) -> None:
    store = Store()
    issue = approved(store)
    gh = golden_store()
    gh.allow()
    gh.merge_response = (405, {"message": "Base branch was modified"})
    go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert gh.merge_calls and "SetState" not in writes(store) and issue.state_type != "completed"


# --- the program's own Done is no person's closing -----------------------------------------------------------


@pytest.mark.parametrize("label", [IMPL, CR, AM])
def test_the_programs_own_done_is_not_an_e18_takeover_and_a_persons_done_is(label) -> None:
    gh = gh_view(happy_store())  # the gate label reads the pull request
    by_person = at_label(label, state="completed", extra_history=[human(700, to_state="completed")])
    assert decide(by_person, gh=gh).row == "E18"
    by_program = at_label(label, state="completed", extra_history=[prog(700, to_state="completed")])
    assert decide(by_program, gh=gh).row != "E18"


def test_the_programs_own_done_does_not_take_pixi_execute_off_an_issue_without_a_working_label() -> None:
    by_person = xsnap([], state="completed", history=[human(10, to_state="completed", from_state="started")])
    assert decide_start(by_person).reason == "E18_CLOSED_EXECUTE_OFF"
    by_program = xsnap([WOULD], state="completed", history=[prog(10, to_state="completed", from_state="started")])
    assert decide_start(by_program).reason != "E18_CLOSED_EXECUTE_OFF"
    assert EXE in by_program.label_ids and XL.execute == EXE


# --- the states come from the team read of the round -----------------------------------------------------------------------------


def test_the_states_come_from_the_teams_read_and_no_other_query_is_made(monkeypatch) -> None:
    import mi_issue_forge.clients as http

    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    assert issue.state_id == IN_PROGRESS_ID and store.reads.count("Teams") == 1
    assert "GitAutomationStates" not in store.reads and not hasattr(http, "GIT_AUTOMATION_STATES")
    assert not hasattr(http.LinearClient, "git_automation_rules")


# --- a failed status move never breaks the run ---------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["issue_core", "set_state"])
@pytest.mark.parametrize("error", ["linear", "transport"])
def test_a_failed_status_move_is_logged_and_the_rest_of_the_decision_is_still_written(monkeypatch, where, error) -> None:
    import _mi_issue_forge_fakes as fakes

    from mi_issue_forge.clients import LinearError, TransportError

    exc = LinearError(500, "boom") if error == "linear" else TransportError("timeout")
    original = getattr(fakes.FakeLinear, where)

    async def failing(self, *args, **kwargs):
        raise exc

    if where == "issue_core":
        # only the call made by the status move fails: it is the first issue_core call after the prompt comment
        real = original

        async def failing(self, *args, **kwargs):
            if any(op == "CreatePromptComment" for op, _ in self.store.calls):
                raise exc
            return await real(self, *args, **kwargs)

    monkeypatch.setattr(fakes.FakeLinear, where, failing)
    store = Store()
    issue = todo_issue(store)
    result, ctx, _ = go(monkeypatch, store)
    assert "CreatePromptComment" in writes(store) and "SetState" not in writes(store)
    assert issue.state_id != IN_PROGRESS_ID
    assert any(e.get("error") == "state_forward_failed" for e in result["execute"]["errors"])
    assert [f for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_failed"]
    assert [f for e, f in ctx.logs if e == "mi_issue_forge_exec_issue"]
