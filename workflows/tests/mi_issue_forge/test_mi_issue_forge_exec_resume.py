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
    finding,
    fix_step,
    impl_step,
    issue,
    needs,
    needs_human_reply,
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
    HUMAN_QUIET,
    IMPL,
    IMPROVEMENT,
    MO,
    NH,
    OTHER_HEAD,
    PR_URL,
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
    answered,
    github_stopped_send_back,
    pr_link,
    pr_store,
    removal_time,
    returned_gate_am,
    swapped,
    todo,
)

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_resume as xr_mod
import mi_issue_forge.exec_timeline as xt_mod
import mi_issue_forge.exec_prompts as xp
from mi_issue_forge.exec_logic import ExecDecision, GhView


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
    s = issue(impl_step(needs_human_reply("this is a research issue")), gate=NH, code_type=RESEARCH)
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
    s = returned(impl_step(needs_human_reply("no access to the repo")))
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
    # BER-980 D-27: a stop whose comment was lost is decided again from Pixi's reply (the recheck, without Pixi)
    assert (d.reason, d.add, d.prompt[0]) == ("E19_RECHECK_TO_REVIEW", frozenset({CR}), "pr_review")
    assert (d.prompt[1].round, d.prompt[1].head_sha, d.send_back) == (1, HEAD, False)
    assert [r.body for r in d.prompt[1].requests] == ["Please look again."]
    assert assemble(d)


@pytest.mark.rule("E19")
def test_e19_continuation_targets_open_reviewed() -> None:
    s = returned(impl_step(), review_step(review_reply("Needs human", blocked="x")))
    # BER-980 D-33: a review that ended with a Needs human verdict runs again (the next review number), no fix
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.add, d.prompt[0]) == ("E19_TO_CODE_REVIEW", frozenset({CR}), "pr_review")
    assert d.prompt[1].round == 2 and d.prompt[1].findings == ()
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
    # BER-980 D-36: the merge check comes before the limit, so it needs the pull request; it takes no slot
    merged = gh_view(store_with(state="closed", merged=True))
    assert decide_start(s, running=CFG.execution_concurrency, gh=merged).reason == "E19_PR_MERGED"
    # a return that writes a prompt waits for a free slot
    assert decide_start(s, running=CFG.execution_concurrency, gh=gh_view(happy_store())).reason == "E19_LIMIT"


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
    s = returned(impl_step(needs_human_reply("x")))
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
    base = returned(impl_step(needs_human_reply("x")), **{k: v for k, v in kwargs.items() if k != "state"})
    s = dataclasses.replace(base, label_ids=base.label_ids | set(labels_), state_type=kwargs.get("state", base.state_type))
    assert decide_start(s).reason == reason


@pytest.mark.rule("E19")
def test_e19_needs_pixi_execute() -> None:
    s = returned(impl_step(needs_human_reply("x")), execute=False)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) is None


@pytest.mark.rule("E19")
def test_e19_started_state_is_fine_in_progress_and_in_review() -> None:
    for state in ("started", "unstarted"):
        assert decide_start(returned(impl_step(needs_human_reply("x")), state=state)).row == "E19"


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
    # BER-980 TECH-18 (i): the stop starts no Pixi, so it takes no slot; only a prompt waits for a free slot
    assert decide_start(s, running=CFG.execution_concurrency, gh=gh_view(happy_store())).reason == "E19_ROUNDS_SEND_BACK_LEFT"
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
    # ... and the person answers it with a new comment (BER-980 D-27, D-37: the one before the stop is no answer to it)
    comments.append(comment("hq2", t + timedelta(seconds=30), user_id=OTHER_HUMAN_ID, body="Use the staging login for the cart."))
    history.append(human(seconds(t) + 40, remove=[NH]))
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
    # BER-980 D-27, D-39: the answer needs a new comment before anything else is decided
    comments = [*base.comments, comment("hq5", at(5005), user_id=OTHER_HUMAN_ID, body="Try once more.")]
    s = dataclasses.replace(base, label_ids=base.label_ids - {CR}, history=tuple(history), comments=tuple(comments))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.prompt) == ("E19", "E19_MANUAL_ONLY", frozenset({MO}), None)
    assert d.comment == ("E19_MANUAL_ONLY", {})
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left, gh=gh_view(happy_store())).remove == frozenset({AWAITING_APPROVAL})


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19", "D-51")
def test_b_e19_after_e4_after_a_fix_is_the_review_of_that_fix() -> None:
    """BER-980 (b) (user 2026-10-20): the PR check failed after a fix (E4_PR_CHECK_AFTER_FIX), a person fixed the
    pull request and removed pixi-needs-human: the next step is the review of that fix; no new fix, no round used."""
    # D-51: the fix pushed a commit (the pull request's head is not the one the review judged), else it goes back to Pixi
    steps = [impl_step(), review_step(CHANGES, head_sha=OTHER_HEAD), fix_step(fix_reply(), findings=(f(1),))]
    s = returned(*steps, stop="E4_PR_CHECK", comment_body="Marked it ready.")
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_RECHECK_TO_REVIEW", frozenset({CR}), False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.head_sha) == ("pr_review", 2, HEAD)  # the second review; the fix round count is untouched
    assert view(s).rounds_used == 1
    assert [x.finding.id for x in ctx.previous_findings] == [1]  # the fix reply's answer goes to the reviewer
    assert [r.body for r in ctx.requests] == ["Marked it ready."]
    assert assemble(d)


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19", "D-51")
def test_b_the_review_of_the_fix_needs_no_fix_budget() -> None:
    # all three fix rounds are used and the third fix failed the PR check: still a review, not the M3 stop
    # D-51: the third fix pushed a commit, so the review 3 judged an older head than the pull request has now
    earlier = rounds_steps(2)
    earlier[-1] = ("pr_review", earlier[-1][1], dataclasses.replace(earlier[-1][2], head_sha=OTHER_HEAD))
    steps = [*earlier, fix_step(fix_reply([(3, "Fixed", "x")]), round=3, findings=(f(3),))]
    s = returned(*steps, stop="E4_PR_CHECK")
    v = view(s)
    assert v.rounds_used == 3 and v.rounds_used + 1 > v.budget
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back) == ("E19", "E19_RECHECK_TO_REVIEW", False)


@pytest.mark.rule("E4_PR_CHECK_AFTER_FIX", "E19_TO_CODE_REVIEW", "D-19", "D-51")
def test_b_only_an_e4_stop_after_a_fix_reviews_the_fix() -> None:
    # D-51: the fix pushed a commit (the review judged OTHER_HEAD, the pull request has HEAD)
    steps = [impl_step(), review_step(CHANGES, head_sha=OTHER_HEAD), fix_step(fix_reply(), findings=(f(1),))]
    # another stop reason (a person-handled question) is a continuation of the same fix (BER-980 D-34: its number)
    d = decide_start(returned(*steps, stop="E15_QUESTION"), gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E19_TO_FIXING", "fix", 1)
    # BER-980 D-27: a stop whose comment is lost is decided again from the fix's reply, so it is the review as well
    assert decide_start(returned(*steps, stop=None), gh=gh_view(happy_store())).reason == "E19_RECHECK_TO_REVIEW"
    # a fix that asked a question has no result to review
    asked = [impl_step(), review_step(CHANGES, head_sha=OTHER_HEAD), fix_step(needs_human_reply("I need the staging password"), findings=(f(1),))]
    assert decide_start(returned(*asked, stop="E4_PR_CHECK"), gh=gh_view(happy_store())).reason == "E19_TO_FIXING"
    # an E4 after the implement step is the first review, as before
    first = returned(impl_step(), stop="E4_PR_CHECK")
    assert decide_start(first, gh=gh_view(happy_store())).reason == "E19_RECHECK_TO_REVIEW"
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
    d = decide_start(s, gh=gh_view(happy_store()))  # BER-980 D-36: the merge check comes first and reads the pull request
    assert (d.row, d.reason, d.add, d.prompt) == ("E19", "E19_MANUAL_ONLY", frozenset({MO}), None)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNREADABLE")
def test_c_a_github_stop_after_an_ordinary_question_is_not_a_send_back() -> None:
    # needs-human of the implement step (E5), the person answers, GitHub stops the continuation: no send-back
    history, comments, _ = story(impl_step(needs_human_reply("no access to the repo")), gate=NH)
    t = seconds(max(e.at for e in history))
    comments.append(comment("answer", at(t + 3), user_id=OTHER_HUMAN_ID, body="Use the deploy key."))
    history.append(human(t + 5, remove=[NH]))
    history.append(prog(t + 20, add=[NH]))
    comments.append(pcomment("stop", t + 21, "E25_GITHUB_UNREADABLE"))
    comments.append(comment("answer2", at(t + 25), user_id=OTHER_HUMAN_ID, body="Fixed the token."))
    history.append(human(t + 30, remove=[NH]))
    s = xsnap([], state="started", history=history, comments=comments)
    v = view(s)
    # BER-980 D-27: the answer before the GitHub stop is not lost (the stop the person answers is the earlier one)
    assert [(r.body, r.sent_back) for r in v.requests()] == [("Use the deploy key.", False), ("Fixed the token.", False)]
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
    comments.append(comment("hq", t + timedelta(seconds=3), user_id=OTHER_HUMAN_ID, body="Please change the title."))  # D-39
    history.append(human(seconds(t) + 5, remove=[AM]))
    s = xsnap([WOULD], state="started", history=history, comments=comments)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E21"
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.send_back) == ("E21", True)  # a "would have merged: yes" still uses the one send-back


@pytest.mark.rule("E21", "E21_MANUAL_ONLY", "D-13")
def test_e21_second_send_back_is_manual_only() -> None:
    base = sent_back_issue(1, final="approve")
    history = [*base.history, prog(5000, add=[AM], remove=[CR]), human(5010, remove=[AM])]
    # BER-980 D-39: the comment comes before the manual-only check, and the merge check before both (it reads the PR)
    comments = [*base.comments, comment("hq6", at(5005), user_id=OTHER_HUMAN_ID, body="One more thing, please.")]
    s = dataclasses.replace(base, label_ids=base.label_ids - {CR}, history=tuple(history), comments=tuple(comments))
    gh = gh_view(happy_store())
    d = decide_start(s, gh=gh)
    assert (d.row, d.reason, d.add, d.prompt, d.comment) == ("E21", "E21_MANUAL_ONLY", frozenset({MO}), None, ("E21_MANUAL_ONLY", {}))
    # the manual-only outcome takes no slot: the limit does not stop it
    assert decide_start(s, running=99, gh=gh).reason == "E21_MANUAL_ONLY"


@pytest.mark.rule("E21")
def test_e21_waits_for_the_limit() -> None:
    s = returned_gate_am(*rounds_steps(0, "approve"))
    # BER-980 D-36: the merge check comes before the limit, so the pull request is read first
    assert decide_start(s, running=CFG.execution_concurrency, gh=gh_view(happy_store())).reason == "E21_LIMIT"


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
    stage2_put = issue(impl_step(needs_human_reply("x")), gate=NH, state="triage")
    assert scope(stage2_put)
    # with a stage-2 prompt on it, even without pixi-execute: stage 2's (E16 then takes its own label off)
    assert scope(issue(impl_step(needs_human_reply("x")), gate=NH, execute=False))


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
        s = returned(impl_step(needs_human_reply("x")), comment_body="Please.", stop="E15_QUESTION")
    else:
        s = returned(impl_step(needs_human_reply("x")), comment_body="Please.")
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


# --- the E19 redesign (BER-980, S5b): the stop a person answers, the comment, the quiet time ------------------------------


def program_text(d: ExecDecision, lang: str = "en") -> str:
    """The program comment of a decision, rendered as the apply step will write it."""
    code, params = d.comment
    return xp.exec_program_text(code, lang, **params)


