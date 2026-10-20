"""Transitions E1-E24 of stage 2 (BER-980), against the pure ``exec_logic`` functions.

Snapshots are built from the real Linear history shapes (``s2_history_*.json``), from the stage-2
prompts assembled by the real ``exec_prompts`` from the real prompt files, and from the real GitHub
fixtures (``s2_gh_*``) through ``GhView``. Replies are synthetic text in the formats of spec 7 (their
fixtures stand in for probe 11.6). Nothing here performs I/O.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

import pytest
from _mi_issue_forge_exec_fakes import (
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
    OTHER_HEAD,
    POST,
    PR_URL,
    PREVIEW,
    RESEARCH,
    SKIP,
    WOULD,
    XL,
    ctx_for,
    eprompts,
    finding,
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
    xcfg,
    xprompt,
    xsession,
    xsnap,
)
from _mi_issue_forge_fakes import (
    FIXTURES,
    FORMER_KEY_OWNER_ID,
    LABELS,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PROGRAM_ID,
    RUN_LIMIT_BODY,
    at,
    comment,
    hist,
    session,
)
from _mi_issue_forge_github_fakes import GhStore

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.logic as logic
from mi_issue_forge.exec_logic import ExecDecision, GhView, NeedGitHub

CFG = xcfg()
NOW = at(100_000)
EXPECTED_FIXING_LABELS = (IMPL, CR, FIX)
STEP_LABEL = {"implement": IMPL, "pr_review": CR, "fix": FIX}


# --- scenario builders ----------------------------------------------------------------------------------


def story(*steps, start=10, gate=None, gate_by=None, inject=None):
    """History and prompt comments of a stage-2 run, one step after another.

    A step is ``(kind, reply, ctx)``: ``kind`` is implement | pr_review | fix; ``reply`` is the text of
    Pixi's answer, a ``Session``, or None (a prompt with no session yet); ``ctx`` the prompt context
    (``ctx_for(kind)`` when omitted). Each step changes the pixi-flow label by the program (the first one
    is the E1) and writes its prompt right after.

    ``inject`` maps a step number (1-based) to ``(items, label)``: after that step, each item (a callable
    taking the time and returning a history entry or a comment) is added, one second apart, and ``label``
    is the label the issue holds from then on (None keeps it). Returns (history, comments, current label).
    """
    history, comments, current, t = [], [], None, start
    for n, step in enumerate(steps, 1):
        kind, reply, *rest = step
        ctx = rest[0] if rest else None
        label = STEP_LABEL[kind]
        if current != label:
            history.append(prog(t, add=[label], remove=[current] if current else []))
            current = label
            t += 1
        sess = reply if (reply is None or not isinstance(reply, str)) else replied(reply, sid=f"s{n}", ended=t + 8)
        comments.append(xprompt(f"c{n}", kind, t, sess, ctx))
        t += 10
        if inject and n in inject:
            items, label = inject[n]
            for make in items:
                item = make(t)
                (comments if isinstance(item, logic.Comment) else history).append(item)
                t += 1
            current = label or current
    if gate is not None:
        history.append((gate_by or prog)(t, add=[gate], remove=[current]))
        current = gate
    return history, comments, current


def issue(*steps, labels=(), extra_history=(), extra_comments=(), gate=None, inject=None, **kw):
    history, comments, current = story(*steps, gate=gate, start=kw.pop("start", 10), inject=inject)
    return xsnap(
        [current, *labels],
        history=[*history, *extra_history],
        comments=[*comments, *extra_comments],
        **kw,
    )


def decide(s, cfg=CFG, gh=None, now=NOW, xl=XL, stamp=None):
    return xl_mod.decide_exec_in_progress(s, LABELS, xl, eprompts(s, cfg, stamp), cfg, now, gh)


def decide_start(s, running=0, cfg=CFG, gh=None, now=NOW):
    return xl_mod.decide_exec_start(s, LABELS, XL, eprompts(s, cfg), cfg, now, running, gh)


def view(s, cfg=CFG, now=NOW):
    return xl_mod.ExecView.build(s, LABELS, XL, eprompts(s, cfg), cfg, now)


def needs(fn, *args, **kwargs):
    """The ``NeedGitHub`` a decision raises."""
    with pytest.raises(NeedGitHub) as info:
        fn(*args, **kwargs)
    return info.value


def with_cfg(**overrides):
    return dataclasses.replace(CFG, **overrides)


def impl_step(reply=None, **kw):
    return ("implement", impl_reply() if reply is None else reply, *([kw["ctx"]] if "ctx" in kw else []))


def review_step(reply, **ctx):
    return ("pr_review", reply, ctx_for("pr_review", **ctx))


def fix_step(reply, **ctx):
    return ("fix", reply, ctx_for("fix", **ctx))


def f(i=1, sev="blocking", loc="frontend/src/cart/CartButton.tsx:42", text="The checkout button overflows the card",
      ev="Chrome at 360x740 on the preview"):
    return xp.Finding(i, sev, loc, text, ev)


def store_with(**changes):
    """The happy store with the PR payload patched (raw GitHub keys)."""
    store = happy_store()
    raw = store.prs[("mi-bolt", 431)]
    for key, value in changes.items():
        if key == "base":
            raw["base"]["ref"] = value
        elif key == "head_ref":
            raw["head"]["ref"] = value
        else:
            raw[key] = value
    return store


APPROVE = review_reply("Approve")
CHANGES = review_reply("Changes requested", new=[finding(1), finding(2, "non-blocking", "-", "The title is not translated", "hu locale")])


# =========================================================================================================
# the notation helpers (plan 2.1)
# =========================================================================================================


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
    events = xl_mod.flow_events(s, LABELS, XL)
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


@pytest.mark.rule("E18")
def test_exec_takeover_after_the_four_kinds_and_started_never() -> None:
    def take(**kw):
        return xl_mod.exec_takeover_after(xsnap([IMPL], history=[human(5, **kw)]), at(1), LABELS, XL, CFG)

    assert take(add=[SKIP]) == "skip"
    assert take(remove=[EXE]) == "execute"
    for state in ("completed", "canceled", "duplicate", "backlog", "triage"):
        assert take(to_state=state) == "closing", state
    assert take(add=[CR]) == "flow"
    assert take(remove=[IMPL]) == "flow"
    assert take(to_state="started") is None
    assert take(to_state="unstarted") is None
    assert take(add=[BUG]) is None


@pytest.mark.rule("E18")
def test_exec_takeover_ignores_the_program_and_pixi_and_old_entries() -> None:
    s = xsnap([IMPL], history=[prog(5, add=[CR]), pixi(6, to_state="completed"), human(0, add=[SKIP])])
    assert xl_mod.exec_takeover_after(s, at(1), LABELS, XL, CFG) is None


@pytest.mark.rule("E15_PIXI_MOVED", "D-14")
def test_pixi_moved_after_labels_and_forbidden_states_not_started() -> None:
    def moved(**kw):
        return xl_mod.exec_pixi_moved_after(xsnap([IMPL], history=[pixi(5, **kw)]), at(1), CFG)

    assert moved(add=[BUG]) is True
    assert moved(remove=[IMPL]) is True
    for state in ("completed", "canceled", "duplicate", "backlog"):
        assert moved(to_state=state) is True, state
    assert moved(to_state="started") is False  # In Progress / In Review are allowed (spec 02)
    assert moved(to_state="unstarted") is False
    assert xl_mod.exec_pixi_moved_after(xsnap([IMPL], history=[pixi(0, add=[BUG])]), at(1), CFG) is False


@pytest.mark.rule("E9", "E10", "D-13")
def test_rounds_used_and_reviews_done_count_finished_steps_not_runs() -> None:
    s = issue(
        impl_step(),
        review_step(CHANGES),
        fix_step(fix_reply(), findings=(f(),), round=1),
        review_step(review_reply("Changes requested", [(1, "Open", "still")], [finding(3)]), round=2, next_finding=3,
                    previous_findings=(xp.PrevFinding(f(), "Fixed", "wrapped the label"),)),
        ("fix", xsession("error", body="boom"), ctx_for("fix", round=2, findings=(f(3),))),
        ("fix", xsession("error", body="boom"), ctx_for("fix", round=2, findings=(f(3),))),
    )
    v = view(s)
    assert v.rounds_used == 1  # round 2 never finished: two errored runs of one step
    assert v.reviews_done == 2


@pytest.mark.rule("E9", "E10", "D-13")
def test_budget_without_and_with_a_send_back() -> None:
    cfg = CFG
    s = issue(impl_step(), fix_step(fix_reply()), fix_step(fix_reply(), round=2), fix_step(fix_reply(), round=3))
    assert view(s).rounds_used == 3 and view(s).budget == cfg.max_rounds
    sent = comment("sb", at(1000), user_id=PROGRAM_ID, body=xp.SENT_BACK_LINE.format(extra=2) + "\nThe next fix prompt carries the request.")
    later = xprompt("c9", "fix", 1010, replied(fix_reply(), ended=1020), ctx_for("fix", round=4))
    s2 = issue(impl_step(), fix_step(fix_reply()), fix_step(fix_reply(), round=2), fix_step(fix_reply(), round=3),
               extra_comments=[sent, later])
    v2 = view(s2)
    assert v2.sent_back_at == at(1000)
    assert v2.rounds_used == 4
    assert v2.budget == 3 + 2  # the fix rounds before the send-back, plus EXTRA_ROUNDS


@pytest.mark.rule("E21", "E19", "D-12")
def test_sent_back_is_found_by_its_first_line_in_any_language_and_only_from_the_program() -> None:
    line = xp.SENT_BACK_LINE.format(extra=2)
    s = issue(impl_step(), extra_comments=[
        comment("a", at(500), user_id=OTHER_HUMAN_ID, body=line),  # a person quoting it does not count
    ])
    assert view(s).sent_back_at is None
    s = issue(impl_step(), extra_comments=[comment("b", at(500), user_id=PROGRAM_ID, body=line + "\nMásodik sor, magyarul.")])
    assert view(s).sent_back_at == at(500)


# --- the ledger ---------------------------------------------------------------------------------------------


def _review(raw):
    return xp.parse_review_reply(raw, True, frozenset(), 1)


@pytest.mark.rule("E9")
def test_ledger_replays_new_resolved_and_open() -> None:
    r1 = xp.parse_review_reply(review_reply("Changes requested", new=[finding(1), finding(2), finding(3, "non-blocking")]), True, frozenset(), 1)
    r2 = xp.parse_review_reply(
        review_reply("Changes requested", [(1, "Resolved", "ok"), (2, "Open", "no")], [finding(4)]), True, frozenset({1, 2}), 4
    )
    ledger = xl_mod.findings_ledger([(PR_URL, r1), (PR_URL, r2)])
    assert [x.id for x in ledger.open_blocking] == [2, 4]
    assert [x.id for x in ledger.non_blocking] == [3]
    assert ledger.max_id == 4 and ledger.next_finding == 5 and ledger.reviews == 2
    # full text comes from the review that first reported it
    assert ledger.open_blocking[0].text == "The checkout button overflows the card"


@pytest.mark.rule("E9")
def test_ledger_skips_an_unreadable_review_and_scopes_the_open_set_to_one_pull_request() -> None:
    bad = xp.ReviewReply("unreadable")
    r1 = xp.parse_review_reply(review_reply("Changes requested", new=[finding(1)]), True, frozenset(), 1)
    other = "https://github.com/mimukodik/mi-bolt/pull/999"
    r2 = xp.parse_review_reply(review_reply("Changes requested", new=[finding(2)]), True, frozenset(), 2)
    ledger = xl_mod.findings_ledger([(PR_URL, r1), (PR_URL, bad), (other, r2)], PR_URL)
    assert [x.id for x in ledger.open_blocking] == [1]  # the other pull request's finding is not open here
    assert ledger.max_id == 2  # but the numbering continues across both
    assert xl_mod.findings_ledger([(PR_URL, r1), (other, r2)]).open_blocking[1].id == 2


@pytest.mark.rule("E9")
def test_ledger_of_no_reviews_starts_the_numbering_at_one() -> None:
    ledger = xl_mod.findings_ledger([])
    assert (ledger.open_blocking, ledger.non_blocking, ledger.max_id, ledger.next_finding) == ((), (), 0, 1)


# --- human requests -------------------------------------------------------------------------------------------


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


# --- pr and preview selection --------------------------------------------------------------------------------------


@pytest.mark.no_rule("reading helper of the stage-2 decisions (history, replies, requests); no row of its own")
def test_pr_url_is_the_newest_source_and_preview_the_newest_readable_reply() -> None:
    s = issue(impl_step(impl_reply(preview=PREVIEW)), review_step(CHANGES), fix_step(fix_reply(preview=None), findings=(f(),)))
    v = view(s)
    assert v.pr_url() == PR_URL
    assert v.preview() is None  # the fix says "None: ..." and it is newer than the implement reply
    s = issue(impl_step(impl_reply(preview=PREVIEW)), review_step(CHANGES))
    assert view(s).preview() == PREVIEW


@pytest.mark.no_rule("reading helper of the stage-2 decisions (history, replies, requests); no row of its own")
def test_pr_url_without_a_readable_implement_reply_comes_from_a_review_prompt() -> None:
    s = issue(impl_step("Needs human: no repo access"), review_step(APPROVE))
    assert view(s).pr_url() == PR_URL
    assert view(issue(impl_step("garbage"))).pr_url() is None


@pytest.mark.no_rule("reading helper of the stage-2 decisions (history, replies, requests); no row of its own")
def test_parse_pr_url_forms() -> None:
    assert xl_mod.parse_pr_url(PR_URL, CFG) == ("mi-bolt", 431)
    for bad in (None, "", PR_URL + "/", PR_URL + "/files", "http://github.com/mimukodik/mi-bolt/pull/1",
                "https://github.com/other/mi-bolt/pull/1", "https://github.com/mimukodik/mi-bolt/issues/1", "x"):
        assert xl_mod.parse_pr_url(bad, CFG) is None, bad


@pytest.mark.rule("E13", "E9")
def test_previous_findings_carry_the_fix_answers_and_a_fallback_without_one() -> None:
    s = issue(
        impl_step(),
        review_step(review_reply("Changes requested", new=[finding(1), finding(2)])),
        fix_step(fix_reply([(1, "Fixed", "wrapped"), (2, "Not fixed", "cannot reproduce")]), findings=(f(1), f(2))),
    )
    prev = view(s).previous_findings(PR_URL)
    assert [(p.finding.id, p.fix_status, p.fix_note) for p in prev] == [(1, "Fixed", "wrapped"), (2, "Not fixed", "cannot reproduce")]
    # no fix after the review: the open findings go on with an honest fallback
    s = issue(impl_step(), review_step(review_reply("Changes requested", new=[finding(1)])))
    prev = view(s).previous_findings(PR_URL)
    assert [(p.finding.id, p.fix_status) for p in prev] == [(1, "Not fixed")]
    assert prev[0].fix_note == xl_mod.LEFTOVER_REASON


# =========================================================================================================
# E1, E2
# =========================================================================================================


def todo(labels=(), history=(), comments=(), **kw):
    return xsnap(labels, state="unstarted", history=history, comments=comments, **kw)


@pytest.mark.rule("E1")
def test_e01_starts() -> None:
    d = decide_start(todo())
    assert d == ExecDecision(
        row="E1", reason="E1_START", add=frozenset({IMPL}), prompt=("implement", xp.ExecContext(kind="implement"))
    )


@pytest.mark.rule("E1", "D-2")
def test_e01_d2_swaps_leftover_awaiting_approval_in_one_update() -> None:
    real = xl_mod.exec_start_kind  # the real BER-978 shape: a stage-1 finish in Triage, then approved
    d = decide_start(todo([AWAITING_APPROVAL], history=[prog(1, add=[AWAITING_APPROVAL])]))
    assert (d.row, d.add, d.remove) == ("E1", frozenset({IMPL}), frozenset({AWAITING_APPROVAL}))
    assert d.prompt is not None and d.prompt[0] == "implement" and d.prompt[1].requests == ()
    assert real(todo([AWAITING_APPROVAL]), LABELS, XL, [], CFG) == "new"


@pytest.mark.rule("E1", "D-2")
def test_e01_leftover_needs_human_waits() -> None:
    # D-2: the left-over stage-1 pixi-needs-human is not E1's to take off; a person removes it (then E19)
    s = todo([NH], history=[prog(1, add=[NH]), human(2, to_state="unstarted", from_state="triage")])  # stage 1 wrote it in Triage
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) is None  # the label makes it an in-progress issue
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
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
    d = decide_start(s)
    assert (d.row, d.reason, d.comment) == ("E2", "E2_RESEARCH", ("E2_RESEARCH", {}))
    # also from a started state, and a real run's return
    s = issue(impl_step("Needs human: this is a research issue"), gate=NH, code_type=RESEARCH)
    s = dataclasses.replace(s, label_ids=s.label_ids - {NH}, history=(*s.history, human(500, remove=[NH])))
    assert decide_start(s).reason == "E2_RESEARCH"


# E2 puts its pixi-needs-human before any prompt: it is stage 2's all the same (E16, E18, E19)
E2_HISTORY = [
    human(1, add=[EXE], to_state="unstarted", from_state="triage"),  # approved: Todo and pixi-execute
    prog(5, add=[NH]),  # E2: Research, or the type label count
]
REQUEST = comment("h", at(6), user_id=OTHER_HUMAN_ID, body="It is a bug, fix the cart button.")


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
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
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


@pytest.mark.rule("E16", "E2")
def test_e16_takes_the_e2_needs_human_off() -> None:
    history = [*E2_HISTORY, human(8, remove=[EXE])]
    s = xsnap([NH], state="unstarted", execute=False, history=history)
    d = decide(s)
    assert (d.row, d.reason, d.remove) == ("E16", "E16_SKIP_OR_EXECUTE", frozenset({NH}))
    s = xsnap([NH, SKIP], state="unstarted", history=E2_HISTORY)
    assert decide(s).row == "E16"
    # still waiting for a person while nothing is taken over
    assert decide(xsnap([NH], state="unstarted", history=E2_HISTORY)).reason == "gate_needs_human"


@pytest.mark.rule("E18", "E2", "D-5")
def test_e18_into_triage_takes_the_e2_needs_human_off() -> None:
    history = [*E2_HISTORY, human(8, to_state="triage", from_state="unstarted")]
    s = xsnap([NH], state="triage", history=history)
    d = decide(s)
    assert (d.row, d.reason, d.remove) == ("E18", "E18_TAKEOVER_STATE", frozenset({NH}))
    # a stage-1 needs_human of a Triage issue is still left alone
    leftover = [prog(1, add=[NH])]
    assert decide(xsnap([NH], state="triage", history=leftover)).reason == "not_stage2"


# =========================================================================================================
# in progress: the order of evaluation, E3-E5
# =========================================================================================================


def rounds_steps(n_fix, final="changes"):
    """impl, review 1, then ``n_fix`` times (fix r, review r+1). Every review but the last asks for
    changes (it resolves finding r and raises finding r+1); the last is ``final``: changes | approve."""
    if n_fix == 0:
        first = review_reply("Changes requested", new=[finding(1)]) if final == "changes" else APPROVE
        return [impl_step(), review_step(first)]
    steps = [impl_step(), review_step(review_reply("Changes requested", new=[finding(1)]))]
    for r in range(1, n_fix + 1):
        steps.append(fix_step(fix_reply([(r, "Fixed", "x")]), round=r, findings=(f(r),)))
        last = r == n_fix and final == "approve"
        reply = (
            review_reply("Approve", [(r, "Resolved", "ok")])
            if last
            else review_reply("Changes requested", [(r, "Resolved", "ok")], [finding(r + 1)])
        )
        steps.append(
            review_step(reply, round=r + 1, next_finding=r + 1, previous_findings=(xp.PrevFinding(f(r), "Fixed", "x"),))
        )
    return steps


def assemble(d):
    """The prompt body the apply step will post; it must assemble for any decision that carries one."""
    kind, ctx = d.prompt
    return xp.exec_prompt_body(xl_mod.__dict__ and __import__("_mi_issue_forge_exec_fakes").exec_texts(), kind, "en", ctx)


@pytest.mark.rule("E23")
@pytest.mark.no_rule("entry condition of the stage-2 decisions")
def test_a_decision_needs_a_stage_2_label_and_ignores_finals_and_multi_flow() -> None:
    assert decide(xsnap([])).reason == "no_flow_label"
    assert decide(xsnap([MO])).reason == "final_label"
    assert decide(xsnap([AUTO, POST])).reason == "final_label"  # E23: nothing, a person takes pixi-post-review off
    assert decide(xsnap([IMPL, CR])).reason == "multi_flow"
    assert decide(xsnap([IMPL, LABELS.elaborating])).reason == "multi_flow"


@pytest.mark.rule("E3")
def test_e03_pr_check_passes_posts_review_1() -> None:
    s = issue(impl_step())
    need = needs(decide, s)
    assert (need.repo, need.number, need.gate, need.viewer) == ("mi-bolt", 431, False, False)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove) == ("E3", "E3_REVIEW", frozenset({CR}), frozenset({IMPL}))
    kind, ctx = d.prompt
    assert kind == "pr_review"
    assert (ctx.pr_url, ctx.head_sha, ctx.round, ctx.preview, ctx.next_finding) == (PR_URL, HEAD, 1, PREVIEW, 1)
    assert (ctx.previous_findings, ctx.requests) == ((), ())
    assert assemble(d).startswith("@pixi")


@pytest.mark.rule("E3")
def test_e03_head_sha_from_github_not_from_reply() -> None:
    store = store_with()
    store.prs[("mi-bolt", 431)]["head"]["sha"] = OTHER_HEAD
    d = decide(issue(impl_step(f"PR: {PR_URL}\nPreview: {PREVIEW}\nHead: {HEAD}")), gh=gh_view(store))
    assert d.row == "E3" and d.prompt[1].head_sha == OTHER_HEAD


@pytest.mark.rule("E3")
def test_e03_without_a_preview_the_prompt_says_so() -> None:
    d = decide(issue(impl_step(impl_reply(preview=None))), gh=gh_view(happy_store()))
    assert d.prompt[1].preview is None
    assert assemble(d)  # the "no preview" sentence assembles


@pytest.mark.rule("E3", "E4_PR_CHECK")
def test_e03_head_ref_from_real_pr() -> None:
    # the derived ready PR keeps the real mi-bolt#424 shape and a branch that names the issue, in lower case
    store = happy_store()
    assert "ber-1" in store.prs[("mi-bolt", 431)]["head"]["ref"]
    assert decide(issue(impl_step()), gh=gh_view(store)).row == "E3"
    assert decide(issue(impl_step(), identifier="BER-1"), gh=gh_view(store)).row == "E3"
    d = decide(issue(impl_step(), identifier="BER-77"), gh=gh_view(store))
    assert (d.row, d.comment[0]) == ("E4", "E4_PR_CHECK") and "BER-77" in d.comment[1]["failed"]


@pytest.mark.rule("E4", "E4_NO_PR", "E4_PR_CHECK")
@pytest.mark.parametrize(
    ("case", "reply", "store", "expect"),
    [
        ("url", impl_reply("https://github.com/mimukodik/mi-bolt/issues/431"), None, "is not a pull request URL"),
        ("url2", impl_reply("https://example.com/x/y/pull/1"), None, "is not a pull request URL"),
        ("not_found", impl_reply("https://github.com/mimukodik/mi-bolt/pull/999"), "missing", "was not found on GitHub"),
        ("draft", None, {"draft": True}, "is still a draft (check: not draft)"),
        ("base", None, {"base": "release"}, "has base release, not the repository's default branch main"),
        ("head_ref", None, {"head_ref": "greg/other-branch"}, "whose name does not contain BER-1"),
        ("closed", None, {"state": "closed"}, "is not open (check: open)"),
    ],
)
def test_e04_each_check_fails(case, reply, store, expect) -> None:
    s = issue(impl_step(reply))
    gh = None
    if store is None:
        pass
    elif store == "missing":
        gh = gh_view(happy_store(), "mi-bolt", 999)
    else:
        gh = gh_view(store_with(**store))
    d = decide(s, gh=gh)
    assert (d.row, d.add, d.remove) == ("E4", frozenset({NH}), frozenset({IMPL}))
    # BER-980 M1: no readable pull request (a wrong URL, a missing one) is E4_NO_PR; a pull request that
    # failed a check is E4_PR_CHECK, with the check and the fix in the comment
    code = "E4_NO_PR" if case in ("url", "url2", "not_found") else "E4_PR_CHECK"
    assert d.comment[0] == code and expect in d.comment[1]["failed"], d.comment
    assert d.comment[1]["step" if code == "E4_NO_PR" else "pr"] == ("review" if code == "E4_NO_PR" else "mi-bolt#431")
    assert d.prompt is None


@pytest.mark.rule("E4", "E4_PR_CHECK")
def test_e04_lists_every_failed_check() -> None:
    d = decide(issue(impl_step()), gh=gh_view(store_with(draft=True, base="release")))
    assert d.comment == ("E4_PR_CHECK", {
        "pr": "mi-bolt#431",
        "failed": "is still a draft (check: not draft); has base release, not the repository's default branch main (check: base is the default branch)",
        "fix": "mark it ready, change its base to main",
        "next": "the review starts next round",
    })


@pytest.mark.rule("E4")
def test_e04_in_hungarian_uses_the_hungarian_blocks() -> None:
    cfg = with_cfg(language="hu")
    d = decide(issue(impl_step()), cfg=cfg, gh=gh_view(store_with(draft=True)))
    assert d.comment[1]["failed"] == "még draft (ellenőrzés: nem draft)"
    assert d.comment[1]["fix"] == "tedd reviewra késszé (ready)" and d.comment[1]["next"] == "a következő körben indul a review"


@pytest.mark.rule("E4", "E4_PR_CHECK")
def test_the_failed_checks_never_repeat_a_fix() -> None:
    # a draft on the wrong base and a wrong branch: three checks, three different fixes, in order
    d = decide(issue(impl_step()), gh=gh_view(store_with(draft=True, base="release", head_ref="greg/x")))
    assert d.comment[1]["fix"] == "mark it ready, change its base to main, open it from a branch whose name contains BER-1"


@pytest.mark.rule("E4")
def test_e04_real_payloads() -> None:
    real = GhStore.real()
    # mi-bolt#424: a real open draft on a branch that does not name BER-1
    codes = [c for c, _ in xl_mod.pr_check_failures("BER-1", "https://github.com/mimukodik/mi-bolt/pull/424", gh_view(real, "mi-bolt", 424), CFG)]
    assert codes == ["draft", "head_ref"]
    # mi-bolt#423: real, closed without merge, and a draft
    codes = [c for c, _ in xl_mod.pr_check_failures("MIM-505", "https://github.com/mimukodik/mi-bolt/pull/423", gh_view(real, "mi-bolt", 423), CFG)]
    assert "not_open" in codes and "head_ref" not in codes
    # porta#206: the base is `deploy`, which is the repository's default branch, so the base passes
    codes = [c for c, _ in xl_mod.pr_check_failures("BER-1", "https://github.com/mimukodik/porta/pull/206", gh_view(real, "porta", 206), CFG)]
    assert "base" not in codes


@pytest.mark.rule("E4", "E4_PR_CHECK_AFTER_FIX", "E4_PR_CHECK", "D-11", "D-19")
def test_e04_after_fix() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),))]
    s = issue(*steps)
    d = decide(s, gh=gh_view(store_with(draft=True)))
    assert (d.row, d.reason) == ("E4", "E4_PR_CHECK_AFTER_FIX")
    assert d.comment[0] == "E4_PR_CHECK" and d.comment[1]["failed"] == "is still a draft (check: not draft)"
    assert d.comment[1]["next"] == "the review of the fix starts next round"  # BER-980 (b): the next step reviews the fix
    # a pull request that is no longer open is E24, not E4
    assert decide(s, gh=gh_view(store_with(state="closed"))).row == "E24"


@pytest.mark.rule("E5")
def test_e05_needs_human_from_implement_and_fix() -> None:
    d = decide(issue(impl_step("Needs human: the preview cannot be deployed")))
    assert (d.row, d.add, d.remove, d.comment, d.prompt) == ("E5", frozenset({NH}), frozenset({IMPL}), None, None)
    d = decide(issue(impl_step(), review_step(CHANGES), fix_step("Needs human: I need the staging password", findings=(f(1),))))
    assert (d.row, d.add, d.remove, d.comment) == ("E5", frozenset({NH}), frozenset({FIX}), None)


# --- E6: the prompt of the label ----------------------------------------------------------------------------


@pytest.mark.rule("E6")
def test_e06_no_prompt_since_label_posts_it_implement() -> None:
    s = xsnap([IMPL], history=[prog(10, add=[IMPL])])
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove, d.send_back) == ("E6", "E6_NO_PROMPT_SINCE_LABEL", frozenset(), frozenset(), False)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement"))


@pytest.mark.rule("E6")
def test_e06_no_prompt_since_label_posts_it_code_review() -> None:
    history, comments, _ = story(impl_step())
    s = xsnap([CR], history=[*history, prog(40, add=[CR], remove=[IMPL])], comments=comments)
    assert needs(decide, s).gate is False
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.prompt[0]) == ("E6", "pr_review")
    assert (d.prompt[1].round, d.prompt[1].head_sha, d.prompt[1].pr_url) == (1, HEAD, PR_URL)
    assert assemble(d)


@pytest.mark.rule("E6")
def test_e06_no_prompt_since_label_posts_it_fixing() -> None:
    history, comments, _ = story(impl_step(), review_step(CHANGES))
    s = xsnap([FIX], history=[*history, prog(60, add=[FIX], remove=[CR])], comments=comments)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.prompt[0], d.prompt[1].round, d.prompt[1].findings) == ("E6", "fix", 1, (f(1),))
    assert assemble(d)


@pytest.mark.rule("E6")
def test_e06_human_set_label_posts_its_prompt_after_the_session_ends() -> None:
    history, comments, _ = story(impl_step(), review_step(xsession("active")))
    s_running = xsnap([FIX], history=[*history, human(500, add=[FIX], remove=[CR])], comments=comments)
    d = decide(s_running)
    assert (d.row, d.reason) == ("wait", "C2_UNFINISHED")  # E17: the stopped session first ends
    history, comments, _ = story(impl_step(), review_step(CHANGES))
    s_done = xsnap([FIX], history=[*history, human(500, add=[FIX], remove=[CR])], comments=comments)
    d = decide(s_done, gh=gh_view(happy_store()))
    assert (d.row, d.prompt[0], d.prompt[1].round) == ("E6", "fix", 1)


@pytest.mark.rule("E6")
def test_e06_kind_mismatch_reposts() -> None:
    # the label says code_review but the newest prompt is an implement prompt (written later than the label)
    s = xsnap([CR], history=[prog(10, add=[CR])], comments=[xprompt("c1", "implement", 11, replied(impl_reply(), ended=20))])
    # no reply is read first: the label of the review wins
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.prompt[0]) == ("E6", "E6_KIND_MISMATCH", "pr_review")


@pytest.mark.rule("E6")
def test_e06_repairs_a_missing_send_back_comment() -> None:
    steps = rounds_steps(3)
    human_comment = lambda t: comment("hq", at(t), user_id=OTHER_HUMAN_ID, body="Also add a test.")
    inject = {
        len(steps): (
            [
                lambda t: prog(t, add=[NH], remove=[CR]),
                lambda t: pcomment("stop", t, "E10_ROUNDS_SEND_BACK_LEFT"),
                human_comment,
                lambda t: human(t, remove=[NH]),
                lambda t: prog(t, add=[FIX]),
            ],
            FIX,
        )
    }
    history, comments, current = story(*steps, inject=inject)
    s = xsnap([current], history=history, comments=comments)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.send_back, d.prompt[0], d.prompt[1].round) == ("E6", True, "fix", 4)
    assert [r.body for r in d.prompt[1].requests] == ["Also add a test."]
    # with the comment on the issue, only the prompt is missing
    sent = comment("sb", at(900), user_id=PROGRAM_ID, body=xp.SENT_BACK_LINE.format(extra=2) + "\nThe next fix prompt carries the request.")
    s2 = dataclasses.replace(s, comments=(*s.comments, sent))
    d2 = decide(s2, gh=gh_view(happy_store()))
    assert (d2.row, d2.send_back, d2.prompt[1].round) == ("E6", False, 4)


@pytest.mark.rule("E6", "E5")
def test_e06_after_e5_no_send_back_is_repaired() -> None:
    # a continuation (E19 after a Needs human) is not a send-back: nothing to repair
    history, comments, current = story(
        impl_step(), review_step(CHANGES),
        inject={2: ([lambda t: prog(t, add=[NH], remove=[CR]), lambda t: human(t, remove=[NH]), lambda t: prog(t, add=[FIX])], FIX)},
    )
    d = decide(xsnap([current], history=history, comments=comments), gh=gh_view(happy_store()))
    assert (d.row, d.send_back) == ("E6", False)


@pytest.mark.rule("E6", "E4_NO_PR")
def test_e06_no_pull_request_known_goes_to_a_person() -> None:
    s = xsnap([CR], history=[prog(10, add=[CR])])
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove) == ("E6", "E6_NO_PR", frozenset({NH}), frozenset({CR}))
    assert d.comment == ("E4_NO_PR", {"failed": "no pull request is known for this issue", "step": "review"})


@pytest.mark.rule("E6", "E24")
def test_e06_pr_not_open_is_e24_not_a_prompt() -> None:
    history, comments, _ = story(impl_step())
    s = xsnap([CR], history=[*history, prog(40, add=[CR], remove=[IMPL])], comments=comments)
    d = decide(s, gh=gh_view(store_with(state="closed", merged=True)))
    assert (d.row, d.comment) == ("E24", ("E24_PR_NOT_OPEN", {"state": "merged", "step": "review", "pr": "mi-bolt#431"}))


# --- label set by Pixi or taken over -----------------------------------------------------------------------


@pytest.mark.rule("E15", "E15_PIXI_MOVED")
def test_a_label_set_by_pixi_after_the_prompt_is_e15() -> None:
    history, comments, _ = story(impl_step())
    s = xsnap([CR], history=[*history, pixi(40, add=[CR], remove=[IMPL])], comments=comments)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.comment[0]) == ("E15", "E15_PIXI_MOVED", "E15_PIXI_MOVED")


@pytest.mark.rule("E6")
def test_pixi_moved_after_a_human_takeover_is_not_blamed_on_pixi() -> None:
    history, comments, _ = story(impl_step())
    s = xsnap([CR], history=[*history, pixi(40, add=[BUG]), human(41, add=[CR], remove=[IMPL])], comments=comments)
    assert decide(s, gh=gh_view(happy_store())).row == "E6"


@pytest.mark.no_rule("a running session waits: no transition")
def test_a_running_session_waits_whatever_else() -> None:
    s = issue(("implement", xsession("active")))
    assert decide(s) == ExecDecision(row="wait", reason="C2_UNFINISHED")
    s = issue(("implement", None))  # written, no session yet (and not yet 15 minutes old)
    assert decide(s, stamp=20).row == "wait"


# --- E7, E8 and the waits -----------------------------------------------------------------------------------------


def approve_issue(n_fix=0, **kw):
    return issue(*rounds_steps(n_fix, final="approve"), **kw)


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_yes_adds_would_merge_and_the_comment() -> None:
    s = approve_issue()
    assert needs(decide, s).gate is False or True
    need = needs(decide, s)
    assert need.gate is True
    d = decide(s, gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_YES")
    assert d.add == frozenset({AM, WOULD}) and d.remove == frozenset({CR})
    assert d.comment_text.startswith("mi-issue-forge: would have merged: yes\nNot a real merge: shadow mode")
    assert d.merge is None and d.prompt is None
    assert d.log_event == "mi_issue_forge_would_merge"
    assert d.log == {
        "issue": "BER-1", "repo": "mi-bolt", "pr": 431, "head_sha": HEAD, "would": True, "failed": [], "method": "merge",
    }


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_no_has_no_would_merge_label_and_names_the_failed_conditions() -> None:
    s = issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", risk="HIGH")))
    d = decide(s, gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason, d.add) == ("E8", "E8_SHADOW_NO", frozenset({AM}))
    assert "- risk: fail — Risk: HIGH" in d.comment_text
    assert d.log["failed"] == ["risk"] and d.log["would"] is False


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_missing_would_merge_label_still_comments() -> None:
    xl = dataclasses.replace(XL, would_merge=None)
    d = decide(approve_issue(), gh=gh_view(happy_store(), gate=True), xl=xl)
    assert d.add == frozenset({AM}) and d.comment_text.startswith("mi-issue-forge: would have merged: yes")


@pytest.mark.rule("E8", "E1", "D-4")
def test_e08_shadow_lists_non_blocking_findings_since_e1() -> None:
    steps = [
        impl_step(),
        review_step(review_reply("Changes requested", new=[finding(1), finding(2, "non-blocking", "-", "A title is not translated", "hu locale")])),
        fix_step(fix_reply([(1, "Fixed", "x")]), findings=(f(1),)),
        review_step(review_reply("Approve", [(1, "Resolved", "ok")]), round=2, next_finding=3,
                    previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),)),
    ]
    d = decide(issue(*steps), gh=gh_view(happy_store(), gate=True))
    assert d.comment_text.endswith("Non-blocking findings:\n- F2 [non-blocking] - — A title is not translated — Evidence: hu locale")
    assert "- rounds: pass — approved after 1 fix round (limit 3), not sent back" in d.comment_text


@pytest.mark.rule("E8", "D-4")
def test_e08_auto_merge_off_without_shadow_goes_at_once() -> None:
    cfg = with_cfg(auto_merge_shadow=False)
    d = decide(approve_issue(), cfg=cfg)  # no GitHub read at all
    assert (d.row, d.add, d.remove) == ("E8", frozenset({AM}), frozenset({CR}))
    code, params = d.comment
    assert code == "E8_NOT_MERGED" and params["failed"] == "auto_merge: AUTO_MERGE is False"
    assert params["pr_url"] == PR_URL and params["non_blocking"] == "- None"
    assert d.merge is None and d.comment_text is None


@pytest.mark.rule("E7", "D-3")
def test_e07_merges_in_real_mode_with_the_reviewed_head() -> None:
    cfg = with_cfg(auto_merge=True)
    d = decide(approve_issue(), cfg=cfg, gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason) == ("E7", "E7_MERGE")
    assert d.merge == ("mi-bolt", 431, HEAD)
    # J1: pixi-execute goes with the working label, in the one write
    assert d.add == frozenset({AUTO, POST}) and d.remove == frozenset({CR, EXE})
    code, params = d.comment
    assert code == "E7_MERGED" and params["method"] == "merge" and "sha" not in params  # the PUT answers with it
    assert "- ci: pass — 3 GitHub Actions runs" in params["conditions"] and "- auto_merge: pass" in params["conditions"]
    assert params["risk_basis"].startswith("- `+ width: 100%;`")
    assert d.log_event is None


@pytest.mark.rule("E7", "E8")
def test_e07_a_failed_put_becomes_e8_with_the_github_message() -> None:
    cfg = with_cfg(auto_merge=True)
    d = decide(approve_issue(), cfg=cfg, gh=gh_view(happy_store(), gate=True))
    e8 = xl_mod.e8_after_failed_put(d, 409, "Head branch was modified. Review and try the merge again.")
    assert (e8.row, e8.add, e8.remove, e8.merge) == ("E8", frozenset({AM}), frozenset({CR}), None)
    assert e8.comment[0] == "E8_NOT_MERGED"
    assert e8.comment[1]["failed"] == "merge call returned 409: Head branch was modified. Review and try the merge again."
    assert WOULD not in e8.add


@pytest.mark.rule("E8")
def test_e08_a_failed_condition_in_real_mode_names_it() -> None:
    cfg = with_cfg(auto_merge=True)
    s = issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", risk="HIGH")))
    d = decide(s, cfg=cfg, gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.merge) == ("E8", None)
    assert d.comment[1]["failed"] == "risk: Risk: HIGH"


@pytest.mark.rule("E7")
def test_e07_idempotent_when_already_merged_with_head_sha() -> None:
    cfg = with_cfg(auto_merge=True)
    store = happy_store()
    raw = store.prs[("mi-bolt", 431)]
    raw.update(state="closed", merged=True, merge_commit_sha="6" * 40, merged_by={"login": store.login})
    s = approve_issue()
    need = needs(decide, s, cfg=cfg, gh=gh_view(store, gate=True))
    assert need.viewer is True
    d = decide(s, cfg=cfg, gh=gh_view(store, gate=True, viewer=True))
    assert (d.row, d.reason, d.merge) == ("E7", "E7_ALREADY_MERGED", None)
    assert d.add == frozenset({AUTO, POST}) and d.comment[1]["sha"] == "6" * 40


@pytest.mark.rule("E7", "D-11")
def test_e07_not_idempotent_when_a_person_merged() -> None:
    cfg = with_cfg(auto_merge=True)
    store = happy_store()
    store.prs[("mi-bolt", 431)].update(state="closed", merged=True, merged_by={"login": "eggp"})
    d = decide(approve_issue(), cfg=cfg, gh=gh_view(store, gate=True, viewer=True))
    assert (d.row, d.merge) == ("E8", None)  # the gate fails: the pull request is not open
    assert "head_and_mergeable" in d.comment[1]["failed"]


@pytest.mark.rule("E7")
def test_e07_not_idempotent_when_the_head_moved_after_the_merge() -> None:
    cfg = with_cfg(auto_merge=True)
    store = happy_store()
    store.prs[("mi-bolt", 431)].update(state="closed", merged=True, merged_by={"login": store.login})
    store.prs[("mi-bolt", 431)]["head"]["sha"] = OTHER_HEAD
    assert decide(approve_issue(), cfg=cfg, gh=gh_view(store, gate=True, viewer=True)).row == "E8"


@pytest.mark.rule("E7", "D-4")
def test_the_merge_intent_exists_only_in_real_mode() -> None:
    for cfg in (CFG, with_cfg(auto_merge_shadow=False), with_cfg(auto_merge_shadow=False, auto_merge=False)):
        d = decide(approve_issue(), cfg=cfg, gh=gh_view(happy_store(), gate=True))
        assert d.merge is None and d.fallback is None, cfg.auto_merge_shadow
    assert decide(approve_issue(), cfg=with_cfg(auto_merge=True), gh=gh_view(happy_store(), gate=True)).merge is not None


@pytest.mark.rule("E7", "D-25")
def test_e07_e08_wait_for_a_running_workflow_run_then_fail_after_60_min() -> None:
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    s = approve_issue()
    ended = view(s).p.session.ended_at
    d = decide(s, gh=gh_view(store, gate=True), now=ended + timedelta(minutes=5))
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == ("wait", "E7_WAIT_CI", frozenset(), frozenset(), None, None)
    d = decide(s, gh=gh_view(store, gate=True), now=ended + timedelta(seconds=CFG.ci_wait_max_seconds))
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_NO")
    assert "ci: fail — " in d.comment_text and "after 60 min" in d.comment_text


@pytest.mark.rule("E7")
def test_e07_e08_wait_for_mergeable_null_then_fail() -> None:
    store = happy_store()
    store.add_pr("mi-bolt", 431, "s2_derived_pr_mergeable_null.json", "s2_derived_files_clean.json", "s2_gh_runs_mibolt424.json")
    s = approve_issue()
    ended = view(s).p.session.ended_at
    assert decide(s, gh=gh_view(store, gate=True), now=ended + timedelta(minutes=1)).reason == "E7_WAIT_MERGEABLE"
    d = decide(s, gh=gh_view(store, gate=True), now=ended + timedelta(hours=2))
    assert d.row == "E8" and "mergeable still unknown after 60 min" in d.comment_text


@pytest.mark.rule("E7_E8_WAIT", "E8")
def test_the_wait_is_measured_from_the_end_of_the_review_session() -> None:
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    s = approve_issue()
    # a session without endedAt falls back to the prompt's creation
    p = view(s).p
    bare = dataclasses.replace(
        s, comments=tuple(dataclasses.replace(c, session=dataclasses.replace(c.session, ended_at=None)) if c.id == p.comment.id else c for c in s.comments)
    )
    d = decide(bare, gh=gh_view(store, gate=True), now=p.created_at + timedelta(minutes=10))
    assert d.reason == "E7_WAIT_CI"
    d = decide(bare, gh=gh_view(store, gate=True), now=p.created_at + timedelta(minutes=61))
    assert d.row == "E8"


@pytest.mark.rule("E4", "E4_NO_PR")
def test_a_vanished_pull_request_on_approve_is_e4() -> None:
    with pytest.raises(NeedGitHub):  # a view of another pull request is no answer
        decide(approve_issue(), gh=gh_view(happy_store(), "mi-bolt", 999))
    gone = GhView("mi-bolt", 431, None)
    d = decide(approve_issue(), gh=gone)
    assert (d.row, d.comment[0]) == ("E4", "E4_NO_PR")
    assert d.comment[1] == {
        "failed": "pull request mi-bolt#431 was not found on GitHub (the repository is readable)", "step": "merge check",
    }


# --- E9 - E13 ------------------------------------------------------------------------------------------------------


@pytest.mark.rule("E9", "D-6")
def test_e09_fix_round_n_with_open_blocking_only() -> None:
    s = issue(impl_step(), review_step(CHANGES))
    need = needs(decide, s)
    assert need.gate is False
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.add, d.remove) == ("E9", frozenset({FIX}), frozenset({CR}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url, ctx.preview) == ("fix", 1, PR_URL, PREVIEW)
    assert ctx.findings == (f(1),)
    assert assemble(d)
    # round 3 after two finished fixes
    d = decide(issue(*rounds_steps(2)), gh=gh_view(happy_store()))
    assert (d.row, d.prompt[1].round, [x.id for x in d.prompt[1].findings]) == ("E9", 3, [3])


@pytest.mark.rule("E9")
def test_e09_non_blocking_never_sent() -> None:
    d = decide(issue(impl_step(), review_step(CHANGES)), gh=gh_view(happy_store()))
    assert [x.id for x in d.prompt[1].findings] == [1]
    body = assemble(d)
    assert "F2" not in body and "not translated" not in body


@pytest.mark.rule("E9")
def test_e09_with_a_resolved_finding_carries_the_still_open_ones() -> None:
    steps = [
        impl_step(),
        review_step(review_reply("Changes requested", new=[finding(1), finding(2)])),
        fix_step(fix_reply([(1, "Fixed", "x"), (2, "Fixed", "y")]), findings=(f(1), f(2))),
        review_step(
            review_reply("Changes requested", [(1, "Resolved", "ok"), (2, "Open", "still broken")], [finding(3)]),
            round=2, next_finding=3,
            previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"), xp.PrevFinding(f(2), "Fixed", "y")),
        ),
    ]
    d = decide(issue(*steps), gh=gh_view(happy_store()))
    assert [x.id for x in d.prompt[1].findings] == [2, 3] and d.prompt[1].round == 2


@pytest.mark.rule("E9", "E24")
def test_e09_pr_not_open_is_e24() -> None:
    s = issue(impl_step(), review_step(CHANGES))
    for patch, state in (({"state": "closed"}, "closed"), ({"state": "closed", "merged": True}, "merged")):
        d = decide(s, gh=gh_view(store_with(**patch)))
        assert (d.row, d.add, d.remove, d.prompt) == ("E24", frozenset({NH}), frozenset({CR}), None)
        assert d.comment == ("E24_PR_NOT_OPEN", {"state": state, "step": "fix", "pr": "mi-bolt#431"})
    assert decide(s, gh=GhView("mi-bolt", 431, None)).comment[1]["state"] == "closed"  # 404


@pytest.mark.rule("E10", "D-13")
def test_e10_after_round_3() -> None:
    s = issue(*rounds_steps(3))
    d = decide(s)  # the budget is spent: no GitHub read
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E10", "E10_ROUNDS_SEND_BACK_LEFT", frozenset({NH}), frozenset({CR}), None)
    code, params = d.comment
    assert code == xl_mod.BUDGET_STOP_CODE == "E10_ROUNDS_SEND_BACK_LEFT"
    assert params["rounds"] == 3 and params["extra"] == 2 and params["pr"] == "mi-bolt#431"
    assert params["findings"] == "- F4 [blocking] frontend/src/cart/CartButton.tsx:42 — The checkout button overflows the card — Evidence: Chrome at 360x740 on the preview"
    text = xp.exec_program_text(code, "en", **params)
    assert text.startswith("mi-issue-forge: the fix rounds are used up.\n\nWhat happened: after 3 fix rounds, pull request mi-bolt#431")


@pytest.mark.rule("E9", "D-13")
def test_e09_is_still_open_at_round_three() -> None:
    assert decide(issue(*rounds_steps(2)), gh=gh_view(happy_store())).row == "E9"
    assert decide(issue(*rounds_steps(3))).row == "E10"
    cfg = with_cfg(max_rounds=4)
    assert decide(issue(*rounds_steps(3)), cfg=cfg, gh=gh_view(happy_store())).row == "E9"


def sent_back_issue(n_extra_rounds, final="changes"):
    """E10 after round 3, a send-back, then ``n_extra_rounds`` more (fix r, review r+1)."""
    steps = rounds_steps(3)
    sb = lambda t: comment("sbk", at(t), user_id=PROGRAM_ID, body=xp.SENT_BACK_LINE.format(extra=2) + "\nThe next fix prompt carries the request.")
    inject = {
        len(steps): (
            [
                lambda t: prog(t, add=[NH], remove=[CR]),
                lambda t: comment("hq", at(t), user_id=OTHER_HUMAN_ID, body="Please also cover the empty cart."),
                lambda t: human(t, remove=[NH]),
                lambda t: prog(t, add=[FIX]),
                sb,
            ],
            FIX,
        )
    }
    for r in range(4, 4 + n_extra_rounds):
        req = r == 4
        steps.append(("fix", fix_reply([(r, "Fixed", "x")] + ([("Request", "Fixed", "covered")] if req else [])),
                      ctx_for("fix", round=r, findings=(f(r),), requests=(xp.Request("a person", at(0).date().isoformat(), "Please also cover the empty cart."),))))
        last = r == 3 + n_extra_rounds and final == "approve"
        reply = review_reply("Approve", [(r, "Resolved", "ok")]) if last else review_reply("Changes requested", [(r, "Resolved", "ok")], [finding(r + 1)])
        steps.append(review_step(reply, round=r + 1, next_finding=r + 1, previous_findings=(xp.PrevFinding(f(r), "Fixed", "x"),)))
    history, comments, current = story(*steps, inject=inject)
    return xsnap([current], history=history, comments=comments)


@pytest.mark.rule("E11", "D-13")
def test_the_send_back_widens_the_budget_by_extra_rounds_once() -> None:
    s = sent_back_issue(2)
    v = view(s)
    assert v.rounds_used == 5 and v.budget == 5
    d = decide(s)
    assert (d.row, d.reason) == ("E11", "E11_MANUAL_ONLY")


@pytest.mark.rule("E11", "D-13")
def test_e11_after_send_back_rounds() -> None:
    d = decide(sent_back_issue(2))
    assert (d.add, d.remove, d.prompt) == (frozenset({MO}), frozenset({CR}), None)
    assert d.comment[0] == "E11_MANUAL_ONLY" and "F6 [blocking]" in d.comment[1]["findings"]
    assert xp.exec_program_text(*d.comment[:1], "en", **d.comment[1]).endswith("and remove pixi-execute.")
    assert d.comment[1]["pr"] == "mi-bolt#431"


@pytest.mark.rule("E11", "E10", "D-13")
def test_after_the_send_back_one_more_fix_is_still_inside_the_budget() -> None:
    # fix 4 done, review 5 asks for changes: round 5 still fits (3 + 2)
    d = decide(sent_back_issue(1), gh=gh_view(happy_store()))
    assert (d.row, d.prompt[0], d.prompt[1].round) == ("E9", "fix", 5)
    assert [r.body for r in d.prompt[1].requests] == ["Please also cover the empty cart."]  # in every later prompt
    assert assemble(d)


@pytest.mark.rule("E8", "D-4")
def test_an_approve_after_a_send_back_waits_at_awaiting_merge_with_a_no() -> None:
    s = sent_back_issue(1, final="approve")
    d = decide(s, gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason, d.add) == ("E8", "E8_SHADOW_NO", frozenset({AM}))  # no WOULD label
    assert "- rounds: fail — sent back once: no automatic merge" in d.comment_text


@pytest.mark.rule("E12")
def test_e12_review_needs_human() -> None:
    d = decide(issue(impl_step(), review_step(review_reply("Needs human", blocked="the preview needs a login"))))
    assert (d.row, d.add, d.remove, d.comment) == ("E12", frozenset({NH}), frozenset({CR}), None)


@pytest.mark.rule("E13", "D-6")
def test_e13_next_review_carries_fix_answers() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "wrapped the label")], preview=PREVIEW), findings=(f(1),))]
    s = issue(*steps)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.add, d.remove) == ("E13", frozenset({CR}), frozenset({FIX}))
    kind, ctx = d.prompt
    assert kind == "pr_review" and (ctx.round, ctx.head_sha, ctx.next_finding, ctx.preview) == (2, HEAD, 3, PREVIEW)
    assert [(p.finding.id, p.fix_status, p.fix_note) for p in ctx.previous_findings] == [(1, "Fixed", "wrapped the label")]
    assert assemble(d)


@pytest.mark.rule("E13")
def test_e13_head_sha_is_read_now() -> None:
    store = happy_store()
    store.prs[("mi-bolt", 431)]["head"]["sha"] = OTHER_HEAD
    d = decide(issue(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),))), gh=gh_view(store))
    assert d.prompt[1].head_sha == OTHER_HEAD


@pytest.mark.rule("E13")
def test_e13_the_fix_preview_is_the_next_reviews() -> None:
    s = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply(preview="https://bolt-pr-431b.mimukodik.hu"), findings=(f(1),)))
    assert decide(s, gh=gh_view(happy_store())).prompt[1].preview == "https://bolt-pr-431b.mimukodik.hu"


@pytest.mark.rule("E13", "E15_UNREADABLE")
def test_e13_a_request_answer_is_required_exactly_when_the_prompt_had_one() -> None:
    req = xp.Request("a person", "2026-10-20", "Cover the empty cart.")
    good = issue(impl_step(), review_step(CHANGES),
                 fix_step(fix_reply([(1, "Fixed", "x"), ("Request", "Fixed", "covered")]), findings=(f(1),), requests=(req,)))
    assert decide(good, gh=gh_view(happy_store())).row == "E13"
    missing = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "x")]), findings=(f(1),), requests=(req,)))
    assert decide(missing).reason == "E15_UNREADABLE"


# --- E14, E15 -----------------------------------------------------------------------------------------------------------


def errored(kind, ctx=None, body="Pixi stopped: silence timeout", sid="e"):
    return (kind, xsession("error", body=body, sid=sid), *([ctx] if ctx else []))


@pytest.mark.rule("E14")
def test_e14_first_and_second_error_repost_same_round_implement() -> None:
    for n in (1, 2):
        s = issue(*[errored("implement", sid=f"e{i}") for i in range(n)])
        d = decide(s)
        assert (d.row, d.reason, d.add, d.remove, d.send_back) == ("E14", "E14_RETRY", frozenset(), frozenset(), False)
        assert d.prompt == ("implement", xp.ExecContext(kind="implement"))


@pytest.mark.rule("E14")
def test_e14_first_and_second_error_repost_same_round_review_and_fix() -> None:
    rctx = ctx_for("pr_review", round=1)
    s = issue(impl_step(), errored("pr_review", rctx))
    store = happy_store()
    store.prs[("mi-bolt", 431)]["head"]["sha"] = OTHER_HEAD  # the head moved in between: the only change
    d = decide(s, gh=gh_view(store))
    assert (d.row, d.prompt[0], d.prompt[1].round, d.prompt[1].head_sha) == ("E14", "pr_review", 1, OTHER_HEAD)
    s = issue(impl_step(), review_step(CHANGES), errored("fix", ctx_for("fix", round=1, findings=(f(1),))))
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.prompt[0], d.prompt[1].round, d.prompt[1].findings) == ("E14", "fix", 1, (f(1),))


@pytest.mark.rule("E14")
def test_e14_a_retry_after_a_continued_round_keeps_the_failed_round() -> None:
    # two errored runs of fix round 2 after a finished round 1: the retry is round 2, not 3
    steps = [*rounds_steps(1), errored("fix", ctx_for("fix", round=2, findings=(f(2),)), sid="a")]
    d = decide(issue(*steps), gh=gh_view(happy_store()))
    assert (d.row, d.prompt[1].round) == ("E14", 2)


@pytest.mark.rule("E14")
def test_e14_no_session_15_min_is_an_error() -> None:
    s = issue(("implement", None))
    prompt_at = view(s).p.created_at
    assert decide(s, stamp=(prompt_at - at(0)).total_seconds() + 899).reason == "C2_UNFINISHED"
    d = decide(s, stamp=(prompt_at - at(0)).total_seconds() + 900)
    assert (d.row, d.reason) == ("E14", "E14_RETRY")


@pytest.mark.rule("E14", "E24")
def test_e14_pr_not_open_on_retry_is_e24() -> None:
    s = issue(impl_step(), review_step(CHANGES), errored("fix", ctx_for("fix", round=1, findings=(f(1),))))
    assert decide(s, gh=gh_view(store_with(state="closed", merged=True))).comment[1] == {"state": "merged", "step": "fix", "pr": "mi-bolt#431"}


@pytest.mark.rule("E15", "E15_THIRD_ERROR")
def test_e15_third_error() -> None:
    s = issue(*[errored("implement", sid=f"e{i}") for i in range(3)])
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove) == ("E15", "E15_THIRD_ERROR", frozenset({NH}), frozenset({IMPL}))
    assert d.comment == ("E15_THIRD_ERROR", {"runs": 3, "step": "implement"})
    assert xp.exec_program_text(*d.comment[:1], "en", **d.comment[1]).startswith("mi-issue-forge: Pixi's run failed 3 times in the implement step")


@pytest.mark.rule("E15")
def test_e15_errors_of_a_finished_step_do_not_count_against_the_next_one() -> None:
    s = issue(errored("implement", sid="a"), errored("implement", sid="b"), impl_step(), review_step(CHANGES),
              errored("fix", ctx_for("fix", round=1, findings=(f(1),)), sid="c"))
    assert decide(s, gh=gh_view(happy_store())).row == "E14"


@pytest.mark.rule("E15", "E15_RUN_LIMIT")
def test_e15_run_limit_has_no_retry() -> None:
    s = issue(errored("implement", body=RUN_LIMIT_BODY))
    assert decide(s).reason == "E15_RUN_LIMIT"


@pytest.mark.rule("E15", "E15_TOO_MANY_ACTIVITIES", "D-15")
def test_e15_too_many_activities() -> None:
    s = issue(("implement", xsession("too_many")))
    d = decide(s)
    assert (d.row, d.reason, d.comment) == ("E15", "E15_TOO_MANY_ACTIVITIES", ("E15_TOO_MANY_ACTIVITIES", {"step": "implement"}))


@pytest.mark.rule("E15", "E15_PIXI_MOVED", "D-14")
def test_e15_pixi_moved_a_label() -> None:
    s = issue(impl_step(), extra_history=[pixi(500, add=[BUG])])
    assert decide(s).reason == "E15_PIXI_MOVED"


@pytest.mark.rule("E15")
def test_e15_started_state_by_pixi_is_allowed() -> None:
    s = issue(impl_step(), extra_history=[pixi(500, to_state="started")])
    assert decide(s, gh=gh_view(happy_store())).row == "E3"  # In Progress / In Review: the spec allows them


@pytest.mark.rule("E15", "E15_PIXI_MOVED", "D-14")
def test_e15_done_by_pixi() -> None:
    s = issue(impl_step(), state="completed", extra_history=[pixi(500, to_state="completed")])
    d = decide(s)
    assert (d.row, d.reason) == ("E15", "E15_PIXI_MOVED")  # not an E18: Pixi moved it, and it is not a takeover
    s = issue(impl_step(), state="backlog", extra_history=[pixi(500, to_state="backlog")])
    assert decide(s).reason == "E15_PIXI_MOVED"


@pytest.mark.rule("E15", "E15_QUESTION")
def test_e15_question() -> None:
    d = decide(issue(("implement", xsession("awaitingInput", body="Which repo?", kind="elicitation"))))
    assert (d.row, d.reason) == ("E15", "E15_QUESTION")


@pytest.mark.rule("E15", "E15_STOPPED")
def test_e15_stopped() -> None:
    d = decide(issue(("implement", "Stopped on request.")))
    assert (d.row, d.reason) == ("E15", "E15_STOPPED")


@pytest.mark.rule("E15", "E15_TRUNCATED")
def test_e15_truncated() -> None:
    body = "PR: " + PR_URL + "\nPreview: " + PREVIEW + "\n" + "x" * 100 + "\n[truncated]"
    assert decide(issue(("implement", body))).reason == "E15_TRUNCATED"


@pytest.mark.rule("E15", "E15_WRONG_STEP", "E15_UNREADABLE")
def test_e15_unreadable_and_wrong_step() -> None:
    d = decide(issue(("implement", "I opened a pull request.")))
    assert (d.reason, d.comment) == (
        "E15_UNREADABLE", ("E15_UNREADABLE", {"expected": "PR: and Preview:, or Needs human:", "step": "implement"})
    )
    d = decide(issue(("implement", review_reply("Approve"))))
    assert (d.reason, d.comment) == (
        "E15_WRONG_STEP", ("E15_WRONG_STEP", {"expected": "PR: and Preview:, or Needs human:", "step": "implement"})
    )
    d = decide(issue(impl_step(), ("pr_review", impl_reply(), ctx_for("pr_review"))))
    assert (d.reason, d.comment[1]) == ("E15_WRONG_STEP", {"expected": "Verdict:", "step": "review"})
    d = decide(issue(impl_step(), review_step(CHANGES), ("fix", review_reply("Approve"), ctx_for("fix", findings=(f(1),)))))
    assert d.reason == "E15_WRONG_STEP"


@pytest.mark.rule("E15", "E15_UNREADABLE")
def test_e15_a_reply_is_checked_against_its_own_prompt_not_a_recomputation() -> None:
    # the review prompt passed finding 1, the reply lists finding 2: unreadable
    steps = [
        impl_step(), review_step(CHANGES),
        fix_step(fix_reply(), findings=(f(1),)),
        review_step(review_reply("Approve", [(2, "Resolved", "ok")]), round=2, next_finding=3,
                    previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),)),
    ]
    assert decide(issue(*steps)).reason == "E15_UNREADABLE"


@pytest.mark.rule(
    "E15",
    "E15_THIRD_ERROR",
    "E15_RUN_LIMIT",
    "E15_PIXI_MOVED",
    "E15_QUESTION",
    "E15_STOPPED",
    "E15_TOO_MANY_ACTIVITIES",
    "E15_TRUNCATED",
    "E15_UNREADABLE",
    "E15_WRONG_STEP",
)
def test_every_e15_code_has_a_text_in_both_languages() -> None:
    codes = [c for c in xp.EXEC_TEXTS["en"] if c.startswith("E15_")]
    reasons = {
        "E15_THIRD_ERROR", "E15_RUN_LIMIT", "E15_TOO_MANY_ACTIVITIES", "E15_PIXI_MOVED", "E15_QUESTION",
        "E15_STOPPED", "E15_TRUNCATED", "E15_UNREADABLE", "E15_WRONG_STEP",
    }
    assert set(codes) == reasons and set(xp.EXEC_TEXTS["hu"]) >= reasons


# =========================================================================================================
# E16, E17, E18: skip, execute removed, a person takes over
# =========================================================================================================


def at_label(label, **kw):
    """An issue that holds ``label`` of stage 2, in a shape that is right for it."""
    if label == IMPL:
        return issue(("implement", xsession("active")), **kw)
    if label == CR:
        return issue(impl_step(), ("pr_review", xsession("active"), ctx_for("pr_review")), **kw)
    if label == FIX:
        return issue(impl_step(), review_step(CHANGES), ("fix", xsession("active"), ctx_for("fix", findings=(f(1),))), **kw)
    if label == AM:
        return issue(*rounds_steps(0, "approve"), gate=AM, **kw)
    if label == NH:
        return issue(impl_step("Needs human: blocked"), gate=NH, **kw)
    raise AssertionError(label)


@pytest.mark.rule("E16")
@pytest.mark.parametrize("label", [IMPL, CR, FIX, AM, NH])
@pytest.mark.parametrize("how", ["skip", "no_execute"])
def test_e16_skip_and_execute_removed(label, how) -> None:
    kwargs = {"labels": [SKIP]} if how == "skip" else {"execute": False}
    d = decide(at_label(label, **kwargs))
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == (
        "E16", "E16_SKIP_OR_EXECUTE", frozenset(), frozenset({label}), None, None
    )  # also while the session is unfinished; the pull request is not touched


@pytest.mark.rule("E16")
def test_e16_leaves_a_stage1_leftover_needs_human() -> None:
    s = xsnap([NH, SKIP], state="unstarted", history=[prog(1, add=[NH]), human(2, to_state="unstarted", from_state="triage")])
    assert decide(s).reason == "leftover_needs_human"
    s = xsnap([NH], state="unstarted", history=[prog(1, add=[NH]), human(2, to_state="unstarted", from_state="triage")], execute=False)
    assert decide(s).reason == "not_stage2"  # no pixi-execute and no stage-2 prompt: it is not stage 2's at all


@pytest.mark.rule("E16")
def test_e16_takes_its_own_needs_human_off() -> None:
    d = decide(at_label(NH, labels=[SKIP]))
    assert (d.row, d.remove) == ("E16", frozenset({NH}))


@pytest.mark.rule("E16")
def test_e16_does_not_touch_the_finals() -> None:
    for final in (MO, AUTO):
        assert decide(xsnap([final, SKIP])).reason == "final_label"
        assert decide(xsnap([final], execute=False)).reason == "final_label"


@pytest.mark.rule("E18")
@pytest.mark.parametrize("state", ["completed", "canceled", "duplicate", "backlog", "triage"])
@pytest.mark.parametrize("label", [IMPL, CR, AM, NH])
def test_e18_closed_or_backlog_removes(label, state) -> None:
    s = at_label(label, state=state, extra_history=[human(700, to_state=state)])
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == (
        "E18", "E18_TAKEOVER_STATE", frozenset(), frozenset({label}), None, None
    )


@pytest.mark.rule("E18")
def test_e18_a_move_to_a_started_or_unstarted_state_is_not_a_takeover() -> None:
    for state in ("started", "unstarted"):
        s = at_label(IMPL, state=state, extra_history=[human(700, to_state=state)])
        assert decide(s).row == "wait"  # Pixi goes on


@pytest.mark.rule("E18", "E15_PIXI_MOVED", "D-14")
def test_e18_by_pixi_is_not_a_takeover() -> None:
    s = issue(impl_step(), state="backlog", extra_history=[pixi(700, to_state="backlog")])
    assert decide(s).reason == "E15_PIXI_MOVED"


@pytest.mark.rule("E18")
def test_e18_not_for_auto_merged_or_manual_only() -> None:
    for final in (MO, AUTO):
        assert decide(xsnap([final], state="completed", history=[human(5, to_state="completed")])).reason == "final_label"


@pytest.mark.rule("E18")
def test_e18_leaves_a_stage1_leftover_needs_human() -> None:
    for state in ("backlog", "triage", "completed"):
        s = xsnap([NH], state=state, history=[prog(1, add=[NH]), human(5, to_state=state)])
        assert decide(s).reason in ("leftover_needs_human", "not_stage2"), state


@pytest.mark.rule("E18")
def test_e18_triage_with_a_stage_2_needs_human_that_stage_2_put_is_taken_off() -> None:
    s = at_label(NH, state="triage", extra_history=[human(700, to_state="triage")])
    assert decide(s).row == "E18"


@pytest.mark.rule("E18")
def test_e18_wins_over_an_unfinished_session_and_an_odd_label_order() -> None:
    s = at_label(CR, state="canceled", extra_history=[human(700, to_state="canceled")])
    assert decide(s).row == "E18"


@pytest.mark.rule("E15", "E15_PIXI_MOVED", "D-14")
def test_pixi_moving_the_issue_to_triage_is_an_illegal_move_e15() -> None:
    """BER-980 M4 (user 2026-10-20): Pixi putting the issue into Triage is E15_PIXI_MOVED, like Done or Canceled;
    it is no takeover (E18) and no longer a silent no-op. A working label waits for the session first."""
    assert "triage" in xl_mod.PIXI_FORBIDDEN_STATE_TYPES
    history, comments, _ = story(impl_step())
    s = xsnap([IMPL], state="triage", history=[*history, pixi(500, to_state="triage")], comments=comments)
    d = decide(s)
    assert (d.row, d.reason, d.add, d.remove) == ("E15", "E15_PIXI_MOVED", frozenset({NH}), frozenset({IMPL}))
    assert d.comment == ("E15_PIXI_MOVED", {"step": "implement"})
    running = xsnap([IMPL], state="triage", history=[prog(10, add=[IMPL]), pixi(500, to_state="triage")],
                    comments=[xprompt("c1", "implement", 11, xsession("active"))])
    assert (decide(running).row, decide(running).reason) == ("wait", "C2_UNFINISHED")
    # a person's own move to Triage stays a takeover (D-5)
    own = xsnap([IMPL], state="triage", history=[*history, human(500, to_state="triage")], comments=comments)
    assert decide(own).row == "E18"


@pytest.mark.rule("E15", "E15_PIXI_MOVED", "D-14")
def test_a_needs_human_gate_in_triage_after_pixi_moved_the_issue_is_left_to_stage_1() -> None:
    """After E15_PIXI_MOVED the issue sits in Triage with the stage-2 needs-human: stage 1 treats it as its human
    gate (case13_gate); stage 2 leaves the move alone (it was Pixi's, so no E18) and only waits."""
    history, comments, _ = story(impl_step())
    s = xsnap([NH], state="triage", history=[*history, pixi(500, to_state="triage"), prog(520, add=[NH], remove=[IMPL])],
              comments=[*comments, pcomment("mv", 521, "E15_PIXI_MOVED", step="implement")])
    d = decide(s)
    assert (d.row, d.reason) == ("noop", "gate_needs_human")


@pytest.mark.rule("E17")
def test_e17_a_gate_label_set_by_a_person_is_left_alone() -> None:
    history, comments, _ = story(impl_step(), review_step(APPROVE))
    s = xsnap([AM], history=[*history, human(500, add=[AM], remove=[CR])], comments=comments)
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason) == ("noop", "gate_waiting")


