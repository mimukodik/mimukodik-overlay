"""The starts of stage 2 (BER-980): E1, E2, E19, E21 and what they read back from the history (the latest E1, the requests,
the send-back carried over a GitHub stop), against the pure ``exec_resume`` and ``exec_timeline`` functions.

These tests moved here unchanged from ``test_mi_issue_forge_exec_logic.py`` when the stage-2 code was split in
``exec_base``, ``exec_timeline``, ``exec_logic`` and ``exec_resume`` (the E19 redesign, S0). The scenario builders
they share with the logic tests are in ``_mi_issue_forge_exec_fakes.py``; the builders of the start tests only are
in ``_mi_issue_forge_exec_resume_fakes.py``.
"""
from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest
from _mi_issue_forge_exec_fakes import (
    APPROVE,
    CFG,
    CHANGES,
    E2_HISTORY,
    assemble,
    decide,
    decide_start,
    errored,
    f,
    fix_step,
    impl_step,
    issue,
    needs,
    returned,
    review_step,
    rounds_steps,
    seconds,
    sent_back_issue,
    store_with,
    story,
    view,
    with_cfg,
    AM,
    AUTO,
    AWAITING_APPROVAL,
    BUG,
    CR,
    EXE,
    FEATURE,
    FIX,
    HEAD,
    IMPL,
    IMPROVEMENT,
    MO,
    NH,
    RESEARCH,
    SKIP,
    WOULD,
    XL,
    ctx_for,
    eprompts,
    fix_reply,
    gh_view,
    happy_store,
    human,
    impl_reply,
    pcomment,
    pixi,
    prog,
    replied,
    review_reply,
    xprompt,
    xsession,
    xsnap,
)
from _mi_issue_forge_fakes import (
    FORMER_KEY_OWNER_ID,
    LABELS,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PROGRAM_ID,
    at,
    comment,
    hist,
    session,
)
from _mi_issue_forge_exec_resume_fakes import (
    REQUEST,
    github_stopped_send_back,
    returned_gate_am,
    todo,
)

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_resume as xr_mod
import mi_issue_forge.exec_timeline as xt_mod
import mi_issue_forge.exec_prompts as xp
from mi_issue_forge.exec_logic import ExecDecision


# --- E1, E2, E19, E21 and what they read back -------------------------------------------------------------


@pytest.mark.no_rule("reading helper of the stage-2 decisions (history, replies, requests); no row of its own")
def test_flow_events_cover_both_stages_and_only_flow_labels() -> None:
    s = xsnap(
        [IMPL],
        history=[
            prog(1, add=[ELAB := LABELS.elaborating]),
            human(2, add=[EXE]),  # not a flow label
            prog(3, add=[AWAITING_APPROVAL], remove=[ELAB]),
            human(4, remove=[AWAITING_APPROVAL]),
            prog(5, add=[IMPL]),
            human(6, add=[SKIP]),  # skip is not a flow label
        ],
    )
    events = xt_mod.flow_events(s, LABELS, XL)
    assert [e.at for e in events] == [at(1), at(3), at(4), at(5)]


@pytest.mark.rule("E1")
def test_latest_e1_is_the_program_working_label_from_no_label() -> None:
    s = issue(impl_step(), review_step(APPROVE))
    assert view(s).t1 == at(10)
    assert len(view(s).ep) == 2


@pytest.mark.rule("E1", "E19", "E21")
def test_latest_e1_ignores_e19_and_e21_but_not_a_new_e1() -> None:
    # E1, a run to needs-human, a person takes it off, E19 puts fixing: the E19 is not an E1.
    history = [
        prog(10, add=[IMPL]),
        prog(20, add=[CR], remove=[IMPL]),
        prog(30, add=[NH], remove=[CR]),
        human(40, remove=[NH]),
        prog(41, add=[FIX]),
    ]
    s = xsnap([FIX], history=history, comments=[xprompt("c1", "implement", 11, replied(impl_reply()))])
    assert view(s).t1 == at(10)
    # the same, but the program took the label off (E16) and a new E1 follows: the E1 resets
    history = [prog(10, add=[IMPL]), prog(20, remove=[IMPL]), human(25, to_state="unstarted"), prog(30, add=[IMPL])]
    assert view(xsnap([IMPL], history=history)).t1 == at(30)


@pytest.mark.rule("E1", "E3")
def test_latest_e1_of_a_coalesced_e1_and_e3_is_the_net_working_label() -> None:
    # Linear netted E1 + E3 into one entry that adds code_review: it still starts the run, at its first change.
    history = [hist(100, PROGRAM_ID, add=[CR], created=10)]
    assert view(xsnap([CR], history=history)).t1 == at(10)


@pytest.mark.rule("E1")
def test_latest_e1_is_none_without_a_working_label_write() -> None:
    assert view(xsnap([IMPL], history=[human(5, add=[IMPL])])).t1 is None
    assert view(xsnap([], state="unstarted")).t1 is None


@pytest.mark.rule("E1")
def test_e1_after_the_d2_removal_counts_as_the_first_start() -> None:
    history = [prog(1, add=[NH]), human(2, remove=[NH]), prog(3, add=[IMPL])]
    assert view(xsnap([IMPL], history=history)).t1 == at(3)


@pytest.mark.rule("E18")
def test_human_after_counts_no_actor_as_human() -> None:
    s = xsnap([IMPL], history=[hist(5, None, to_state="started"), prog(6, add=[CR]), pixi(7, add=[SKIP])])
    assert [e.at for e in xl_mod.human_after(s, at(0), CFG)] == [at(5)]


@pytest.mark.rule("E19", "E21")
def test_requests_are_people_comments_since_the_newest_gate_label_of_stage_2() -> None:
    history, comments, _ = story(impl_step(), review_step(CHANGES), gate=NH)
    comments += [
        comment("h0", at(5), user_id=OTHER_HUMAN_ID, body="before the run: never a request"),
        comment("h1", at(500), user_id=OTHER_HUMAN_ID, body="Please also keep the label on one line.\n\nThanks."),
        comment("pg", at(501), user_id=PROGRAM_ID, body="mi-issue-forge: the program's own comment"),
        comment("px", at(502), user_id=PIXI_ID, body="Pixi's own comment"),
        dataclasses.replace(comment("h2", at(503), user_id=FORMER_KEY_OWNER_ID, body="Second thought."), user_name="Gábor"),
    ]
    s = xsnap([NH], history=history, comments=comments)
    got = view(s).requests()
    assert [r.body for r in got] == ["Please also keep the label on one line.\n\nThanks.", "Second thought."]
    assert [r.name for r in got] == ["a person", "Gábor"]
    assert got[0].date == (at(500)).date().isoformat()


