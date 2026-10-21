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
    APPROVE,
    CFG,
    CHANGES,
    E2_HISTORY,
    NOW,
    assemble,
    decide_start,
    errored,
    exec_texts,
    f,
    fix_step,
    impl_step,
    issue,
    needs,
    returned,
    review_step,
    rounds_steps,
    seconds,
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
    FIX,
    HEAD,
    IMPL,
    MO,
    NH,
    OTHER_HEAD,
    POST,
    PR_URL,
    PREVIEW,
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
    xprompt,
    xsession,
    xsnap,
)
from _mi_issue_forge_exec_reply_fakes import (
    approve_issue,
    at_label,
    decide,
    needs_pr,
    pr_store,
    pr_url_of,
    pushed_store,
    record_fix_first_text,
    sent_back_issue,
    view_of,
    with_reply_facts,
    with_try,
)
from _mi_issue_forge_fakes import (
    FIXTURES,
    LABELS,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PROGRAM_ID,
    RUN_LIMIT_BODY,
    at,
    comment,
    hist,
)
from _mi_issue_forge_github_fakes import GhStore, ghc

import mi_issue_forge.exec_base as xb_mod
import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.exec_resume as xr_mod
import mi_issue_forge.exec_timeline as xt_mod
import mi_issue_forge.logic as logic
import mi_issue_forge.merge_gate as mg_module
from mi_issue_forge.exec_logic import ExecDecision, GhView, NeedGitHub

EXPECTED_FIXING_LABELS = (IMPL, CR, FIX)


# The scenario builders (story, issue, decide, ...) are in _mi_issue_forge_exec_fakes.py. The tests of the starts (E1,
# E2, E19, E21) and of what is read back from the history (the latest E1, the requests) are in
# test_mi_issue_forge_exec_resume.py.


# =========================================================================================================
# the notation helpers (plan 2.1)
# =========================================================================================================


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
    rounds = [fix_step(fix_reply([(r, "Fixed", "x")]), round=r, findings=(f(r),)) for r in (1, 2, 3)]
    s = issue(impl_step(), *rounds)
    assert view(s).rounds_used == 3 and view(s).budget == cfg.max_rounds
    sent = comment("sb", at(1000), user_id=PROGRAM_ID, body=xp.SENT_BACK_LINE.format(extra=2) + "\nThe next fix prompt carries the request.")
    later = xprompt("c9", "fix", 1010, replied(fix_reply([(4, "Fixed", "x")]), ended=1020), ctx_for("fix", round=4, findings=(f(4),)))
    s2 = issue(impl_step(), *rounds, extra_comments=[sent, later])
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
# E2 and a person: E16 and E18 take its needs-human off (the starts are in test_mi_issue_forge_exec_resume.py)
# =========================================================================================================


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


@pytest.mark.rule("D-70", "E3", "E13")
def test_review_prompt_stops_when_the_method_is_unreadable() -> None:
    """The review prompt tells the reviewer to read the method file; when the program cannot read it, the decision that
    would post the review becomes one stop: the flow label comes off, pixi-needs-human goes on (never two flow
    labels), nothing is posted, and the comment names the file."""
    d = decide(issue(impl_step()), gh=gh_view(happy_store()))
    assert d.reason == "E3_REVIEW" and d.prompt is not None
    stop = xl_mod.without_review_method(d, XL, IMPL, "en/code-review.md", "mimukodik")
    assert (stop.row, stop.reason, stop.add, stop.remove) == ("E3", "REVIEW_METHOD_UNREADABLE", frozenset({NH}), frozenset({IMPL}))
    assert (stop.prompt, stop.send_back, stop.merge, stop.fallback, stop.comment_text) == (None, False, None, None, None)
    assert stop.comment == ("REVIEW_METHOD_UNREADABLE", {"path": "en/code-review.md", "owner": "mimukodik"})
    # a start (E19, E21) holds no flow label: what a person took off is already in remove, and stays
    start = ExecDecision(row="E19", reason="E19_TO_CODE_REVIEW", add=frozenset({CR}), remove=frozenset({NH}), prompt=d.prompt, send_back=True)
    stop = xl_mod.without_review_method(start, XL, None, "hu/code-review.md", "mimukodik")
    assert (stop.add, stop.remove, stop.send_back) == (frozenset({NH}), frozenset({NH}), False)
    assert stop.comment == ("REVIEW_METHOD_UNREADABLE", {"path": "hu/code-review.md", "owner": "mimukodik"})
    # a merge decision of the same step never survives it
    merge = ExecDecision(row="E7", reason="E7_MERGE", add=frozenset({AM}), remove=frozenset({CR}), prompt=d.prompt,
                         merge=("mi-bolt", 431, HEAD), fallback=ExecDecision(row="E8", reason="E8_NOT_MERGED"))
    assert xl_mod.without_review_method(merge, XL, CR, "en/code-review.md", "mimukodik").merge is None
    with pytest.raises(AssertionError):  # only a decision that posts a review is changed
        xl_mod.without_review_method(ExecDecision(row="E1", reason="E1_START"), XL, None, "en/code-review.md", "mimukodik")


@pytest.mark.rule("D-70", "E7", "E15")
def test_same_label_review_retry_stopped_by_the_method_takes_the_flow_label_off(monkeypatch) -> None:
    """A retry of the review (a Risk basis without a quote, a reply that cannot be read) posts the prompt under the label the
    issue already holds, so its ``remove`` is empty. Stopped for the unreadable method file, the issue must still lose that
    flow label, or it would hold pixi-code-review and pixi-needs-human together."""
    zero = issue(impl_step(), review_step(review_reply("Approve", basis=("- None",))))
    risk_retry = real_gate(happy_store(), zero)
    with_reply_facts(monkeypatch, problem=reply_problem("truncated"))
    format_retry = decide(issue(impl_step(), review_step(review_reply("Approve") + "\n[truncated]")), gh=gh_view(happy_store()))
    for retry, reason in ((risk_retry, "E7_RISK_QUOTE_RETRY"), (format_retry, "E15_RETRY_FORMAT")):
        assert (retry.reason, retry.add, retry.remove) == (reason, frozenset(), frozenset())
        assert retry.prompt is not None and retry.prompt[0] == "pr_review"
        stop = xl_mod.without_review_method(retry, XL, CR, "en/code-review.md", "mimukodik")
        assert (stop.reason, stop.add, stop.remove) == ("REVIEW_METHOD_UNREADABLE", frozenset({NH}), frozenset({CR}))
        assert stop.prompt is None and stop.comment == ("REVIEW_METHOD_UNREADABLE", {"path": "en/code-review.md", "owner": "mimukodik"})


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
    # DECISION (BER-980 E19 redesign, D-28, D-29): a draft, a wrong base and a wrong link go back to Pixi first; this is the
    # third try, so a person is asked (the first tries are in the test_e04_*_goes_back_* tests)
    s = issue(impl_step(reply))
    gh = None
    if store is None:
        pass
    elif store == "missing":
        gh = gh_view(happy_store(), "mi-bolt", 999)
    else:
        gh = gh_view(store_with(**store))
    d = decide(s, gh=gh, tries=3)
    assert (d.row, d.add, d.remove) == ("E4", frozenset({NH}), frozenset({IMPL}))
    # BER-980 M1: no readable pull request (a wrong URL, a missing one) is E4_NO_PR; a pull request that
    # failed a check is E4_PR_CHECK, with the check and the fix in the comment
    code = "E4_NO_PR" if case in ("url", "url2", "not_found") else "E4_PR_CHECK"
    assert d.comment[0] == code and expect in d.comment[1]["failed"], d.comment
    assert d.comment[1]["step" if code == "E4_NO_PR" else "pr"] == ("review" if code == "E4_NO_PR" else "mi-bolt#431")
    assert d.prompt is None


@pytest.mark.rule("E4", "E4_PR_CHECK")
def test_e04_lists_every_failed_check() -> None:
    d = decide(issue(impl_step()), gh=gh_view(store_with(draft=True, base="release")), tries=3)
    assert d.comment == ("E4_PR_CHECK", {
        "pr": "mi-bolt#431",
        "failed": "is still a draft (check: not draft); has base release, not the repository's default branch main (check: base is the default branch)",
        "fix": "mark it ready, change its base to main",
        "next": "the review starts next round",
        "tries": "3",
    })


@pytest.mark.rule("E4")
def test_e04_in_hungarian_uses_the_hungarian_blocks() -> None:
    cfg = with_cfg(language="hu")
    d = decide(issue(impl_step()), cfg=cfg, gh=gh_view(store_with(draft=True)), tries=3)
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
    d = decide(s, gh=gh_view(store_with(draft=True)), tries=3)  # the third try (D-28); the first ones go back to Pixi
    assert (d.row, d.reason) == ("E4", "E4_PR_CHECK_AFTER_FIX")
    assert d.comment[0] == "E4_PR_CHECK" and d.comment[1]["failed"] == "is still a draft (check: not draft)"
    assert d.comment[1]["next"] == "the review of the fix starts next round"  # BER-980 (b): the next step reviews the fix
    # a pull request that is no longer open is E24, not E4
    assert decide(s, gh=gh_view(store_with(state="closed"))).row == "E24"


@pytest.mark.rule("E5")
def test_e05_needs_human_from_implement_and_fix() -> None:
    # DECISION (BER-980 E19 redesign, D-37): the stop says so in a comment that asks for a new comment of a person
    d = decide(issue(impl_step("Needs human: the preview cannot be deployed")))
    assert (d.row, d.add, d.remove, d.comment, d.prompt) == (
        "E5", frozenset({NH}), frozenset({IMPL}), ("E5_NEEDS_HUMAN", {"step": "implement"}), None
    )
    d = decide(issue(impl_step(), review_step(CHANGES), fix_step("Needs human: I need the staging password", findings=(f(1),))))
    assert (d.row, d.add, d.remove, d.comment) == ("E5", frozenset({NH}), frozenset({FIX}), ("E5_NEEDS_HUMAN", {"step": "fix"}))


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
        "behind_by": 0, "would_update": False,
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
    # D-37, D-45: the "What you can do" block follows the findings
    head, _, block = d.comment_text.partition("\n\nWhat you can do:\n")
    assert head.endswith("Non-blocking findings:\n- F2 [non-blocking] - — A title is not translated — Evidence: hu locale")
    assert "remove pixi-awaiting-merge last" in block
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


@pytest.mark.rule("E7", "D-3", "D-49")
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
    assert params["risk_basis"].startswith("- `\"enabled\": true,` (data/catalog/catalog.json)")  # D-49: a line of the patch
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
    # DECISION (BER-980 E19 redesign, D-37): the stop says so in a comment that asks for a new comment of a person
    assert (d.row, d.add, d.remove, d.comment) == ("E12", frozenset({NH}), frozenset({CR}), ("E12_NEEDS_HUMAN", {}))


@pytest.mark.rule("E13", "D-6")
def test_e13_next_review_carries_fix_answers() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "wrapped the label")], preview=PREVIEW), findings=(f(1),))]
    s = issue(*steps)
    d = decide(s, gh=gh_view(pushed_store()))  # the fix pushed a commit (D-51)
    assert (d.row, d.add, d.remove) == ("E13", frozenset({CR}), frozenset({FIX}))
    kind, ctx = d.prompt
    assert kind == "pr_review" and (ctx.round, ctx.head_sha, ctx.next_finding, ctx.preview) == (2, "9" * 40, 3, PREVIEW)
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
    assert decide(s, gh=gh_view(pushed_store())).prompt[1].preview == "https://bolt-pr-431b.mimukodik.hu"


@pytest.mark.rule("E13", "E15_UNREADABLE")
def test_e13_a_request_answer_is_required_exactly_when_the_prompt_had_one() -> None:
    req = xp.Request("a person", "2026-10-20", "Cover the empty cart.")
    good = issue(impl_step(), review_step(CHANGES),
                 fix_step(fix_reply([(1, "Fixed", "x"), ("Request", "Fixed", "covered")]), findings=(f(1),), requests=(req,)))
    assert decide(good, gh=gh_view(happy_store())).row == "E13"
    missing = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "x")]), findings=(f(1),), requests=(req,)))
    assert decide(missing, tries=3).reason == "E15_UNREADABLE"  # (D-30: the third try; the first ones go back to Pixi)


# --- E14, E15 -----------------------------------------------------------------------------------------------------------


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
    assert decide(issue(("implement", body)), tries=3, code="format").reason == "E15_TRUNCATED"


@pytest.mark.rule("E15", "E15_WRONG_STEP", "E15_UNREADABLE")
def test_e15_unreadable_and_wrong_step() -> None:
    # DECISION (BER-980 E19 redesign, D-30): a reply that cannot be read goes back to Pixi with the problem; these are the
    # third tries, which are the stop
    code = "format"
    d = decide(issue(("implement", "I opened a pull request.")), tries=3, code=code)
    assert (d.reason, d.comment) == (
        "E15_UNREADABLE", ("E15_UNREADABLE", {"expected": "PR: and Preview:, or Needs human:", "step": "implement"})
    )
    d = decide(issue(("implement", review_reply("Approve"))), tries=3, code=code)
    assert (d.reason, d.comment) == (
        "E15_WRONG_STEP", ("E15_WRONG_STEP", {"expected": "PR: and Preview:, or Needs human:", "step": "implement"})
    )
    d = decide(issue(impl_step(), ("pr_review", impl_reply(), ctx_for("pr_review"))), tries=3, code=code)
    assert (d.reason, d.comment[1]) == ("E15_WRONG_STEP", {"expected": "Verdict:", "step": "review"})
    d = decide(issue(impl_step(), review_step(CHANGES), ("fix", review_reply("Approve"), ctx_for("fix", findings=(f(1),)))), tries=3, code=code)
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
    assert decide(issue(*steps), tries=3, code="format").reason == "E15_UNREADABLE"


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


@pytest.mark.rule("E18", "D-48")
@pytest.mark.parametrize("state", ["completed", "canceled", "duplicate", "backlog", "triage"])
@pytest.mark.parametrize("label", [IMPL, CR, AM, NH])
def test_e18_closed_or_backlog_removes(label, state) -> None:
    # DECISION (BER-980 E19 redesign, D-48): Done, Canceled and Duplicate take pixi-execute off with the working label;
    # Backlog and Triage only the working label
    s = at_label(label, state=state, extra_history=[human(700, to_state=state)])
    d = decide(s)
    closed = state in ("completed", "canceled", "duplicate")
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == (
        "E18", "E18_TAKEOVER_CLOSED" if closed else "E18_TAKEOVER_STATE", frozenset(),
        frozenset({label, EXE}) if closed else frozenset({label}), None, None,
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
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s), CFG) == "new"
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


@pytest.mark.rule("E1", "D-2", "D-45")
def test_real_ber978_stage1_finish_then_approval_is_the_d2_base() -> None:
    # The real BER-978: the program ends stage 1 with pixi-awaiting-approval in Triage. A person approves
    # it into Todo and puts pixi-execute on; the label stays (D-2). No stage-2 flow label: an E1.
    entries = real_history("BER-978")
    assert any(AWAITING_APPROVAL in e.added and xl_mod.actor_of(e, CFG) == "program" for e in entries)
    last = max(e.at for e in entries)
    approval = hist(seconds(last) + 600, OTHER_HUMAN_ID, to_state="unstarted")
    s = xsnap([AWAITING_APPROVAL, BUG], state="unstarted", history=[*entries, approval], identifier="BER-978")
    assert xr_mod.exec_start_kind(s, LABELS, XL, [], CFG) == "new"
    # D-45: the person's last change must be five minutes old; 20 seconds after it the program waits and writes nothing
    early = decide_start(s, now=approval.at + timedelta(seconds=20))
    assert (early.row, early.reason, early.add, early.remove) == ("noop", "E1_WAIT_QUIET", frozenset(), frozenset())
    d = decide_start(s, now=approval.at + timedelta(seconds=300))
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
# E20, E22, E24: merged, closed (E19 and E21 are in test_mi_issue_forge_exec_resume.py)
# =========================================================================================================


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
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s, CFG), CFG) is None
    assert not hasattr(xl_mod, "e20_guard_active")
    assert decide_start(s).reason == "NOT_A_CANDIDATE"


@pytest.mark.rule("E20", "D-9")
def test_a_person_putting_pixi_execute_on_again_after_e20_is_a_new_start_with_the_rounds_from_zero() -> None:
    s = _after_e20(then=[human(950, add=[EXE])])
    s = dataclasses.replace(s, label_ids=s.label_ids | {EXE, BUG})
    assert xr_mod.exec_start_kind(s, LABELS, XL, eprompts(s, CFG), CFG) == "new"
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
@pytest.mark.parametrize("module", [xb_mod, xt_mod, xl_mod, xr_mod], ids=lambda m: m.__name__.rsplit(".", 1)[-1])
def test_stage2_never_sets_state(module) -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not {n for n in names if "set_state" in n or n == "SetState"}
    assert "set_state_id" not in {f.name for f in dataclasses.fields(ExecDecision)}


@pytest.mark.no_rule("the stage-2 decision module is pure (no I/O)")
@pytest.mark.parametrize("module", [xb_mod, xt_mod, xl_mod, xr_mod], ids=lambda m: m.__name__.rsplit(".", 1)[-1])
def test_exec_logic_is_pure(module) -> None:
    """The four stage-2 decision modules (exec_base, exec_timeline, exec_logic, exec_resume) do no I/O."""
    import ast
    from pathlib import Path

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert imported <= {
        "__future__", "re", "collections.abc", "dataclasses", "datetime", "typing",
        "mi_issue_forge.merge_gate", "mi_issue_forge.config", "mi_issue_forge.exec_prompts",
        "mi_issue_forge.github", "mi_issue_forge.logic",
        "mi_issue_forge.exec_base", "mi_issue_forge.exec_timeline", "mi_issue_forge.exec_logic",
        "mi_issue_forge.exec_resume",
    }
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "datetime.now" not in source and "time.time" not in source  # the caller passes the clock
    assert "merge_pull" not in source  # the one merge call site is execute.py, behind `if cfg.auto_merge`
    assert "update_branch" not in source  # and the one branch update call site too (BER-985 D-90)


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
        "log_event", "log", "update", "refused",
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
        "fix": "give the GitHub token (GH_PAT_AGENT_REPOS) read access to mi-bolt",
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


