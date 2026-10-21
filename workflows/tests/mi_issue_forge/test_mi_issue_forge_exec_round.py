"""Stage 2 (BER-980), the second pass of the schedule round, end to end against the fakes.

``FakeLinear`` (with the stage-2 labels present) and ``FakeGitHub`` stand in for the two services. Pixi is
simulated: a test finishes the session of a prompt with a reply. Prompt posts are compared byte for byte
with the goldens, which the code under test never produces.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
from _mi_issue_forge_exec_fakes import (
    AM, AUTO, BUG, CR, EXE, FIX, GOLDEN_HEAD, HUMAN_QUIET, IMPL, NH, POST, RESEARCH, SKIP, WOULD, add_xprompt, ctx_for, exec_setup, finding, fix_reply, golden, golden_store, impl_reply, kind_of, pixi_replies, program_comments, program_labels, push_commit, review_reply, sim_reply, todo_issue, writes, xprompts_of,
)
from _mi_issue_forge_fakes import (
    FIXTURES, LABELS, OTHER_HUMAN_ID, FakeLinear, FakePorta, Session, Store, install, make_cfg, run_schedule,
)
from _mi_issue_forge_github_fakes import FakeGitHub, GhStore, GhWireTransport, ghc
from _support import FakeContext

import mi_issue_forge.config as config_module
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.execute as execute
import mi_issue_forge.run as run_module
from mi_issue_forge.clients import LinearError, LinearInputError, TransportError
from mi_issue_forge.github import GitHubClient, GitHubError, GitHubNotFound
from mi_issue_forge.logic import Comment
from mi_issue_forge.prompts import PromptFilesError
from mi_issue_forge.run import Clients
import mi_issue_forge.workflow as entry
from mi_issue_forge.config import config_from_module


def go(monkeypatch, store, gh=None, ctx=None, **overrides):
    """Switch stage 2 on and run one schedule round. Returns (result, ctx, FakeGitHub)."""
    _clients, github = exec_setup(monkeypatch, store, gh, **overrides)
    ctx = ctx or FakeContext()
    return run_schedule(ctx), ctx, github


def logs(ctx, event):
    return [f for e, f in ctx.logs if e == event]


# The findings of the golden examples (code-review-2, fix-1): F1 and F2 blocking, F3 not.
OLDER_HEAD = "1" * 40  # the commit the first review judged; the fix pushed GOLDEN_HEAD on top of it (D-51)
F1 = finding(1, "blocking", "frontend/src/cart/CartButton.tsx:42",
             "The checkout button overflows the card below 375 px width",
             "Chrome at 360×740 on the preview, screenshot cart-360.png")
F2 = finding(2, "blocking", "backend/services/commerce/src/test/java/CartPriceTest.java:1",
             "The test named under Proof, CartPriceTest › appliesScheduledPrice, is missing",
             "rg appliesScheduledPrice → no match")
F3 = finding(3, "non-blocking", "frontend/src/cart/CartButton.tsx:50", "The label could be shorter", "seen on the preview")
GOLDEN_REVIEW_1 = review_reply("Changes requested", [], [F1, F2, F3])
GOLDEN_FIX_1 = fix_reply([
    (1, "Fixed", "the button wraps its label below 400 px (CartButton.tsx:42)"),
    (2, "Fixed", "added CartPriceTest › appliesScheduledPrice"),
])


def ctx_for_review(round_: int, **kw):
    return ctx_for("pr_review", **{"head_sha": GOLDEN_HEAD, "round": round_, **kw})


def ctx_for_fix(round_: int, **kw):
    f = lambda t: xp.Finding(t[0], t[1], t[2], t[3], t[4])  # noqa: E731
    return ctx_for("fix", round=round_, findings=(f(F1), f(F2)), **kw)


# --- E1 and the start -----------------------------------------------------------------------------


@pytest.mark.rule("E1")
def test_e01_label_before_prompt_and_bytes_equal_golden(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    result, ctx, github = go(monkeypatch, store)
    assert writes(store) == ["UpdateLabels", "CreatePromptComment"]
    assert issue.label_ids == {BUG, EXE, IMPL}
    (prompt,) = xprompts_of(store, issue)
    assert prompt.body.encode() == golden("implement")
    assert result["execute"]["running"] == 1
    assert [i["row"] for i in result["execute"]["issues"]] == ["E1"]
    assert github.calls == []  # an implement start reads nothing from GitHub


@pytest.mark.rule("E1")
def test_e01_oldest_execute_add_first_across_teams(monkeypatch) -> None:
    store = Store(team_keys=("BER", "MIM"))
    newer = todo_issue(store, "BER-1", team="BER")  # pixi-execute put on first ...
    older_added_later = todo_issue(store, "MIM-1", team="MIM")  # ... and here later
    # The order is the pixi-execute add, not the issue age nor the identifier.
    result, _ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert [i["issue"] for i in result["execute"]["issues"] if i["row"] == "E1"] == ["BER-1"]
    assert IMPL in newer.label_ids and IMPL not in older_added_later.label_ids


@pytest.mark.rule("E1")
def test_e01_oldest_execute_add_first_even_from_a_younger_issue(monkeypatch) -> None:
    store = Store(team_keys=("BER", "MIM"))
    young = store.add_issue("MIM-9", state="unstarted", labels_=[BUG], age_seconds=10, team="MIM")
    old = store.add_issue("BER-9", state="unstarted", labels_=[BUG], age_seconds=99999, team="BER")
    store.human_change(young, add=[EXE])  # execute put on the younger issue first
    store.human_change(old, add=[EXE])
    store.advance(HUMAN_QUIET)  # D-45: five quiet minutes after the last change
    result, _ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert [i["issue"] for i in result["execute"]["issues"] if i["row"] == "E1"] == ["MIM-9"]


@pytest.mark.rule("E1")
def test_e01_limit_counts_every_team_first(monkeypatch) -> None:
    store = Store(team_keys=("BER", "MIM"))
    mim = todo_issue(store, "MIM-1", team="MIM")
    program_labels(store, mim, add=[IMPL])
    add_xprompt(store, mim, "implement")  # running, active session, in the other team
    ber = todo_issue(store, "BER-1", team="BER")
    result, ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert IMPL not in ber.label_ids
    assert result["execute"]["running"] == 1
    (limit,) = [i for i in result["execute"]["issues"] if i["issue"] == "BER-1"]
    assert (limit["row"], limit["reason"], limit["applied"]) == ("noop", "E1_LIMIT", False)


@pytest.mark.rule("E1")
def test_concurrency_2_with_3_candidates_starts_two(monkeypatch) -> None:
    store = Store()
    issues = [todo_issue(store, f"BER-{n}") for n in (1, 2, 3)]
    result, ctx, _gh = go(monkeypatch, store)  # EXECUTION_CONCURRENCY is 2
    started = [i for i in issues if IMPL in i.label_ids]
    assert [i.identifier for i in started] == ["BER-1", "BER-2"]
    rows = {i["issue"]: (i["row"], i["reason"]) for i in result["execute"]["issues"]}
    assert rows["BER-3"] == ("noop", "E1_LIMIT")
    assert result["execute"]["running"] == 2
    assert len(logs(ctx, "mi_issue_forge_exec_issue")) == 3


@pytest.mark.rule("E1")
def test_concurrency_counts_a_skipped_start(monkeypatch) -> None:
    store = Store()
    first = todo_issue(store, "BER-1")
    second = todo_issue(store, "BER-2")
    reads = {"n": 0}

    def change_labels(st, args):  # the second IssueCore read of BER-1 is the re-read before the write
        if args["id"] == first.id:
            reads["n"] += 1
            if reads["n"] == 2:
                first.label_ids.add(LABELS.skip)

    store.hooks["IssueCore"] = change_labels
    result, ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    notes = {f["issue"]: f["note"] for f in logs(ctx, "mi_issue_forge_exec_issue")}
    assert notes["BER-1"] == "issue_changed_skip"
    assert IMPL not in second.label_ids  # the skipped start may be a live session: it still holds the slot
    assert result["execute"]["running"] == 1


@pytest.mark.rule("E5")
def test_slot_freed_by_e5_lets_a_new_start_in_the_same_round(monkeypatch) -> None:
    store = Store()
    running = todo_issue(store, "BER-1")
    program_labels(store, running, add=[IMPL])
    add_xprompt(store, running, "implement", reply="Needs human: the preview cannot be deployed")
    waiting = todo_issue(store, "BER-2")
    result, _ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert NH in running.label_ids and IMPL not in running.label_ids  # E5
    assert IMPL in waiting.label_ids  # the slot E5 freed was used at once
    assert [i["row"] for i in result["execute"]["issues"]] == ["E5", "E1"]
    assert result["execute"]["running"] == 1


@pytest.mark.rule("E2")
def test_e02_comment_after_label(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, type_label=RESEARCH)
    result, _ctx, _gh = go(monkeypatch, store)
    assert writes(store) == ["UpdateLabels", "CreateComment"]  # no prompt, no slot
    assert issue.label_ids == {RESEARCH, EXE, NH}
    (comment,) = program_comments(issue)
    assert comment.body.startswith("mi-issue-forge: execution does not take Research issues")
    assert result["execute"]["running"] == 0


@pytest.mark.rule("E2", "E16", "D-5", "D-52", "D-61")
def test_e2_needs_human_is_taken_off_by_e16_and_by_d5(monkeypatch) -> None:
    for how in ("execute_removed", "skip", "triage"):
        store = Store()
        issue = todo_issue(store, type_label=RESEARCH)
        go(monkeypatch, store)  # E2: pixi-needs-human, before any prompt
        assert NH in issue.label_ids and xprompts_of(store, issue) == []
        if how == "execute_removed":
            store.human_change(issue, remove=[EXE])
            store.advance(HUMAN_QUIET)  # D-52, K3: the leftover is taken off only after five quiet minutes
        elif how == "skip":
            store.human_change(issue, add=[SKIP])
        else:
            store.human_change(issue, to_state="triage")
        store.calls.clear()
        go(monkeypatch, store)
        assert NH not in issue.label_ids, how
        if how == "execute_removed":
            # D-61, D-42: the Todo issue lost pixi-execute, but this pixi-needs-human is stage 2's (E2 wrote it, outside Triage),
            # not Pixi's elaboration question that decision 39 writes about: its text would be false and moving the issue to
            # Triage would restart an elaboration, so the label goes without a comment (as before D-61)
            assert writes(store) == ["UpdateLabels"], how
            assert all("Pixi's question is still unanswered" not in c.body for c in program_comments(issue))
        else:
            assert writes(store) == ["UpdateLabels"], how  # pixi-skip / back in Triage: no comment


@pytest.mark.rule("E2", "D-35", "D-45")
def test_e2_then_a_person_continues_with_the_request(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, type_label=None)  # no code type label: E1_TYPE_LABEL
    go(monkeypatch, store)
    assert issue.label_ids == {EXE, NH}
    store.add_comment(issue, OTHER_HUMAN_ID, "It is a bug: fix the cart button.", name="Ada")
    store.human_change(issue, add=[BUG], remove=[NH])
    store.advance(HUMAN_QUIET)  # D-45: five quiet minutes after the person's last change
    go(monkeypatch, store)
    assert IMPL in issue.label_ids and NH not in issue.label_ids
    (prompt,) = xprompts_of(store, issue)
    assert "fix the cart button" in prompt.body


@pytest.mark.rule("E2")
def test_e02_does_not_need_a_free_slot(monkeypatch) -> None:
    store = Store()
    busy = todo_issue(store, "BER-1")
    program_labels(store, busy, add=[IMPL])
    add_xprompt(store, busy, "implement")
    research = todo_issue(store, "BER-2", type_label=RESEARCH)
    go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert NH in research.label_ids


@pytest.mark.rule("E1", "D-2")
def test_e01_d2_leftover_awaiting_approval_is_swapped_in_one_update(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, extra=(LABELS.awaiting,))
    go(monkeypatch, store)
    assert [(op, a["add"], a["remove"]) for op, a in store.calls if op == "UpdateLabels"] == [
        ("UpdateLabels", [IMPL], [LABELS.awaiting])
    ]
    assert issue.label_ids == {BUG, EXE, IMPL}


# --- the Pixi simulation and the whole life of an issue ---------------------------------------------


def answer(store, issue, gh=None, **kw):
    """Pixi finishes the program's latest stage-2 prompt with a valid reply built from that prompt. With ``gh`` a fix
    first pushes its commit to the pull request (D-51: a fix that says Fixed with no new commit goes back to Pixi)."""
    latest = xprompts_of(store, issue)[-1]
    if gh is not None and kind_of(latest) == "fix":
        push_commit(gh)
    pixi_replies(store, latest, sim_reply(latest, **kw))
    return latest


def to_awaiting_merge(monkeypatch, store, gh, issue, fixes=3, **overrides):
    """E1 → implement → review → (fix → review) × ``fixes`` → Approve → E8. Returns the last result."""
    go(monkeypatch, store, gh, **overrides)  # E1
    answer(store, issue)
    go(monkeypatch, store, gh, **overrides)  # E3
    for _ in range(fixes):
        answer(store, issue, verdict="Changes requested")
        go(monkeypatch, store, gh, **overrides)  # E9
        answer(store, issue, gh=gh)  # the fix pushes a commit (D-51)
        go(monkeypatch, store, gh, **overrides)  # E13
    answer(store, issue, verdict="Approve")
    return go(monkeypatch, store, gh, **overrides)  # E8


def kinds(store, issue):
    return [kind_of(c) for c in xprompts_of(store, issue)]


@pytest.mark.rule("E1", "E3", "E8", "D-4", "D-51")
def test_the_whole_life_of_an_issue_ends_at_awaiting_merge_in_shadow_mode(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    result, ctx, github = to_awaiting_merge(monkeypatch, store, gh, issue, fixes=2)
    assert kinds(store, issue) == ["implement", "pr_review", "fix", "pr_review", "fix", "pr_review"]
    assert issue.label_ids == {BUG, EXE, AM, WOULD}  # awaiting merge, and the shadow "yes"
    assert [i["row"] for i in result["execute"]["issues"]] == ["E8"]
    assert "SetState" not in writes(store)  # stage 2 never sets the status
    assert not any(c[0] == "merge_pull" for c in github.calls)
    assert gh.merge_calls == []


@pytest.mark.rule("E3")
def test_e03_bytes_equal_golden_review_1(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    _result, _ctx, github = go(monkeypatch, store)
    assert writes(store) == ["UpdateLabels", "CreatePromptComment"]
    assert issue.label_ids == {BUG, EXE, CR}
    assert xprompts_of(store, issue)[-1].body.encode() == golden("code-review-1")
    assert ("pull", "mi-bolt", 431) in github.calls  # the head sha is read from GitHub now


@pytest.mark.rule("E3")
def test_e03_head_ref_from_real_pr(monkeypatch) -> None:
    # The pull request's branch is greg/ber-1-halloween-demo-seed: it names BER-1, not BER-2.
    store = Store()
    issue = todo_issue(store, "BER-2")
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert "does not contain BER-2" in comment.body and "I did not start the review" in comment.body
    assert len(xprompts_of(store, issue)) == 1  # no review prompt


def _templates_without_method(tmp_path, lang: str = "en"):
    """A copy of the templates fixture where ``<lang>/code-review.md`` is missing."""
    import shutil

    root = tmp_path / "prompts-repo"
    shutil.copytree(FIXTURES / "templates", root)
    (root / lang / "code-review.md").unlink()
    return root


@pytest.mark.rule("D-70")
def test_execute_start_logs_the_review_method_hash(monkeypatch) -> None:
    """The log line that opens the stage-2 pass names the method file the review prompts tell the reviewer to read and the
    hash of its bytes, so a run can be tied to the exact text."""
    import hashlib

    store = Store()
    todo_issue(store)
    _result, ctx, _gh = go(monkeypatch, store)
    raw = (FIXTURES / "templates" / "en" / "code-review.md").read_bytes()
    (start,) = logs(ctx, "mi_issue_forge_execute_start")
    assert start["review_method"] == {"path": "en/code-review.md", "sha256": hashlib.sha256(raw).hexdigest()}
    assert not [f for f in logs(ctx, "mi_issue_forge_error") if f.get("error") == "review_method_unreadable"]


@pytest.mark.rule("D-70", "E3", "E13")
def test_review_prompt_stops_the_issue_when_the_method_file_is_unreadable(monkeypatch, tmp_path) -> None:
    """E3 with an unreadable review method file: no review prompt, one flow label (pixi-needs-human), one comment that
    names the file; the error is logged and the pass goes on. After the file is back and a person answered, the review
    starts (D-27), as review 1."""
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    exec_setup(monkeypatch, store)
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", _templates_without_method(tmp_path))
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert issue.label_ids == {BUG, EXE, NH}
    assert len(xprompts_of(store, issue)) == 1  # the implement prompt only: no review prompt
    (comment,) = program_comments(issue)
    assert xp.exec_comment_code(comment.body) == "REVIEW_METHOD_UNREADABLE"
    assert "read en/code-review.md in mi-issue-forge-prompts first" in comment.body
    (error,) = [f for f in logs(ctx, "mi_issue_forge_error") if f.get("error") == "review_method_unreadable"]
    assert error["detail"].startswith("en/code-review.md: FileNotFoundError")
    assert logs(ctx, "mi_issue_forge_execute_start")[0]["review_method"] is None
    assert [i["reason"] for i in result["execute"]["issues"] if i["applied"]] == ["REVIEW_METHOD_UNREADABLE"]
    # the file is on live again: a person answers with a comment and takes the label off
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", FIXTURES / "templates")
    store.advance(HUMAN_QUIET)
    store.add_comment(issue, OTHER_HUMAN_ID, "The method file is on live now.", name="Ada")
    store.human_change(issue, remove=[NH])
    store.advance(HUMAN_QUIET)
    run_schedule(FakeContext())
    assert issue.label_ids == {BUG, EXE, CR}
    review = xprompts_of(store, issue)[-1]
    assert kind_of(review) == "pr_review" and xp.parse_exec_prompt("pr_review", review.body).round == 1
    assert "The method file is on live now." in review.body


@pytest.mark.rule("D-70", "E19", "E19_TO_CODE_REVIEW", "E13")
def test_review_method_stop_on_the_start_path_stops_again_while_the_file_is_unreadable(monkeypatch, tmp_path) -> None:
    """A person answers the stop for the unreadable method file, but the file is still unreadable. The continuation (E19,
    the start path) would post the review prompt: it posts nothing, asks again with the same comment, and the issue holds
    one flow label (pixi-needs-human) and no pixi-code-review."""
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    exec_setup(monkeypatch, store)
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", _templates_without_method(tmp_path))
    run_schedule(FakeContext())
    assert issue.label_ids == {BUG, EXE, NH} and len(program_comments(issue)) == 1
    store.advance(HUMAN_QUIET)
    store.add_comment(issue, OTHER_HUMAN_ID, "I fixed the method file.", name="Ada")
    store.human_change(issue, remove=[NH])
    store.advance(HUMAN_QUIET)
    ctx = FakeContext()
    result = run_schedule(ctx)  # the file is still missing
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"] if i["applied"]] == [("E19", "REVIEW_METHOD_UNREADABLE")]
    assert len(xprompts_of(store, issue)) == 1  # the implement prompt only: no review prompt on the start path
    assert issue.label_ids == {BUG, EXE, NH}  # one flow label: pixi-needs-human
    assert [xp.exec_comment_code(c.body) for c in program_comments(issue)] == ["REVIEW_METHOD_UNREADABLE"] * 2


@pytest.mark.rule("E4", "D-29", "D-32")
def test_e04_pr_not_found_goes_back_to_pixi_twice_and_then_to_a_person(monkeypatch) -> None:
    """BER-996: Pixi answers with a pull request link that does not exist. The program sends the implement step back to
    Pixi with the exact fault (try 2 of 3, then try 3 of 3); a third wrong link goes to a person."""
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply("https://github.com/mimukodik/mi-bolt/pull/9999"))
    result, _c, github = go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, IMPL} and program_comments(issue) == []  # the label stays, nobody is asked
    second = xprompts_of(store, issue)[-1]
    print("ROWS", result["execute"], len(xprompts_of(store, issue)), github.calls)
    assert xp.parse_exec_prompt("implement", second.body).fix_first.try_no == 2
    assert "Fix this first (try 2 of 3): pull request mi-bolt#9999 does not exist." in second.body
    pixi_replies(store, second, impl_reply("https://github.com/mimukodik/mi-bolt/pull/9999"))
    go(monkeypatch, store)
    third = xprompts_of(store, issue)[-1]
    assert xp.parse_exec_prompt("implement", third.body).fix_first.try_no == 3 and program_comments(issue) == []
    pixi_replies(store, third, impl_reply("https://github.com/mimukodik/mi-bolt/pull/9999"))
    go(monkeypatch, store)
    assert NH in issue.label_ids and IMPL not in issue.label_ids
    assert "pull request mi-bolt#9999 was not found on GitHub" in program_comments(issue)[0].body


@pytest.mark.rule("E9")
def test_e09_bytes_equal_golden_fix_1(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[CR])
    add_xprompt(store, issue, "implement", reply=impl_reply())  # (older than the label: the test only needs the data)
    review_prompt = add_xprompt(store, issue, "pr_review", ctx_for_review(1), reply=GOLDEN_REVIEW_1)
    go(monkeypatch, store)
    assert writes(store) == ["UpdateLabels", "CreatePromptComment"]
    assert issue.label_ids == {BUG, EXE, FIX}
    assert xprompts_of(store, issue)[-1].body.encode() == golden("fix-1")
    assert review_prompt.session.status == "complete"


@pytest.mark.rule("E13", "D-51")
def test_e13_bytes_equal_golden_review_2(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    program_labels(store, issue, add=[CR], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, head_sha=OLDER_HEAD), reply=GOLDEN_REVIEW_1)
    program_labels(store, issue, add=[FIX], remove=[CR])
    add_xprompt(store, issue, "fix", ctx_for_fix(1), reply=GOLDEN_FIX_1)
    go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, CR}
    assert xprompts_of(store, issue)[-1].body.encode() == golden("code-review-2")


@pytest.mark.rule("E6")
def test_e06_failed_prompt_post_is_reposted_next_round(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)

    def fail_once(st, args):
        del st.hooks["CreatePromptComment"]
        raise RuntimeError("Linear is down")

    store.hooks["CreatePromptComment"] = fail_once
    result, _ctx, _gh = go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, IMPL} and xprompts_of(store, issue) == []
    assert [e["error"] for e in result["execute"]["errors"]] == ["RuntimeError"]
    result, _ctx, _gh = go(monkeypatch, store)  # the label is there, the prompt since the label is not
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E6_NO_PROMPT_SINCE_LABEL"]
    (prompt,) = xprompts_of(store, issue)
    assert prompt.body.encode() == golden("implement")


@pytest.mark.rule("E14")
def test_e14_late_session_guard_skips_repost(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    prompt = add_xprompt(store, issue, "implement", status="none")
    store.advance(16 * 60)  # 15 minutes without a session is an error
    reads = {"n": 0}

    def session_appears(st, args):
        reads["n"] += 1
        if reads["n"] == 2:  # the second read is the guard's fresh one
            prompt.session = Session("late-session", "active")

    store.hooks["IssueComments"] = session_appears
    result, ctx, _gh = go(monkeypatch, store)
    assert len(xprompts_of(store, issue)) == 1  # nothing reposted
    assert [f["note"] for f in logs(ctx, "mi_issue_forge_exec_issue")] == ["late_session_skip"]
    assert logs(ctx, "mi_issue_forge_late_session_skip")


@pytest.mark.rule("E14")
def test_e14_a_no_session_prompt_is_reposted_with_the_same_content(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", status="none")
    store.advance(16 * 60)
    result, _ctx, _gh = go(monkeypatch, store)
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E14_RETRY"]
    first, second = xprompts_of(store, issue)
    assert first.body == second.body
    assert writes(store) == ["CreatePromptComment"]  # no label change for a retry


@pytest.mark.rule("E15")
def test_e15_third_no_session_late_session_guard(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    for _ in range(2):
        add_xprompt(store, issue, "implement", reply="boom", status="error")
    third = add_xprompt(store, issue, "implement", status="none")
    store.advance(16 * 60)
    reads = {"n": 0}

    def session_appears(st, args):
        reads["n"] += 1
        if reads["n"] == 2:
            third.session = Session("late-session", "active")

    store.hooks["IssueComments"] = session_appears
    _result, ctx, _gh = go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, IMPL}  # not moved to needs-human: Pixi is running
    assert [f["note"] for f in logs(ctx, "mi_issue_forge_exec_issue")] == ["late_session_skip"]
    assert program_comments(issue) == []


@pytest.mark.rule("E15", "E15_THIRD_ERROR")
def test_e15_third_error_goes_to_needs_human_with_the_comment(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    for _ in range(3):
        add_xprompt(store, issue, "implement", reply="boom", status="error")
    go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, NH}
    assert "Pixi's run failed 3 times in the implement step" in program_comments(issue)[0].body


@pytest.mark.rule("E15", "D-15", "E15_TOO_MANY_ACTIVITIES")
def test_e15_too_many_activities_is_read_as_an_answer_not_a_stuck_issue(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())

    def too_many(st, args):
        raise LinearError(200, "agent session has too many activities")

    store.hooks["SessionTerminal"] = too_many
    go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, NH}
    assert "I could not find Pixi's reply in its implement session" in program_comments(issue)[0].body


# --- E7/E8: the merge gate, shadow and real ----------------------------------------------------------


def approved_issue(store, ident="BER-1", head=GOLDEN_HEAD, ended=None):
    """An issue in code review whose review (head ``head``, risk LOW) approved the pull request."""
    issue = todo_issue(store, ident)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    program_labels(store, issue, add=[CR], remove=[IMPL])
    review = add_xprompt(store, issue, "pr_review", ctx_for_review(1, head_sha=head), reply=sim_approve())
    if ended is not None:
        review.terminal = Session(review.terminal.id, "complete", "response", review.terminal.terminal_body, ended)
    return issue, review


def sim_approve() -> str:
    return review_reply("Approve", [], [])


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_never_puts(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()  # allow_merge is False: a merge would raise AssertionError
    result, ctx, github = go(monkeypatch, store, gh)
    assert result["execute"]["errors"] == []
    assert not any(c[0] == "merge_pull" for c in github.calls)
    assert issue.label_ids == {BUG, EXE, AM, WOULD}
    assert writes(store) == ["UpdateLabels", "CreateComment"]
    assert not any(s.startswith("exec:merge") for s in ctx.steps)


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_yes_adds_would_merge(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    _result, ctx, _gh = go(monkeypatch, store)
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0] == "mi-issue-forge: would have merged: yes"
    assert "- auto_merge: not evaluated (shadow mode)" in comment.body
    (line,) = logs(ctx, "mi_issue_forge_would_merge")
    assert line["would"] is True and line["failed"] == [] and line["pr"] == 431 and line["issue"] == "BER-1"
    assert line["head_sha"] == GOLDEN_HEAD and line["method"] == "merge"


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_no_has_no_would_merge_label(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.prs[("mi-bolt", 431)]["body"] = "Fix.\n\n## Rollout\nSwitch the flag after the deploy."
    go(monkeypatch, store, gh)
    assert issue.label_ids == {BUG, EXE, AM}
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0] == "mi-issue-forge: would have merged: no"
    assert "no_rollout: fail" in comment.body


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_missing_would_merge_label_still_comments(monkeypatch) -> None:
    store = Store()
    store.hidden_labels = {"pixi-would-merge"}
    issue, _ = approved_issue(store)
    result, _ctx, _gh = go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, AM}
    assert len(program_comments(issue)) == 1
    assert "error" not in result["execute"]


@pytest.mark.rule("E8", "D-4")
def test_e08_shadow_round_wire_has_no_put(monkeypatch) -> None:
    store = Store()
    approved_issue(store)
    gh = golden_store()
    clients, _fake = exec_setup(monkeypatch, store, gh)
    wire = GhWireTransport(gh)
    clients.github = GitHubClient(wire, config_from_module(entry.__dict__))
    run_schedule(FakeContext())
    assert wire.methods and set(wire.methods) == {"GET"}  # shadow reads GitHub and writes nothing to it
    assert "/status" not in " ".join(r["url"] for r in wire.requests)


@pytest.mark.rule("E8", "D-4", "D-54")
def test_e08_auto_merge_off_without_shadow_goes_at_once(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    _result, _ctx, github = go(monkeypatch, store, AUTO_MERGE_SHADOW=False)
    assert issue.label_ids == {BUG, EXE, AM}
    # D-54 (E26): a working label with a known pull request reads the pull request and its conversation before the step
    # goes on; the merge gate itself (the files and the Actions runs) is not read
    assert github.calls == [("pull", "mi-bolt", 431), ("repo", "mi-bolt"), ("pr_conversation", "mi-bolt", 431)]
    assert "auto_merge: AUTO_MERGE is False" in program_comments(issue)[0].body


class JsonCtx(FakeContext):
    async def step(self, name, fn):
        result = await fn()
        assert json.loads(json.dumps(result)) == result, name  # a step result is JSON-compatible
        self.steps.append(name)
        return result


@pytest.mark.rule("E7", "D-3", "D-4")
def test_e07_order_merge_labels_comment(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    ctx = JsonCtx()
    result, ctx, github = go(monkeypatch, store, gh, ctx=ctx, AUTO_MERGE=True)
    assert [s.split(":")[1] for s in ctx.steps if s.startswith("exec:")] == ["merge", "labels", "comment"]
    assert gh.merge_calls == [("mi-bolt", 431, GOLDEN_HEAD, "merge")]
    assert issue.label_ids == {BUG, AUTO, POST}  # J1: pixi-execute goes with the awaiting-merge label
    (comment,) = program_comments(issue)
    assert comment.body.startswith(f"mi-issue-forge: merged https://github.com/mimukodik/mi-bolt/pull/431 (merge, commit {gh.merge_response[1]['sha']})")
    assert writes(store) == ["UpdateLabels", "CreateComment"]
    assert result["execute"]["errors"] == []


@pytest.mark.rule("E7", "D-3", "D-4")
def test_e07_real_mode_wire_writes_only_the_merge(monkeypatch) -> None:
    store = Store()
    approved_issue(store)
    gh = golden_store()
    gh.allow()
    clients, _fake = exec_setup(monkeypatch, store, gh, AUTO_MERGE=True)
    wire = GhWireTransport(gh)
    clients.github = GitHubClient(wire, config_from_module(entry.__dict__))
    run_schedule(FakeContext())
    assert wire.methods.count("PUT") == 1 and set(wire.methods) == {"GET", "PUT"}
    assert wire.requests[-1]["json"] == {"merge_method": "merge", "sha": GOLDEN_HEAD}


@pytest.mark.rule("E8", "D-4")
def test_e08_merge_409_goes_to_awaiting_merge_with_message(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow("s2_synthetic_merge_409.json")
    ctx = JsonCtx()
    go(monkeypatch, store, gh, ctx=ctx, AUTO_MERGE=True)
    assert issue.label_ids == {BUG, EXE, AM}  # not auto-merged, no post-review
    (comment,) = program_comments(issue)
    assert "merge call returned 409: Head branch was modified" in comment.body
    assert comment.body.startswith("mi-issue-forge: the review approved")
    assert [s.split(":")[1] for s in ctx.steps if s.startswith("exec:")] == ["merge", "labels", "comment"]


@pytest.mark.rule("E7")
def test_e07_idempotent_when_the_pull_request_is_already_merged_by_the_token(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    raw = gh.prs[("mi-bolt", 431)]
    raw["merged"] = True
    raw["state"] = "closed"
    raw["merged_by"] = {"login": gh.login}
    raw["merge_commit_sha"] = "6" * 40
    _result, ctx, github = go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert not any(c[0] == "merge_pull" for c in github.calls)  # finished without the PUT
    assert issue.label_ids == {BUG, AUTO, POST}  # J1
    assert not any(s.startswith("exec:merge") for s in ctx.steps)


@pytest.mark.rule("E7_E8_WAIT", "D-25")
def test_wait_keeps_the_slot_and_writes_nothing(monkeypatch) -> None:
    store = Store()
    issue, review = approved_issue(store)
    gh = golden_store()
    gh.set_runs("mi-bolt", GOLDEN_HEAD, "s2_derived_runs_in_progress.json")
    waiting = todo_issue(store, "BER-2")
    result, _ctx, _gh = go(monkeypatch, store, gh, EXECUTION_CONCURRENCY=1)
    assert store.calls == []  # the waiting issue writes nothing, and the second one cannot start
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [
        ("wait", "E7_WAIT_CI"), ("noop", "E1_LIMIT"),
    ]
    assert result["execute"]["running"] == 1 and IMPL not in waiting.label_ids


@pytest.mark.rule("E7_E8_WAIT", "E8", "D-25")
def test_wait_then_fails_after_60_minutes(monkeypatch) -> None:
    store = Store()
    issue, review = approved_issue(store)
    gh = golden_store()
    gh.set_runs("mi-bolt", GOLDEN_HEAD, "s2_derived_runs_in_progress.json")
    go(monkeypatch, store, gh)
    assert store.calls == []
    store.advance(3601)
    go(monkeypatch, store, gh)
    assert issue.label_ids == {BUG, EXE, AM}
    assert "ci: fail" in program_comments(issue)[0].body


# --- the human's side: E19, E20, E21, E22, E23, and the takeovers ---------------------------------------------

REQUEST_BODY = "Keep the old button label for now.\nThe new wording needs marketing approval."
PERSON = "Gábor Harangozó"


def person_comments(store, issue, body=REQUEST_BODY, days=2):
    store.advance(days * 86400)  # the golden request is dated 2026-10-20
    store.add_comment(issue, OTHER_HUMAN_ID, body, name=PERSON)


def person_removes(store, issue, **change):
    """The person's label change comes last (D-37: the comment first, the label at the end), and the program acts only
    when five quiet minutes have passed since it (D-45)."""
    store.human_change(issue, **change)
    store.advance(HUMAN_QUIET)


@pytest.mark.rule("E19", "D-12", "D-27", "D-38", "D-45")
def test_e19_bytes_equal_golden_implement_continue(monkeypatch) -> None:
    """The story of the spec example implement-continue: Pixi stopped with a question, the person answers in a new comment
    and removes the label last, and five minutes later the same step continues with the stop line and the request."""
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    go(monkeypatch, store, gh)  # E1
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: I need the staging login to check the form.")
    go(monkeypatch, store, gh)  # E5
    assert issue.label_ids == {BUG, EXE, NH}
    person_comments(
        store, issue, "The staging login is qa@mimukodik.hu, the password is in the team vault under staging-qa."
    )
    store.human_change(issue, remove=[NH])
    store.advance(HUMAN_QUIET - 1)  # one second short of five minutes: the program waits and writes nothing
    calls_before = len(store.calls)
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert store.calls[calls_before:] == [] and issue.label_ids == {BUG, EXE}
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("noop", "E19_WAIT_QUIET")]
    store.advance(60)  # the next round, a minute later
    calls_before = len(store.calls)
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [op for op, _ in store.calls[calls_before:]] == ["UpdateLabels", "CreatePromptComment"]  # label, prompt
    assert issue.label_ids == {BUG, EXE, IMPL}
    assert xprompts_of(store, issue)[-1].body.encode() == golden("implement-continue")
    assert [i["row"] for i in result["execute"]["issues"]] == ["E19"]


@pytest.mark.rule("E19", "D-27", "D-37")
def test_e19_without_a_new_comment_puts_the_label_back_and_asks_for_one(monkeypatch) -> None:
    """BER-993: the person removes pixi-needs-human without writing a comment. Nothing starts: the label goes back with a
    request for a new comment (a reply in Pixi's thread does not count)."""
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    go(monkeypatch, store, gh)  # E1
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: I need the staging login to check the form.")
    go(monkeypatch, store, gh)  # E5
    prompts = len(xprompts_of(store, issue))
    person_removes(store, issue, remove=[NH])
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E19", "E19_NEEDS_COMMENT")]
    assert issue.label_ids == {BUG, EXE, NH} and len(xprompts_of(store, issue)) == prompts
    body = program_comments(issue)[-1].body
    assert body.splitlines()[0] == "mi-issue-forge: I need a new comment before I continue."
    assert "not a reply in Pixi's thread" in body


@pytest.mark.rule("E19", "D-27", "D-45")
def test_e19_waits_for_the_limit(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    waiting = todo_issue(store, "BER-1")
    go(monkeypatch, store, gh, EXECUTION_CONCURRENCY=1)
    pixi_replies(store, xprompts_of(store, waiting)[-1], "Needs human: a decision")
    go(monkeypatch, store, gh, EXECUTION_CONCURRENCY=1)
    person_comments(store, waiting, "Use the staging login.")
    person_removes(store, waiting, remove=[NH])  # the person answers (comment first, label last) ...
    other = todo_issue(store, "BER-2")  # ... but another issue took the only slot meanwhile
    program_labels(store, other, add=[IMPL])
    add_xprompt(store, other, "implement")
    result, _ctx, _gh = go(monkeypatch, store, gh, EXECUTION_CONCURRENCY=1)
    assert IMPL not in waiting.label_ids
    (limit,) = [i for i in result["execute"]["issues"] if i["issue"] == "BER-1"]
    assert (limit["row"], limit["reason"]) == ("noop", "E19_LIMIT")
    pixi_replies(store, xprompts_of(store, other)[-1], "Needs human: also stuck")
    go(monkeypatch, store, gh, EXECUTION_CONCURRENCY=1)  # E5 frees the slot, the same round starts it
    assert IMPL in waiting.label_ids


@pytest.mark.rule("E20", "D-9", "D-50")
def test_e20_human_merge_removes_label(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, state="started")  # In Review: the Linear GitHub automation moved it
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply("https://github.com/mimukodik/mi-bolt/pull/420"))
    program_labels(store, issue, add=[AM, WOULD], remove=[IMPL])
    gh = GhStore.real()  # mi-bolt#420 is a real merged pull request
    merged_head = gh.prs[("mi-bolt", 420)]["head"]["sha"]
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, pr_url="https://github.com/mimukodik/mi-bolt/pull/420", head_sha=merged_head), reply=sim_approve())
    go(monkeypatch, store, gh)
    # J1: awaiting-merge and pixi-execute are gone; D-50: the commit that was merged is the commit that was judged, so
    # the would-merge label was right and stays
    assert issue.label_ids == {BUG, WOULD}
    assert writes(store)[-1:] == ["UpdateLabels"]


