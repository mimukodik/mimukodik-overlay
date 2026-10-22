"""Transition rows 1-14 and main-page case 13, against the pure ``decide_*`` functions."""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    EXEC_FLOW_IDS,
    XLABEL_ID,
    ALL_SECTIONS,
    FORMER_KEY_OWNER_ID,
    LABELS,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PROGRAM_ID,
    RUN_LIMIT_BODY,
    STATE_ID_BY_TYPE,
    TEAM,
    TEAM_BUG_LABEL_ID,
    TEAM_FEATURE_LABEL_ID,
    TEAM_IMPROVEMENT_LABEL_ID,
    WORKSPACE_BUG_LABEL_ID,
    FakeTransport,
    at,
    comment,
    heads,
    hist,
    j_dup,
    j_human,
    j_type,
    j_verdict,
    load_fixture,
    make_cfg,
    prompt_comment,
    reply_block,
    session,
    snap,
    templates,
)

import mi_issue_forge.logic as logic
import mi_issue_forge.prompts as prompts
from mi_issue_forge.clients import LinearClient
from mi_issue_forge.logic import MISSING, Decision, DupTarget

CFG = make_cfg()
EL, PR, NH, AW, SKIP = (
    LABELS.elaborating,
    LABELS.plan_review,
    LABELS.needs_human,
    LABELS.awaiting,
    LABELS.skip,
)
BUG, FEATURE = LABELS.types["Bug"], LABELS.types["Feature"]
ELAB_DONE = session("complete", body=j_type("Bug", "done"))


_DEFAULT = object()


def decide(s, cfg=CFG, dup=MISSING, now=None, tpl=_DEFAULT, labels=LABELS, quiet_now=None):
    """``quiet_now`` is the clock of the quiet time; None leaves the quiet-time wait out."""
    prompts = logic.prompts_of(s, heads(), cfg, now)
    return logic.decide_in_progress(
        s, labels, TEAM, prompts, cfg, dup, templates() if tpl is _DEFAULT else tpl, quiet_now
    )


def decide_new(s, running=0, cfg=CFG, now=None, quiet_now=None):
    prompts = logic.prompts_of(s, heads(), cfg, now)
    return logic.decide_new(s, LABELS, cfg, running, prompts, quiet_now)


def program_label(label_id: str, when: float):
    return hist(when, PROGRAM_ID, add=[label_id])


def elab(cid: str, when: float, sess):
    return prompt_comment(cid, "elaborate", when, sess)


def review(cid: str, when: float, sess, type_: str = "Bug"):
    return prompt_comment(cid, "review", when, sess, type_)


def replied(body: str):
    return session("complete", body=body)


def elaborated(label_ids, body: str, extra_history=()):
    """Triage issue labelled pixi-elaborating whose latest prompt got ``body`` as reply."""
    return snap(
        label_ids,
        history=[program_label(EL, 0), *extra_history],
        comments=[elab("p1", 1, replied(body))],
    )


def in_review(body: str, type_label: str = BUG, extra_history=(), extra_comments=(), extra_labels=()):
    return snap(
        [PR, type_label, *extra_labels],
        history=[program_label(EL, 0), program_label(PR, 5), *extra_history],
        comments=[
            elab("p1", 1, replied(j_type("Bug"))),
            review("p2", 6, replied(body)),
            *extra_comments,
        ],
    )


def with_cfg(**overrides):
    return dataclasses.replace(CFG, **overrides)


# --- row 1 ------------------------------------------------------------------------------


@pytest.mark.rule("S1-1")
def test_row01_starts() -> None:
    assert decide_new(snap()) == Decision(
        row="1", reason="R1_START", add=frozenset({EL}), post_prompt=("elaborate", None)
    )


@pytest.mark.rule("S1-1")
@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"labels_": [SKIP]}, "R1_SKIP"),
        ({"creator": PIXI_ID}, "R1_PIXI_CREATOR"),
        ({"delegate": PIXI_ID}, "R1_PIXI_DELEGATE"),
        ({"state": "backlog"}, "R1_NOT_TRIAGE"),
        ({"labels_": [NH]}, "R1_HAS_FLOW_LABEL"),
    ],
)
def test_row01_negatives(kwargs, reason) -> None:
    d = decide_new(snap(**kwargs))
    assert (d.row, d.reason, d.post_prompt) == ("noop", reason, None)


@pytest.mark.rule("S1-1")
def test_row01_a_delegate_that_is_not_pixi_does_not_block() -> None:
    assert decide_new(snap(delegate=OTHER_HUMAN_ID)).row == "1"


@pytest.mark.rule("S1-1")
def test_row01_limit_reached() -> None:
    assert decide_new(snap(), running=CFG.max_running).reason == "R1_LIMIT"
    assert decide_new(snap(), running=CFG.max_running - 1).row == "1"


@pytest.mark.rule("S1-1")
def test_row01_unfinished_any_session_depends_on_the_blocking_sessions_setting() -> None:
    other = comment("c9", at(0), OTHER_HUMAN_ID, "ask pixi", sess=session("active", sid="s9"))
    s = snap(comments=[other])
    assert decide_new(s, cfg=with_cfg(row1_blocking_sessions="any")).reason == "R1_UNFINISHED_SESSION"
    assert decide_new(s, cfg=with_cfg(row1_blocking_sessions="program")).row == "1"
    finished = snap(comments=[comment("c9", at(0), OTHER_HUMAN_ID, "x", sess=session("complete"))])
    assert decide_new(finished, cfg=with_cfg(row1_blocking_sessions="any")).row == "1"


@pytest.mark.rule("S1-1")
@pytest.mark.parametrize("mode", ["any", "program"])
def test_row01_an_unfinished_program_prompt_blocks_in_both_modes(mode) -> None:
    cfg = with_cfg(row1_blocking_sessions=mode)
    for sess in (session("pending"), session("active"), session("stale"), None):
        d = decide_new(snap(comments=[elab("p1", 1, sess)]), cfg=cfg)
        assert d.reason == "R1_UNFINISHED_PROMPT"


# --- row 2 ------------------------------------------------------------------------------


def dup_snap():
    return elaborated([EL], j_dup("BER-5"))


def target(**kwargs):
    base = dict(id="issue-BER-5", identifier="BER-5", created_at=at(-7200), state_type="backlog")
    return DupTarget(**{**base, **kwargs})


@pytest.mark.rule("S1-2")
def test_row02_duplicate_valid() -> None:
    s = dup_snap()
    prompts = logic.prompts_of(s, heads(), CFG)
    assert logic.needs_duplicate_lookup(s, LABELS, TEAM, prompts, CFG) == "BER-5"
    assert decide(s, dup=target()) == Decision(
        row="2",
        reason="R2_DUPLICATE",
        add=frozenset({NH}),
        remove=frozenset({EL}),
        set_state_id=TEAM.duplicate_id,
        relation_to="issue-BER-5",
    )


@pytest.mark.rule("S1-2")
@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(target(created_at=at(-60)), id="newer"),
        pytest.param(target(state_type="completed"), id="done"),
        pytest.param(target(state_type="canceled"), id="canceled"),
        pytest.param(target(state_type="duplicate"), id="duplicate_type"),
        pytest.param(target(id="id-BER-1"), id="self"),
        pytest.param(None, id="missing"),
    ],
)
def test_row02_invalid_target_goes_to_needs_human(bad) -> None:
    d = decide(dup_snap(), dup=bad)
    assert (d.row, d.reason, d.program_comment) == ("11", "R11_BAD_DUPLICATE", "R11_BAD_DUPLICATE")
    assert d.comment_params == {"target": "BER-5"}
    assert (d.add, d.remove, d.set_state_id, d.relation_to) == (
        frozenset({NH}),
        frozenset({EL}),
        None,
        None,
    )


@pytest.mark.rule("S1-2")
def test_row02_always_sets_the_duplicate_relation() -> None:
    # Seen on live Linear: the relation moves the issue to Duplicate; the state alone is rejected.
    assert decide(dup_snap(), dup=target()).relation_to == "issue-BER-5"


@pytest.mark.rule("S1-2")
def test_row02_needs_no_lookup_for_other_replies() -> None:
    s = elaborated([EL], j_type("Bug"))
    prompts = logic.prompts_of(s, heads(), CFG)
    assert logic.needs_duplicate_lookup(s, LABELS, TEAM, prompts, CFG) is None


# --- rows 3-4 ---------------------------------------------------------------------------


@pytest.mark.rule("S1-3")
def test_row03_type_sets_plan_review_and_swaps_the_conflicting_type_labels() -> None:
    s = elaborated([EL, TEAM_BUG_LABEL_ID, LABELS.types["Improvement"]], j_type("Feature", "x"))
    assert decide(s) == Decision(
        row="3",
        reason="R3_TYPE",
        add=frozenset({PR, FEATURE}),
        # the pixi-improvement label and the team's own Bug label, in one update
        remove=frozenset({EL, LABELS.types["Improvement"], TEAM_BUG_LABEL_ID}),
    )


@pytest.mark.rule("S1-3")
def test_row03_removes_a_team_type_label_that_differs() -> None:
    d = decide(elaborated([EL, TEAM_BUG_LABEL_ID], j_type("Feature", "x")))
    assert d.remove == frozenset({EL, TEAM_BUG_LABEL_ID})
    assert d.add == frozenset({PR, FEATURE})


@pytest.mark.rule("S1-3")
def test_row03_removes_a_workspace_and_a_team_label_of_the_same_name() -> None:
    d = decide(elaborated([EL, TEAM_BUG_LABEL_ID, WORKSPACE_BUG_LABEL_ID], j_type("Improvement")))
    assert d.remove == frozenset({EL, TEAM_BUG_LABEL_ID, WORKSPACE_BUG_LABEL_ID})


@pytest.mark.rule("S1-3")
def test_row03_keeps_the_team_label_that_matches_the_type() -> None:
    d = decide(elaborated([EL, TEAM_FEATURE_LABEL_ID], j_type("Feature", "x")))
    assert d.remove == frozenset({EL})
    assert d.add == frozenset({PR, FEATURE})  # the program never adds a team label


@pytest.mark.rule("S1-3")
def test_row03_research_removes_all_three_team_type_labels() -> None:
    team = [TEAM_BUG_LABEL_ID, TEAM_FEATURE_LABEL_ID, TEAM_IMPROVEMENT_LABEL_ID]
    d = decide(elaborated([EL, *team], j_type("Research", "x")))
    assert d.remove == frozenset({EL, *team})
    assert d.add == frozenset({PR, LABELS.types["Research"]})
    d = decide(elaborated([EL, TEAM_BUG_LABEL_ID, TEAM_IMPROVEMENT_LABEL_ID], j_type("Research")))
    assert d.remove == frozenset({EL, TEAM_BUG_LABEL_ID, TEAM_IMPROVEMENT_LABEL_ID})