@pytest.mark.rule("E25", "D-10", "D-45", "D-52")
def test_the_transient_grace_of_a_returning_issue_starts_when_the_quiet_time_ends() -> None:
    """V12 with D-45 / D-52: a returning issue (E19, E21) or a label swap reads GitHub only after the 5 quiet minutes. Counted
    from the person's removal, the first read after them was already due and one transient error plus the retry stopped the step
    with E25 at once. The grace of GITHUB_TRANSIENT_MAX_ROUNDS rounds starts when the quiet time ends; the 60 minutes of the CI
    wait keep counting from the removal (github_wait_since is unchanged)."""
    s = returned(impl_step("Needs human: x"))
    v = view(s)
    removed = xl_mod.github_wait_since(v)
    assert v.timeline[-1].actor == "human" and removed == v.timeline[-1].entry.at
    quiet_end = removed + timedelta(seconds=CFG.human_quiet_seconds)
    assert xl_mod.github_transient_since(v) == quiet_end
    grace = timedelta(seconds=CFG.github_transient_max_rounds * CFG.schedule_interval_seconds)
    transient = problem(**TRANSIENT)
    for now, due in ((quiet_end, False), (quiet_end + grace - timedelta(seconds=1), False), (quiet_end + grace, True)):
        assert xl_mod.github_transient_due(s, LABELS, XL, eprompts(s), CFG, now) is due, now
        stopped = stop(s, transient, now=now, retried=True)
        assert (stopped is not None) is due, now
        if due:
            assert stopped.reason == "E25_GITHUB_UNAVAILABLE"
    # a comment after the removal moves the quiet time, and so the grace, with it
    late = dataclasses.replace(s, comments=(*s.comments, comment("late", quiet_end, user_id=OTHER_HUMAN_ID, body="One more thing.")))
    assert xl_mod.github_transient_since(view(late)) == quiet_end + timedelta(seconds=CFG.human_quiet_seconds)
    # a reply-driven step has no quiet time: the clock is the end of Pixi's session, as before
    working = issue(impl_step())
    assert xl_mod.github_transient_since(view(working)) == xl_mod.github_wait_since(view(working))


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


@pytest.mark.rule("E25", "E19", "D-27", "D-41", "E25_GITHUB_UNREADABLE")
def test_a_removed_e25_needs_human_on_a_candidate_is_a_plain_e19_not_an_e2_first_start() -> None:
    """The E25 write on a candidate has no prompt before it, like an E2 write; its comment code tells them
    apart, so the person's removal continues the rounds instead of starting the issue over."""
    s = returned(impl_step(), review_step(CHANGES), comment_body=None)
    # D-27: the person's answer is a new top-level comment written after the stop, then the label comes off last
    answer = comment("hq", at(6005), user_id=OTHER_HUMAN_ID, body="GitHub is back, please go on.")
    stopped = dataclasses.replace(
        s,
        history=(*s.history, prog(6000, add=[NH]), human(6010, remove=[NH])),
        comments=(*s.comments, pcomment("e25", 6001, "E25_GITHUB_UNREADABLE"), answer),
    )
    assert xr_mod.exec_start_kind(stopped, LABELS, XL, eprompts(stopped), CFG) == "E19"
    assert not xr_mod._is_e2_continuation(stopped, LABELS, XL, eprompts(stopped), CFG)
    d = decide_start(stopped, gh=gh_view(happy_store()))
    assert (d.row, d.reason) == ("E19", "E19_TO_FIXING") and d.prompt[1].round == 1  # the round count goes on
    # D-41: the same write with an E2 comment on a work that already ran (prompts since its E1) is no first start either:
    # the rounds and the ledger go on
    e2 = dataclasses.replace(stopped, comments=(*s.comments, pcomment("e2", 6001, "E2_RESEARCH")))
    assert not xr_mod._is_e2_continuation(e2, LABELS, XL, eprompts(e2), CFG)
    # on an issue that never ran, the E2 write is the first start
    fresh = xsnap([], state="unstarted", history=[*E2_HISTORY, human(10, remove=[NH])], comments=[pcomment("e2", 6, "E2_RESEARCH")])
    assert xr_mod._is_e2_continuation(fresh, LABELS, XL, eprompts(fresh), CFG)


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


# =========================================================================================================
# BER-980 E19 redesign (slice S5a): the automatic send-back to Pixi, and what else a step in progress learned
# =========================================================================================================


def iso(seconds: float) -> str:
    """The time ``seconds`` after the test epoch, as GitHub writes it."""
    return at(seconds).strftime("%Y-%m-%dT%H:%M:%SZ")


def reply_problem(code: str = "truncated", **params: str) -> xp.ReplyProblem:
    return xp.ReplyProblem(code, params)


def mentioned(store, *comments, number: int = 431, repo: str = "mi-bolt") -> GhView:
    """The view of a pull request whose conversation was read: ``comments`` are what it holds (D-54)."""
    return gh_view(store, repo, number, mentions=list(comments))


# --- K4: the try is counted in the prompt --------------------------------------------------------------------------


@pytest.mark.rule("D-32", "E4")
def test_tries_of_reads_the_try_from_the_prompt() -> None:
    v = view(issue(impl_step()))
    assert xl_mod.tries_of(v.p) == 1  # a prompt without the paragraph is the first try
    assert xl_mod.tries_of(with_try(eprompts(issue(impl_step())), 3)[-1]) == 3


@pytest.mark.rule("D-28", "D-32", "E4")
def test_auto_retry_posts_the_same_step_again_with_the_next_try_and_stops_at_the_limit(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    s = issue(impl_step())
    v = view_of(s)
    fallback = xl_mod.to_needs_human("E4", "E4_PR_CHECK", IMPL, XL, "E4_PR_CHECK")
    d = xl_mod.auto_retry(v, IMPL, v.p, "draft_base", fallback, pr="mi-bolt#431", failures=["draft"])
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.send_back) == ("E4", "E4_RETRY", frozenset(), frozenset(), None, False)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement", fix_first=xp.FixFirst(2, 3, "draft_base", "<draft_base>")))
    assert calls == [("draft_base", "implement", "en", {"pr": "mi-bolt#431", "failures": ["draft"]})]
    third = view_of(s, tries=3)
    assert xl_mod.auto_retry(third, IMPL, third.p, "draft_base", fallback, pr="mi-bolt#431") is fallback
    assert len(calls) == 1  # no text for a try that is not posted


@pytest.mark.rule("D-32", "E4")
def test_auto_retry_asks_a_person_when_the_step_cannot_be_posted_again(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    # a review whose pull request is closed (or gone) is no step to post again: the fallback decides
    s = issue(impl_step(), review_step(APPROVE))
    v = view_of(s)
    fallback = xl_mod.to_needs_human("E15", "E15_UNREADABLE", CR, XL, "E15_UNREADABLE", step="review")
    closed = gh_view(store_with(state="closed"))
    empty = xp.ReplyProblem("empty", {})
    assert xl_mod.auto_retry(v, CR, v.p, "format", fallback, gh=closed, problem=empty) is fallback
    assert xl_mod.auto_retry(v, CR, v.p, "format", fallback, gh=GhView("mi-bolt", 431, None), problem=empty) is fallback
    open_ = xl_mod.auto_retry(v, CR, v.p, "format", fallback, gh=gh_view(happy_store()), problem=empty)
    assert (open_.row, open_.prompt[0], open_.prompt[1].round) == ("E15", "pr_review", 1)


# --- D-28: a draft or a wrong base goes back to Pixi -----------------------------------------------------------------


@pytest.mark.rule("D-28", "E4")
def test_e04_draft_and_base_go_back_to_pixi_with_try_2(monkeypatch) -> None:
    # BER-994 (mi-bolt#442): the pull request is a draft and targets staging
    calls = record_fix_first_text(monkeypatch)
    s = issue(impl_step(impl_reply(pr_url_of(442))), identifier="BER-994")
    d = decide(s, gh=gh_view(pr_store("BER-994", 442, draft=True, base="staging"), number=442))
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.send_back) == ("E4", "E4_RETRY", frozenset(), frozenset(), None, False)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement", fix_first=xp.FixFirst(2, 3, "draft_base", "<draft_base>")))
    assert calls == [("draft_base", "implement", "en", {"pr": "mi-bolt#442", "failures": ["draft", "base"], "base": "staging", "default": "main"})]
    assert assemble(d)


@pytest.mark.rule("D-28", "E4")
def test_e04_only_a_wrong_base_goes_back_too(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    d = decide(issue(impl_step()), gh=gh_view(store_with(base="release")))
    assert (d.row, d.reason) == ("E4", "E4_RETRY")
    assert calls == [("draft_base", "implement", "en", {"pr": "mi-bolt#431", "failures": ["base"], "base": "release", "default": "main"})]


@pytest.mark.rule("D-28", "D-34", "E4", "E4_PR_CHECK_AFTER_FIX")
def test_e04_after_fix_draft_goes_back_with_the_same_round(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    s = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply([(1, "Fixed", "wrapped the label")]), findings=(f(1),)))
    d = decide(s, gh=gh_view(store_with(draft=True)))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E4", "E4_RETRY", frozenset(), frozenset(), None)
    kind, ctx = d.prompt
    assert (kind, ctx.round, [x.id for x in ctx.findings], ctx.pr_url) == ("fix", 1, [1], PR_URL)  # the same fix, no new round
    assert ctx.fix_first == xp.FixFirst(2, 3, "draft_base", "<draft_base>")
    assert view(s).rounds_used == 1  # the fix keeps its number: the send-back is the same round
    assert assemble(d)


@pytest.mark.rule("D-28", "E4", "E4_PR_CHECK")
def test_e04_head_ref_or_not_open_stays_with_a_person() -> None:
    for changes in ({"head_ref": "greg/other-branch"}, {"state": "closed"}):
        d = decide(issue(impl_step()), gh=gh_view(store_with(**changes)))
        assert (d.row, d.add, d.remove, d.prompt) == ("E4", frozenset({NH}), frozenset({IMPL}), None), changes
        assert d.comment[0] == "E4_PR_CHECK" and d.comment[1]["tries"] == "1"


@pytest.mark.rule("D-28", "E4", "E4_PR_CHECK")
def test_e04_mixed_draft_and_head_ref_goes_to_a_person() -> None:
    d = decide(issue(impl_step()), gh=gh_view(store_with(draft=True, head_ref="greg/other-branch")))
    assert (d.row, d.reason, d.prompt) == ("E4", "E4_PR_CHECK", None)
    # every failure is in the comment, the draft too
    assert "is still a draft" in d.comment[1]["failed"] and "whose name does not contain BER-1" in d.comment[1]["failed"]


@pytest.mark.rule("D-28", "D-32", "E4", "E4_PR_CHECK")
def test_e04_the_third_failure_asks_a_person_and_the_comment_counts_the_tries() -> None:
    d = decide(issue(impl_step()), gh=gh_view(store_with(draft=True)), tries=3)
    assert (d.row, d.add, d.remove, d.prompt) == ("E4", frozenset({NH}), frozenset({IMPL}), None)
    assert d.comment[0] == "E4_PR_CHECK" and d.comment[1]["tries"] == "3"
    assert "Pixi's tries so far: 3" in xp.exec_program_text(*d.comment[:1], "en", **d.comment[1])


# --- D-29: a wrong or missing pull request link -----------------------------------------------------------------------


@pytest.mark.rule("D-29", "E4")
def test_e04_url_form_goes_back_and_asks_for_the_link(monkeypatch) -> None:
    # BER-996 (the cart icon): the PR: line is an issue URL, not a pull request URL
    calls = record_fix_first_text(monkeypatch)
    link = "https://github.com/mimukodik/mi-bolt/issues/431"
    d = decide(issue(impl_step(impl_reply(link)), identifier="BER-996"))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E4", "E4_RETRY", frozenset(), frozenset(), None)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement", fix_first=xp.FixFirst(2, 3, "pr_link", "<pr_link>")))
    assert calls == [("pr_link", "implement", "en", {"failure": "url", "got": link, "pr": link})]


@pytest.mark.rule("D-29", "E4")
def test_e04_not_found_goes_back(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    s = issue(impl_step(impl_reply(pr_url_of(999))))
    d = decide(s, gh=gh_view(happy_store(), "mi-bolt", 999))
    assert (d.row, d.reason, d.add, d.remove) == ("E4", "E4_RETRY", frozenset(), frozenset())
    assert calls == [("pr_link", "implement", "en", {"failure": "not_found", "got": pr_url_of(999), "pr": "mi-bolt#999"})]


@pytest.mark.rule("D-29", "D-32", "E4_NO_PR")
def test_e04_third_bad_link_is_e4_no_pr() -> None:
    d = decide(issue(impl_step(impl_reply("https://example.com/x/y/pull/1"))), tries=3, code="pr_link")
    assert (d.row, d.add, d.remove, d.prompt) == ("E4", frozenset({NH}), frozenset({IMPL}), None)
    assert d.comment[0] == "E4_NO_PR"


@pytest.mark.rule("D-29", "E4_NO_PR")
def test_a_fix_never_asks_for_a_link() -> None:
    # after a fix the pull request comes from the prompt: a vanished one is E24, never a link to ask for
    s = issue(impl_step(), review_step(CHANGES), fix_step(fix_reply(), findings=(f(1),)))
    assert decide(s, gh=gh_view(store_with(state="closed"))).row == "E24"


# --- D-30: a reply that cannot be read goes back with the exact problem ----------------------------------------------------


@pytest.mark.rule("D-30", "E15", "E15_TRUNCATED")
def test_e15_truncated_review_goes_back_with_the_reason(monkeypatch) -> None:
    # BER-996 (the product card): the review reply was cut off; the same review number goes back
    calls = record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, problem=reply_problem("truncated"))
    s = issue(impl_step(), review_step(review_reply("Approve") + "\n[truncated]"), identifier="BER-996")
    assert needs_pr(s).gate is False  # the review is posted again for the pull request as it is now
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E15", "E15_RETRY_FORMAT", frozenset(), frozenset(), None)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.head_sha, ctx.next_finding) == ("pr_review", 1, HEAD, 1)
    assert ctx.fix_first == xp.FixFirst(2, 3, "format", "<format>")
    assert calls == [("format", "pr_review", "en", {"problem": xp.ReplyProblem("truncated", {})})]
    assert assemble(d)


@pytest.mark.rule("D-30", "D-34", "E15", "E15_UNREADABLE")
def test_e15_unreadable_fix_goes_back_and_keeps_the_round(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, problem=reply_problem("missing", keyword="CI"))
    steps = [*rounds_steps(1)[:-1], review_step(review_reply("Changes requested", [(1, "Resolved", "ok")], [finding(2)]), round=2, next_finding=2,
                                                 previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),)),
             fix_step("I fixed it, no worries.", round=2, findings=(f(2),))]
    s = issue(*steps)
    assert view(s).rounds_used == 1  # the unreadable fix uses no round
    d = decide(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.add, d.remove) == ("E15", "E15_RETRY_FORMAT", frozenset(), frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round, [x.id for x in ctx.findings]) == ("fix", 2, [2])
    assert calls == [("format", "fix", "en", {"problem": xp.ReplyProblem("missing", {"keyword": "CI"})})]


@pytest.mark.rule("D-30", "E15", "E15_WRONG_STEP")
def test_e15_wrong_step_goes_back_and_names_the_step(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, problem=reply_problem("wrong_step", keywords="Verdict:"))
    d = decide(issue(("implement", review_reply("Approve"))))
    assert (d.row, d.reason, d.prompt[0]) == ("E15", "E15_RETRY_FORMAT", "implement")
    assert calls == [("format", "implement", "en", {"problem": xp.ReplyProblem("wrong_step", {"keywords": "Verdict:"})})]


@pytest.mark.rule("D-30", "D-32", "E15", "E15_UNREADABLE")
def test_e15_a_reply_without_a_named_problem_asks_a_person(monkeypatch) -> None:
    real = xl_mod.reply_of
    monkeypatch.setattr(xl_mod, "reply_of", lambda ep, cfg: dataclasses.replace(real(ep, cfg), problem=None))
    d = decide(issue(("implement", "I opened a pull request.")))
    assert (d.row, d.reason, d.prompt) == ("E15", "E15_UNREADABLE", None)


@pytest.mark.rule("D-30", "D-32", "E15", "E15_UNREADABLE")
def test_e15_a_persons_recheck_does_not_send_a_failed_reply_to_pixi(monkeypatch) -> None:
    with_reply_facts(monkeypatch, problem=reply_problem("empty"))
    s = issue(("implement", "I opened a pull request."))
    v = view_of(s)
    assert xl_mod.decide_reply(v, IMPL, v.p, None, recheck="person").reason == "E15_UNREADABLE"
    assert xl_mod.decide_reply(v, IMPL, v.p, None, recheck="technical").reason == "E15_RETRY_FORMAT"


@pytest.mark.rule("D-30", "D-32", "E14", "E15_THIRD_ERROR")
def test_e14_retry_keeps_the_fix_first_try(monkeypatch) -> None:
    # D-30 (to guard against): a technical retry (E14) of a prompt that is the second try must not erase the paragraph, or the
    # send-back would start from try 1 again and never end
    s = issue(errored("implement", sid="a"))
    d = decide(s, tries=2, code="format")
    assert (d.row, d.reason, d.add, d.remove) == ("E14", "E14_RETRY", frozenset(), frozenset())
    assert d.prompt == ("implement", xp.ExecContext(kind="implement", fix_first=xp.FixFirst(2, 3, "format", "x")))
    # the E14 counter is its own: three errored runs of the second try stop it, whatever the tries
    s3 = issue(*[errored("implement", sid=f"e{i}") for i in range(3)])
    assert decide(s3, tries=2, code="format").reason == "E15_THIRD_ERROR"
    # and a reply of the retried prompt that fails again is the third try, then a person
    third = decide(issue(("implement", "I opened a pull request.")), tries=3, code="format")
    assert third.reason == "E15_UNREADABLE"