@pytest.mark.rule("E17")
def test_e17_a_working_label_changed_by_a_person_during_the_run_waits_then_posts() -> None:
    history, comments, _ = story(impl_step(), ("pr_review", xsession("active"), ctx_for("pr_review")))
    s = xsnap([IMPL], history=[*history, human(500, add=[IMPL], remove=[CR])], comments=comments)
    assert decide(s).row == "wait"
    s2 = dataclasses.replace(s, comments=tuple(
        dataclasses.replace(c, session=xsession("complete", body="Stopped on request.")) if c.id == "c2" else c for c in s.comments
    ))
    d = decide(s2)
    assert (d.row, d.reason, d.prompt[0]) == ("E6", "E6_NO_PROMPT_SINCE_LABEL", "implement")


@pytest.mark.rule("E17")
def test_e17_the_label_taken_off_is_a_takeover_not_a_stage_2_decision() -> None:
    history, comments, _ = story(impl_step(), ("pr_review", "Stopped on request.", ctx_for("pr_review")))
    s = xsnap([], history=[*history, human(500, remove=[CR])], comments=comments)
    assert decide(s).reason == "no_flow_label"
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "new"
    assert decide_start(dataclasses.replace(s, state_type="unstarted")).reason == "E1_E17_GUARD"


# --- the real actor shapes (probe 11.5) ----------------------------------------------------------------------