@pytest.mark.rule("S1-3")
def test_row03_without_a_team_type_label_removes_nothing_extra() -> None:
    d = decide(elaborated([EL], j_type("Bug")))
    assert d.remove == frozenset({EL})


@pytest.mark.rule("S1-3")
def test_only_row_3_touches_the_team_type_labels() -> None:
    # Later rows (here row 5, the review prompt) never remove a team label, nor does row 6.
    s = snap(
        [PR, BUG, TEAM_FEATURE_LABEL_ID],
        history=[program_label(PR, 10)],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    d = decide(s)
    assert d.post_prompt == ("review", "Bug") and d.remove == frozenset()


@pytest.mark.rule("S1-3", "S1-13")
def test_removing_a_team_type_label_is_not_a_human_takeover() -> None:
    # takeover_after watches the flow and skip labels and the status only.
    s = snap(
        [EL],
        history=[
            program_label(EL, 0),
            hist(20, OTHER_HUMAN_ID, remove=[TEAM_BUG_LABEL_ID]),
            hist(21, OTHER_HUMAN_ID, add=[TEAM_FEATURE_LABEL_ID]),
        ],
    )
    assert logic.takeover_after(s, at(10), LABELS, CFG) is False


@pytest.mark.rule("S1-3")
@pytest.mark.parametrize("name", ["Bug", "Feature", "Improvement", "Research"])
def test_row03_every_type_maps_to_its_label(name) -> None:
    d = decide(elaborated([EL], j_type(name)))
    assert d.row == "3" and LABELS.types[name] in d.add


@pytest.mark.rule("S1-4")
def test_row04_needs_human() -> None:
    d = decide(elaborated([EL], j_human("the goal is unclear")))
    assert d == Decision(row="4", reason="R4_NEEDS_HUMAN", add=frozenset({NH}), remove=frozenset({EL}))


# --- row 5 ------------------------------------------------------------------------------


@pytest.mark.rule("S1-5")
def test_row05_no_prompt_at_all_posts_the_elaborate_prompt() -> None:
    s = snap([EL], history=[program_label(EL, 0)])
    assert decide(s) == Decision(
        row="5", reason="R5_NO_PROMPT_SINCE_LABEL", post_prompt=("elaborate", None)
    )


@pytest.mark.rule("S1-5")
def test_row05_no_prompt_since_label_after_the_post_failed() -> None:
    s = snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 10)],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    d = decide(s)
    assert (d.row, d.reason, d.post_prompt) == ("5", "R5_NO_PROMPT_SINCE_LABEL", ("review", "Bug"))
    assert d.add == d.remove == frozenset()


@pytest.mark.rule("S1-5")
def test_row05_review_after_program_set_plan_review() -> None:
    # The chained case: row 3 wrote plan-review and the type label, the review prompt follows.
    s = snap(
        [PR, FEATURE],
        history=[hist(10, PROGRAM_ID, add=[PR, FEATURE], remove=[EL])],
        comments=[elab("p1", 1, replied(j_type("Feature")))],
    )
    assert decide(s).post_prompt == ("review", "Feature")


@pytest.mark.rule("S1-5")
def test_row05_human_set_label_after_finished_prompt() -> None:
    # Row 13 followed by row 5: the label was set after the prompt, so a prompt for it follows.
    s = snap(
        [PR, BUG],
        history=[program_label(EL, 0), hist(20, OTHER_HUMAN_ID, add=[PR], remove=[EL])],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    d = decide(s)
    assert (d.row, d.post_prompt) == ("5", ("review", "Bug"))


@pytest.mark.rule("S1-5", "S1-6")
@pytest.mark.parametrize("types", [[], [BUG, FEATURE]])
def test_row05_type_label_count_0_and_2_gives_needs_human_comment(types) -> None:
    s = snap(
        [PR, *types],
        history=[program_label(EL, 0), program_label(PR, 10)],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    assert decide(s) == Decision(
        row="5",
        reason="R_TYPE_LABEL",
        add=frozenset({NH}),
        remove=frozenset({PR}),
        program_comment="R_TYPE_LABEL",
        comment_params={"n": str(len(types))},
    )


@pytest.mark.rule("S1-5", "S1-6")
def test_row05_team_labels_do_not_count_as_type_labels() -> None:
    s = snap(
        [PR, BUG, TEAM_BUG_LABEL_ID],
        history=[program_label(PR, 10)],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    assert decide(s).post_prompt == ("review", "Bug")


@pytest.mark.rule("S1-5")
def test_row05_waits_when_latest_unfinished_even_if_label_changed() -> None:
    s = snap(
        [PR, BUG],
        history=[program_label(EL, 0), hist(20, OTHER_HUMAN_ID, add=[PR], remove=[EL])],
        comments=[elab("p1", 1, session("active"))],
    )
    assert decide(s) == Decision(row="wait", reason="C2_UNFINISHED")


@pytest.mark.no_rule("waiting for a running session is no transition (no row)")
def test_wait_has_no_timeout_for_a_session_and_an_unknown_status_waits() -> None:
    for sess in (session("pending"), session("stale"), None, session("somethingnew")):
        s = snap([EL], history=[program_label(EL, 0)], comments=[elab("p1", 1, sess)])
        assert decide(s).row == "wait"


# --- rows 6-9 ---------------------------------------------------------------------------


@pytest.mark.rule("S1-6")
def test_row06_ready() -> None:
    d = decide(in_review(j_verdict("Ready")))
    assert d == Decision(row="6", reason="R6_READY", add=frozenset({AW}), remove=frozenset({PR}))


@pytest.mark.rule("S1-7")
def test_row07_fixed_rounds_below_5() -> None:
    d = decide(in_review(j_verdict("Fixed")))
    assert (d.row, d.reason, d.post_prompt) == ("7", "R7_FIXED", ("review", "Bug"))
    assert d.add == d.remove == frozenset()
    four = in_review(
        j_verdict("Fixed"),
        extra_comments=[review(f"r{i}", 10 + 2 * i, replied(j_verdict("Fixed"))) for i in range(3)],
    )
    # The newest round is the 4th: still row 7.
    assert decide(four).row == "7"


def five_reviews(newest_body: str, extra_history=()):
    comments = [elab("p1", 1, replied(j_type("Bug")))]
    comments += [review(f"r{i}", 6 + 2 * i, replied(j_verdict("Fixed"))) for i in range(4)]
    comments.append(review("r4", 6 + 2 * 4, replied(newest_body)))
    return snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 5), *extra_history],
        comments=comments,
    )


@pytest.mark.rule("S1-8")
def test_row08_fifth_fixed() -> None:
    d = decide(five_reviews(j_verdict("Fixed")))
    assert d == Decision(
        row="8",
        reason="R8_ROUNDS",
        add=frozenset({NH}),
        remove=frozenset({PR}),
        program_comment="R8_ROUNDS",
        comment_params={"rounds": "5"},
    )


@pytest.mark.rule("S1-6", "S1-8")
def test_row08_the_fifth_round_may_still_be_ready() -> None:
    assert decide(five_reviews(j_verdict("Ready"))).row == "6"


@pytest.mark.rule("S1-8")
def test_row08_rounds_reset_after_new_elaborating_add() -> None:
    s = snap(
        [PR, BUG],
        history=[
            program_label(EL, 0),
            program_label(PR, 1),
            hist(7, OTHER_HUMAN_ID, add=[EL], remove=[PR]),
            program_label(PR, 8),
        ],
        comments=[
            elab("p1", 0.5, replied(j_type("Bug"))),
            review("r0", 2, replied(j_verdict("Fixed"))),
            review("r1", 3, replied(j_verdict("Fixed"))),
            review("r2", 4, replied(j_verdict("Fixed"))),
            review("r3", 9, replied(j_verdict("Fixed"))),
            review("r4", 11, replied(j_verdict("Fixed"))),
        ],
    )
    # Five review prompts exist, only two are newer than the last pixi-elaborating add.
    assert decide(s).row == "7"


@pytest.mark.rule("S1-8")
def test_row08_stopped_review_not_counted() -> None:
    stopped = session("complete", "response", "Stopped on request.")
    prompts = [
        logic.Prompt(review("a", 2, stopped), "review"),
        logic.Prompt(review("b", 4, session("error", "error", "boom")), "review"),
        logic.Prompt(review("c", 6, replied(j_verdict("Fixed"))), "review"),
    ]
    assert logic.review_rounds(prompts, None) == 1
    assert logic.review_rounds(prompts, at(5)) == 1
    assert logic.review_rounds(prompts, at(6)) == 0


@pytest.mark.rule("S1-9")
def test_row09_verdict_needs_human() -> None:
    d = decide(in_review(j_verdict("Needs human")))
    assert d == Decision(row="9", reason="R9_NEEDS_HUMAN", add=frozenset({NH}), remove=frozenset({PR}))


# --- row 10 -----------------------------------------------------------------------------


def errored(cid: str, when: float, kind: str = "elaborate", body: str = "something broke"):
    sess = session("error", "error", body)
    return elab(cid, when, sess) if kind == "elaborate" else review(cid, when, sess)


@pytest.mark.rule("S1-10")
def test_row10_first_and_second_error_repost_same_kind() -> None:
    first = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1)])
    second = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1), errored("p2", 2)])
    for s in (first, second):
        d = decide(s)
        assert (d.row, d.reason, d.post_prompt) == ("10", "R10_RETRY", ("elaborate", None))
        assert d.add == d.remove == frozenset() and d.program_comment is None
    review_error = snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 5)],
        comments=[elab("p1", 1, replied(j_type("Bug"))), errored("p2", 6, "review")],
    )
    assert decide(review_error).post_prompt == ("review", "Bug")


@pytest.mark.rule("S1-10")
def test_row10_error_streak_reset_by_other_kind_and_by_ok() -> None:
    by_other = snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 5)],
        comments=[errored("p1", 1), errored("p2", 2), review("p3", 6, replied(j_verdict("Fixed"))), errored("p4", 8, "review")],
    )
    assert decide(by_other).row == "10"
    by_ok = snap(
        [EL],
        history=[program_label(EL, 0)],
        comments=[
            errored("p1", 1),
            errored("p2", 2),
            elab("p3", 3, replied(j_type("Bug"))),
            errored("p4", 4),
        ],
    )
    prompts = logic.prompts_of(by_ok, heads(), CFG)
    assert logic.step_errors(prompts, prompts[-1]) == 1
    assert decide(by_ok).row == "10"
    # The other-kind floor alone: elaborate error x2, review ok, then an elaborate error.
    by_floor = snap(
        [EL],
        history=[program_label(EL, 0)],
        comments=[
            errored("p1", 1),
            errored("p2", 2),
            review("p3", 3, replied(j_verdict("Fixed"))),
            errored("p4", 4),
        ],
    )
    prompts = logic.prompts_of(by_floor, heads(), CFG)
    assert [q.kind for q in prompts] == ["elaborate", "elaborate", "review", "elaborate"]
    assert logic.step_errors(prompts, prompts[-1]) == 1


