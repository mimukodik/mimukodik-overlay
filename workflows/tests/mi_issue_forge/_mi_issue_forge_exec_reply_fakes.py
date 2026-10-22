"""Builders of the reply and decision tests of mi-issue-forge stage 2 (BER-980): a step in progress, its reply, the merge gate.

The leading underscore keeps this module out of host discovery and out of pytest collection. It belongs to the S5a slice
(``exec_logic``): new builders of the reply tests (the automatic send-back, the formatted problems, the merge gate's new
conditions) go here, not into ``_mi_issue_forge_exec_fakes``, which is frozen after the E19 redesign base (S0).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

import pytest
from _mi_issue_forge_exec_fakes import (
    AM,
    CFG,
    CHANGES,
    CR,
    FIX,
    IMPL,
    NH,
    NOW,
    XL,
    ctx_for,
    eprompts,
    f,
    finding,
    fix_reply,
    human,
    impl_step,
    issue,
    needs_human_reply,
    prog,
    review_reply,
    review_step,
    rounds_steps,
    story,
    xsession,
    xsnap,
)
from _mi_issue_forge_fakes import LABELS, OTHER_HUMAN_ID, PROGRAM_ID, at, comment
from _mi_issue_forge_github_fakes import GhStore

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp
from mi_issue_forge.exec_logic import GhView, NeedGitHub


def approve_issue(n_fix=0, **kw):
    return issue(*rounds_steps(n_fix, final="approve"), **kw)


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
        return issue(impl_step(needs_human_reply("blocked")), gate=NH, **kw)
    raise AssertionError(label)


# --- the optional read of the pull request's conversation (D-54) -----------------------------------------


def answer_mentions(call: Callable[[GhView | None], Any], gh: GhView | None = None) -> Any:
    """Call ``call(gh)`` the way the round does for the ask of the conversation (``NeedGitHub(mentions=True,
    optional=True)``, the first thing a working label with a known pull request asks): when it comes, answer that
    optional read as one that failed (``GhView.unreadable``), so the step goes on as if nobody had mentioned Pixi, and
    any later ask of the pull request for real raises as it did before D-54. The view ``gh`` a test passes answers the ask
    itself when it is the right pull request. As ``execute._decide_with_github`` does (BER-980 C2), the view the test passed
    stays among the ``others`` of the unreadable one, so a decision that names another pull request still finds it."""
    try:
        return call(gh)
    except NeedGitHub as need:
        if not (need.mentions and need.optional):
            raise
        held = () if gh is None else (gh, *gh.others)
        return call(GhView(need.repo, need.number, None, unreadable=True, others=held))


def with_try(prompts, n: int, code: str = "draft_base", index: int = -1):
    """The prompts with the closing "Fix this first" paragraph of try ``n`` read back on one of them (the newest by default):
    what ``parse_exec_prompt`` gives (``PromptMeta.fix_first``) for a prompt the program posted as a send-back."""
    out = list(prompts)
    p = out[index]
    out[index] = dataclasses.replace(
        p, meta=dataclasses.replace(p.meta, fix_first=xp.FixFirst(n, CFG.max_tries_per_step, code, "x"))
    )
    return out


def decide(s, cfg=CFG, gh=None, now=NOW, xl=XL, stamp=None, tries=None, code="draft_base", stopped=None):
    """The decision of ``decide_exec_in_progress`` on the issue ``s`` (the one of ``_mi_issue_forge_exec_fakes``), with the
    ask of the conversation answered (``answer_mentions``). ``tries`` makes the newest prompt the try ``tries`` of its step
    (``with_try``, failure ``code``); ``stopped`` gives it a stop line."""
    prompts = eprompts(s, cfg, stamp)
    if tries is not None:
        prompts = with_try(prompts, tries, code)
    if stopped is not None:
        p = prompts[-1]
        prompts[-1] = dataclasses.replace(p, meta=dataclasses.replace(p.meta, stopped=stopped))
    return answer_mentions(lambda view: xl_mod.decide_exec_in_progress(s, LABELS, xl, prompts, cfg, now, view), gh)


def needs_pr(s, cfg=CFG, gh=None, now=NOW, xl=XL, **kw) -> NeedGitHub:
    """The ``NeedGitHub`` for the pull request itself that a decision raises, after the ask of the conversation."""
    with pytest.raises(NeedGitHub) as info:
        decide(s, cfg, gh, now, xl, **kw)
    return info.value


def view_of(s, cfg=CFG, now=NOW, tries=None, code="draft_base"):
    """The ``ExecView`` of the issue, with the newest prompt a given try (``with_try``)."""
    prompts = eprompts(s, cfg)
    if tries is not None:
        prompts = with_try(prompts, tries, code)
    return xl_mod.ExecView.build(s, LABELS, XL, prompts, cfg, now)


# --- facts a reader of the replies gives (S1), set by hand ------------------------------------------------


def with_reply_facts(monkeypatch, *, problem: xp.ReplyProblem | None = None, needs_human_pr_url: str | None = None) -> None:
    """The reply readers (``exec_prompts``, slice S1) name the problem of an unreadable reply (``problem``) and the pull
    request link of a ``Needs human:`` text (``needs_human_pr_url``). These tests set both by hand on what the reader
    returns, so they hold whether or not the reader sets them itself."""
    real = xl_mod.reply_of

    def reply_of(ep, cfg):
        reply = real(ep, cfg)
        if problem is not None and reply.status != "ok":
            reply = dataclasses.replace(reply, problem=problem)
        if needs_human_pr_url is not None and getattr(reply, "needs_human", None) is not None:
            reply = dataclasses.replace(reply, needs_human_pr_url=needs_human_pr_url)
        return reply

    monkeypatch.setattr(xl_mod, "reply_of", reply_of)


def record_fix_first_text(monkeypatch) -> list[tuple[str, str, str, dict[str, str]]]:
    """Replace ``fix_first_text`` (a skeleton until S1) by a recorder: (code, kind, lang, params) of every call; the text is
    ``"<code>"``."""
    calls: list[tuple[str, str, str, dict[str, str]]] = []

    def fix_first_text(code, kind, lang, **params):
        calls.append((code, kind, lang, dict(params)))
        return f"<{code}>"

    monkeypatch.setattr(xl_mod, "fix_first_text", fix_first_text)
    return calls


# --- pull requests of the spec's examples --------------------------------------------------------------


def pr_url_of(number: int, repo: str = "mi-bolt") -> str:
    return f"https://github.com/mimukodik/{repo}/pull/{number}"


def pr_store(identifier: str, number: int, repo: str = "mi-bolt", **changes: Any) -> GhStore:
    """The happy pull request ``repo#number`` on a branch that names ``identifier``, with raw GitHub keys patched
    (``draft=True``, ``base="release"``, ``head_ref="greg/x"``, ``head_sha="..."``, ``state="closed"``)."""
    store = GhStore.real().happy(repo, number)
    raw = store.prs[(repo, number)]
    raw["head"]["ref"] = f"greg/{identifier.lower()}-the-change"
    for key, value in changes.items():
        if key == "base":
            raw["base"]["ref"] = value
        elif key == "head_ref":
            raw["head"]["ref"] = value
        elif key == "head_sha":
            old = raw["head"]["sha"]
            raw["head"]["sha"] = value
            if (repo, old) in store.runs:
                store.runs[(repo, value)] = store.runs.pop((repo, old))
        else:
            raw[key] = value
    return store


def pushed_store(**changes: Any) -> GhStore:
    """The happy mi-bolt#431 after Pixi pushed a commit: its head is not the one the reviews judged (D-51)."""
    return pr_store("BER-1", 431, head_sha="9" * 40, **changes)