@pytest.mark.rule("D-32", "D-38", "E14", "E6")
def test_e14_and_program_e6_keep_the_stop_line() -> None:
    line = xp.StopLine("implement", "I need the staging login to check the form.", "pixi")
    d = decide(issue(errored("implement", sid="a")), stopped=line)
    assert (d.row, d.prompt[1].stopped) == ("E14", line)
    # the program's own E6 (the label of the same step put on again after its prompt) posts the step with the same line
    history, comments, _ = story(impl_step())
    s = xsnap([IMPL], history=[*history, human(500, remove=[IMPL]), human(501, add=[IMPL])], comments=comments)
    e6 = decide(s, stopped=line)
    assert (e6.row, e6.prompt[0], e6.prompt[1].stopped, e6.prompt[1].fix_first) == ("E6", "implement", line, None)
    # a step of another kind does not take it over
    review = xsnap([CR], history=[*history, prog(40, add=[CR], remove=[IMPL])], comments=comments)
    assert decide(review, gh=gh_view(happy_store()), stopped=line).prompt[1].stopped is None


@pytest.mark.rule("D-32", "D-28", "D-30", "E4", "E15")
def test_the_try_counter_is_shared_across_failure_kinds(monkeypatch) -> None:
    # BER-994 (mi-bolt#442): draft (try 1) -> a reply that cannot be read (try 2) -> draft again (try 3) = a person
    calls = record_fix_first_text(monkeypatch)
    url = pr_url_of(442)
    store = pr_store("BER-994", 442, draft=True)
    gh = gh_view(store, number=442)
    first = decide(issue(impl_step(impl_reply(url)), identifier="BER-994"), gh=gh)
    assert (first.reason, first.prompt[1].fix_first.try_no) == ("E4_RETRY", 2)
    with_reply_facts(monkeypatch, problem=reply_problem("empty"))
    second = decide(issue(("implement", "..."), identifier="BER-994"), tries=2, code="draft_base")
    assert (second.reason, second.prompt[1].fix_first) == ("E15_RETRY_FORMAT", xp.FixFirst(3, 3, "format", "<format>"))
    third = decide(issue(("implement", "..."), identifier="BER-994"), tries=3, code="format")
    assert (third.row, third.reason, third.prompt) == ("E15", "E15_UNREADABLE", None)
    last = decide(issue(impl_step(impl_reply(url)), identifier="BER-994"), gh=gh, tries=3, code="format")
    assert (last.row, last.reason, last.prompt) == ("E4", "E4_PR_CHECK", None) and last.comment[1]["tries"] == "3"
    assert [c[0] for c in calls] == ["draft_base", "format"]


# --- D-31 and M3: Needs human from a draft pull request whose CI is green ---------------------------------------------------

MIM_482_LINK = pr_url_of(265, "agent-native")
MIM_482_NEEDS_HUMAN = f"Needs human: I cannot mark the pull request ready: {MIM_482_LINK} stays a draft for me."


def mim_482(**changes):
    """MIM-482: agent-native#265, a draft with its CI as the happy pull request has it (3 passing runs)."""
    store = pr_store("MIM-482", 265, repo="agent-native", draft=True, **changes)
    return store, store.prs[("agent-native", 265)]["head"]["sha"]


def mim_482_issue(reply: str = MIM_482_NEEDS_HUMAN, **kw):
    return issue(impl_step(reply), identifier="MIM-482", **kw)


@pytest.mark.rule("D-31", "E5")
def test_e05_draft_and_green_ci_goes_back_to_pixi(monkeypatch) -> None:
    calls = record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    s = mim_482_issue()
    need = needs_pr(s)
    assert (need.repo, need.number, need.gate) == ("agent-native", 265, True)  # the workflow runs of the head commit are needed
    d = decide(s, gh=gh_view(store, "agent-native", 265, gate=True))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E5", "E5_RETRY_DRAFT_GREEN", frozenset(), frozenset(), None)
    assert d.prompt == ("implement", xp.ExecContext(kind="implement", fix_first=xp.FixFirst(2, 3, "draft_green", "<draft_green>")))
    assert calls == [("draft_green", "implement", "en", {"pr": "agent-native#265", "sha": sha})]
    assert assemble(d)


@pytest.mark.rule("D-31", "D-34", "E5")
def test_e05_a_fix_that_stops_on_its_own_draft_pull_request_goes_back_in_the_same_round(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, needs_human_pr_url=PR_URL)
    s = issue(impl_step(), review_step(CHANGES), fix_step(f"Needs human: {PR_URL} is a draft and I cannot change it", findings=(f(1),)))
    store = store_with(draft=True)
    d = decide(s, gh=gh_view(store, gate=True))
    assert (d.row, d.reason) == ("E5", "E5_RETRY_DRAFT_GREEN")
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.fix_first.code) == ("fix", 1, "draft_green")
    # another pull request in the text is not the one the fix was sent to: a person
    with_reply_facts(monkeypatch, needs_human_pr_url=pr_url_of(999))
    assert decide(s).row == "E5" and decide(s).reason == "E5_NEEDS_HUMAN"


