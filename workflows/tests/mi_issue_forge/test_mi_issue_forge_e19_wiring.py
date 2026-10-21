"""The seams between the slices of the E19 redesign (BER-980), tested through the real code on both sides.

The slices were written apart: the decisions (``exec_logic``, ``exec_resume``) ask the renderer of the prompts
(``exec_prompts``) for a closing paragraph, a stop line and a preview reason, and read them back from the posted body. The
tests of each slice set the other side's facts by hand; the tests here do not. A decision is made, its prompt is assembled
by the real renderer, and the body is read back by the real reader.
"""

from __future__ import annotations

import dataclasses

import pytest
from _mi_issue_forge_exec_fakes import (
    CFG,
    CHANGES,
    HEAD,
    NH,
    OTHER_HEAD,
    XL,
    decide_start,
    exec_heads,
    exec_texts,
    f,
    fix_reply,
    fix_step,
    gh_view,
    happy_store,
    human,
    impl_reply,
    impl_step,
    issue,
    prog,
    replied,
    returned,
    seconds,
    xprompt,
    xsession,
    review_reply,
    review_step,
    rounds_steps,
    with_cfg,
)
from _mi_issue_forge_exec_reply_fakes import decide, pr_store, pr_url_of
from _mi_issue_forge_fakes import LABELS, at

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp

TRIES = "Fix this first (try 2 of 3): "
TRIES_HU = "Ezt javítsd először (2/3. próba): "


def posted(d, lang: str = "en"):
    """The body the apply step posts for a decision with a prompt (assembled by the real renderer), and what the real
    reader reads back from it."""
    kind, ctx = d.prompt
    body = xp.exec_prompt_body(exec_texts(), kind, lang, ctx)
    return body, xp.parse_exec_prompt(kind, body)


def assert_fix_first(d, code: str, sentence: str, lang: str = "en") -> None:
    """The closing paragraph of the posted prompt is the sentence of the plan, and the try is read back from the body."""
    body, meta = posted(d, lang)
    head = TRIES if lang == "en" else TRIES_HU
    assert body.rstrip().endswith(head + sentence), body[-600:]
    assert meta.fix_first == xp.FixFirst(2, 3, code, sentence)
    assert d.prompt[1].fix_first == xp.FixFirst(2, 3, code, sentence)


# --- K4: every send-back code, rendered and read back (the fix_first_text contract of S1 and S5a) ----------------


@pytest.mark.rule("D-28", "D-32", "E4_RETRY")
def test_draft_and_base_on_implement_are_the_sentence_of_the_plan_and_read_back() -> None:
    # BER-994 (mi-bolt#442): a draft that targets staging
    s = issue(impl_step(impl_reply(pr_url_of(442))), identifier="BER-994")
    d = decide(s, gh=gh_view(pr_store("BER-994", 442, draft=True, base="staging"), number=442))
    assert d.reason == "E4_RETRY"
    assert_fix_first(
        d, "draft_base",
        "pull request mi-bolt#442 is a draft and targets staging, not the default branch main. If CI is green on its last "
        "commit, mark it ready for review and change its base to main, and reply again with the PR: and Preview: lines; "
        "if CI is not green, reply Needs human.",
    )


@pytest.mark.rule("D-28", "D-32", "E4_RETRY")
def test_only_a_wrong_base_on_implement_and_only_a_draft_after_a_fix() -> None:
    assert decide(issue(impl_step()), gh=gh_view(happy_store())).reason == "E3_REVIEW"  # nothing wrong: a review
    base = decide(issue(impl_step()), gh=gh_view(pr_store("BER-1", 431, base="release")))
    assert_fix_first(
        base, "draft_base",
        "pull request mi-bolt#431 targets release, not the default branch main. If CI is green on its last commit, change "
        "its base to main, and reply again with the PR: and Preview: lines; if CI is not green, reply Needs human.",
    )
    after_fix = issue(impl_step(), review_step(CHANGES, head_sha=OTHER_HEAD), fix_step(fix_reply(), findings=(f(1),)))
    d = decide(after_fix, gh=gh_view(pr_store("BER-1", 431, draft=True)))
    assert d.reason == "E4_RETRY" and d.prompt[0] == "fix" and d.prompt[1].round == 1
    assert_fix_first(
        d, "draft_base",
        "pull request mi-bolt#431 is a draft. If CI is green on its last commit, mark it ready for review, and reply again "
        "in the fix format above; if CI is not green, reply Needs human.",
    )