def sent_back_issue(n_extra_rounds, final="changes", end_with="review", **kw):
    """E10 after round 3, a send-back, then ``n_extra_rounds`` more (fix r, review r+1), every reply readable.
    ``_mi_issue_forge_exec_fakes.sent_back_issue`` gives the fix prompts after the first a request and no ``Request:``
    line in the reply, which D-34 reads as an unreadable fix that uses no round. With ``end_with="fix"`` the last review is
    left out: the state is "the last fix replied"."""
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
    request = xp.Request("a person", at(0).date().isoformat(), "Please also cover the empty cart.")
    for r in range(4, 4 + n_extra_rounds):
        steps.append((
            "fix",
            fix_reply([(r, "Fixed", "x")] + ([("Request", "Fixed", "covered")] if r == 4 else [])),
            ctx_for("fix", round=r, findings=(f(r),), requests=(request,) if r == 4 else ()),
        ))
        last = r == 3 + n_extra_rounds and final == "approve"
        reply = review_reply("Approve", [(r, "Resolved", "ok")]) if last else review_reply("Changes requested", [(r, "Resolved", "ok")], [finding(r + 1)])
        steps.append(("pr_review", reply, ctx_for("pr_review", round=r + 1, next_finding=r + 1, previous_findings=(xp.PrevFinding(f(r), "Fixed", "x"),))))
    if end_with == "fix":
        steps = steps[:-1]
    history, comments, current = story(*steps, inject=inject)
    return xsnap([current], history=history, comments=comments, **kw)