@pytest.mark.rule("D-31", "E5", "D-56")
def test_e05_draft_with_running_ci_waits(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    store.set_runs("agent-native", sha, "s2_derived_runs_in_progress.json")
    s = mim_482_issue()
    ended = view(s).p.session.ended_at
    d = decide(s, gh=gh_view(store, "agent-native", 265, gate=True), now=ended + timedelta(minutes=5))
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == ("wait", "E5_WAIT_CI", frozenset(), frozenset(), None, None)


@pytest.mark.rule("D-31", "E5", "D-56")
def test_e05_draft_running_ci_turns_green_goes_back_to_pixi(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    s = mim_482_issue()
    ended = view(s).p.session.ended_at
    store.set_runs("agent-native", sha, "s2_derived_runs_in_progress.json")
    gh_view_running = gh_view(store, "agent-native", 265, gate=True)
    assert decide(s, gh=gh_view_running, now=ended + timedelta(minutes=10)).reason == "E5_WAIT_CI"
    store.set_runs("agent-native", sha, "s2_gh_runs_mibolt424.json")  # the next round: the runs finished
    d = decide(s, gh=gh_view(store, "agent-native", 265, gate=True), now=ended + timedelta(minutes=13))
    assert (d.row, d.reason) == ("E5", "E5_RETRY_DRAFT_GREEN")


@pytest.mark.rule("D-31", "E5", "D-56")
def test_e05_draft_ci_still_running_after_the_limit_goes_to_a_person(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    store.set_runs("agent-native", sha, "s2_derived_runs_in_progress.json")
    s = mim_482_issue()
    ended = view(s).p.session.ended_at
    gh = gh_view(store, "agent-native", 265, gate=True)
    assert decide(s, gh=gh, now=ended + timedelta(seconds=CFG.ci_wait_max_seconds - 1)).reason == "E5_WAIT_CI"
    d = decide(s, gh=gh, now=ended + timedelta(seconds=CFG.ci_wait_max_seconds))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == (
        "E5", "E5_NEEDS_HUMAN", frozenset({NH}), frozenset({IMPL}), ("E5_NEEDS_HUMAN", {"step": "implement"})
    )


@pytest.mark.rule("D-31", "E5")
def test_e05_draft_with_red_ci_or_without_runs_goes_to_a_person(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    s = mim_482_issue()
    store.set_runs("agent-native", sha, "s2_derived_runs_failed.json")
    assert decide(s, gh=gh_view(store, "agent-native", 265, gate=True)).reason == "E5_NEEDS_HUMAN"  # a run failed
    del store.runs[("agent-native", sha)]
    d = decide(s, gh=gh_view(store, "agent-native", 265, gate=True))  # no run at all: "green" needs at least one
    assert (d.reason, d.prompt) == ("E5_NEEDS_HUMAN", None)


@pytest.mark.rule("D-31", "E5")
def test_e05_without_link_or_not_draft_stays_e05(monkeypatch) -> None:
    store, _ = mim_482()
    # no link in the text: no GitHub read at all
    assert decide(mim_482_issue("Needs human: the preview needs a login")).reason == "E5_NEEDS_HUMAN"
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    ready = pr_store("MIM-482", 265, repo="agent-native")  # not a draft
    assert decide(mim_482_issue(), gh=gh_view(ready, "agent-native", 265, gate=True)).reason == "E5_NEEDS_HUMAN"
    closed = pr_store("MIM-482", 265, repo="agent-native", draft=True, state="closed")
    assert decide(mim_482_issue(), gh=gh_view(closed, "agent-native", 265, gate=True)).reason == "E5_NEEDS_HUMAN"
    missing = gh_view(store, "agent-native", 999, gate=True)
    with_reply_facts(monkeypatch, needs_human_pr_url=pr_url_of(999, "agent-native"))
    assert decide(mim_482_issue(), gh=missing).reason == "E5_NEEDS_HUMAN"  # 404: nothing to mark ready
    # a link that is not a pull request of ours is no link
    with_reply_facts(monkeypatch, needs_human_pr_url="https://example.com/x/y/pull/1")
    assert decide(mim_482_issue()).reason == "E5_NEEDS_HUMAN"


@pytest.mark.rule("D-31", "D-32", "E5")
def test_e05_third_draft_with_green_ci_asks_a_person_and_a_persons_recheck_never_sends_it_back(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, _ = mim_482()
    gh = gh_view(store, "agent-native", 265, gate=True)
    d = decide(mim_482_issue(), gh=gh, tries=3, code="draft_green")
    assert (d.reason, d.comment) == ("E5_NEEDS_HUMAN", ("E5_NEEDS_HUMAN", {"step": "implement"}))
    v = view_of(mim_482_issue())
    assert xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="person").reason == "E5_NEEDS_HUMAN"
    assert xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="technical").reason == "E5_RETRY_DRAFT_GREEN"


@pytest.mark.rule("D-31", "E5")
def test_needs_human_pr_link_is_not_the_pr_url(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    v = view(mim_482_issue())
    assert xl_mod.needs_human_pr_url(v) == MIM_482_LINK
    assert v.pr_url() is None  # the link feeds neither the review nor the awaiting-merge gate nor the E14 retry
    # a reply that is not a Needs human, a review prompt and an unfinished prompt give none
    assert xl_mod.needs_human_pr_url(view(issue(impl_step()))) is None
    assert xl_mod.needs_human_pr_url(view(issue(("implement", None)))) is None
    assert xl_mod.needs_human_pr_url(view(issue(impl_step(), review_step(CHANGES)))) is None


# --- D-33, D-34: a review that stopped, a fix that stopped --------------------------------------------------------------------


@pytest.mark.rule("D-33", "E12", "E12_NEEDS_HUMAN")
def test_a_review_after_a_needs_human_review_gets_the_next_number_and_uses_no_round() -> None:
    # BER-997 (mi-bolt#491): review 2 stopped (Needs human); the person's answer runs review 3, no fix between
    url = pr_url_of(491)
    steps = [
        impl_step(impl_reply(url)),
        review_step(CHANGES, pr_url=url),
        fix_step(fix_reply([(1, "Fixed", "wrapped the label")]), pr_url=url, findings=(f(1),)),
        review_step(review_reply("Needs human", [(1, "Open", "could not check")], blocked="the preview needs a login"),
                    pr_url=url, round=2, next_finding=3, previous_findings=(xp.PrevFinding(f(1), "Fixed", "wrapped the label"),)),
    ]
    s = issue(*steps, identifier="BER-997")
    v = view(s)
    assert (v.reviews_done, v.rounds_used) == (2, 1)
    ctx = v.ctx_review(url, pr_stub(url))
    assert (ctx.round, ctx.pr_url) == (3, url)
    assert [x.finding.id for x in ctx.previous_findings] == [1]  # F1 is still open: the new review sees it
    d = decide(s)
    assert (d.row, d.reason, d.comment) == ("E12", "E12_NEEDS_HUMAN", ("E12_NEEDS_HUMAN", {}))


@pytest.mark.rule("D-70", "E3")
def test_the_stage_2_review_context_takes_its_owner_from_the_configured_setting() -> None:
    # BER-985: a wrong owner (not only a missing one) must show up here, through ExecView.ctx_review
    url = pr_url_of(491)
    s = issue(impl_step(impl_reply(url)), identifier="BER-985")
    other = dataclasses.replace(CFG, github_owner="example-org")
    ctx = view(s, other).ctx_review(url, pr_stub(url))
    assert ctx.github_owner == "example-org"


def pr_stub(url: str):
    """A pull request object for the contexts that only read its head (the happy one under another number)."""
    return gh_view(pr_store("BER-1", int(url.rsplit("/", 1)[1])), number=int(url.rsplit("/", 1)[1])).pr


@pytest.mark.rule("D-34", "E5", "E9", "E10")
def test_rounds_used_skips_a_needs_human_and_an_unreadable_fix() -> None:
    steps = rounds_steps(2)  # impl, review 1, fix 1, review 2, fix 2, review 3: all readable
    assert view(issue(*steps)).rounds_used == 2
    # fix 3 stopped with a question: it is not a round, so the next fix is round 3 again
    stopped = issue(*steps, fix_step("Needs human: I need the staging password", round=3, findings=(f(3),)))
    v = view(stopped)
    assert v.rounds_used == 2 and v.budget == CFG.max_rounds and not v.fix_awaits_review()
    assert v.ctx_fix(PR_URL).round == 3
    # an unreadable fix 3 is no round either
    unreadable = issue(*steps, fix_step("done", round=3, findings=(f(3),)))
    assert view(unreadable).rounds_used == 2
    # the same holds for the budget before a send-back
    sb = sent_back_issue(1)
    assert view(sb).rounds_used == 4 and view(sb).budget == 5


# --- D-47: the "sent back" mark belongs to the pull request ----------------------------------------------------------------------


def restarted_issue(second_pr: int, *, sent_back_in_second_run: bool = False):
    """BER-985 (mi-bolt#516): a send-back in a first run, a restart (pixi-execute off and on, E1), and a second run
    that follows pull request ``second_pr``."""
    first_url, second_url = pr_url_of(516), pr_url_of(second_pr)
    sb_line = xp.SENT_BACK_LINE.format(extra=2) + "\nThe next fix prompt carries the request."
    sent_back = [lambda t: prog(t, add=[FIX], remove=[CR]), lambda t: comment("sb1", at(t), user_id=PROGRAM_ID, body=sb_line)]
    h1, c1, _ = story(
        impl_step(impl_reply(first_url)), review_step(CHANGES, pr_url=first_url), fix_step(fix_reply(), pr_url=first_url, findings=(f(1),)),
        gate=AM, start=10, inject={2: (sent_back, FIX)},
    )
    second = [impl_step(impl_reply(second_url)), review_step(APPROVE, pr_url=second_url)]
    inject = {2: ([lambda t: comment("sb2", at(t), user_id=PROGRAM_ID, body=sb_line)], None)} if sent_back_in_second_run else None
    h2, c2, current = story(*second, start=20_000, inject=inject)
    restart = [prog(15_000, remove=[AM, EXE]), human(15_500, add=[EXE])]
    return xsnap([current], history=[*h1, *restart, *h2], comments=[*c1, *c2], identifier="BER-985")


@pytest.mark.rule("D-47", "E8")
def test_pr_sent_back_before_reads_the_prompts_and_comments_per_pull_request() -> None:
    v = view(restarted_issue(516))
    assert v.sent_back_at is None  # nothing since the latest E1
    assert v.pr_sent_back_before(pr_url_of(516)) is True  # the same pull request after the restart: no automatic merge
    assert v.pr_sent_back_reason(pr_url_of(516)) == xl_mod.SENT_BACK_BEFORE_RESTART_REASON
    assert v.pr_sent_back_before(pr_url_of(517)) is False  # a new pull request may merge
    assert v.pr_sent_back_before(None) is False
    # a send-back of this run says so
    now = view(restarted_issue(517, sent_back_in_second_run=True))
    assert now.pr_sent_back_reason(pr_url_of(517)) == mg_module.SENT_BACK_ONCE_REASON
    assert now.pr_sent_back_reason(pr_url_of(516)) == xl_mod.SENT_BACK_BEFORE_RESTART_REASON


@pytest.mark.rule("D-47", "E8")
def test_a_manual_only_of_the_program_marks_its_pull_request_and_an_unplaced_mark_marks_every_one() -> None:
    url = pr_url_of(516)
    s = issue(impl_step(impl_reply(url)), review_step(CHANGES, pr_url=url), extra_history=[prog(500, add=[MO], remove=[CR])])
    v = view(s)
    assert v.pr_sent_back_before(url) and not v.pr_sent_back_before(pr_url_of(517))
    # a send-back written before any prompt that names a pull request cannot be placed: it counts for every pull request
    early = issue(impl_step(), extra_comments=[comment("sb", at(5), user_id=PROGRAM_ID, body=xp.SENT_BACK_LINE.format(extra=2))])
    assert view(early).pr_sent_back_before(pr_url_of(517)) is True


@pytest.mark.rule("D-47", "E8")
def test_the_merge_gate_gets_the_reason_of_the_pull_request_not_of_the_issue(monkeypatch) -> None:
    seen = spy_gate(monkeypatch)
    # the same pull request after the restart: the gate is told why, and it fails the rounds condition
    d = decide(restarted_issue(516), gh=gh_view(pr_store("BER-985", 516), number=516, gate=True))
    assert seen[-1]["sent_back_reason"] == xl_mod.SENT_BACK_BEFORE_RESTART_REASON and seen[-1]["sent_back"] is True
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_NO") and "- rounds: fail" in d.comment_text
    # a new pull request: nothing is held against it
    d = decide(restarted_issue(517), gh=gh_view(pr_store("BER-985", 517), number=517, gate=True))
    assert seen[-1]["sent_back_reason"] is None and seen[-1]["sent_back"] is False
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_YES")
    # a send-back of this run keeps its old reason
    decide(restarted_issue(517, sent_back_in_second_run=True), gh=gh_view(pr_store("BER-985", 517), number=517, gate=True))
    assert seen[-1]["sent_back_reason"] == mg_module.SENT_BACK_ONCE_REASON


def spy_gate(monkeypatch) -> list[dict]:
    """Record the keywords of every ``merge_gate`` call and let the real gate answer."""
    seen: list[dict] = []
    real = mg_module.merge_gate

    def merge_gate(**kw):
        seen.append(kw)
        return real(**kw)

    monkeypatch.setattr(mg_module, "merge_gate", merge_gate)
    return seen


# --- D-48 and TECH-26: a person closes the issue ----------------------------------------------------------------------------------


def closed_by_a_person(label: str, state: str = "completed", **kw):
    return at_label(label, state=state, extra_history=[human(700, to_state=state)], **kw)


@pytest.mark.rule("D-48", "E18")
def test_e18_done_by_a_person_takes_execute_off() -> None:
    # BER-1011 (mi-bolt#520): merged, and two minutes later a person moves the issue to Done: E18 runs instead of E20
    url = pr_url_of(520)
    history, comments, _ = story(impl_step(impl_reply(url)), review_step(APPROVE, pr_url=url), gate=AM)
    s = xsnap([AM], state="completed", history=[*history, human(700, to_state="completed")], comments=comments, identifier="BER-1011")
    d = decide(s)  # no GitHub read: nothing to compare
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == ("E18", "E18_TAKEOVER_CLOSED", frozenset(), frozenset({AM, EXE}), None, None)


@pytest.mark.rule("D-48", "E18")
def test_e18_backlog_keeps_execute() -> None:
    for label in (IMPL, CR, FIX, AM, NH):
        d = decide(closed_by_a_person(label, "backlog"))
        assert (d.reason, d.remove) == ("E18_TAKEOVER_STATE", frozenset({label})), label


@pytest.mark.rule("D-48", "D-50", "E18")
def test_e18_done_takes_would_merge_off_with_the_work_label_and_execute() -> None:
    # TECH-26 override (owner, 2026-10-21T08:40:20Z, "Minden címke lemegy"): a person closes the issue, the pull request
    # is still open, nothing is merged: the label that says "would merge" goes all the same, and nothing is read from GitHub
    s = closed_by_a_person(AM, labels=[WOULD])
    d = decide(s)  # no gh: a read would raise NeedGitHub
    assert (d.row, d.reason, d.add, d.remove, d.comment, d.prompt) == ("E18", "E18_TAKEOVER_CLOSED", frozenset(), frozenset({AM, EXE, WOULD}), None, None)
    assert (d.log_event, d.log) == (None, {})


@pytest.mark.rule("D-50", "D-48", "E18")
def test_e18_every_closed_state_takes_would_merge_off_whatever_was_merged() -> None:
    other = pr_store("BER-1", 431, state="closed", merged=True, head_sha="9" * 40, merge_commit_sha="c" * 40)
    same = pr_store("BER-1", 431, state="closed", merged=True, merge_commit_sha="c" * 40)
    for state in ("completed", "canceled", "duplicate"):
        s = closed_by_a_person(AM, state, labels=[WOULD])
        for gh in (None, gh_view(happy_store()), gh_view(other), gh_view(same), GhView("mi-bolt", 431, None, unreadable=True)):
            d = decide(s, gh=gh)
            assert (d.row, d.reason, d.remove, d.log_event) == ("E18", "E18_TAKEOVER_CLOSED", frozenset({AM, EXE, WOULD}), None), (state, gh)


@pytest.mark.rule("D-48", "D-50", "E18")
def test_e18_closed_without_the_would_merge_label_or_a_workspace_label_removes_no_more() -> None:
    assert decide(closed_by_a_person(AM)).remove == frozenset({AM, EXE})
    assert decide(closed_by_a_person(IMPL, "canceled")).remove == frozenset({IMPL, EXE})
    no_label = dataclasses.replace(XL, would_merge=None)
    assert decide(closed_by_a_person(AM, labels=[WOULD]), xl=no_label).remove == frozenset({AM, EXE})


@pytest.mark.rule("D-48", "D-50", "E18")
def test_e18_backlog_and_triage_keep_would_merge() -> None:
    # the override is for Done, Canceled and Duplicate only
    for state in ("backlog", "triage"):
        d = decide(closed_by_a_person(AM, state, labels=[WOULD]))
        assert (d.reason, d.remove) == ("E18_TAKEOVER_STATE", frozenset({AM})), state


@pytest.mark.rule("D-48", "E18")
def test_e18_never_takes_the_type_label_off() -> None:
    # owner, 2026-10-21T09:10:49Z, "Maradjon": pixi-bug / pixi-feature / pixi-improvement / pixi-research stay on a closed issue
    for state in ("completed", "canceled", "duplicate", "backlog", "triage"):
        s = closed_by_a_person(AM, state, labels=[WOULD])
        assert BUG in s.label_ids
        assert BUG not in decide(s).remove, state


# --- D-50: the would-merge label is fresh -------------------------------------------------------------------------------------------


@pytest.mark.rule("D-50", "E8")
def test_shadow_no_takes_would_merge_off() -> None:
    # BER-1013 (mi-bolt#522): an earlier "yes" is on the issue, the new gate says no
    url = pr_url_of(522)
    s = issue(impl_step(impl_reply(url)), review_step(review_reply("Approve", risk="HIGH"), pr_url=url), labels=[WOULD], identifier="BER-1013")
    d = decide(s, gh=gh_view(pr_store("BER-1013", 522), number=522, gate=True))
    assert (d.reason, d.add, d.remove) == ("E8_SHADOW_NO", frozenset({AM}), frozenset({CR, WOULD}))
    # a "yes" keeps the label it finds, and adds it
    yes = issue(impl_step(impl_reply(url)), review_step(APPROVE, pr_url=url), labels=[WOULD], identifier="BER-1013")
    d = decide(yes, gh=gh_view(pr_store("BER-1013", 522), number=522, gate=True))
    assert (d.reason, d.add, d.remove) == ("E8_SHADOW_YES", frozenset({AM, WOULD}), frozenset({CR}))
    # without the label (or without the label in the workspace) nothing is taken off
    assert decide(issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", risk="HIGH"))), gh=gh_view(happy_store(), gate=True)).remove == frozenset({CR})
    none = dataclasses.replace(XL, would_merge=None)
    assert decide(s, gh=gh_view(pr_store("BER-1013", 522), number=522, gate=True), xl=none).remove == frozenset({CR})


@pytest.mark.rule("D-50", "E8", "E8_NOT_MERGED")
def test_a_not_merged_stop_takes_would_merge_off() -> None:
    s = issue(*rounds_steps(0, "approve"), labels=[WOULD])
    for cfg in (with_cfg(auto_merge_shadow=False), with_cfg(auto_merge=True)):
        risky = issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", risk="HIGH")), labels=[WOULD])
        d = decide(risky, cfg=cfg, gh=gh_view(happy_store(), gate=True))
        assert (d.reason, d.remove) == ("E8_NOT_MERGED", frozenset({CR, WOULD})), cfg.auto_merge
    assert decide(s, cfg=with_cfg(auto_merge_shadow=False), gh=gh_view(happy_store(), gate=True)).remove == frozenset({CR, WOULD})


@pytest.mark.rule("D-50", "E20")
def test_e20_other_commit_merged_takes_would_merge_off() -> None:
    s = at_label(AM, labels=[WOULD])
    other = pr_store("BER-1", 431, state="closed", merged=True, head_sha="9" * 40, merge_commit_sha="c" * 40)
    d = decide(s, gh=gh_view(other))
    assert (d.row, d.reason, d.remove) == ("E20", "E20_MERGED", frozenset({AM, EXE, WOULD}))
    assert d.log_event == "mi_issue_forge_merge_seen" and d.log["judged_sha"] == HEAD and d.log["would_merge_removed"] is True
    assert d.log["merged_head_sha"] == "9" * 40 and d.log["merge_commit_sha"] == "c" * 40


@pytest.mark.rule("D-50", "E20")
def test_e20_the_judged_commit_merged_keeps_would_merge() -> None:
    merged = store_with(state="closed", merged=True, merge_commit_sha="c" * 40)
    d = decide(at_label(AM, labels=[WOULD]), gh=gh_view(merged))
    assert (d.remove, d.log["would_merge_removed"]) == (frozenset({AM, EXE}), False)
    # no label: nothing to take off, and the line is written all the same
    assert decide(at_label(AM), gh=gh_view(merged)).log_event == "mi_issue_forge_merge_seen"


# --- D-49: the quote of the Risk basis ----------------------------------------------------------------------------------------------


QUOTE_MISSING = ("- `+ const total = 0;` (frontend/src/cart.ts) — the total starts at zero",)


def risk_quote_fails(monkeypatch, *, also: tuple[str, ...] = ()) -> None:
    """The gate the S3 slice fills answers that the Risk basis quotes lines that are not in the diff (``also``: other
    conditions fail as well)."""
    real = mg_module.merge_gate

    def merge_gate(**kw):
        result = real(**kw)
        bad = {"risk": mg_module.Condition("risk", False, "Risk: LOW, but a quoted line is not in the diff")}
        bad |= {name: mg_module.Condition(name, False, f"{name} fails") for name in also}
        conditions = tuple(bad.get(c.name, c) for c in result.conditions)
        return dataclasses.replace(
            result, conditions=conditions, would_merge=False, risk_quote_missing=QUOTE_MISSING, pixi_fixable=("risk_quote",)
        )

    monkeypatch.setattr(mg_module, "merge_gate", merge_gate)


@pytest.mark.rule("D-49", "E7", "E8")
def test_real_mode_risk_quote_reruns_the_review(monkeypatch) -> None:
    # BER-1012 (mi-bolt#521, cart.ts): the quote is not in the diff, and it is the only condition that fails
    calls = record_fix_first_text(monkeypatch)
    risk_quote_fails(monkeypatch)
    url = pr_url_of(521)
    s = issue(impl_step(impl_reply(url)), review_step(APPROVE, pr_url=url), identifier="BER-1012")
    d = decide(s, cfg=with_cfg(auto_merge=True), gh=gh_view(pr_store("BER-1012", 521), number=521, gate=True))
    assert (d.row, d.reason, d.add, d.remove, d.merge, d.comment) == ("E7", "E7_RISK_QUOTE_RETRY", frozenset(), frozenset(), None, None)
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url, ctx.head_sha) == ("pr_review", 1, url, HEAD)  # the same review number
    assert ctx.fix_first == xp.FixFirst(2, 3, "risk_quote", "<risk_quote>")
    assert calls == [("risk_quote", "pr_review", "en", {"lines": QUOTE_MISSING[0]})]
    # the review of the retry sees the findings as they were before the reply it replaces
    assert ctx.next_finding == 1 and ctx.previous_findings == ()
    assert assemble(d)


@pytest.mark.rule("D-49", "E8", "E8_NOT_MERGED")
def test_real_mode_risk_quote_is_e8_when_it_is_not_the_only_failure(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    s = approve_issue()
    gh = gh_view(happy_store(), gate=True)
    risk_quote_fails(monkeypatch, also=("size",))
    d = decide(s, cfg=with_cfg(auto_merge=True), gh=gh)
    assert (d.row, d.reason) == ("E8", "E8_NOT_MERGED") and d.prompt is None
    assert "risk: Risk: LOW, but a quoted line is not in the diff; size: size fails" == d.comment[1]["failed"]
    # a person's recheck asks a person: it goes to E8 as before, not back to Pixi
    v = view_of(s, cfg=with_cfg(auto_merge=True))
    assert xl_mod.decide_reply(v, CR, v.p, gh, recheck="person").row == "E8"


@pytest.mark.rule("D-49", "D-64", "D-32", "E7")
def test_real_mode_gate_third_try_asks_a_person(monkeypatch) -> None:
    # the third failure of the gate is no E8 and no fourth try: pixi-needs-human with the E7_GATE_NEEDS_HUMAN comment
    record_fix_first_text(monkeypatch)
    risk_quote_fails(monkeypatch)
    s = approve_issue()
    gh = gh_view(happy_store(), gate=True)
    d = decide(s, cfg=with_cfg(auto_merge=True), gh=gh, tries=3, code="risk_quote")
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E7", "E7_GATE_NEEDS_HUMAN", frozenset({NH}), frozenset({CR}), None)
    assert d.comment[0] == "E7_GATE_NEEDS_HUMAN"
    assert d.comment[1]["tries"] == 3 and d.comment[1]["pr_url"] == PR_URL
    assert d.comment[1]["failed"].startswith("risk: Risk: LOW, but a quoted line is not in the diff")
    # the second try is still a send-back (try 3 of 3)
    again = decide(s, cfg=with_cfg(auto_merge=True), gh=gh, tries=2, code="risk_quote")
    assert (again.reason, again.prompt[1].fix_first.try_no) == ("E7_RISK_QUOTE_RETRY", 3)


@pytest.mark.rule("D-49", "D-64", "D-50", "E7")
def test_gate_stop_takes_a_stale_would_merge_off(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    risk_quote_fails(monkeypatch)
    s = approve_issue(labels=[WOULD])
    d = decide(s, cfg=with_cfg(auto_merge=True), gh=gh_view(happy_store(), gate=True), tries=3, code="risk_quote")
    assert (d.reason, d.remove) == ("E7_GATE_NEEDS_HUMAN", frozenset({CR, WOULD}))


@pytest.mark.rule("D-49", "E8")
def test_shadow_risk_quote_is_only_the_reason_in_the_comment(monkeypatch) -> None:
    risk_quote_fails(monkeypatch)
    d = decide(approve_issue(), gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason, d.prompt) == ("E8", "E8_SHADOW_NO", None)
    assert "- risk: fail — Risk: LOW, but a quoted line is not in the diff" in d.comment_text


# --- D-51: Fixed, but no new commit ---------------------------------------------------------------------------------------------------


def fix_without_commit_issue(reply: str, **ctx):
    url = pr_url_of(523)
    return issue(
        impl_step(impl_reply(url)), review_step(CHANGES, pr_url=url), fix_step(reply, pr_url=url, findings=(f(1),), **ctx),
        identifier="BER-1014",
    )


@pytest.mark.rule("D-51", "E13")
def test_fix_with_fixed_but_no_new_commit_goes_back(monkeypatch) -> None:
    # BER-1014 (mi-bolt#523): the reply says Fixed and the head is still the commit the review judged
    calls = record_fix_first_text(monkeypatch)
    s = fix_without_commit_issue(fix_reply([(1, "Fixed", "wrapped the label")]))
    d = decide(s, gh=gh_view(pr_store("BER-1014", 523), number=523))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E13", "E13_NO_COMMIT_RETRY", frozenset(), frozenset(), None)
    kind, ctx = d.prompt
    assert (kind, ctx.round, [x.id for x in ctx.findings], ctx.fix_first) == ("fix", 1, [1], xp.FixFirst(2, 3, "no_commit", "<no_commit>"))
    assert calls == [("no_commit", "fix", "en", {"sha": HEAD})]
    assert view(s).rounds_used == 1  # no new round: the same fix is posted again
    assert assemble(d)
    # a new commit makes it the review
    assert decide(s, gh=gh_view(pr_store("BER-1014", 523, head_sha="9" * 40), number=523)).reason == "E13_REVIEW"


@pytest.mark.rule("D-51", "E13")
def test_fix_all_not_fixed_without_commit_is_fine() -> None:
    s = fix_without_commit_issue(fix_reply([(1, "Not fixed", "this is intended: the button wraps on purpose")]))
    d = decide(s, gh=gh_view(pr_store("BER-1014", 523), number=523))
    assert (d.row, d.reason, d.prompt[0]) == ("E13", "E13_REVIEW", "pr_review")


@pytest.mark.rule("D-51", "E13")
def test_fix_with_only_the_request_fixed_and_no_commit_goes_back_too() -> None:
    req = xp.Request("a person", "2026-10-20", "Also cover the empty cart.")
    s = fix_without_commit_issue(fix_reply([(1, "Not fixed", "intended"), ("Request", "Fixed", "covered")]), requests=(req,))
    d = decide(s, gh=gh_view(pr_store("BER-1014", 523), number=523))
    assert d.reason == "E13_NO_COMMIT_RETRY"


@pytest.mark.rule("D-51", "D-32", "E13", "E13_NO_COMMIT")
def test_fix_third_try_without_commit_asks_a_person_with_the_fix_round_kept() -> None:
    # the third try has a comment of its own (not the one of an unreadable reply): the tries, the pull request, the head
    s = fix_without_commit_issue(fix_reply([(1, "Fixed", "wrapped the label")]))
    d = decide(s, gh=gh_view(pr_store("BER-1014", 523), number=523), tries=3, code="no_commit")
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E13", "E13_NO_COMMIT", frozenset({NH}), frozenset({FIX}), None)
    assert d.comment == ("E13_NO_COMMIT", {"tries": 3, "pr": "mi-bolt#523", "sha": HEAD[:7]})
    en = xp.exec_program_text(*d.comment[:1], "en", **d.comment[1])
    assert en.splitlines()[0] == "mi-issue-forge: Pixi said the fix was done, but no new commit arrived, so I stopped."
    assert "in 3 tries the fix reply said Fixed" in en and "mi-bolt#523 is still f364e44" in en
    hu = xp.exec_program_text(*d.comment[:1], "hu", **d.comment[1])
    assert "3 próbában" in hu and "pixi-needs-human" in hu


@pytest.mark.rule("D-51", "D-28", "E13")
def test_the_retried_fix_carries_the_request_and_the_stop_line_of_the_first() -> None:
    line = xp.StopLine("fix", "I need the staging login.", "pixi")
    s = sent_back_issue(1, end_with="fix")  # fix 4 answered the request
    d = decide(s, gh=gh_view(happy_store()), stopped=line)
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E13_NO_COMMIT_RETRY", "fix", 4)
    assert [r.body for r in d.prompt[1].requests] == ["Please also cover the empty cart."] and d.prompt[1].stopped == line


# --- TECH-B4, TECH-B7 ------------------------------------------------------------------------------------------------------------------------


@pytest.mark.rule("E4_PR_CHECK", "E4")
@pytest.mark.parametrize(
    ("identifier", "head_ref", "accepted"),
    [
        ("MIM-48", "eggp/mim-482-fix", False),  # the branch of another issue
        ("MIM-48", "eggp/mim-48-fix", True),
        ("MIM-48", "MIM-48", True),
        ("MIM-48", "eggp/MIM-48", True),
        ("MIM-48", "eggp/xmim-48-fix", False),  # a letter before
        ("MIM-48", "eggp/7mim-48", False),  # a digit before
        ("MIM-48", "eggp/mim-480", False),
        ("MIM-48", "eggp/mim-48_the_change", True),
        ("BER-1", "greg/ber-1-halloween-demo-seed", True),
        ("BER-1", "greg/ber-10-halloween-demo-seed", False),
    ],
)
def test_head_ref_mim_48_does_not_accept_mim_482_branch(identifier, head_ref, accepted) -> None:
    view_ = gh_view(pr_store(identifier, 431, head_ref=head_ref))
    codes = [c for c, _ in xl_mod.pr_check_failures(identifier, PR_URL, view_, CFG)]
    assert ("head_ref" not in codes) is accepted, head_ref


@pytest.mark.rule("D-57", "E3", "E9")
def test_preview_comes_only_from_the_same_pull_request() -> None:
    old, new = pr_url_of(430), pr_url_of(431)
    s = issue(
        impl_step(impl_reply(old, "https://bolt-pr-430.mimukodik.hu")),
        impl_step(impl_reply(new, None)),  # the new pull request has no preview: "None: no preview in this repository"
    )
    v = view(s)
    assert v.preview() is None  # as before: the newest reply says none
    assert v.preview(old) == "https://bolt-pr-430.mimukodik.hu" and v.preview(new) is None
    assert v.preview_note(new) == "no preview in this repository" and v.preview_note(old) is None
    assert v.ctx_review(new, pr_stub(new)).preview is None  # not the preview of the other pull request
    assert v.ctx_review(old, pr_stub(old)).preview == "https://bolt-pr-430.mimukodik.hu"
    # a fix names its pull request in the prompt
    s = issue(
        impl_step(impl_reply(new)),
        review_step(CHANGES, pr_url=old),
        fix_step(fix_reply(preview="https://bolt-pr-430b.mimukodik.hu"), pr_url=old, findings=(f(1),)),
    )
    v = view(s)
    assert v.preview(old) == "https://bolt-pr-430b.mimukodik.hu" and v.preview(new) == PREVIEW


# --- D-54: Pixi mentioned in the pull request ------------------------------------------------------------------------------------------


def e26_issue(**kw):
    """BER-1016 (mi-bolt#524): a review runs on the pull request; the E1 was at second 10."""
    url = pr_url_of(524)
    return issue(
        impl_step(impl_reply(url)), ("pr_review", xsession("active"), ctx_for("pr_review", pr_url=url)), identifier="BER-1016", **kw
    )


MENTION_URL = "https://github.com/mimukodik/mi-bolt/pull/524#issuecomment-1"


def e26_view(*comments, **kw):
    return mentioned(pr_store("BER-1016", 524), *comments, number=524, **kw)


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_pixi_mentioned_in_the_pr_stops_the_step() -> None:
    s = e26_issue()
    need = xl_mod_need(s)
    assert (need.repo, need.number, need.mentions, need.optional, need.gate) == ("mi-bolt", 524, True, True, False)
    d = decide(s, gh=e26_view(ghc("greg", "@pixi-mimukodik please also fix the footer", iso(300), MENTION_URL)))
    assert (d.row, d.reason, d.add, d.remove) == ("E26", "E26_PIXI_IN_PR", frozenset({NH}), frozenset({CR}))
    assert d.comment == ("E26_PIXI_IN_PR", {"pr": "mi-bolt#524", "url": MENTION_URL})  # even while Pixi's session still runs
    # the handle is read as a word, and the case does not matter
    for body in ("hey @Pixi-Mimukodik, look", "(@pixi-mimukodik)", "@pixi-mimukodik"):
        assert decide(s, gh=e26_view(ghc("greg", body, iso(300)))).reason == "E26_PIXI_IN_PR", body
    assert "Pixi" in xp.exec_program_text(*d.comment[:1], "en", **d.comment[1])


def xl_mod_need(s):
    """The first ask of a working label with a known pull request, without a view (the call the round answers)."""
    with pytest.raises(NeedGitHub) as info:
        xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s, CFG), CFG, NOW, None)
    return info.value


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_older_mention_or_pixis_own_comment_is_ignored() -> None:
    s = e26_issue()
    waits = ExecDecision(row="wait", reason="C2_UNFINISHED")
    assert decide(s, gh=e26_view(ghc("greg", "@pixi-mimukodik hi", iso(-3600)))) == waits  # before the E1: another run's
    assert decide(s, gh=e26_view(ghc("pixi-mimukodik", "@pixi-mimukodik I am on it", iso(300)))) == waits  # Pixi itself
    assert decide(s, gh=e26_view(ghc("PIXI-MIMUKODIK", "@pixi-mimukodik I am on it", iso(300)))) == waits
    assert decide(s, gh=e26_view(ghc("greg", "thanks to @pixi-mimukodik-bot", iso(300)))) == waits  # another handle
    assert decide(s, gh=e26_view(ghc("greg", "mail me@pixi-mimukodik.example", iso(300)))) == waits  # an address
    assert decide(s, gh=e26_view(ghc("greg", "the pixi-mimukodik account", iso(300)))) == waits  # no @
    assert decide(s, gh=e26_view()) == waits  # nothing written
    # a deleted user's comment (no login) counts: it is not Pixi
    assert decide(s, gh=e26_view(ghc(None, "@pixi-mimukodik hi", iso(300)))).reason == "E26_PIXI_IN_PR"


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_after_continuation_old_mention_is_ignored() -> None:
    # the step was stopped by a mention at second 300 (the E26 comment at 310), a person continued; the old mention does
    # not stop the continued step again, a newer one does
    stop = pcomment("e26", 310, "E26_PIXI_IN_PR")
    s = e26_issue(extra_comments=[stop])
    old = ghc("greg", "@pixi-mimukodik please also fix the footer", iso(300))
    assert decide(s, gh=e26_view(old)).reason == "C2_UNFINISHED"
    newer = ghc("greg", "@pixi-mimukodik and the header", iso(400), MENTION_URL)
    d = decide(s, gh=e26_view(old, newer))
    assert (d.row, d.comment[1]["url"]) == ("E26", MENTION_URL)


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_the_oldest_mention_since_the_border_is_named() -> None:
    s = e26_issue()
    first = ghc("greg", "@pixi-mimukodik one", iso(300), "https://github.com/mimukodik/mi-bolt/pull/524#issuecomment-1")
    second = ghc("eggp", "@pixi-mimukodik two", iso(200), "https://github.com/mimukodik/mi-bolt/pull/524#issuecomment-2")
    assert decide(s, gh=e26_view(first, second)).comment[1]["url"].endswith("issuecomment-2")


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_an_unreadable_conversation_does_not_stop_the_step() -> None:
    # the optional read failed: the decision goes on as if nobody had mentioned Pixi (no E25, no stop)
    s = e26_issue()
    assert decide(s, gh=GhView("mi-bolt", 524, None, unreadable=True)).reason == "C2_UNFINISHED"
    # a view the caller did not read the conversation into holds no mention either
    assert decide(s, gh=gh_view(pr_store("BER-1016", 524), number=524)).reason == "C2_UNFINISHED"


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR")
def test_e26_asks_nothing_without_a_known_pull_request_and_at_a_gate() -> None:
    # no pull request yet: the implement step has nothing to be mentioned on
    s = issue(("implement", xsession("active")))
    assert xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s, CFG), CFG, NOW, None).reason == "C2_UNFINISHED"
    # a gate reads no conversation: the cost is for the working labels only
    nh = at_label(NH)
    assert xl_mod.decide_exec_in_progress(nh, LABELS, XL, eprompts(nh, CFG), CFG, NOW, None).reason == "gate_needs_human"
    am = at_label(AM)
    asked = needs(xl_mod.decide_exec_in_progress, am, LABELS, XL, eprompts(am, CFG), CFG, NOW, None)
    assert (asked.mentions, asked.optional) == (False, False)
    # E16 and E18 come first: a skipped issue is not asked
    skipped = at_label(CR, labels=[SKIP])
    assert xl_mod.decide_exec_in_progress(skipped, LABELS, XL, eprompts(skipped, CFG), CFG, NOW, None).row == "E16"


@pytest.mark.rule("D-54", "E26")
def test_gh_view_answers_a_conversation_ask_with_any_view_of_the_pull_request_and_re_asks_after_an_unreadable_one() -> None:
    plain = gh_view(happy_store())
    assert xl_mod.gh_view(plain, ("mi-bolt", 431), mentions=True, optional=True) is plain
    unreadable = GhView("mi-bolt", 431, None, unreadable=True)
    assert xl_mod.gh_view(unreadable, ("mi-bolt", 431), mentions=True, optional=True) is unreadable
    assert xl_mod.gh_view(unreadable, ("mi-bolt", 431), optional=True) is unreadable
    with pytest.raises(NeedGitHub) as info:  # a decision that needs the pull request for real asks again
        xl_mod.gh_view(unreadable, ("mi-bolt", 431))
    assert (info.value.optional, info.value.mentions) == (False, False)
    with pytest.raises(NeedGitHub) as info:
        xl_mod.gh_view(plain, ("mi-bolt", 432), mentions=True, optional=True)
    assert (info.value.number, info.value.mentions, info.value.optional) == (432, True, True)


@pytest.mark.rule("D-54", "E26")
def test_gh_view_finds_the_view_of_another_pull_request_in_others() -> None:
    """BER-980 C2: a decision that needs two pull requests holds a view of each: ``gh`` and the ``others`` it carries."""
    followed = GhView("mi-bolt", 431, None)
    named = dataclasses.replace(gh_view(happy_store(), number=432), others=(followed,))
    assert xl_mod.gh_view(named, ("mi-bolt", 431)) is followed
    assert xl_mod.gh_view(named, ("mi-bolt", 432)) is named
    assert xl_mod.view_of(named, ("mi-bolt", 431)) is followed and xl_mod.view_of(None, ("mi-bolt", 431)) is None
    with pytest.raises(NeedGitHub) as info:
        xl_mod.gh_view(named, ("mi-bolt", 433), mentions=True, optional=True)
    assert (info.value.number, info.value.mentions, info.value.optional) == (433, True, True)
    # the conditions apply to the view that is found
    plain = gh_view(happy_store(), number=431)
    held = dataclasses.replace(named, others=(plain,))
    with pytest.raises(NeedGitHub):
        xl_mod.gh_view(held, ("mi-bolt", 431), gate=True)
    with pytest.raises(NeedGitHub):
        xl_mod.gh_view(held, ("mi-bolt", 431), viewer=True)
    unreadable = dataclasses.replace(named, others=(GhView("mi-bolt", 431, None, unreadable=True),))
    with pytest.raises(NeedGitHub):
        xl_mod.gh_view(unreadable, ("mi-bolt", 431))
    assert xl_mod.gh_view(unreadable, ("mi-bolt", 431), optional=True).unreadable


FOLLOWED, NAMED = 431, 432


def two_pr_issue(monkeypatch):
    """BER-1016: an earlier implement reply opened mi-bolt#431; the later one is Needs human and names mi-bolt#432."""
    with_reply_facts(monkeypatch, needs_human_pr_url=pr_url_of(NAMED))
    return issue(
        impl_step(impl_reply(pr_url_of(FOLLOWED))),
        impl_step(f"Needs human: {pr_url_of(NAMED)} stays a draft for me"),
        identifier="BER-1016",
    )


def named_view(*others):
    return dataclasses.replace(gh_view(pr_store("BER-1016", NAMED), number=NAMED, gate=True), others=others)


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR", "D-31", "E5")
def test_e26_the_mention_check_runs_on_the_followed_pull_request_when_the_reply_names_another(monkeypatch) -> None:
    s = two_pr_issue(monkeypatch)
    followed_store = pr_store("BER-1016", FOLLOWED)
    mention = ghc("greg", "@pixi-mimukodik please also fix the footer", iso(300), MENTION_URL)
    # a mention in the followed pull request stops the step, though the held view is the named one
    d = decide(s, gh=named_view(mentioned(followed_store, mention, number=FOLLOWED)))
    assert (d.row, d.reason) == ("E26", "E26_PIXI_IN_PR")
    assert d.comment == ("E26_PIXI_IN_PR", {"pr": "mi-bolt#431", "url": MENTION_URL})
    # no mention there: the reply decides as before (the named pull request is not a draft: a person)
    d = decide(s, gh=named_view(mentioned(followed_store, number=FOLLOWED)))
    assert (d.row, d.reason) == ("E5", "E5_NEEDS_HUMAN")
    # the followed pull request was not read yet: the check asks for it (no longer a silent skip)
    with pytest.raises(NeedGitHub) as info:
        xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s, CFG), CFG, NOW, named_view())
    need = info.value
    assert (need.repo, need.number, need.mentions, need.optional) == ("mi-bolt", FOLLOWED, True, True)
    # and the test helper that answers that ask as an unreadable read keeps the named view: the reply still decides
    assert (decide(s, gh=named_view()).row, decide(s, gh=named_view()).reason) == ("E5", "E5_NEEDS_HUMAN")