@pytest.mark.rule("D-27", "E19")
def test_stop_context_reads_the_stop_back_from_the_history() -> None:
    s = answered(impl_step(needs_human_reply("no access")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"})
    v = view(s)
    sc = xr_mod.stop_context(v)
    assert (sc.label, sc.step, sc.code, sc.signal, sc.prerun) == (NH, "implement", "E5_NEEDS_HUMAN", "E19", False)
    assert sc.fields == {"step": "implement"} and sc.prompt is v.p
    assert sc.gate is v.timeline[-2].entry  # the program's write, not the person's removal
    assert {f.name for f in dataclasses.fields(xr_mod.StopContext)} == {
        "gate", "label", "step", "code", "fields", "prompt", "prerun", "signal",
    }
    # no person's removal at the end of the timeline: nothing to answer
    assert xr_mod.stop_context(view(issue(impl_step(needs_human_reply("x")), gate=NH))) is None


@pytest.mark.rule("D-27", "E19", "E21", "E23")
def test_stop_context_signals_and_steps_of_the_gates() -> None:
    am = returned_gate_am(*rounds_steps(0, "approve"))
    sc = xr_mod.stop_context(view(am))
    assert (sc.label, sc.step, sc.signal) == (AM, "pr_review", "E21") and sc.prompt.kind == "pr_review"
    history, comments, _ = story(*rounds_steps(3), gate=NH)
    history[-1] = prog(seconds(history[-1].at) , add=[MO], remove=[CR])
    history.append(human(seconds(history[-1].at) + 5, remove=[MO]))
    mo = xsnap([], history=history, comments=comments)
    assert xr_mod.stop_context(view(mo)).signal == "MANUAL"
    # a stage-1 needs_human, left over in Todo, is the D-2 first start: no prompt, no step
    d2 = xsnap([], state="unstarted", history=[prog(1, add=[NH]), human(2, remove=[NH], to_state="unstarted", from_state="triage")])
    sc = xr_mod.stop_context(view(d2))
    assert (sc.signal, sc.prompt, sc.step) == ("D2", None, None)


@pytest.mark.rule("D-27", "E19", "E24_PR_NOT_OPEN")
def test_stop_context_reads_the_fields_of_the_comment_in_either_language() -> None:
    for lang, state_word in (("en", "closed"), ("hu", "lezárva")):
        s = answered(impl_step(), review_step(CHANGES), gate=NH, stop=None)
        history = list(s.history)
        stop = pcomment("e24", seconds(history[-2].at) + 1, "E24_PR_NOT_OPEN", lang, state="closed", step="fix", pr="mi-bolt#431")
        s = dataclasses.replace(s, comments=(*s.comments, stop))
        sc = xr_mod.stop_context(view(s))
        assert (sc.code, sc.fields) == ("E24_PR_NOT_OPEN", {"state": "closed", "step": "fix"}), (lang, state_word)


@pytest.mark.rule("D-27", "D-37", "E19", "E5", "E19_NEEDS_COMMENT")
def test_e19_without_a_new_comment_puts_needs_human_back() -> None:
    # BER-993: the person takes pixi-needs-human off and writes nothing
    s = answered(impl_step(needs_human_reply("I need the staging login to check the form.")), stop="E5_NEEDS_HUMAN",
                 stop_params={"step": "implement"}, comments=(), ident="BER-993")
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == (
        "E19", "E19_NEEDS_COMMENT", frozenset({NH}), frozenset(), None, False,
    )
    assert d.comment == ("E19_NEEDS_COMMENT", {"label": "pixi-needs-human"})
    assert "pixi-needs-human" in program_text(d) and "{" not in program_text(d, "hu")
    # a left-over stage-1 awaiting-approval goes in the same write; the put-back takes no slot
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left, running=99).remove == frozenset({AWAITING_APPROVAL})
    assert decide_start(s, running=99).reason == "E19_NEEDS_COMMENT"


@pytest.mark.rule("D-27", "D-37", "E19")
def test_a_reply_in_pixis_thread_is_not_the_comment() -> None:
    # BER-993: the person answers inside Pixi's thread (a reply, not a top-level comment): it does not count
    s = answered(impl_step(needs_human_reply("I need the staging login.")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"},
                 comments=(), ident="BER-993",
                 after=[comment("thread", at(40), user_id=OTHER_HUMAN_ID, body="The login is in the vault.", parent_id="prompt-1")])
    assert view(s).requests() == ()
    assert decide_start(s).reason == "E19_NEEDS_COMMENT"


@pytest.mark.rule("D-27", "D-38", "E19", "E5")
def test_e19_continues_implement_after_e5_with_the_comment() -> None:
    s = answered(impl_step(needs_human_reply("I need the staging login to check the form.")), stop="E5_NEEDS_HUMAN",
                 stop_params={"step": "implement"}, comments=(("The login is in the Staging vault.", 3),), ident="BER-993")
    d = decide_start(s)  # no pull request: no GitHub read
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_TO_IMPLEMENTING", frozenset({IMPL}), False)
    kind, ctx = d.prompt
    assert kind == "implement" and [r.body for r in ctx.requests] == ["The login is in the Staging vault."]
    assert [r.sent_back for r in ctx.requests] == [False]
    # D-38: the prompt says where and why the previous step stopped: Pixi's own Needs human line, word for word
    assert ctx.stopped == xp.StopLine("implement", "I need the staging login to check the form.", "pixi")
    assert assemble(d)


@pytest.mark.rule("D-27", "D-38", "E19", "E5")
def test_e19_decision_carries_the_stop_line() -> None:
    # the reviewer's Blocked by line (E12), the program's own What happened line (E15), Pixi's line cut to one line
    blocked = review_reply("Needs human", blocked="the staging deploy   is down")
    s = answered(impl_step(), review_step(blocked), stop="E12_NEEDS_HUMAN", ident="BER-997",
                 comments=(("It is up again.", 3),))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert d.prompt[1].stopped == xp.StopLine("pr_review", "the staging deploy is down", "review")
    s = answered(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)), stop="E15_QUESTION",
                 stop_params={"step": "fix"}, comments=(("Go on.", 3),))
    stopped = decide_start(s, gh=gh_view(happy_store())).prompt[1].stopped
    assert (stopped.step, stopped.source) == ("fix", "program") and stopped.reason == "Pixi asked a question instead of replying in the expected format."
    long_text = needs_human_reply("I cannot go on because " * 40)
    s = answered(impl_step(long_text), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"})
    line = decide_start(s).prompt[1].stopped
    assert len(line.reason) == 500 and "\n" not in line.reason
    # no request, no stop line: the line stands before the requests of the prompt
    plain = answered(impl_step(needs_human_reply("x")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"})
    assert view(plain).requests()  # the person did comment
    assert decide_start(s).prompt[1].requests and decide_start(s).prompt[1].stopped is not None


@pytest.mark.rule("D-27", "D-38", "E19", "E5")
def test_e19_legacy_e5_without_comment() -> None:
    # a stop that was live before the redesign: the E5 write has no program comment; Pixi's reply tells the stop
    s = answered(impl_step(needs_human_reply("no access to the repo")), comments=(("Use the deploy key.", 3),))
    sc = xr_mod.stop_context(view(s))
    assert (sc.code, sc.step) == (None, "implement")
    d = decide_start(s)
    assert (d.reason, d.prompt[0]) == ("E19_TO_IMPLEMENTING", "implement")
    assert d.prompt[1].stopped == xp.StopLine("implement", "no access to the repo", "pixi")
    # the same without a comment is put back
    assert decide_start(answered(impl_step(needs_human_reply("no access")), comments=())).reason == "E19_NEEDS_COMMENT"


@pytest.mark.rule("D-27", "D-33", "E19", "E12", "E19_TO_CODE_REVIEW")
def test_e19_after_e12_runs_review_3_and_uses_no_round() -> None:
    # BER-997, mi-bolt#491: review 2 could not finish (Needs human); the person answers: review 3 runs, no fix, no round
    pr = pr_link(491)
    steps = [
        impl_step(impl_reply(pr)),
        review_step(CHANGES, pr_url=pr),
        fix_step(fix_reply(), pr_url=pr, findings=(f(1),)),
        review_step(review_reply("Needs human", [(1, "Open", "not seen")], blocked="the preview is down"), pr_url=pr, round=2,
                    next_finding=2, previous_findings=(xp.PrevFinding(f(1), "Fixed", "wrapped the label"),)),
    ]
    s = answered(*steps, stop="E12_NEEDS_HUMAN", comments=(("The preview is up again.", 3),), ident="BER-997")
    assert view(s).rounds_used == 1
    d = decide_start(s, gh=gh_view(pr_store(491, "BER-997"), number=491))
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_TO_CODE_REVIEW", frozenset({CR}), False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url) == ("pr_review", 3, pr)
    assert ctx.stopped == xp.StopLine("pr_review", "the preview is down", "review")
    assert [r.body for r in ctx.requests] == ["The preview is up again."]
    assert assemble(d)


@pytest.mark.rule("D-70", "E19", "E19_TO_CODE_REVIEW")
@pytest.mark.parametrize("review_done", [False, True])
def test_review_method_stop_continues_with_the_review(review_done: bool) -> None:
    """The program stopped because the review method file could not be read, before any review prompt was posted: the
    person's answer runs the review (the next review number), never the implementation again."""
    pr = pr_link(491)
    steps = [impl_step(impl_reply(pr))]
    if review_done:  # the stop came after a fix: review 1 was done, the second review could not start
        steps += [review_step(CHANGES, pr_url=pr), fix_step(fix_reply(), pr_url=pr, findings=(f(1),))]
    s = answered(*steps, stop="REVIEW_METHOD_UNREADABLE", stop_params={"path": "en/code-review.md"},
                 comments=(("The method file is on live now.", 3),), ident="BER-997")
    assert xr_mod.stop_context(view(s)).code == "REVIEW_METHOD_UNREADABLE"
    d = decide_start(s, gh=gh_view(pr_store(491, "BER-997"), number=491))
    assert (d.row, d.reason, d.add, d.send_back) == ("E19", "E19_TO_CODE_REVIEW", frozenset({CR}), False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url) == ("pr_review", 2 if review_done else 1, pr)
    assert [r.body for r in ctx.requests] == ["The method file is on live now."]
    assert ctx.stopped == xp.StopLine(
        "pr_review", "the review prompt tells the reviewer to read en/code-review.md in mi-issue-forge-prompts first, and I could not read that file.", "program")
    assert assemble(d)


@pytest.mark.rule("D-27", "D-34", "E19", "E5")
def test_e19_after_e5_in_fix_3_continues_fix_3_without_m3() -> None:
    # BER-996: Pixi stopped in fix 3 (the last round of MAX_ROUNDS=3); the answer continues fix 3, no budget stop
    steps = [*rounds_steps(2), fix_step(needs_human_reply("I cannot save the cart on staging."), round=3, findings=(f(3),))]
    s = answered(*steps, stop="E5_NEEDS_HUMAN", stop_params={"step": "fix"}, comments=(("Use the demo user.", 3),), ident="BER-996")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back) == ("E19", "E19_TO_FIXING", False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.findings) == ("fix", 3, (f(3),))
    assert ctx.stopped == xp.StopLine("fix", "I cannot save the cart on staging.", "pixi")
    assert assemble(d)


@pytest.mark.rule("D-27", "E19", "D-37")
def test_e19_after_put_back_still_continues_the_original_step() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step(needs_human_reply("I need the staging data."), findings=(f(1),))]
    s = answered(*steps, stop="E5_NEEDS_HUMAN", stop_params={"step": "fix"}, comments=(), ident="BER-993")
    t = removal_time(s)
    back = [
        prog(t + 15, add=[NH]),
        pcomment("back", t + 16, "E19_NEEDS_COMMENT", label="pixi-needs-human"),
        comment("late", at(t + 30), user_id=OTHER_HUMAN_ID, body="The data is in the vault."),
        human(t + 40, remove=[NH]),
    ]
    s = answered(*steps, stop="E5_NEEDS_HUMAN", stop_params={"step": "fix"}, comments=(), ident="BER-993", after=back)
    sc = xr_mod.stop_context(view(s))
    assert (sc.step, sc.code) == ("fix", "E5_NEEDS_HUMAN") and sc.gate is view(s).timeline[-4].entry
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add) == ("E19", "E19_TO_FIXING", frozenset({FIX}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.findings) == ("fix", 1, (f(1),))  # the stopped fix, with its number
    assert [r.body for r in ctx.requests] == ["The data is in the vault."]
    assert ctx.stopped == xp.StopLine("fix", "I need the staging data.", "pixi")


# --- K6: the recheck of a stop after the reply, without Pixi ----------------------------------------------------------


E4_DRAFT = {"pr": "mi-bolt#452", "failed": "is still a draft (check: not draft)", "tries": "1"}


def draft_stop_issue(**kw):
    """BER-995: the pull request mi-bolt#452 was a draft, E4 stopped the review, and the person answers."""
    return answered(impl_step(impl_reply(pr_link(452))), stop="E4_PR_CHECK", stop_params=E4_DRAFT,
                    comments=(("I marked it ready for review.", 3),), ident="BER-995", **kw)


@pytest.mark.rule("D-27", "E19", "E4_PR_CHECK")
def test_e19_recheck_passes_starts_the_review_with_the_comment() -> None:
    s = draft_stop_issue()
    need = needs(decide_start, s)
    assert (need.repo, need.number, need.gate) == ("mi-bolt", 452, False)  # a fresh read of the pull request
    d = decide_start(s, gh=gh_view(pr_store(452, "BER-995"), number=452))
    assert (d.row, d.reason, d.add, d.remove, d.send_back) == ("E19", "E19_RECHECK_TO_REVIEW", frozenset({CR}), frozenset(), False)
    kind, ctx = d.prompt
    assert (kind, ctx.pr_url, ctx.round) == ("pr_review", pr_link(452), 1)
    assert [r.body for r in ctx.requests] == ["I marked it ready for review."]
    assert ctx.stopped.source == "program" and ctx.stopped.reason.startswith("pull request mi-bolt#452 is still a draft")
    assert assemble(d)


@pytest.mark.rule("D-27", "E19", "E4_PR_CHECK")
def test_e19_recheck_fails_puts_needs_human_back_with_the_failure() -> None:
    d = decide_start(draft_stop_issue(), gh=gh_view(pr_store(452, "BER-995", draft=True), number=452))
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == ("E4", "E4_PR_CHECK", frozenset({NH}), frozenset(), None, False)
    assert d.comment[0] == "E4_PR_CHECK" and "draft" in d.comment[1]["failed"]
    # a left-over stage-1 approval label goes in the same write
    s = draft_stop_issue()
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    d = decide_start(left, gh=gh_view(pr_store(452, "BER-995", draft=True), number=452))
    assert d.remove == frozenset({AWAITING_APPROVAL})


@pytest.mark.rule("D-27", "E19", "E4_PR_CHECK")
def test_e19_recheck_takes_no_slot_when_it_fails() -> None:
    # TECH-18 (i): only a prompt needs a free slot
    full = CFG.execution_concurrency
    failing = gh_view(pr_store(452, "BER-995", draft=True), number=452)
    assert decide_start(draft_stop_issue(), running=full, gh=failing).reason == "E4_PR_CHECK"
    passing = gh_view(pr_store(452, "BER-995"), number=452)
    assert decide_start(draft_stop_issue(), running=full, gh=passing).reason == "E19_LIMIT"
    assert decide_start(draft_stop_issue(), running=full - 1, gh=passing).reason == "E19_RECHECK_TO_REVIEW"


def approve_gate_issue(removal: float = 5, **kw):
    """An approving review whose merge check stopped on a GitHub error (E25); the person fixed the access."""
    return answered(impl_step(), review_step(APPROVE), stop="E25_GITHUB_UNREADABLE", stop_params={"step": "review"},
                    comments=(("The token is fixed.", 3),), removal=removal, **kw)


@pytest.mark.rule("D-27", "E19", "D-25")
def test_e19_recheck_waiting_for_ci_writes_nothing() -> None:
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    s = approve_gate_issue()
    gh = gh_view(store, gate=True)
    assert needs(decide_start, s, gh=gh_view(store)).gate is True  # after the merge check: the files and the runs
    now = at(removal_time(s) + 301)
    d = decide_start(s, gh=gh, now=now)
    assert (d.reason, d.add, d.remove, d.prompt, d.comment, d.send_back) == ("E19_WAIT_CI", frozenset(), frozenset(), None, None, False)
    assert d.row == "wait"  # no working label comes back: the E6 of the next round would write a new prompt


@pytest.mark.rule("D-27", "E19", "D-25")
def test_e19_recheck_gate_ci_running_waits_not_fails() -> None:
    # the review session ended 3 hours before the person took the label off: the 60 minutes run from the removal
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    s = approve_gate_issue(removal=3 * 3600)
    removed = removal_time(s)
    d = decide_start(s, gh=gh_view(store, gate=True), now=at(removed + 301))
    assert d.reason == "E19_WAIT_CI"
    # after the 60 minutes from the removal the gate fails as it does in progress, with the not-merged comment
    d = decide_start(s, gh=gh_view(store, gate=True), now=at(removed + CFG.ci_wait_max_seconds + 1))
    assert d.row == "E8" and d.reason == "E8_SHADOW_NO" and "after 60 min" in d.comment_text
    assert d.add >= {AM} and d.remove == frozenset()


@pytest.mark.rule("D-27", "E19", "E25", "E25_GITHUB_UNREADABLE")
def test_e19_after_e25_at_reply_rechecks_and_may_send_back() -> None:
    # the changes-requested review was read, then GitHub stopped the fix prompt: the answer decides the reply again
    s = answered(impl_step(), review_step(CHANGES), stop="E25_GITHUB_UNREADABLE", stop_params={"step": "review"},
                 comments=(("The token is fixed.", 3),))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add) == ("E19", "E19_TO_FIXING", frozenset({FIX}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.findings, d.send_back) == ("fix", 1, (f(1),), False)
    assert [r.body for r in ctx.requests] == ["The token is fixed."]
    assert assemble(d)


@pytest.mark.rule("D-27", "E19", "E25", "E25_GITHUB_UNREADABLE", "E19_TO_CODE_REVIEW")
def test_e19_after_e25_while_the_prompt_was_built_posts_that_step() -> None:
    # the review label was put on after the implement reply, and GitHub stopped the review prompt before it was written
    history, comments, _ = story(impl_step())
    t = seconds(max(e.at for e in history))
    history += [prog(t + 5, add=[CR], remove=[IMPL]), prog(t + 10, add=[NH], remove=[CR]), human(t + 30, remove=[NH])]
    comments += [pcomment("e25", t + 11, "E25_GITHUB_UNREADABLE"),
                 comment("hq", at(t + 20), user_id=OTHER_HUMAN_ID, body="The token is fixed.")]
    s = xsnap([], history=history, comments=comments)
    sc = xr_mod.stop_context(view(s))
    assert (sc.step, sc.code) == ("pr_review", "E25_GITHUB_UNREADABLE")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E19_TO_CODE_REVIEW", "pr_review", 1)


@pytest.mark.rule("D-27", "D-42", "E19", "E24_PR_NOT_OPEN", "E19_TO_CODE_REVIEW")
def test_e19_e24_open_pr_posts_the_missing_step() -> None:
    e24 = {"state": "closed", "step": "review", "pr": "mi-bolt#431"}
    s = answered(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)), stop="E24_PR_NOT_OPEN", stop_params=e24)
    d = decide_start(s, gh=gh_view(happy_store()))  # the person reopened it
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E19_TO_CODE_REVIEW", "pr_review", 2)
    fix = {"state": "closed", "step": "fix", "pr": "mi-bolt#431"}
    s = answered(impl_step(), review_step(CHANGES), stop="E24_PR_NOT_OPEN", stop_params=fix)
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E19_TO_FIXING", "fix", 1)