# --- no agent session: a technical error after 15 minutes ---------------------------------

NO_SESSION_AFTER = 900  # NO_SESSION_ERROR_AFTER_SECONDS


def lonely(cid: str, when: float, kind: str = "elaborate"):
    """A prompt comment on which Linearbot never opened a session."""
    return elab(cid, when, None) if kind == "elaborate" else review(cid, when, None)


@pytest.mark.rule("S1-10")
def test_no_session_constant_is_fifteen_minutes() -> None:
    assert CFG.no_session_error_after_seconds == NO_SESSION_AFTER


@pytest.mark.rule("S1-10")
def test_no_session_at_14_minutes_still_waits() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[lonely("p1", 1)])
    now = at(1 + NO_SESSION_AFTER - 60)
    assert decide(s, now=now) == Decision(row="wait", reason="C2_UNFINISHED")
    assert logic.session_state(logic.prompts_of(s, heads(), CFG, now)[0].session) == "unfinished"


@pytest.mark.rule("S1-10")
def test_no_session_at_15_minutes_reposts_row10() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[lonely("p1", 1)])
    d = decide(s, now=at(1 + NO_SESSION_AFTER))  # exactly 900 s counts
    assert (d.row, d.reason, d.post_prompt) == ("10", "R10_RETRY", ("elaborate", None))
    assert d.add == d.remove == frozenset() and d.program_comment is None
    review_s = snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 5)],
        comments=[elab("p1", 1, replied(j_type("Bug"))), lonely("p2", 6, "review")],
    )
    d = decide(review_s, now=at(6 + NO_SESSION_AFTER + 1))
    assert (d.row, d.reason, d.post_prompt) == ("10", "R10_RETRY", ("review", "Bug"))


@pytest.mark.rule("S1-10", "S1-11")
def test_no_session_error_counts_in_step_errors() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1), lonely("p2", 2)])
    prompts = logic.prompts_of(s, heads(), CFG, at(2 + NO_SESSION_AFTER))
    assert logic.session_state(prompts[-1].session) == "error"
    assert logic.step_errors(prompts, prompts[-1]) == 2
    young = logic.prompts_of(s, heads(), CFG, at(2 + NO_SESSION_AFTER - 1))
    assert logic.session_state(young[-1].session) == "unfinished"  # a younger one is not an error yet


@pytest.mark.rule("S1-10", "S1-11")
def test_third_no_session_error_goes_to_row11() -> None:
    now = at(3 + NO_SESSION_AFTER)
    all_lonely = snap(
        [EL], history=[program_label(EL, 0)], comments=[lonely("p1", 1), lonely("p2", 2), lonely("p3", 3)]
    )
    assert decide(all_lonely, now=now) == row11("R11_THIRD_ERROR", runs="3")
    mixed = snap(
        [EL], history=[program_label(EL, 0)], comments=[errored("p1", 1), errored("p2", 2), lonely("p3", 3)]
    )
    assert decide(mixed, now=now) == row11("R11_THIRD_ERROR", runs="3")
    second = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1), lonely("p2", 2)])
    assert decide(second, now=at(2 + NO_SESSION_AFTER)).reason == "R10_RETRY"


@pytest.mark.rule("S1-10")
def test_a_session_that_appears_later_behaves_as_before() -> None:
    late = at(1 + 10 * NO_SESSION_AFTER)  # far past the limit, but the session exists
    for status, expected in (("active", "wait"), ("pending", "wait"), ("stale", "wait")):
        s = snap([EL], history=[program_label(EL, 0)], comments=[elab("p1", 1, session(status))])
        assert decide(s, now=late).row == expected
    assert decide(elaborated([EL], j_type("Bug")), now=late) == decide(elaborated([EL], j_type("Bug")))
    erroring = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1)])
    assert decide(erroring, now=late) == decide(erroring)


@pytest.mark.rule("S1-10", "S1-11")
def test_no_session_error_is_not_a_run_limit() -> None:
    assert not logic.is_run_limit(logic.NO_SESSION_ERROR)
    s = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1, body=RUN_LIMIT_BODY)])
    assert decide(s, now=at(1 + 100 * NO_SESSION_AFTER)) == row11("R11_RUN_LIMIT")
    # A real run-limit error is detected through the terminal activity, unaffected by an older gap.
    lim = snap(
        [EL],
        history=[program_label(EL, 0)],
        comments=[lonely("p1", 1), errored("p2", 2, body=RUN_LIMIT_BODY)],
    )
    assert decide(lim, now=at(2 + NO_SESSION_AFTER)) == row11("R11_RUN_LIMIT")


@pytest.mark.rule("S1-1")
def test_row01_unlabelled_prompt_without_session_blocks_only_while_young() -> None:
    s = snap(comments=[lonely("p1", 1)])
    assert decide_new(s, now=at(1 + NO_SESSION_AFTER - 1)).reason == "R1_UNFINISHED_PROMPT"
    assert decide_new(s, now=at(1 + NO_SESSION_AFTER)).row == "1"


@pytest.mark.rule("S1-1")
def test_running_count_does_not_count_an_expired_prompt() -> None:
    s = snap([], comments=[lonely("p1", 1)])
    young = [(s, logic.prompts_of(s, heads(), CFG, at(60)))]
    old = [(s, logic.prompts_of(s, heads(), CFG, at(1 + NO_SESSION_AFTER)))]
    assert logic.running_count(young, LABELS) == 1
    assert logic.running_count(old, LABELS) == 0


# --- row 11 -----------------------------------------------------------------------------


def row11(reason, current=EL, **params):
    return Decision(
        row="11",
        reason=reason,
        add=frozenset({NH}),
        remove=frozenset({current}),
        program_comment=reason,
        comment_params=params,
    )


@pytest.mark.rule("S1-11")
def test_row11_third_error() -> None:
    s = snap(
        [EL],
        history=[program_label(EL, 0)],
        comments=[errored("p1", 1), errored("p2", 2), errored("p3", 3)],
    )
    assert decide(s) == row11("R11_THIRD_ERROR", runs="3")


@pytest.mark.rule("S1-11")
def test_row11_run_limit_first_error() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[errored("p1", 1, body=RUN_LIMIT_BODY)])
    assert decide(s) == row11("R11_RUN_LIMIT")
    synthetic = load_fixture("synthetic_error_run_limit.json")
    assert logic.is_run_limit(session("error", "error", synthetic["body"]))


@pytest.mark.rule("S1-11")
def test_row11_unreadable() -> None:
    assert decide(elaborated([EL], "I did the work.")) == row11("R11_UNREADABLE")
    assert decide(elaborated([EL], reply_block({"Type": "Bug", "Summary": "s", "Assumptions": 0, "Open questions": 0, "Duplicate of": "BER-5"}))) == row11("R11_UNREADABLE")


@pytest.mark.rule("S1-11")
def test_row11_complete_without_terminal_response() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[elab("p1", 1, session("complete"))])
    assert decide(s) == row11("R11_UNREADABLE")


@pytest.mark.rule("S1-11")
def test_row11_wrong_step_elaborate() -> None:
    d = decide(elaborated([EL], j_verdict("Ready")))
    assert d == row11("R11_WRONG_STEP", expected="Type, Duplicate of or Needs human")


@pytest.mark.rule("S1-11")
def test_row11_wrong_step_review() -> None:
    assert decide(in_review(j_type("Bug"))) == row11("R11_WRONG_STEP", current=PR, expected="Verdict")


@pytest.mark.rule("S1-11")
def test_row11_question_awaiting_input() -> None:
    s = snap([EL], history=[program_label(EL, 0)], comments=[elab("p1", 1, session("awaitingInput"))])
    assert decide(s) == row11("R11_QUESTION")


@pytest.mark.rule("S1-11")
def test_row11_pixi_label_change() -> None:
    s = elaborated([EL, BUG], j_type("Bug"), extra_history=[hist(5, PIXI_ID, add=[BUG])])
    assert decide(s) == row11("R11_PIXI_MOVED")


@pytest.mark.rule("S1-11")
def test_row11_pixi_state_change() -> None:
    s = elaborated([EL], j_type("Bug"), extra_history=[hist(5, PIXI_ID, to_state="started")])
    assert decide(s) == row11("R11_PIXI_MOVED")