# --- K6: the reply decision run again ------------------------------------------------------------------------------------------------


@pytest.mark.rule("D-27", "D-28", "E4", "E4_PR_CHECK")
def test_decide_reply_person_recheck_asks_a_person_instead_of_pixi(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    s = issue(impl_step())
    v = view_of(s)
    gh = gh_view(store_with(draft=True))
    plain = xl_mod.decide_reply(v, IMPL, v.p, gh)
    assert (plain.reason, plain.prompt[0]) == ("E4_RETRY", "implement")
    person = xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="person")
    assert (person.row, person.reason, person.add, person.remove, person.prompt) == ("E4", "E4_PR_CHECK", frozenset({NH}), frozenset({IMPL}), None)
    assert person.comment[0] == "E4_PR_CHECK" and person.comment[1]["tries"] == "1"
    technical = xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="technical")
    assert technical.reason == "E4_RETRY" and technical.prompt[1].fix_first.try_no == 2
    # a pull request that is right is the next step whoever asks
    ok = gh_view(happy_store())
    assert {xl_mod.decide_reply(v, IMPL, v.p, ok, recheck=r).row for r in (None, "person", "technical")} == {"E3"}


@pytest.mark.rule("D-27", "D-32", "E4")
def test_decide_reply_technical_recheck_goes_on_with_the_tries_of_the_prompt(monkeypatch) -> None:
    record_fix_first_text(monkeypatch)
    s = issue(impl_step())
    gh = gh_view(store_with(draft=True))
    second = view_of(s, tries=2)
    assert xl_mod.decide_reply(second, IMPL, second.p, gh, recheck="technical").prompt[1].fix_first.try_no == 3
    third = view_of(s, tries=3)
    assert xl_mod.decide_reply(third, IMPL, third.p, gh, recheck="technical").reason == "E4_PR_CHECK"


@pytest.mark.rule("D-27", "E7_E8_WAIT", "E7", "E8")
def test_decide_reply_wait_since_moves_the_clock_of_the_ci_wait() -> None:
    store = happy_store()
    store.set_runs("mi-bolt", HEAD, "s2_derived_runs_in_progress.json")
    s = approve_issue()
    v = view_of(s)  # the review session ended long ago (NOW is a day later): without a clock of its own the wait is over
    gh = gh_view(store, gate=True)
    assert xl_mod.decide_reply(v, CR, v.p, gh).row == "E8"
    d = xl_mod.decide_reply(v, CR, v.p, gh, wait_since=NOW - timedelta(minutes=5))
    assert (d.row, d.reason) == ("wait", "E7_WAIT_CI")
    assert xl_mod.decide_reply(v, CR, v.p, gh, wait_since=NOW - timedelta(seconds=CFG.ci_wait_max_seconds)).row == "E8"
    # the same clock moves the wait for a draft's CI
    assert xl_mod.decide_reply(v, CR, v.p, gh, recheck="technical", wait_since=NOW - timedelta(minutes=5)).reason == "E7_WAIT_CI"


@pytest.mark.rule("D-27", "E5", "D-56")
def test_decide_reply_wait_since_moves_the_clock_of_the_draft_ci_wait(monkeypatch) -> None:
    with_reply_facts(monkeypatch, needs_human_pr_url=MIM_482_LINK)
    store, sha = mim_482()
    store.set_runs("agent-native", sha, "s2_derived_runs_in_progress.json")
    s = mim_482_issue()
    v = view_of(s)
    gh = gh_view(store, "agent-native", 265, gate=True)
    assert xl_mod.decide_reply(v, IMPL, v.p, gh).reason == "E5_NEEDS_HUMAN"  # the session ended long ago
    assert xl_mod.decide_reply(v, IMPL, v.p, gh, wait_since=NOW - timedelta(minutes=5)).reason == "E5_WAIT_CI"


# --- the plumbing of the new fields ---------------------------------------------------------------------------------------------------------


@pytest.mark.no_rule("the new fields of GhView and NeedGitHub default to the behaviour before D-54")
def test_gh_view_and_need_github_new_fields_default_off() -> None:
    gv = xl_mod.GhView("mi-bolt", 431, None)
    assert (gv.mentions, gv.mentions_checked, gv.unreadable, gv.others) == ((), False, False, ())
    n = xl_mod.NeedGitHub("mi-bolt", 431)
    assert (n.gate, n.viewer, n.mentions, n.optional) == (False, False, False, False)
    n2 = xl_mod.NeedGitHub("mi-bolt", 431, mentions=True, optional=True)
    assert (n2.mentions, n2.optional) == (True, True)
    held = gh_view(happy_store(), mentions=[ghc("someone", "@pixi-mimukodik hi")])
    assert held.mentions_checked is True and len(held.mentions) == 1
    assert gh_view(happy_store()).mentions_checked is False


