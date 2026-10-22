"""BER-980 D-62: the program moves the status of an issue only forward (owner, 2026-10-21 03:41 Budapest).

The rule, word for word: "Nem kell tul komplex csak elore haladas van, tehat ha pixi elindul a vegrehajtassal inprogress-be kell
rakni, ebbol csak user rakhatja visszafele barmelyik statuszba. Ha elkezdodott a review akkor review-ba keruljon az issue es
visszafele csak a user rakhatja. Ha auto-merg(majd ha be lesz kotve) merge-i akkor done-ba keruljon es csak user mozgathatja
vissza."

Three events move it: the implement prompt (the state of the team's default Git automation rule for the event "start"), the review
prompt (the default rule for "review"), the program's own merge (the default rule for "merge", only with AUTO_MERGE on). Linear
itself names these states per team (Team.gitAutomationStates); the program never picks a state by its position or its name. A person's
state, a started state no rule names, and every state at or after the event are left alone; a person moving the issue back is moved
forward again at the next event.
"""

from __future__ import annotations

import pytest
from _mi_issue_forge_exec_fakes import (
    AM, AUTO, BUG, CR, EXE, IMPL, POST, WOULD, XL, add_xprompt, decide_start, gh_view, golden_store, happy_store, human,
    impl_reply, kind_of, pixi_replies, prog, program_labels, push_commit, sim_reply, todo_issue, writes, xprompts_of, xsnap,
)
from _mi_issue_forge_exec_reply_fakes import at_label, decide
from _mi_issue_forge_fakes import (
    BER_TEAM_ID, DONE_ID, IN_PROGRESS_ID, IN_REVIEW_ID, STATE_ID_BY_NAME, STATE_TYPE_BY_ID, Store,
)
from test_mi_issue_forge_exec_round import go

from mi_issue_forge.exec_logic import default_event_states, forward_status_move
from mi_issue_forge.logic import GitAutomationRule

pytestmark = pytest.mark.rule("D-62")

# A team's Git automation rules as Linear gives them: (event, state id, state type, bound to a target branch).
def rule(event: str, state_id: str, state_type: str = "started", branch: bool = False) -> GitAutomationRule:
    return GitAutomationRule(event, state_id, state_type, branch)


# The states: (id, type). "wait" is a started state no rule names (a person's, like Wait / Blocked).
TODO, BACKLOG, TRIAGE = ("todo", "unstarted"), ("backlog", "backlog"), ("triage", "triage")
IN_PROGRESS, IN_REVIEW, WAIT = ("ip", "started"), ("ir", "started"), ("wait", "started")
DONE, CANCELED, DUPLICATE = ("done", "completed"), ("canceled", "canceled"), ("dup", "duplicate")
RULES = [rule("start", "ip"), rule("review", "ir"), rule("merge", "done", "completed")]


def move(rules, here, event) -> str | None:
    return forward_status_move(rules, here[0], here[1], event).state_id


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


# --- the order of the events, and the state of each (forward_status_move) ------------------------------------------------------


@pytest.mark.parametrize(
    ("here", "event", "goes_to"),
    [
        (TODO, "start", "ip"), (TODO, "review", "ir"), (TODO, "merge", "done"),
        (IN_PROGRESS, "start", None), (IN_PROGRESS, "review", "ir"), (IN_PROGRESS, "merge", "done"),
        (IN_REVIEW, "start", None), (IN_REVIEW, "review", None), (IN_REVIEW, "merge", "done"),
        (DONE, "start", None), (DONE, "review", None), (DONE, "merge", None),
    ],
)
def test_the_event_moves_the_issue_only_when_it_is_later_than_the_present_state(here, event, goes_to) -> None:
    assert move(RULES, here, event) == goes_to


@pytest.mark.parametrize("here", [TRIAGE, BACKLOG, CANCELED, DUPLICATE, DONE])
@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_triage_backlog_canceled_duplicate_and_done_are_never_touched(here, event) -> None:
    assert forward_status_move(RULES, here[0], here[1], event).state_id is None


@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_a_started_state_no_rule_names_is_a_persons_and_is_left(event) -> None:
    got = forward_status_move(RULES, WAIT[0], WAIT[1], event)
    assert got.state_id is None and got.why == "unnamed_started"


@pytest.mark.parametrize("event", ["start", "review", "merge"])
def test_a_team_without_a_default_rule_for_the_event_is_left_and_the_reason_is_no_rule(event) -> None:
    rules = [r for r in RULES if r.event != event]
    got = forward_status_move(rules, TODO[0], TODO[1], event)
    assert got.state_id is None and got.why == "no_rule"
    assert forward_status_move([], TODO[0], TODO[1], event).why == "no_rule"