@pytest.mark.rule("S1-11")
def test_row11_pixi_set_label_after_prompt_C3() -> None:
    # A label that Pixi set must not be taken for a label to answer with a prompt.
    s = snap(
        [PR, BUG],
        history=[program_label(EL, 0), hist(5, PIXI_ID, add=[PR], remove=[EL])],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    assert decide(s) == row11("R11_PIXI_MOVED", current=PR)


@pytest.mark.rule("S1-5", "S1-11")
def test_row05_pixi_moved_and_person_took_over_posts_for_the_persons_label_C3() -> None:
    # A person's takeover after Pixi's move wins: row 5 for the label the person set, not row 11.
    s = snap(
        [PR, BUG],
        history=[
            program_label(EL, 0),
            hist(2, PIXI_ID, add=[FEATURE]),
            hist(3, OTHER_HUMAN_ID, add=[PR], remove=[EL]),
        ],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    d = decide(s)
    assert d.row == "5"
    assert d.reason != "R11_PIXI_MOVED"
    assert d.post_prompt == ("review", "Bug")


@pytest.mark.rule("S1-11")
def test_row11_stopped_without_takeover() -> None:
    s = snap(
        [EL],
        history=[program_label(EL, 0)],
        comments=[elab("p1", 1, session("complete", "response", "Stopped on request.\n"))],
    )
    assert decide(s) == row11("R11_STOPPED")


# --- row 12 -----------------------------------------------------------------------------


@pytest.mark.rule("S1-12")
def test_row12_skip_removes_flow_label() -> None:
    s = elaborated([EL, SKIP], j_type("Bug"))
    assert decide(s) == Decision(row="12", reason="R12_SKIP", remove=frozenset({EL}))


@pytest.mark.rule("S1-12")
def test_row12_skip_while_unfinished_still_removes() -> None:
    s = snap(
        [PR, SKIP],
        history=[program_label(PR, 0)],
        comments=[review("p1", 1, session("active"))],
    )
    assert decide(s) == Decision(row="12", reason="R12_SKIP", remove=frozenset({PR}))


@pytest.mark.rule("S1-12")
def test_row12_skip_also_with_gate_labels_changes_nothing() -> None:
    assert decide(snap([NH, SKIP])).row == "case13"


# --- row 13 -----------------------------------------------------------------------------


@pytest.mark.rule("S1-13")
def test_row13_human_flow_change_not_evaluated() -> None:
    # The reply says Ready, but a person moved the issue to needs-human after the prompt.
    s = snap(
        [NH, BUG],
        history=[
            program_label(EL, 0),
            program_label(PR, 5),
            hist(20, OTHER_HUMAN_ID, add=[NH], remove=[PR]),
        ],
        comments=[
            elab("p1", 1, replied(j_type("Bug"))),
            review("p2", 6, replied(j_verdict("Ready"))),
        ],
    )
    assert decide(s) == Decision(row="case13", reason="case13_gate")


def takeover_snap():
    return snap(
        [EL],
        history=[
            program_label(EL, 0),
            hist(5, OTHER_HUMAN_ID, to_state="unstarted"),
            hist(6, OTHER_HUMAN_ID, to_state="triage"),
        ],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )


@pytest.mark.rule("S1-5", "S1-13")
def test_row13_takeover_same_label_repost() -> None:
    d = decide(takeover_snap())
    assert (d.row, d.reason, d.post_prompt) == ("5r", "R5R_TAKEOVER_REPOST", ("elaborate", None))


@pytest.mark.rule("S1-13")
def test_row13_takeover_same_label_needs_human() -> None:
    d = decide(takeover_snap(), cfg=with_cfg(takeover_same_label="needs_human"))
    assert d == row11("R11_TAKEOVER")


@pytest.mark.rule("S1-5", "S1-13")
def test_row13_a_human_removing_and_readding_the_label_after_the_prompt_is_row_5() -> None:
    s = snap(
        [EL],
        history=[program_label(EL, 0), hist(5, OTHER_HUMAN_ID, remove=[EL]), hist(6, OTHER_HUMAN_ID, add=[EL])],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    assert decide(s).row == "5"


@pytest.mark.rule("S1-13")
def test_row13_former_key_owner_change_is_a_plain_human_change() -> None:
    # The personal key is gone, so c04af407-... is an ordinary person.
    assert logic.classify_actor(FORMER_KEY_OWNER_ID, None, CFG) == "human"
    description_side_effects = elaborated([EL, BUG], j_type("Bug"), extra_history=[hist(5, FORMER_KEY_OWNER_ID, add=[BUG])])
    assert decide(description_side_effects).row == "3"  # a type label is not a watched label
    moved = elaborated([EL], j_type("Bug"), extra_history=[hist(5, FORMER_KEY_OWNER_ID, to_state="started")])
    assert decide(moved).row == "5r"  # a status change is a takeover


@pytest.mark.rule("S1-13")
def test_actor_classification() -> None:
    assert logic.classify_actor(PROGRAM_ID, None, CFG) == "program"
    assert logic.classify_actor(PIXI_ID, None, CFG) == "pixi"
    assert logic.classify_actor("bot-1", "bot-1", with_cfg(pixi_bot_actor_ids=frozenset({"bot-1"}))) == "pixi"
    assert logic.classify_actor(None, None, CFG) == "human"
    assert logic.classify_actor(OTHER_HUMAN_ID, None, CFG) == "human"


# --- row 14 -----------------------------------------------------------------------------


@pytest.mark.rule("S1-14")
@pytest.mark.parametrize("state", ["completed", "canceled"])
def test_row14_closed_removes_label(state) -> None:
    for label_id in (EL, PR):
        s = snap([label_id], state=state, history=[program_label(label_id, 0)], comments=[elab("p1", 1, session("active"))])
        assert decide(s) == Decision(row="14", reason="R14_NOT_TRIAGE", remove=frozenset({label_id}))


@pytest.mark.rule("S1-14")
def test_row14_todo_with_elaborating_removes_even_without_session() -> None:
    s = snap([EL], state="unstarted", history=[program_label(EL, 0)])
    assert decide(s) == Decision(row="14", reason="R14_NOT_TRIAGE", remove=frozenset({EL}))


# --- case 13 ------------------------------------------------------------------------------


@pytest.mark.rule("S1-14a", "S1-14b")
def test_case13_gate_needs_human_noop() -> None:
    assert decide(snap([NH])) == Decision(row="case13", reason="case13_gate")
    assert decide(snap([AW])) == Decision(row="case13", reason="case13_gate")


# DECISION (the owner, 2026-10-20): outside Triage, whatever EXECUTE_ENABLED says, stage 1 removes a left-over
# pixi-awaiting-approval (unless stage 2's E1 swaps it) and a pixi-needs-human that execution does not wait on.
LABELS_X = dataclasses.replace(LABELS, execute=XLABEL_ID["pixi-execute"], other_flow=EXEC_FLOW_IDS - {NH})
ON = make_cfg(execute_enabled=True)
OFF = make_cfg(execute_enabled=False)
AWAITING_REMOVED = Decision(row="14", reason="R14_AWAITING_OUTSIDE_TRIAGE", remove=frozenset({AW}))
NEEDS_HUMAN_REMOVED = Decision(row="14", reason="R14_NEEDS_HUMAN_OUTSIDE_TRIAGE", remove=frozenset({NH}))
OUTSIDE = Decision(row="case13", reason="case13_outside_triage")


def plain(d: Decision) -> Decision:
    """The decision without its comment: the label removal itself."""
    return dataclasses.replace(d, program_comment=None, comment_params={})


# What the removal outside Triage writes, by state type. The comment code per case; None where the removal stays
# without a comment (closed states, and a Todo issue with pixi-execute that stage 2 does not take over).
A_NO_EXECUTE = {"unstarted": "R14A_TODO_NO_EXECUTE", "started": "R14A_OTHER_NO_EXECUTE", "backlog": "R14A_OTHER_NO_EXECUTE"}
B_NO_EXECUTE = {"unstarted": "R14B_TODO", "started": "R14B_OTHER", "backlog": "R14B_OTHER"}


@pytest.mark.rule("S1-14a", "D-7", "D-61")
@pytest.mark.parametrize("state", ["unstarted", "started", "backlog", "canceled", "completed", "duplicate"])
@pytest.mark.parametrize("cfg", [OFF, ON])
def test_awaiting_approval_outside_triage_is_removed_in_any_state(state: str, cfg) -> None:
    # An open state gets a comment, a closed one does not (an earlier "no comment" rule was replaced).
    # Decided while the owner was away: only where stage 2 would take the issue (switch on); with it off, none.
    for labels in (LABELS_X, LABELS):  # also without the execute id (label missing)
        d = decide(snap([AW], state=state), cfg=cfg, labels=labels)
        assert plain(d) == AWAITING_REMOVED
        assert d.program_comment == (A_NO_EXECUTE.get(state) if cfg.execute_enabled else None)


@pytest.mark.rule("S1-14a", "D-2", "D-7", "D-61")
def test_awaiting_approval_stage_2_e1_swaps_the_label_in_one_write_so_stage_1_leaves_it() -> None:
    todo_x = snap([AW, XLABEL_ID["pixi-execute"]], state="unstarted")
    assert decide(todo_x, cfg=ON, labels=LABELS_X) == OUTSIDE
    # the switch off, or no longer in Todo, or outside the stage-2 allowlist: nobody swaps it, stage 1 removes it
    # a Todo issue with pixi-execute that stage 2 does not take over stays without a comment
    assert decide(todo_x, cfg=OFF, labels=LABELS_X) == AWAITING_REMOVED
    # another open state with pixi-execute on it gets the R14A_OTHER_EXECUTE comment (stage 2 on; off: no comment)
    for state in ("started", "backlog"):
        d = decide(snap([AW, XLABEL_ID["pixi-execute"]], state=state), cfg=ON, labels=LABELS_X)
        assert plain(d) == AWAITING_REMOVED and d.program_comment == "R14A_OTHER_EXECUTE"
        assert decide(snap([AW, XLABEL_ID["pixi-execute"]], state=state), cfg=OFF, labels=LABELS_X) == AWAITING_REMOVED
    listed = make_cfg(execute_enabled=True, execute_only_issue_ids=frozenset({todo_x.id}))
    elsewhere = make_cfg(execute_enabled=True, execute_only_issue_ids=frozenset({"issue-other"}))
    assert decide(todo_x, cfg=listed, labels=LABELS_X) == OUTSIDE
    assert decide(todo_x, cfg=elsewhere, labels=LABELS_X) == AWAITING_REMOVED
    # Todo without pixi-execute (manual work) is stage 1's to clean, with the R14A_TODO_NO_EXECUTE comment
    d = decide(snap([AW], state="unstarted"), cfg=ON, labels=LABELS_X)
    assert plain(d) == AWAITING_REMOVED and d.program_comment == "R14A_TODO_NO_EXECUTE"


@pytest.mark.rule("S1-14b", "D-7", "D-21", "D-61")
@pytest.mark.parametrize("state", ["unstarted", "started", "backlog", "canceled", "duplicate", "completed"])
@pytest.mark.parametrize("cfg", [OFF, ON])
def test_needs_human_outside_triage_without_pixi_execute_is_removed(state: str, cfg) -> None:
    # An open state gets the R14B comment, a closed one none.
    # Decided while the owner was away: only where stage 2 would take the issue (switch on); with it off, none.
    # Also decided then: the comment is for Pixi's question, put on by the program in Triage; origin unknown, none.
    # The owner reversed one more decision taken while the owner was away: the comment comes only for the question stops; here R11_QUESTION, with its comment.
    asked = [hist(10, PROGRAM_ID, add=[NH]), hist(20, OTHER_HUMAN_ID, to_state=state, from_state="triage")]
    question = [comment("stop", at(11), PROGRAM_ID, prompts.program_text("R11_QUESTION", "en"))]
    for labels in (LABELS_X, LABELS):  # while the label does not exist yet, no issue can carry it
        d = decide(snap([NH], state=state, history=asked, comments=question), cfg=cfg, labels=labels)
        assert plain(d) == NEEDS_HUMAN_REMOVED
        assert d.program_comment == (B_NO_EXECUTE.get(state) if cfg.execute_enabled else None)
        assert decide(snap([NH], state=state), cfg=cfg, labels=labels) == NEEDS_HUMAN_REMOVED  # no history entry: no comment


@pytest.mark.rule("S1-14b", "D-7")
@pytest.mark.parametrize("state", ["unstarted", "started", "backlog"])
def test_needs_human_an_ambiguous_pixi_execute_name_keeps_every_needs_human_outside_triage(state: str) -> None:
    # two workspace labels named pixi-execute: stage 2 stops on exec_label_mismatch, stage 1 cannot tell which
    # one the issue carries, so it strips nothing until the labels are fixed (implementer choice)
    ambiguous = dataclasses.replace(LABELS_X, execute=None, execute_ambiguous=True)
    for cfg in (OFF, ON):
        assert decide(snap([NH], state=state), cfg=cfg, labels=ambiguous) == OUTSIDE


@pytest.mark.rule("S1-14b", "D-7")
def test_needs_human_the_execute_label_is_ambiguous_only_with_two_workspace_labels() -> None:
    from mi_issue_forge.logic import LabelInfo
    from mi_issue_forge.run import execute_label_ambiguous, optional_execute_id

    cfg = make_cfg()
    one = [LabelInfo("x1", cfg.execute_label_name, False, None, None)]
    team_copy = [*one, LabelInfo("x2", cfg.execute_label_name, False, "team-1", None)]
    two = [*one, LabelInfo("x3", cfg.execute_label_name, False, None, None)]
    assert not execute_label_ambiguous([], cfg) and optional_execute_id([], cfg) is None
    assert not execute_label_ambiguous(one, cfg) and optional_execute_id(one, cfg) == "x1"
    assert not execute_label_ambiguous(team_copy, cfg) and optional_execute_id(team_copy, cfg) == "x1"
    assert execute_label_ambiguous(two, cfg) and optional_execute_id(two, cfg) is None


@pytest.mark.rule("S1-14b", "D-2", "D-7")
@pytest.mark.parametrize("state", ["unstarted", "started"])
def test_needs_human_with_pixi_execute_execution_owns_the_wait(state: str) -> None:
    held = snap([NH, XLABEL_ID["pixi-execute"]], state=state)
    for cfg in (OFF, ON):
        assert decide(held, cfg=cfg, labels=LABELS_X) == OUTSIDE  # a person removes it, execution waits


# DECISION (the owner, 2026-10-20): the pixi-needs-human that row 2 puts on when the program closes an issue as a
# duplicate stays until a person removes it; every other outside-Triage needs-human is removed as above.
DUP_KEPT = Decision(row="case13", reason="case13_duplicate_by_program")


def duplicate_closed(label_by=PROGRAM_ID, move_by=PROGRAM_ID, state="duplicate", label_at=10, move_at=11, extra=()):
    """The history of row 2: the label write, then the Duplicate move the relation makes."""
    return snap(
        [NH],
        state=state,
        history=[hist(label_at, label_by, add=[NH]), hist(move_at, move_by, to_state="duplicate", from_state="triage"), *extra],
    )


@pytest.mark.rule("S1-14b", "D-18")
@pytest.mark.parametrize("cfg", [OFF, ON])
@pytest.mark.parametrize("labels", [LABELS, LABELS_X])
def test_the_needs_human_of_a_program_duplicate_close_stays(cfg, labels) -> None:
    assert decide(duplicate_closed(), cfg=cfg, labels=labels) == DUP_KEPT
    # Linear may stamp the relation's move without an actor, or merge both changes into one entry
    assert decide(duplicate_closed(move_by=None), cfg=cfg, labels=labels) == DUP_KEPT
    merged = snap([NH], state="duplicate", history=[hist(10, PROGRAM_ID, add=[NH], to_state="duplicate", from_state="triage")])
    assert decide(merged, cfg=cfg, labels=labels) == DUP_KEPT


@pytest.mark.rule("S1-14b", "D-7", "D-18")
@pytest.mark.parametrize(
    "s",
    [
        duplicate_closed(move_by=OTHER_HUMAN_ID),  # a person moved it to Duplicate
        duplicate_closed(label_by=OTHER_HUMAN_ID),  # a person put the label on
        duplicate_closed(label_by=PIXI_ID),
        duplicate_closed(state="canceled"),  # no longer a duplicate state
        duplicate_closed(extra=[hist(20, OTHER_HUMAN_ID, remove=[NH]), hist(21, OTHER_HUMAN_ID, add=[NH])]),  # re-added by a person
        duplicate_closed(move_at=5),  # the move is older than the label write: not one row-2 close
    ],
    ids=["person-moved", "person-labelled", "pixi-labelled", "canceled", "person-readded", "move-before-label"],
)
def test_every_other_outside_triage_needs_human_is_removed(s) -> None:
    for cfg in (OFF, ON):
        assert decide(s, cfg=cfg, labels=LABELS_X) == NEEDS_HUMAN_REMOVED


@pytest.mark.rule("S1-14b", "D-18")
def test_a_duplicate_close_without_history_is_not_recognised_as_the_programs() -> None:
    assert decide(snap([NH], state="duplicate"), labels=LABELS_X) == NEEDS_HUMAN_REMOVED


@pytest.mark.rule("S1-14b", "D-18")
def test_a_later_person_move_to_duplicate_after_a_program_label_is_removed() -> None:
    # the program's stage-1 needs-human (row 4) in Triage, then a person closed the issue as a duplicate by hand
    s = snap([NH], state="duplicate", history=[hist(10, PROGRAM_ID, add=[NH]), hist(50, OTHER_HUMAN_ID, to_state="duplicate", from_state="triage")])
    assert decide(s, labels=LABELS_X) == NEEDS_HUMAN_REMOVED


@pytest.mark.rule("S1-14", "S1-14a", "S1-14b", "D-7")
def test_stage_1_leaves_triage_and_the_other_outside_cases_as_they_were() -> None:
    assert decide(snap([NH]), labels=LABELS_X) == Decision(row="case13", reason="case13_gate")
    assert decide(snap([AW]), labels=LABELS_X) == Decision(row="case13", reason="case13_gate")
    assert decide(snap([EL], state="started"), labels=LABELS_X) == Decision(row="14", reason="R14_NOT_TRIAGE", remove=frozenset({EL}))
    assert decide(snap([AW, NH], state="started"), labels=LABELS_X) == Decision(row="noop", reason="multi_flow")


@pytest.mark.rule("S1-14a", "D-2")
def test_stage2_swaps_awaiting_is_a_pure_condition() -> None:
    s = snap([AW, XLABEL_ID["pixi-execute"]], state="unstarted")
    assert logic.stage2_swaps_awaiting(s, LABELS_X, ON) and not logic.stage2_swaps_awaiting(s, LABELS_X, OFF)
    assert not logic.stage2_swaps_awaiting(s, LABELS, ON)  # no execute id known


@pytest.mark.rule("D-7", "D-61")
def test_the_only_stage_1_comment_texts_outside_triage_are_the_five_r14_ones() -> None:
    """The two silent removals have no comment text; exactly the five S1-14 comments exist."""
    keys = {k for k in prompts.TEXTS["en"] if "14" in k or "OUTSIDE" in k or "STAGE2" in k}
    assert keys == {"R14A_TODO_NO_EXECUTE", "R14A_OTHER_NO_EXECUTE", "R14A_OTHER_EXECUTE", "R14B_TODO", "R14B_OTHER"}


@pytest.mark.rule("S1-1")
def test_case13_label_removed_becomes_row1() -> None:
    # A person removed the flow label from an issue with a finished prompt: row 1 applies again.
    s = snap(
        [],
        history=[program_label(EL, 0), hist(20, OTHER_HUMAN_ID, remove=[EL])],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
    )
    assert decide_new(s).row == "1"


@pytest.mark.rule("S1-13")
def test_case13_multi_flow_noop() -> None:
    assert decide(snap([EL, PR])) == Decision(row="noop", reason="multi_flow")


# --- helpers ----------------------------------------------------------------------------


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_history_uses_updated_at_for_coalesced_entries() -> None:
    fixture = load_fixture("p6_coalesced_history.json")["history"]
    transport = FakeTransport()
    transport.script("POST", CFG.linear_api_url, (200, fixture))
    client = LinearClient(transport, CFG)
    entries, truncated = asyncio.run(client.issue_history("issue-1"))
    assert truncated is False
    by_id = {e.id[:8]: e for e in entries}
    merged = by_id["7b401c75"]
    assert merged.created_at < merged.at
    assert merged.at.isoformat() == "2026-10-18T16:15:32.018000+00:00"
    assert merged.created_at.isoformat() == "2026-10-18T16:10:29.151000+00:00"
    assert [e.id[:8] for e in entries] == ["f41e3df7", "7b401c75", "2cd1aa7f", "e9a39905"]


@pytest.mark.rule("S1-5", "S1-6")
def test_a_merged_program_entry_spanning_two_rounds_counts_as_after_the_prompt() -> None:
    # Seen in a probe: the program's entry started before the prompt (t=0) and was updated after it
    # (t=200), so its time is 200. Residual risk, accepted: the label looks set after the prompt.
    merged = hist(200, PROGRAM_ID, add=[PR], created=0)
    s = snap(
        [PR, BUG],
        history=[merged],
        comments=[elab("p1", 100, replied(j_type("Bug")))],
    )
    assert decide(s).row == "5"
    early = snap(
        [PR, BUG],
        history=[hist(50, PROGRAM_ID, add=[PR], created=0)],
        comments=[elab("p1", 100, replied(j_type("Bug"))), review("p2", 101, replied(j_verdict("Ready")))],
    )
    assert decide(early).row == "6"


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_session_state_mapping() -> None:
    sample = load_fixture("p11_sessions_sample.json")
    status = {s["status"]: logic.Session(s["id"], s["status"]) for s in sample}
    assert logic.session_state(status["complete"]) == "ok"
    assert logic.session_state(status["error"]) == "error"
    assert logic.session_state(status["awaitingInput"]) == "question"
    assert logic.session_state(status["stale"]) == "unfinished"
    assert logic.session_state(logic.Session("x", "active")) == "unfinished"
    assert logic.session_state(logic.Session("x", "pending")) == "unfinished"
    assert logic.session_state(None) == "unfinished"  # p1: agentSession null
    p1 = load_fixture("p1_app_comment_session_null.json")["data"]["comment"]
    assert p1["agentSession"] is None
    p4 = load_fixture("p4_comment_session.json")["data"]["comment"]["agentSession"]
    assert logic.session_state(logic.Session(p4["id"], p4["status"])) == "unfinished"
    assert logic.session_state(session("complete", "response", " Stopped on request.\n")) == "stopped"
    assert logic.session_state(session("complete", "error", "Stopped on request.")) == "ok"


def terminal_of(fixture_name: str, reverse: bool = False):
    fixture = load_fixture(fixture_name)
    if reverse:
        nodes = fixture["data"]["agentSession"]["activities"]["nodes"]
        fixture["data"]["agentSession"]["activities"]["nodes"] = list(reversed(nodes))
    transport = FakeTransport()
    transport.script("POST", CFG.linear_api_url, (200, fixture))
    return asyncio.run(LinearClient(transport, CFG).session_terminal("s1"))


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_terminal_activity_sorted_by_created_at() -> None:
    # p4 lists the newest activity first; the order must not matter.
    for reverse in (False, True):
        s = terminal_of("p4_session_final.json", reverse)
        assert (s.status, s.terminal_kind, s.terminal_body) == ("complete", "response", "OK 4")
        s = terminal_of("p3_session_final.json", reverse)
        assert (s.terminal_kind, s.terminal_body) == ("response", "OK 3")
    assert terminal_of("p5_session_final.json").terminal_body == "@pixi -rsn=high\n```\nYES"


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_pick_terminal_prefers_by_status_and_breaks_ties_by_type() -> None:
    # A complete session can hold an earlier error; the response wins even at the same time.
    acts = [(at(5), "error", "e"), (at(5), "response", "r"), (at(1), "elicitation", "q")]
    assert logic.pick_terminal("complete", acts) == ("response", "r")
    assert logic.pick_terminal("error", acts) == ("error", "e")
    assert logic.pick_terminal("awaitingInput", acts) == ("elicitation", "q")
    assert logic.pick_terminal("complete", []) == (None, None)
    assert logic.pick_terminal("complete", [(at(1), "error", "x"), (at(2), "error", "y")]) == ("error", "y")


def acts(*items):
    """(createdAt, kind, body, user_id, signal) from (second, kind, body[, user[, signal]])."""
    out = []
    for sec, kind, *rest in items:
        body, user, signal = (list(rest) + [None, None, None])[:3]
        out.append((at(sec), kind, body, user, signal))
    return out


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
@pytest.mark.parametrize("status", ["complete", "error", "awaitingInput"])
@pytest.mark.parametrize(
    "terminals",
    [
        [(5, "error", "e"), (5, "response", "r"), (1, "elicitation", "q")],
        [(1, "error", "x"), (2, "error", "y")],
        [(1, "response", "a"), (2, "response", "b"), (3, "error", "c")],
        [],
    ],
)
def test_program_answer_without_human_message_equals_pick_terminal(status, terminals) -> None:
    items = acts(*terminals, (0, "other"), (3, "other"), (4, "prompt", "x", PIXI_ID), (4, "prompt", "y", PROGRAM_ID))
    plain = [(at(s), k, b) for s, k, b in terminals]
    assert logic.program_answer(status, items, CFG) == (status, *logic.pick_terminal(status, plain))
    assert logic.program_answer(status, list(reversed(items)), CFG) == (status, *logic.pick_terminal(status, plain))


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
@pytest.mark.parametrize("signal", ["stop", None])
def test_program_answer_stop_prompt_keeps_stopped(signal) -> None:
    items = acts(
        (1, "other"),
        (2, "prompt", "stop", OTHER_HUMAN_ID, signal),
        (3, "error", "Could not stop the run: 400", PIXI_ID),
        (4, "response", "Stopped on request.", PIXI_ID),
    )
    answer = logic.program_answer("complete", items, CFG)
    assert answer == ("complete", "response", "Stopped on request.")
    assert logic.session_state(logic.Session("s", *answer)) == "stopped"


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_ignores_answer_to_human_message() -> None:
    items = acts(
        (1, "other"),
        (2, "response", j_type("Bug")),
        (3, "prompt", "why?", OTHER_HUMAN_ID),
        (4, "other"),
        (5, "response", "X"),
    )
    assert logic.program_answer("complete", items, CFG) == ("complete", "response", j_type("Bug"))


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_queued_human_prompt() -> None:
    items = acts(
        (1, "other"),
        (2, "prompt", "queued", OTHER_HUMAN_ID),
        (3, "response", j_type("Bug")),
        (4, "other"),
        (5, "response", "X"),
    )
    assert logic.program_answer("complete", items, CFG) == ("complete", "response", j_type("Bug"))
    assert logic.program_answer("complete", list(reversed(items)), CFG) == ("complete", "response", j_type("Bug"))


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_status_comes_from_the_first_answer() -> None:
    # The human's later run failed; the program's run was fine.
    items = acts((1, "other"), (2, "response", "A"), (3, "prompt", "hm", OTHER_HUMAN_ID), (4, "other"), (5, "error", "boom"))
    answer = logic.program_answer("error", items, CFG)
    assert answer == ("complete", "response", "A")
    assert logic.session_state(logic.Session("s", *answer)) == "ok"
    # The program's run hit the run limit; the human's later run succeeded.
    items = acts(
        (1, "other"),
        (2, "error", "execution exceeded its 24 h run limit"),
        (3, "prompt", "hm", OTHER_HUMAN_ID),
        (4, "other"),
        (5, "response", "fine"),
    )
    answer = logic.program_answer("complete", items, CFG)
    assert answer == ("error", "error", "execution exceeded its 24 h run limit")
    s = logic.Session("s", *answer)
    assert logic.is_run_limit(s) and logic.session_state(s) == "error"


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_elicitation_then_human_answer() -> None:
    items = acts((1, "other"), (2, "elicitation", "Q?"), (3, "prompt", "A", OTHER_HUMAN_ID), (4, "other"), (5, "response", "ok"))
    answer = logic.program_answer("complete", items, CFG)
    assert answer == ("awaitingInput", "elicitation", "Q?")
    assert logic.session_state(logic.Session("s", *answer)) == "question"


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_burst_prefers_response() -> None:
    items = acts((1, "other"), (2, "prompt", "queued", OTHER_HUMAN_ID), (3, "response", "R"), (4, "error", "E"))
    assert logic.program_answer("error", items, CFG) == ("complete", "response", "R")
    items = acts((1, "other"), (2, "prompt", "queued", OTHER_HUMAN_ID), (3, "error", "E"), (4, "elicitation", "Q"))
    assert logic.program_answer("complete", items, CFG) == ("awaitingInput", "elicitation", "Q")


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
@pytest.mark.parametrize("user", [PROGRAM_ID, PIXI_ID])
def test_program_answer_program_or_pixi_prompt_is_not_human(user) -> None:
    items = acts((1, "other"), (2, "response", "A"), (3, "prompt", "p", user), (4, "other"), (5, "response", "B"))
    assert logic.program_answer("complete", items, CFG) == ("complete", "response", "B")
    items = acts((1, "other"), (2, "prompt", "p", None), (3, "response", "A"), (4, "other"), (5, "response", "B"))
    assert logic.program_answer("complete", items, CFG) == ("complete", "response", "A")  # no user: human


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_program_answer_unfinished_or_no_terminal() -> None:
    items = acts((1, "other"), (2, "response", "A"), (3, "prompt", "hm", OTHER_HUMAN_ID), (4, "other"))
    for status in ("active", "pending", "stale", "stopping"):
        answer = logic.program_answer(status, items, CFG)
        assert answer[0] == status
        assert logic.session_state(logic.Session("s", *answer)) == "unfinished"
    no_terminal = acts((1, "other"), (2, "prompt", "hm", OTHER_HUMAN_ID), (3, "other"))
    assert logic.program_answer("complete", no_terminal, CFG) == ("complete", None, None)


@pytest.mark.rule("S1-1")
def test_running_count_counts_each_issue_once() -> None:
    running_label = snap([EL], comments=[elab("p1", 1, session("active"))])
    unlabelled_unfinished = snap([], comments=[elab("p2", 1, session("pending"))], identifier="BER-2")
    gate = snap([NH], comments=[elab("p3", 1, session("active"))], identifier="BER-3")
    idle = snap([], identifier="BER-4")
    items = [(s, logic.prompts_of(s, heads(), CFG)) for s in (running_label, unlabelled_unfinished, gate, idle)]
    # The needs-human issue has an unfinished prompt too, so it occupies a slot.
    assert logic.running_count(items, LABELS) == 3


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_prompts_of_requires_author_top_level_and_text() -> None:
    mine = elab("p1", 1, None)
    app_authored = prompt_comment("p2", "elaborate", 2, None, user_id=PROGRAM_ID)
    stranger = prompt_comment("p3", "elaborate", 3, None, user_id=OTHER_HUMAN_ID)
    reply = dataclasses.replace(elab("p4", 4, None), parent_id="p1")
    plain = comment("c5", at(5), FORMER_KEY_OWNER_ID, "@pixi\n\nOK 4")
    # A person's own "@pixi ..." comment, even with the exact prompt text, is not a program prompt.
    own_mention = prompt_comment("p6", "elaborate", 6, None, user_id=FORMER_KEY_OWNER_ID)
    s = snap([EL], comments=[mine, app_authored, stranger, reply, plain, own_mention])
    assert [p.comment.id for p in logic.prompts_of(s, heads(), CFG)] == ["p1", "p2"]
    assert logic.prompts_of(s, heads(), CFG) == logic.prompts_of(s, heads(), CFG, at(6))  # sessions exist or are young


@pytest.mark.no_rule("reading helper of the round (history, session, Pixi's answer); no row of its own")
def test_state_ids_in_the_fixture_match_the_triage_and_duplicate_types() -> None:
    assert TEAM.triage_id == STATE_ID_BY_TYPE["triage"]
    assert TEAM.duplicate_id == "fb787392-d876-4945-9246-ed0e9d4dc1c1"


# --- webhook freshness (pure helpers) -----------------------------------------------------------------


@pytest.mark.no_rule("webhook age/time helpers of the interrupt; the interrupt rows are tested in the webhook tests")
@pytest.mark.parametrize(
    ("timestamp_ms", "now_s", "expected"),
    [
        (1_000_000, 1_000.0, None),  # delivered at once
        (1_000_000, 1_600.0, None),  # exactly the window
        (1_000_000, 1_600.001, "stale_webhook"),
        (1_000_000, 940.0, None),  # exactly the tolerated skew ahead
        (1_000_000, 939.9, "future_webhook"),
        (1_000_000.5, 1_000.0, None),  # a float is a number too
        (None, 1_000.0, "no_webhook_timestamp"),
        ("1000000", 1_000.0, "no_webhook_timestamp"),
        (True, 1_000.0, "no_webhook_timestamp"),
        (float("nan"), 1_000.0, "no_webhook_timestamp"),
        (float("inf"), 1_000.0, "no_webhook_timestamp"),
        (10**400, 1_000.0, "no_webhook_timestamp"),  # too large for a float: OverflowError
        (-(10**400), 1_000.0, "no_webhook_timestamp"),
    ],
)
def test_webhook_stale_reason(timestamp_ms, now_s, expected) -> None:
    assert logic.webhook_stale_reason(timestamp_ms, now_s, 600) == expected


@pytest.mark.no_rule("webhook age/time helpers of the interrupt; the interrupt rows are tested in the webhook tests")
@pytest.mark.parametrize(
    ("timestamp_ms", "now_s", "expected"),
    [
        (1_000_000, 1_005.0, 5.0),
        (1_000_000, 990.0, -10.0),  # ahead of now
        (None, 1_000.0, None),
        (True, 1_000.0, None),
        (float("nan"), 1_000.0, None),
        (10**400, 1_000.0, None),
    ],
)
def test_webhook_age_seconds(timestamp_ms, now_s, expected) -> None:
    assert logic.webhook_age_seconds(timestamp_ms, now_s) == expected


@pytest.mark.no_rule("webhook age/time helpers of the interrupt; the interrupt rows are tested in the webhook tests")
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"createdAt": "2026-10-18T12:30:00.000Z"}, at(9000)),
        ({"createdAt": "2026-10-18T12:30:00+00:00"}, at(9000)),
        ({"createdAt": "2026-10-18T14:30:00+02:00"}, at(9000)),
        ({"data": {"updatedAt": "2026-10-18T12:30:00.000Z"}}, at(9000)),
        ({"createdAt": "2026-10-18T12:30:00Z", "data": {"updatedAt": "2026-10-18T13:00:00Z"}}, at(9000)),
        ({"createdAt": "2026-10-18T12:30:00"}, None),  # no offset: cannot be compared
        ({"createdAt": "nonsense", "data": {"updatedAt": "2026-10-18T12:30:00Z"}}, None),
        ({"createdAt": 1792326600}, None),
        ({"data": "x"}, None),
        ({}, None),
    ],
)
def test_webhook_event_time(body, expected) -> None:
    assert logic.webhook_event_time(body) == expected