@pytest.mark.rule("D-28", "E4_PR_CHECK")
def test_the_e4_comment_carries_the_tries_parameter() -> None:
    d = decide(issue(impl_step()), gh=gh_view(store_with(head_ref="greg/other-branch")))
    assert d.comment[1]["tries"] == "1"
    for lang in ("en", "hu"):
        assert "{tries}" in xp.EXEC_TEXTS[lang]["E4_PR_CHECK"]


# --- BER-985 (D-64, D-49, D-32): the merge gate sends a conflict, a red CI and a missing quote back ----------------------------------------


CONFLICT_PR = {"mergeable": False, "mergeable_state": "dirty"}
REAL_MODE = None  # (a placeholder for readers: the tests below use ``with_cfg(auto_merge=True)``)


def gate_store(runs: str | None = None, **pr):
    """The happy pull request mi-bolt#431 patched (raw GitHub keys), with other Actions runs of its head when given."""
    store = store_with(**pr)
    if runs is not None:
        store.set_runs("mi-bolt", HEAD, runs)
    return store


def real_gate(store, s=None, **kw):
    """The decision on the approved issue (or ``s``) in real mode, with the gate loaded from ``store``."""
    return decide(s or approve_issue(), cfg=with_cfg(auto_merge=True), gh=gh_view(store, gate=True), **kw)


@pytest.mark.rule("D-64", "E7", "MF-5")
def test_real_mode_conflict_posts_a_gate_fix() -> None:
    d = real_gate(gate_store(**CONFLICT_PR))
    assert (d.row, d.reason, d.add, d.remove, d.send_back, d.comment) == ("E7", "E7_CONFLICT_FIX", frozenset({FIX}), frozenset({CR}), False, None)
    kind, ctx = d.prompt
    assert kind == "fix" and (ctx.round, ctx.pr_url, ctx.findings) == (1, PR_URL, ())  # a fix, not the review again (D-6)
    assert ctx.fix_first.try_no == 2 and ctx.fix_first.max_tries == 3 and ctx.fix_first.code == "conflict"
    assert "mi-bolt#431" in ctx.fix_first.text and "conflict with main" in ctx.fix_first.text
    body = assemble(d)
    assert body.endswith(f"Fix this first (try 2 of 3): {ctx.fix_first.text}\n")
    assert xp.parse_exec_prompt("fix", body).fix_first.code == "conflict"


@pytest.mark.rule("D-64", "E7", "MF-5", "MF-6")
def test_conflict_with_running_ci_posts_a_fix() -> None:
    # a conflicted branch never settles its CI: the send-back must not wait for it
    d = real_gate(gate_store(runs="s2_derived_runs_in_progress.json", **CONFLICT_PR))
    assert (d.row, d.reason) == ("E7", "E7_CONFLICT_FIX") and d.prompt[0] == "fix"


@pytest.mark.rule("D-64", "D-50", "E7")
def test_gate_fix_takes_a_stale_would_merge_off() -> None:
    # a send-back is not a yes: pixi-would-merge from an earlier judgement goes off with the review label
    for kwargs in (CONFLICT_PR, {"runs": "s2_derived_runs_failed.json"}):
        d = real_gate(gate_store(**kwargs), approve_issue(labels=[WOULD]))
        assert d.prompt[0] == "fix" and d.remove == frozenset({CR, WOULD})
    assert real_gate(gate_store(**CONFLICT_PR)).remove == frozenset({CR})  # without the label nothing extra is removed


@pytest.mark.rule("D-64", "E7", "MF-6")
def test_real_mode_red_ci_posts_a_gate_fix() -> None:
    d = real_gate(gate_store(runs="s2_derived_runs_failed.json"))
    assert (d.row, d.reason, d.add, d.remove) == ("E7", "E7_CI_RED_FIX", frozenset({FIX}), frozenset({CR}))
    kind, ctx = d.prompt
    assert kind == "fix" and ctx.fix_first.code == "ci_red" and ctx.fix_first.try_no == 2
    assert HEAD[:7] in ctx.fix_first.text and "failure" in ctx.fix_first.text  # the sha and the failed runs
    assert assemble(d)


@pytest.mark.rule("D-64", "E7")
def test_conflict_and_red_ci_send_one_conflict_fix() -> None:
    d = real_gate(gate_store(runs="s2_derived_runs_failed.json", **CONFLICT_PR))
    assert (d.reason, d.prompt[1].fix_first.code) == ("E7_CONFLICT_FIX", "conflict")  # one prompt: the conflict text covers CI


@pytest.mark.rule("D-64", "E8")
def test_conflict_with_size_fail_is_e8() -> None:
    # a send-back cannot make the pull request mergeable when it is also too big
    d = real_gate(gate_store(additions=900, **CONFLICT_PR))
    assert (d.row, d.reason, d.prompt) == ("E8", "E8_NOT_MERGED", None)
    assert "head_and_mergeable" in d.comment[1]["failed"] and "size" in d.comment[1]["failed"]


@pytest.mark.rule("D-64", "E8")
def test_draft_and_moved_head_are_e8_not_a_send_back() -> None:
    assert real_gate(gate_store(draft=True, **CONFLICT_PR)).reason == "E8_NOT_MERGED"
    assert real_gate(gate_store(draft=True)).reason == "E8_NOT_MERGED"
    moved = issue(impl_step(), review_step(APPROVE, head_sha=OTHER_HEAD))  # the head moved after the review
    assert real_gate(gate_store(**CONFLICT_PR), moved).reason == "E8_NOT_MERGED"


@pytest.mark.rule("D-64", "E8")
def test_shadow_conflict_and_red_ci_stay_signals() -> None:
    for store in (gate_store(**CONFLICT_PR), gate_store(runs="s2_derived_runs_failed.json")):
        d = decide(approve_issue(), gh=gh_view(store, gate=True))
        assert (d.row, d.reason, d.prompt) == ("E8", "E8_SHADOW_NO", None)


@pytest.mark.rule("D-64", "D-49")
def test_person_recheck_gate_failure_is_e8() -> None:
    s = approve_issue()
    v = view_of(s, cfg=with_cfg(auto_merge=True))
    for store in (gate_store(**CONFLICT_PR), gate_store(runs="s2_derived_runs_failed.json")):
        d = xl_mod.decide_reply(v, CR, v.p, gh_view(store, gate=True), recheck="person")
        assert (d.row, d.reason, d.prompt) == ("E8", "E8_NOT_MERGED", None)
        # the technical recheck is the whole decision, the send-back included
        t = xl_mod.decide_reply(v, CR, v.p, gh_view(store, gate=True), recheck="technical")
        assert t.row == "E7" and t.prompt is not None


@pytest.mark.rule("D-49", "E7")
def test_real_mode_zero_quote_reruns_the_review() -> None:
    s = issue(impl_step(), review_step(review_reply("Approve", basis=("- None",))))
    d = real_gate(happy_store(), s)
    assert (d.row, d.reason, d.add, d.remove) == ("E7", "E7_RISK_QUOTE_RETRY", frozenset(), frozenset())
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.fix_first.code, ctx.fix_first.try_no) == ("pr_review", 1, "risk_quote_none", 2)  # same review number
    assert "quotes no diff line" in ctx.fix_first.text
    assert assemble(d)


@pytest.mark.rule("D-64", "D-49", "D-32")
def test_mixed_gate_and_risk_sendbacks_stop_at_three() -> None:
    """One counter per pull request: a conflict (try 2), then a Risk basis without a quote (try 3), then a red CI is the third
    failure and asks a person."""
    url = PR_URL
    gate_fix = fix_step(
        fix_reply([]), round=1, pr_url=url,
        fix_first=xp.FixFirst(2, 3, "conflict", xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#431", base="main")),
    )
    zero = review_reply("Approve", basis=("- None",))
    # after the conflict fix, review 2 approves with no quote: the second failure is try 3
    s = issue(impl_step(), review_step(APPROVE), gate_fix, review_step(zero, round=2))
    d = real_gate(happy_store(), s)
    assert (d.reason, d.prompt[1].fix_first.try_no, d.prompt[1].fix_first.code) == ("E7_RISK_QUOTE_RETRY", 3, "risk_quote_none")
    # the review that answered that send-back approves, but CI is red: the third failure
    retry_ctx = d.prompt[1]
    s2 = issue(impl_step(), review_step(APPROVE), gate_fix, review_step(zero, round=2), ("pr_review", APPROVE, retry_ctx))
    stop = real_gate(gate_store(runs="s2_derived_runs_failed.json"), s2)
    assert (stop.row, stop.reason, stop.add, stop.remove) == ("E7", "E7_GATE_NEEDS_HUMAN", frozenset({NH}), frozenset({CR}))
    assert stop.comment[1]["tries"] == 3 and stop.prompt is None


@pytest.mark.rule("D-64", "D-32")
def test_gate_counter_resets_after_a_person_answered() -> None:
    """The tries count from the stop a person answered: the send-backs before that stop do not count after it, and without a
    stop they do."""
    old = fix_step(
        fix_reply([]), round=1, pr_url=PR_URL,
        fix_first=xp.FixFirst(3, 3, "conflict", xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#431", base="main")),
    )
    steps = (impl_step(), review_step(APPROVE), old, review_step(APPROVE, round=2))
    assert xl_mod.gate_try_no(view(issue(*steps)), PR_URL) == 3
    stopped = issue(*steps, gate=NH)  # the program stopped on pixi-needs-human after these prompts
    assert xl_mod.gate_try_no(view(stopped), PR_URL) == 1
    # another pull request has a counter of its own
    other = "https://github.com/mimukodik/mi-bolt/pull/999"
    assert xl_mod.gate_try_no(view(issue(*steps)), other) == 1


# --- BER-985 (D-64): the reply to a gate fix, its retries, its number -------------------------------------------------------------------------------

CONFLICT_TEXT = xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#431", base="main")


def gate_fix(reply=None, *, round=1, try_no=2, text=CONFLICT_TEXT, code="conflict", **ctx):
    """The fix step the merge gate sent: no finding, the gate paragraph at the end, the reply of Pixi."""
    return fix_step(
        fix_reply([]) if reply is None else reply, round=round, pr_url=PR_URL,
        fix_first=xp.FixFirst(try_no, 3, code, text), **ctx,
    )


def gate_fix_issue(reply=None, *, before=(), **kw):
    return issue(impl_step(), review_step(APPROVE), *before, gate_fix(reply, **kw))


@pytest.mark.rule("D-64", "E13")
def test_gate_fix_reply_with_empty_fixes_parses_and_goes_to_review() -> None:
    s = gate_fix_issue()
    v = view(s)
    reply = v.reply(v.p)
    assert reply.status == "ok" and reply.fixes == () and reply.request is None  # no F line: nothing to answer
    d = decide(s, gh=gh_view(pushed_store(), number=431))
    assert (d.row, d.reason, d.add, d.remove) == ("E13", "E13_REVIEW", frozenset({CR}), frozenset({FIX}))
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.pr_url) == ("pr_review", 2, PR_URL)  # the second review of the pull request
    assert assemble(d)


@pytest.mark.rule("D-64", "E13")
def test_gate_fix_without_new_commit_retries() -> None:
    # the reply claims nothing, so the Fixed check of D-51 would pass it: a gate fix needs a new head whatever it says
    s = gate_fix_issue()
    d = decide(s, gh=gh_view(happy_store(), number=431))
    assert (d.row, d.reason, d.add, d.remove, d.comment) == ("E13", "E13_NO_COMMIT_RETRY", frozenset(), frozenset(), None)
    kind, ctx = d.prompt
    assert (kind, ctx.round) == ("fix", 1)
    no_commit = xp.fix_first_text("gate_no_commit", "fix", "en", sha=HEAD[:7])
    assert ctx.fix_first == xp.FixFirst(3, 3, "conflict", CONFLICT_TEXT + " Also: " + no_commit)
    assert assemble(d).endswith(f"Fix this first (try 3 of 3): {CONFLICT_TEXT} Also: {no_commit}\n")


@pytest.mark.rule("D-64", "D-32", "E13")
def test_gate_fix_without_commit_third_try_asks_a_person() -> None:
    s = gate_fix_issue(try_no=3)
    d = decide(s, gh=gh_view(happy_store(), number=431))
    assert (d.row, d.reason, d.add, d.remove, d.prompt) == ("E13", "E13_GATE_NO_COMMIT", frozenset({NH}), frozenset({FIX}), None)
    assert d.comment[0] == "E7_GATE_NEEDS_HUMAN" and d.comment[1]["tries"] == 3
    assert d.comment[1]["failed"] == f"no new commit after the fix: the head is still {HEAD[:7]}"
    en = xp.exec_program_text(d.comment[0], "en", **d.comment[1])
    assert "Said Fixed" not in en and "the merge gate still fails after 3 tries" in en  # not the comment of an unreadable fix


@pytest.mark.rule("D-64", "D-30")
def test_format_retry_of_gate_fix_keeps_the_conflict_text() -> None:
    s = gate_fix_issue("done")  # a reply that cannot be read
    d = decide(s, gh=gh_view(happy_store(), number=431))
    assert (d.row, d.reason) == ("E15", "E15_RETRY_FORMAT")
    kind, ctx = d.prompt
    ff = ctx.fix_first
    assert (kind, ctx.round, ff.try_no, ff.code) == ("fix", 1, 3, "conflict")  # the counter goes on under the gate's code
    assert ff.text.startswith(CONFLICT_TEXT + " Also: your previous reply could not be read")
    body = assemble(d)
    meta = xp.parse_exec_prompt("fix", body)
    assert (meta.fix_first.code, meta.fix_first.try_no) == ("conflict", 3)
    assert xp.gate_base("en", meta.fix_first) == CONFLICT_TEXT
    # the next unreadable reply is the gate's third failure: a person is asked, not a fourth try
    again = issue(impl_step(), review_step(APPROVE), gate_fix("done", try_no=3, text=ff.text))
    stop = decide(again, gh=gh_view(happy_store(), number=431))
    assert (stop.row, stop.reason) == ("E15", "E15_UNREADABLE") and stop.prompt is None


@pytest.mark.rule("D-64", "E14")
def test_e14_retry_of_gate_fix_copies_the_paragraph() -> None:
    s = issue(
        impl_step(), review_step(APPROVE),
        ("fix", xsession("error", body="Pixi stopped: silence timeout"),
         ctx_for("fix", round=1, pr_url=PR_URL, fix_first=xp.FixFirst(2, 3, "conflict", CONFLICT_TEXT))),
    )
    d = decide(s, gh=gh_view(happy_store(), number=431))
    assert (d.row, d.reason) == ("E14", "E14_RETRY")
    kind, ctx = d.prompt
    assert (kind, ctx.round, ctx.fix_first) == ("fix", 1, xp.FixFirst(2, 3, "conflict", CONFLICT_TEXT))  # no try is spent


@pytest.mark.rule("D-64", "MF-3")
def test_gate_fix_uses_no_round() -> None:
    # three review fixes used the rounds; a gate fix after them is no fourth round and the budget stays
    steps = rounds_steps(3, final="approve")
    s = issue(*steps, gate_fix(round=4))
    v = view(s)
    assert v.rounds_used == 3 and v.budget == CFG.max_rounds and v.fix_awaits_review()
    assert v.counts_as_round(v.p) is False
    # the gate fix, answered, is reviewed again like any fix
    d = decide(s, gh=gh_view(pushed_store(), number=431))
    assert (d.reason, d.prompt[0], d.prompt[1].round) == ("E13_REVIEW", "pr_review", 5)


@pytest.mark.rule("D-64", "D-34")
def test_gate_fix_then_review_fix_have_distinct_numbers() -> None:
    steps = rounds_steps(1, final="approve")  # impl, review 1 (F1), fix 1, review 2: approve
    s = issue(*steps)
    d = real_gate(gate_store(**CONFLICT_PR), s)
    assert (d.reason, d.prompt[1].round) == ("E7_CONFLICT_FIX", 2)  # fix 1 is the review fix: the gate fix is number 2
    after = issue(
        *steps, gate_fix(round=2), review_step(review_reply("Changes requested", new=[finding(2)]), round=3, next_finding=2),
    )
    fix = decide(after, gh=gh_view(happy_store(), number=431))
    assert (fix.row, fix.reason, fix.prompt[0], fix.prompt[1].round) == ("E9", "E9_FIX", "fix", 3)  # not 2 again
    v = view(after)
    assert v.rounds_used == 1 and v.next_fix_number == 3  # the gate fix did not count; the review fix did


@pytest.mark.rule("D-34")
def test_old_contiguous_rounds_count_as_before() -> None:
    for n in range(4):
        v = view(issue(*rounds_steps(n)))
        assert (v.rounds_used, v.next_fix_number) == (n, n + 1)
    sb = view(sent_back_issue(1))
    assert (sb.rounds_used, sb.budget, sb.next_fix_number) == (4, 5, 5)


# --- BER-985 (D-76): the Translation-only claim: Pixi said yes, the review confirmed, CI green ----------------------------------------------

YES = "Translation-only: yes: the catalog check → 2 passed"
CONFIRMED = APPROVE + "\nTranslation-only: confirmed"
BIG = {"additions": 900}  # over the 400 lines of an ordinary pull request, inside the 1000 of a translation-only one


@pytest.mark.rule("D-76", "MF-9", "E7", "E8")
def test_translation_claim_reads_the_newest_reply_of_the_pr() -> None:
    """The claim is Pixi's newest readable implement or fix reply for the pull request plus the review's confirmation:
    an older yes does not count after a fix said no, a missing line is no, and a review that did not confirm is no."""
    green = gate_store(**BIG)
    yes_impl = impl_step(impl_reply() + "\n" + YES)
    # all three: the larger limit holds and the pull request is merged
    d = real_gate(green, issue(yes_impl, review_step(CONFIRMED)))
    assert (d.row, d.reason) == ("E7", "E7_MERGE") and d.merge == ("mi-bolt", 431, HEAD)
    # the same size without the claim: size fails, nobody can fix that
    plain = real_gate(green, issue(impl_step(), review_step(APPROVE)))
    assert (plain.row, plain.reason, plain.merge) == ("E8", "E8_NOT_MERGED", None) and "size" in plain.comment[1]["failed"]
    # Pixi said yes and the review did not confirm (or wrote no line): no claim
    for review in (APPROVE + "\nTranslation-only: not confirmed", APPROVE):
        assert real_gate(green, issue(yes_impl, review_step(review))).reason == "E8_NOT_MERGED"
    # the review confirmed what Pixi never claimed: no claim
    for impl in (impl_reply(), impl_reply() + "\nTranslation-only: no"):
        assert real_gate(green, issue(impl_step(impl), review_step(CONFIRMED))).reason == "E8_NOT_MERGED"
    # a fix after the first review answers newest: its no cancels the implement reply's yes, its yes beats the implement's no
    fix_no = fix_step(fix_reply() + "\nTranslation-only: no", findings=(f(1),))
    changes = review_step(CHANGES)
    later = review_step(review_reply("Approve", [(1, "Resolved", "ok")]) + "\nTranslation-only: confirmed", round=2, next_finding=3,
                        previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),))
    assert real_gate(green, issue(yes_impl, changes, fix_no, later)).reason == "E8_NOT_MERGED"
    fix_yes = fix_step(fix_reply() + "\n" + YES, findings=(f(1),))
    assert real_gate(green, issue(impl_step(), changes, fix_yes, later)).reason == "E7_MERGE"