def real_history(key):
    """The entries of ``s2_history_<key>.json`` as the client reads them."""
    nodes = json.loads((FIXTURES / f"s2_history_{key}.json").read_text(encoding="utf-8"))["data"]["issue"]["history"]["nodes"]
    out = []
    for n in nodes:
        created = logic.parse_time(n["createdAt"])
        out.append(logic.HistoryEntry(
            id=n["id"], at=logic.parse_time(n["updatedAt"]) if n.get("updatedAt") else created, created_at=created,
            actor_id=(n.get("actor") or {}).get("id"), bot_actor_id=(n.get("botActor") or {}).get("id"),
            added=frozenset(n.get("addedLabelIds") or []), removed=frozenset(n.get("removedLabelIds") or []),
            to_state_type=(n.get("toState") or {}).get("type"), from_state_type=(n.get("fromState") or {}).get("type"),
        ))
    return sorted(out, key=lambda e: e.at)


def seconds(t):
    return (t - at(0)).total_seconds()


def run_on_real(key, until_state_entry, state):
    """A stage-2 run on a real issue: the program puts pixi-implementing and writes the prompt just
    before the real entry (``until_state_entry``: the move to In Review) happens; the entry is real."""
    entries = real_history(key)
    cut = next(e for e in entries if e.to_state_type == "started" and e.at >= until_state_entry)
    start = seconds(cut.at) - 3000
    stage_2 = [prog(start, add=[IMPL])]
    comments = [xprompt("c1", "implement", start + 1, replied(impl_reply(), ended=seconds(cut.at) + 60))]
    kept = [e for e in entries if e.at <= cut.at and e.at > at(start)]
    return xsnap([IMPL], state=state, history=[*stage_2, *kept], comments=comments, identifier="BER-1"), cut