# --- the description heading check ------------------------------------------------------

NO_PROOF = ALL_SECTIONS["en"].replace("## Proof\n", "")
FIX_PROOF = 'Fix this first: the saved description does not follow the {} template (missing "## Proof").'


def fix_review(cid: str, when: float, sess, type_: str = "Bug"):
    sentence = FIX_PROOF.format(type_)
    return prompt_comment(cid, "review", when, sess, type_, fix=sentence)


def with_description(s, text: str):
    return dataclasses.replace(s, description=text)


def review_loop(newest_body: str, fixes: int, plain: int = 0, description: str = NO_PROOF):
    """A plan-review issue with ``fixes`` fix-round prompts and ``plain`` ordinary review prompts
    since the last elaborating label; the newest prompt got ``newest_body``."""
    comments = [elab("p1", 1, replied(j_type("Bug")))]
    total = fixes + plain
    for i in range(total):
        body = newest_body if i == total - 1 else j_verdict("Fixed")
        maker = fix_review if i < fixes else review
        comments.append(maker(f"r{i}", 6 + 2 * i, replied(body)))
    return snap(
        [PR, BUG],
        history=[program_label(EL, 0), program_label(PR, 5)],
        comments=comments,
        description=description,
    )


@pytest.mark.rule("S1-3")
def test_row03_a_description_that_passes_changes_nothing() -> None:
    s = elaborated([EL], j_type("Feature", "x"))
    assert decide(s) == Decision(
        row="3", reason="R3_TYPE", add=frozenset({PR, FEATURE}), remove=frozenset({EL})
    )