@pytest.mark.rule("D-27", "D-42", "E19", "E24_PR_NOT_OPEN")
def test_e19_e24_closed_pr_implements_again() -> None:
    e24 = {"state": "closed", "step": "review", "pr": "mi-bolt#431"}
    s = answered(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)), stop="E24_PR_NOT_OPEN", stop_params=e24)
    d = decide_start(s, gh=gh_view(store_with(state="closed")))
    assert (d.reason, d.add, d.prompt[0]) == ("E19_TO_IMPLEMENTING", frozenset({IMPL}), "implement")
    merged = decide_start(s, gh=gh_view(store_with(state="closed", merged=True)))
    assert (merged.reason, merged.remove) == ("E19_PR_MERGED", frozenset({EXE}))


@pytest.mark.rule("D-27", "E19", "E26", "E26_PIXI_IN_PR", "D-54")
def test_e19_after_e26_decides_a_readable_reply_again_and_asks_the_step_again_otherwise() -> None:
    e26 = {"pr": "mi-bolt#431", "url": "https://github.com/mimukodik/mi-bolt/pull/431#issuecomment-1"}
    s = answered(impl_step(), stop="E26_PIXI_IN_PR", stop_params=e26, comments=(("Ask me here, not on GitHub.", 3),))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[0]) == ("E19_RECHECK_TO_REVIEW", "pr_review")
    stopped = answered(errored("implement"), stop="E26_PIXI_IN_PR", stop_params=e26, comments=(("Ask me here.", 3),))
    d = decide_start(stopped)
    assert (d.reason, d.prompt[0]) == ("E19_TO_IMPLEMENTING", "implement")


@pytest.mark.rule("D-27", "E19", "E4_NO_PR", "D-58")
def test_e19_after_e4_no_pr_implements_again_with_the_comment() -> None:
    # M2: the third bad pull request link: no recheck (Pixi's wrong link cannot be repaired by a person)
    bad = impl_step(impl_reply("https://example.com/not-a-pull-request"))
    s = answered(bad, stop="E4_NO_PR", stop_params={"failed": "Pixi's reply gives a wrong link", "step": "review"},
                 comments=(("Open the pull request on mimukodik/mi-bolt.", 3),), ident="BER-996")
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.prompt[0]) == ("E19", "E19_TO_IMPLEMENTING", frozenset({IMPL}), "implement")
    assert [r.body for r in d.prompt[1].requests] == ["Open the pull request on mimukodik/mi-bolt."]
    gone = answered(impl_step(impl_reply(pr_link(999))), stop="E4_NO_PR", stop_params={"failed": "not found", "step": "review"})
    d = decide_start(gone, gh=GhView("mi-bolt", 999, None))
    assert d.reason == "E19_TO_IMPLEMENTING"


@pytest.mark.rule("D-27", "D-36", "E19", "E21")
def test_e19_merged_pr_closes_without_a_comment() -> None:
    # BER-999: the pull request was merged while the issue waited; no comment is asked for
    s = answered(impl_step(), review_step(CHANGES), comments=(), ident="BER-999")
    merged = gh_view(store_with(state="closed", merged=True))
    d = decide_start(s, gh=merged)
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.comment) == ("E19", "E19_PR_MERGED", frozenset(), frozenset({EXE}), None, None)
    am = returned_gate_am(*rounds_steps(0, "approve"), comment_body=None, identifier="BER-999")
    d = decide_start(am, gh=merged)
    assert (d.row, d.reason, d.remove, d.comment) == ("E21", "E21_PR_MERGED", frozenset({EXE}), None)


@pytest.mark.rule("D-27", "D-35", "E19", "E19_E2_FIRST_START", "E1_TYPE_LABEL")
def test_e19_after_e1_type_label_starts_without_a_comment() -> None:
    # BER-998: two type labels stopped the start; the person took one off and the needs-human off, and wrote nothing
    history = [human(1, add=[EXE], to_state="unstarted", from_state="triage"), prog(5, add=[NH]), human(8, remove=[FEATURE, NH])]
    s = xsnap([], state="unstarted", code_type=BUG, history=history, comments=[pcomment("e1", 6, "E1_TYPE_LABEL", n="2")],
              identifier="BER-998")
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.prompt) == ("E19", "E19_E2_FIRST_START", frozenset({IMPL}), ("implement", xp.ExecContext(kind="implement")))
    # the quiet time holds here as everywhere
    assert decide_start(s, now=at(8 + 10)).reason == "E19_WAIT_QUIET"


@pytest.mark.rule("D-27", "E19", "E4_PR_CHECK")
def test_a_failed_recheck_and_every_put_back_keep_the_earlier_stop_as_the_one_answered() -> None:
    # the recheck failed (still a draft), the program put pixi-needs-human back; the person fixes it and answers again
    s = draft_stop_issue()
    t = removal_time(s)
    again = [
        prog(t + 15, add=[NH]),
        pcomment("back", t + 16, "E4_PR_CHECK", **E4_DRAFT),
        comment("late", at(t + 30), user_id=OTHER_HUMAN_ID, body="Now it really is ready."),
        human(t + 40, remove=[NH]),
    ]
    s = draft_stop_issue(after=again)
    sc = xr_mod.stop_context(view(s))
    # the earlier stop took the implement label off: that is the step; the failed recheck took nothing off
    assert (sc.code, sc.step, sc.prompt.kind) == ("E4_PR_CHECK", "implement", "implement")
    assert sc.gate is view(s).timeline[-4].entry
    # both comments are the person's answer to the earlier stop
    assert [r.body for r in view(s).requests()] == ["I marked it ready for review.", "Now it really is ready."]
    d = decide_start(s, gh=gh_view(pr_store(452, "BER-995"), number=452))
    assert d.reason == "E19_RECHECK_TO_REVIEW"


# --- E21: the comment, the moved head, the quiet time ---------------------------------------------------------------


def approved_steps(n: int):
    pr = pr_link(n)
    return [impl_step(impl_reply(pr)), review_step(APPROVE, pr_url=pr)]


@pytest.mark.rule("D-39", "E21", "E21_NEEDS_COMMENT")
def test_e21_without_a_comment_puts_awaiting_merge_back() -> None:
    # BER-995, mi-bolt#497: the approved pull request waits; the person takes the label off and writes nothing
    s = returned_gate_am(*approved_steps(497), comment_body=None, identifier="BER-995")
    gh = gh_view(pr_store(497, "BER-995"), number=497)
    d = decide_start(s, gh=gh)
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == ("E21", "E21_NEEDS_COMMENT", frozenset({AM}), frozenset(), None, False)
    assert d.comment[0] == "E21_NEEDS_COMMENT" and "pixi-awaiting-merge" in program_text(d)
    assert decide_start(s, running=99, gh=gh).reason == "E21_NEEDS_COMMENT"  # a put-back takes no slot


@pytest.mark.rule("D-39", "E21", "D-13")
def test_e21_put_back_keeps_the_send_back() -> None:
    s = returned_gate_am(*approved_steps(497), comment_body=None, identifier="BER-995")
    t = removal_time(s)
    again = [
        prog(t + 15, add=[AM]),
        pcomment("back", t + 16, "E21_NEEDS_COMMENT"),
        comment("late", at(t + 30), user_id=OTHER_HUMAN_ID, body="Please change the title."),
        human(t + 40, remove=[AM]),
    ]
    s = dataclasses.replace(s, history=(*s.history, *[e for e in again if hasattr(e, "added")]),
                            comments=(*s.comments, *[c for c in again if hasattr(c, "body")]))
    assert view(s).sent_back_at is None  # the put-back is no SENT_BACK comment: the one send-back is still unused
    d = decide_start(s, gh=gh_view(pr_store(497, "BER-995"), number=497))
    assert (d.row, d.reason, d.send_back, d.add, d.prompt[0]) == ("E21", "E21_TO_FIXING", True, frozenset({FIX}), "fix")
    assert [(r.body, r.sent_back) for r in d.prompt[1].requests] == [("Please change the title.", True)]


@pytest.mark.rule("D-39", "E21", "E21_MANUAL_ONLY")
def test_e21_without_a_comment_after_a_send_back_is_put_back_not_manual_only() -> None:
    base = sent_back_issue(1, final="approve")
    history = [*base.history, prog(5000, add=[AM], remove=[CR]), human(5010, remove=[AM])]
    s = dataclasses.replace(base, label_ids=base.label_ids - {CR}, history=tuple(history))
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add) == ("E21", "E21_NEEDS_COMMENT", frozenset({AM}))


def moved_head_issue(n: int = 513, ident: str = "BER-988", comment_body: str | None = "Please change the title."):
    return returned_gate_am(*approved_steps(n), comment_body=comment_body, identifier=ident)