@pytest.mark.rule("E3")
def test_real_ber973_in_review_by_the_pr_author_is_not_a_takeover() -> None:
    # 2026-10-19 18:52:23, Triage -> In Review, by a person (the PR author), the Linear GitHub automation
    entries = real_history("BER-973")
    cut = next(e for e in entries if e.from_state_type == "triage" and e.to_state_type == "started")
    assert xl_mod.actor_of(cut, CFG) == "human"  # indistinguishable from a person's own move
    s, _ = run_on_real("BER-973", cut.at, "started")
    prompt_at = view(s).p.created_at
    assert xl_mod.exec_takeover_after(s, prompt_at - timedelta(seconds=10), LABELS, XL, CFG) is None
    d = decide(s, gh=gh_view(happy_store()))
    assert d.row == "E3"  # Pixi is not stopped, nor is the label taken off


@pytest.mark.rule("E3")
def test_real_mim486_in_review_by_the_github_integration_is_not_a_takeover() -> None:
    # 2026-10-07 18:49:02, In Progress -> In Review, no actor, botActor {integration, github}
    entries = real_history("MIM-486")
    cut = next(e for e in entries if e.to_state_type == "started" and e.actor_id is None and e.bot_actor_id is not None)
    assert xl_mod.actor_of(cut, CFG) == "human"  # no actor: a person, as in stage 1
    s, _ = run_on_real("MIM-486", cut.at, "started")
    assert xl_mod.exec_takeover_after(s, at(0), LABELS, XL, CFG) is None
    assert decide(s, gh=gh_view(happy_store())).row == "E3"