@pytest.mark.rule("S1-3")
def test_row03_a_failed_check_posts_the_review_prompt_with_the_fix_sentence() -> None:
    s = with_description(elaborated([EL, BUG], j_type("Feature", "x")), NO_PROOF)
    assert decide(s) == Decision(
        row="3",
        reason="R3_HEADINGS_FIX",
        add=frozenset({PR, FEATURE}),
        remove=frozenset({EL, BUG}),  # the label swap of row 3 still happens
        post_prompt=("review", "Feature"),
        prompt_fix='Fix this first: the saved description does not follow the Feature template (missing "## Proof").',
    )


@pytest.mark.rule("S1-3")
def test_row03_hu_fix_sentence_and_research_check() -> None:
    cfg = with_cfg(language="hu")
    s = with_description(elaborated([EL], j_type("Bug")), ALL_SECTIONS["hu"].replace("## Igazolás\n", ""))
    d = decide(s, cfg=cfg, tpl=templates("hu"))
    assert d.prompt_fix == "Ezt javítsd először: a mentett leírás nem követi a(z) Bug sablont (hiányzik: „## Igazolás”)."
    research = with_description(elaborated([EL], j_type("Research")), "## Summary\n")
    assert decide(research).prompt_fix == (
        'Fix this first: the saved description does not follow the Research template (missing "## Context").'
    )
    only_common = "\n".join(templates("en").expected["Research"]) + "\n"
    assert decide(with_description(elaborated([EL], j_type("Research")), only_common)).reason == "R3_TYPE"


