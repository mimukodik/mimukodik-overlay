"""BER-980 D-62: the program moves the status of an issue only forward (owner, 2026-10-21 03:41 Budapest).

The rule, word for word: "Nem kell tul komplex csak elore haladas van, tehat ha pixi elindul a vegrehajtassal inprogress-be kell
rakni, ebbol csak user rakhatja visszafele barmelyik statuszba. Ha elkezdodott a review akkor review-ba keruljon az issue es
visszafele csak a user rakhatja. Ha auto-merg(majd ha be lesz kotve) merge-i akkor done-ba keruljon es csak user mozgathatja
vissza."

Three events move it: the implement prompt (In Progress), the review prompt (In Review), the program's own merge (Done, only with
AUTO_MERGE on). A state at or past the target is left alone; a person moving it back is moved forward again at the next event.
"""

from __future__ import annotations

import pytest
from _mi_issue_forge_exec_fakes import (
    AM, AUTO, BUG, CR, EXE, IMPL, POST, WOULD, XL, add_xprompt, decide_start, gh_view, golden_store, happy_store, human,
    impl_reply, kind_of, pixi_replies, prog, program_labels, push_commit, sim_reply, todo_issue, writes, xprompts_of, xsnap,
)
from _mi_issue_forge_exec_reply_fakes import at_label, decide
from _mi_issue_forge_fakes import DONE_ID, IN_PROGRESS_ID, IN_REVIEW_ID, STATE_ID_BY_NAME, STATE_TYPE_BY_ID, Store
from test_mi_issue_forge_exec_round import go

from mi_issue_forge.exec_logic import forward_state_id
from mi_issue_forge.logic import StateInfo

pytestmark = pytest.mark.rule("D-62")

# The team's states as Linear lists them: type and position.
TODO, BACKLOG, TRIAGE = StateInfo("todo", "unstarted", 2), StateInfo("backlog", "backlog", 1), StateInfo("triage", "triage", 0)
IN_PROGRESS, IN_REVIEW = StateInfo("ip", "started", 3), StateInfo("ir", "started", 4)
DONE, CANCELED, DUPLICATE = StateInfo("done", "completed", 5), StateInfo("canceled", "canceled", 6), StateInfo("dup", "duplicate", 7)
TEAM_STATES = [TRIAGE, BACKLOG, TODO, IN_PROGRESS, IN_REVIEW, DONE, CANCELED, DUPLICATE]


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


# --- the order: type, then position (forward_state_id) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("here", "target", "goes_to"),
    [
        (TODO, "in_progress", IN_PROGRESS), (TODO, "in_review", IN_REVIEW), (TODO, "done", DONE),
        (IN_PROGRESS, "in_progress", None), (IN_PROGRESS, "in_review", IN_REVIEW), (IN_PROGRESS, "done", DONE),
        (IN_REVIEW, "in_progress", None), (IN_REVIEW, "in_review", None), (IN_REVIEW, "done", DONE),
        (DONE, "in_progress", None), (DONE, "in_review", None), (DONE, "done", None),
    ],
)
def test_the_target_is_taken_only_when_it_is_forward_of_the_present_state(here, target, goes_to) -> None:
    got = forward_state_id(TEAM_STATES, here.id, here.type, target)
    assert got == (goes_to.id if goes_to else None)


@pytest.mark.parametrize("here", [TRIAGE, BACKLOG, CANCELED, DUPLICATE])
@pytest.mark.parametrize("target", ["in_progress", "in_review", "done"])
def test_triage_backlog_canceled_and_duplicate_are_never_touched(here, target) -> None:
    assert forward_state_id(TEAM_STATES, here.id, here.type, target) is None


def test_a_state_the_team_does_not_list_and_a_team_without_the_target_leave_the_issue() -> None:
    assert forward_state_id(TEAM_STATES, "gone", "unstarted", "in_progress") is None
    assert forward_state_id([TODO, IN_PROGRESS], TODO.id, "unstarted", "done") is None


def test_in_progress_is_the_first_started_state_and_in_review_the_last_by_position() -> None:
    states = [TODO, StateInfo("c", "started", 9), StateInfo("a", "started", 3), StateInfo("b", "started", 5), DONE]
    assert forward_state_id(states, TODO.id, "unstarted", "in_progress") == "a"
    assert forward_state_id(states, TODO.id, "unstarted", "in_review") == "c"
    assert forward_state_id(states, "a", "started", "in_review") == "c"
    assert forward_state_id(states, "b", "started", "in_review") == "c"  # a state between the two is before In Review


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
    # Linear's own GitHub automation put it to In Review when the pull request opened: the review prompt moves nothing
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


# --- the program's own Done is no person's closing (E18, D-48, D-59) -----------------------------------------------------------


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


# --- the read of the positions ---------------------------------------------------------------------------------------------


def test_the_client_reads_the_type_and_position_of_the_teams_states_in_a_separate_document() -> None:
    import mi_issue_forge.clients as http
    from test_mi_issue_forge_http import CFG, call, linear, ok

    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"team": {"states": {"nodes": [
        {"id": "a", "type": "started", "position": 3}, {"id": "b", "type": "completed", "position": 5.5},
    ]}}}))
    assert call(h.client.team_states("team-1")) == [StateInfo("a", "started", 3.0), StateInfo("b", "completed", 5.5)]
    sent = h.transport.requests[0]["json"]
    assert (sent["operationName"], sent["query"], sent["variables"]) == ("TeamStates", http.TEAM_STATES, {"id": "team-1"})
    assert "position" in http.TEAM_STATES and http.TEAM_STATES != http.TEAMS  # the stage-1 document stays what it was
    h.transport.script("POST", CFG.linear_api_url, ok({"team": None}))
    with pytest.raises(http.LinearError):
        call(h.client.team_states("team-1"))


# --- a failed status move never breaks the run ---------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["issue_core", "team_states", "set_state"])
@pytest.mark.parametrize("error", ["linear", "transport"])
def test_a_failed_status_move_is_logged_and_the_rest_of_the_decision_is_still_written(monkeypatch, where, error) -> None:
    import _mi_issue_forge_fakes as fakes

    from mi_issue_forge.clients import LinearError, TransportError

    exc = LinearError(500, "boom") if error == "linear" else TransportError("timeout")
    original = getattr(fakes.FakeLinear, where)

    async def failing(self, *args, **kwargs):
        if where == "issue_core" and not getattr(self, "_armed", False):
            return await original(self, *args, **kwargs)
        raise exc

    if where == "issue_core":
        # only the call made by the status move fails: it is the first issue_core call after the prompt comment
        calls = {"n": 0}
        real = original

        async def failing(self, *args, **kwargs):  # noqa: F811
            calls["n"] += 1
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