@pytest.mark.rule("D-28", "D-32", "E4_RETRY")
def test_draft_and_base_in_hungarian_follow_the_language_of_the_issue() -> None:
    s = issue(impl_step(impl_reply(pr_url_of(442))), identifier="BER-994")
    d = decide(s, cfg=with_cfg(language="hu"), gh=gh_view(pr_store("BER-994", 442, draft=True, base="staging"), number=442))
    assert_fix_first(
        d, "draft_base",
        "a(z) mi-bolt#442 pull request csak draft és alapága staging, nem a repó alapága (main). Ha az utolsó commitján a "
        "CI zöld, állítsd ready for review-ra és állítsd át az alapágát erre: main, és válaszolj újra a PR: és a Preview: "
        "sorral; ha a CI nem zöld, válaszolj Needs human sorral.",
        lang="hu",
    )


@pytest.mark.rule("D-29", "D-32", "E4_RETRY")
@pytest.mark.parametrize(
    ("reply_url", "gh", "sentence"),
    [
        (
            "https://github.com/mimukodik/mi-bolt/issues/431", None,
            "the PR: line is not a pull request URL: https://github.com/mimukodik/mi-bolt/issues/431. Reply again with the "
            "URL of this issue's open pull request in the PR: line.",
        ),
        (
            pr_url_of(999), "missing",
            "pull request mi-bolt#999 does not exist. Reply again with the URL of this issue's open pull request in the PR: "
            "line.",
        ),
    ],
)
def test_a_wrong_pull_request_link_is_the_sentence_of_the_plan_and_read_back(reply_url, gh, sentence) -> None:
    # BER-996 (the cart icon): the PR: line is an issue URL / a pull request that does not exist
    view = gh_view(happy_store(), "mi-bolt", 999) if gh == "missing" else None
    d = decide(issue(impl_step(impl_reply(reply_url)), identifier="BER-996"), gh=view)
    assert d.reason == "E4_RETRY"
    assert_fix_first(d, "pr_link", sentence)


@pytest.mark.rule("D-30", "D-32", "E15_RETRY_FORMAT")
@pytest.mark.parametrize(
    ("lang", "problem_text"),
    [
        ("en", "the reply is cut off (it ends with [truncated])"),
        ("hu", "a válasz csonka (a végén [truncated] áll)"),
    ],
)
def test_an_unreadable_reply_names_its_problem_through_the_real_reader(lang, problem_text) -> None:
    # BER-996 (the product card): the review reply is cut off. No fact is set by hand: the reader finds the problem.
    s = issue(impl_step(), review_step(review_reply("Approve") + "\n[truncated]"), identifier="BER-996")
    d = decide(s, cfg=with_cfg(language=lang), gh=gh_view(happy_store()))
    assert d.reason == "E15_RETRY_FORMAT"
    sentence = (
        f"your previous reply could not be read: {problem_text}. Reply again in exactly the format above."
        if lang == "en"
        else f"az előző válaszod nem olvasható: {problem_text}. Válaszolj újra, pontosan a fenti formában."
    )
    assert_fix_first(d, "format", sentence, lang)


@pytest.mark.rule("D-30", "D-32", "E15_RETRY_FORMAT")
def test_a_missing_line_and_another_steps_reply_name_the_line_and_the_keywords() -> None:
    fix_without_ci = issue(
        impl_step(), review_step(CHANGES), fix_step("Fixes:\n- F1: Fixed — wrapped\nPreview: " + "https://p.example", findings=(f(1),))
    )
    d = decide(fix_without_ci, gh=gh_view(happy_store()))
    assert d.reason == "E15_RETRY_FORMAT"
    assert_fix_first(
        d, "format",
        "your previous reply could not be read: the CI line is missing. Reply again in exactly the format above.",
    )
    wrong = decide(issue(("implement", review_reply("Approve"))))
    assert wrong.reason == "E15_RETRY_FORMAT"
    body, meta = posted(wrong)
    assert "it is the reply of another step (it has " in body and meta.fix_first.code == "format"