@pytest.mark.rule("E3")
def test_real_mim505_in_progress_to_in_review_by_the_pr_author_is_not_a_takeover() -> None:
    entries = real_history("MIM-505")
    cut = next(e for e in entries if e.to_state_type == "started" and e.actor_id is not None)
    s, _ = run_on_real("MIM-505", cut.at, "started")
    assert decide(s, gh=gh_view(happy_store())).row == "E3"


@pytest.mark.rule("E18", "D-5")
def test_real_ber973_back_to_triage_by_a_person_is_a_takeover_d5() -> None:
    # 2026-10-19 19:25:24, In Review -> Triage, by a person (D-5: like Backlog)
    entries = real_history("BER-973")
    back = next(e for e in entries if e.to_state_type == "triage")
    assert xl_mod.actor_of(back, CFG) == "human"
    start = seconds(back.at) - 3000
    s = xsnap([IMPL], state="triage", history=[prog(start, add=[IMPL]), back],
              comments=[xprompt("c1", "implement", start + 1, xsession("active"))])
    assert xl_mod.exec_takeover_after(s, at(start + 1), LABELS, XL, CFG) == "closing"
    d = decide(s)
    assert (d.row, d.remove) == ("E18", frozenset({IMPL}))
    assert "triage" in xl_mod.EXEC_TAKEOVER_STATE_TYPES  # a person's move; Pixi's own move is E15 (M4)