@pytest.mark.rule("D-76", "MF-9", "E8")
def test_translation_claim_needs_a_green_ci_on_the_head() -> None:
    """A yes that is confirmed is not enough: with no green CI on the head the ordinary limits stay, and the reason
    says why the translation limits were not applied (the gate itself is ``merge_gate._size``)."""
    s = issue(impl_step(impl_reply() + "\n" + YES), review_step(CONFIRMED))
    d = real_gate(gate_store(runs="s2_derived_runs_failed.json", **BIG), s)
    assert (d.row, d.reason) == ("E8", "E8_NOT_MERGED")
    assert f"translation-only not applied: CI is not green on {HEAD[:7]}" in d.comment[1]["failed"]
    # in shadow mode the same claim shows in the yes / no judgement
    shadow = decide(s, cfg=with_cfg(auto_merge=False, auto_merge_shadow=True), gh=gh_view(gate_store(**BIG), gate=True))
    assert shadow.reason == "E8_SHADOW_YES"


# --- BER-985 D-71: the code-changes paragraph stays on every implement prompt posted again -------------------------------


def _drift_ctx(lang: str = "en") -> xp.ExecContext:
    text = json.loads((FIXTURES / "execute_examples" / f"implement-drift.{lang}.json").read_text(encoding="utf-8"))["code_changes"]
    return xp.ExecContext(kind="implement", code_changes=text)


DRIFT_CC = _drift_ctx().code_changes


@pytest.mark.rule("D-71", "D-30", "E14")
def test_implement_retry_keeps_code_changes_after_an_error() -> None:
    """The technical retry (E14) posts the same prompt again: the list is read back from the posted prompt."""
    d = decide(issue(errored("implement", _drift_ctx(), sid="a")))
    assert (d.row, d.reason, d.prompt) == ("E14", "E14_RETRY", ("implement", _drift_ctx()))
    d = decide(issue(errored("implement", _drift_ctx(), sid="a"), errored("implement", _drift_ctx(), sid="b")))
    assert d.reason == "E14_RETRY" and d.prompt[1].code_changes == DRIFT_CC


@pytest.mark.rule("D-71", "D-30", "D-32")
def test_implement_retry_keeps_code_changes_after_an_unreadable_reply() -> None:
    """A reply that cannot be read sends the step back (D-30): the new prompt has the closing paragraph and the list."""
    d = decide(issue(("implement", "I opened a pull request.", _drift_ctx())))
    assert d.reason == "E15_RETRY_FORMAT" and d.prompt[0] == "implement"
    assert d.prompt[1].code_changes == DRIFT_CC and d.prompt[1].fix_first.try_no == 2
    body = xp.exec_prompt_body(exec_texts(), "implement", "en", d.prompt[1])
    assert body.count(DRIFT_CC) == 1 and body.endswith(d.prompt[1].fix_first.text + "\n")
    assert xp.parse_exec_prompt("implement", body).code_changes == DRIFT_CC  # and it reads back again for the next repost


@pytest.mark.rule("D-71", "D-30", "E14", "E6")
def test_e14_and_program_e6_keep_code_changes_and_a_prompt_without_one_stays_without() -> None:
    history, comments, _ = story(impl_step(ctx=_drift_ctx()))
    s = xsnap([IMPL], history=[*history, human(500, remove=[IMPL]), human(501, add=[IMPL])], comments=comments)
    e6 = decide(s)
    assert (e6.row, e6.prompt[0], e6.prompt[1].code_changes) == ("E6", "implement", DRIFT_CC)
    plain = issue(errored("implement", sid="a"))
    assert decide(plain).prompt[1].code_changes is None


@pytest.mark.rule("D-71", "E19")
def test_e19_continuation_of_the_implement_step_keeps_code_changes() -> None:
    s = returned(impl_step("Needs human: no access to the repo", ctx=_drift_ctx()))
    d = decide_start(s)
    assert (d.row, d.reason, d.prompt[0]) == ("E19", "E19_TO_IMPLEMENTING", "implement")
    assert d.prompt[1].code_changes == DRIFT_CC and [r.body for r in d.prompt[1].requests] == ["Please look again."]
    # also when the implement step starts again after a later step went wrong: the newest implement prompt's list
    s = returned(impl_step(ctx=_drift_ctx()), review_step(review_reply("Needs human", blocked="x")))
    d = decide_start(s, gh=gh_view(store_with(state="closed")))
    assert (d.row, d.reason, d.prompt[0], d.prompt[1].code_changes) == ("E19", "E19_TO_IMPLEMENTING", "implement", DRIFT_CC)


@pytest.mark.rule("D-71", "E19")
def test_the_newest_implement_prompts_list_is_the_one_copied() -> None:
    older, newer = _drift_ctx("en"), xp.ExecContext(kind="implement", code_changes=DRIFT_CC.replace("3 of the 6", "1 of the 6"))
    s = returned(impl_step("Needs human: x", ctx=older), impl_step("Needs human: y", ctx=newer))
    assert decide_start(s).prompt[1].code_changes == newer.code_changes != older.code_changes


# --- BER-985 D-85 (MF-11): the second classifier ----------------------------------------------------------------------------------

YES_PERSON = "yes — `- \"maxSeats\": 5,` (config/plans.json) — changes what every customer may buy"


def person_review_issue(person: str = YES_PERSON, **kw):
    return issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", person=person)), **kw)


@pytest.mark.rule("E8", "D-85", "MF-11")
def test_shadow_needs_person_yes_is_shadow_no() -> None:
    """Risk: LOW, and everything else passes, but the second classifier said yes: a signal, no would-merge label."""
    d = decide(person_review_issue(labels=[WOULD]), gh=gh_view(happy_store(), gate=True))
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_NO")
    assert WOULD not in d.add and WOULD in d.remove  # a stale would-merge label goes
    assert d.comment_text.startswith("mi-issue-forge: would have merged: no\n")
    assert f"- needs_person: fail — Needs a person: {YES_PERSON}" in d.comment_text
    assert "- risk: pass — Risk: LOW" in d.comment_text
    assert d.log["failed"] == ["needs_person"] and d.log["would"] is False
    # a "no" is the happy case
    ok = decide(person_review_issue("no — `x` (a.txt) — fine"), gh=gh_view(happy_store(), gate=True))
    assert ok.reason == "E8_SHADOW_YES" and "- needs_person: pass — Needs a person: no — `x` (a.txt) — fine" in ok.comment_text


@pytest.mark.rule("E8", "E8_NOT_MERGED", "D-85", "MF-11")
def test_real_needs_person_yes_waits_for_a_person() -> None:
    d = real_gate(gate_store(), person_review_issue())
    assert (d.row, d.reason, d.merge, d.prompt) == ("E8", "E8_NOT_MERGED", None, None)
    assert d.comment[1]["failed"] == f"needs_person: Needs a person: {YES_PERSON}"
    assert d.add == frozenset({AM})


@pytest.mark.rule("D-64", "D-85", "MF-11", "E8")
def test_needs_person_yes_beside_a_conflict_is_not_sent_back() -> None:
    """The conflict is Pixi's to fix, but the change waits for a person anyway: sending it back would be a loop."""
    d = real_gate(gate_store(**CONFLICT_PR), person_review_issue())
    assert (d.row, d.reason, d.prompt) == ("E8", "E8_NOT_MERGED", None)
    assert "needs_person" in d.comment[1]["failed"] and "head_and_mergeable" in d.comment[1]["failed"]
    red = real_gate(gate_store(runs="s2_derived_runs_failed.json"), person_review_issue())
    assert (red.row, red.reason, red.prompt) == ("E8", "E8_NOT_MERGED", None)
    assert xl_mod.GATE_COVERS and "needs_person" not in xl_mod.GATE_COVERS


@pytest.mark.rule("E15_UNREADABLE", "D-85", "D-30", "E15")
def test_review_reply_without_needs_a_person_is_retried() -> None:
    body = "\n".join(line for line in review_reply("Approve").split("\n") if not line.startswith("Needs a person:"))
    d = decide(issue(impl_step(), review_step(body)), gh=gh_view(happy_store()))
    assert (d.row, d.reason) == ("E15", "E15_RETRY_FORMAT")
    kind, ctx = d.prompt
    assert kind == "pr_review" and (ctx.fix_first.try_no, ctx.fix_first.max_tries, ctx.fix_first.code) == (2, 3, "format")
    assert "the Needs a person line is missing" in ctx.fix_first.text
    # the third try is a person's
    assert decide(issue(impl_step(), review_step(body)), tries=3, code="format").reason == "E15_UNREADABLE"


# --- BER-985 D-90: the behind-base measure is asked once, when the shadow verdict is due ---------------------------------------


@pytest.mark.rule("D-90", "E8", "E7_E8_WAIT")
def test_shadow_asks_behind_only_when_the_verdict_is_due() -> None:
    s = approve_issue()
    # CI still running: a wait, and the behind read is not asked for
    running = gate_store(runs="s2_derived_runs_in_progress.json")
    soon = view(s).p.session.ended_at + timedelta(minutes=5)
    d = decide(s, gh=gh_view(running, gate=True, behind_checked=False), now=soon)
    assert (d.row, d.reason) == ("wait", "E7_WAIT_CI")
    # first the pull request with its gate data, no behind read yet
    first = needs_pr(s)
    assert (first.gate, first.behind) == (True, False)
    # the verdict is due (CI green) and the view holds no behind read: the decision asks for it, once
    ask = needs_pr(s, gh=gh_view(happy_store(), gate=True, behind_checked=False))
    assert (ask.repo, ask.number, ask.gate, ask.behind) == ("mi-bolt", 431, True, True)
    # a view that holds it (whatever it answered) is the answer
    for behind_by in (0, 7, None):
        held = dataclasses.replace(gh_view(happy_store(), gate=True), behind_by=behind_by, behind_checked=True)
        assert decide(s, gh=held).reason == "E8_SHADOW_YES"


@pytest.mark.rule("D-90", "E7")
def test_real_mode_asks_behind_as_a_required_read_only_when_the_gate_passes() -> None:
    """BER-985 D-90 (it replaces the first form, "real mode never asks behind"): before a real merge the lag is read, as a read whose
    failure is a GitHub read failure; a failing gate and a CI wait ask nothing."""
    real = with_cfg(auto_merge=True)
    bare = gh_view(happy_store(), gate=True, behind_checked=False)
    ask = needs(decide, approve_issue(), cfg=real, gh=bare)
    assert (ask.repo, ask.number, ask.gate, ask.behind, ask.behind_required, ask.vouch_from) == ("mi-bolt", 431, True, True, True, None)
    failing = decide(issue(*rounds_steps(0)[:1], review_step(review_reply("Approve", risk="HIGH"))), cfg=real, gh=bare)
    assert failing.reason == "E8_NOT_MERGED"  # a person's failure asks nothing
    running = gh_view(gate_store(runs="s2_derived_runs_in_progress.json"), gate=True, behind_checked=False)
    soon = view(approve_issue()).p.session.ended_at + timedelta(minutes=5)
    assert decide(approve_issue(), cfg=real, gh=running, now=soon).reason == "E7_WAIT_CI"  # a wait asks nothing


@pytest.mark.rule("D-90", "E8")
def test_shadow_comment_and_log_carry_the_measured_behind() -> None:
    store = happy_store()
    store.behind[("mi-bolt", HEAD)] = 4
    d = decide(approve_issue(), gh=gh_view(store, gate=True))
    assert d.reason == "E8_SHADOW_YES"
    assert "Would update the branch first: behind main by 4 commits; then merge after CI passes on the updated head (shadow mode: no update is made)." in d.comment_text.split("\n")
    assert d.log["behind_by"] == 4 and d.log["would_update"] is True
    # unknown: the verdict is the same, and the line says so
    unknown = dataclasses.replace(gh_view(happy_store(), gate=True), behind_by=None)
    d = decide(approve_issue(), gh=unknown)
    assert d.reason == "E8_SHADOW_YES" and d.log["behind_by"] is None
    assert "Behind main: unknown (the comparison could not be read; it does not change the verdict)" in d.comment_text.split("\n")


@pytest.mark.rule("D-90", "E8")
def test_shadow_no_verdict_carries_the_measured_behind() -> None:
    store = happy_store()
    store.behind[("mi-bolt", HEAD)] = 2
    d = decide(person_review_issue(), gh=gh_view(store, gate=True))
    assert d.reason == "E8_SHADOW_NO"
    assert "Behind main: 2 commits (measured only; it does not change the verdict)" in d.comment_text.split("\n")
    assert d.log["behind_by"] == 2


# --- BER-985 D-90: the program's own merge queue: update a branch that is behind, vouch for the new head, merge -----------------

REAL_MODE_CFG = with_cfg(auto_merge=True)
NEW_HEAD = "d" * 40  # the merge commit GitHub made on update-branch
BASE_TIP = "b" * 40
OLDER_FROM = "1" * 40  # an earlier head a branch update was asked from


def behind_store(n: int, **pr):
    store = gate_store(**pr)
    store.behind[("mi-bolt", HEAD)] = n
    return store


def update_mark(cid: str, when: float, *, from_sha: str = OLDER_FROM, pr_url: str = PR_URL, lang: str = "en", **kw):
    """The program's ``E7_BRANCH_UPDATED`` comment, as the update step writes it."""
    return pcomment(
        cid, when, "E7_BRANCH_UPDATED", lang, pr_url=pr_url, from_sha=from_sha, base="main", count=1, limit=3,
        behind="2 commits" if lang == "en" else "2 commit", **kw,
    )


def updated_head_store(runs: str | None = "s2_gh_runs_mibolt424.json", behind: int = 0, **pr):
    """The pull request after the update: its head is ``NEW_HEAD`` (the review judged ``HEAD``)."""
    store = gate_store(**pr)
    store.prs[("mi-bolt", 431)]["head"]["sha"] = NEW_HEAD
    if runs is not None:
        store.set_runs("mi-bolt", NEW_HEAD, runs)
    store.behind[("mi-bolt", NEW_HEAD)] = behind
    return store


VOUCHED = mg_module.Vouch(HEAD, NEW_HEAD, BASE_TIP, True, "ok")


def updated(*marks, **kw):
    """The approved issue (review of ``HEAD``) with the program's update comments."""
    return approve_issue(extra_comments=list(marks), **kw)


@pytest.mark.rule("D-90", "E7")
def test_real_mode_merges_when_not_behind() -> None:
    d = real_gate(happy_store())
    assert (d.row, d.reason) == ("E7", "E7_MERGE") and d.merge == ("mi-bolt", 431, HEAD) and d.update is None


@pytest.mark.rule("D-90", "E7")
def test_real_mode_updates_a_branch_that_is_behind() -> None:
    d = real_gate(behind_store(3))
    assert (d.row, d.reason) == ("E7", "E7_UPDATE_BRANCH")
    assert d.update == ("mi-bolt", 431, HEAD) and d.merge is None
    assert (d.add, d.remove, d.prompt, d.send_back) == (frozenset(), frozenset(), None, False)  # the labels stay
    assert d.comment == (
        "E7_BRANCH_UPDATED",
        {"pr_url": PR_URL, "base": "main", "behind": "3 commits", "from_sha": HEAD, "count": 1, "limit": 3},
    )
    assert d.log_event == "mi_issue_forge_exec_branch_update"
    assert d.log == {"issue": "BER-1", "repo": "mi-bolt", "pr": 431, "from_sha": HEAD, "base": "main", "behind_by": 3, "update_no": 1}
    one = real_gate(behind_store(1))
    assert one.comment[1]["behind"] == "1 commit"
    hu = decide(approve_issue(), cfg=with_cfg(auto_merge=True, language="hu"), gh=gh_view(behind_store(2), gate=True))
    assert hu.comment[1]["behind"] == "2 commit"
    assert xp.exec_program_text(*[hu.comment[0], "hu"], **hu.comment[1]).startswith("mi-issue-forge: a pull request le volt maradva")


@pytest.mark.rule("D-90", "E7")
def test_real_mode_unknown_behind_never_merges() -> None:
    unknown = dataclasses.replace(gh_view(happy_store(), gate=True), behind_by=None)
    d = decide(approve_issue(), cfg=REAL_MODE_CFG, gh=unknown)
    assert (d.row, d.reason, d.merge, d.update) == ("wait", "E7_WAIT_BEHIND", None, None)