MIM_482_LINK = pr_url_of(265, "agent-native")


@pytest.mark.rule("D-31", "D-32", "E5_RETRY_DRAFT_GREEN")
@pytest.mark.parametrize("after_fix", [False, True])
def test_needs_human_on_a_draft_with_green_ci_is_the_sentence_of_the_plan_and_read_back(after_fix) -> None:
    # MIM-482 (agent-native#265): Pixi says Needs human because it cannot mark its own draft pull request ready
    store = pr_store("MIM-482", 265, repo="agent-native", draft=True)
    sha = store.prs[("agent-native", 265)]["head"]["sha"]
    text = f"Needs human: I cannot mark the pull request ready: {MIM_482_LINK} stays a draft for me."
    if after_fix:
        # a fix only counts the pull request it was sent to
        store = pr_store("MIM-482", 431, draft=True)
        sha = store.prs[("mi-bolt", 431)]["head"]["sha"]
        s = issue(impl_step(), review_step(CHANGES, head_sha=OTHER_HEAD), fix_step(text.replace(MIM_482_LINK, PR), findings=(f(1),)),
                  identifier="MIM-482")
        d = decide(s, gh=gh_view(store, gate=True))
        link = "mi-bolt#431"
    else:
        s = issue(impl_step(text), identifier="MIM-482")
        d = decide(s, gh=gh_view(store, "agent-native", 265, gate=True))
        link = "agent-native#265"
    assert d.reason == "E5_RETRY_DRAFT_GREEN"
    assert_fix_first(
        d, "draft_green",
        f"you replied Needs human, but pull request {link} is only a draft, and CI is green on its last commit {sha}. Mark it "
        "ready for review, then reply in the format above.",
    )


PR = pr_url_of(431)


@pytest.mark.rule("D-51", "D-32", "E13_NO_COMMIT_RETRY")
def test_fixed_without_a_new_commit_is_the_sentence_of_the_plan_and_read_back() -> None:
    # BER-1014 (mi-bolt#523): the reply says Fixed, the head is still the commit the review judged
    url = pr_url_of(523)
    s = issue(
        impl_step(impl_reply(url)), review_step(CHANGES, pr_url=url),
        fix_step(fix_reply([(1, "Fixed", "wrapped the label")]), pr_url=url, findings=(f(1),)), identifier="BER-1014",
    )
    d = decide(s, gh=gh_view(pr_store("BER-1014", 523), number=523))
    assert d.reason == "E13_NO_COMMIT_RETRY"
    assert_fix_first(
        d, "no_commit",
        f"your reply says Fixed, but no new commit arrived: the pull request's head is still {HEAD}, the commit the last "
        "review checked. Push your fix to the pull request's branch, then reply again.",
    )


@pytest.mark.rule("D-49", "D-32", "E7_RISK_QUOTE_RETRY")
def test_a_risk_quote_not_in_the_diff_is_the_sentence_of_the_plan_and_read_back_through_the_real_gate() -> None:
    # BER-1012 (mi-bolt#521): AUTO_MERGE is on and the Risk basis quotes a line that no patch of the pull request has
    quote = "- `return cart.total();` (frontend/src/cart/cart.ts) — a rounding change in one function"
    url = pr_url_of(521)
    approve = review_reply("Approve", basis=(quote,))
    s = issue(impl_step(impl_reply(url)), review_step(approve, pr_url=url), identifier="BER-1012")
    d = decide(s, cfg=with_cfg(auto_merge=True), gh=gh_view(pr_store("BER-1012", 521), number=521, gate=True))
    assert (d.row, d.reason) == ("E7", "E7_RISK_QUOTE_RETRY")
    assert_fix_first(
        d, "risk_quote",
        "the Risk basis quotes lines that are not in the pull request's changes: `return cart.total();` "
        "(frontend/src/cart/cart.ts). Quote diff lines exactly as they appear in the diff, each with its file.",
    )