@pytest.mark.rule("E19", "E21")
def test_requests_skip_a_comment_without_user() -> None:
    history, comments, _ = story(impl_step(), gate=NH)
    comments += [
        comment("i", at(500), user_id=None, body="synced by an integration"),
        comment("h", at(501), user_id=OTHER_HUMAN_ID, body="A real request."),
    ]
    got = view(xsnap([NH], history=history, comments=comments)).requests()
    assert [r.body for r in got] == ["A real request."]


@pytest.mark.rule("E1")
def test_requests_are_empty_without_a_stage_2_gate_and_before_the_latest_e1() -> None:
    s = issue(impl_step(), extra_comments=[comment("h", at(500), user_id=OTHER_HUMAN_ID, body="hello")])
    assert view(s).requests() == ()  # the first start has no request, ever
    # an old gate (before a new E1) does not carry over
    history = [prog(1, add=[IMPL]), prog(2, add=[NH], remove=[IMPL]), prog(20, remove=[NH]), prog(30, add=[IMPL])]
    s = xsnap([IMPL], history=history, comments=[comment("h", at(10), user_id=OTHER_HUMAN_ID, body="old")])
    assert view(s).requests() == ()


@pytest.mark.rule("E19", "E21")
def test_the_requests_stay_in_every_later_prompt_until_the_next_gate() -> None:
    history, comments, _ = story(impl_step(), review_step(CHANGES), gate=NH)
    comments.append(comment("h1", at(500), user_id=OTHER_HUMAN_ID, body="Do it this way."))
    history.append(human(600, remove=[NH]))
    history.append(prog(601, add=[FIX]))
    s = xsnap([FIX], history=history, comments=comments)
    assert [r.body for r in view(s).requests()] == ["Do it this way."]


@pytest.mark.rule("E1")
def test_e01_starts() -> None:
    d = decide_start(todo())
    assert d == ExecDecision(
        row="E1", reason="E1_START", add=frozenset({IMPL}), prompt=("implement", xp.ExecContext(kind="implement"))
    )


@pytest.mark.rule("E1", "D-2")
def test_e01_d2_swaps_leftover_awaiting_approval_in_one_update() -> None:
    real = xr_mod.exec_start_kind  # the real BER-978 shape: a stage-1 finish in Triage, then approved
    d = decide_start(todo([AWAITING_APPROVAL], history=[prog(1, add=[AWAITING_APPROVAL])]))
    assert (d.row, d.add, d.remove) == ("E1", frozenset({IMPL}), frozenset({AWAITING_APPROVAL}))
    assert d.prompt is not None and d.prompt[0] == "implement" and d.prompt[1].requests == ()
    assert real(todo([AWAITING_APPROVAL]), LABELS, XL, [], CFG) == "new"


@pytest.mark.rule("E1", "D-2")
def test_e01_leftover_needs_human_waits() -> None:
    # D-2: the left-over stage-1 pixi-needs-human is not E1's to take off; a person removes it (then E19)
    s = todo([NH], history=[prog(1, add=[NH]), human(2, to_state="unstarted", from_state="triage")])  # stage 1 wrote it in Triage
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) is None  # the label makes it an in-progress issue
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove) == ("noop", "leftover_needs_human", frozenset(), frozenset())
    assert decide_start(s).row == "noop"


@pytest.mark.rule("E1")
@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"labels": [SKIP]}, "E1_SKIP"),
        ({"state": "triage"}, "E1_NOT_TODO"),
        ({"state": "started"}, "E1_NOT_TODO"),
        ({"state": "backlog"}, "E1_NOT_TODO"),
        ({"delegate": PIXI_ID}, "E1_PIXI_DELEGATE"),
        ({"labels": [ELAB_ := LABELS.elaborating]}, "E1_STAGE1_LABEL"),
        ({"labels": [LABELS.plan_review]}, "E1_STAGE1_LABEL"),
        ({"comments": [comment("u", at(1), user_id=OTHER_HUMAN_ID, sess=session("active"))]}, "E1_UNFINISHED_SESSION"),
    ],
)
def test_e01_negatives(kwargs, reason) -> None:
    kw = {"state": "unstarted", **kwargs}
    d = decide_start(xsnap(kw.pop("labels", []), **kw))
    assert (d.row, d.reason, d.prompt, d.add) == ("noop", reason, None, frozenset())


@pytest.mark.rule("E1")
def test_e01_needs_pixi_execute_and_no_stage_2_label() -> None:
    assert decide_start(xsnap([], state="unstarted", execute=False)).reason == "NOT_A_CANDIDATE"
    assert decide_start(todo([IMPL])).reason == "NOT_A_CANDIDATE"  # a working label: in progress, not a start


@pytest.mark.rule("E1")
def test_e01_limit_counts_running_issues() -> None:
    assert decide_start(todo(), running=CFG.execution_concurrency).reason == "E1_LIMIT"
    assert decide_start(todo(), running=CFG.execution_concurrency - 1).row == "E1"
    one = with_cfg(execution_concurrency=1)
    assert decide_start(todo(), running=1, cfg=one).reason == "E1_LIMIT"


@pytest.mark.rule("E1")
def test_e01_an_unfinished_earlier_prompt_blocks() -> None:
    old = xprompt("c1", "implement", 5, xsession("active"))
    d = decide_start(todo(comments=[old]))
    assert d.reason in ("E1_UNFINISHED_SESSION", "E1_UNFINISHED_PROMPT")


@pytest.mark.rule("E1")
def test_e01_after_working_label_takeover_waits_for_a_todo_move() -> None:
    # E17: a person took pixi-implementing off during a run. The issue is in Todo, but Pixi starts over
    # only after a person moved it into an unstarted state again.
    taken = [prog(10, add=[IMPL]), human(20, remove=[IMPL])]
    d = decide_start(todo(history=taken))
    assert (d.row, d.reason) == ("noop", "E1_E17_GUARD")
    moved = taken + [human(30, to_state="started"), human(40, to_state="unstarted")]
    assert decide_start(todo(history=moved)).row == "E1"
    # the move into Todo must be a person's, and later than the removal
    early = [human(5, to_state="unstarted"), *taken]
    assert decide_start(todo(history=early)).reason == "E1_E17_GUARD"
    by_program = taken + [prog(30, to_state="unstarted")]
    assert decide_start(todo(history=by_program)).reason == "E1_E17_GUARD"