@pytest.mark.rule("D-44", "D-42", "E21", "E21_HEAD_MOVED")
def test_e21_head_moved_puts_awaiting_merge_back_with_two_ways() -> None:
    # BER-988, mi-bolt#513: someone pushed after the review, so a plain removal does not say what the person wants
    s = moved_head_issue()
    moved = gh_view(pr_store(513, "BER-988", head_sha=OTHER_HEAD), number=513)
    d = decide_start(s, gh=moved)
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == ("E21", "E21_HEAD_MOVED", frozenset({AM}), frozenset(), None, False)
    assert d.comment == ("E21_HEAD_MOVED", {"pr": "mi-bolt#513", "judged": HEAD[:7], "head": OTHER_HEAD[:7]})
    text = program_text(d)
    assert "pixi-code-review" in text and "pixi-fixing" in text and HEAD[:7] in text
    # with or without a comment: Pixi gets nothing, and no send-back is used
    assert decide_start(moved_head_issue(comment_body=None), gh=moved).reason == "E21_HEAD_MOVED"
    # the same head: the plain removal is the send-back
    same = gh_view(pr_store(513, "BER-988"), number=513)
    assert decide_start(s, gh=same).reason == "E21_TO_FIXING"


@pytest.mark.rule("D-42", "E21")
def test_e21_head_moved_after_a_push_is_put_back() -> None:
    # BER-990, mi-bolt#511: the head moved, and the head of a pull request that is not open is not compared
    s = moved_head_issue(511, "BER-990")
    assert decide_start(s, gh=gh_view(pr_store(511, "BER-990", head_sha=OTHER_HEAD), number=511)).reason == "E21_HEAD_MOVED"
    closed = gh_view(pr_store(511, "BER-990", head_sha=OTHER_HEAD, state="closed"), number=511)
    d = decide_start(s, gh=closed)
    assert (d.reason, d.prompt[0], d.send_back) == ("E21_TO_IMPLEMENTING", "implement", True)


@pytest.mark.rule("D-45", "E21")
def test_e21_waits_until_five_quiet_minutes() -> None:
    # BER-987, mi-bolt#514: the label came off, the comment follows 20 seconds later: the program waits for both
    s = returned_gate_am(*approved_steps(514), comment_body="Please change the title.", identifier="BER-987")
    t = removal_time(s)
    s = dataclasses.replace(s, comments=(*s.comments, comment("late", at(t + 20), user_id=OTHER_HUMAN_ID, body="And the footer.")))
    gh = gh_view(pr_store(514, "BER-987"), number=514)
    for waited in (1, 20, 319):
        d = decide_start(s, gh=gh, now=at(t + waited))
        assert (d.reason, d.add, d.remove, d.prompt, d.comment, d.send_back) == ("E21_WAIT_QUIET", frozenset(), frozenset(), None, None, False)
    d = decide_start(s, gh=gh, now=at(t + 20 + CFG.human_quiet_seconds))
    assert (d.reason, [r.body for r in d.prompt[1].requests]) == ("E21_TO_FIXING", ["Please change the title.", "And the footer."])


@pytest.mark.rule("D-45", "E1")
def test_e1_waits_for_quiet_after_pixi_execute() -> None:
    s = todo([], history=[human(100, add=[EXE], to_state="unstarted", from_state="triage")])
    assert decide_start(s, now=at(110)).reason == "E1_WAIT_QUIET"
    assert decide_start(s, now=at(100 + CFG.human_quiet_seconds - 1)).reason == "E1_WAIT_QUIET"
    d = decide_start(s, now=at(100 + CFG.human_quiet_seconds))
    assert (d.row, d.reason) == ("E1", "E1_START")
    # the E2 checks wait as well: a person may still be adding the type label
    research = todo([], history=[human(100, add=[EXE], to_state="unstarted", from_state="triage")], code_type=RESEARCH)
    assert decide_start(research, now=at(110)).reason == "E1_WAIT_QUIET"
    assert decide_start(research, now=at(500)).reason == "E2_RESEARCH"
    # a comment of a person counts too, one by the program or by Pixi does not
    talk = [comment("c", at(400), user_id=OTHER_HUMAN_ID, body="One more thing.")]
    asked = dataclasses.replace(s, comments=tuple(talk))
    assert decide_start(asked, now=at(500)).reason == "E1_WAIT_QUIET"
    by_program = dataclasses.replace(s, comments=(pcomment("p", 400, "E1_TYPE_LABEL"),))
    assert decide_start(by_program, now=at(500)).reason == "E1_START"


# --- D-40: a label swap on a stopped issue --------------------------------------------------------------------------


def swap_issue(*steps, to, **kw):
    kw.setdefault("ident", "BER-992")
    return swapped(*steps, to=to, **kw)


@pytest.mark.rule("D-40", "E6", "E6_SWAP_CHECK_FAILED")
def test_swap_to_code_review_with_a_draft_pr_goes_back_to_needs_human() -> None:
    # BER-992, mi-bolt#498: the person swapped pixi-needs-human for pixi-code-review, but the pull request is still a draft
    s = swap_issue(impl_step(impl_reply(pr_link(498))), to=CR, stop="E4_PR_CHECK", stop_params={**E4_DRAFT, "pr": "mi-bolt#498"})
    d = decide(s, gh=gh_view(pr_store(498, "BER-992", draft=True), number=498))
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == ("E6", "E6_SWAP_CHECK_FAILED", frozenset({NH}), frozenset({CR}), None, False)
    assert d.comment[0] == "E6_SWAP_CHECK_FAILED" and "is still a draft" in d.comment[1]["failed"]
    assert "mi-bolt#498" in d.comment[1]["failed"] and "{" not in program_text(d) and "{" not in program_text(d, "hu")
    # a review needs the whole check: the branch, too
    bad_branch = pr_store(498, "BER-992", head_ref="eggp/other-work")
    assert "BER-992" in decide(s, gh=gh_view(bad_branch, number=498)).comment[1]["failed"]
    # no pull request is known at all
    nothing = swap_issue(impl_step(needs_human_reply("x")), to=CR)
    assert decide(nothing).comment[1]["failed"] == "no pull request is known for this issue"


@pytest.mark.rule("D-40", "E6")
def test_swap_to_code_review_with_comment_and_good_pr_starts_review() -> None:
    s = swap_issue(impl_step(impl_reply(pr_link(498))), to=CR, stop="E4_PR_CHECK", stop_params={**E4_DRAFT, "pr": "mi-bolt#498"},
                   comments=(("I marked it ready.", 3),))
    d = decide(s, gh=gh_view(pr_store(498, "BER-992"), number=498))
    assert (d.row, d.reason, d.add, d.remove, d.send_back) == ("E6", "E6_SWAP_START", frozenset(), frozenset(), False)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url) == ("pr_review", 1, pr_link(498))
    assert [r.body for r in ctx.requests] == ["I marked it ready."] and ctx.stopped.source == "program"
    assert assemble(d)


@pytest.mark.rule("D-40", "E6", "E6_SWAP_NEEDS_COMMENT")
def test_swap_without_comment_puts_the_gate_back() -> None:
    s = swap_issue(impl_step(impl_reply(pr_link(498))), to=CR, stop="E4_PR_CHECK", stop_params={**E4_DRAFT, "pr": "mi-bolt#498"},
                   comments=())
    d = decide(s, gh=gh_view(pr_store(498, "BER-992"), number=498))
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E6", "E6_SWAP_NEEDS_COMMENT", frozenset({NH}), frozenset({CR}), None)
    assert d.comment == ("E6_SWAP_NEEDS_COMMENT", {"label": "pixi-code-review", "gate": "pixi-needs-human"})
    assert "pixi-code-review" in program_text(d)
    # D-40: the gate label is back on, so the text says to swap it in one change (taking it off and putting the step on);
    # "put the label on last" would leave two flow labels and nothing would happen
    for lang, swap in (("en", "swap pixi-needs-human for pixi-code-review in one change"),
                       ("hu", "egyetlen változtatással cseréld a(z) pixi-needs-human címkét a(z) pixi-code-review címkére")):
        text = program_text(d, lang)
        assert swap in text and "put pixi-code-review on last" not in text and "tedd fel a(z) pixi-code-review címkét." not in text
    # a swap out of an approved pull request puts pixi-awaiting-merge back
    am = swap_issue(*approved_steps(498), to=CR, gate=AM, comments=())
    assert decide(am, gh=gh_view(pr_store(498, "BER-992"), number=498)).add == frozenset({AM})
    # and the put-back is the stop that the next answer is read against
    t = removal_time(s)
    again = dataclasses.replace(
        s, label_ids=s.label_ids - {CR},
        history=(*s.history, prog(t + 5, add=[NH], remove=[CR]), human(t + 60, remove=[NH])),
        comments=(*s.comments, pcomment("back", t + 6, "E6_SWAP_NEEDS_COMMENT", label="pixi-code-review"),
                  comment("late", at(t + 30), user_id=OTHER_HUMAN_ID, body="Review it, please.")),
    )
    sc = xr_mod.stop_context(view(again))
    assert (sc.code, sc.step) == ("E4_PR_CHECK", "implement")
    assert [r.body for r in view(again).requests()] == ["Review it, please."]


@pytest.mark.rule("D-40", "E6", "E10", "E11")
def test_swap_to_fixing_over_the_budget_is_e10() -> None:
    steps = rounds_steps(3)
    s = swap_issue(*steps, to=FIX, stop="E25_GITHUB_UNREADABLE", stop_params={"step": "review"}, ident="BER-996")
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove) == ("E10", "E10_ROUNDS_SEND_BACK_LEFT", frozenset({NH}), frozenset({FIX}))
    assert d.comment[0] == "E10_ROUNDS_SEND_BACK_LEFT" and d.comment[1]["rounds"] == 3 and d.prompt is None
    # after the one send-back it is pixi-manual-only
    base = sent_back_issue(2)
    history = [*base.history, prog(5000, add=[NH], remove=[CR]), human(5010, add=[FIX], remove=[NH])]
    s2 = dataclasses.replace(
        base, label_ids=frozenset({FIX}) | (base.label_ids - {CR, FIX}), history=tuple(history),
        comments=(*base.comments, pcomment("stop", 5001, "E25_GITHUB_UNREADABLE"),
                  comment("hq", at(5005), user_id=OTHER_HUMAN_ID, body="Try once more.")),
    )
    d = decide(s2, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove) == ("E11", "E11_MANUAL_ONLY", frozenset({MO}), frozenset({FIX}))


@pytest.mark.rule("D-40", "E6", "E19")
def test_swap_to_fixing_inside_the_budget_starts_the_fix_with_the_next_number() -> None:
    s = swap_issue(*rounds_steps(1), to=FIX, stop="E25_GITHUB_UNREADABLE", stop_params={"step": "review"}, ident="BER-996")
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.add, d.remove) == ("E6", "E6_SWAP_START", False, frozenset(), frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round, [x.id for x in ctx.findings]) == ("fix", 2, [2])
    assert ctx.stopped.source == "program" and assemble(d)