@pytest.mark.rule("S1-3")
def test_row03_out_of_order_heading_is_named() -> None:
    swapped = ALL_SECTIONS["en"].replace("## Scope\n", "@@\n").replace("## Context\n", "## Scope\n").replace("@@\n", "## Context\n")
    d = decide(with_description(elaborated([EL], j_type("Bug")), swapped))
    assert d.reason == "R3_HEADINGS_FIX"
    assert d.prompt_fix.endswith('("## Scope" is out of order).')


@pytest.mark.rule("S1-3", "S1-11")
def test_row03_unreadable_templates_stop_at_once_and_keep_the_type_label() -> None:
    d = decide(with_description(elaborated([EL], j_type("Feature")), NO_PROOF), tpl=None)
    assert d == Decision(
        row="11",
        reason="R_TEMPLATES_UNREADABLE",
        add=frozenset({NH, FEATURE}),
        remove=frozenset({EL}),
        program_comment="R_TEMPLATES_UNREADABLE",
    )
    # Unreadable templates stop even a description that would pass: nothing is waved through.
    assert decide(elaborated([EL], j_type("Feature")), tpl=None).reason == "R_TEMPLATES_UNREADABLE"


@pytest.mark.rule("S1-2", "S1-4", "S1-9", "S1-11")
def test_no_check_after_duplicate_needs_human_or_a_bad_reply() -> None:
    # No description and no templates: a check point would stop, so none of these may reach one.
    dup_target = DupTarget("o", "BER-12", at(-7200), "started")
    dup = elaborated([EL], j_dup("BER-12"))
    assert decide(with_description(dup, ""), dup=dup_target, tpl=None).row == "2"
    nh = elaborated([EL], j_human("unclear"))
    assert decide(with_description(nh, ""), tpl=None).reason == "R4_NEEDS_HUMAN"
    unreadable = elaborated([EL], "garbage")
    assert decide(with_description(unreadable, ""), tpl=None).reason == "R11_UNREADABLE"
    nh_review = with_description(in_review(j_verdict("Needs human")), "")
    assert decide(nh_review, tpl=None).reason == "R9_NEEDS_HUMAN"


@pytest.mark.rule("S1-5")
def test_takeover_repost_has_no_check() -> None:
    s = snap(
        [EL],
        history=[program_label(EL, 0), hist(3, OTHER_HUMAN_ID, add=[LABELS.skip], remove=[LABELS.skip])],
        comments=[elab("p1", 1, replied(j_type("Bug")))],
        description="",
    )
    d = decide(s, tpl=None)
    assert d.row == "5r" and d.reason == "R5R_TAKEOVER_REPOST"


@pytest.mark.rule("S1-6")
def test_row06_ready_with_a_passing_description_is_unchanged() -> None:
    assert decide(in_review(j_verdict("Ready"))).reason == "R6_READY"


@pytest.mark.rule("S1-6")
def test_row06_ready_with_a_failing_description_is_a_fix_round_not_approval() -> None:
    d = decide(with_description(in_review(j_verdict("Ready")), NO_PROOF))
    assert d == Decision(
        row="7",
        reason="R6_HEADINGS_FIX",
        post_prompt=("review", "Bug"),
        prompt_fix='Fix this first: the saved description does not follow the Bug template (missing "## Proof").',
    )
    assert AW not in d.add


@pytest.mark.rule("S1-6")
def test_row06_ready_checks_with_the_type_label() -> None:
    feature = with_description(in_review(j_verdict("Ready"), type_label=FEATURE), NO_PROOF)
    assert decide(feature).prompt_fix.count("Feature template") == 1
    for labels_ in ([PR], [PR, BUG, FEATURE]):
        s = snap(
            labels_,
            history=[program_label(EL, 0), program_label(PR, 5)],
            comments=[elab("p1", 1, replied(j_type("Bug"))), review("p2", 6, replied(j_verdict("Ready")))],
        )
        d = decide(s)
        assert (d.row, d.reason, d.program_comment) == ("6", "R_TYPE_LABEL", "R_TYPE_LABEL")
        assert d.comment_params == {"n": str(len(labels_) - 1)}


@pytest.mark.rule("S1-6", "S1-11")
def test_row06_ready_with_unreadable_templates_stops() -> None:
    d = decide(in_review(j_verdict("Ready")), tpl=None)
    assert (d.row, d.reason, d.add, d.remove) == ("11", "R_TEMPLATES_UNREADABLE", frozenset({NH}), frozenset({PR}))


@pytest.mark.rule("S1-7")
def test_row07_fixed_with_a_failing_description_carries_the_sentence() -> None:
    d = decide(with_description(in_review(j_verdict("Fixed")), NO_PROOF))
    assert (d.row, d.reason, d.post_prompt) == ("7", "R7_HEADINGS_FIX", ("review", "Bug"))
    assert d.prompt_fix == 'Fix this first: the saved description does not follow the Bug template (missing "## Proof").'
    assert d.add == d.remove == frozenset()
    passing = decide(in_review(j_verdict("Fixed")))
    assert (passing.reason, passing.prompt_fix) == ("R7_FIXED", None)


@pytest.mark.rule("S1-7")
def test_row07_fixed_and_the_type_label_count() -> None:
    s = snap(
        [PR],
        history=[program_label(EL, 0), program_label(PR, 5)],
        comments=[elab("p1", 1, replied(j_type("Bug"))), review("p2", 6, replied(j_verdict("Fixed")))],
    )
    assert decide(s).reason == "R_TYPE_LABEL"


@pytest.mark.rule("S1-8", "S1-7")
def test_a_fourth_failure_after_three_fix_rounds_goes_to_a_person() -> None:
    d = decide(review_loop(j_verdict("Fixed"), fixes=3))
    assert d == Decision(
        row="8",
        reason="R_HEADINGS",
        add=frozenset({NH}),
        remove=frozenset({PR}),
        program_comment="R_HEADINGS",
        comment_params={"type": "Bug", "detail": 'missing "## Proof"'},
    )
    ready = decide(review_loop(j_verdict("Ready"), fixes=3))
    assert ready.reason == "R_HEADINGS" and ready.program_comment == "R_HEADINGS"