@pytest.mark.rule("E1")
def test_e01_after_the_program_took_the_label_off_needs_no_todo_move() -> None:
    for e in (prog(20, remove=[IMPL]),):  # E16 / E18 are the program's: no guard
        assert decide_start(todo(history=[prog(10, add=[IMPL]), e])).row == "E1"
    # a person taking a gate label off is not E17 either (that is E19/E21 or nothing)
    gate_removed = [prog(10, add=[IMPL]), prog(20, add=[NH], remove=[IMPL]), prog(25, remove=[NH])]
    assert decide_start(todo(history=gate_removed)).row == "E1"


@pytest.mark.rule("E1", "E1_TYPE_LABEL")
def test_e01_type_label_count() -> None:
    d = decide_start(xsnap([], state="unstarted", code_type=None))
    assert (d.row, d.reason, d.add, d.comment) == ("E2", "E1_TYPE_LABEL", frozenset({NH}), ("E1_TYPE_LABEL", {"n": "0"}))
    d = decide_start(xsnap([FEATURE], state="unstarted"))  # BUG from xsnap + FEATURE
    assert (d.reason, d.comment) == ("E1_TYPE_LABEL", ("E1_TYPE_LABEL", {"n": "2"}))
    for t in (BUG, FEATURE, IMPROVEMENT):
        assert decide_start(xsnap([], state="unstarted", code_type=t)).row == "E1"


@pytest.mark.rule("E1")
def test_e01_type_label_with_the_d2_swap_removes_the_leftover_approval() -> None:
    d = decide_start(xsnap([AWAITING_APPROVAL], state="unstarted", code_type=None))
    assert (d.row, d.add, d.remove) == ("E2", frozenset({NH}), frozenset({AWAITING_APPROVAL}))


@pytest.mark.rule("E2", "E2_RESEARCH")
def test_e02_research_goes_to_needs_human() -> None:
    d = decide_start(xsnap([], state="unstarted", code_type=RESEARCH))
    assert d == ExecDecision(row="E2", reason="E2_RESEARCH", add=frozenset({NH}), comment=("E2_RESEARCH", {}))
    d = decide_start(xsnap([AWAITING_APPROVAL], state="unstarted", code_type=RESEARCH))
    assert (d.remove, d.add) == (frozenset({AWAITING_APPROVAL}), frozenset({NH}))
    both = decide_start(xsnap([RESEARCH], state="unstarted", code_type=BUG))  # Research wins over a code type
    assert both.reason == "E2_RESEARCH"


@pytest.mark.rule("E2")
def test_e02_is_not_held_back_by_the_limit() -> None:
    d = decide_start(xsnap([], state="unstarted", code_type=RESEARCH), running=CFG.execution_concurrency)
    assert d.row == "E2"
    d = decide_start(xsnap([], state="unstarted", code_type=None), running=99)
    assert d.row == "E2"


@pytest.mark.rule("E2", "E1")
def test_e02_still_needs_the_e1_conditions() -> None:
    assert decide_start(xsnap([SKIP], state="unstarted", code_type=RESEARCH)).reason == "E1_SKIP"
    assert decide_start(xsnap([], state="started", code_type=RESEARCH)).reason == "E1_NOT_TODO"


@pytest.mark.rule("E19", "E2", "E2_RESEARCH")
def test_e19_research_is_e02_again() -> None:
    # E2 put needs-human, a person took it off, pixi-execute stays: E2 again, not an implementation.
    s = xsnap([], state="unstarted", code_type=RESEARCH, history=[prog(1, add=[NH]), human(2, remove=[NH])])
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
    d = decide_start(s)
    assert (d.row, d.reason, d.comment) == ("E2", "E2_RESEARCH", ("E2_RESEARCH", {}))
    # also from a started state, and a real run's return
    s = issue(impl_step("Needs human: this is a research issue"), gate=NH, code_type=RESEARCH)
    s = dataclasses.replace(s, label_ids=s.label_ids - {NH}, history=(*s.history, human(500, remove=[NH])))
    assert decide_start(s).reason == "E2_RESEARCH"


@pytest.mark.rule("E2")
def test_e2_needs_human_is_stage_2s_and_a_stage_1_one_is_not() -> None:
    s = xsnap([NH], state="unstarted", code_type=None, execute=True, history=E2_HISTORY)
    fe = xl_mod.flow_timeline(s, LABELS, XL, [], CFG)[-1]
    assert (fe.stage2, fe.prerun) == (True, True)
    assert xl_mod.stage2_put_needs_human(s, LABELS, XL, [], CFG)
    # written in Triage (stage 1), then approved: not stage 2's
    stage1 = [prog(1, add=[NH]), human(2, add=[EXE], to_state="unstarted", from_state="triage")]
    s = xsnap([NH], state="unstarted", history=stage1)
    assert not xl_mod.stage2_put_needs_human(s, LABELS, XL, [], CFG)
    # stage 1's Duplicate close is not an E2 either, even with pixi-execute on
    dup = [human(1, add=[EXE]), prog(2, add=[NH], to_state="duplicate", from_state="triage")]
    assert not xl_mod.stage2_put_needs_human(xsnap([NH], state="duplicate", history=dup), LABELS, XL, [], CFG)


@pytest.mark.rule("E19", "E2", "E19_E2_FIRST_START", "D-13")
def test_e19_after_e2_continues_with_the_persons_request() -> None:
    history = [*E2_HISTORY, human(8, add=[BUG], remove=[NH])]
    s = xsnap([], state="unstarted", code_type=BUG, history=history, comments=[REQUEST])
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
    d = decide_start(s)
    assert (d.row, d.reason, d.add) == ("E19", "E19_E2_FIRST_START", frozenset({IMPL}))
    kind, ctx = d.prompt
    assert kind == "implement" and [r.body for r in ctx.requests] == [REQUEST.body]