@pytest.mark.rule("E20", "D-50")
def test_e20_another_commit_merged_takes_would_merge_off(monkeypatch) -> None:
    """BER-1013: the review judged one commit, a person pushed another and merged: the label that said "would merge" was
    about a commit that is not the one that was merged, so it goes with the others (and the log keeps both commits)."""
    store = Store()
    issue = todo_issue(store, state="started")
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply("https://github.com/mimukodik/mi-bolt/pull/420"))
    program_labels(store, issue, add=[AM, WOULD], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, pr_url="https://github.com/mimukodik/mi-bolt/pull/420", head_sha=OLDER_HEAD), reply=sim_approve())
    _result, ctx, _gh = go(monkeypatch, store, GhStore.real())
    assert issue.label_ids == {BUG}  # awaiting-merge, pixi-execute and would-merge are gone
    (line,) = logs(ctx, "mi_issue_forge_merge_seen")
    assert line["judged_sha"] == OLDER_HEAD and line["would_merge_removed"] is True


@pytest.mark.rule("E20", "D-9")
def test_e20_in_todo_does_not_start_the_issue_again(monkeypatch) -> None:
    # Nothing moved the issue out of Todo (no Linear GitHub automation); a person merges the pull request.
    store = Store()
    issue = todo_issue(store)  # stays in Todo
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply("https://github.com/mimukodik/mi-bolt/pull/420"))
    program_labels(store, issue, add=[AM], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, pr_url="https://github.com/mimukodik/mi-bolt/pull/420"), reply=sim_approve())
    gh = GhStore.real()
    go(monkeypatch, store, gh)
    assert issue.label_ids == {BUG}  # J1: E20 took the awaiting-merge label and pixi-execute off in one write ...
    prompts = len(xprompts_of(store, issue))
    store.calls.clear()
    store.reads.clear()
    result, _ctx, _gh = go(monkeypatch, store, gh)  # ... and the next round does not run an E1
    assert issue.label_ids == {BUG} and len(xprompts_of(store, issue)) == prompts
    assert writes(store) == [] and result["execute"]["issues"] == []
    assert "IssueComments" not in store.reads  # settled from the history: the comments are not even read
    # J1: restart = a person puts pixi-execute on again (no guard, no history pre-filter); D-45: five quiet minutes later
    person_removes(store, issue, add=[EXE])
    go(monkeypatch, store, gh)
    assert IMPL in issue.label_ids