@pytest.mark.rule("D-40", "E6", "E2")
def test_swap_to_implementing_runs_the_type_gate() -> None:
    s = swap_issue(impl_step(needs_human_reply("x")), to=IMPL, stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"})
    d = decide(s)
    assert (d.row, d.reason, d.prompt) == ("E6", "E6_SWAP_START", ("implement", d.prompt[1]))
    assert [r.body for r in d.prompt[1].requests] == ["Please go on with this step."] and d.prompt[1].stopped.source == "pixi"
    research = swap_issue(impl_step(needs_human_reply("x")), to=IMPL, stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"},
                          code_type=RESEARCH)
    d = decide(research)
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E2", "E2_RESEARCH", frozenset({NH}), frozenset({IMPL}), None)
    assert decide(swap_issue(impl_step(needs_human_reply("x")), to=IMPL, comments=())).reason == "E6_SWAP_NEEDS_COMMENT"


@pytest.mark.rule("D-40", "E6", "D-35")
def test_swap_out_of_a_stop_before_the_first_start_needs_no_comment() -> None:
    s = xsnap([IMPL], state="started", code_type=BUG,
              history=[*E2_HISTORY, human(8, add=[IMPL], remove=[NH])], comments=[pcomment("e2", 6, "E1_TYPE_LABEL", n="0")])
    d = decide(s)
    assert (d.row, d.reason, d.prompt[0], d.prompt[1].requests, d.prompt[1].stopped) == ("E6", "E6_SWAP_START", "implement", (), None)
    # a review has no pull request to look at yet
    review = dataclasses.replace(s, label_ids=(s.label_ids - {IMPL}) | {CR}, history=(*s.history[:-1], human(8, add=[CR], remove=[NH])))
    assert decide(review).reason == "E6_SWAP_CHECK_FAILED"


@pytest.mark.rule("D-40", "D-45", "E6")
def test_swap_waits_for_the_quiet_time_and_writes_nothing() -> None:
    s = swap_issue(impl_step(impl_reply(pr_link(498))), to=CR, stop="E4_PR_CHECK", stop_params={**E4_DRAFT, "pr": "mi-bolt#498"})
    d = decide(s, gh=gh_view(pr_store(498, "BER-992"), number=498), now=at(removal_time(s) + 20))
    assert (d.reason, d.add, d.remove, d.prompt, d.comment) == ("E6_WAIT_QUIET", frozenset(), frozenset(), None, None)


@pytest.mark.rule("D-40", "E6")
def test_program_e6_repair_is_unchanged() -> None:
    # the program wrote the working label (E19 after a person's answer) and stopped before the prompt: today's E6
    s = answered(impl_step(needs_human_reply("no access")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"},
                 after=[prog(40, add=[IMPL])])
    s = dataclasses.replace(s, label_ids=s.label_ids | {IMPL})
    d = decide(s)
    assert (d.row, d.reason, d.prompt[0]) == ("E6", "E6_NO_PROMPT_SINCE_LABEL", "implement")
    assert [r.body for r in d.prompt[1].requests] == ["It is done, please go on."]
    assert d.prompt[1].stopped == xp.StopLine("implement", "no access", "pixi")  # the lost prompt would have had it
    # a bare working label with no gate removal before it is not a swap either
    bare = xsnap([IMPL], history=[prog(5, add=[IMPL])])
    assert decide(bare).reason == "E6_NO_PROMPT_SINCE_LABEL"
    assert decide(bare) == xr_mod.decide_label_swap(view(bare), IMPL, None)


@pytest.mark.rule("D-44", "D-40", "E6")
def test_swap_awaiting_merge_to_code_review_reviews_the_new_head_without_send_back() -> None:
    # BER-988, mi-bolt#513: after the moved head, the person writes a comment and swaps for pixi-code-review (M5)
    s = swap_issue(*approved_steps(513), to=CR, gate=AM, comments=(("Look at the new commit.", 3),), ident="BER-988")
    moved = gh_view(pr_store(513, "BER-988", head_sha=OTHER_HEAD), number=513)
    d = decide(s, gh=moved)
    assert (d.row, d.reason, d.send_back, d.add) == ("E6", "E6_SWAP_START", False, frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.head_sha) == ("pr_review", 2, OTHER_HEAD)  # the next review of the new head
    assert [(r.body, r.sent_back) for r in ctx.requests] == [("Look at the new commit.", False)]  # an answer, no send-back
    assert ctx.stopped is None  # an approval is no stop to explain
    assert view(s).sent_back_at is None and "Answered by" in assemble(d)


@pytest.mark.rule("D-60", "D-40", "E6")
def test_swap_awaiting_merge_to_code_review_with_the_same_head_starts_a_new_review() -> None:
    """D-60: the head did not move since the review, and the person asked for a second look: a new review with
    the next review number, no round and no send-back."""
    s = swap_issue(*approved_steps(513), to=CR, gate=AM, comments=(("Look at the VAT again.", 3),), ident="BER-988")
    same = gh_view(pr_store(513, "BER-988"), number=513)  # the head of the approved review
    d = decide(s, gh=same)
    assert (d.row, d.reason, d.send_back, d.add) == ("E6", "E6_SWAP_START", False, frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round) == ("pr_review", 2)  # the next review number although the head is the same
    assert [(r.body, r.sent_back) for r in ctx.requests] == [("Look at the VAT again.", False)]
    assert view(s).sent_back_at is None


@pytest.mark.rule("D-44", "D-40", "E6", "E21_MANUAL_ONLY")
def test_swap_awaiting_merge_to_fixing_is_the_send_back() -> None:
    s = swap_issue(*approved_steps(513), to=FIX, gate=AM, comments=(("Change the title.", 3),), ident="BER-988")
    moved = gh_view(pr_store(513, "BER-988", head_sha=OTHER_HEAD), number=513)
    d = decide(s, gh=moved)
    assert (d.row, d.reason, d.send_back, d.prompt[0], d.prompt[1].round) == ("E6", "E6_SWAP_START", True, "fix", 1)
    assert [(r.body, r.sent_back) for r in d.prompt[1].requests] == [("Change the title.", True)]
    # the one send-back, used: pixi-manual-only
    base = sent_back_issue(1, final="approve")
    history = [*base.history, prog(5000, add=[AM], remove=[CR]), human(5010, add=[FIX], remove=[AM])]
    used = dataclasses.replace(base, label_ids=frozenset({FIX}) | (base.label_ids - {CR, FIX}), history=tuple(history),
                               comments=(*base.comments, comment("hq", at(5005), user_id=OTHER_HUMAN_ID, body="Again, please.")))
    d = decide(used, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove) == ("E21", "E21_MANUAL_ONLY", frozenset({MO}), frozenset({FIX}))


@pytest.mark.rule("D-46", "D-40", "E6", "E11", "D-55")
def test_swap_manual_only_to_fixing_runs_one_more_fix_and_a_person_merges() -> None:
    # M1: the budget and the send-back are used up (that is why pixi-manual-only is on); the person's swap runs one fix
    base = sent_back_issue(2)
    history = [*base.history, prog(5000, add=[MO], remove=[CR]), human(5010, add=[FIX], remove=[MO])]
    comments = (*base.comments, pcomment("mo", 5001, "E11_MANUAL_ONLY", pr="mi-bolt#515", findings="- F6"),
                comment("hq", at(5005), user_id=OTHER_HUMAN_ID, body="Fix F6, then I merge it myself."))
    s = dataclasses.replace(base, label_ids=frozenset({FIX}) | (base.label_ids - {CR, FIX}), history=tuple(history), comments=comments)
    v = view(s)
    assert v.rounds_used + 1 > v.budget  # beyond the budget
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.add, d.remove) == ("E6", "E6_SWAP_START", False, frozenset(), frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round) == ("fix", v.rounds_used + 1)
    assert [(r.body, r.sent_back) for r in ctx.requests] == [("Fix F6, then I merge it myself.", True)]
    # without a comment the label goes back
    bare = dataclasses.replace(s, comments=base.comments)
    d = decide(bare, gh=gh_view(happy_store()))
    assert (d.reason, d.add, d.remove) == ("E6_SWAP_NEEDS_COMMENT", frozenset({MO}), frozenset({FIX}))


@pytest.mark.rule("D-46", "D-40", "E11")
def test_a_review_that_finds_something_after_the_manual_only_fix_puts_manual_only_back() -> None:
    # the swap's one fix ran, the next review asks for changes: the budget is gone, the rule of E11 holds
    base = sent_back_issue(2)
    n = len(base.comments)
    t = 6000
    history = [*base.history, prog(t - 100, add=[MO], remove=[CR]), human(t - 90, add=[FIX], remove=[MO]), prog(t, add=[CR], remove=[FIX])]
    fix = xprompt("mf", "fix", t - 80, replied(fix_reply([(6, "Fixed", "x")]), sid="mf", ended=t - 70),
                  ctx_for("fix", round=6, findings=(f(6),)))
    review = xprompt("mr", "pr_review", t + 1, replied(review_reply("Changes requested", [(6, "Resolved", "ok")], [finding(7, text="The checkout button overflows the card again")]), sid="mr", ended=t + 9),
                     ctx_for("pr_review", round=7, next_finding=7, previous_findings=(xp.PrevFinding(f(6), "Fixed", "x"),)))
    s = dataclasses.replace(base, label_ids=frozenset({CR}) | (base.label_ids - {CR, FIX}), history=tuple(history),
                            comments=(*base.comments, fix, review))
    assert len(s.comments) == n + 2
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add) == ("E11", "E11_MANUAL_ONLY", frozenset({MO}))



# --- D-46: pixi-manual-only taken off alone --------------------------------------------------------------------------


def manual_only_issue(*, execute_off_with=False, comment_body=None):
    """BER-986, mi-bolt#515: the send-back rounds are used up (E11) and pixi-manual-only is on; the person takes it off."""
    base = sent_back_issue(2)
    history = [*base.history, prog(5000, add=[MO], remove=[CR]), human(5010, remove=[MO, EXE] if execute_off_with else [MO])]
    comments = list(base.comments)
    if comment_body:
        comments.append(comment("hq", at(5005), user_id=OTHER_HUMAN_ID, body=comment_body))
    labels = base.label_ids - {CR, FIX}
    if execute_off_with:
        labels = labels - {EXE}
    return dataclasses.replace(base, label_ids=frozenset(labels), history=tuple(history), comments=tuple(comments))


@pytest.mark.rule("D-46", "E23", "E23_MANUAL_ONLY_BACK")
def test_manual_only_removed_alone_is_put_back_with_three_ways() -> None:
    s = manual_only_issue()
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "MANUAL"
    assert xr_mod.may_be_returning(sorted(s.history, key=lambda e: e.at), LABELS, XL, CFG)
    d = decide_start(s)  # nothing is read from GitHub, and Pixi gets nothing
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == ("E23", "E23_MANUAL_ONLY_BACK", frozenset({MO}), frozenset(), None, False)
    assert d.comment == ("E23_MANUAL_ONLY_BACK", {})
    text = program_text(d)
    assert "pixi-fixing" in text and "pixi-execute" in text and "Todo" in text
    # D-46 (22): the steps of each path, not single words. Path 1 names both swaps; path 2 takes pixi-manual-only and
    # pixi-execute off and puts pixi-execute back (removing pixi-manual-only alone is what the program puts back again)
    assert "swap pixi-manual-only for the step you want, pixi-fixing or pixi-code-review" in text
    assert "take pixi-manual-only and pixi-execute off, put the issue in Todo, then put pixi-execute back on" in text
    assert "remove pixi-manual-only last" not in text
    hu_text = program_text(d, "hu")
    assert "pixi-fixing-re vagy pixi-code-review-ra" in hu_text
    assert "vedd le a pixi-manual-only és a pixi-execute címkét, tedd az issue-t Todo-ba, aztán told vissza a pixi-execute címkét" in hu_text
    assert "a végén vedd le a pixi-manual-only" not in hu_text
    # a comment does not change it: the label alone does not say which way to go; no slot, a left-over label goes
    assert decide_start(manual_only_issue(comment_body="Continue, please."), running=99).reason == "E23_MANUAL_ONLY_BACK"
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    assert decide_start(left).remove == frozenset({AWAITING_APPROVAL})
    # the quiet time holds; the usual start checks too
    assert decide_start(s, now=at(5010 + 20)).reason == "E23_WAIT_QUIET"
    assert decide_start(dataclasses.replace(s, label_ids=s.label_ids | {SKIP})).reason == "E23_SKIP"


@pytest.mark.rule("D-46", "E23", "E16")
def test_manual_only_removed_with_execute_off_is_left_alone() -> None:
    s = manual_only_issue(execute_off_with=True)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) is None
    assert decide_start(s).reason == "NOT_A_CANDIDATE"


@pytest.mark.rule("D-46", "E23", "E1")
def test_manual_only_restart_needs_todo() -> None:
    # path 2: pixi-manual-only and pixi-execute off, then pixi-execute on again (the counters start from zero); the
    # issue is started, and E1 starts only from Todo
    s = manual_only_issue(execute_off_with=True)
    again = dataclasses.replace(s, label_ids=s.label_ids | {EXE}, history=(*s.history, human(5100, add=[EXE])))
    assert xr_mod.exec_start_kind(again, LABELS, XL, eprompts(again), CFG) == "new"
    assert decide_start(again).reason == "E1_NOT_TODO"
    todo_again = dataclasses.replace(again, state_type="unstarted", history=(*again.history, human(5101, to_state="unstarted", from_state="started")))
    d = decide_start(todo_again)
    assert (d.row, d.reason) == ("E1", "E1_START")
    # taking pixi-execute off after pixi-manual-only, and putting it back, is the same restart
    s = manual_only_issue()
    cycled = dataclasses.replace(s, history=(*s.history, human(5020, remove=[EXE]), human(5030, add=[EXE])))
    assert xr_mod.exec_start_kind(cycled, LABELS, XL, eprompts(cycled), CFG) == "new"


@pytest.mark.rule("D-46", "E23")
def test_manual_only_put_back_is_looked_through_when_the_swap_check_failed() -> None:
    # the swap from pixi-manual-only to pixi-code-review failed (the pull request is not fit); then the person takes the
    # needs-human off: the stop that is answered is still pixi-manual-only, which goes back
    s = manual_only_issue(comment_body="Review it.")
    s = dataclasses.replace(s, history=tuple(s.history[:-1]))  # the removal of pixi-manual-only is replaced by the swap
    history = [*s.history, human(5010, add=[CR], remove=[MO]), prog(5020, add=[NH], remove=[CR]), human(5400, remove=[NH])]
    comments = (*s.comments, pcomment("sw", 5021, "E6_SWAP_CHECK_FAILED", failed="the pull request is a draft"))
    s = dataclasses.replace(s, history=tuple(history), comments=comments)
    sc = xr_mod.stop_context(view(s))
    assert (sc.label, sc.signal) == (MO, "MANUAL")
    d = decide_start(s, now=at(5800))
    assert (d.row, d.reason, d.add) == ("E23", "E23_MANUAL_ONLY_BACK", frozenset({MO}))


def failed_swap_out_of_awaiting_merge(stop=None, removed_at=5400):
    """The approval waits (``stop`` is the code of the approval's own comment, None = the shadow-mode comment); the
    person swaps pixi-awaiting-merge for pixi-code-review with a comment, the pull request is a draft
    (E6_SWAP_CHECK_FAILED: pixi-needs-human on); the person fixes it, comments and takes needs-human off."""
    s = swap_issue(*approved_steps(498), to=CR, gate=AM, stop=stop, comments=(("Review it again, please.", 3),))
    t = removal_time(s)
    history = [*s.history, prog(t + 20, add=[NH], remove=[CR]), human(removed_at, remove=[NH])]
    comments = (
        *s.comments, pcomment("sw", t + 21, "E6_SWAP_CHECK_FAILED", failed="the pull request is a draft"),
        comment("fixed", at(removed_at - 30), user_id=OTHER_HUMAN_ID, body="I marked it ready."),
    )
    return dataclasses.replace(s, label_ids=s.label_ids - {CR}, history=tuple(history), comments=comments)