@pytest.mark.rule("E19", "E2", "E1_TYPE_LABEL", "E2_RESEARCH")
def test_e19_after_e2_keeps_the_type_label_rule_and_research() -> None:
    history = [*E2_HISTORY, human(8, remove=[NH])]
    none = xsnap([], state="unstarted", code_type=None, history=history, comments=[REQUEST])
    d = decide_start(none)  # the person did not add a type label: E2 again, not an implementation
    assert (d.row, d.reason, d.comment) == ("E2", "E1_TYPE_LABEL", ("E1_TYPE_LABEL", {"n": "0"}))
    research = xsnap([], state="unstarted", code_type=RESEARCH, history=history, comments=[REQUEST])
    assert decide_start(research).reason == "E2_RESEARCH"
    assert decide_start(xsnap([], state="unstarted", history=history), running=CFG.execution_concurrency).reason == "E19_LIMIT"


@pytest.mark.rule("E2")
def test_the_request_of_an_e2_continuation_stays_in_the_prompts_after_the_start() -> None:
    history = [*E2_HISTORY, human(8, add=[BUG], remove=[NH]), prog(9, add=[IMPL])]
    s = xsnap([IMPL], state="started", history=history, comments=[REQUEST, xprompt("c1", "implement", 10, None)])
    v = view(s)
    assert v.t1 == at(9) and [r.body for r in v.requests()] == [REQUEST.body]


@pytest.mark.rule("E19")
def test_e19_continuation_targets_no_pr() -> None:
    s = returned(impl_step("Needs human: no access to the repo"))
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    d = decide_start(s)  # no pull request: no GitHub read
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_TO_IMPLEMENTING", frozenset({IMPL}), False)
    assert d.prompt[0] == "implement" and [r.body for r in d.prompt[1].requests] == ["Please look again."]
    assert assemble(d)


@pytest.mark.rule("E19")
def test_e19_continuation_targets_closed() -> None:
    s = returned(impl_step(), review_step(review_reply("Needs human", blocked="x")))
    d = decide_start(s, gh=gh_view(store_with(state="closed")))
    assert (d.row, d.reason, d.add, d.prompt[0]) == ("E19", "E19_TO_IMPLEMENTING", frozenset({IMPL}), "implement")


@pytest.mark.rule("E19", "E19_TO_CODE_REVIEW")
def test_e19_continuation_targets_open_no_review() -> None:
    s = returned(impl_step(), gate=NH)  # a draft blocked the review (E4); the person fixed it
    need = needs(decide_start, s)
    assert (need.repo, need.number, need.gate) == ("mi-bolt", 431, False)
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.add, d.prompt[0]) == ("E19_TO_CODE_REVIEW", frozenset({CR}), "pr_review")
    assert (d.prompt[1].round, d.prompt[1].head_sha, d.send_back) == (1, HEAD, False)
    assert [r.body for r in d.prompt[1].requests] == ["Please look again."]
    assert assemble(d)


@pytest.mark.rule("E19")
def test_e19_continuation_targets_open_reviewed() -> None:
    s = returned(impl_step(), review_step(review_reply("Needs human", blocked="x")))
    # a review exists, but it was a Needs human verdict with no findings: fixing, with nothing open
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.add, d.prompt[0]) == ("E19_TO_FIXING", frozenset({FIX}), "fix")
    s = returned(impl_step(), review_step(CHANGES))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert d.prompt[1].findings == (f(1),) and d.prompt[1].round == 1 and d.send_back is False
    assert assemble(d)


@pytest.mark.rule("E19", "E19_TO_CODE_REVIEW")
def test_e19_continuation_after_an_errored_review_is_the_first_review_again() -> None:
    s = returned(impl_step(), errored("pr_review", ctx_for("pr_review")), errored("pr_review", ctx_for("pr_review"), sid="e2"),
                 errored("pr_review", ctx_for("pr_review"), sid="e3"))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[1].round) == ("E19_TO_CODE_REVIEW", 1)  # not review 2: the first never finished
    assert "Report every finding you have." in assemble(d)


@pytest.mark.rule("E19", "D-9")
def test_e19_merged_pr_takes_pixi_execute_off_and_starts_nothing() -> None:
    """BER-980 V10: the pull request is merged already, so there is nothing to implement, review or fix; the
    program takes pixi-execute off like E20 (a person restarts the issue by putting it on again)."""
    s = returned(impl_step(), review_step(CHANGES))
    d = decide_start(s, gh=gh_view(store_with(state="closed", merged=True)))
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.comment) == ("E19", "E19_PR_MERGED", frozenset(), frozenset({EXE}), None, None)
    assert not d.send_back
    # a left-over stage-1 awaiting-approval goes in the same write
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left, gh=gh_view(store_with(state="closed", merged=True))).remove == frozenset({EXE, AWAITING_APPROVAL})
    # it waits for a free slot like any return
    assert decide_start(s, running=CFG.execution_concurrency).reason == "E19_LIMIT"


@pytest.mark.rule("E19", "E10", "D-13")
def test_e19_send_back_after_e10_adds_two_rounds() -> None:
    s = returned(*rounds_steps(3), comment_body="Cover the empty cart too.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.add) == ("E19", "E19_TO_FIXING", True, frozenset({FIX}))
    kind, ctx = d.prompt
    assert (kind, ctx.round) == ("fix", 4)
    assert [x.id for x in ctx.findings] == [4] and [r.body for r in ctx.requests] == ["Cover the empty cart too."]
    assert assemble(d)


@pytest.mark.rule("E19")
def test_e19_send_back_with_a_closed_pr_implements_again_with_the_request() -> None:
    s = returned(*rounds_steps(3), comment_body="Start over.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    d = decide_start(s, gh=gh_view(store_with(state="closed")))
    assert (d.reason, d.send_back, d.prompt[0]) == ("E19_TO_IMPLEMENTING", True, "implement")


@pytest.mark.rule("E19")
def test_e19_other_causes_are_a_continuation_without_a_send_back() -> None:
    s = returned(*rounds_steps(1))  # the person took the gate off after a plain Changes requested + needs human
    assert decide_start(s, gh=gh_view(happy_store())).send_back is False


@pytest.mark.rule("E19")
def test_e19_waits_for_the_limit() -> None:
    s = returned(impl_step("Needs human: x"))
    assert decide_start(s, running=CFG.execution_concurrency).reason == "E19_LIMIT"
    assert decide_start(s, running=CFG.execution_concurrency - 1).row == "E19"


@pytest.mark.rule("E19")
@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"labels": [SKIP]}, "E19_SKIP"),
        ({"delegate": PIXI_ID}, "E19_PIXI_DELEGATE"),
        ({"state": "triage"}, "E19_STATE"),
        ({"state": "completed"}, "E19_STATE"),
        ({"state": "backlog"}, "E19_STATE"),
    ],
)
def test_e19_negatives(kwargs, reason) -> None:
    labels_ = kwargs.pop("labels", [])
    base = returned(impl_step("Needs human: x"), **{k: v for k, v in kwargs.items() if k != "state"})
    s = dataclasses.replace(base, label_ids=base.label_ids | set(labels_), state_type=kwargs.get("state", base.state_type))
    assert decide_start(s).reason == reason