@pytest.mark.rule("E1")
def test_a_started_issue_nobody_gave_back_is_dropped_before_its_comments_are_read(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, state="started")  # In Progress with pixi-execute, never run by stage 2
    result, _ctx, _gh = go(monkeypatch, store)
    assert result["execute"]["issues"] == [] and "IssueComments" not in store.reads
    assert issue.label_ids == {BUG, EXE}


@pytest.mark.rule("E5", "E19", "D-27", "D-45")
def test_a_started_issue_a_person_gave_back_still_continues(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, state="started")
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply="Needs human: the repository is not reachable")
    go(monkeypatch, store)  # E5
    assert NH in issue.label_ids
    person_comments(store, issue, "The repository is reachable now.")
    person_removes(store, issue, remove=[NH])
    result, _ctx, _gh = go(monkeypatch, store)
    assert IMPL in issue.label_ids
    assert [i["row"] for i in result["execute"]["issues"]] == ["E19"]


@pytest.mark.rule("E22")
def test_e22_a_closed_pull_request_waits_for_the_person(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[AM])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, pr_url="https://github.com/mimukodik/mi-bolt/pull/423"), reply=sim_approve())
    gh = GhStore.real()
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert store.calls == []
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E22", "E22_PR_CLOSED")]


@pytest.mark.rule("E23")
def test_e23_post_review_removal_changes_nothing(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, state="started")
    program_labels(store, issue, add=[AUTO, POST])
    store.human_change(issue, remove=[POST])
    result, _ctx, github = go(monkeypatch, store)
    assert store.calls == [] and github.calls == []
    assert result["execute"]["issues"] == []  # a final label is never even stepped