@pytest.mark.rule("E18")
def test_real_mim486_done_by_a_person_is_a_takeover() -> None:
    entries = real_history("MIM-486")
    done = next(e for e in entries if e.to_state_type == "completed")
    s = xsnap([IMPL], state="completed", history=[prog(seconds(done.at) - 1000, add=[IMPL]), done],
              comments=[xprompt("c1", "implement", seconds(done.at) - 990, xsession("active"))])
    assert decide(s).row == "E18"


@pytest.mark.rule("E1", "D-2")
def test_real_ber978_stage1_finish_then_approval_is_the_d2_base() -> None:
    # The real BER-978: the program ends stage 1 with pixi-awaiting-approval in Triage. A person approves
    # it into Todo and puts pixi-execute on; the label stays (D-2). No stage-2 flow label: an E1.
    entries = real_history("BER-978")
    assert any(AWAITING_APPROVAL in e.added and xl_mod.actor_of(e, CFG) == "program" for e in entries)
    last = max(e.at for e in entries)
    approval = hist(seconds(last) + 600, OTHER_HUMAN_ID, to_state="unstarted")
    s = xsnap([AWAITING_APPROVAL, BUG], state="unstarted", history=[*entries, approval], identifier="BER-978")
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
    d = decide_start(s)
    assert (d.row, d.add, d.remove) == ("E1", frozenset({IMPL}), frozenset({AWAITING_APPROVAL}))


@pytest.mark.rule("E20")
def test_real_mim538_stays_in_review_after_the_merge_so_e20_decides_from_the_pull_request() -> None:
    entries = real_history("MIM-538")
    assert not any(e.to_state_type == "completed" for e in entries)  # no Done after the merge
    history, comments, _ = story(impl_step(), review_step(APPROVE), gate=AM)
    s = xsnap([AM], state="started", history=[*history, *entries], comments=comments, identifier="MIM-538")
    merged = happy_store()
    merged.prs[("mi-bolt", 431)].update(state="closed", merged=True)
    d = decide(s, gh=gh_view(merged))
    assert (d.row, d.remove) == ("E20", frozenset({AM, EXE}))  # J1


# =========================================================================================================
# E19, E20, E21, E22, E24: returning, merged, closed
# =========================================================================================================


def returned(*steps, gate=NH, comment_body="Please look again.", sent_back=False, state="started", stop=None, **kw):
    """An issue where a person took the gate label off and left a comment; no stage-2 label is on it.
    ``stop`` is the code of the program comment written right after the gate label (BER-980 M3: the E10
    budget stop marks the person's next removal as a send-back)."""
    history, comments, current = story(*steps, gate=gate)
    t = max(e.at for e in history)
    if stop:
        comments.append(pcomment("stop", seconds(t) + 1, stop))
    history.append(human(seconds(t) + 5, remove=[gate]))
    if comment_body:
        comments.append(comment("hq", t + timedelta(seconds=3), user_id=OTHER_HUMAN_ID, body=comment_body))
    return xsnap([], state=state, history=history, comments=comments, **kw)


@pytest.mark.rule("E19")
def test_e19_continuation_targets_no_pr() -> None:
    s = returned(impl_step("Needs human: no access to the repo"))
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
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
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) is None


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
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "E19"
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
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
    d = decide_start(s)
    assert (d.row, d.remove) == ("E1", frozenset({AWAITING_APPROVAL}))


@pytest.mark.rule("E1")
def test_a_human_removing_the_approval_label_is_not_returning() -> None:
    # the 13th case: approval = Todo and take pixi-awaiting-approval off. The removal is not a gate of stage 2.
    history = [prog(3, add=[AWAITING_APPROVAL]), human(4, remove=[AWAITING_APPROVAL], to_state="unstarted")]
    s = xsnap([], state="unstarted", history=history)
    assert xl_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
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
    assert not xl_mod._is_e2_continuation(s, LABELS, XL, eprompts(s), CFG)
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
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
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


def github_stopped_send_back(
    *stops, base=None, request="Please change the title.", answers=("Use the new copy too.",), via_label=False
):
    """BER-980 (c): a person sent the pull request back (a comment, awaiting_merge off) and the program stopped
    before the fix prompt, only because of a GitHub error (E25_*); the person then removes pixi-needs-human."""
    history, comments, _ = story(*rounds_steps(0, "approve"), gate=AM) if base is None else (list(base.history), list(base.comments), None)
    t = seconds(max(e.at for e in history))
    comments.append(comment("send-back", at(t + 3), user_id=OTHER_HUMAN_ID, body=request))
    history.append(human(t + 5, remove=[AM]))
    t += 10
    if via_label:
        # E21 applied (pixi-fixing on, SENT_BACK posted), the fix prompt was not; the next round's E6 hit the GitHub error
        history.append(prog(t, add=[FIX]))
        comments.append(pcomment("sbk", t + 1, "SENT_BACK"))
        t += 10
    for n, code in enumerate(stops):
        history.append(prog(t, add=[NH], remove=[FIX] if via_label and n == 0 else []))
        comments.append(pcomment(f"stop{n}", t + 1, code))
        comments.append(comment(f"answer{n}", at(t + 5), user_id=OTHER_HUMAN_ID, body=answers[n % len(answers)]))
        history.append(human(t + 10, remove=[NH]))
        t += 20
    return xsnap([], state="started", history=history, comments=comments)


@pytest.mark.rule("E19", "E21", "E25", "D-20", "E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE")
@pytest.mark.parametrize("code", ["E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE"])
def test_c_a_send_back_stopped_only_by_github_is_carried_over(code) -> None:
    """BER-980 (c) (user 2026-10-20): the request counts from the send-back (its comments and the later human
    comments), with the "Sent back by" header, and the send-back counts (SENT_BACK comment, +EXTRA_ROUNDS)."""
    s = github_stopped_send_back(code)
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E19"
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


def returned_gate_am(*steps, comment_body="Please change the title.", **kw):
    return returned(*steps, gate=AM, comment_body=comment_body, **kw)


@pytest.mark.rule("E21")
def test_e21_send_back_targets() -> None:
    s = returned_gate_am(*rounds_steps(0, "approve"))
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E21"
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
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "E21"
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


@pytest.mark.rule("E20", "D-9")
def test_e20_human_merge_removes_label() -> None:
    # the real mi-bolt#420, merged by a person
    real = GhStore.real()
    history, comments, _ = story(
        impl_step(impl_reply("https://github.com/mimukodik/mi-bolt/pull/420")),
        review_step(APPROVE, pr_url="https://github.com/mimukodik/mi-bolt/pull/420"), gate=AM,
    )
    s = xsnap([AM], history=history, comments=comments, identifier="MIM-505")
    need = needs(decide, s)
    assert (need.repo, need.number) == ("mi-bolt", 420)
    d = decide(s, gh=gh_view(real, "mi-bolt", 420))
    # J1: pixi-execute goes with the flow label, in one write
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E20", "E20_MERGED", frozenset(), frozenset({AM, EXE}), None)
    assert WOULD not in d.remove  # the would-merge label is never taken off