@pytest.mark.rule("E19")
def test_e19_needs_pixi_execute() -> None:
    s = returned(impl_step("Needs human: x"), execute=False)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) is None


@pytest.mark.rule("E19")
def test_e19_started_state_is_fine_in_progress_and_in_review() -> None:
    for state in ("started", "unstarted"):
        assert decide_start(returned(impl_step("Needs human: x"), state=state)).row == "E19"


@pytest.mark.rule("E19", "E1_TYPE_LABEL", "E2_RESEARCH", "D-2")
def test_e19_d2_stage1_leftover_needs_human_returns_without_request() -> None:
    # a stage-1 pixi-needs-human (on a Todo issue with pixi-execute) that a person removes: the first start
    s = xsnap([], state="unstarted",
              history=[prog(1, add=[NH]), human(2, remove=[NH], to_state="unstarted", from_state="triage")],
              comments=[comment("h", at(3), user_id=OTHER_HUMAN_ID, body="Approved, go.")])
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_D2_FIRST_START", frozenset({IMPL}), False)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement"))  # no human request
    # E1's checks run too: the type labels, the limit
    assert decide_start(dataclasses.replace(s, label_ids=s.label_ids - {BUG})).reason == "E1_TYPE_LABEL"
    assert decide_start(s, running=CFG.execution_concurrency).reason == "E19_LIMIT"
    assert decide_start(dataclasses.replace(s, label_ids=s.label_ids | {RESEARCH} - {BUG})).reason == "E2_RESEARCH"


@pytest.mark.rule("E19", "D-2")
def test_e19_d2_after_an_earlier_run_starts_clean() -> None:
    # stage 2 ran, was taken off; stage 1 re-elaborated and left a needs-human; a person removes it
    history, comments, _ = story(impl_step(), review_step(CHANGES))
    history += [
        prog(500, remove=[CR]),
        human(550, to_state="triage", from_state="unstarted"),  # back in Triage: stage 1 works on it again
        prog(600, add=[NH]),
        human(700, remove=[NH], to_state="unstarted", from_state="triage"),
    ]
    s = xsnap([], state="unstarted", history=history, comments=comments)
    d = decide_start(s)
    assert (d.reason, d.prompt[0], d.prompt[1].requests) == ("E19_D2_FIRST_START", "implement", ())


@pytest.mark.rule("E1", "E19", "D-2")
def test_e01_not_e19_after_old_stage1_needs_human_removal() -> None:
    # An old removal does not make the issue returning once the program wrote a stage-1 label after it.
    history = [
        human(1, remove=[NH]),
        prog(2, add=[LABELS.elaborating]),
        prog(3, add=[AWAITING_APPROVAL], remove=[LABELS.elaborating]),
        human(4, to_state="unstarted"),
    ]
    s = xsnap([AWAITING_APPROVAL], state="unstarted", history=history)
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
    d = decide_start(s)
    assert (d.row, d.remove) == ("E1", frozenset({AWAITING_APPROVAL}))


@pytest.mark.rule("E1")
def test_a_human_removing_the_approval_label_is_not_returning() -> None:
    # the 13th case: approval = Todo and take pixi-awaiting-approval off. The removal is not a gate of stage 2.
    history = [prog(3, add=[AWAITING_APPROVAL]), human(4, remove=[AWAITING_APPROVAL], to_state="unstarted")]
    s = xsnap([], state="unstarted", history=history)
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
    assert decide_start(s).row == "E1"


@pytest.mark.rule("E19", "E19_ROUNDS_SEND_BACK_LEFT", "D-13")
def test_e19_next_step_a_fix_over_the_budget_is_the_m3_stop() -> None:
    """BER-980 M3 (user 2026-10-20): a continuation whose next step is a fix beyond the budget is like E10:
    no send-back yet -> pixi-needs-human with the E10 comment (one send-back gives +EXTRA_ROUNDS)."""
    # a needs-human verdict at round 3 (E12), a person removes it: the next step would be fix 4
    s = returned(*rounds_steps(3, "changes"), comment_body="Try again.", stop=None)
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == (
        "E19", "E19_ROUNDS_SEND_BACK_LEFT", frozenset({NH}), frozenset(), None, False,
    )
    code, params = d.comment
    assert code == "E10_ROUNDS_SEND_BACK_LEFT" == xl_mod.BUDGET_STOP_CODE
    assert params["pr"] == "mi-bolt#431" and params["rounds"] == 3 and params["extra"] == 2
    assert params["findings"].startswith("- F4 [blocking]")
    # the left-over awaiting-approval label goes with it
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left, gh=gh_view(happy_store())).remove == frozenset({AWAITING_APPROVAL})
    # it waits for a free slot (implementer choice)
    assert decide_start(s, running=CFG.execution_concurrency).reason == "E19_LIMIT"
    # inside the budget it is an ordinary continuation
    inside = returned(*rounds_steps(2, "changes"), comment_body="Try again.")
    assert decide_start(inside, gh=gh_view(happy_store())).reason == "E19_TO_FIXING"