def test_a_rule_bound_to_a_target_branch_is_not_the_default() -> None:
    rules = [rule("start", "other", branch=True), rule("review", "ir")]
    assert forward_status_move(rules, TODO[0], TODO[1], "start").why == "no_rule"
    assert default_event_states(rules + [rule("start", "ip")]) == {"start": "ip", "review": "ir", "merge": None}


def test_two_default_rules_that_name_different_states_are_no_default() -> None:
    rules = [rule("start", "ip"), rule("start", "wait")]
    assert forward_status_move(rules, TODO[0], TODO[1], "start").why == "ambiguous_rule"
    assert default_event_states(rules + [rule("start", "ip")])["start"] is None
    assert default_event_states([rule("start", "ip"), rule("start", "ip")])["start"] == "ip"  # the same state twice is one


def test_the_draft_and_mergeable_rules_are_not_events_of_the_program() -> None:
    rules = [rule("draft", "ip"), rule("mergeable", "ir"), rule("start", "ip")]
    assert default_event_states(rules) == {"start": "ip", "review": None, "merge": None}


def test_one_state_named_by_two_events_counts_as_the_later_event() -> None:
    # start and review name the same state (a team with one started state): the issue there is at "review"
    rules = [rule("start", "s"), rule("review", "s"), rule("merge", "done", "completed")]
    assert move(rules, ("s", "started"), "start") is None and move(rules, ("s", "started"), "review") is None
    assert move(rules, ("s", "started"), "merge") == "done"


def test_a_state_the_rules_do_not_list_is_a_started_state_no_rule_names_and_an_unstarted_one_moves() -> None:
    assert forward_status_move(RULES, "gone", "started", "review").why == "unnamed_started"
    assert move(RULES, ("gone", "unstarted"), "start") == "ip"


@pytest.mark.parametrize("event", ["start", "review"])
def test_start_and_review_never_move_to_a_completed_state(event) -> None:
    rules = [rule("start", "done", "completed"), rule("review", "done", "completed"), rule("merge", "done", "completed")]
    result = forward_status_move(rules, "todo", "unstarted", event)
    assert (result.state_id, result.why) == (None, "wrong_target_type")
    assert move(rules, ("ip", "started"), event) is None
    assert move(rules, ("todo", "unstarted"), "merge") == "done"  # only the merge event reaches a completed state


def test_the_merge_event_does_not_move_to_a_started_state() -> None:
    rules = [rule("merge", "ir")]
    assert forward_status_move(rules, "ip", "started", "merge").why == "wrong_target_type"


# --- the three events, end to end against the fakes --------------------------------------------------------------------------


def test_the_implement_prompt_puts_a_todo_issue_to_the_start_rules_state_after_the_prompt(monkeypatch) -> None:
    # the baseline team has a rule bound to a target branch that names Ongoing: only the default rule (In Progress) counts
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