def _after_e20(state="unstarted", then=()):
    """The real merged mi-bolt#420: E20 took pixi-awaiting-merge and pixi-execute off (J1) an issue that is still
    in ``state``."""
    url = "https://github.com/mimukodik/mi-bolt/pull/420"
    history, comments, _ = story(impl_step(impl_reply(url)), review_step(APPROVE, pr_url=url), gate=AM)
    s = xsnap([AM], state=state, history=history, comments=comments, identifier="MIM-505")
    d = decide(s, gh=gh_view(GhStore.real(), "mi-bolt", 420))
    assert d.row == "E20" and d.remove == frozenset({AM, EXE})
    removal = prog(900, remove=[AM, EXE])
    return xsnap([], execute=False, state=state, history=[*history, removal, *then], comments=comments, identifier="MIM-505")


@pytest.mark.rule("E20", "D-9")
def test_after_e20_the_issue_carries_no_pixi_execute_so_it_is_no_candidate() -> None:
    """BER-980 J1 replaces the E20 guard: nothing keeps a merged Todo issue from being started again but the
    missing pixi-execute."""
    s = _after_e20()
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s, CFG), CFG) is None
    assert not hasattr(xl_mod, "e20_guard_active")
    assert decide_start(s).reason == "NOT_A_CANDIDATE"


@pytest.mark.rule("E20", "D-9")
def test_a_person_putting_pixi_execute_on_again_after_e20_is_a_new_start_with_the_rounds_from_zero() -> None:
    s = _after_e20(then=[human(950, add=[EXE])])
    s = dataclasses.replace(s, label_ids=s.label_ids | {EXE, BUG})
    assert xl_mod.exec_start_kind(s, LABELS, XL, eprompts(s, CFG), CFG) == "new"
    d = decide_start(s)
    assert (d.row, d.reason, d.add) == ("E1", "E1_START", frozenset({IMPL}))
    assert d.prompt == ("implement", xp.ExecContext(kind="implement"))  # no earlier request, no earlier rounds


@pytest.mark.rule("E16", "E18", "D-9")
def test_e16_and_e18_removals_do_not_block_a_restart() -> None:
    # E16 / E18 are not E20: the program took off another label, or a person did the removal
    history, comments, _ = story(impl_step(), review_step(CHANGES))
    s = xsnap([], state="unstarted", history=[*history, prog(500, remove=[CR])], comments=comments)
    assert decide_start(s).reason == "E1_START"


@pytest.mark.rule("E22")
def test_e22_closed_pr_waits() -> None:
    real = GhStore.real()
    url = "https://github.com/mimukodik/mi-bolt/pull/423"
    history, comments, _ = story(impl_step(impl_reply(url)), review_step(APPROVE, pr_url=url), gate=AM)
    s = xsnap([AM], history=history, comments=comments, identifier="MIM-505")
    d = decide(s, gh=gh_view(real, "mi-bolt", 423))
    assert (d.row, d.reason, d.add, d.remove) == ("E22", "E22_PR_CLOSED", frozenset(), frozenset())


@pytest.mark.no_rule("a waiting gate with an open pull request: no transition")
def test_a_waiting_gate_with_an_open_pull_request_does_nothing() -> None:
    s = at_label(AM)
    assert decide(s, gh=gh_view(happy_store())).reason == "gate_waiting"
    assert decide(s, gh=GhView("mi-bolt", 431, None)).reason == "gate_pr_not_found"


@pytest.mark.no_rule("a needs-human gate reads nothing on GitHub: no transition")
def test_the_needs_human_gate_reads_nothing_on_github() -> None:
    d = decide(at_label(NH))  # no GitHub view given and none needed
    assert (d.row, d.reason) == ("noop", "gate_needs_human")


@pytest.mark.rule("E24")
def test_e24_from_code_review_and_fixing() -> None:
    cases = {"merged": {"state": "closed", "merged": True}, "closed": {"state": "closed"}}
    for state, patch in cases.items():
        # code review -> a fix prompt that is not posted
        d = decide(issue(impl_step(), review_step(CHANGES)), gh=gh_view(store_with(**patch)))
        assert (d.row, d.add, d.remove, d.prompt) == ("E24", frozenset({NH}), frozenset({CR}), None)
        assert d.comment == ("E24_PR_NOT_OPEN", {"state": state, "step": "fix", "pr": "mi-bolt#431"})
        # fixing -> a review prompt that is not posted
        d = decide(issue(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),))), gh=gh_view(store_with(**patch)))
        assert (d.row, d.remove) == ("E24", frozenset({FIX}))
        assert d.comment == ("E24_PR_NOT_OPEN", {"state": state, "step": "review", "pr": "mi-bolt#431"})
    text = xp.exec_program_text("E24_PR_NOT_OPEN", "en", state="merged", step="review", pr="mi-bolt#431")
    assert text.startswith("mi-issue-forge: the pull request is already merged, so I did not post the review prompt.\n\n")
    assert "What happened: pull request mi-bolt#431 is merged on GitHub, and the next step was the review prompt." in text


# =========================================================================================================
# the module as a whole
# =========================================================================================================


@pytest.mark.no_rule("stage 2 never sets the status: a text rule of the docs, not a row")
def test_stage2_never_sets_state() -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(xl_mod.__file__).read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not {n for n in names if "set_state" in n or n == "SetState"}
    assert "set_state_id" not in {f.name for f in dataclasses.fields(ExecDecision)}


@pytest.mark.no_rule("the stage-2 decision module is pure (no I/O)")
def test_exec_logic_is_pure() -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(xl_mod.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert imported <= {
        "__future__", "re", "collections.abc", "dataclasses", "datetime", "typing",
        "mi_issue_forge.merge_gate", "mi_issue_forge.config", "mi_issue_forge.exec_prompts",
        "mi_issue_forge.github", "mi_issue_forge.logic", "mi_issue_forge.exec_prompts",
    }
    source = Path(xl_mod.__file__).read_text(encoding="utf-8")
    assert "datetime.now" not in source and "time.time" not in source  # the caller passes the clock
    assert "merge_pull" not in source  # the one merge call site is execute.py, behind `if cfg.auto_merge`


@pytest.mark.no_rule("a program comment never @-mentions Pixi: a text rule, not a row")
def test_no_decision_names_pixi_with_an_at_sign_in_a_comment() -> None:
    for lang in ("en", "hu"):
        for code, text in xp.EXEC_TEXTS[lang].items():
            assert "@pixi" not in text.lower(), (lang, code)


@pytest.mark.no_rule("every prompt of a decision assembles in both languages")
def test_every_prompt_a_decision_carries_assembles_for_both_languages() -> None:
    from _mi_issue_forge_exec_fakes import exec_texts

    s = returned(*rounds_steps(3), comment_body="Cover the empty cart too.", stop="E10_ROUNDS_SEND_BACK_LEFT")
    d = decide_start(s, gh=gh_view(happy_store()))
    for lang in ("en", "hu"):
        body = xp.exec_prompt_body(exec_texts(), d.prompt[0], lang, d.prompt[1])
        meta = xp.parse_exec_prompt("fix", body)
        assert meta.round == 4 and meta.has_request is True and meta.finding_ids == frozenset({4})


@pytest.mark.rule("S1-1")
def test_a_stage_2_flow_label_blocks_a_stage_1_start() -> None:
    # S1-5: a Triage issue carrying a stage-2 flow label is not started by stage 1 (it would only be rejected)
    from _mi_issue_forge_fakes import snap as stage1_snap

    labels = dataclasses.replace(LABELS, other_flow=XL.flow - {NH})
    s = stage1_snap([AM], state="triage")
    assert logic.decide_new(s, labels, CFG, 0, []).reason == "R1_HAS_FLOW_LABEL"
    assert logic.decide_new(s, LABELS, CFG, 0, []).row == "1"  # unchanged without the extra ids (stage 2 off)


# =========================================================================================================
# what the second pass (execute.py) relies on
# =========================================================================================================


@pytest.mark.no_rule("reading helper of the stage-2 decisions (history, replies, requests); no row of its own")
def test_exec_labels_groups() -> None:
    assert XL.working == {IMPL, CR, FIX} and XL.gates == {AM, NH} and XL.finals == {MO, AUTO}
    assert XL.selected == {IMPL, CR, FIX, AM, NH} and len(XL.flow) == 7
    assert XL.post_review not in XL.flow and XL.execute not in XL.flow and XL.would_merge not in XL.flow
    assert [XL.kind_of(x) for x in (IMPL, CR, FIX)] == ["implement", "pr_review", "fix"]
    with pytest.raises(ValueError):
        XL.kind_of(AM)


@pytest.mark.rule("D-2", "D-7")
def test_exec_in_scope_follows_the_needs_human_ownership_rule() -> None:
    def scope(s):
        return xl_mod.exec_in_scope(s, LABELS, XL, eprompts(s), CFG)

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


@pytest.mark.no_rule("recognising the program's own stage-2 prompts")
def test_exec_prompts_of_recognises_only_the_programs_stage_2_prompts() -> None:
    good = xprompt("a", "implement", 10, replied(impl_reply()))
    by_person = xprompt("b", "implement", 11, replied(impl_reply()), user_id=OTHER_HUMAN_ID)
    by_pixi = xprompt("c", "pr_review", 12, None, user_id=PIXI_ID)
    manual = comment("d", at(13), user_id=PROGRAM_ID, body="@pixi please review this when you can")
    nested = dataclasses.replace(xprompt("e", "implement", 14, None), parent_id="a")
    stage1 = __import__("_mi_issue_forge_fakes").prompt_comment("f", "elaborate", 15, None)
    s = xsnap([IMPL], comments=[good, by_person, by_pixi, manual, nested, stage1])
    got = eprompts(s)
    assert [(p.comment.id, p.kind) for p in got] == [("a", "implement")]


@pytest.mark.no_rule("recognising the program's own stage-2 prompts")
def test_exec_prompts_of_applies_the_no_session_timeout_and_reads_the_meta_back() -> None:
    c = xprompt("a", "pr_review", 10, None, ctx_for("pr_review", round=3, next_finding=7))
    s = xsnap([CR], comments=[c])
    assert eprompts(s, now=10 + 899)[0].session is None
    stood_in = eprompts(s, now=10 + 900)[0]
    assert stood_in.session is logic.NO_SESSION_ERROR and xl_mod.exec_session_state(stood_in.session) == "error"
    meta = eprompts(s)[0].meta
    assert (meta.pr_url, meta.head_sha, meta.round, meta.next_finding) == (PR_URL, HEAD, 3, 7)


@pytest.mark.no_rule("recognising the program's own stage-2 prompts")
def test_a_recognised_prompt_with_an_unreadable_body_fails_closed() -> None:
    c = xprompt("a", "implement", 10, replied(impl_reply()))
    s = xsnap([IMPL], history=[prog(5, add=[IMPL])], comments=[c])
    ep = eprompts(s)[0]
    assert ep.meta.has_request is False
    # an implement reply read as a fix reply (wrong step) is never accepted
    bad = xl_mod.ExecPrompt(ep.prompt, xp.PromptMeta(None, None, None, "en", None, frozenset(), frozenset(), False))
    assert xl_mod.reply_of(dataclasses.replace(bad, prompt=dataclasses.replace(bad.prompt, kind="fix")), CFG).status != "ok"


@pytest.mark.rule("E15_TOO_MANY_ACTIVITIES", "D-15")
def test_exec_session_state_adds_too_many_to_the_stage_1_states() -> None:
    assert xl_mod.exec_session_state(xsession("too_many")) == "too_many"
    assert xl_mod.exec_session_state(None) == "unfinished"
    assert xl_mod.exec_session_state(xsession("awaitingInput", body="?", kind="elicitation")) == "question"
    assert xl_mod.exec_session_state(replied("Stopped on request.")) == "stopped"
    assert xl_mod.exec_session_state(xsession("error", body="x")) == "error"
    assert xl_mod.exec_session_state(xsession("pending")) == "unfinished"


@pytest.mark.rule("E8", "E4")
def test_need_github_names_exactly_what_to_fetch_and_a_view_of_the_right_pull_request_answers() -> None:
    s = approve_issue()
    first = needs(decide, s)
    assert (first.repo, first.number, first.gate, first.viewer) == ("mi-bolt", 431, True, False)
    # fetching the pull request alone is not enough for a gate
    with pytest.raises(NeedGitHub):
        decide(s, gh=gh_view(happy_store(), gate=False))
    assert decide(s, gh=gh_view(happy_store(), gate=True)).row == "E8"
    # a missing pull request needs no gate data
    assert decide(s, gh=GhView("mi-bolt", 431, None)).row == "E4"


@pytest.mark.no_rule("need-GitHub contract of the decisions")
def test_a_decision_that_needs_no_pull_request_never_raises_need_github() -> None:
    quiet = [
        decide(issue(impl_step("Needs human: x"))),
        decide(issue(*rounds_steps(3))),
        decide(at_label(NH)),
        decide(issue(impl_step(), review_step(review_reply("Needs human", blocked="x")))),
        decide(issue(errored("implement", body=RUN_LIMIT_BODY))),
        decide(issue(("implement", xsession("active")))),
    ]
    assert [d.row for d in quiet] == ["E5", "E10", "noop", "E12", "E15", "wait"]


@pytest.mark.rule("E8")
def test_log_fields_name_the_row_and_hide_the_text() -> None:
    d = decide(approve_issue(), gh=gh_view(happy_store(), gate=True))
    fields = xl_mod.exec_decision_log_fields(d)
    assert fields["row"] == "E8" and fields["reason"] == "E8_SHADOW_YES" and fields["merge"] is False
    assert fields["add"] == sorted([AM, WOULD]) and fields["program_comment"] == "E8_SHADOW"
    assert "mi-issue-forge" not in json.dumps(fields)


@pytest.mark.no_rule("language switch changes texts, not decisions")
def test_hungarian_language_changes_the_texts_not_the_decisions() -> None:
    hu = with_cfg(language="hu")
    d = decide(approve_issue(), cfg=hu, gh=gh_view(happy_store(), gate=True))
    assert d.comment_text.splitlines()[0] == "mi-issue-forge: would have merged: yes"  # the first line stays English
    assert "Feltételek:" in d.comment_text and "- auto_merge: nincs kiértékelve (merge-jelzés)" in d.comment_text
    cfg_no_shadow = with_cfg(language="hu", auto_merge_shadow=False)
    d = decide(approve_issue(), cfg=cfg_no_shadow)
    assert d.comment[1]["non_blocking"] == "- Nincs"


@pytest.mark.no_rule("a decision never carries a status change or a Pixi mention")
def test_a_decision_never_carries_a_state_change_or_a_pixi_mention() -> None:
    fields = {f.name for f in dataclasses.fields(ExecDecision)}
    assert fields == {
        "row", "reason", "add", "remove", "send_back", "prompt", "comment", "comment_text", "merge", "fallback",
        "log_event", "log",
    }


@pytest.mark.rule("E16", "E18", "E15_PIXI_MOVED")
def test_the_evaluation_order_e16_before_e18_before_the_wait_before_the_label_check() -> None:
    # skip AND closed: E16 (the first match)
    s = at_label(IMPL, labels=[SKIP], state="completed", extra_history=[human(700, to_state="completed")])
    assert decide(s).row == "E16"
    # closed AND an unfinished session: E18, not a wait
    assert decide(at_label(IMPL, state="backlog", extra_history=[human(700, to_state="backlog")])).row == "E18"
    # a running session AND a label set by Pixi after the prompt: the wait comes first
    history, comments, _ = story(("implement", xsession("active")))
    s = xsnap([CR], history=[*history, pixi(500, add=[CR], remove=[IMPL])], comments=comments)
    assert decide(s).row == "wait"
    # an error AND Pixi moved a label: the error rows first (E14), then the irregular step
    s = issue(errored("implement"), extra_history=[pixi(500, add=[BUG])])
    assert decide(s).row == "E14"
    s = issue(impl_step(), extra_history=[pixi(500, add=[BUG])])
    assert decide(s).reason == "E15_PIXI_MOVED"


@pytest.mark.no_rule("isolation: stage 1 ignores the stage-2 prompts")
def test_stage_1_sees_none_of_the_stage_2_prompts() -> None:
    # (the stage-1 recogniser) the heads of the two stages do not match each other's prompts
    from _mi_issue_forge_fakes import heads as stage1_heads

    s = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)))
    assert logic.prompts_of(s, stage1_heads(), CFG) == []
    assert len(eprompts(s)) == 3