@pytest.mark.rule("E19", "D-13")
def test_e19_after_the_m3_stop_the_removal_is_the_send_back() -> None:
    """The person removes the needs-human the M3 stop put on: that is the one send-back (+2 rounds)."""
    s = returned(*rounds_steps(3, "changes"), comment_body="Cover the empty cart too.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.prompt[0], d.prompt[1].round) == ("E19", "E19_TO_FIXING", True, "fix", 4)
    # the request is quoted with the send-back heading, not the answer heading
    assert [r.sent_back for r in d.prompt[1].requests] == [True]
    assert "Sent back by" in assemble(d)


@pytest.mark.rule("E19", "E2", "D-13")
def test_e19_the_m3_stop_is_a_needs_human_write_without_a_prompt_but_its_removal_is_no_e2_first_start() -> None:
    """The M3 stop writes pixi-needs-human alone (no flow label changes with it, no prompt before it): without
    care that looks like E2's write, and the person's removal would restart the issue with the full budget."""
    history, comments, _ = story(*rounds_steps(3, "changes"), gate=NH)
    t = max(e.at for e in history)
    history.append(human(seconds(t) + 5, remove=[NH]))  # the first answer: the next step would be fix 4
    comments.append(comment("hq1", t + timedelta(seconds=3), user_id=OTHER_HUMAN_ID, body="Use the staging login."))
    history.append(prog(seconds(t) + 20, add=[NH]))  # the M3 stop (E19 -> needs-human) ...
    comments.append(pcomment("stop", seconds(t) + 21, "E10_ROUNDS_SEND_BACK_LEFT"))
    history.append(human(seconds(t) + 40, remove=[NH]))  # ... and the person removes it again, with no new comment
    s = xsnap([], state="started", history=history, comments=comments)
    assert not xr_mod._is_e2_continuation(s, LABELS, XL, eprompts(s), CFG)
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.prompt[0], d.prompt[1].round) == ("E19", "E19_TO_FIXING", True, "fix", 4)


@pytest.mark.rule("E19", "E19_ROUNDS_SEND_BACK_LEFT", "D-13")
def test_e19_a_lost_budget_stop_comment_is_written_again_not_taken_for_a_send_back() -> None:
    """Without the comment on the issue the removal is no send-back: the M3 rule stops again (self-heals)."""
    s = returned(*rounds_steps(3, "changes"), comment_body="Cover the empty cart too.", stop=None)
    assert decide_start(s, gh=gh_view(happy_store())).reason == "E19_ROUNDS_SEND_BACK_LEFT"


@pytest.mark.rule("E19", "E19_MANUAL_ONLY", "D-13")
def test_e19_after_the_send_back_the_same_situation_is_manual_only() -> None:
    base = sent_back_issue(2)
    history = [*base.history, prog(5000, add=[NH], remove=[CR]), human(5010, remove=[NH])]
    s = dataclasses.replace(base, label_ids=base.label_ids - {CR}, history=tuple(history))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.prompt) == ("E19", "E19_MANUAL_ONLY", frozenset({MO}), None)
    assert d.comment == ("E19_MANUAL_ONLY", {})
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left, gh=gh_view(happy_store())).remove == frozenset({AWAITING_APPROVAL})


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19")
def test_b_e19_after_e4_after_a_fix_is_the_review_of_that_fix() -> None:
    """BER-980 (b) (user 2026-10-20): the PR check failed after a fix (E4_PR_CHECK_AFTER_FIX), a person fixed the
    pull request and removed pixi-needs-human: the next step is the review of that fix; no new fix, no round used."""
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),))]
    s = returned(*steps, stop="E4_PR_CHECK", comment_body="Marked it ready.")
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_TO_CODE_REVIEW", frozenset({CR}), False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.head_sha) == ("pr_review", 2, HEAD)  # the second review; the fix round count is untouched
    assert view(s).rounds_used == 1
    assert [x.finding.id for x in ctx.previous_findings] == [1]  # the fix reply's answer goes to the reviewer
    assert [r.body for r in ctx.requests] == ["Marked it ready."]
    assert assemble(d)


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19")
def test_b_the_review_of_the_fix_needs_no_fix_budget() -> None:
    # all three fix rounds are used and the third fix failed the PR check: still a review, not the M3 stop
    steps = [*rounds_steps(2), fix_step(fix_reply([(3, "Fixed", "x")]), round=3, findings=(f(3),))]
    s = returned(*steps, stop="E4_PR_CHECK")
    v = view(s)
    assert v.rounds_used == 3 and v.rounds_used + 1 > v.budget
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back) == ("E19", "E19_TO_CODE_REVIEW", False)


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19")
def test_b_only_an_e4_stop_after_a_fix_reviews_the_fix() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),))]
    # another stop reason (a person-handled question, here a lost E4 comment) is a continuation: a new fix
    assert decide_start(returned(*steps, stop=None), gh=gh_view(happy_store())).reason == "E19_TO_FIXING"
    assert decide_start(returned(*steps, stop="E15_QUESTION"), gh=gh_view(happy_store())).reason == "E19_TO_FIXING"
    # a fix that asked a question has no result to review
    asked = [impl_step(), review_step(CHANGES), fix_step("Needs human: I need the staging password", findings=(f(1),))]
    assert decide_start(returned(*asked, stop="E4_PR_CHECK"), gh=gh_view(happy_store())).reason == "E19_TO_FIXING"
    # an E4 after the implement step is the first review, as before
    first = returned(impl_step(), stop="E4_PR_CHECK")
    assert decide_start(first, gh=gh_view(happy_store())).reason == "E19_TO_CODE_REVIEW"
    # a pull request that is no longer open is still handled before the review
    closed = decide_start(returned(*steps, stop="E4_PR_CHECK"), gh=gh_view(store_with(state="closed")))
    assert closed.reason == "E19_TO_IMPLEMENTING"


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE")
@pytest.mark.parametrize("code", ["E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE"])
def test_c_a_send_back_stopped_only_by_github_is_carried_over(code) -> None:
    """BER-980 (c) (user 2026-10-20): the request counts from the send-back (its comments and the later human
    comments), with the "Sent back by" header, and the send-back counts (SENT_BACK comment, +EXTRA_ROUNDS)."""
    s = github_stopped_send_back(code)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    v = view(s)
    assert [(r.body, r.sent_back) for r in v.requests()] == [("Please change the title.", True), ("Use the new copy too.", True)]
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.add, d.prompt[0]) == ("E19", "E19_TO_FIXING", True, frozenset({FIX}), "fix")
    assert [r.body for r in d.prompt[1].requests] == ["Please change the title.", "Use the new copy too."]
    assert d.prompt[1].round == 1  # the approving review left no findings: the rounds continue
    body = assemble(d)
    assert "Sent back by" in body and "Answered by" not in body


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNREADABLE")
def test_c_a_github_stop_after_the_posted_send_back_still_carries_the_request() -> None:
    """The E21 decision was applied (label write plus SENT_BACK comment), then E6 hit the GitHub error: the
    request and the header are carried; the send-back is not counted a second time."""
    s = github_stopped_send_back("E25_GITHUB_UNREADABLE", via_label=True)
    v = view(s)
    assert [(r.body, r.sent_back) for r in v.requests()] == [("Please change the title.", True), ("Use the new copy too.", True)]
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back) == ("E19", "E19_TO_FIXING", False)
    assert [r.body for r in d.prompt[1].requests] == ["Please change the title.", "Use the new copy too."]
    assert "Sent back by" in assemble(d)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNREADABLE")