@pytest.mark.rule("D-42", "D-60", "D-39", "E19")
@pytest.mark.parametrize("stop", [None, "E8_NOT_MERGED"])
def test_e19_after_a_failed_swap_out_of_awaiting_merge_is_not_a_send_back(stop) -> None:
    """D-42: the person asked for a review (D-60), not for the once-per-issue send-back (D-39 needs a comment and the
    removal of pixi-awaiting-merge itself), so the failed swap is not a send-back and Pixi gets no fix. The stop that
    is answered is still the approval (the look-through), and what runs is what that stop says: the approval is
    decided again from the reply, or the review runs again. Which of these, or the step the person chose, or a put-back
    asking to swap again is wanted, is an open point."""
    s = failed_swap_out_of_awaiting_merge(stop)
    assert xr_mod.stop_context(view(s)).signal == "E21"  # the look-through still reads the original approval
    gh = gh_view(pr_store(498, "BER-992"), number=498, gate=True, viewer=True, mentions=[])
    d = decide_start(s, gh=gh, now=at(5400 + 400))
    assert d.send_back is False and d.reason != "E19_TO_FIXING" and (d.prompt is None or d.prompt[0] != "fix")
    assert d.row in ("E8", "E19")
    # the once-per-issue send-back is still unused: a person can still use it with a comment and the label removal
    assert view(s).sent_back_at is None


# --- M4: pixi-execute on an issue with no working label, closed by a person -------------------------------------------


@pytest.mark.rule("D-48", "E18", "D-59")
@pytest.mark.parametrize("state", ["completed", "canceled", "duplicate"])
def test_e18_closed_by_a_person_without_a_working_label_takes_pixi_execute_off(state: str) -> None:
    # BER-1011: nothing but pixi-execute on the issue; the final labels stay (E23: the program never touches them)
    s = xsnap([], state=state, identifier="BER-1011", history=[human(10, to_state=state, from_state="started")])
    d = decide_start(s)
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.comment) == ("E18", "E18_CLOSED_EXECUTE_OFF", frozenset(), frozenset({EXE}), None, None)
    with_final = xsnap([MO], state=state, history=[human(10, to_state=state, from_state="started")])
    assert decide_start(with_final).remove == frozenset({EXE})
    # D-59: a stale pixi-would-merge goes with pixi-execute (it is the label of a verdict nobody will act on now); without it
    # only pixi-execute goes
    with_would = xsnap([WOULD], state=state, history=[human(10, to_state=state, from_state="started")])
    d_would = decide_start(with_would)
    assert (d_would.reason, d_would.remove) == ("E18_CLOSED_EXECUTE_OFF", frozenset({EXE, WOULD}))
    assert decide_start(s).remove == frozenset({EXE})
    # no wait: closing is an immediate stop (D-45)
    assert decide_start(s, now=at(11)).reason == "E18_CLOSED_EXECUTE_OFF"


@pytest.mark.rule("D-48", "E18")
def test_e18_closed_is_not_touched_when_pixi_or_the_program_closed_it_or_a_gate_label_is_on() -> None:
    closed = [human(10, to_state="completed", from_state="started")]
    by_pixi = xsnap([], state="completed", history=[pixi(10, to_state="completed")])
    assert decide_start(by_pixi).reason != "E18_CLOSED_EXECUTE_OFF"
    by_program = xsnap([], state="completed", history=[prog(10, to_state="completed")])
    assert decide_start(by_program).reason != "E18_CLOSED_EXECUTE_OFF"
    no_move = xsnap([], state="completed", history=[])
    assert decide_start(no_move).reason != "E18_CLOSED_EXECUTE_OFF"
    gate = xsnap([NH], state="completed", history=closed)  # the in-progress E18 takes the gate label and pixi-execute
    assert decide_start(gate).reason != "E18_CLOSED_EXECUTE_OFF"
    off = xsnap([], state="completed", execute=False, history=closed)
    assert decide_start(off).reason != "E18_CLOSED_EXECUTE_OFF"
    # Backlog is no closing: today's behaviour
    backlog = xsnap([], state="backlog", history=[human(10, to_state="backlog", from_state="started")])
    assert decide_start(backlog).reason == "E1_NOT_TODO"


# --- D-41: a type label during a run keeps the counters ---------------------------------------------------------------


@pytest.mark.rule("D-41", "E19", "E2", "E2_RESEARCH")
def test_e19_after_e2_on_a_run_work_keeps_rounds_and_ledger() -> None:
    # BER-994: one fix was done, Pixi stopped in the second (E5); while the person answered, pixi-research went on and
    # off, and the program wrote E2_RESEARCH in between: that is no first start, so the rounds and the ledger stay
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "x")]), findings=(f(1),)),
             review_step(review_reply("Changes requested", [(1, "Resolved", "ok")], [finding(2)]), round=2, next_finding=2,
                         previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),)),
             fix_step(needs_human_reply("I need the demo user."), round=2, findings=(f(2),))]
    probe = answered(*steps, stop="E5_NEEDS_HUMAN", stop_params={"step": "fix"}, comments=(("Use the demo user.", 3),), ident="BER-994")
    t = removal_time(probe)
    mid = [
        prog(t + 15, add=[NH]),
        pcomment("e2", t + 16, "E2_RESEARCH"),
        comment("c2", at(t + 25), user_id=OTHER_HUMAN_ID, body="Research label removed, go on."),
        human(t + 30, remove=[NH]),
    ]
    s = answered(*steps, stop="E5_NEEDS_HUMAN", stop_params={"step": "fix"}, comments=(("Use the demo user.", 3),), ident="BER-994",
                 after=mid)
    fe = xt_mod.flow_timeline(s, LABELS, XL, eprompts(s), CFG)
    e2 = next(x for x in fe if x.actor == "program" and x.entry.at == at(t + 15))
    assert (e2.stage2, e2.prerun) == (True, False)  # the write of E2 on a run work is no first start
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    assert not xr_mod._is_e2_continuation(s, LABELS, XL, eprompts(s), CFG)
    v = view(s)
    assert v.t1 == at(10) and v.reviews_done == 2 and [x.id for x in v.ledger().open_blocking] == [2]
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason) == ("E19", "E19_TO_FIXING")
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.findings) == ("fix", 2, (f(2),))
    assert [r.body for r in ctx.requests] == ["Use the demo user.", "Research label removed, go on."]


@pytest.mark.rule("D-41", "E1", "E16")
def test_execute_off_and_on_resets_the_counters() -> None:
    history, comments, _ = story(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)))
    t = seconds(max(e.at for e in history))
    history += [human(t + 1, remove=[EXE]), prog(t + 2, remove=[FIX]),
                human(t + 10, add=[EXE], to_state="unstarted", from_state="started")]
    s = xsnap([], state="unstarted", history=history, comments=comments)
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "new"
    assert decide_start(s).reason == "E1_START"
    # once the new E1 is written, nothing of the old run counts
    started = dataclasses.replace(s, label_ids=s.label_ids | {IMPL}, state_type="started",
                                  history=(*s.history, prog(t + 20, add=[IMPL])))
    v = view(started)
    assert v.t1 == at(t + 20) and v.rounds_used == 0 and v.ledger().open_blocking == () and v.requests() == ()


@pytest.mark.rule("D-41", "E17", "E1_TYPE_LABEL", "E19_E2_FIRST_START")
def test_e17_restart_then_type_label_is_first_start() -> None:
    # a person took the working label off during a run (E17) and moved the issue back to Todo; the start finds two type
    # labels: that E2 is a first start again, and the person's removal restarts the issue from zero
    history, comments, _ = story(impl_step(), review_step(CHANGES))
    t = seconds(max(e.at for e in history))
    history += [human(t + 5, remove=[CR]), human(t + 8, to_state="unstarted", from_state="started"),
                prog(t + 400, add=[NH]), human(t + 420, remove=[FEATURE, NH])]
    comments.append(pcomment("e1", t + 401, "E1_TYPE_LABEL", n="2"))
    s = xsnap([], state="unstarted", code_type=BUG, history=history, comments=comments)
    fe = xt_mod.flow_timeline(s, LABELS, XL, eprompts(s), CFG)
    write = next(x for x in fe if x.actor == "program" and x.entry.at == at(t + 400))
    assert (write.stage2, write.prerun) == (True, True)
    assert xr_mod._is_e2_continuation(s, LABELS, XL, eprompts(s), CFG)
    d = decide_start(s)
    assert (d.row, d.reason, d.prompt[0]) == ("E19", "E19_E2_FIRST_START", "implement")


# --- the rest of the redesign: the send-back through a type gate, no stop line on a send-back, the actorless change ---------


@pytest.mark.rule("D-27", "D-41", "E21", "E19", "E2_RESEARCH")
def test_e21_return_through_the_type_gate_is_still_the_send_back() -> None:
    # the person sent the pull request back while pixi-research was on the issue: E2 wrote pixi-needs-human; the person
    # took the label off and removed that needs-human: the stop that is answered is the approval, and it is the send-back
    s = returned_gate_am(*approved_steps(497), comment_body="Please change the title.", identifier="BER-995")
    t = removal_time(s)
    mid = [prog(t + 15, add=[NH]), pcomment("e2", t + 16, "E2_RESEARCH"),
           comment("c2", at(t + 25), user_id=OTHER_HUMAN_ID, body="The research label is off."), human(t + 30, remove=[NH])]
    s = dataclasses.replace(s, history=(*s.history, *[e for e in mid if hasattr(e, "added")]),
                            comments=(*s.comments, *[c for c in mid if hasattr(c, "body")]))
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
    assert not xr_mod._is_e2_continuation(s, LABELS, XL, eprompts(s), CFG)  # no first start: the issue ran
    sc = xr_mod.stop_context(view(s))
    assert (sc.label, sc.signal) == (AM, "E21")
    d = decide_start(s, gh=gh_view(pr_store(497, "BER-995"), number=497))
    assert (d.row, d.reason, d.send_back, d.prompt[0]) == ("E19", "E19_TO_FIXING", True, "fix")
    assert [r.body for r in d.prompt[1].requests] == ["Please change the title.", "The research label is off."]
    assert d.prompt[1].stopped is None  # a send-back is no stop to explain