# --- K4, D-30: the E14 retry and the program's own E6 take the paragraph and the stop line through the real reader -----


def continued(lang: str = "en"):
    """An issue whose step Pixi stopped on (a question), a person answered, and the program continued it: the snapshot
    right after the continuation prompt was posted (with the working label on and the session still to end), and that
    prompt's decision. The prompt carries the stop line, and (when ``fix_first`` is given) the paragraph of a send-back try."""
    s = returned(
        impl_step("Needs human: I need the staging login to check the form."),
        comment_body="The login is qa@mimukodik.hu.", stop="E5_NEEDS_HUMAN",
    )
    d = decide_start(s)
    assert (d.row, d.reason) == ("E19", "E19_TO_IMPLEMENTING")
    return s, d


def after_the_continuation(s, d, session, ctx=None):
    """``s`` with the working label of ``d`` on it and the posted prompt of ``d`` (or of ``ctx``) in its thread."""
    t = max(e.at for e in s.history)
    kind, own = d.prompt
    return dataclasses.replace(
        s,
        label_ids=s.label_ids | d.add,
        history=(*s.history, prog(seconds(t) + 10, add=list(d.add))),
        comments=(*s.comments, xprompt("cont", kind, seconds(t) + 11, session, ctx or own)),
    )


@pytest.mark.rule("D-30", "D-32", "D-38", "E14")
def test_e14_copies_the_fix_first_try_and_the_stop_line_read_back_from_the_real_body() -> None:
    """The prompt of the second try was posted with its paragraph and the stop line of the continuation; its session errors.
    The retry (E14) must carry both, read back from that body, or the send-back would start from try 1 again and never end."""
    s, d = continued()
    line = xp.StopLine("implement", "I need the staging login to check the form.", "pixi")
    assert d.prompt[1].stopped == line
    second = dataclasses.replace(
        d.prompt[1],
        fix_first=xp.FixFirst(2, 3, "format", "your previous reply could not be read: the reply is empty. Reply again in exactly the format above."),
    )
    s2 = after_the_continuation(s, d, xsession("error", body="Pixi stopped: silence timeout"), second)
    retry = decide(s2)
    assert (retry.row, retry.reason) == ("E14", "E14_RETRY")
    body, meta = posted(retry)
    assert meta.fix_first == second.fix_first and meta.stopped == line
    assert body == xp.exec_prompt_body(exec_texts(), "implement", "en", second)  # the same prompt, byte for byte


@pytest.mark.rule("D-32", "D-38", "E6")
def test_the_programs_own_e6_takes_the_stop_line_of_the_same_step_read_back_from_the_real_body() -> None:
    s, d = continued()
    line = xp.StopLine("implement", "I need the staging login to check the form.", "pixi")
    s2 = after_the_continuation(s, d, replied(impl_reply()))
    t = max(e.at for e in s2.history)
    s3 = dataclasses.replace(
        s2, history=(*s2.history, human(seconds(t) + 5, remove=list(d.add)), human(seconds(t) + 6, add=list(d.add)))
    )
    e6 = decide(s3)
    assert (e6.row, e6.reason) == ("E6", "E6_NO_PROMPT_SINCE_LABEL")
    _, meta = posted(e6)
    assert meta.stopped == line and meta.fix_first is None  # the try belongs to the E14 retry only


# --- K5: the stop line of the continuation, from the real history, written and read back --------------------------------


@pytest.mark.rule("D-27", "D-38")
def test_a_continuation_after_pixis_question_carries_a_stop_line_that_the_reader_reads_back() -> None:
    steps = [impl_step("Needs human: I need the staging login to check the form.")]
    s = returned(*steps, gate=NH, comment_body="The login is qa@mimukodik.hu.", stop="E5_NEEDS_HUMAN")
    d = decide_start(s)
    assert (d.row, d.reason) == ("E19", "E19_TO_IMPLEMENTING")
    body, meta = posted(d)
    assert meta.stopped == xp.StopLine("implement", "I need the staging login to check the form.", "pixi")
    assert 'The previous implement step stopped on this: Pixi replied "Needs human: I need the staging login to check the form.".' in body