def test_c_a_carried_send_back_skips_the_budget_stop() -> None:
    # all three fix rounds are used and the last review approved; the send-back is stopped by GitHub
    hist, comm, cur = story(*rounds_steps(3, "approve"), gate=AM)
    base = xsnap([], state="started", history=hist, comments=comm)
    s = github_stopped_send_back("E25_GITHUB_UNREADABLE", base=base)
    assert view(s).rounds_used >= view(s).budget
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back) == ("E19", "E19_TO_FIXING", True)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE")
def test_c_repeated_github_stops_are_looked_through() -> None:
    s = github_stopped_send_back("E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE", answers=("fixed the token", "fixed the repo access"))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.send_back) == ("E19_TO_FIXING", True)
    assert [r.body for r in d.prompt[1].requests] == ["Please change the title.", "fixed the token", "fixed the repo access"]
    assert "Sent back by" in assemble(d)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E19_MANUAL_ONLY", "E25_GITHUB_UNREADABLE")
def test_c_the_second_send_back_is_manual_only_even_when_github_stopped_it_first() -> None:
    base = sent_back_issue(1, final="approve")
    history = [*base.history, prog(5000, add=[AM], remove=[CR])]
    base = dataclasses.replace(base, history=tuple(history), label_ids=base.label_ids - {CR})
    s = github_stopped_send_back("E25_GITHUB_UNREADABLE", base=base)
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.prompt) == ("E19", "E19_MANUAL_ONLY", frozenset({MO}), None)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNREADABLE")
def test_c_a_github_stop_after_an_ordinary_question_is_not_a_send_back() -> None:
    # needs-human of the implement step (E5), the person answers, GitHub stops the continuation: no send-back
    history, comments, _ = story(impl_step("Needs human: no access to the repo"), gate=NH)
    t = seconds(max(e.at for e in history))
    comments.append(comment("answer", at(t + 3), user_id=OTHER_HUMAN_ID, body="Use the deploy key."))
    history.append(human(t + 5, remove=[NH]))
    history.append(prog(t + 20, add=[NH]))
    comments.append(pcomment("stop", t + 21, "E25_GITHUB_UNREADABLE"))
    comments.append(comment("answer2", at(t + 25), user_id=OTHER_HUMAN_ID, body="Fixed the token."))
    history.append(human(t + 30, remove=[NH]))
    s = xsnap([], state="started", history=history, comments=comments)
    v = view(s)
    assert [(r.body, r.sent_back) for r in v.requests()] == [("Fixed the token.", False)]
    d = decide_start(s)
    assert d.send_back is False and "Sent back by" not in assemble(d)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNREADABLE")
def test_c_e6_repairs_a_missing_send_back_comment_of_a_carried_send_back() -> None:
    s = github_stopped_send_back("E25_GITHUB_UNREADABLE")
    t = seconds(max(e.at for e in s.history))
    s = dataclasses.replace(s, label_ids=s.label_ids | {FIX}, history=(*s.history, prog(t + 5, add=[FIX])))
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.send_back, d.prompt[0]) == ("E6", True, "fix")
    assert [r.body for r in d.prompt[1].requests] == ["Please change the title.", "Use the new copy too."]


@pytest.mark.rule("E21")
def test_e21_send_back_targets() -> None:
    s = returned_gate_am(*rounds_steps(0, "approve"))
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E21"
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.add, d.prompt[0]) == ("E21", "E21_TO_FIXING", True, frozenset({FIX}), "fix")
    kind, ctx = d.prompt
    assert (ctx.round, ctx.findings) == (1, ())  # the review approved: an empty list, the round continues
    assert [r.body for r in ctx.requests] == ["Please change the title."]
    assert assemble(d)
    d = decide_start(s, gh=gh_view(store_with(state="closed")))
    assert (d.reason, d.prompt[0], d.send_back) == ("E21_TO_IMPLEMENTING", "implement", True)
    d = decide_start(s, gh=gh_view(store_with(state="closed", merged=True)))
    assert (d.row, d.reason, d.remove, d.prompt, d.send_back) == ("E21", "E21_PR_MERGED", frozenset({EXE}), None, False)


@pytest.mark.rule("E21", "D-13")
def test_e21_round_numbers_continue() -> None:
    s = returned_gate_am(*rounds_steps(2, "approve"))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.prompt[1].round, d.prompt[1].findings) == (3, ())
    assert xp.exec_program_text  # the golden fix-request (round 4) is assembled by the prompt tests


@pytest.mark.rule("E21")
def test_e21_after_shadow_yes_uses_the_send_back() -> None:
    history, comments, _ = story(impl_step(), review_step(APPROVE), gate=AM)
    history[-1] = prog(history[-1].at.timestamp() - at(0).timestamp(), add=[AM, WOULD], remove=[CR])
    t = max(e.at for e in history)
    history.append(human(seconds(t) + 5, remove=[AM]))
    s = xsnap([WOULD], state="started", history=history, comments=comments)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E21"
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.send_back) == ("E21", True)  # a "would have merged: yes" still uses the one send-back


@pytest.mark.rule("E21", "E21_MANUAL_ONLY", "D-13")
def test_e21_second_send_back_is_manual_only() -> None:
    base = sent_back_issue(1, final="approve")
    history = [*base.history, prog(5000, add=[AM], remove=[CR]), human(5010, remove=[AM])]
    s = dataclasses.replace(base, label_ids=base.label_ids - {CR}, history=tuple(history))
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.prompt, d.comment) == ("E21", "E21_MANUAL_ONLY", frozenset({MO}), None, ("E21_MANUAL_ONLY", {}))
    # the manual-only outcome takes no slot: the limit does not stop it
    assert decide_start(s, running=99).reason == "E21_MANUAL_ONLY"


@pytest.mark.rule("E21")
def test_e21_waits_for_the_limit() -> None:
    s = returned_gate_am(*rounds_steps(0, "approve"))
    assert decide_start(s, running=CFG.execution_concurrency).reason == "E21_LIMIT"