@pytest.mark.rule("E21", "D-12", "D-39", "D-45", "D-50")
def test_e21_round_numbers_continue_and_bytes_equal_golden_fix_request(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    to_awaiting_merge(monkeypatch, store, gh, issue, fixes=3)
    assert issue.label_ids == {BUG, EXE, AM, WOULD}
    person_comments(store, issue)
    person_removes(store, issue, remove=[AM])  # a person removes awaiting-merge (comment first, label last): a send-back
    calls_before = len(store.calls)
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [op for op, _ in store.calls[calls_before:]] == ["UpdateLabels", "CreateComment", "CreatePromptComment"]
    assert issue.label_ids == {BUG, EXE, FIX}  # D-50: the send-back takes the stale pixi-would-merge off
    sent_back = [c for c in program_comments(issue) if c.body.startswith("mi-issue-forge: sent back")]
    assert sent_back[0].body.splitlines()[0] == "mi-issue-forge: sent back (+2 rounds, once per issue)"
    assert xprompts_of(store, issue)[-1].body.encode() == golden("fix-request")  # round 4, no findings, the request
    assert [i["row"] for i in result["execute"]["issues"]] == ["E21"]


@pytest.mark.rule("E13", "D-27", "D-45", "D-51")
def test_the_preview_of_the_newest_readable_fix_survives_a_needs_human_fix(monkeypatch) -> None:
    # fix 1 reports a new preview, fix 2 replies "Needs human", a person continues (E19): the next prompt
    # carries the preview of fix 1, not the one of the implement reply.
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    v1, v2 = "https://pr-431-v1.preview.example", "https://pr-431-v2.preview.example"
    go(monkeypatch, store, gh)  # E1
    pixi_replies(store, xprompts_of(store, issue)[-1], impl_reply(preview=v1))
    go(monkeypatch, store, gh)  # E3
    answer(store, issue, verdict="Changes requested")
    go(monkeypatch, store, gh)  # E9
    push_commit(gh)  # D-51: the fix pushes its commit before it says Fixed
    pixi_replies(store, xprompts_of(store, issue)[-1], fix_reply([(1, "Fixed", "wrapped")], preview=v2))
    go(monkeypatch, store, gh)  # E13
    answer(store, issue, verdict="Changes requested")
    go(monkeypatch, store, gh)  # E9 again
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: the preview needs a login")
    go(monkeypatch, store, gh)  # E5
    assert NH in issue.label_ids
    person_comments(store, issue, "The login is in the vault.")
    person_removes(store, issue, remove=[NH])
    go(monkeypatch, store, gh)  # E19
    assert FIX in issue.label_ids
    latest = xprompts_of(store, issue)[-1]
    assert v2 in latest.body and v1 not in latest.body


@pytest.mark.no_rule("an unfinished prompt: the issue waits, nothing is fetched (no transition)")
def test_nothing_is_fetched_while_the_latest_prompt_is_unfinished(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    go(monkeypatch, store, gh)  # E1
    answer(store, issue)
    go(monkeypatch, store, gh)  # E3: the review prompt, its session still active
    store.reads.clear()
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [i["reason"] for i in result["execute"]["issues"]] == ["C2_UNFINISHED"]
    assert "SessionTerminal" not in store.reads


@pytest.mark.rule("E16")
def test_e16_skip_added_removes_the_flow_label(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    store.human_change(issue, add=[SKIP])
    result, _ctx, _gh = go(monkeypatch, store)
    assert issue.label_ids == {BUG, EXE, SKIP}
    assert [i["row"] for i in result["execute"]["issues"]] == ["E16"]
    assert result["execute"]["running"] == 0


@pytest.mark.rule("E18", "D-48")
def test_e18_closed_by_a_person_removes_the_flow_label(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    store.human_change(issue, to_state="completed")
    result, _ctx, _gh = go(monkeypatch, store)
    assert issue.label_ids == {BUG}  # D-48: Done by a person takes the working label and pixi-execute off, at once
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E18", "E18_TAKEOVER_CLOSED")]


@pytest.mark.rule("E18", "D-48", "D-50")
def test_e18_done_takes_would_merge_off_but_the_type_label_stays(monkeypatch) -> None:
    """TECH-26 override (owner, 2026-10-21): BER-1 waits at pixi-awaiting-merge with pixi-would-merge, the pull request is
    open, and a person moves the issue to Done. Every program label goes, the type label (pixi-bug) stays."""
    store = Store()
    issue = todo_issue(store, state="started")
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply("https://github.com/mimukodik/mi-bolt/pull/420"))
    program_labels(store, issue, add=[AM, WOULD], remove=[IMPL])
    store.human_change(issue, to_state="completed")
    result, _ctx, _gh = go(monkeypatch, store, GhStore.real())
    assert issue.label_ids == {BUG}
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E18", "E18_TAKEOVER_CLOSED")]


@pytest.mark.rule("E18", "D-5", "D-52")
def test_d5_back_to_triage_removes_the_label_and_stage_1_takes_the_issue_next_round(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    assert IMPL in issue.label_ids
    store.human_change(issue, to_state="triage")
    pixi_replies(store, xprompts_of(store, issue)[-1], "Stopped on request.")  # the webhook interrupted Pixi
    store.calls.clear()
    result, ctx, _gh = go(monkeypatch, store)
    # Stage 1 saw a Triage issue with a stage-2 flow label and left it alone (no exclusive-group error) ...
    assert [row for row in (i["row"] for i in result["issues"])] == ["noop"] or result["issues"] == []
    # ... and stage 2 took the label off; the PR is not touched.
    assert [(op, a["remove"]) for op, a in store.calls] == [("UpdateLabels", [IMPL])]
    assert [i["row"] for i in result["execute"]["issues"]] == ["E18"]
    assert not logs(ctx, "mi_issue_forge_label_input_error")
    store.advance(HUMAN_QUIET)  # D-52: stage 1 starts a human-signalled issue after five quiet minutes
    go(monkeypatch, store)
    assert LABELS.elaborating in issue.label_ids  # the next round elaborates it again


@pytest.mark.rule("E16")
def test_e16_e18_leave_a_stage1_leftover_needs_human(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store, state="triage")  # a needs-human stage 1 left behind in Triage (D-2) ...
    program_labels(store, issue, add=[NH])
    store.human_change(issue, to_state="unstarted")  # ... then the approval: Todo + pixi-execute
    store.human_change(issue, add=[SKIP])
    result, _ctx, _gh = go(monkeypatch, store)
    assert NH in issue.label_ids
    assert [c for c in store.calls if c[0] == "UpdateLabels"] == []


@pytest.mark.rule("E18")
def test_a_person_moving_to_in_review_is_not_a_takeover(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)
    store.human_change(issue, to_state="started")  # the Linear GitHub automation (a PR author actor)
    store.calls.clear()
    go(monkeypatch, store)
    assert IMPL in issue.label_ids and store.calls == []


# --- GitHub trouble ----------------------------------------------------------------------------------------


class FlakyGitHub(FakeGitHub):
    """A GitHub that fails with ``error`` on every read until ``error`` is cleared."""

    def __init__(self, store, error):
        super().__init__(store)
        self.error = error

    async def pull(self, repo, number):
        if self.error is not None:
            raise self.error
        return await super().pull(repo, number)


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNAVAILABLE")
def test_a_transient_github_error_makes_no_decision_and_the_next_round_retries(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    for error in (GitHubError(503, "unavailable"), GitHubError(401, "bad credentials"), GitHubError(403, "forbidden"),
                  GitHubError(429, "rate limited"), TransportError("URLError")):
        store.calls.clear()
        _clients, _fake = exec_setup(monkeypatch, store)
        flaky = FlakyGitHub(golden_store(), error)
        monkeypatch.setattr(run_module, "_make_clients", lambda cfg, flaky=flaky: Clients(app=FakeLinear(store), porta=FakePorta(), github=flaky))
        ctx = FakeContext()
        result = run_schedule(ctx)
        assert store.calls == [], error  # a broken credential must not move the issue to needs-human
        assert [e["error"] for e in result["execute"]["errors"]] == ["gh_transient"], error
        assert logs(ctx, "mi_issue_forge_exec_github_transient")
    result, _ctx, _gh = go(monkeypatch, store)  # GitHub is back
    assert issue.label_ids == {BUG, EXE, CR}


@pytest.mark.rule("E25", "E4_NO_PR", "D-10", "D-29")
def test_a_github_404_is_a_real_pr_not_found(monkeypatch) -> None:
    """GitHub answers 404 for the pull request but the repository is readable: the pull request does not exist. D-29: the
    first two times Pixi gets the implement step back with that fault; only the third wrong link asks a person."""
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    gh = golden_store()
    del gh.prs[("mi-bolt", 431)]
    go(monkeypatch, store, gh)
    assert issue.label_ids == {BUG, EXE, IMPL} and program_comments(issue) == []
    retry = xprompts_of(store, issue)[-1]
    assert "Fix this first (try 2 of 3): pull request mi-bolt#431 does not exist." in retry.body
    for _ in range(2):
        pixi_replies(store, xprompts_of(store, issue)[-1], impl_reply())
        go(monkeypatch, store, gh)
    assert NH in issue.label_ids and "was not found" in program_comments(issue)[0].body


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNREADABLE")
def test_a_repository_the_token_cannot_see_is_not_a_missing_pr(monkeypatch) -> None:
    # A fine-grained token answers 404 for a repository outside its scope: that is no "PR not found" (E4),
    # and on E19 / E21 no reason to start a new implementation next to the real pull request.
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    gh = golden_store()
    del gh.prs[("mi-bolt", 431)]
    del gh.repos["mi-bolt"]
    result, ctx, _gh = go(monkeypatch, store, gh)
    # J2: an answer a retry will not change goes to needs-human at once, with a comment describing the problem
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert "What happened:" in comment.body and "mi-bolt#431" in comment.body
    assert "the token cannot see the repository mi-bolt" in comment.body and "remove pixi-needs-human" in comment.body
    assert result["execute"]["errors"] == []  # a decision was made, so it is no error of the round
    assert not logs(ctx, "mi_issue_forge_exec_github_transient")
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E25_GITHUB_UNREADABLE"]


@pytest.mark.rule("E25", "D-10", "D-27", "E25_GITHUB_UNREADABLE")
def test_a_permanent_github_4xx_is_reported_as_unreadable_and_decides_nothing(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    for error, status in ((GitHubError(410, "gone"), "HTTP 410: gone"), (GitHubError(422, "unprocessable"), "HTTP 422: unprocessable")):
        if NH in issue.label_ids:
            person_comments(store, issue, "The token is fixed.", days=0)
            person_removes(store, issue, remove=[NH])  # the person fixed the cause and removed it: the step runs again (E19)
        before = len(program_comments(issue))
        _clients, _fake = exec_setup(monkeypatch, store)
        flaky = FlakyGitHub(golden_store(), error)
        monkeypatch.setattr(run_module, "_make_clients", lambda cfg, flaky=flaky: Clients(app=FakeLinear(store), porta=FakePorta(), github=flaky))
        ctx = FakeContext()
        result = run_schedule(ctx)
        # J2: at once pixi-needs-human and a comment that says what GitHub answered, which pull request, what to do
        assert NH in issue.label_ids, error
        assert len(program_comments(issue)) == before + 1, error
        body = program_comments(issue)[-1].body
        assert status in body and "pull request mi-bolt#431" in body and "remove pixi-needs-human" in body, error
        assert result["execute"]["errors"] == [], error
        assert [i["reason"] for i in result["execute"]["issues"]] == ["E25_GITHUB_UNREADABLE"], error


@pytest.mark.no_rule("logging of the GitHub calls (no bodies)")
def test_github_calls_are_logged_without_bodies(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    gh = golden_store()
    clients, _fake = exec_setup(monkeypatch, store, gh)
    clients.github = GitHubClient(GhWireTransport(gh), config_from_module(entry.__dict__))
    ctx = FakeContext()
    run_schedule(ctx)
    calls = logs(ctx, "mi_issue_forge_github_call")
    assert {c["method"] for c in calls} == {"GET"} and {c["path_kind"] for c in calls} >= {"pull", "repo"}
    assert all(set(c) == {"method", "path_kind", "status"} for c in calls)  # the log client was wired in


# --- budgets, allowlist, errors ----------------------------------------------------------------------------


@pytest.mark.rule("E1")
def test_the_time_budget_stops_new_starts_but_not_executions_in_progress(monkeypatch) -> None:
    store = Store()
    running = todo_issue(store, "BER-1")
    program_labels(store, running, add=[IMPL])
    add_xprompt(store, running, "implement", reply=impl_reply())
    fresh = todo_issue(store, "BER-2")
    _result, ctx, _gh = go(monkeypatch, store, ROUND_BUDGET_SECONDS=0)
    assert CR in running.label_ids  # the execution in progress moved on
    assert IMPL not in fresh.label_ids  # the new start did not
    assert logs(ctx, "mi_issue_forge_budget_exhausted")[0]["stage"] == 2


@pytest.mark.rule("E1")
def test_the_comment_budget_stops_new_starts_only(monkeypatch) -> None:
    store = Store()
    for n in (1, 2, 3):
        issue = todo_issue(store, f"BER-{n}")
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply="no keyword at all")  # E15: a label and a comment each
    fresh = [todo_issue(store, f"BER-{n}") for n in (4, 5)]
    result, ctx, _gh = go(monkeypatch, store, MAX_COMMENTS_PER_ROUND=1, EXECUTION_CONCURRENCY=9)
    rows = [i["row"] for i in result["execute"]["issues"]]
    assert rows == ["E15", "E15", "E15"] and not any(IMPL in f.label_ids for f in fresh)
    assert logs(ctx, "mi_issue_forge_comment_budget_exhausted")[0]["stage"] == 2


@pytest.mark.rule("E1")
def test_a_new_start_is_held_by_the_comment_budget_not_by_the_stage_1_counter(monkeypatch) -> None:
    store = Store()
    for n in (1, 2):
        store.add_issue(f"BER-{n}", age_seconds=9000 - n)  # two Triage issues stage 1 starts: 2 comments
    todo = [todo_issue(store, f"BER-{n}") for n in (7, 8)]
    result, _ctx, _gh = go(monkeypatch, store, MAX_COMMENTS_PER_ROUND=2, MAX_RUNNING=5, EXECUTION_CONCURRENCY=5)
    assert len([i for i in result["issues"] if i["applied"]]) == 2
    assert all(IMPL in t.label_ids for t in todo)  # stage 2 has its own counter


@pytest.mark.rule("E1")
def test_stage_2_writes_do_not_consume_the_stage_1_budget(monkeypatch) -> None:
    store = Store()
    for n in range(1, 6):  # five executions in progress: five prompts in one round, far over the budget
        issue = todo_issue(store, f"BER-{n}")
        program_labels(store, issue, add=[IMPL])
        add_xprompt(store, issue, "implement", reply=impl_reply())
    triage = store.add_issue("BER-20", age_seconds=100)
    result, _ctx, _gh = go(monkeypatch, store, MAX_COMMENTS_PER_ROUND=2)
    assert len([i for i in result["execute"]["issues"] if i["applied"]]) == 5  # in progress: never held back
    assert [i["row"] for i in result["issues"] if i["applied"]] == ["1"]  # stage 1 started its issue as before
    assert LABELS.elaborating in triage.label_ids


@pytest.mark.no_rule("execute allowlist (EXECUTE_ONLY_ISSUE_IDS): a switch, not a row")
def test_the_execute_allowlist_limits_both_lists(monkeypatch) -> None:
    store = Store()
    allowed = todo_issue(store, "BER-1")
    other = todo_issue(store, "BER-2")
    busy = todo_issue(store, "BER-3")
    program_labels(store, busy, add=[IMPL])
    add_xprompt(store, busy, "implement", reply="Needs human: x")
    result, ctx, _gh = go(monkeypatch, store, EXECUTE_ONLY_ISSUE_IDS=frozenset({allowed.id}), EXECUTION_CONCURRENCY=9)
    assert IMPL in allowed.label_ids and IMPL not in other.label_ids
    assert NH not in busy.label_ids  # not on the list: not even looked at
    assert logs(ctx, "mi_issue_forge_execute_start")[0]["only_issues"] == 1


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_a_truncated_history_skips_the_issue(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    original = FakeLinear.issue_history

    async def cut(self, issue_id):
        entries, _ = await original(self, issue_id)
        return entries, True

    monkeypatch.setattr(FakeLinear, "issue_history", cut)
    result, ctx, _gh = go(monkeypatch, store)
    assert store.calls == []
    assert logs(ctx, "mi_issue_forge_snapshot_truncated")[0]["stage"] == 2
    assert result["execute"]["errors"][0]["error"] == "ExecSnapshotIncomplete"


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_unreadable_exec_prompt_files_do_not_touch_stage_1(monkeypatch) -> None:
    store = Store()
    triage = store.add_issue("BER-1")
    todo = todo_issue(store, "BER-2")

    def unreadable(data_dir):
        raise PromptFilesError("execute/fix.en.md missing")

    monkeypatch.setattr(execute, "load_exec_texts", unreadable)
    result, ctx, _gh = go(monkeypatch, store)
    assert result["execute"]["error"] == "exec_prompt_files_unreadable"
    assert LABELS.elaborating in triage.label_ids  # stage 1 ran as usual
    assert IMPL not in todo.label_ids
    assert logs(ctx, "mi_issue_forge_error")[0]["error"] == "exec_prompt_files_unreadable"


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_the_pass_never_raises(monkeypatch) -> None:
    store = Store()
    triage = store.add_issue("BER-1")

    async def boom(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(execute, "_candidates", boom)
    result, ctx, _gh = go(monkeypatch, store)
    assert result["execute"]["error"] == "RuntimeError"
    assert LABELS.elaborating in triage.label_ids and result["errors"] == []
    assert any(e == "mi_issue_forge_error" and f["stage"] == 2 for e, f in ctx.logs)


# --- stage 1 is protected -------------------------------------------------------------------------------------


STAGE1_LABEL_NAMES = [
    "pixi-awaiting-approval", "pixi-bug", "pixi-elaborating", "pixi-feature", "pixi-flow", "pixi-improvement",
    "pixi-needs-human", "pixi-plan-review", "pixi-research", "pixi-skip",
]


STAGE2_LABEL_NAMES = [
    "pixi-implementing", "pixi-code-review", "pixi-fixing", "pixi-awaiting-merge", "pixi-manual-only",
    "pixi-auto-merged", "pixi-execute", "pixi-post-review", "pixi-would-merge",
]


def stage1_world(store, with_todo: bool):
    store.add_issue("BER-1", age_seconds=500)
    if with_todo:
        todo_issue(store, "BER-2")
        busy = todo_issue(store, "BER-3")
        program_labels(store, busy, add=[IMPL])


@pytest.mark.rule("D-8")
def test_execute_disabled_makes_no_extra_call(monkeypatch) -> None:
    assert config_from_module(entry).execute_enabled is False  # the switch is pinned off by conftest.py
    baseline = Store()
    stage1_world(baseline, with_todo=False)
    install(monkeypatch, baseline)
    run_schedule(FakeContext())
    store = Store()
    stage1_world(store, with_todo=True)  # stage-2 issues exist, the stage-2 labels do not (setup step S1)
    github = FakeGitHub(golden_store())
    install(monkeypatch, store, None, github)
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert "execute" not in result
    assert store.reads == baseline.reads and store.read_args == baseline.read_args
    assert store.mutations() == baseline.mutations()
    assert "ListExecute" not in store.reads and github.calls == []
    (labels_args,) = [a for op, a in store.read_args if op == "Labels"]
    # J5: stage 1 always asks for the stage-2 names too (it removes them from Triage when the switch is off)
    assert labels_args["names"] == sorted(STAGE1_LABEL_NAMES + STAGE2_LABEL_NAMES)
    assert not [e for e, _ in ctx.logs if e.startswith("mi_issue_forge_exec") or e == "mi_issue_forge_execute_start"]


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_execute_enabled_asks_for_the_stage_2_label_names_in_the_same_query(monkeypatch) -> None:
    store = Store()
    stage1_world(store, with_todo=False)
    go(monkeypatch, store)
    (labels_args,) = [a for op, a in store.read_args if op == "Labels"]
    assert labels_args["names"] == sorted(STAGE1_LABEL_NAMES + STAGE2_LABEL_NAMES)
    assert store.reads.count("Labels") == 1  # one query for both stages


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_missing_exec_labels_do_not_halt_stage1(monkeypatch) -> None:
    store = Store()
    triage = store.add_issue("BER-1")
    todo = todo_issue(store, "BER-2")
    store.exec_labels_present = False
    install(monkeypatch, store, None, FakeGitHub(golden_store()), EXECUTE_ENABLED=True)
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert LABELS.elaborating in triage.label_ids  # stage 1 wrote as usual
    assert result["execute"]["error"] == "exec_label_mismatch"
    assert IMPL not in todo.label_ids and "ListExecute" not in store.reads
    assert any(e == "mi_issue_forge_error" and f["error"] == "exec_label_mismatch" for e, f in ctx.logs)


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_one_missing_required_exec_label_is_a_mismatch_but_would_merge_is_optional(monkeypatch) -> None:
    store = Store()
    store.hidden_labels = {"pixi-code-review"}
    todo_issue(store)
    result, _ctx, _gh = go(monkeypatch, store)
    assert result["execute"]["error"] == "exec_label_mismatch" and "pixi-code-review" in result["execute"]["detail"]
    store = Store()
    store.hidden_labels = {"pixi-would-merge"}
    todo_issue(store)
    result, _ctx, _gh = go(monkeypatch, store)
    assert "error" not in result["execute"]


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_stage1_never_writes_to_a_stage2_issue(monkeypatch) -> None:
    for execute_on in (False, True):
        store = Store()
        working = todo_issue(store, "BER-1")
        program_labels(store, working, add=[IMPL])
        add_xprompt(store, working, "implement")  # running; active session
        backlog = todo_issue(store, "BER-2", state="backlog", extra=(NH,))  # needs-human, stage 2's (pixi-execute)
        add_xprompt(store, backlog, "implement", reply="Needs human: x")
        store.exec_labels_present = True  # the labels exist in Linear; only the switch differs
        install(monkeypatch, store, None, FakeGitHub(golden_store()), EXECUTE_ENABLED=execute_on)
        ctx = FakeContext()
        result = run_schedule(ctx)
        assert result["issues"] == [{"issue": "BER-2", "row": "case13", "reason": "case13_outside_triage", "applied": False}]
        assert all(s.startswith("exec:") for s in ctx.steps)
        if not execute_on:
            assert store.calls == []


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_stage2_never_touches_triage_or_stage1_issues(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", labels_=[BUG, EXE], age_seconds=900)
    elaborating = store.add_issue("BER-2", labels_=[LABELS.elaborating, BUG], age_seconds=800)
    store.add_prompt(elaborating, "elaborate", status="active")
    leftover = store.add_issue("BER-3", state="backlog", labels_=[NH, BUG], age_seconds=700)  # a stage-1 needs-human
    waiting = store.add_issue("BER-4", state="backlog", labels_=[NH, BUG, EXE], age_seconds=600)  # D-2: waits for a person
    result, ctx, _gh = go(monkeypatch, store)
    # none of them is stage 2's to act on (BER-4 waits for a person: D-2)
    assert [(i["issue"], i["applied"]) for i in result["execute"]["issues"]] == [("BER-4", False)]
    assert not [s for s in ctx.steps if s.startswith("exec:")]
    # K1b: a needs-human outside Triage without pixi-execute is removed (by the stage-1 pass, whoever put it on);
    # with pixi-execute (D-2) it stays until a person removes it
    assert leftover.label_ids == {BUG}
    assert waiting.label_ids == {NH, BUG, EXE}
    assert elaborating.label_ids == {LABELS.elaborating, BUG}
    # J4: no extra history read for the leftover any more (the issue is cleaned once and drops out)
    history_reads = [a["id"] for op, a in store.read_args if op == "IssueHistory"]
    assert history_reads.count(leftover.id) == 1  # stage 1 reads it once, to remove the label


@pytest.mark.rule("S1-14b", "D-7")
def test_j4_stage2_reads_nothing_for_a_lone_needs_human_that_stage1_has_not_removed(monkeypatch) -> None:
    # DRY_RUN: stage 1 only logs the removal, so the label is still on when stage 2 lists the issue.
    # Stage 2 must skip it before any comment or history read (BER-980 K1b / J4). Stage 1 itself reads the
    # issue, so the reads are compared with a round where stage 2 is off: the same exact count.
    def reads_of(execute_on: bool) -> tuple[dict[str, int], Store]:
        store = Store()
        leftover = store.add_issue("BER-3", state="backlog", labels_=[NH, BUG], age_seconds=700)
        exec_setup(monkeypatch, store, None, DRY_RUN=True, EXECUTE_ENABLED=execute_on)
        run_schedule(FakeContext())
        assert store.calls == [] and leftover.label_ids == {NH, BUG}  # nothing written: the label is still on
        counts: dict[str, int] = {}
        for op, a in store.read_args:
            if a.get("id") == leftover.id:
                counts[op] = counts.get(op, 0) + 1
        return counts, store

    stage1_only, _ = reads_of(False)
    with_stage2, _store = reads_of(True)
    assert stage1_only.get("IssueHistory", 0) >= 1  # the baseline does read the issue
    # stage 2 adds exactly one IssueCore read (it must look at the labels) and no IssueComments or IssueHistory read
    assert with_stage2.pop("IssueCore") == stage1_only.pop("IssueCore") + 1
    assert with_stage2 == stage1_only


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_stage1_prompts_ignore_exec_prompts() -> None:
    from _mi_issue_forge_fakes import heads as stage1_heads
    from mi_issue_forge.logic import prompts_of

    store = Store()
    issue = todo_issue(store)
    for kind in ("implement", "pr_review", "fix"):
        add_xprompt(store, issue, kind)
    snap = issue_snapshot(store, issue)
    assert prompts_of(snap, stage1_heads(), make_cfg()) == []
    assert len(xprompts_of(store, issue)) == 3


def issue_snapshot(store, issue):
    from _mi_issue_forge_fakes import snap

    return snap(
        issue.label_ids, issue.state_type, comments=[
            Comment(c.id, c.created_at, None, c.user_id, c.body, c.session) for c in issue.comments
        ],
    )


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_step_names_are_disjoint_and_unique(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", age_seconds=500)  # stage 1 starts it
    todo_issue(store, "BER-2")  # stage 2 starts it
    todo_issue(store, "BER-3", type_label=RESEARCH)
    _result, ctx, _gh = go(monkeypatch, store)
    assert len(ctx.steps) == len(set(ctx.steps))
    stage2 = [s for s in ctx.steps if s.startswith("exec:")]
    stage1 = [s for s in ctx.steps if not s.startswith("exec:")]
    assert len(stage1) == 2 and len(stage2) == 4  # BER-1: label, prompt; BER-2: label, prompt; BER-3: label, comment
    assert all(s.split(":")[0] in ("labels", "prompt") for s in stage1)
    assert all(s.split(":")[1] in ("labels", "prompt", "comment", "merge") for s in stage2)


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_halted_stage1_blocks_stage2(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", age_seconds=500)
    todo = todo_issue(store, "BER-2")
    store.comment_author = OTHER_HUMAN_ID  # stage 1's prompt comes out under the wrong identity
    result, ctx, _gh = go(monkeypatch, store)
    assert result["execute"] == {"skipped": "round_halted"}
    assert IMPL not in todo.label_ids
    assert any(e == "mi_issue_forge_round_halted" and f.get("stage") == 2 for e, f in ctx.logs)


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_stage2_author_mismatch_halts_rest_of_round(monkeypatch) -> None:
    store = Store()
    first = todo_issue(store, "BER-1")
    second = todo_issue(store, "BER-2")
    store.comment_author = OTHER_HUMAN_ID
    result, ctx, _gh = go(monkeypatch, store)
    assert [e["error"] for e in result["execute"]["errors"]] == ["exec_prompt_author_mismatch"]
    assert IMPL in first.label_ids and IMPL not in second.label_ids
    assert result["execute"]["running"] == 1
    assert any(e == "mi_issue_forge_round_halted" for e, _ in ctx.logs)


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_the_identity_guard_ends_the_round_before_stage_2(monkeypatch) -> None:
    store = Store()
    todo_issue(store)
    store.viewer = OTHER_HUMAN_ID
    result, _ctx, github = go(monkeypatch, store)
    assert result["error"] == "identity_mismatch" and "execute" not in result
    assert store.calls == [] and github.calls == []


@pytest.mark.rule("D-8")
def test_enabled_false_stage_2_does_nothing_either(monkeypatch) -> None:
    store = Store()
    todo_issue(store)
    _clients, github = exec_setup(monkeypatch, store, ENABLED=False)
    ctx = FakeContext()
    assert run_schedule(ctx) == {"version": 1, "skipped": "disabled"}
    assert store.calls == [] and store.reads == [] and github.calls == [] and ctx.steps == [] and ctx.logs == []


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_dry_run_covers_stage_2(monkeypatch) -> None:
    store = Store()
    todo_issue(store)
    approved, _ = approved_issue(store, "BER-2")
    result, ctx, github = go(monkeypatch, store, DRY_RUN=True, AUTO_MERGE=True)
    assert store.calls == [] and ctx.steps == []  # nothing written
    would = logs(ctx, "mi_issue_forge_would_write")
    assert sorted(w["issue"] for w in would) == ["BER-1", "BER-2"]
    assert {w["row"] for w in would} == {"E1", "E7"}
    assert not any(c[0] == "merge_pull" for c in github.calls)  # not even the merge, dry run or not
    assert all(i["applied"] for i in result["execute"]["issues"])
    assert result["execute"]["running"] == 1  # the E1 would occupy a slot


@pytest.mark.no_rule("stage 2 never sets the status: a text rule of the docs, not a row")
def test_stage2_never_sets_state(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    to_awaiting_merge(monkeypatch, store, gh, issue, fixes=1)
    store.human_change(issue, remove=[AM])
    go(monkeypatch, store, gh)
    skip_issue = todo_issue(store, "BER-5")
    go(monkeypatch, store, gh)
    store.human_change(skip_issue, add=[SKIP])
    go(monkeypatch, store, gh)
    assert "SetState" not in writes(store) and "CreateRelation" not in writes(store)
    assert {op for op in writes(store)} <= {"UpdateLabels", "CreateComment", "CreatePromptComment"}


# --- guards inside one decision --------------------------------------------------------------------------------


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_a_newer_prompt_written_meanwhile_skips_the_post(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    reads = {"n": 0}

    def another_round_posted(st, args):  # an overlapping round wrote the prompt between snapshot and write
        reads["n"] += 1
        if reads["n"] == 2:
            add_xprompt(st, issue, "implement")

    store.hooks["IssueComments"] = another_round_posted
    result, ctx, _gh = go(monkeypatch, store)
    assert len(xprompts_of(store, issue)) == 1  # only the other round's prompt
    assert [f["note"] for f in logs(ctx, "mi_issue_forge_exec_issue")] == ["newer_prompt_skip"]
    assert logs(ctx, "mi_issue_forge_newer_prompt_skip")[0]["stage"] == 2


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_a_label_input_error_aborts_the_issue_without_a_prompt(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)

    def refuse(st, args):
        raise LinearInputError("labelIds not exclusive child labels")

    store.hooks["UpdateLabels"] = refuse
    result, ctx, _gh = go(monkeypatch, store)
    assert xprompts_of(store, issue) == [] and writes(store) == []
    assert logs(ctx, "mi_issue_forge_label_input_error")[0]["stage"] == 2
    assert [f["note"] for f in logs(ctx, "mi_issue_forge_exec_issue")] == ["label_input_error"]
    assert result["execute"]["running"] == 0  # nothing started


@pytest.mark.no_rule("round plumbing of stage 2 (budgets, isolation from stage 1, guards, logging)")
def test_a_prompt_that_cannot_be_assembled_writes_nothing(monkeypatch) -> None:
    store = Store()
    todo_issue(store)

    def broken(*args, **kwargs):
        raise ValueError("a placeholder is missing")

    monkeypatch.setattr(execute, "exec_prompt_body", broken)
    result, ctx, _gh = go(monkeypatch, store)
    assert store.calls == []
    assert result["execute"]["errors"][0]["error"] == "exec_prompt_assembly"
    assert result["execute"]["running"] == 0


@pytest.mark.rule("E8", "D-4")
def test_a_merge_decision_in_shadow_mode_is_refused_before_any_write(monkeypatch) -> None:
    # exec_logic never builds one; if it ever did, the PUT code is unreachable while AUTO_MERGE is False.
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    real = execute.decide_exec_in_progress

    def merging(snap, labels, xl, eprompts, cfg, now, view):
        d = real(snap, labels, xl, eprompts, cfg, now, view)
        return dataclasses.replace(d, merge=("mi-bolt", 431, GOLDEN_HEAD))

    monkeypatch.setattr(execute, "decide_exec_in_progress", merging)
    result, ctx, github = go(monkeypatch, store, gh)
    assert gh.merge_calls == [] and not any(c[0] == "merge_pull" for c in github.calls)
    assert store.calls == []
    assert result["execute"]["errors"] == [{"issue": "BER-1", "error": "merge_while_auto_merge_off"}]


@pytest.mark.rule("E1")
def test_an_unfinished_prompt_on_an_unlabelled_issue_holds_a_slot(monkeypatch) -> None:
    store = Store()
    held = todo_issue(store, "BER-1")
    add_xprompt(store, held, "implement")  # active session, no flow label (a person took the label off)
    waiting = todo_issue(store, "BER-2")
    result, _ctx, _gh = go(monkeypatch, store, EXECUTION_CONCURRENCY=1)
    assert IMPL not in waiting.label_ids and IMPL not in held.label_ids
    assert result["execute"]["running"] == 1


@pytest.mark.rule("E19", "E21", "E25", "D-27", "D-45")
def test_a_returning_issue_whose_pull_request_cannot_be_read_waits(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    program_labels(store, issue, add=[CR], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1), reply=review_reply("Needs human", [], []))
    program_labels(store, issue, add=[NH], remove=[CR])
    person_comments(store, issue, "The blocker is gone.")
    person_removes(store, issue, remove=[NH])  # a person answers: E19, which reads the pull request
    _clients, _fake = exec_setup(monkeypatch, store)
    flaky = FlakyGitHub(golden_store(), GitHubError(503, "unavailable"))
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: Clients(app=FakeLinear(store), porta=FakePorta(), github=flaky))
    result = run_schedule(FakeContext())
    assert store.calls == []
    assert [e["error"] for e in result["execute"]["errors"]] == ["gh_transient"]
    assert result["execute"]["running"] == 0


# --- BER-980, the user's decisions of 2026-10-20 (round level) -------------------------------------------------


def _flaky_clients(monkeypatch, store, error):
    """Route the round to a GitHub that fails every pull read with ``error``; returns it (it counts the reads)."""
    _clients, _fake = exec_setup(monkeypatch, store)

    class Counting(FlakyGitHub):
        reads = 0

        async def pull(self, repo, number):
            type(self).reads += 1
            return await super().pull(repo, number)

    flaky = Counting(golden_store(), error)
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: Clients(app=FakeLinear(store), porta=FakePorta(), github=flaky))
    return flaky


@pytest.mark.rule("E25", "D-10", "D-54", "E25_GITHUB_UNAVAILABLE")
def test_v12_a_transient_github_error_stops_the_step_after_two_rounds_with_one_retry(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    flaky = _flaky_clients(monkeypatch, store, GitHubError(503, "unavailable"))
    run_schedule(FakeContext())  # round 1: inside the limit, nothing is decided
    # D-54: the first read of a round is the optional one of the mention check (E26); it fails and the step goes on, and
    # the read the step really needs is the second one
    assert store.calls == [] and flaky.reads == 2
    store.advance(int(2 * entry.SCHEDULE["interval_seconds"]) + 60)  # the limit: 2 rounds of the schedule interval
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert flaky.reads == 2 + 4  # each try is the optional read and the due read; the due read is tried twice before the stop
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0].startswith("mi-issue-forge: ")
    assert "What happened:" in comment.body and "What I did:" in comment.body and "What you can do:" in comment.body
    assert "HTTP 503: unavailable" in comment.body and "mi-bolt#431" in comment.body
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E25_GITHUB_UNAVAILABLE"]
    assert result["execute"]["errors"] == []


@pytest.mark.rule("E25", "D-10", "E25_GITHUB_UNAVAILABLE")
def test_a_missing_github_client_is_reported_as_a_token_setup_problem_not_a_network_one(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    _clients, _fake = exec_setup(monkeypatch, store)
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: Clients(app=FakeLinear(store), porta=FakePorta(), github=None))
    run_schedule(FakeContext())  # round 1: inside the limit, nothing is decided
    assert store.calls == []
    store.advance(int(2 * entry.SCHEDULE["interval_seconds"]) + 60)
    result = run_schedule(FakeContext())
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E25_GITHUB_UNAVAILABLE"]
    (comment,) = program_comments(issue)
    assert "GitHub token is not set up" in comment.body and "GH_PAT_AGENT_REPOS" in comment.body
    assert "network" not in comment.body


@pytest.mark.rule("E25", "D-10")
def test_v12_one_blip_in_a_long_wait_is_forgiven_by_the_immediate_retry(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    store.advance(int(2 * entry.SCHEDULE["interval_seconds"]) + 60)
    _clients, _fake = exec_setup(monkeypatch, store)

    class OneBlip(FakeGitHub):
        failed = False

        async def pull(self, repo, number):
            if not self.failed:
                self.failed = True
                raise GitHubError(503, "unavailable")
            return await super().pull(repo, number)

    blip = OneBlip(golden_store())
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: Clients(app=FakeLinear(store), porta=FakePorta(), github=blip))
    run_schedule(FakeContext())
    assert issue.label_ids == {BUG, EXE, CR}  # the retry worked: the review started, no needs-human
    assert program_comments(issue) == []


@pytest.mark.rule("S1-1a", "E18", "D-8")
def test_j5_stage_1_removes_stage_2_labels_from_triage_when_the_switch_is_off(monkeypatch) -> None:
    for execute_on in (False, True):
        store = Store()
        triage = store.add_issue("BER-1", labels_=[BUG, IMPL, EXE], age_seconds=900)
        store.exec_labels_present = True  # the labels exist in Linear; only the switch differs
        install(monkeypatch, store, None, FakeGitHub(golden_store()), EXECUTE_ENABLED=execute_on)
        result = run_schedule(FakeContext())
        # off: stage 1 removes the flow label itself (J5); on: stage 2's E18 does (one of the two always does).
        stage1_rows = [(i["row"], i["reason"]) for i in result["issues"]]
        stage2_rows = [(i["row"], i["reason"]) for i in result.get("execute", {}).get("issues", [])]
        if execute_on:
            assert ("1", "R1_REMOVE_STAGE2_LABEL") not in stage1_rows, stage1_rows  # stage 1 stays out of it
            assert ("E18", "E18_TAKEOVER_STATE") in stage2_rows, stage2_rows
        else:
            assert ("1", "R1_REMOVE_STAGE2_LABEL") in stage1_rows, stage1_rows
            assert stage2_rows == []
        # pixi-execute is not in the exclusive group and stays: a person may put it on while the issue is in Triage.
        assert IMPL not in triage.label_ids, execute_on
        assert EXE in triage.label_ids and BUG in triage.label_ids


@pytest.mark.rule("S1-14a", "S1-14b", "D-7")
def test_k1_a_stage_1_leftover_outside_triage_is_cleaned_even_with_the_switch_off(monkeypatch) -> None:
    AWAITING_APPROVAL = LABELS.awaiting
    store = Store()
    store.exec_labels_present = True
    approved = store.add_issue("BER-1", state="unstarted", labels_=[BUG, AWAITING_APPROVAL], age_seconds=900)
    canceled = store.add_issue("BER-2", state="canceled", labels_=[BUG, AWAITING_APPROVAL], age_seconds=900)
    leftover = store.add_issue("BER-3", state="backlog", labels_=[BUG, NH], age_seconds=900)
    waiting = store.add_issue("BER-4", state="unstarted", labels_=[BUG, NH, EXE], age_seconds=900)  # D-2: a person decides
    install(monkeypatch, store, None, FakeGitHub(golden_store()), EXECUTE_ENABLED=False)
    run_schedule(FakeContext())
    assert AWAITING_APPROVAL not in approved.label_ids and AWAITING_APPROVAL not in canceled.label_ids  # K1a
    assert NH not in leftover.label_ids  # K1b
    assert NH in waiting.label_ids  # D-2 stays


@pytest.mark.rule("E15_PIXI_MOVED", "E18", "D-14")
def test_m4_pixi_moving_the_issue_to_triage_is_an_illegal_move(monkeypatch) -> None:
    store = Store()
    issue = todo_issue(store)
    go(monkeypatch, store)  # E1
    assert IMPL in issue.label_ids
    store.pixi_change(issue, to_state="triage")
    go(monkeypatch, store)
    assert NH not in issue.label_ids  # the session is still running: a working label waits for it first
    pixi_replies(store, xprompts_of(store, issue)[-1], "Stopped.")
    go(monkeypatch, store)
    assert NH in issue.label_ids and IMPL not in issue.label_ids
    (comment,) = program_comments(issue)
    assert "What happened:" in comment.body and "What you can do:" in comment.body
    assert "triage" in comment.body.lower()


@pytest.mark.rule("E19", "E21", "D-9", "D-36", "D-50")
def test_v10_a_send_back_on_an_already_merged_pull_request_implements_nothing_and_drops_pixi_execute(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    to_awaiting_merge(monkeypatch, store, gh, issue, fixes=1)
    assert AM in issue.label_ids
    person_comments(store, issue)
    person_removes(store, issue, remove=[AM])  # E21: a person sends it back ...
    raw = gh.prs[("mi-bolt", 431)]
    raw["merged"], raw["state"], raw["merged_by"] = True, "closed", {"login": "a-person"}  # ... but the PR is merged
    prompts = len(xprompts_of(store, issue))
    go(monkeypatch, store, gh)
    assert EXE not in issue.label_ids and FIX not in issue.label_ids and AM not in issue.label_ids
    assert WOULD in issue.label_ids  # D-50: the merged head is the one the last review judged, so the label was right
    assert len(xprompts_of(store, issue)) == prompts  # no new implementation, review or fix


@pytest.mark.rule("E19", "E19_ROUNDS_SEND_BACK_LEFT", "D-13", "D-27", "D-34", "D-51")
def test_m3_a_continuation_over_the_budget_stops_with_needs_human_then_the_removal_is_the_send_back(monkeypatch) -> None:
    store = Store()
    gh = golden_store()
    issue = todo_issue(store)
    go(monkeypatch, store, gh)  # E1
    answer(store, issue)
    go(monkeypatch, store, gh)  # E3
    for _ in range(2):
        answer(store, issue, verdict="Changes requested")
        go(monkeypatch, store, gh)  # E9
        answer(store, issue, gh=gh)
        go(monkeypatch, store, gh)  # E13
    answer(store, issue, verdict="Changes requested")
    go(monkeypatch, store, gh)  # E9: fix 3
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: the preview needs a login")
    go(monkeypatch, store, gh)  # E5
    assert NH in issue.label_ids
    # fix 3 stopped on a question: D-34 it used no round, so the person's answer continues fix 3 (no M3 stop), and the
    # fix goes on with the person's comment
    person_comments(store, issue, "Use the staging login.")
    person_removes(store, issue, remove=[NH])
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E19_TO_FIXING"]
    assert xprompts_of(store, issue)[-1].body.count("this is fix 3") == 1
    # fix 3 is answered and reviewed, the review finds more: now the three rounds are used (D-13, M3)
    push_commit(gh)
    answer(store, issue)
    go(monkeypatch, store, gh)  # E13: review 4 (the number goes on from the review that stopped nothing)
    answer(store, issue, verdict="Changes requested")
    go(monkeypatch, store, gh)  # E10: the rounds are used up
    assert issue.label_ids == {BUG, EXE, NH}
    stop = program_comments(issue)[-1]  # (before it: the E5 comment of the question)
    assert stop.body.startswith("mi-issue-forge: the fix rounds are used up.")
    assert FIX not in issue.label_ids
    prompts = len(xprompts_of(store, issue))
    # the person answers the comment: that is the one send-back (+2 rounds)
    person_comments(store, issue, "Skip the login, check it on the staging URL.", days=1)
    person_removes(store, issue, remove=[NH])
    result, _ctx, _gh = go(monkeypatch, store, gh)
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E19_TO_FIXING"]  # not an E2 first start
    assert FIX in issue.label_ids and len(xprompts_of(store, issue)) == prompts + 1
    latest = xprompts_of(store, issue)[-1]
    assert "Sent back by" in latest.body and "Skip the login, check it on the staging URL." in latest.body
    assert "this is fix 4" in latest.body


def _runs_flaky(monkeypatch, store, error):
    """Route the round to a GitHub whose only failing read is the Actions runs of the head commit."""
    _clients, github = exec_setup(monkeypatch, store, EXECUTE_ONLY_ISSUE_IDS=None)

    async def failing(repo, sha):
        raise error

    monkeypatch.setattr(github, "workflow_runs", failing)
    return github


@pytest.mark.rule("E25", "D-10", "D-25", "E25_GITHUB_UNAVAILABLE")
@pytest.mark.parametrize("error", [
    GitHubError(403, "Resource not accessible by personal access token"),  # no Actions: Read on the token
    GitHubNotFound("Not Found"),  # 404 is in RETRYABLE_CLIENT_ERRORS: a fine-grained token answers it for a hidden repository
])
def test_a_403_or_404_on_the_actions_runs_read_is_transient_then_e25_naming_the_runs(monkeypatch, error) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    _runs_flaky(monkeypatch, store, error)
    result = run_schedule(FakeContext())  # round 1: inside the limit, nothing is written
    assert store.calls == []
    assert [e["error"] for e in result["execute"]["errors"]] == ["gh_transient"]
    store.advance(int(2 * entry.SCHEDULE["interval_seconds"]) + 60)
    result = run_schedule(FakeContext())
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E25_GITHUB_UNAVAILABLE"]
    assert NH in issue.label_ids
    (comment,) = program_comments(issue)
    assert "the GitHub Actions runs" in comment.body and f"HTTP {error.status}" in comment.body
    assert "was not found" not in comment.body  # never the E4 "pull request not found"


def _two_pull_requests(store):
    """An implement reply opened mi-bolt#431; the later Needs-human reply names mi-bolt#432 (a draft it cannot change)."""
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())  # opened mi-bolt#431
    pixi_replies(store, add_xprompt(store, issue, "implement"), "Needs human: https://github.com/mimukodik/mi-bolt/pull/432 stays a draft")
    return issue, golden_store().happy("mi-bolt", 432)


@pytest.mark.rule("D-54", "E26", "D-31", "E5")
def test_a_needs_human_naming_another_pull_request_than_the_followed_one_still_stops_the_step(monkeypatch) -> None:
    """The mention read (D-54) asks for the pull request the issue follows (#431, the one an earlier implement reply opened);
    the Needs-human check (D-31) asks for the pull request the reply names (#432, a later one). BER-980 C2: the decision
    holds a view of each, so the two reads do not evict each other and the mention check runs on #431; the step stops with the
    E5 comment."""
    store = Store()
    issue, gh = _two_pull_requests(store)
    result, ctx, github = go(monkeypatch, store, gh)
    assert result["execute"]["errors"] == []
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E5_NEEDS_HUMAN"]
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0].startswith("mi-issue-forge: Pixi stopped")
    # #431: the pull request and its conversation once; #432: the pull request once; nothing read twice
    assert github.calls.count(("pull", "mi-bolt", 431)) == 1 and github.calls.count(("pr_conversation", "mi-bolt", 431)) == 1
    assert github.calls.count(("pull", "mi-bolt", 432)) == 1
    reads = [c for c in github.calls if c[0] != "repo"]  # the repository is read with each pull request
    assert len(reads) == len(set(reads))
    assert logs(ctx, "mi_issue_forge_exec_mentions_unchecked") == []


@pytest.mark.rule("D-54", "E26", "E26_PIXI_IN_PR", "D-31", "E5")
def test_a_mention_in_the_followed_pull_request_stops_the_step_when_the_reply_names_another(monkeypatch) -> None:
    store = Store()
    issue, gh = _two_pull_requests(store)
    url = "https://github.com/mimukodik/mi-bolt/pull/431#issuecomment-7"
    gh.conversations[("mi-bolt", 431)] = [ghc("greg", "@pixi-mimukodik please also fix the footer", "2099-01-01T00:00:00Z", url)]
    result, _ctx, _github = go(monkeypatch, store, gh)
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E26_PIXI_IN_PR"]
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert "mi-bolt#431" in comment.body and url in comment.body


@pytest.mark.rule("D-54", "E26", "D-31", "E5")
def test_an_unreadable_conversation_of_the_followed_pull_request_does_not_stop_a_reply_naming_another(monkeypatch) -> None:
    store = Store()
    issue, gh = _two_pull_requests(store)
    _clients, github = exec_setup(monkeypatch, store, gh)
    real = github.pr_conversation

    async def conversation(repo, number):
        if number == 431:
            raise GitHubError(500, "boom")
        return await real(repo, number)

    monkeypatch.setattr(github, "pr_conversation", conversation)
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert result["execute"]["errors"] == []
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E5_NEEDS_HUMAN"]
    assert issue.label_ids == {BUG, EXE, NH}
    (event,) = logs(ctx, "mi_issue_forge_exec_mentions_unchecked")
    assert (event["repo"], event["number"], event["status"]) == ("mi-bolt", 431, 500)


@pytest.mark.rule("D-61", "D-42", "E5")
def test_a_stage_2_stop_loses_its_label_without_the_elaboration_comment_when_pixi_execute_goes(monkeypatch) -> None:
    """The implement step asks a person (E5, pixi-needs-human outside Triage); the person takes pixi-execute off. Stage 1 removes
    the label (K1b), but the question is the implement step's, not the elaboration question decision 39 writes about: no comment
    that says "move it back to Triage, the elaboration starts again" on an issue that has a pull request."""
    store = Store()
    issue = todo_issue(store)
    gh = golden_store()
    go(monkeypatch, store, gh)  # E1
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: the label wording needs a decision")
    go(monkeypatch, store, gh)  # E5
    assert issue.label_ids == {BUG, EXE, NH}
    store.human_change(issue, remove=[EXE])
    store.advance(HUMAN_QUIET)
    calls_before = len(store.calls)
    go(monkeypatch, store, gh)
    assert NH not in issue.label_ids
    assert [op for op, _ in store.calls[calls_before:] if op in ("CreateComment",)] == []
    assert all("elaboration starts again" not in c.body for c in program_comments(issue))


# --- BER-985 D-64: a merge conflict goes back to Pixi, the whole loop ---------------------------------------------------


@pytest.mark.rule("D-64", "E7", "E13")
def test_story_d64_conflict_fix_review_merge(monkeypatch) -> None:
    """The D-64 example (BER-1018, mi-bolt#526 in the spec; the golden pull request here): the review approves, the pull request has a merge conflict with main. With AUTO_MERGE on the program sends a gate
    fix (try 2 of 3, fix number 1, no finding); Pixi brings the branch up to date and pushes; the review runs again as review 2;
    the gate is green and the pull request is merged."""
    store = Store()
    gh = golden_store()
    gh.allow()
    issue = todo_issue(store)  # BER-1: the branch of the golden pull request names it
    go(monkeypatch, store, gh, AUTO_MERGE=True)  # E1
    answer(store, issue)
    go(monkeypatch, store, gh, AUTO_MERGE=True)  # E3: review 1
    answer(store, issue, verdict="Approve")
    raw = gh.prs[("mi-bolt", 431)]
    raw["mergeable"], raw["mergeable_state"] = False, "dirty"
    result, _ctx, _github = go(monkeypatch, store, gh, AUTO_MERGE=True)  # E7: the gate fails on the conflict only
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E7", "E7_CONFLICT_FIX")]
    assert issue.label_ids == {BUG, EXE, FIX}
    assert gh.merge_calls == []
    fix_prompt = xprompts_of(store, issue)[-1]
    meta = xp.parse_exec_prompt("fix", fix_prompt.body)
    assert (kind_of(fix_prompt), meta.round, meta.finding_ids) == ("fix", 1, frozenset())
    assert (meta.fix_first.try_no, meta.fix_first.max_tries, meta.fix_first.code) == (2, 3, "conflict")
    # Pixi updates the branch and pushes; GitHub computes the pull request as mergeable again
    push_commit(gh)
    raw["mergeable"], raw["mergeable_state"] = True, "clean"
    answer(store, issue)
    go(monkeypatch, store, gh, AUTO_MERGE=True)  # E13: review 2 of the new head
    assert issue.label_ids == {BUG, EXE, CR}
    review = xprompts_of(store, issue)[-1]
    assert (kind_of(review), xp.parse_exec_prompt("pr_review", review.body).round) == ("pr_review", 2)
    answer(store, issue, verdict="Approve")
    result, ctx, _github = go(monkeypatch, store, gh, AUTO_MERGE=True)  # E7: the gate is green
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E7", "E7_MERGE")]
    assert issue.label_ids == {BUG, AUTO, POST}
    assert len(gh.merge_calls) == 1
    assert kinds(store, issue) == ["implement", "pr_review", "fix", "pr_review"]


# --- BER-985 D-71: the code-changes check at E1 ---------------------------------------------------------------------------

from _mi_issue_forge_github_fakes import DRIFT_HEAD, add_drift_data, edit_file, mark_changed  # noqa: E402

DRIFT_DESCRIPTION = json.loads((FIXTURES / "s2_linear_MIM-474_description.json").read_text(encoding="utf-8"))["description"]
PLANS_PAGE = "templates/plan/app/pages/PlansPage.tsx"
TOGGLE = "templates/plan/app/components/plan/read/ReadEditToggle.tsx"
READ_ROUTE = "templates/plan/app/components/plan/read/PlanReadModeRoute.tsx"


def drift_issue(store, description: str = DRIFT_DESCRIPTION):
    issue = todo_issue(store)
    issue.description = description
    return issue


def drift_prompt(store, issue) -> str:
    (prompt,) = xprompts_of(store, issue)
    return prompt.body


def drifted_data():
    """The recorded repository after a change: PlansPage.tsx grew twelve lines at the top (so its references moved),
    ReadEditToggle.tsx is unchanged but its quote stands three lines lower than the description says, and
    PlanReadModeRoute.tsx lost the quote of its reference."""
    data = add_drift_data(GhStore())
    edit_file(data, PLANS_PAGE, lambda lines: [""] * 12 + lines)
    mark_changed(data, PLANS_PAGE, READ_ROUTE)
    edit_file(data, TOGGLE, lambda lines: [""] * 3 + lines)
    edit_file(data, READ_ROUTE, lambda lines: [l.replace("inert={showRead}", "inert={hidden}") for l in lines])
    return data


@pytest.mark.rule("D-71", "E1")
def test_e1_start_gets_the_drift_paragraph(monkeypatch) -> None:
    store = Store()
    issue = drift_issue(store)
    result, ctx, github = go(monkeypatch, store, drifted_data())
    body = drift_prompt(store, issue)
    paragraph = next(p for p in body.split("\n\n") if p.startswith("Code changes since the description was read ("))
    lines = paragraph.split("\n")
    assert lines[0] == (
        f"Code changes since the description was read (Code read at 02570dca, now main at {DRIFT_HEAD[:8]}): "
        "2 of the 13 files it cites changed on main. Each quoted reference, searched for on main now:"
    )
    assert f"- `{PLANS_PAGE}:6941 @ 02570dca` — moved, now line 6953" in "\n".join(lines)  # 12 lines down
    assert f"- `{TOGGLE}:11-12 @ 02570dca` — the description's line number is wrong, correct: 15" in lines
    assert f"- `{READ_ROUTE}:674-676 @ 02570dca` — not found" in lines
    assert f"- `{PLANS_PAGE}:7064 @ 02570dca` — moved, now line 7076" in lines
    assert "- `templates/plan/app/components/plan/read/PlanStaticReadView.tsx:484-538 @ 02570dca` — not checked: no quote to search for" in lines
    assert sum(l.endswith("— same place") for l in lines) == 17 and len(lines) == 2 + 28
    assert lines[-1].startswith('Resolve every "not found" item again')
    # the paragraph stands between the request paragraph place and step 1, and the rest of the prompt is the golden's
    assert body.index(paragraph) < body.index("\n1. Before you change anything")
    assert body.replace(paragraph + "\n\n", "").encode() == golden("implement")
    assert [c[0] for c in github.calls] == ["repo", "branch_head", "compare"] + ["file_text"] * 13
    assert github.calls[1:3] == [("branch_head", "agent-native", "main"), ("compare", "agent-native", "02570dca", DRIFT_HEAD)]
    assert all(c[3] == DRIFT_HEAD for c in github.calls[3:])
    (found,) = logs(ctx, "mi_issue_forge_exec_drift")
    assert found == {
        "issue": "BER-1", "repo": "agent-native", "base": "02570dca", "head": DRIFT_HEAD, "cited": 13, "changed": 2,
        "same": 17, "moved": 7, "wrong_line": 2, "not_found": 1, "not_checked": 1,
    }
    assert logs(ctx, "mi_issue_forge_exec_drift_unchecked") == []
    assert IMPL in issue.label_ids
    assert result["execute"]["running"] == 1


@pytest.mark.rule("D-71", "E1")
def test_e1_drift_paragraph_is_read_back_and_says_it_in_hungarian(monkeypatch) -> None:
    store = Store()
    issue = drift_issue(store)
    go(monkeypatch, store, drifted_data(), LANGUAGE="hu")
    body = drift_prompt(store, issue)
    meta = xp.parse_exec_prompt("implement", body)
    assert meta.lang == "hu" and meta.code_changes is not None
    assert meta.code_changes.startswith("Kódváltozás a leírás olvasása óta (Kód olvasva: 02570dca, most: main, 70359acb): a leírás 13 hivatkozott fájljából 2 változott")
    assert f"- `{READ_ROUTE}:674-676 @ 02570dca` — nem található" in meta.code_changes.split("\n")
    assert f"- `{TOGGLE}:11-12 @ 02570dca` — a leírás sorszáma rossz, helyesen: 15" in meta.code_changes.split("\n")
    assert body.count(meta.code_changes) == 1


@pytest.mark.rule("D-71", "E1")
def test_e1_nothing_changed_and_every_reference_in_place_is_one_sentence(monkeypatch) -> None:
    store = Store()
    # the one reference with no quote after its SHA is turned into prose, so every reference can be searched
    description = DRIFT_DESCRIPTION.replace("(`:484-538` @ 02570dca — toolbar renders `<PlanShareControl`, `<ReviewMarkupToolbar`", "(toolbar renders `<PlanShareControl`, `<ReviewMarkupToolbar`")
    assert description != DRIFT_DESCRIPTION
    issue = drift_issue(store, description)
    go(monkeypatch, store, add_drift_data(GhStore()))
    meta = xp.parse_exec_prompt("implement", drift_prompt(store, issue))
    assert meta.code_changes == (
        f"Code changes since the description was read (Code read at 02570dca, now main at {DRIFT_HEAD[:8]}): "
        "none of the 13 files it cites changed, and every quoted reference is at its line."
    )


@pytest.mark.rule("D-71", "E1")
def test_e1_drift_reads_at_most_drift_max_files_files(monkeypatch) -> None:
    store = Store()
    issue = drift_issue(store)
    _result, ctx, github = go(monkeypatch, store, add_drift_data(GhStore()), DRIFT_MAX_FILES=2)
    assert [c[0] for c in github.calls] == ["repo", "branch_head", "compare", "file_text", "file_text"]
    assert [c[2] for c in github.calls[3:]] == [
        "templates/plan/shared/feature-flags.ts", "templates/plan/e2e/vitest-plan-app.ts",
    ]  # the first two cited files, in the order of their first reference
    lines = xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes.split("\n")
    assert sum(l.endswith("not checked: too many cited files") for l in lines) == 28 - 4 - 1  # the four refs of the two files and the one with no quote


@pytest.mark.rule("D-71", "E1")
@pytest.mark.parametrize(
    "error, reason",
    [
        ("compare_502", "HTTP 502"),
        ("compare_404", "the Code read at commit is not on GitHub"),
        ("commit_404", "the repository cannot be read"),
        ("contents_502", "HTTP 502"),
        ("transport", "no answer from GitHub"),
    ],
)
def test_e1_drift_failure_is_logged_and_never_stops(monkeypatch, error, reason) -> None:
    from mi_issue_forge.clients import TransportError

    data = add_drift_data(GhStore())
    if error == "compare_502":
        data.drift_errors["compare"] = (502, "bad gateway")
    elif error == "compare_404":
        data.drift_errors["compare"] = (404, {"message": "Not Found"})
    elif error == "commit_404":
        data.drift_errors["commit"] = (404, {"message": "Not Found"})
    elif error == "contents_502":
        data.drift_errors["contents"] = (502, "bad gateway")
    else:
        async def no_answer(self, repo, base, head):
            raise TransportError("timeout")

        monkeypatch.setattr(FakeGitHub, "compare", no_answer)
    store = Store()
    issue = drift_issue(store)
    result, ctx, _github = go(monkeypatch, store, data)
    assert IMPL in issue.label_ids and result["execute"]["running"] == 1  # the start went on
    meta = xp.parse_exec_prompt("implement", drift_prompt(store, issue))
    assert meta.code_changes == (
        f"The program could not compare the code since 02570dca ({reason}): "
        "resolve every reference the description cites on the current code yourself."
    )
    (unchecked,) = logs(ctx, "mi_issue_forge_exec_drift_unchecked")
    assert unchecked["issue"] == "BER-1" and unchecked["reason"] == reason
    assert logs(ctx, "mi_issue_forge_exec_drift") == [] and logs(ctx, "mi_issue_forge_error") == []
    assert [i["reason"] for i in result["execute"]["issues"]] == ["E1_START"]  # no E25 stop, no comment
    assert program_comments(issue) == []


@pytest.mark.rule("D-71", "E1")
@pytest.mark.parametrize(
    "description",
    [
        DRIFT_DESCRIPTION.replace("* Code read at: 02570dca\n", ""),  # no Code read at
        DRIFT_DESCRIPTION.replace("* Repository: mimukodik/agent-native", "* Repository: someone-else/agent-native"),
        DRIFT_DESCRIPTION.replace("* Repository: mimukodik/agent-native\n", ""),
        "* Repository: mimukodik/agent-native\n* Code read at: 02570dca\n\nNothing cited with an at sign here.",
    ],
    ids=["no-sha", "other-owner", "no-repository", "no-references"],
)
def test_e1_without_a_checkable_description_reads_nothing_and_adds_no_paragraph(monkeypatch, description) -> None:
    store = Store()
    issue = drift_issue(store, description)
    _result, ctx, github = go(monkeypatch, store, add_drift_data(GhStore()))
    assert github.calls == []
    assert xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes is None
    assert drift_prompt(store, issue).encode() == golden("implement")
    assert logs(ctx, "mi_issue_forge_exec_drift") == [] and logs(ctx, "mi_issue_forge_exec_drift_unchecked") == []


@pytest.mark.rule("D-71", "E1")
def test_the_drift_check_only_runs_for_the_e1_start(monkeypatch) -> None:
    """A second round on the same issue (the prompt is posted, Pixi is working) reads nothing from GitHub again."""
    store = Store()
    issue = drift_issue(store)
    data = drifted_data()
    _result, _ctx, github = go(monkeypatch, store, data)
    first = list(github.calls)
    assert first and len(xprompts_of(store, issue)) == 1
    store.advance(60)
    _result, _ctx, github = go(monkeypatch, store, data)
    assert github.calls == [] and len(xprompts_of(store, issue)) == 1


@pytest.mark.rule("D-71", "E1", "E19")
def test_a_continuation_after_a_stop_keeps_the_list_and_reads_nothing_again(monkeypatch) -> None:
    """E1 reads and writes the list; the E19 that continues the same step copies it from the posted prompt (Pixi's answer
    may rest on it) and asks GitHub nothing: only the E1 start runs the check."""
    store = Store()
    issue = drift_issue(store)
    data = drifted_data()
    _result, _ctx, first_read = go(monkeypatch, store, data)  # E1
    assert first_read.calls
    pixi_replies(store, xprompts_of(store, issue)[-1], "Needs human: I need the staging login to check the form.")
    go(monkeypatch, store, data)  # E5
    person_comments(store, issue, "The staging login is qa@mimukodik.hu.")
    person_removes(store, issue, remove=[NH])
    result, ctx, github = go(monkeypatch, store, data)
    assert [i["row"] for i in result["execute"]["issues"]] == ["E19"]
    first, second = (xp.parse_exec_prompt("implement", p.body) for p in xprompts_of(store, issue))
    assert first.code_changes is not None and second.code_changes == first.code_changes
    assert second.has_request and github.calls == []
    assert logs(ctx, "mi_issue_forge_exec_drift") == [] and logs(ctx, "mi_issue_forge_exec_drift_unchecked") == []


@pytest.mark.rule("D-71", "E1")
def test_e1_drift_reads_an_escaped_description_as_the_person_wrote_it(monkeypatch) -> None:
    """A Markdown store may backslash-escape punctuation (``_``, ``*``, ``-``, ``.``); the references are read unescaped."""
    from test_mi_issue_forge_exec_prompts import escape_markdown

    store = Store()
    plain = drift_issue(store)
    go(monkeypatch, store, drifted_data())
    expected = xp.parse_exec_prompt("implement", drift_prompt(store, plain)).code_changes
    store = Store()
    escaped = drift_issue(store, escape_markdown(DRIFT_DESCRIPTION))
    assert "\\_" in escaped.description and "\\*" in escaped.description
    go(monkeypatch, store, drifted_data())
    assert xp.parse_exec_prompt("implement", drift_prompt(store, escaped)).code_changes == expected


@pytest.mark.rule("D-71", "E1")
def test_e1_drift_a_file_gone_or_renamed_on_main(monkeypatch) -> None:
    data = add_drift_data(GhStore())
    raw = data.compares[("agent-native", "02570dcad9f7e2d5a474b430caaa03c602a0fbb6", DRIFT_HEAD)]
    raw["files"] += [
        {"sha": "0" * 40, "filename": "templates/plan/e2e/hosted-plan-fixture.ts", "status": "removed"},
        {"sha": "0" * 40, "filename": "app/renamed/ReadEditToggle.tsx", "status": "renamed", "previous_filename": TOGGLE},
    ]
    old = data.contents.pop(("agent-native", DRIFT_HEAD, TOGGLE))
    data.contents[("agent-native", DRIFT_HEAD, "app/renamed/ReadEditToggle.tsx")] = old
    edit_file(data, "app/renamed/ReadEditToggle.tsx", lambda lines: [""] * 2 + lines)
    store = Store()
    issue = drift_issue(store)
    _result, ctx, github = go(monkeypatch, store, data)
    lines = xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes.split("\n")
    assert "2 of the 13 files it cites changed on main" in lines[0]
    assert "- `templates/plan/e2e/hosted-plan-fixture.ts:13-21 @ 02570dca` — not found: the file is gone on main" in lines
    assert f"- `{TOGGLE}:11-12 @ 02570dca` — moved to app/renamed/ReadEditToggle.tsx, line 14" in lines
    reads = [c[2] for c in github.calls if c[0] == "file_text"]
    assert "templates/plan/e2e/hosted-plan-fixture.ts" not in reads  # a removed file is not asked for
    assert "app/renamed/ReadEditToggle.tsx" in reads and TOGGLE not in reads  # a renamed one is read where it is now
    (found,) = logs(ctx, "mi_issue_forge_exec_drift")
    assert found["not_found"] == 1 and found["moved"] == 2  # the rename: both references of the file


@pytest.mark.rule("D-91", "D-71", "E1")
def test_drift_never_reads_an_unsafe_cited_path(monkeypatch) -> None:
    store = Store()
    description = DRIFT_DESCRIPTION + "\n- `../../etc/passwd:1 @ 02570dca` `root`\n- `a/./b.ts:3 @ 02570dca` `x`\n"
    issue = drift_issue(store, description)
    _result, ctx, github = go(monkeypatch, store, add_drift_data(GhStore()))
    reads = [c for c in github.calls if c[0] == "file_text"]
    assert reads and not any(".." in c[2] or "/./" in c[2] for c in reads)
    lines = xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes.split("\n")
    assert "- `../../etc/passwd:1 @ 02570dca` — not checked: the path is not a plain path inside the repository" in lines
    assert "- `a/./b.ts:3 @ 02570dca` — not checked: the path is not a plain path inside the repository" in lines
    assert "of the 13 files it cites" in lines[0]  # the unsafe paths are no cited files
    assert logs(ctx, "mi_issue_forge_exec_drift_unchecked") == []


@pytest.mark.rule("D-91", "D-71", "E1")
def test_drift_never_reads_an_unsafe_renamed_path(monkeypatch) -> None:
    data = add_drift_data(GhStore())
    raw = data.compares[("agent-native", "02570dcad9f7e2d5a474b430caaa03c602a0fbb6", DRIFT_HEAD)]
    raw["files"].append({"sha": "0" * 40, "filename": "../moved.ts", "status": "renamed", "previous_filename": TOGGLE})
    store = Store()
    issue = drift_issue(store)
    _result, ctx, github = go(monkeypatch, store, data)
    reads = [c[2] for c in github.calls if c[0] == "file_text"]
    assert reads and TOGGLE not in reads and "../moved.ts" not in reads
    lines = xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes.split("\n")
    assert f"- `{TOGGLE}:11-12 @ 02570dca` — not checked: the path is not a plain path inside the repository" in lines
    assert logs(ctx, "mi_issue_forge_exec_drift_unchecked") == []  # no failure sentence: one item is not checked


@pytest.mark.rule("D-91", "D-71", "E1")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("name", ["..", ".", "a/b", "x%2Fy", "mi-bolt%0A"])
def test_a_bad_repository_line_builds_no_url(monkeypatch, name, lang) -> None:
    store = Store()
    description = DRIFT_DESCRIPTION.replace("* Repository: mimukodik/agent-native", f"* Repository: mimukodik/{name}")
    assert description != DRIFT_DESCRIPTION
    issue = drift_issue(store, description)
    result, ctx, github = go(monkeypatch, store, add_drift_data(GhStore()), LANGUAGE=lang)
    assert github.calls == []  # not even the repository read
    sentence = xp.parse_exec_prompt("implement", drift_prompt(store, issue)).code_changes
    reason = {"en": "the Repository line does not name a repository", "hu": "a Repó sor nem repónevet ad meg"}[lang]
    start = {"en": "The program could not compare the code since 02570dca (", "hu": "A program nem tudta összevetni a kódot a(z) 02570dca óta ("}[lang]
    assert sentence.startswith(start + reason + ")")
    (unchecked,) = logs(ctx, "mi_issue_forge_exec_drift_unchecked")
    assert unchecked["step"] == "repo_name"
    assert IMPL in issue.label_ids and [i["reason"] for i in result["execute"]["issues"]] == ["E1_START"]  # the start went on


# --- BER-985 D-90: the behind-base measure in a round ---------------------------------------------------------------------------


def shadow_round_with(monkeypatch, store, gh, wire: bool):
    """The shadow round of the approved issue BER-1, over the fake client or over the real client on the wire fake."""
    clients, github = exec_setup(monkeypatch, store, gh)
    transport = None
    if wire:
        transport = GhWireTransport(gh)
        clients.github = GitHubClient(transport, config_from_module(entry.__dict__))
    ctx = FakeContext()
    return run_schedule(ctx), ctx, github, transport


@pytest.mark.rule("D-90", "E8")
@pytest.mark.parametrize("wire", [False, True], ids=["fake_client", "wire"])
def test_shadow_round_says_how_far_behind_the_pull_request_is(monkeypatch, wire) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 3
    _result, ctx, github, transport = shadow_round_with(monkeypatch, store, gh, wire)
    (comment,) = program_comments(issue)
    assert "Would update the branch first: behind main by 3 commits; then merge after CI passes on the updated head (shadow mode: no update is made)." in comment.body.split("\n")
    assert logs(ctx, "mi_issue_forge_would_merge")[0]["behind_by"] == 3
    if wire:
        urls = [r["url"] for r in transport.requests if "/compare/" in r["url"]]
        assert urls == [f"https://api.github.com/repos/mimukodik/mi-bolt/compare/main...{GOLDEN_HEAD}?per_page=1"]
    else:
        assert [c for c in github.calls if c[0] == "compare_behind"] == [("compare_behind", "mi-bolt", "main", GOLDEN_HEAD)]


@pytest.mark.rule("D-90", "E8")
@pytest.mark.parametrize("wire", [False, True], ids=["fake_client", "wire"])
def test_behind_read_failure_is_unknown_and_never_fails(monkeypatch, wire) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.compare_fail.add(("mi-bolt", GOLDEN_HEAD))
    result, ctx, _github, _transport = shadow_round_with(monkeypatch, store, gh, wire)
    assert result["execute"]["errors"] == [] and "error" not in result["execute"]
    # the verdict is the one it would have been: a "yes", the label, one comment, no read-failure comment (E25)
    assert issue.label_ids == {BUG, EXE, AM, WOULD}
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0] == "mi-issue-forge: would have merged: yes"
    assert "Behind main: unknown (the comparison could not be read; it does not change the verdict)" in comment.body.split("\n")
    (line,) = logs(ctx, "mi_issue_forge_would_merge")
    assert line["would"] is True and line["behind_by"] is None
    (unread,) = logs(ctx, "mi_issue_forge_exec_behind_unread")
    assert (unread["repo"], unread["number"], unread["status"]) == ("mi-bolt", 431, 503)
    assert not logs(ctx, "mi_issue_forge_exec_would_merge_unchecked") and not logs(ctx, "mi_issue_forge_exec_mentions_unchecked")


@pytest.mark.rule("D-90", "E8")
def test_shadow_round_reads_compare_once_and_not_while_ci_runs(monkeypatch) -> None:
    store = Store()
    approved_issue(store)
    _result, _ctx, github, _t = shadow_round_with(monkeypatch, store, golden_store(), False)
    assert [c[0] for c in github.calls].count("compare_behind") == 1
    # CI still running: the round waits and the compare read is not made
    store = Store()
    approved_issue(store)
    gh = golden_store()
    gh.set_runs("mi-bolt", GOLDEN_HEAD, "s2_derived_runs_in_progress.json")
    _result, _ctx, github, _t = shadow_round_with(monkeypatch, store, gh, False)
    assert "compare_behind" not in [c[0] for c in github.calls]
    assert store.calls == []


@pytest.mark.rule("D-90", "E8")
def test_behind_is_measured_against_the_pull_requests_own_base_branch(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.prs[("mi-bolt", 431)]["base"]["ref"] = "develop"
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 5
    _result, _ctx, github, _t = shadow_round_with(monkeypatch, store, gh, False)
    assert [c for c in github.calls if c[0] == "compare_behind"] == [("compare_behind", "mi-bolt", "develop", GOLDEN_HEAD)]
    (comment,) = program_comments(issue)
    assert "Behind develop: 5 commits (measured only; it does not change the verdict)" in comment.body.split("\n")


@pytest.mark.rule("D-90", "E8")
def test_behind_is_measured_on_a_no_verdict_too(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.prs[("mi-bolt", 431)]["body"] = "Fix.\n\n## Rollout\nSwitch the flag after the deploy."
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    _result, ctx, github, _t = shadow_round_with(monkeypatch, store, gh, False)
    (comment,) = program_comments(issue)
    assert comment.body.splitlines()[0] == "mi-issue-forge: would have merged: no"
    assert "Behind main: 2 commits (measured only; it does not change the verdict)" in comment.body.split("\n")
    (line,) = logs(ctx, "mi_issue_forge_would_merge")
    assert line["would"] is False and line["behind_by"] == 2
    assert [c[0] for c in github.calls].count("compare_behind") == 1


# --- BER-985 D-90: the program's own merge queue, in rounds ---------------------------------------------------------------------

from _mi_issue_forge_github_fakes import UPDATE_BASE_TIP, simulate_update  # noqa: E402

API = "https://api.github.com/repos/mimukodik/mi-bolt"


def wire_round(monkeypatch, store, gh, **overrides):
    """Switch stage 2 on with the real client over the wire fake. Returns (run, wire): ``run()`` is one schedule round."""
    clients, _fake = exec_setup(monkeypatch, store, gh, **overrides)
    wire = GhWireTransport(gh)
    clients.github = GitHubClient(wire, config_from_module(entry.__dict__))
    contexts: list = []

    def run():
        ctx = JsonCtx()  # a step result must be JSON-compatible
        contexts.append(ctx)
        return run_schedule(ctx), ctx

    return run, wire


def requests_after(wire, start: int) -> list[tuple[str, str]]:
    return [(r["method"], r["url"]) for r in wire.requests[start:]]


@pytest.mark.rule("D-90", "E7", "E7_E8_WAIT")
def test_real_round_updates_then_merges(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    gh.allow_update = True
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    # round 1: behind 2: one PUT update-branch from the reviewed head, one comment, no merge, the labels stay
    result, ctx = run()
    assert gh.update_calls == [("mi-bolt", 431, GOLDEN_HEAD)] and gh.merge_calls == []
    assert [(r["method"], r["url"].removeprefix(API), r["json"]) for r in wire.requests if r["method"] == "PUT"] == [
        ("PUT", "/pulls/431/update-branch", {"expected_head_sha": GOLDEN_HEAD})
    ]
    assert [(i["row"], i["reason"], i["applied"]) for i in result["execute"]["issues"]] == [("E7", "E7_UPDATE_BRANCH", True)]
    assert issue.label_ids == {BUG, EXE, CR}
    (mark,) = program_comments(issue)
    assert mark.body.startswith("mi-issue-forge: the pull request was behind main, so I updated its branch (update 1 of 3).")
    assert f"(update-branch, from commit `{GOLDEN_HEAD}`)" in mark.body and "2 commits behind main" in mark.body
    assert [s.split(":")[1] for s in ctx.steps if s.startswith("exec:")] == ["update", "comment"]  # no label step
    assert logs(ctx, "mi_issue_forge_exec_branch_update") == [
        {"issue": "BER-1", "repo": "mi-bolt", "pr": 431, "from_sha": GOLDEN_HEAD, "base": "main", "behind_by": 2, "update_no": 1}
    ]
    # GitHub does the update: a merge commit, CI running on it
    new = simulate_update(gh, "mi-bolt", 431)
    gh.set_runs("mi-bolt", new, "s2_derived_runs_in_progress.json")
    store.advance(300)
    calls_before, writes_before, mark_count = len(wire.requests), len(store.calls), len(program_comments(issue))
    # round 2: the five reads that vouch for the head, in order, then the wait for CI; nothing is written
    result, ctx = run()
    reads = [(m, u.removeprefix(API)) for m, u in requests_after(wire, calls_before) if "/git/commits/" in u or "/compare/" in u]
    assert reads == [
        ("GET", f"/git/commits/{new}"),
        ("GET", f"/compare/{UPDATE_BASE_TIP}...main?per_page=1"),
        ("GET", f"/compare/{GOLDEN_HEAD}...{new}"),
        ("GET", f"/compare/{GOLDEN_HEAD}...{UPDATE_BASE_TIP}"),
        ("GET", f"/compare/{UPDATE_BASE_TIP}...{GOLDEN_HEAD}"),
    ]
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("wait", "E7_WAIT_CI")]
    assert len(store.calls) == writes_before and len(program_comments(issue)) == mark_count
    (vouch,) = logs(ctx, "mi_issue_forge_exec_vouch")
    assert vouch["ok"] is True and vouch["why"] == "ok" and vouch["base_parent"] == UPDATE_BASE_TIP
    assert (vouch["added"], vouch["gained"], vouch["own"]) == (2, 2, 1)
    # round 3: CI is green on the new head and it is not behind: merge with the vouched head's sha
    gh.set_runs("mi-bolt", new, "s2_gh_runs_mibolt424.json")
    store.advance(300)
    result, ctx = run()
    assert gh.merge_calls == [("mi-bolt", 431, new, "merge")] and len(gh.update_calls) == 1
    assert issue.label_ids == {BUG, AUTO, POST}
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E7", "E7_MERGE")]
    assert "head ddddddd is the reviewed 3f9c2a7 with main merged in at bbbbbbb" in program_comments(issue)[-1].body
    assert result["execute"]["errors"] == []


@pytest.mark.rule("D-90", "E8")
def test_shadow_round_never_calls_update_branch(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 5
    run, wire = wire_round(monkeypatch, store, gh)  # allow_update is False: a call would raise
    result, ctx = run()
    assert "PUT" not in wire.methods and gh.update_calls == []
    (comment,) = program_comments(issue)
    assert "Would update the branch first: behind main by 5 commits;" in comment.body
    assert not logs(ctx, "mi_issue_forge_exec_vouch") and result["execute"]["errors"] == []
    assert issue.label_ids == {BUG, EXE, AM, WOULD}


def approved_for(store, ident: str, repo: str, number: int):
    """An approved issue (review of ``GOLDEN_HEAD``) that follows pull request ``repo#number``."""
    url = f"https://github.com/mimukodik/{repo}/pull/{number}"
    issue = todo_issue(store, ident)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply(pr=url))
    program_labels(store, issue, add=[CR], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1, head_sha=GOLDEN_HEAD, pr_url=url), reply=sim_approve())
    return issue


def two_pull_requests(repo2: str) -> GhStore:
    """Mi-bolt#431 and ``repo2``#432, both open, green and not behind."""
    gh = golden_store()
    other = golden_store(repo2, 432)
    gh.prs[(repo2, 432)] = other.prs[(repo2, 432)]
    gh.files[(repo2, 432)] = other.files[(repo2, 432)]
    gh.runs[(repo2, GOLDEN_HEAD)] = other.runs[(repo2, GOLDEN_HEAD)]
    gh.repos[repo2] = other.repos[repo2]
    gh.allow()
    return gh


@pytest.mark.rule("D-90", "E7")
def test_one_merge_per_repository_per_round(monkeypatch) -> None:
    """The owner: "Repónként körönként legfeljebb egy merge mehet". The second pull request of a repository waits for the
    next round (which reads its lag against the base as it is then); another repository merges in the same round."""
    store = Store()
    first = approved_for(store, "BER-1", "mi-bolt", 431)
    second = approved_for(store, "BER-2", "mi-bolt", 432)
    gh = two_pull_requests("mi-bolt")
    result, ctx, github = go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert [c[:3] for c in github.calls if c[0] == "merge_pull"] == [("merge_pull", "mi-bolt", 431)]
    assert gh.merge_calls == [("mi-bolt", 431, GOLDEN_HEAD, "merge")]
    assert first.label_ids == {BUG, AUTO, POST} and second.label_ids == {BUG, EXE, CR}  # the second is untouched
    assert program_comments(second) == [] and logs(ctx, "mi_issue_forge_exec_merge_next_round") == [
        {"issue": "BER-2", "repo": "mi-bolt", "pr": 432}
    ]
    assert [(i["issue"], i["reason"], i["applied"]) for i in result["execute"]["issues"]] == [
        ("BER-1", "E7_MERGE", True), ("BER-2", "E7_MERGE", False),
    ]
    # the next round: the guard is gone (a new round), and the pull request merges
    store.advance(300)
    result, ctx, github = go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert gh.merge_calls[-1] == ("mi-bolt", 432, GOLDEN_HEAD, "merge") and second.label_ids == {BUG, AUTO, POST}
    # two repositories: two merges in one round
    store = Store()
    approved_for(store, "BER-1", "mi-bolt", 431)
    approved_for(store, "BER-2", "mi-lab", 432)
    gh = two_pull_requests("mi-lab")
    go(monkeypatch, store, gh, AUTO_MERGE=True)
    assert sorted(c[:2] for c in gh.merge_calls) == [("mi-bolt", 431), ("mi-lab", 432)]


@pytest.mark.rule("D-90", "E7", "E25")
def test_update_branch_refused_by_the_proxy_stops_with_the_right_named(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow_update = True
    gh.update_response = (403, {"message": "Resource not accessible by personal access token"})
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    result, ctx = run()
    assert gh.update_calls == [("mi-bolt", 431, GOLDEN_HEAD)] and gh.merge_calls == []
    assert issue.label_ids == {BUG, EXE, NH}
    (comment,) = program_comments(issue)
    assert comment.body.startswith("mi-issue-forge: GitHub refused to update the branch of this pull request, so I stopped.")
    assert "(PUT /repos/mimukodik/mi-bolt/pulls/431/update-branch), it answered HTTP 403: Resource not accessible by personal access token." in comment.body
    assert "Pull requests: Read and write for mi-bolt" in comment.body and "GH_PAT_AGENT_REPOS" in comment.body
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E25", "E25_GITHUB_UPDATE_REFUSED")]
    assert writes(store) == ["UpdateLabels", "CreateComment"]
    # a 404 is the same stop
    store = Store()
    issue, _ = approved_issue(store)
    gh.update_response = (404, {"message": "Not Found"})
    gh.update_calls.clear()
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    run()
    assert issue.label_ids == {BUG, EXE, NH} and "HTTP 404: Not Found" in program_comments(issue)[0].body


@pytest.mark.rule("D-90", "E7")
def test_update_branch_422_writes_nothing_and_tries_next_round(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store, ended=None)
    gh = golden_store()
    gh.allow_update = True
    gh.update_response = (422, {"message": "Validation Failed"})
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    clients, _fake = exec_setup(monkeypatch, store, gh, AUTO_MERGE=True)
    clients.github = GitHubClient(GhWireTransport(gh), config_from_module(entry.__dict__))
    ctx = FakeContext()
    result = run_schedule(ctx)
    # the review ended just now in this setup, so the clock has not run out: no comment, no labels
    assert len(gh.update_calls) == 1 and program_comments(issue) == [] and issue.label_ids == {BUG, EXE, CR}
    assert writes(store) == []
    assert [(i["row"], i["reason"], i["applied"]) for i in result["execute"]["issues"]] == [("E7", "E7_UPDATE_RETRY", False)]
    assert [e for e, f in ctx.logs if e == "mi_issue_forge_exec_branch_update_not_accepted"] and not logs(ctx, "mi_issue_forge_exec_branch_update")
    store.advance(60)
    run_schedule(FakeContext())
    assert len(gh.update_calls) == 2  # tried again
    # after the clock ran out the same answer is an E8 that says it
    store.advance(3700)
    run_schedule(FakeContext())
    assert issue.label_ids == {BUG, EXE, AM}
    assert "update-branch answered 422: Validation Failed" in program_comments(issue)[0].body


@pytest.mark.rule("D-90", "E7", "E25", "D-10")
def test_real_behind_read_failure_is_a_github_read_error(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    gh.allow_update = True
    gh.compare_fail.add(("mi-bolt", GOLDEN_HEAD))
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    result, ctx = run()
    assert gh.merge_calls == [] and gh.update_calls == [] and "PUT" not in wire.methods
    assert logs(ctx, "mi_issue_forge_exec_github_transient") and not logs(ctx, "mi_issue_forge_exec_behind_unread")
    assert issue.label_ids == {BUG, EXE, CR} and program_comments(issue) == []  # the E25 grace: no stop yet


@pytest.mark.rule("D-90", "E7", "E25", "D-10")
@pytest.mark.parametrize("failing", ["commit_parents", "on_branch", "compare"])
def test_a_vouch_read_failure_never_merges_or_reviews(monkeypatch, failing) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    gh.allow_update = True
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    run()  # the update
    simulate_update(gh, "mi-bolt", 431)
    gh.vouch_fail.add(failing)
    store.advance(300)
    count = len(program_comments(issue))
    xprompts_before = len(xprompts_of(store, issue))
    result, ctx = run()
    assert gh.merge_calls == [] and len(gh.update_calls) == 1
    assert len(xprompts_of(store, issue)) == xprompts_before and len(program_comments(issue)) == count  # no review prompt
    assert logs(ctx, "mi_issue_forge_exec_github_transient") and not logs(ctx, "mi_issue_forge_exec_vouch")


@pytest.mark.rule("D-90", "E7")
def test_dry_run_never_updates(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2  # allow_update is False: a call would raise
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True, DRY_RUN=True)
    result, ctx = run()
    assert "PUT" not in wire.methods and store.calls == []
    (would,) = logs(ctx, "mi_issue_forge_would_write")
    assert (would["reason"], would["update"], would["merge"]) == ("E7_UPDATE_BRANCH", True, False)
    assert logs(ctx, "mi_issue_forge_exec_branch_update")  # the line of the update decision is logged in a dry run too


@pytest.mark.rule("D-90", "E7")
def test_a_head_the_program_cannot_vouch_for_gets_a_new_review_in_a_round(monkeypatch) -> None:
    store = Store()
    issue, _ = approved_issue(store)
    gh = golden_store()
    gh.allow()
    gh.allow_update = True
    gh.behind[("mi-bolt", GOLDEN_HEAD)] = 2
    run, wire = wire_round(monkeypatch, store, gh, AUTO_MERGE=True)
    run()  # the update
    new = simulate_update(gh, "mi-bolt", 431, extra_file="src/not-from-the-base.py")  # an evil merge commit
    gh.set_runs("mi-bolt", new, "s2_gh_runs_mibolt424.json")
    store.advance(300)
    result, ctx = run()
    assert gh.merge_calls == [] and len(gh.update_calls) == 1
    assert [(i["row"], i["reason"]) for i in result["execute"]["issues"]] == [("E7", "E7_UPDATE_REVIEW")]
    review = xprompts_of(store, issue)[-1]
    meta = xp.parse_exec_prompt("pr_review", review.body)
    assert (kind_of(review), meta.round, meta.head_sha) == ("pr_review", 2, new)
    assert issue.label_ids == {BUG, EXE, CR}
    last = program_comments(issue)[-1].body
    assert last.startswith("mi-issue-forge: after the branch update I cannot vouch for the new head, so the review runs again.")
    assert "it changes `src/not-from-the-base.py` differently from what main gained" in last
    (vouch,) = logs(ctx, "mi_issue_forge_exec_vouch")
    assert (vouch["ok"], vouch["why"]) == (False, "extra_change")


@pytest.mark.rule("D-70", "E3")
def test_the_method_stop_of_the_round_names_the_prompts_repository_of_the_configured_owner() -> None:
    """BER-985 task #124: ``execute._review_needs_method`` hands the owner of GITHUB_OWNER to the stop comment."""
    from types import SimpleNamespace

    from _mi_issue_forge_exec_fakes import XL

    from mi_issue_forge.exec_logic import ExecDecision

    ex = SimpleNamespace(review_method=None, xl=XL, cfg=make_cfg(github_owner="example-org"))
    d = ExecDecision(row="E3", reason="E3_REVIEW", prompt=("pr_review", ctx_for("pr_review")))
    stop = execute._review_needs_method(ex, d, None)
    assert stop.reason == "REVIEW_METHOD_UNREADABLE" and stop.comment is not None
    text = xp.exec_program_text(stop.comment[0], "en", **stop.comment[1])
    assert "example-org/mi-issue-forge-prompts" in text and "mimukodik" not in text