@pytest.mark.rule("D-27", "D-38", "E19", "E10")
def test_a_send_back_and_a_first_start_carry_no_stop_line() -> None:
    s = returned(*rounds_steps(3), comment_body="Cover the empty cart too.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    assert decide_start(s, gh=gh_view(happy_store())).prompt[1].stopped is None
    am = returned_gate_am(*rounds_steps(0, "approve"))
    assert decide_start(am, gh=gh_view(happy_store())).prompt[1].stopped is None
    first = xsnap([], state="unstarted", history=[*E2_HISTORY, human(8, add=[BUG], remove=[NH])], comments=[REQUEST])
    assert decide_start(first).prompt[1].stopped is None


@pytest.mark.rule("D-45", "E21")
def test_quiet_ignores_an_actorless_state_change() -> None:
    # the Linear GitHub integration moves the issue to In Review as a bot after the person's last change: that does not
    # start the five minutes again
    s = returned_gate_am(*approved_steps(514), comment_body="Please change the title.", identifier="BER-987")
    t = removal_time(s)
    s = dataclasses.replace(s, history=(*s.history, hist(t + 200, None, to_state="started", bot="bot-1")))
    gh = gh_view(pr_store(514, "BER-987"), number=514)
    assert decide_start(s, gh=gh, now=at(t + 301)).reason == "E21_TO_FIXING"
    assert decide_start(s, gh=gh, now=at(t + 299)).reason == "E21_WAIT_QUIET"


@pytest.mark.rule("D-45", "E16", "E18")
def test_e16_and_e18_do_not_wait() -> None:
    # stopping is immediate: pixi-skip, taking pixi-execute off, and a person closing the issue
    base = issue(impl_step())
    just_now = seconds(max(e.at for e in base.history)) + 1
    skipped = dataclasses.replace(base, label_ids=base.label_ids | {SKIP}, history=(*base.history, human(just_now, add=[SKIP])))
    assert decide(skipped, now=at(just_now + 1)).row == "E16"
    closed = dataclasses.replace(base, state_type="completed", history=(*base.history, human(just_now, to_state="completed", from_state="started")))
    assert decide(closed, now=at(just_now + 1)).row == "E18"


@pytest.mark.rule("D-27", "E19", "E24_PR_NOT_OPEN")
def test_the_program_comment_fields_are_read_whatever_the_language() -> None:
    first = xr_mod._first_line_fields
    assert first("E24_PR_NOT_OPEN", xp.exec_program_text("E24_PR_NOT_OPEN", "hu", state="merged", step="fix", pr="a#1")) == {
        "state": "merged", "step": "fix",
    }
    assert first("E15_QUESTION", xp.exec_program_text("E15_QUESTION", "en", step="review")) == {"step": "review"}
    assert first("E2_RESEARCH", xp.exec_program_text("E2_RESEARCH", "en")) == {}
    assert first("E15_QUESTION", "mi-issue-forge: something else") == {}


@pytest.mark.rule("D-27", "E19", "E25", "E25_GITHUB_UNREADABLE")
def test_the_look_through_stops_at_a_step_that_ran() -> None:
    # the person answered the E5 stop, the implement step ran again and was read, and then E25 stopped the review: the
    # stop that the next answer is read against is the E25 one, not the E5 that was answered before the step ran
    first = answered(impl_step(needs_human_reply("no access")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"})
    t = removal_time(first)
    ran = [
        prog(t + 10, add=[IMPL]),
        xprompt("c2", "implement", t + 11, replied(impl_reply(), sid="s2", ended=t + 20)),
        prog(t + 40, add=[NH], remove=[IMPL]),
        pcomment("e25", t + 41, "E25_GITHUB_UNREADABLE"),
        comment("late", at(t + 50), user_id=OTHER_HUMAN_ID, body="The token is fixed."),
        human(t + 55, remove=[NH]),
    ]
    s = answered(impl_step(needs_human_reply("no access")), stop="E5_NEEDS_HUMAN", stop_params={"step": "implement"}, after=ran)
    v = view(s)
    sc = xr_mod.stop_context(v)
    assert (sc.code, sc.step) == ("E25_GITHUB_UNREADABLE", "implement") and sc.gate is v.timeline[-2].entry
    assert [r.body for r in v.requests()] == ["The token is fixed."]  # the answer to the first stop is not counted again
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.reason, d.prompt[0]) == ("E19_RECHECK_TO_REVIEW", "pr_review")


@pytest.mark.rule("D-40", "E6")
def test_a_working_label_a_person_put_on_with_no_gate_removed_is_todays_e6() -> None:
    s = xsnap([IMPL], history=[human(5, add=[IMPL])])
    d = decide(s)
    assert (d.row, d.reason, d.prompt[0]) == ("E6", "E6_NO_PROMPT_SINCE_LABEL", "implement")


@pytest.mark.rule("D-40", "E6")
def test_swap_to_code_review_with_a_link_that_is_no_pull_request_fails_the_check() -> None:
    s = swap_issue(impl_step(impl_reply("https://example.com/not-a-pull-request")), to=CR)
    d = decide(s)
    assert (d.reason, d.add, d.remove) == ("E6_SWAP_CHECK_FAILED", frozenset({NH}), frozenset({CR}))
    assert "not a pull request URL" in d.comment[1]["failed"]
    hu = xp.exec_program_text(d.comment[0], "hu", **{**d.comment[1], "failed": "x"})
    assert "{" not in hu


@pytest.mark.rule("D-44", "D-40", "E21", "E6")
@pytest.mark.parametrize(("to", "reason_send_back"), [(CR, False), (FIX, True)])
def test_swap_after_a_head_moved_put_back_answers_the_approval(to, reason_send_back) -> None:
    # BER-988: the program put pixi-awaiting-merge back because the head moved; the person swaps it for one of the two ways
    steps = approved_steps(513)
    probe = answered(*steps, gate=AM, comments=(("Look at it again.", 3),), ident="BER-988")
    t = removal_time(probe)
    after = [
        prog(t + 15, add=[AM]),
        pcomment("hm", t + 16, "E21_HEAD_MOVED", pr="mi-bolt#513", judged=HEAD[:7], head=OTHER_HEAD[:7]),
        comment("late", at(t + 30), user_id=OTHER_HUMAN_ID, body="Review the new commit too."),
        human(t + 40, add=[to], remove=[AM]),
    ]
    s = answered(*steps, gate=AM, comments=(("Look at it again.", 3),), ident="BER-988", after=after[:3])
    s = dataclasses.replace(s, label_ids=frozenset({to}) | s.label_ids, history=(*s.history, after[3]))
    sc = xr_mod.stop_context(view(s))
    assert (sc.label, sc.signal, sc.code) == (AM, "E21", None)  # the approval itself, not the put-back
    d = decide(s, gh=gh_view(pr_store(513, "BER-988", head_sha=OTHER_HEAD), number=513))
    assert (d.row, d.reason, d.send_back) == ("E6", "E6_SWAP_START", reason_send_back)
    assert [r.body for r in d.prompt[1].requests] == ["Look at it again.", "Review the new commit too."]  # both comments
    assert d.prompt[0] == ("fix" if reason_send_back else "pr_review")


@pytest.mark.rule("D-46", "D-40", "E23", "E6")
def test_swap_after_a_manual_only_put_back_answers_the_original_stop() -> None:
    s = manual_only_issue(comment_body="Fix F6, please.")
    put = [prog(5020, add=[MO]), pcomment("mb", 5021, "E23_MANUAL_ONLY_BACK"),
           comment("late", at(5100), user_id=OTHER_HUMAN_ID, body="Fix F6 and I merge it."), human(5200, add=[FIX], remove=[MO])]
    s = dataclasses.replace(s, label_ids=s.label_ids | {FIX}, history=(*s.history, *put[:1], put[3]),
                            comments=(*s.comments, put[1], put[2]))
    sc = xr_mod.stop_context(view(s))
    assert (sc.label, sc.signal) == (MO, "MANUAL") and sc.gate.at == at(5000)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.send_back, d.prompt[0]) == ("E6", "E6_SWAP_START", False, "fix")
    assert [r.body for r in d.prompt[1].requests] == ["Fix F6, please.", "Fix F6 and I merge it."]


# --- BER-985 (D-64): a person answers the stop of the merge gate ------------------------------------------------------------


GATE_STOP = {"tries": 3, "pr_url": PR_URL, "failed": "head_and_mergeable: not mergeable (mergeable_state: dirty)"}
REAL = with_cfg(auto_merge=True)  # AUTO_MERGE on: real mode (the default test config is the shadow mode)
CONFLICT_TEXT = xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#431", base="main")
CI_TEXT = xp.fix_first_text("ci_red", "fix", "en", sha=HEAD[:7], failed="CI: failure")
BAD_QUOTE = review_reply("Approve", basis=("- `no such line in the diff` (data/catalog/catalog.json) - x",))
NO_QUOTE = review_reply("Approve", basis=("- None",))
CONTINUE_COMMENT = "It is done, please go on."


def gate_stopped(*steps, **kw):
    """The program stopped on pixi-needs-human with the comment of the third failure of the merge gate; a person answered."""
    return answered(*steps, stop="E7_GATE_NEEDS_HUMAN", stop_params=GATE_STOP, **kw)


def gate_fix_prompt(round, try_no, code="conflict", text=CONFLICT_TEXT, reply=None):
    return fix_step(
        fix_reply([]) if reply is None else reply, round=round, fix_first=xp.FixFirst(try_no, 3, code, text),
    )


def conflict_store():
    return store_with(mergeable=False, mergeable_state="dirty")


def red_ci_store():
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_failed.json")
    return store


def after_person(s, store, *, running=0, cfg=REAL, now=None):
    """What the program does with the answered stop; the gate is read from ``store`` (a real-mode read)."""
    return decide_start(s, running=running, cfg=cfg, gh=gh_view(store, gate=True), **({} if now is None else {"now": now}))


def gate_fix_of(d, *, round, try_no, code):
    """The decision is the gate fix of the continuation: the working label, the number, the paragraph, the comment."""
    assert (d.row, d.reason, d.add, d.remove) == ("E19", "E19_TO_FIXING", frozenset({FIX}), frozenset())
    kind, ctx = d.prompt
    assert kind == "fix" and (ctx.round, ctx.findings, ctx.pr_url) == (round, (), PR_URL)
    assert (ctx.fix_first.code, ctx.fix_first.try_no, ctx.fix_first.max_tries) == (code, try_no, 3)
    assert [r.body for r in ctx.requests] == [CONTINUE_COMMENT]  # the person's comment is the request
    assert assemble(d).endswith(f"Fix this first (try {try_no} of 3): {ctx.fix_first.text}\n")
    return ctx


def conflict_stop_after_review_steps():
    return [
        *rounds_steps(1, "approve"), gate_fix_prompt(2, 2), review_step(APPROVE, round=3),
        gate_fix_prompt(3, 3), review_step(APPROVE, round=4),
    ]


def conflict_stop_after_review():
    """A fix round (counts), then two gate fixes with a review after each: the third failure was a conflict again."""
    return gate_stopped(*conflict_stop_after_review_steps())


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_conflict_third_failure_after_a_review_continues_as_a_gate_fix() -> None:
    # away decision 3: the stop came in the merge gate after a review that approved; the head did not move and the
    # conflict is still there, so Pixi gets a fix with the person's comment (not the review: it cannot rebase, D-6)
    s = conflict_stop_after_review()
    assert xr_mod.stop_context(view(s, REAL)).code == "E7_GATE_NEEDS_HUMAN"
    d = after_person(s, conflict_store())
    ctx = gate_fix_of(d, round=3, try_no=2, code="conflict")  # the last gate fix's number again
    assert "mi-bolt#431" in ctx.fix_first.text
    # the fix is a gate fix: it eats no review round and keeps the no-commit check
    s2 = answered(
        *rounds_steps(1, "approve"), gate_fix_prompt(2, 2), review_step(APPROVE, round=3), gate_fix_prompt(3, 3),
        review_step(APPROVE, round=4), ("fix", fix_reply([]), ctx),
        stop="E7_GATE_NEEDS_HUMAN", stop_params=GATE_STOP,
    )
    v = view(s2, REAL)
    assert (v.rounds_used, v.gate_rounds, v.next_fix_number) == (1, frozenset({2, 3}), 4)


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_red_ci_third_failure_continues_as_a_gate_fix_with_the_ci_reason() -> None:
    s = gate_stopped(impl_step(), review_step(APPROVE), gate_fix_prompt(1, 3, "ci_red", CI_TEXT), review_step(APPROVE, round=2))
    d = after_person(s, red_ci_store())
    ctx = gate_fix_of(d, round=1, try_no=2, code="ci_red")
    assert HEAD[:7] in ctx.fix_first.text and "failure" in ctx.fix_first.text  # the sha and the failed runs, read now


@pytest.mark.rule("D-49", "D-64", "E19")
@pytest.mark.parametrize(
    ("reply", "code", "text"),
    [
        (BAD_QUOTE, "risk_quote", xp.fix_first_text("risk_quote", "pr_review", "en", lines="x")),
        (NO_QUOTE, "risk_quote_none", xp.fix_first_text("risk_quote_none", "pr_review", "en")),
    ],
)
def test_risk_basis_third_failure_runs_the_review_again(reply, code, text) -> None:
    # the Risk basis is the reviewer's own output: only a review can make it good (D-6, D-49)
    s = gate_stopped(
        impl_step(), review_step(reply), review_step(reply, fix_first=xp.FixFirst(2, 3, code, text)),
        review_step(reply, fix_first=xp.FixFirst(3, 3, code, text)),
    )
    d = after_person(s, happy_store())
    assert (d.row, d.reason, d.add) == ("E19", "E19_TO_CODE_REVIEW", frozenset({CR}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.fix_first) == ("pr_review", 2, None)  # the next review number
    assert [r.body for r in ctx.requests] == [CONTINUE_COMMENT]
    assert assemble(d)


@pytest.mark.rule("D-64", "E19", "D-44")
def test_a_pushed_head_runs_the_review_not_a_fix() -> None:
    # the person fixed the pull request themselves and pushed: the review looks at the new commit
    s = conflict_stop_after_review()
    store = pr_store(head_sha=OTHER_HEAD, mergeable=False, mergeable_state="dirty")
    d = after_person(s, store)
    assert (d.row, d.reason, d.add) == ("E19", "E19_TO_CODE_REVIEW", frozenset({CR}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.head_sha, ctx.fix_first) == ("pr_review", 5, OTHER_HEAD, None)
    assert [r.body for r in ctx.requests] == [CONTINUE_COMMENT]


@pytest.mark.rule("D-64", "E19", "E7", "E8", "E7_E8_WAIT")
def test_unchanged_head_the_gate_passes_now_merges_or_waits() -> None:
    s = conflict_stop_after_review()
    d = after_person(s, happy_store())  # the person fixed it in some other way (the base moved back): nothing to fix
    assert (d.row, d.reason, d.prompt, d.merge) == ("E7", "E7_MERGE", None, ("mi-bolt", 431, HEAD))  # no Pixi, no review
    assert d.remove == frozenset({EXE})
    shadow = after_person(s, happy_store(), cfg=CFG)  # shadow mode: the verdict as today
    assert (shadow.row, shadow.reason, shadow.merge, shadow.prompt) == ("E8", "E8_SHADOW_YES", None, None)
    running = happy_store()
    running.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    soon = at(removal_time(s) + HUMAN_QUIET + 60)  # the CI wait is counted from the person's removal
    waiting = after_person(s, running, now=soon)  # CI is still running: wait
    assert (waiting.row, waiting.reason, waiting.prompt, waiting.merge) == ("wait", "E19_WAIT_CI", None, None)


@pytest.mark.rule("D-64", "E19", "E8")
@pytest.mark.parametrize("what", ["size", "draft", "forbidden"])
def test_unchanged_head_a_failure_pixi_cannot_fix_is_e8(what) -> None:
    s = conflict_stop_after_review()
    if what == "size":
        store = store_with(additions=900)
    elif what == "draft":
        store = store_with(draft=True)
    else:
        store = happy_store()
        store.add_pr("mi-bolt", 431, "s2_derived_pr_open_ready.json", "s2_derived_files_forbidden.json", "s2_gh_runs_mibolt424.json")
    d = after_person(s, store)
    assert (d.row, d.reason, d.prompt, d.merge) == ("E8", "E8_NOT_MERGED", None, None)  # a person decides
    named = {"size": "size: 902 lines (limit 400)", "draft": "head_and_mergeable: the pull request is a draft", "forbidden": "no_forbidden_path"}
    assert d.comment[0] == "E8_NOT_MERGED" and named[what] in d.comment[1]["failed"]


@pytest.mark.rule("D-64", "D-50", "E19")
def test_gate_continuation_takes_a_stale_would_merge_off() -> None:
    # a send-back (a fix or the review) is not a yes: an older pixi-would-merge goes with the stopped step
    s = conflict_stop_after_review()
    s = dataclasses.replace(s, label_ids=frozenset(s.label_ids) | {WOULD})
    assert after_person(s, conflict_store()).remove == frozenset({WOULD})
    reviewed = gate_stopped(impl_step(), review_step(NO_QUOTE))
    reviewed = dataclasses.replace(reviewed, label_ids=frozenset(reviewed.label_ids) | {WOULD})
    d = after_person(reviewed, happy_store())
    assert d.prompt[0] == "pr_review" and d.remove == frozenset({WOULD})


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_no_commit_third_failure_continues_the_same_fix_with_the_same_number() -> None:
    # the stopped prompt is a fix (E13_GATE_NO_COMMIT): today's behaviour, whatever the gate says now
    s = gate_stopped(impl_step(), review_step(APPROVE), gate_fix_prompt(1, 3))
    d = after_person(s, conflict_store())
    assert (d.row, d.reason, d.add) == ("E19", "E19_TO_FIXING", frozenset({FIX}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.fix_first, ctx.findings) == ("fix", 1, None, ())  # a new count of tries, the same number
    assert [r.body for r in ctx.requests] == [CONTINUE_COMMENT]
    assert assemble(d)


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_third_failure_with_no_earlier_gate_fix_numbers_the_fix_into_gate_rounds() -> None:
    # risk, risk, conflict: no gate fix yet, so the continuation fix carries the paragraph that puts its number in gate_rounds
    text = xp.fix_first_text("risk_quote_none", "pr_review", "en")
    steps = (
        impl_step(), review_step(NO_QUOTE), review_step(NO_QUOTE, fix_first=xp.FixFirst(2, 3, "risk_quote_none", text)),
        review_step(APPROVE, fix_first=xp.FixFirst(3, 3, "risk_quote_none", text)),
    )
    s = gate_stopped(*steps)
    assert view(s, REAL).gate_rounds == frozenset()
    d = after_person(s, conflict_store())
    ctx = gate_fix_of(d, round=1, try_no=2, code="conflict")
    s2 = gate_stopped(*steps, ("fix", fix_reply([]), ctx))
    v = view(s2, REAL)
    assert (v.gate_rounds, v.rounds_used, v.next_fix_number) == (frozenset({1}), 0, 2)  # no review round used


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_third_failure_after_an_ordinary_fix_round_and_no_gate_fix_takes_the_next_number() -> None:
    # a review fix round (counts), then risk, risk, conflict: no gate fix yet, so the continuation fix takes the next fix
    # number (2), not number 1, which the review fix already used, and it eats no review round
    text = xp.fix_first_text("risk_quote_none", "pr_review", "en")
    no_quote = review_reply("Approve", [(1, "Resolved", "ok")], basis=("- None",))
    steps = (
        *rounds_steps(1)[:-1],
        review_step(no_quote, round=2, next_finding=2, previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),)),
        review_step(no_quote, round=2, fix_first=xp.FixFirst(2, 3, "risk_quote_none", text)),
        review_step(APPROVE, round=2, fix_first=xp.FixFirst(3, 3, "risk_quote_none", text)),
    )
    s = gate_stopped(*steps)
    v = view(s, REAL)
    assert (v.gate_rounds, v.rounds_used, v.next_fix_number) == (frozenset(), 1, 2)
    d = after_person(s, conflict_store())
    ctx = gate_fix_of(d, round=2, try_no=2, code="conflict")
    v2 = view(gate_stopped(*steps, ("fix", fix_reply([]), ctx)), REAL)
    assert (v2.gate_rounds, v2.rounds_used, v2.next_fix_number) == (frozenset({2}), 1, 3)  # rounds_used unchanged


@pytest.mark.rule("D-64", "E19", "D-34", "E13")
def test_an_older_pull_requests_gate_fix_does_not_lend_its_number() -> None:
    # a conflict fix (number 1) was sent for an older pull request of the issue; the stop is about pull request 431, which
    # has no gate fix yet: its continuation fix takes the next number (2), never number 1 of the other pull request
    older = fix_step(
        fix_reply([]), round=1, pr_url=pr_link(491),
        fix_first=xp.FixFirst(2, 3, "conflict", xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#491", base="main")),
    )
    s = gate_stopped(impl_step(), review_step(APPROVE), older, review_step(APPROVE, round=2))
    assert view(s, REAL).gate_rounds == frozenset({1})
    d = after_person(s, conflict_store())
    gate_fix_of(d, round=2, try_no=2, code="conflict")
    # the same pull request does lend its number: the last gate fix of 431 again (see the test above for 431 with one)
    same = fix_step(
        fix_reply([]), round=1, pr_url=PR_URL,
        fix_first=xp.FixFirst(2, 3, "conflict", CONFLICT_TEXT),
    )
    s2 = gate_stopped(impl_step(), review_step(APPROVE), same, review_step(APPROVE, round=2))
    gate_fix_of(after_person(s2, conflict_store()), round=1, try_no=2, code="conflict")


def continued(s, d, *more, t):
    """``s`` after the program started ``d``'s prompt (the gate fix of the continuation) and went on: the prompt, its reply,
    the review label and an approving review of the same head; ``more`` are ``(kind, reply, ctx)`` steps in between."""
    kind, ctx = d.prompt
    items = [
        prog(t, add=[FIX]),
        xprompt("k1", "fix", t + 1, replied(fix_reply([]), sid="k1", ended=t + 9), ctx),
        prog(t + 20, add=[CR], remove=[FIX]),
        xprompt("k2", "pr_review", t + 21, replied(APPROVE, sid="k2", ended=t + 29), ctx_for("pr_review", round=ctx.round + 2)),
    ]
    history = [x for x in items if not hasattr(x, "body")]
    comments = [x for x in items if hasattr(x, "body")]
    return dataclasses.replace(
        s, label_ids=frozenset(s.label_ids) | {CR}, history=(*s.history, *history), comments=(*s.comments, *comments)
    )


@pytest.mark.rule("D-64", "D-32", "E19")
def test_tries_count_from_the_person_and_the_third_failure_after_it_stops_again() -> None:
    s = conflict_stop_after_review()
    d = after_person(s, conflict_store())
    gate_fix_of(d, round=3, try_no=2, code="conflict")  # the first reading after the person is try 1; this fix is try 2
    t = removal_time(s) + 10
    s2 = continued(s, d, t=t)  # the continuation fix ran and an approving review followed: the conflict is still there
    v2 = view(s2, REAL)
    assert xl_mod.gate_try_no(v2, PR_URL) == 2  # counted from the stop the person answered, not from the earlier tries
    again = decide(s2, cfg=REAL, gh=gh_view(conflict_store(), gate=True))
    assert (again.reason, again.prompt[1].fix_first.try_no, again.prompt[1].fix_first.code) == ("E7_CONFLICT_FIX", 3, "conflict")
    assert again.prompt[1].round == 4  # a new gate-fix number after the continuation's
    s3 = continued(s2, again, t=t + 100)
    stop = decide(s3, cfg=REAL, gh=gh_view(conflict_store(), gate=True))
    assert (stop.reason, stop.add, stop.prompt) == ("E7_GATE_NEEDS_HUMAN", frozenset({NH}), None)  # the third failure stops again
    assert stop.comment[1]["tries"] == 3


@pytest.mark.rule("D-64", "E19")
def test_conflict_and_red_ci_together_continue_as_a_conflict_fix() -> None:
    s = conflict_stop_after_review()
    store = conflict_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_failed.json")
    d = after_person(s, store)
    gate_fix_of(d, round=3, try_no=2, code="conflict")  # the conflict first, as everywhere


@pytest.mark.rule("D-64", "E19", "D-27")
def test_gate_stop_without_a_new_comment_is_put_back() -> None:
    s = gate_stopped(*conflict_stop_after_review_steps(), comments=())
    d = after_person(s, conflict_store())
    assert (d.row, d.reason, d.prompt) == ("E19", "E19_NEEDS_COMMENT", None)
    assert d.add == frozenset({NH}) and d.comment[0] == "E19_NEEDS_COMMENT"


@pytest.mark.rule("D-64", "E19", "D-36")
def test_gate_stop_continuation_with_a_merged_or_closed_pull_request_keeps_the_existing_paths() -> None:
    s = conflict_stop_after_review()
    merged = after_person(s, store_with(state="closed", merged=True))
    assert (merged.row, merged.reason, merged.prompt) == ("E19", "E19_PR_MERGED", None)  # nothing to fix, nothing to review
    closed = after_person(s, store_with(state="closed", merged=False))
    assert (closed.row, closed.reason, closed.prompt[0]) == ("E19", "E19_TO_IMPLEMENTING", "implement")  # a new pull request


@pytest.mark.rule("D-64", "D-32", "D-37", "D-45", "E19")
def test_gate_stop_comment_names_what_each_cause_gets_and_its_first_line_still_parses() -> None:
    for lang, words in (
        ("en", ("a conflict or a red CI, Pixi gets a fix with your comment", "I check the merge again", "the review runs again")),
        ("hu", ("konfliktus vagy piros CI, Pixi javítást kap a kommenteddel", "újra ellenőrzöm a merge-et", "a review fut újra")),
    ):
        text = xp.exec_program_text("E7_GATE_NEEDS_HUMAN", lang, **GATE_STOP)
        assert "{" not in text and all(w in text for w in words)
        assert "the fix, or for a Risk basis" not in text and "a javítás, a Risk basis esetén" not in text  # the old promise
        assert xp.exec_comment_code(text) == "E7_GATE_NEEDS_HUMAN"
        assert xr_mod._first_line_fields("E7_GATE_NEEDS_HUMAN", text) == {"tries": "3"}
    s = conflict_stop_after_review()
    assert xr_mod.stop_context(view(s, REAL)).fields == {"tries": "3"}


# --- BER-985 D-90: a person answers the stop of the branch update ----------------------------------------------------------

UPDATE_LIMIT_STOP = {"pr_url": PR_URL, "base": "main", "behind": "2 commits", "limit": 3}
UPDATE_REFUSED_STOP = {
    "pr_url": PR_URL, "base": "main", "behind": "2 commits", "owner": "mimukodik", "repo": "mi-bolt", "number": 431,
    "answer": "HTTP 403: Resource not accessible",
}


def update_stopped(stop: str, params: dict, *, marks: int = 0):
    """The approval of ``HEAD`` and the stop of the branch update (after ``marks`` updates); a person answered it."""
    steps = (impl_step(), review_step(APPROVE))
    t = removal_time(answered(*steps)) - 5
    made = tuple(
        pcomment(f"u{k}", t - 0.1 * (marks - k), "E7_BRANCH_UPDATED", pr_url=PR_URL, from_sha=f"{k + 1}" * 40, base="main",
                 count=k + 1, limit=3, behind="2 commits")
        for k in range(marks)
    )
    s = answered(*steps, stop=stop, stop_params=params, after=made)
    return dataclasses.replace(s, comments=tuple(sorted(s.comments, key=lambda c: c.created_at)))  # the updates come before the stop, in the order of the thread


def behind_by(n: int):
    store = happy_store()
    store.behind[("mi-bolt", HEAD)] = n
    return store


@pytest.mark.rule("D-90", "E7", "E19")
def test_an_answer_to_the_update_limit_reads_the_merge_conditions_again() -> None:
    # the limit stopped after three updates; the person answered: the count starts again, so the branch is updated once more
    s = update_stopped("E7_UPDATE_LIMIT", UPDATE_LIMIT_STOP, marks=3)
    assert xr_mod.stop_context(view(s, REAL)).code == "E7_UPDATE_LIMIT"
    d = after_person(s, behind_by(1))
    assert (d.row, d.reason, d.update, d.merge) == ("E7", "E7_UPDATE_BRANCH", ("mi-bolt", 431, HEAD), None)
    assert d.comment[0] == "E7_BRANCH_UPDATED" and d.comment[1]["count"] == 1  # counted from the answer, not from the old three
    # the person took pixi-needs-human off and the issue has no flow label: the review label goes back on for the update
    assert (d.add, d.remove, d.prompt) == (frozenset({CR}), frozenset(), None)
    # not behind any more (somebody updated it): the merge
    assert after_person(s, happy_store()).reason == "E7_MERGE"


@pytest.mark.rule("D-90", "E25", "E19")
def test_an_answer_to_a_refused_update_asks_for_the_update_again() -> None:
    s = update_stopped("E25_GITHUB_UPDATE_REFUSED", UPDATE_REFUSED_STOP)
    assert xr_mod.stop_context(view(s, REAL)).code == "E25_GITHUB_UPDATE_REFUSED"
    d = after_person(s, behind_by(2))
    assert (d.row, d.reason, d.update) == ("E7", "E7_UPDATE_BRANCH", ("mi-bolt", 431, HEAD))
    assert d.add == frozenset({CR}) and d.comment[1]["count"] == 1
    assert d.refused is not None and d.refused.reason == "E25_GITHUB_UPDATE_REFUSED"  # refused again: the stop again


@pytest.mark.rule("D-90", "E7", "E19")
def test_a_continuation_that_gets_a_new_review_takes_the_working_label_too() -> None:
    # E7_UPDATE_REVIEW and E7_UPDATE_BRANCH carry no labels in the step in progress; after a stop the label is not on the issue
    s = update_stopped("E7_UPDATE_LIMIT", UPDATE_LIMIT_STOP)
    v = view(s, REAL)
    review = ExecDecision(row="E7", reason="E7_UPDATE_REVIEW", prompt=("pr_review", ctx_for("pr_review", round=2)))
    d = xr_mod._adopt(review, CR, frozenset({NH}), None, 0, "E19", v)
    assert (d.reason, d.add, d.remove) == ("E7_UPDATE_REVIEW", frozenset({CR}), frozenset({NH}))
    other = ExecDecision(row="E7", reason="E7_MERGE")
    assert xr_mod._adopt(other, CR, frozenset(), None, 0, "E19", v).add == frozenset()  # a decision with no labels stays so