# =========================================================================================================
# BER-980 J2 / V12: E25, GitHub answers that stop a step
# =========================================================================================================


def problem(**kw) -> xl_mod.GhProblem:
    base = dict(repo="mi-bolt", number=431, read="pull", status=404, message="Not Found", permanent=True, cause_key="repo_not_visible")
    return xl_mod.GhProblem(**{**base, **kw})


TRANSIENT = dict(status=503, message="Service Unavailable", permanent=False, cause_key="server")


def stop(s, p, now=NOW, retried=False, cfg=CFG):
    return xl_mod.decide_github_stop(s, LABELS, XL, eprompts(s, cfg), cfg, now, p, retried)


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNAVAILABLE")
def test_the_transient_limit_is_two_rounds_of_the_schedule_interval() -> None:
    cfg = dataclasses.replace(CFG, schedule_interval_seconds=600)  # the shipped interval is the registry test's
    assert cfg.github_transient_max_rounds == 2 and cfg.schedule_interval_seconds == 600
    assert cfg.github_transient_max_rounds * cfg.schedule_interval_seconds == 1200  # 20 minutes (6 at 180 s, D-26)


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNREADABLE")
def test_a_permanent_answer_stops_a_working_label_at_once() -> None:
    s = issue(impl_step())
    d = stop(s, problem(), now=at(25))  # the step is young: a permanent answer does not wait
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E25", "E25_GITHUB_UNREADABLE", frozenset({NH}), frozenset({IMPL}), None)
    code, params = d.comment
    assert code == "E25_GITHUB_UNREADABLE"
    assert params == {
        "pr": "mi-bolt#431", "what": "the pull request", "answer": "HTTP 404: Not Found",
        "cause": "the token cannot see the repository mi-bolt",
        "fix": "give the GitHub token (MI_ISSUE_FORGE_GITHUB_TOKEN) read access to mi-bolt",
    }
    text = xp.exec_program_text(code, "en", **params)
    assert "GitHub answered HTTP 404: Not Found when I read the pull request for pull request mi-bolt#431." in text
    assert xp.exec_comment_code(text) == "E25_GITHUB_UNREADABLE"


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNAVAILABLE")
def test_a_transient_error_stops_only_after_the_limit_and_one_retry() -> None:
    cfg = dataclasses.replace(CFG, schedule_interval_seconds=600)  # the 10-minute rounds: a 20-minute limit
    s = issue(impl_step())  # the implement session ended at second 19
    young = at(19 + 1199)
    due = at(19 + 1200)
    assert stop(s, problem(**TRANSIENT), now=young, retried=True, cfg=cfg) is None  # not due yet, even retried
    assert stop(s, problem(**TRANSIENT), now=due, retried=False, cfg=cfg) is None  # due, but not retried in this round
    d = stop(s, problem(**TRANSIENT), now=due, retried=True, cfg=cfg)
    assert (d.row, d.reason, d.add, d.remove) == ("E25", "E25_GITHUB_UNAVAILABLE", frozenset({NH}), frozenset({IMPL}))
    params = d.comment[1]
    assert params["minutes"] == 20 and params["since"] == "2026-10-18 10:00 UTC"
    assert params["answer"] == "HTTP 503: Service Unavailable" and params["cause"] == "GitHub has a server error"
    text = xp.exec_program_text(*d.comment[:1], "en", **params)
    assert text.startswith("mi-issue-forge: GitHub has not answered for 20 minutes, so I stopped.")
    assert xp.exec_comment_code(text) == "E25_GITHUB_UNAVAILABLE"


@pytest.mark.rule("E25", "D-10")
def test_github_transient_due_is_false_for_a_gate_and_true_only_when_the_step_waited_long_enough() -> None:
    s = issue(impl_step())
    assert not xl_mod.github_transient_due(s, LABELS, XL, eprompts(s), CFG, at(25))
    assert xl_mod.github_transient_due(s, LABELS, XL, eprompts(s), CFG, NOW)
    gate = approve_issue()
    gate = dataclasses.replace(gate, label_ids=(gate.label_ids - {CR}) | {AM})
    assert not xl_mod.github_transient_due(gate, LABELS, XL, eprompts(gate), CFG, NOW)
    assert xl_mod.github_transient_due(returned(impl_step("Needs human: x")), LABELS, XL, eprompts(returned(impl_step("Needs human: x"))), CFG, NOW)


@pytest.mark.rule("E25", "D-10")
def test_github_wait_since_reference_cases() -> None:
    """V12: the later of the newest pixi-flow history event and the latest stage-2 prompt's session end."""
    # 1. a reply-driven step: Pixi's session ended after the label was set
    s = issue(impl_step())
    v = view(s)
    assert xl_mod.github_wait_since(v) == v.all_prompts[-1].session.ended_at == at(19)
    assert xl_mod.github_wait_since(v) > v.timeline[-1].entry.at
    # 2. an E6 prompt build: the label is newer than the last prompt's session end
    history, comments, _ = story(impl_step())
    s = xsnap([CR], history=[*history, prog(40, add=[CR], remove=[IMPL])], comments=comments)
    assert xl_mod.github_wait_since(view(s)) == at(40)
    # 3. E19 / E21: the person's gate removal is the newest flow event
    s = returned(impl_step("Needs human: x"))
    v = view(s)
    assert xl_mod.github_wait_since(v) == v.timeline[-1].entry.at and v.timeline[-1].actor == "human"
    # 4. a session without an end time falls back to the prompt's creation time; nothing at all -> now
    bare = xsnap([IMPL], history=[prog(5, add=[IMPL])], comments=[xprompt("c1", "implement", 30, xsession("complete", body=impl_reply()))])
    assert xl_mod.github_wait_since(view(bare)) == at(30)
    empty = xsnap([IMPL])
    assert xl_mod.github_wait_since(view(empty)) == NOW


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNREADABLE_GATE")
def test_a_gate_gets_one_comment_for_a_permanent_answer_and_none_for_a_transient_one() -> None:
    s = approve_issue()
    s = dataclasses.replace(s, label_ids=(s.label_ids - {CR}) | {AM})
    d = stop(s, problem())
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E25", "E25_GITHUB_UNREADABLE_GATE", frozenset(), frozenset(), None)
    assert d.comment[0] == "E25_GITHUB_UNREADABLE_GATE"
    assert stop(s, problem(**TRANSIENT)) is None and stop(s, problem(**TRANSIENT), retried=True) is None
    # the comment is written once per gate: with it on the issue, the next round writes nothing
    again = dataclasses.replace(s, comments=(*s.comments, pcomment("g", 5000, "E25_GITHUB_UNREADABLE_GATE")))
    assert stop(again, problem()) is None
    # a new gate (the program puts awaiting-merge on again) is a new comment
    newer = dataclasses.replace(again, history=(*again.history, prog(6000, add=[AM], remove=[CR])))
    assert stop(newer, problem()).reason == "E25_GITHUB_UNREADABLE_GATE"


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNREADABLE")
def test_a_start_candidate_hitting_a_github_stop_gets_needs_human_only() -> None:
    s = returned(impl_step(), review_step(CHANGES), comment_body="Again.")
    left = dataclasses.replace(s, label_ids=s.label_ids | {AWAITING_APPROVAL})
    d = stop(left, problem())
    assert (d.row, d.reason, d.add, d.remove) == ("E25", "E25_GITHUB_UNREADABLE", frozenset({NH}), frozenset({AWAITING_APPROVAL}))
    assert stop(s, problem()).remove == frozenset()


@pytest.mark.rule("E25", "E19", "E25_GITHUB_UNREADABLE")
def test_a_removed_e25_needs_human_on_a_candidate_is_a_plain_e19_not_an_e2_first_start() -> None:
    """The E25 write on a candidate has no prompt before it, like an E2 write; its comment code tells them
    apart, so the person's removal continues the rounds instead of starting the issue over."""
    s = returned(impl_step(), review_step(CHANGES), comment_body=None)
    stopped = dataclasses.replace(
        s,
        history=(*s.history, prog(6000, add=[NH]), human(6010, remove=[NH])),
        comments=(*s.comments, pcomment("e25", 6001, "E25_GITHUB_UNREADABLE")),
    )
    assert xl_mod.exec_start_kind(stopped, LABELS, XL, eprompts(stopped), CFG) == "E19"
    assert not xl_mod._is_e2_continuation(stopped, LABELS, XL, eprompts(stopped), CFG)
    d = decide_start(stopped, gh=gh_view(happy_store()))
    assert (d.row, d.reason) == ("E19", "E19_TO_FIXING") and d.prompt[1].round == 1  # the round count goes on
    # the same write with an E2 comment is the first start
    e2 = dataclasses.replace(stopped, comments=(*s.comments, pcomment("e2", 6001, "E2_RESEARCH")))
    assert xl_mod._is_e2_continuation(e2, LABELS, XL, eprompts(e2), CFG)


@pytest.mark.rule("E25", "D-10")
def test_the_github_comment_params_cover_status_zero_410_and_both_404() -> None:
    s = issue(impl_step())
    net = stop(s, problem(status=0, message="TimeoutError", permanent=False, cause_key="network", read="workflow_runs"), retried=True)
    assert net.comment[1]["answer"] == "no answer (TimeoutError)" and net.comment[1]["what"] == "the GitHub Actions runs"
    hu_runs = stop(s, problem(status=0, message="TimeoutError", permanent=False, cause_key="network", read="workflow_runs"), retried=True, cfg=with_cfg(language="hu"))
    assert hu_runs.comment[1]["what"] == "a GitHub Actions-futásokat"
    hu = stop(s, problem(status=0, message="TimeoutError", permanent=False, cause_key="network"), retried=True, cfg=with_cfg(language="hu"))
    assert hu.comment[1]["answer"] == "nincs válasz (TimeoutError)" and hu.comment[1]["what"] == "a pull requestet"
    gone = stop(s, problem(status=410, message="Gone", cause_key="gone"))
    assert gone.comment[1]["answer"] == "HTTP 410: Gone" and gone.comment[1]["fix"] == "check that mi-bolt and the pull request still exist"
    both = stop(s, problem(message="Not Found\nsecond line"))
    assert both.comment[1]["answer"] == "HTTP 404: Not Found second line"  # one line in the comment


@pytest.mark.rule("E25", "D-10")
def test_a_needs_human_or_final_label_is_not_a_github_step() -> None:
    assert stop(xsnap([NH], history=[prog(1, add=[NH])]), problem()) is None
    assert stop(xsnap([MO]), problem()) is None


@pytest.mark.rule("E2", "E2_RESEARCH", "E10")
def test_program_comment_after_reads_the_comment_written_with_a_label_write() -> None:
    write = prog(100, add=[NH], remove=[CR])
    stop_comment = pcomment("a", 101, "E10_ROUNDS_SEND_BACK_LEFT")
    other = comment("h", at(102), user_id=OTHER_HUMAN_ID, body=xp.exec_program_text("E2_RESEARCH", "en"))
    s = xsnap([NH], history=[write], comments=[other, stop_comment])
    assert xl_mod.program_comment_after(s, write, CFG) == "E10_ROUNDS_SEND_BACK_LEFT"  # a person's lookalike is ignored
    # a comment before the write, or after the next label change, is not this write's
    before = xsnap([NH], history=[write], comments=[pcomment("b", 99, "E2_RESEARCH")])
    assert xl_mod.program_comment_after(before, write, CFG) is None
    later = xsnap([NH], history=[write, human(105, remove=[NH])], comments=[pcomment("c", 110, "E2_RESEARCH")])
    assert xl_mod.program_comment_after(later, write, CFG) is None
    assert xl_mod.program_comment_after(xsnap([NH], history=[write]), write, CFG) is None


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