@pytest.mark.rule("S1-7", "S1-8")
def test_two_fix_rounds_still_get_a_third() -> None:
    d = decide(review_loop(j_verdict("Fixed"), fixes=2))
    assert (d.reason, d.post_prompt) == ("R7_HEADINGS_FIX", ("review", "Bug"))
    # Ordinary rounds in between do not count as fix rounds.
    d = decide(review_loop(j_verdict("Fixed"), fixes=2, plain=1))
    assert d.reason == "R7_HEADINGS_FIX"


@pytest.mark.rule("S1-8", "S1-7")
def test_the_five_round_cap_still_wins_when_reached_first() -> None:
    for newest in (j_verdict("Fixed"), j_verdict("Ready")):
        d = decide(review_loop(newest, fixes=2, plain=3))  # 5 rounds, only 2 fix rounds
        assert (d.row, d.reason, d.comment_params) == ("8", "R8_ROUNDS", {"rounds": "5"})
    # Both limits at once: the round cap is reported by its own text.
    assert decide(review_loop(j_verdict("Ready"), fixes=3, plain=2)).reason == "R8_ROUNDS"
    # A passing check is not stopped by the cap on a Ready, as today.
    assert decide(review_loop(j_verdict("Ready"), fixes=2, plain=3, description=ALL_SECTIONS["en"])).reason == "R6_READY"


@pytest.mark.rule("S1-7", "S1-8")
def test_fix_rounds_before_the_last_elaborating_add_are_not_counted() -> None:
    s = snap(
        [PR, BUG],
        history=[
            program_label(EL, 0),
            program_label(PR, 1),
            hist(7, OTHER_HUMAN_ID, add=[EL], remove=[PR]),
            program_label(PR, 8),
        ],
        comments=[
            elab("p1", 0.5, replied(j_type("Bug"))),
            fix_review("r0", 2, replied(j_verdict("Fixed"))),
            fix_review("r1", 3, replied(j_verdict("Fixed"))),
            fix_review("r2", 4, replied(j_verdict("Fixed"))),
            fix_review("r3", 9, replied(j_verdict("Fixed"))),
        ],
        description=NO_PROOF,
    )
    prompts_ = logic.prompts_of(s, heads(), CFG, None)
    assert logic.fix_rounds(prompts_, logic.label_set_at(s, EL)) == 1
    assert decide(s).reason == "R7_HEADINGS_FIX"


@pytest.mark.rule("S1-7", "S1-8")
def test_fix_rounds_are_counted_by_body_in_either_language() -> None:
    en = fix_review("a", 6, replied(j_verdict("Fixed")))
    hu = prompt_comment(
        "b", "review", 8, replied(j_verdict("Fixed")), "Bug", lang="hu",
        fix=prompts.fix_sentence("hu", "Bug", prompts.HeadingProblem("missing", "## Igazolás")),
    )
    plain = review("c", 10, replied(j_verdict("Fixed")))
    s = snap([PR, BUG], history=[program_label(EL, 0)], comments=[en, hu, plain])
    assert logic.fix_rounds(logic.prompts_of(s, heads(), CFG, None), None) == 2


@pytest.mark.rule("S1-7")
def test_a_review_prompt_with_the_fix_sentence_is_still_a_review_prompt() -> None:
    comment_ = fix_review("a", 6, replied(j_verdict("Fixed")))
    assert prompts.prompt_kind(comment_.body, heads()) == "review"
    s = snap([PR, BUG], history=[program_label(EL, 0)], comments=[comment_])
    assert [p.kind for p in logic.prompts_of(s, heads(), CFG, None)] == ["review"]


@pytest.mark.rule("S1-7")
def test_decision_log_fields_do_not_carry_the_fix_text() -> None:
    d = decide(with_description(in_review(j_verdict("Fixed")), NO_PROOF))
    fields = logic.decision_log_fields(d)
    assert fields["prompt_fix"] is True and "Proof" not in str(fields)


# --- the 5 quiet minutes in stage 1 -------------------------------------------------
# The rule markers for these rules (MF-10 among them) are not in rules.json yet (the last, rules slice adds them), so these are no_rule.

QUIET = CFG.human_quiet_seconds  # 300 s
WAIT_NEW = Decision(row="noop", reason="R1_WAIT_QUIET")
WAIT_R14 = Decision(row="wait", reason="R14_WAIT_QUIET")
EXE = XLABEL_ID["pixi-execute"]


@pytest.mark.no_rule("stage 1 quiet time (rule markers come with the last, rules slice)")
def test_row1_waits_five_minutes_after_a_new_triage_issue() -> None:
    s = snap(created_at=at(1000))  # a person created it at 1000
    assert decide_new(s, quiet_now=at(1000 + QUIET - 1)) == WAIT_NEW
    started = decide_new(s, quiet_now=at(1000 + QUIET))
    assert (started.row, started.reason) == ("1", "R1_START")
    # a wait holds no running slot and writes nothing: it comes before the limit check
    assert decide_new(s, running=CFG.max_running, quiet_now=at(1001)) == WAIT_NEW
    assert decide_new(s, running=CFG.max_running, quiet_now=at(1000 + QUIET)).reason == "R1_LIMIT"
    # the other noops keep their own reason while the quiet time runs
    assert decide_new(snap(created_at=at(1000), labels_=[NH]), quiet_now=at(1001)).reason == "R1_HAS_FLOW_LABEL"


@pytest.mark.no_rule("stage 1 quiet time (rule markers come with the last, rules slice)")
def test_row1_without_a_clock_does_not_wait() -> None:
    assert decide_new(snap(created_at=at(1000))).row == "1"


@pytest.mark.no_rule("stage 1 quiet time (rule markers come with the last, rules slice)")
def test_reelaboration_waits_five_minutes() -> None:
    # the person asked for a change in a comment (990) and then took the needs-human label off (1000): the issue
    # has no flow label again and row 1 starts it only 5 minutes after the later of the two
    s = snap(
        created_at=at(-10_000),
        history=[program_label(NH, 0), hist(1000, OTHER_HUMAN_ID, remove=[NH])],
        comments=[comment("c-ask", at(990), body="please change the plan")],
    )
    assert decide_new(s, quiet_now=at(1000 + QUIET - 1)) == WAIT_NEW
    assert decide_new(s, quiet_now=at(1000 + QUIET)).reason == "R1_START"
    # a later comment restarts the five minutes
    later = dataclasses.replace(s, comments=(*s.comments, comment("c-more", at(1200), body="one more thing")))
    assert decide_new(later, quiet_now=at(1000 + QUIET)) == WAIT_NEW
    assert decide_new(later, quiet_now=at(1200 + QUIET)).reason == "R1_START"


@pytest.mark.no_rule("stage 1 quiet time (rule markers come with the last, rules slice)")
def test_duplicate_revoke_waits_five_minutes() -> None:
    # the program closed it as a duplicate; a person put it back to Triage and took the label off (1000)
    s = snap(
        created_at=at(-10_000),
        history=[
            program_label(NH, 100),
            hist(1000, OTHER_HUMAN_ID, remove=[NH], to_state="triage", from_state="duplicate"),
        ],
    )
    assert decide_new(s, quiet_now=at(1000 + QUIET - 1)) == WAIT_NEW
    assert decide_new(s, quiet_now=at(1000 + QUIET)).reason == "R1_START"


@pytest.mark.no_rule("an entry without an actor does not restart the quiet time")
def test_row1_quiet_ignores_an_actorless_state_change() -> None:
    s = snap(created_at=at(-10_000), history=[hist(1000, None, to_state="triage", bot="integration")])
    assert decide_new(s, quiet_now=at(1001)).reason == "R1_START"


@pytest.mark.no_rule("the approval and the stops (rule markers come with the last, rules slice)")
def test_row14_waits_for_quiet_after_the_todo_move() -> None:
    # Seen on a real issue: the person moves the issue to Todo at 1000; pixi-execute follows 90 seconds later. Nothing is
    # removed in between, so the later pixi-execute can still swap the label and the order is free.
    todo = hist(1000, OTHER_HUMAN_ID, to_state="unstarted", from_state="triage")
    s = snap([AW], state="unstarted", history=[program_label(AW, 10), todo])
    assert decide(s, labels=LABELS_X, quiet_now=at(1089)) == WAIT_R14
    with_execute = snap([AW, EXE], state="unstarted", history=[program_label(AW, 10), todo, hist(1090, OTHER_HUMAN_ID, add=[EXE])])
    assert decide(with_execute, cfg=ON, labels=LABELS_X, quiet_now=at(1100)) == OUTSIDE  # E1 swaps it
    # execution off: stage 1 removes the label, but only 5 minutes after the last action (the execute add, 1090)
    assert decide(with_execute, cfg=OFF, labels=LABELS_X, quiet_now=at(1090 + QUIET - 1)) == WAIT_R14
    assert decide(with_execute, cfg=OFF, labels=LABELS_X, quiet_now=at(1090 + QUIET)) == AWAITING_REMOVED
    # the same for the needs-human that nobody waits on (it comes with the R14B comment, after the wait)
    nh = snap([NH], state="started", history=[program_label(NH, 10), hist(1000, OTHER_HUMAN_ID, to_state="started")])
    assert decide(nh, labels=LABELS_X, quiet_now=at(1000 + QUIET - 1)) == WAIT_R14
    assert plain(decide(nh, labels=LABELS_X, quiet_now=at(1000 + QUIET))) == NEEDS_HUMAN_REMOVED


@pytest.mark.no_rule("the approval and the stops (rule markers come with the last, rules slice)")
def test_row12_skip_and_row14_not_triage_are_immediate() -> None:
    just_now = at(1001)
    # a person puts pixi-skip on a running issue at 1000: row 12 removes the flow label at once
    skipped = snap([EL, SKIP], history=[program_label(EL, 0), hist(1000, OTHER_HUMAN_ID, add=[SKIP])])
    assert decide(skipped, quiet_now=just_now) == Decision(row="12", reason="R12_SKIP", remove=frozenset({EL}))
    # a person takes a running issue out of Triage at 1000: the running label goes at once
    moved = snap([EL], state="started", history=[program_label(EL, 0), hist(1000, OTHER_HUMAN_ID, to_state="started")])
    assert decide(moved, quiet_now=just_now) == Decision(row="14", reason="R14_NOT_TRIAGE", remove=frozenset({EL}))
    # and a new Triage issue with pixi-skip is a skip, not a wait
    assert decide_new(snap(created_at=at(1000), labels_=[SKIP]), quiet_now=just_now).reason == "R1_SKIP"
    # the gate labels in Triage are not touched by the quiet time either
    assert decide(snap([NH]), labels=LABELS_X, quiet_now=just_now) == Decision(row="case13", reason="case13_gate")