@pytest.mark.rule("D-90", "E7")
def test_branch_updates_counts_only_this_pull_requests_marks_after_the_boundary_by_the_program() -> None:
    other = "https://github.com/mimukodik/mi-bolt/pull/999"
    copied = dataclasses.replace(update_mark("copy", 400), user_id=OTHER_HUMAN_ID)  # a person who copies the text
    reply = dataclasses.replace(update_mark("reply", 410), parent_id="c1")  # a reply, not a top-level comment
    s = updated(update_mark("u1", 200), update_mark("u2", 300), update_mark("u3", 350, pr_url=other), copied, reply)
    v = view(s, REAL_MODE_CFG)
    assert [m.created_at for m in xl_mod.update_marks(v, PR_URL)] == [at(200), at(300)]
    assert xl_mod.branch_updates(v, PR_URL) == 2
    assert xl_mod.branch_updates(v, other) == 1
    # a mark from before the latest E1 is not this run's
    after_e1 = updated(update_mark("old", 5), update_mark("new", 200))
    assert xl_mod.branch_updates(view(after_e1, REAL_MODE_CFG), PR_URL) == 1
    # the stop a person answered is a border: only the marks after it count
    stopped = updated(
        update_mark("u1", 200), update_mark("u2", 300),
        extra_history=[prog(500, add=[NH], remove=[CR]), human(600, remove=[NH]), prog(601, add=[CR])],
    )
    assert xl_mod.branch_updates(view(stopped, REAL_MODE_CFG), PR_URL) == 0
    again = updated(
        update_mark("u1", 200), update_mark("u2", 300), update_mark("u3", 700),
        extra_history=[prog(500, add=[NH], remove=[CR]), human(600, remove=[NH]), prog(601, add=[CR])],
    )
    assert xl_mod.branch_updates(view(again, REAL_MODE_CFG), PR_URL) == 1


@pytest.mark.rule("D-90", "E7")
def test_the_marks_are_read_back_in_both_languages() -> None:
    s = updated(update_mark("en", 200), update_mark("hu", 300, lang="hu"))
    marks = xl_mod.update_marks(view(s, REAL_MODE_CFG), PR_URL)
    assert [(m.created_at, m.from_sha) for m in marks] == [(at(200), OLDER_FROM), (at(300), OLDER_FROM)]
    # the link may stand before a comma (Hungarian text); a text with no readable commit has no from_sha
    assert xp.exec_program_text("E7_BRANCH_UPDATED", "hu", pr_url=PR_URL, from_sha="x", base="main", count=1, limit=3, behind="2 commit").count(PR_URL + ",") == 1
    bad = update_mark("odd", 400, from_sha="not-a-sha")
    assert xl_mod.update_marks(view(updated(bad), REAL_MODE_CFG), PR_URL)[0].from_sha is None


@pytest.mark.rule("D-90", "E7")
def test_an_update_comment_is_not_the_stop_a_person_answers() -> None:
    """The update comments are written with no label change: the stop that follows them is the one a person answers."""
    s = updated(
        update_mark("u1", 200), update_mark("u2", 300),
        pcomment("stop", 501, "E7_UPDATE_LIMIT", pr_url=PR_URL, base="main", behind="2 commits", limit=3),
        extra_history=[prog(500, add=[NH], remove=[CR])],
    )
    entry = next(e for e in s.history if NH in e.added)
    assert xt_mod.program_comment_after(s, entry, CFG) == "E7_UPDATE_LIMIT"


@pytest.mark.rule("D-90", "E7")
def test_the_third_update_is_the_last_then_a_person() -> None:
    s = updated(update_mark("u1", 200), update_mark("u2", 300), update_mark("u3", 400))
    d = real_gate(behind_store(2), s)
    assert (d.row, d.reason, d.add, d.remove) == ("E7", "E7_UPDATE_LIMIT", frozenset({NH}), frozenset({CR}))
    assert d.update is None and d.merge is None
    assert d.comment == ("E7_UPDATE_LIMIT", {"pr_url": PR_URL, "base": "main", "behind": "2 commits", "limit": 3})
    two = real_gate(behind_store(2), updated(update_mark("u1", 200), update_mark("u2", 300)))
    assert (two.reason, two.comment[1]["count"]) == ("E7_UPDATE_BRANCH", 3)  # the third update is still made
    # the stop takes a stale pixi-would-merge off (D-50)
    stale = real_gate(behind_store(2), updated(update_mark("u1", 200), update_mark("u2", 300), update_mark("u3", 400), labels=[WOULD]))
    assert stale.remove == frozenset({CR, WOULD})


@pytest.mark.rule("D-90", "D-64", "E7")
def test_the_update_counter_is_not_the_gate_counter() -> None:
    marks = updated(update_mark("u1", 200), update_mark("u2", 300))
    assert xl_mod.gate_try_no(view(marks, REAL_MODE_CFG), PR_URL) == 1  # two updates are no tries of Pixi
    old = fix_step(
        fix_reply([]), round=1, pr_url=PR_URL,
        fix_first=xp.FixFirst(3, 3, "conflict", xp.fix_first_text("conflict", "fix", "en", pr="mi-bolt#431", base="main")),
    )
    tries = issue(impl_step(), review_step(APPROVE), old, review_step(APPROVE, round=2))
    assert xl_mod.gate_try_no(view(tries, REAL_MODE_CFG), PR_URL) == 3 and xl_mod.branch_updates(view(tries, REAL_MODE_CFG), PR_URL) == 0
    d = real_gate(behind_store(1), tries)
    assert d.reason == "E7_UPDATE_BRANCH" and d.comment[1]["count"] == 1  # Pixi's tries do not use up the updates


@pytest.mark.rule("D-90", "E7", "E7_E8_WAIT")
def test_waits_while_github_has_not_done_the_update() -> None:
    s = updated(update_mark("u1", 99_400, from_sha=HEAD))  # asked from this very head 10 minutes ago, the head is still it
    d = real_gate(behind_store(2), s)
    assert (d.row, d.reason, d.update, d.merge) == ("wait", "E7_WAIT_UPDATE", None, None)
    late = updated(update_mark("u1", 100_000 - 7200, from_sha=HEAD))
    d = real_gate(behind_store(2), late)
    assert (d.row, d.reason) == ("E8", "E8_NOT_MERGED")
    assert "the branch update was accepted, but the head is still f364e44 after 120 min" in d.comment[1]["failed"]
    # another update after the head changed is fine: the newest mark is from an earlier head
    other = updated(update_mark("u1", 99_400, from_sha=OLDER_FROM))
    assert real_gate(behind_store(2), other).reason == "E7_UPDATE_BRANCH"


@pytest.mark.rule("D-90", "E7", "E7_E8_WAIT")
def test_a_vouched_head_waits_for_ci_from_the_update_then_merges() -> None:
    s = updated(update_mark("u1", 10_000, from_sha=HEAD))  # the review ended long before: ~30 s after the start
    soon = at(10_000 + 300)  # 5 minutes after the update
    running = updated_head_store(runs="s2_derived_runs_in_progress.json")
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(running, gate=True, vouch=VOUCHED), now=soon)
    assert (d.row, d.reason) == ("wait", "E7_WAIT_CI")  # not "still running after 60 min": the clock starts at the update
    green = updated_head_store()
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(green, gate=True, vouch=VOUCHED), now=soon)
    assert (d.row, d.reason) == ("E7", "E7_MERGE") and d.merge == ("mi-bolt", 431, NEW_HEAD)
    assert "head ddddddd is the reviewed f364e44 with main merged in at bbbbbbb" in d.comment[1]["conditions"]
    # still behind after the update: the next update, from the new head
    again = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(updated_head_store(behind=1), gate=True, vouch=VOUCHED), now=soon)
    assert again.reason == "E7_UPDATE_BRANCH" and again.update == ("mi-bolt", 431, NEW_HEAD) and again.comment[1]["count"] == 2
    # the clock from the review would have run out
    old = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(running, gate=True, vouch=VOUCHED), now=at(10_000 + 5000))
    assert old.reason == "E8_NOT_MERGED"


@pytest.mark.rule("D-90", "E7")
def test_vouch_is_asked_only_after_a_program_update() -> None:
    moved = updated_head_store()
    d = decide(approve_issue(), cfg=REAL_MODE_CFG, gh=gh_view(moved, gate=True))
    assert d.reason == "E8_NOT_MERGED" and f"head {NEW_HEAD[:7]} is not the reviewed {HEAD[:7]}" in d.comment[1]["failed"]  # today
    ask = needs(decide, updated(update_mark("u1", 200)), cfg=REAL_MODE_CFG, gh=gh_view(moved, gate=True))
    assert (ask.repo, ask.number, ask.vouch_from, ask.gate) == ("mi-bolt", 431, HEAD, True)
    # a head that did not move needs no vouch, with or without marks; shadow mode never asks
    quiet = decide(updated(update_mark("u1", 200)), cfg=REAL_MODE_CFG, gh=gh_view(happy_store(), gate=True))
    assert quiet.reason == "E7_MERGE"
    shadow = decide(updated(update_mark("u1", 200)), gh=gh_view(moved, gate=True))
    assert shadow.reason == "E8_SHADOW_NO"


@pytest.mark.rule("D-90", "E7", "E8")
def test_a_push_after_the_review_that_followed_an_update_is_a_moved_head_for_a_person() -> None:
    """update -> new review of the updated head approves it -> someone else pushes: no vouch, no third review, E8."""
    foreign = "e" * 40
    steps = [
        impl_step(),
        review_step(APPROVE),
        review_step(APPROVE, round=2, head_sha=NEW_HEAD),  # the review the update asked for
    ]
    s = issue(*steps, inject={2: ([lambda t: update_mark("u1", t, from_sha=HEAD)], None)})
    store = gate_store()
    store.prs[("mi-bolt", 431)]["head"]["sha"] = foreign
    store.set_runs("mi-bolt", foreign, "s2_gh_runs_mibolt424.json")
    store.behind[("mi-bolt", foreign)] = 0
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(store, gate=True))  # no vouch is asked: the update is before this review
    assert (d.row, d.reason, d.prompt) == ("E8", "E8_NOT_MERGED", None)
    assert f"head {foreign[:7]} is not the reviewed {NEW_HEAD[:7]}" in d.comment[1]["failed"]


@pytest.mark.rule("D-90", "E7")
def test_an_unvouched_head_after_an_update_gets_a_new_review() -> None:
    bad = mg_module.Vouch(HEAD, NEW_HEAD, BASE_TIP, False, "extra_change", "src/evil.ts")
    s = updated(update_mark("u1", 200))
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(updated_head_store(), gate=True, vouch=bad))
    assert (d.row, d.reason) == ("E7", "E7_UPDATE_REVIEW")
    assert (d.add, d.remove, d.merge, d.update) == (frozenset(), frozenset(), None, None)  # the labels stay
    kind, ctx = d.prompt
    assert kind == "pr_review" and ctx.head_sha == NEW_HEAD and ctx.round == view(s).reviews_done + 1 == 2
    assert d.comment == (
        "E7_UPDATE_NEW_REVIEW",
        {"pr_url": PR_URL, "reviewed": HEAD[:7], "head": NEW_HEAD[:7], "base": "main",
         "why": "it changes `src/evil.ts` differently from what main gained"},
    )
    assert assemble(d)  # the review prompt assembles
    hu = decide(s, cfg=with_cfg(auto_merge=True, language="hu"), gh=gh_view(updated_head_store(), gate=True, vouch=bad))
    assert hu.comment[1]["why"].startswith("a(z) `src/evil.ts` fájlt másként módosítja")
    # a closed or draft pull request is not reviewed again
    closed = updated_head_store()
    closed.prs[("mi-bolt", 431)]["state"] = "closed"
    assert decide(s, cfg=REAL_MODE_CFG, gh=gh_view(closed, gate=True, vouch=bad)).reason == "E8_NOT_MERGED"


@pytest.mark.rule("D-90", "D-64", "E7")
def test_red_ci_on_the_updated_head_goes_to_pixi() -> None:
    d = decide(updated(update_mark("u1", 200)), cfg=REAL_MODE_CFG, gh=gh_view(updated_head_store(runs="s2_derived_runs_failed.json"), gate=True, vouch=VOUCHED))
    assert (d.row, d.reason, d.add, d.prompt[0]) == ("E7", "E7_CI_RED_FIX", frozenset({FIX}), "fix")


@pytest.mark.rule("D-90", "D-64", "E7")
def test_a_conflict_on_the_updated_head_goes_to_pixi() -> None:
    d = decide(updated(update_mark("u1", 200)), cfg=REAL_MODE_CFG, gh=gh_view(updated_head_store(**CONFLICT_PR), gate=True, vouch=VOUCHED))
    assert (d.row, d.reason, d.prompt[0]) == ("E7", "E7_CONFLICT_FIX", "fix")


@pytest.mark.rule("D-90", "E8")
def test_shadow_never_updates_and_says_it_would() -> None:
    store = behind_store(5)
    d = decide(approve_issue(), gh=gh_view(store, gate=True))
    assert (d.row, d.reason) == ("E8", "E8_SHADOW_YES") and d.update is None and d.merge is None
    assert "Would update the branch first: behind main by 5 commits;" in d.comment_text
    assert d.log["would_update"] is True
    # what shadow asks: the behind read, optional; no update check
    ask = needs(decide, approve_issue(), gh=gh_view(happy_store(), gate=True, behind_checked=False))
    assert (ask.behind, ask.behind_required, ask.vouch_from) == (True, False, None)


@pytest.mark.rule("D-90", "E7", "E25")
def test_after_failed_update() -> None:
    soon = view(approve_issue()).p.session.ended_at + timedelta(minutes=5)
    d = decide(approve_issue(), cfg=REAL_MODE_CFG, gh=gh_view(behind_store(3), gate=True), now=soon)
    assert d.reason == "E7_UPDATE_BRANCH" and d.fallback.reason == "E7_UPDATE_RETRY"
    for status in (403, 404):
        stop = xl_mod.after_failed_update(d, status, "Resource not accessible by personal access token")
        assert (stop.row, stop.reason, stop.add, stop.remove) == ("E25", "E25_GITHUB_UPDATE_REFUSED", frozenset({NH}), frozenset({CR}))
        assert stop.comment == (
            "E25_GITHUB_UPDATE_REFUSED",
            {"pr_url": PR_URL, "base": "main", "behind": "3 commits", "owner": "mimukodik", "repo": "mi-bolt", "number": 431,
             "answer": f"HTTP {status}: Resource not accessible by personal access token"},
        )
    retry = xl_mod.after_failed_update(d, 422, "Validation Failed")
    assert (retry.row, retry.reason, retry.comment, retry.add) == ("E7", "E7_UPDATE_RETRY", None, frozenset())  # nothing is written
    # after the clock ran out the same answer is an E8 that says what happened
    late = real_gate(behind_store(3))
    out = xl_mod.after_failed_update(late, 422, "Validation Failed")
    assert (out.row, out.reason) == ("E8", "E8_NOT_MERGED") and out.comment[1]["failed"] == "update-branch answered 422: Validation Failed"
    assert xl_mod.after_failed_update(late, 500, "boom").comment[1]["failed"] == "update-branch answered 500: boom"
    # the stop takes a stale pixi-would-merge off
    stale = decide(approve_issue(labels=[WOULD]), cfg=REAL_MODE_CFG, gh=gh_view(behind_store(3), gate=True), now=soon)
    assert xl_mod.after_failed_update(stale, 403, "x").remove == frozenset({CR, WOULD})


@pytest.mark.rule("D-90", "E7")
def test_already_merged_after_an_update_finishes_without_a_put() -> None:
    store = updated_head_store()
    raw = store.prs[("mi-bolt", 431)]
    raw.update({"merged": True, "state": "closed", "merged_by": {"login": store.login}, "merge_commit_sha": "6" * 40})
    s = updated(update_mark("u1", 200))
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(store, gate=True, viewer=True, vouch=VOUCHED))
    assert (d.row, d.reason, d.merge, d.update) == ("E7", "E7_ALREADY_MERGED", None, None)
    # a head the program cannot vouch for is no finished merge of the reviewed work
    bad = mg_module.Vouch(HEAD, NEW_HEAD, BASE_TIP, False, "extra_change", "x")
    d = decide(s, cfg=REAL_MODE_CFG, gh=gh_view(store, gate=True, viewer=True, vouch=bad))
    assert d.reason == "E8_NOT_MERGED"
    # the reviewed head itself (a merge with no update) is as before
    plain = happy_store()
    plain.prs[("mi-bolt", 431)].update({"merged": True, "state": "closed", "merged_by": {"login": plain.login}})
    assert decide(approve_issue(), cfg=REAL_MODE_CFG, gh=gh_view(plain, gate=True, viewer=True)).reason == "E7_ALREADY_MERGED"
    # and the merged update asks for the vouch first
    ask = needs(decide, s, cfg=REAL_MODE_CFG, gh=gh_view(store, gate=True))
    assert ask.vouch_from == HEAD


# --- BER-985 task #124 (owner 2026-10-21 19:5x Budapest, "Egy beállításból"): owner and login come from the settings ---


@pytest.mark.rule("D-70", "E3")
def test_the_method_stop_carries_the_owner_of_the_configuration() -> None:
    d = decide(issue(impl_step()), gh=gh_view(happy_store()))
    assert d.prompt is not None
    assert d.prompt[1].github_owner == CFG.github_owner  # the review prompt is built for the configured owner
    assert f"~/github/{CFG.github_owner}/mi-issue-forge-prompts/en/code-review.md" in assemble(d)
    other = dataclasses.replace(CFG, github_owner="example-org")
    stop = xl_mod.without_review_method(d, XL, IMPL, "en/code-review.md", other.github_owner)
    assert stop.comment == ("REVIEW_METHOD_UNREADABLE", {"path": "en/code-review.md", "owner": "example-org"})
    assert "example-org/mi-issue-forge-prompts" in xp.exec_program_text(*stop.comment[:1], "en", **stop.comment[1])


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNREADABLE")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_token_renewal_hint_names_the_configured_pixi_login(lang: str) -> None:
    cfg = dataclasses.replace(CFG, language=lang, pixi_github_login="example-bot")
    d = stop(issue(impl_step()), problem(status=401, message="Bad credentials", cause_key="auth"), now=at(25), cfg=cfg)
    assert d is not None and d.comment is not None
    text = xp.exec_program_text(*d.comment[:1], lang, **d.comment[1])
    assert "example-bot" in text and "mimukodik" not in text
    shipped = stop(issue(impl_step()), problem(status=401, message="Bad credentials", cause_key="auth"), now=at(25),
                   cfg=dataclasses.replace(CFG, language=lang))
    assert shipped is not None and shipped.comment is not None
    assert CFG.pixi_github_login in xp.exec_program_text(*shipped.comment[:1], lang, **shipped.comment[1])