@pytest.mark.rule("D-27", "D-33", "D-38")
def test_a_continuation_after_a_review_that_could_not_finish_runs_the_review_again_with_the_blocker() -> None:
    blocked = review_reply("Needs human", blocked="the preview returns 502 for every page, so I cannot check the criteria")
    steps = [impl_step(), review_step(blocked)]
    s = returned(*steps, comment_body="The preview was redeployed, it works now.", stop="E12_NEEDS_HUMAN")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.prompt[0], d.prompt[1].round) == ("E19", "E19_TO_CODE_REVIEW", "pr_review", 2)
    _, meta = posted(d)
    assert meta.stopped == xp.StopLine(
        "pr_review", "the preview returns 502 for every page, so I cannot check the criteria", "review"
    )


@pytest.mark.rule("D-27", "D-30", "D-38")
def test_a_continuation_after_a_program_stop_carries_its_what_happened_line() -> None:
    steps = [impl_step(), review_step(CHANGES), fix_step("I fixed it, no worries.", findings=(f(1),))]
    s = returned(*steps, comment_body="Please use the new field names.", stop="E15_UNREADABLE")
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.prompt[0]) == ("E19", "E19_TO_FIXING", "fix")
    _, meta = posted(d)
    assert meta.stopped is not None and meta.stopped.source == "program" and meta.stopped.step == "fix"
    assert meta.stopped.reason.startswith("I expected ")  # the "What happened:" line of the E15_UNREADABLE comment


# --- D-30, D-33: after an E15 the same review number --------------------------------------------------------------------


@pytest.mark.rule("D-30", "D-33", "E15", "E19")
def test_after_an_e15_on_a_review_the_person_runs_the_same_review_number_again() -> None:
    """Review 2's session ended but its reply cannot be read (the third try failed: E15). ``reviews_done`` counts that
    review, so without an explicit number the continuation would be review 3."""
    steps = [
        *rounds_steps(1)[:-1],
        review_step(
            "I looked at it and all is fine.", round=2, next_finding=2,
            previous_findings=(xp.PrevFinding(f(1), "Fixed", "x"),), fix_first=xp.FixFirst(3, 3, "format", "x"),
        ),
    ]
    s = returned(*steps, comment_body="Review it again, please.", stop="E15_UNREADABLE")
    assert xl_mod.ExecView.build(s, LABELS, XL, xl_mod.exec_prompts_of(s, exec_heads(), CFG), CFG, at(100_000)).reviews_done == 2
    d = decide_start(s, gh=gh_view(happy_store()))
    assert (d.row, d.reason, d.prompt[0], d.prompt[1].round) == ("E19", "E19_TO_CODE_REVIEW", "pr_review", 2)


# --- D-51: the third fix without a commit continues the same fix -------------------------------------------------------


@pytest.mark.rule("D-27", "D-34", "D-51", "E13_NO_COMMIT")
def test_after_the_e13_no_commit_stop_the_person_continues_the_same_fix() -> None:
    url = pr_url_of(523)
    steps = [
        impl_step(impl_reply(url)), review_step(CHANGES, pr_url=url, head_sha=HEAD),
        fix_step(fix_reply([(1, "Fixed", "wrapped the label")]), pr_url=url, findings=(f(1),)),
    ]
    s = returned(*steps, comment_body="I pushed it myself, check again.", stop="E13_NO_COMMIT", identifier="BER-1014")
    d = decide_start(s, gh=gh_view(pr_store("BER-1014", 523), number=523))
    assert (d.row, d.reason, d.prompt[0], d.prompt[1].round) == ("E19", "E19_TO_FIXING", "fix", 1)
    assert [r.body for r in d.prompt[1].requests] == ["I pushed it myself, check again."]


# --- D-57, TECH-B7 (C): Pixi's reason for "no preview" reaches the review prompt ---------------------------------------