@pytest.mark.parametrize("event", ["start", "review"])
def test_a_team_without_a_default_rule_for_the_event_is_not_moved_and_the_log_says_what_was_found(monkeypatch, event) -> None:
    store = Store()
    store.git_rules[BER_TEAM_ID] = [r for r in store.git_rules[BER_TEAM_ID] if not (r.event == event and not r.has_target_branch)]
    issue = todo_issue(store)
    if event == "review":
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply=impl_reply())
    before = issue.state_id
    result, ctx, _ = go(monkeypatch, store)
    assert len(xprompts_of(store, issue)) == (1 if event == "start" else 2)  # the prompt is posted all the same
    assert "SetState" not in writes(store) and issue.state_id == before and result["execute"]["errors"] == []
    (fields,) = [f for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_none"]
    assert fields["status_event"] == event and fields["why"] == "no_rule" and "default" in fields["found"]


@pytest.mark.parametrize("event", ["start", "review"])
def test_a_start_or_review_rule_naming_a_completed_state_moves_nothing_and_auto_merge_off_stays_away_from_done(monkeypatch, event) -> None:
    store = Store()
    store.git_rules[BER_TEAM_ID] = [
        GitAutomationRule(r.event, DONE_ID, "completed", r.has_target_branch) if r.event == event and not r.has_target_branch else r
        for r in store.git_rules[BER_TEAM_ID]
    ]
    issue = todo_issue(store)
    if event == "review":
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply=impl_reply())
    before = issue.state_id
    result, ctx, _ = go(monkeypatch, store)
    assert "SetState" not in writes(store) and issue.state_id == before and issue.state_type != "completed"
    assert result["execute"]["errors"] == []
    assert [f["why"] for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_none"] == ["wrong_target_type"]


def test_a_persons_wait_blocked_is_left_and_logged(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    put_state(store, issue, STATE_ID_BY_NAME["Wait / Blocked"])  # a person: not named by any rule
    result, ctx, _ = go(monkeypatch, store)
    assert [kind_of(c) for c in xprompts_of(store, issue)] == ["implement", "pr_review"]
    assert "SetState" not in writes(store) and issue.state_id == STATE_ID_BY_NAME["Wait / Blocked"]
    assert [f["why"] for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_none"] == ["unnamed_started"]
    assert result["execute"]["errors"] == []


def test_the_implement_prompt_does_not_pull_an_issue_back_from_wait_blocked_or_in_review(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", status="none")
    put_state(store, issue, STATE_ID_BY_NAME["Wait / Blocked"])
    store.advance(16 * 60)
    go(monkeypatch, store)
    assert writes(store) == ["CreatePromptComment"] and issue.state_id == STATE_ID_BY_NAME["Wait / Blocked"]


def test_the_status_is_read_from_the_rules_of_the_issues_own_team(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    assert ("GitAutomationStates", {"team_id": BER_TEAM_ID}) in store.read_args and issue.state_id == IN_PROGRESS_ID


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


# --- the read of the Git automation rules ---------------------------------------------------------------------------------


def test_the_client_reads_the_teams_git_automation_rules_in_a_separate_document() -> None:
    import mi_issue_forge.clients as http
    from test_mi_issue_forge_http import CFG, call, linear, ok

    h = linear()
    h.transport.script("POST", CFG.linear_api_url, ok({"team": {"gitAutomationStates": {"nodes": [
        {"event": "start", "state": {"id": "a", "type": "started"}, "targetBranch": None},
        {"event": "merge", "state": {"id": "b", "type": "completed"}, "targetBranch": {"id": "t"}},
    ]}}}))
    assert call(h.client.git_automation_rules("team-1")) == [
        GitAutomationRule("start", "a", "started", False), GitAutomationRule("merge", "b", "completed", True),
    ]
    sent = h.transport.requests[0]["json"]
    assert (sent["operationName"], sent["query"], sent["variables"]) == (
        "GitAutomationStates", http.GIT_AUTOMATION_STATES, {"id": "team-1"},
    )
    assert "gitAutomationStates" in http.GIT_AUTOMATION_STATES and "position" not in http.GIT_AUTOMATION_STATES
    assert http.GIT_AUTOMATION_STATES != http.TEAMS  # the stage-1 document stays what it was
    assert "gitAutomationStates(first:250)" in http.GIT_AUTOMATION_STATES and "pageInfo{hasNextPage}" in http.GIT_AUTOMATION_STATES
    h.transport.script("POST", CFG.linear_api_url, ok({"team": None}))
    with pytest.raises(http.LinearError):
        call(h.client.git_automation_rules("team-1"))


def test_a_cut_off_rule_list_means_the_rules_are_unknown_and_nothing_moves(monkeypatch) -> None:
    import mi_issue_forge.clients as http
    from test_mi_issue_forge_http import CFG, call, linear, ok

    h = linear()
    node = {"event": "start", "state": {"id": "a", "type": "started"}, "targetBranch": None}
    h.transport.script("POST", CFG.linear_api_url, ok({"team": {"gitAutomationStates": {"pageInfo": {"hasNextPage": True}, "nodes": [node]}}}))
    assert call(h.client.git_automation_rules("team-1")) is None
    h.transport.script("POST", CFG.linear_api_url, ok({"team": {"gitAutomationStates": {"pageInfo": {"hasNextPage": False}, "nodes": [node]}}}))
    assert call(h.client.git_automation_rules("team-1")) == [GitAutomationRule("start", "a", "started", False)]

    import _mi_issue_forge_fakes as fakes

    async def cut_off(self, team_id):
        return None

    monkeypatch.setattr(fakes.FakeLinear, "git_automation_rules", cut_off)
    store = Store()
    issue = todo_issue(store)
    before = issue.state_id
    result, ctx, _ = go(monkeypatch, store)
    assert "CreatePromptComment" in writes(store) and "SetState" not in writes(store) and issue.state_id == before
    assert result["execute"]["errors"] == []
    assert [f["why"] for e, f in ctx.logs if e == "mi_issue_forge_exec_state_forward_none"] == ["rules_cut_off"]


# --- a failed status move never breaks the run ---------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["issue_core", "git_automation_rules", "set_state"])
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