@pytest.mark.rule("D-2", "D-7")
def test_exec_in_scope_follows_the_needs_human_ownership_rule() -> None:
    def scope(s):
        return xt_mod.exec_in_scope(s, LABELS, XL, eprompts(s), CFG)

    assert scope(xsnap([IMPL])) and scope(xsnap([CR])) and scope(xsnap([FIX])) and scope(xsnap([AM]))
    assert not scope(xsnap([MO])) and not scope(xsnap([AUTO])) and not scope(xsnap([]))
    # a stage-1 left-over needs-human: stage 2's only with pixi-execute on, or a stage-2 prompt on it
    assert scope(xsnap([NH], state="unstarted", history=[prog(1, add=[NH])]))  # D-2: the issue waits
    assert not scope(xsnap([NH], state="backlog", history=[prog(1, add=[NH])], execute=False))
    assert not scope(xsnap([NH], state="triage", history=[prog(1, add=[NH])]))  # in Triage: only if stage 2 put it
    stage2_put = issue(impl_step("Needs human: x"), gate=NH, state="triage")
    assert scope(stage2_put)
    # with a stage-2 prompt on it, even without pixi-execute: stage 2's (E16 then takes its own label off)
    assert scope(issue(impl_step("Needs human: x"), gate=NH, execute=False))


@pytest.mark.rule("E2", "E2_RESEARCH", "E10")
def test_program_comment_after_reads_the_comment_written_with_a_label_write() -> None:
    write = prog(100, add=[NH], remove=[CR])
    stop_comment = pcomment("a", 101, "E10_ROUNDS_SEND_BACK_LEFT")
    other = comment("h", at(102), user_id=OTHER_HUMAN_ID, body=xp.exec_program_text("E2_RESEARCH", "en"))
    s = xsnap([NH], history=[write], comments=[other, stop_comment])
    assert xr_mod.program_comment_after(s, write, CFG) == "E10_ROUNDS_SEND_BACK_LEFT"  # a person's lookalike is ignored
    # a comment before the write, or after the next label change, is not this write's
    before = xsnap([NH], history=[write], comments=[pcomment("b", 99, "E2_RESEARCH")])
    assert xr_mod.program_comment_after(before, write, CFG) is None
    later = xsnap([NH], history=[write, human(105, remove=[NH])], comments=[pcomment("c", 110, "E2_RESEARCH")])
    assert xr_mod.program_comment_after(later, write, CFG) is None
    assert xr_mod.program_comment_after(xsnap([NH], history=[write]), write, CFG) is None


@pytest.mark.rule("E19", "E21", "D-12")
@pytest.mark.parametrize(
    ("scenario", "sent_back"),
    [("e21", True), ("e10", True), ("m3", True), ("e15", False), ("e5", False)],
)
def test_a_human_request_says_sent_back_or_answered(scenario: str, sent_back: bool) -> None:
    """BER-980 M2: E21, and E19 after the E10 / M3 budget stop, are send-backs; every other continuation is an
    answer, and so is the first start after an E2 (E19_E2_FIRST_START)."""
    if scenario == "e21":
        s = returned_gate_am(*rounds_steps(0, "approve"))
    elif scenario in ("e10", "m3"):
        s = returned(*rounds_steps(3), comment_body="Please.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    elif scenario == "e15":
        s = returned(impl_step("Needs human: x"), comment_body="Please.", stop="E15_QUESTION")
    else:
        s = returned(impl_step("Needs human: x"), comment_body="Please.")
    got = view(s).requests()
    assert [r.body for r in got] == [got[0].body] and got[0].sent_back is sent_back


@pytest.mark.rule("E19", "E21", "D-12", "E19_E2_FIRST_START")
def test_the_e2_first_start_request_says_answered() -> None:
    s = xsnap([], state="unstarted", code_type=None,
              history=[prog(10, add=[NH]), human(20, remove=[NH])],
              comments=[pcomment("e1", 11, "E1_TYPE_LABEL"), comment("hq", at(15), user_id=OTHER_HUMAN_ID, body="It is a bug.")])
    s = dataclasses.replace(s, label_ids=s.label_ids | {BUG})
    v = view(s)
    assert [r.sent_back for r in v.requests()] == [False]
    d = decide_start(s)
    assert d.reason == "E19_E2_FIRST_START" and "Answered by" in assemble(d)


# --- S0 skeleton tests (BER-980): this slice deletes or rewrites them when it fills the skeleton in ---



@pytest.mark.no_rule("S0 skeleton: stop_context finds nothing until S5b fills it")
def test_stop_context_is_a_skeleton_that_finds_nothing() -> None:
    from _mi_issue_forge_exec_fakes import NH, impl_step, issue, view
    import dataclasses
    import mi_issue_forge.exec_resume as xr_mod
    s = issue(impl_step("Needs human: no access"), gate=NH)
    assert xr_mod.stop_context(view(s)) is None
    assert {f.name for f in dataclasses.fields(xr_mod.StopContext)} == {
        "gate", "label", "step", "code", "fields", "prompt", "prerun", "signal",
    }


@pytest.mark.no_rule("S0 skeleton: put_back (K7) is final in shape")
def test_put_back_adds_the_gate_takes_the_leftover_off_and_writes_a_comment_without_a_prompt() -> None:
    from _mi_issue_forge_exec_fakes import NH
    from _mi_issue_forge_fakes import LABELS
    import mi_issue_forge.exec_resume as xr_mod
    d = xr_mod.put_back("E19", "E19_NEEDS_COMMENT", NH, "E19_NEEDS_COMMENT", frozenset({LABELS.awaiting}), label="pixi-needs-human")
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == (
        "E19", "E19_NEEDS_COMMENT", frozenset({NH}), frozenset({LABELS.awaiting}), None, False,
    )
    assert d.comment == ("E19_NEEDS_COMMENT", {"label": "pixi-needs-human"})


@pytest.mark.no_rule("S0 skeleton: decide_label_swap is today's E6 until S5b fills it")
def test_decide_label_swap_is_todays_e6_and_the_hook_in_exec_logic_reaches_it() -> None:
    from _mi_issue_forge_exec_fakes import IMPL, XL, eprompts, prog, view, xcfg, xsnap
    from _mi_issue_forge_fakes import LABELS, at
    import mi_issue_forge.exec_logic as xl_mod
    import mi_issue_forge.exec_resume as xr_mod
    s = xsnap([IMPL], history=[prog(5, add=[IMPL])])  # a working label and no prompt since it
    d = xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s), xcfg(), at(100), None)
    assert (d.row, d.reason) == ("E6", "E6_NO_PROMPT_SINCE_LABEL")
    assert d == xr_mod.decide_label_swap(view(s), IMPL, None)