@pytest.mark.rule("D-57", "E3")
def test_pixis_reason_for_no_preview_is_written_into_the_review_prompt() -> None:
    s = issue(impl_step("PR: " + PR + "\nPreview: None: every preview slot is taken"))
    d = decide(s, gh=gh_view(happy_store()))
    assert d.reason == "E3_REVIEW" and d.prompt[1].preview is None
    assert d.prompt[1].preview_note == "every preview slot is taken"
    body, _ = posted(d)
    assert (
        "There is no preview for this pull request (Pixi: every preview slot is taken): run the app and the tests in your "
        "sandbox."
    ) in body
    assert "This repository has no preview" not in body
    # a fix after it asks for the reason of the newest readable reply as well
    fixed = issue(
        impl_step("PR: " + PR + "\nPreview: None: every preview slot is taken"),
        review_step(CHANGES, head_sha=OTHER_HEAD, preview=None),
        fix_step(fix_reply(preview=None), preview=None, findings=(f(1),)),
    )
    again = decide(fixed, gh=gh_view(happy_store()))
    assert again.prompt[1].preview_note == "no preview in this repository"
    # a reply with a preview URL has no note
    assert decide(issue(impl_step()), gh=gh_view(happy_store())).prompt[1].preview_note is None


# --- D-31: only a pull request of the repository owner counts ---------------------------------------------------------------


@pytest.mark.rule("D-31", "D-42", "E5")
def test_a_needs_human_link_to_another_owners_pull_request_is_no_link() -> None:
    other = "https://github.com/someone-else/mi-bolt/pull/431"
    s = issue(impl_step(f"Needs human: the pull request {other} stays a draft for me."))
    v = xl_mod.ExecView.build(s, LABELS, XL, xl_mod.exec_prompts_of(s, exec_heads(), CFG), CFG, at(100_000))
    reply = v.reply(v.p)
    assert reply.needs_human_pr_url == other  # the reader takes the first pull request URL of any owner ...
    assert xl_mod.needs_human_pr_url(v) is None  # ... the decision takes only the owner's
    d = decide(s)  # no GitHub read at all
    assert (d.row, d.reason, d.prompt) == ("E5", "E5_NEEDS_HUMAN", None)


@pytest.mark.rule("D-31", "E5")
def test_a_needs_human_link_to_the_owners_pull_request_is_read_through_the_real_reader() -> None:
    link = pr_url_of(265, "agent-native")
    s = issue(impl_step(f"Needs human: {link} stays a draft for me."), identifier="MIM-482")
    v = xl_mod.ExecView.build(s, LABELS, XL, xl_mod.exec_prompts_of(s, exec_heads(), CFG), CFG, at(100_000))
    assert xl_mod.needs_human_pr_url(v) == link


# --- D-54, TECH-B7: the GitHub problem names the conversation read --------------------------------------------------------


@pytest.mark.rule("D-54", "E25", "E25_GITHUB_UNAVAILABLE")
def test_a_failed_conversation_read_names_the_comments_of_the_pull_request() -> None:
    for lang, what in (("en", "the comments on the pull request"), ("hu", "a pull request kommentjeit")):
        assert xp.GITHUB_READS[lang]["pr_conversation"] == what
        text = xp.exec_program_text(
            "E25_GITHUB_UNREADABLE", lang, pr="mi-bolt#431", what=xp.GITHUB_READS[lang]["pr_conversation"],
            answer="HTTP 410: gone", cause="x", fix="y", step="review",
        )
        assert what in text


@pytest.mark.rule("D-54", "E26")
def test_an_unreadable_optional_view_does_not_answer_a_decision_that_needs_the_pull_request() -> None:
    gh = xl_mod.GhView("mi-bolt", 431, None, unreadable=True)
    # the optional ask is answered (the step goes on), a real ask raises again so that the read is made for real
    assert xl_mod.gh_view(gh, ("mi-bolt", 431), mentions=True, optional=True) is gh
    with pytest.raises(xl_mod.NeedGitHub) as asked:
        xl_mod.gh_view(gh, ("mi-bolt", 431))
    assert asked.value.optional is False and (asked.value.repo, asked.value.number) == ("mi-bolt", 431)
