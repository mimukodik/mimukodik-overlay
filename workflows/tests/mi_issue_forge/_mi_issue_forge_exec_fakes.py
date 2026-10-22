"""Builders for the stage-2 (execution) tests of mi-issue-forge (BER-980).

The leading underscore keeps this module out of host discovery and out of pytest collection. It builds
the pure inputs of ``exec_logic``: stage-2 label ids, prompt comments assembled by the real
``exec_prompts`` from the real prompt files, Pixi's replies, history entries, and ``GhView`` objects
read from the GitHub fixtures.

The stage-2 label ids are synthetic: the workspace has no stage-2 labels yet (setup step S1). They are
fixed, readable ids so a failing assertion shows which label is meant.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable, Sequence
from datetime import timedelta
from functools import lru_cache
from typing import Any

import pytest
from _mi_issue_forge_fakes import (
    XLABEL_ID,
    LABELS,
    PROGRAM_ID,
    PIXI_ID,
    OTHER_HUMAN_ID,
    at,
    comment,
    hist,
    make_cfg,
    snap,
)
from _mi_issue_forge_github_fakes import GhStore, parse_file_with_patch

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_resume as xr_mod
from mi_issue_forge import exec_logic as xlogic
from mi_issue_forge import exec_prompts as xp
from mi_issue_forge import logic
from mi_issue_forge.exec_logic import ExecLabels, ExecPrompt, GhView, NeedGitHub
from mi_issue_forge.github import GhComment, Repo, parse_pull, parse_workflow_run
from mi_issue_forge.logic import Comment, HistoryEntry, IssueSnapshot, Session

XL = ExecLabels(
    implementing=XLABEL_ID["pixi-implementing"],
    code_review=XLABEL_ID["pixi-code-review"],
    fixing=XLABEL_ID["pixi-fixing"],
    awaiting_merge=XLABEL_ID["pixi-awaiting-merge"],
    needs_human=LABELS.needs_human,
    manual_only=XLABEL_ID["pixi-manual-only"],
    auto_merged=XLABEL_ID["pixi-auto-merged"],
    execute=XLABEL_ID["pixi-execute"],
    post_review=XLABEL_ID["pixi-post-review"],
    would_merge=XLABEL_ID["pixi-would-merge"],
)
IMPL, CR, FIX, AM, NH, MO, AUTO, EXE, POST, WOULD = (
    XL.implementing, XL.code_review, XL.fixing, XL.awaiting_merge, XL.needs_human, XL.manual_only,
    XL.auto_merged, XL.execute, XL.post_review, XL.would_merge,
)
SKIP, AWAITING_APPROVAL, ELAB, PLAN_REVIEW = LABELS.skip, LABELS.awaiting, LABELS.elaborating, LABELS.plan_review
BUG, FEATURE, IMPROVEMENT, RESEARCH = (LABELS.types[n] for n in ("Bug", "Feature", "Improvement", "Research"))

PR_URL = "https://github.com/mimukodik/mi-bolt/pull/431"
PREVIEW = "https://bolt-pr-431.mimukodik.hu"
HEAD = "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"  # head of the derived open, ready PR (mi-bolt#431)
OTHER_HEAD = "9" * 40


@lru_cache(maxsize=1)
def exec_texts() -> xp.ExecTexts:
    return xp.load_exec_texts(make_cfg().data_dir)


@lru_cache(maxsize=1)
def exec_heads():
    return xp.exec_heads(exec_texts())


def xcfg(**overrides: Any):
    """The shipped stage-2 settings (all off, shadow on), with stage 2 itself switched on for a test."""
    return make_cfg(**{"execute_enabled": True, **overrides})


# --- prompts and replies --------------------------------------------------------------------------


def xsession(
    status: str = "complete",
    body: str | None = None,
    kind: str | None = None,
    sid: str = "x1",
    ended: float | None = None,
) -> Session:
    if kind is None and status == "complete" and body is not None:
        kind = "response"
    if kind is None and status == "error" and body is not None:
        kind = "error"
    return Session(sid, status, kind, body, at(ended) if ended is not None else None)


def replied(body: str, sid: str = "x1", ended: float | None = None) -> Session:
    return xsession("complete", body=body, sid=sid, ended=ended)


def ctx_for(kind: str, **kw: Any) -> xp.ExecContext:
    """A prompt context with sensible defaults for the kind; ``kw`` overrides any field."""
    base: dict[str, Any] = {"kind": kind}
    if kind == "pr_review":
        base |= {
            "pr_url": PR_URL, "head_sha": HEAD, "round": 1, "preview": PREVIEW, "next_finding": 1,
            "github_owner": make_cfg().github_owner,  # the review prompt names the owner's prompts repository (task #124)
        }
    elif kind == "fix":
        base |= {"pr_url": PR_URL, "round": 1, "preview": PREVIEW}
    return xp.ExecContext(**(base | kw))


def xprompt(cid: str, kind: str, when: float, sess: Session | None, ctx: xp.ExecContext | None = None,
            user_id: str | None = PROGRAM_ID, lang: str = "en") -> Comment:
    """A stage-2 prompt comment, assembled by the real code from the real files."""
    body = xp.exec_prompt_body(exec_texts(), kind, lang, ctx or ctx_for(kind))
    return Comment(cid, at(when), None, user_id, body, sess)


def pcomment(cid: str, when: float, code: str, lang: str = "en", **params: Any) -> Comment:
    """A stage-2 program comment (the three-part text of ``code``) written by the program at ``when``. A
    parameter that is not given is filled with "x" ("merged" for a state, "fix" for a step or kind)."""
    import string

    fields = {name for _, name, _, _ in string.Formatter().parse(xp.EXEC_TEXTS[lang][code]) if name}
    filled = {n: "merged" if n == "state" else "fix" if n in ("step", "kind") else "x" for n in fields}
    return Comment(cid, at(when), None, PROGRAM_ID, xp.exec_program_text(code, lang, **{**filled, **params}), None)


def json_block(obj: dict[str, Any], intro: str = "Done.") -> str:
    """A stage-2 reply as Pixi writes it: a sentence for the person, then the one fenced json block the program reads."""
    return f"{intro}\n\n```json\n{json.dumps(obj, ensure_ascii=False)}\n```"


def preview_value(preview: str | None) -> str:
    return preview if preview else "None: no preview in this repository"


def impl_reply(pr: str = PR_URL, preview: str | None = PREVIEW, translation: str = "no") -> str:
    return json_block({"PR": pr, "Preview": preview_value(preview), "Translation-only": translation})


def review_reply(
    verdict: str = "Approve",
    previous: Sequence[tuple[int, str, str]] = (),
    new: Sequence[tuple[int, str, str, str, str]] = (),
    risk: str = "LOW",
    # The default quote is a line of the happy store's catalog.json patch, because the merge gate checks every quoted
    # line against the patch of its file.
    basis: Sequence[str] = ("`\"enabled\": true,` (data/catalog/catalog.json) — catalogue data only",),
    blocked: str = "None",
    # the second classifier's value; the default quote is a catalog.json line, like the Risk basis one
    person: str = "no — `\"enabled\": true,` (data/catalog/catalog.json) — catalogue data only",
    translation: str = "not confirmed",
) -> str:
    """``previous`` = (id, Resolved|Open, note); ``new`` = (id, severity, location, text, evidence)."""
    return json_block(
        {
            "Verdict": verdict,
            "Risk": risk,
            "Risk basis": [b[2:] if b.startswith("- ") else b for b in basis],
            "Needs a person": person,
            "Previous findings": [{"id": f"F{i}", "state": state, "note": note} for i, state, note in previous],
            "New findings": [
                {"id": f"F{i}", "severity": sev, "location": loc, "problem": text, "Evidence": ev}
                for i, sev, loc, text, ev in new
            ],
            "Blocked by": blocked,
            "Translation-only": translation,
        }
    )


def fix_reply(fixes: Sequence[tuple[int | str, str, str]] = ((1, "Fixed", "wrapped the label"),),
              preview: str | None = PREVIEW, translation: str = "no") -> str:
    """``fixes`` = (F id or "Request", Fixed|Not fixed, note)."""
    return json_block(
        {
            "Fixes": [
                {"id": ident if ident == "Request" else f"F{ident}", "status": status, "note": note}
                for ident, status, note in fixes
            ],
            "CI": "green",
            "Preview": preview_value(preview),
            "Translation-only": translation,
        }
    )


def without_key(reply: str, key: str) -> str:
    """A json reply with one top-level key left out."""
    head, _, rest = reply.partition("```json\n")
    obj = json.loads(rest.rsplit("\n```", 1)[0])
    obj.pop(key)
    return json_block(obj)


def needs_human_reply(text: str) -> str:
    return json_block({"Needs human": text})


def finding(i: int = 1, sev: str = "blocking", loc: str = "frontend/src/cart/CartButton.tsx:42",
            text: str = "The checkout button overflows the card", ev: str = "Chrome at 360x740 on the preview"):
    return (i, sev, loc, text, ev)


# --- history ------------------------------------------------------------------------------------------


def prog(when: float, add: Iterable[str] = (), remove: Iterable[str] = (), **kw: Any) -> HistoryEntry:
    return hist(when, PROGRAM_ID, add=add, remove=remove, **kw)


def human(when: float, add: Iterable[str] = (), remove: Iterable[str] = (), to_state: str | None = None,
          actor: str | None = OTHER_HUMAN_ID, **kw: Any) -> HistoryEntry:
    return hist(when, actor, add=add, remove=remove, to_state=to_state, **kw)


def pixi(when: float, add: Iterable[str] = (), remove: Iterable[str] = (), to_state: str | None = None) -> HistoryEntry:
    return hist(when, PIXI_ID, add=add, remove=remove, to_state=to_state)


# --- snapshots and decisions -----------------------------------------------------------------------------


def xsnap(
    labels_: Iterable[str] = (),
    state: str = "started",
    history: Iterable[HistoryEntry] = (),
    comments: Iterable[Comment] = (),
    identifier: str = "BER-1",
    execute: bool = True,
    code_type: str | None = BUG,
    **kw: Any,
) -> IssueSnapshot:
    """A stage-2 issue. By default it carries pixi-execute and one code type label."""
    held = list(labels_)
    if execute:
        held.append(EXE)
    if code_type is not None:
        held.append(code_type)
    return snap(held, state=state, history=history, comments=comments, identifier=identifier, **kw)


def gate_removed(when: float, label: str = "", actor: str | None = OTHER_HUMAN_ID, add: Iterable[str] = ()) -> HistoryEntry:
    """A person takes a gate label off (``pixi-needs-human`` when ``label`` is empty): the history entry E19, E21 and
    the manual-only removal start from."""
    return human(when, add=add, remove=[label or NH], actor=actor)


def stop_write(
    when: float, gate: str, code: str | None = None, remove: Iterable[str] = (), lang: str = "en", **params: Any
) -> tuple[HistoryEntry, Comment | None]:
    """The program stops on ``gate`` (adds it, takes ``remove`` off) and, with ``code``, writes the program comment of
    that code one second later: the pair the stop reads back from (``program_comment_after``)."""
    entry = prog(when, add=[gate], remove=remove)
    return entry, (pcomment(f"stop-{code}-{when}", when + 1, code, lang, **params) if code else None)


def eprompts(s: IssueSnapshot, cfg=None, now: float | None = None) -> list[ExecPrompt]:
    cfg = cfg or xcfg()
    return xlogic.exec_prompts_of(s, exec_heads(), cfg, at(now) if now is not None else None)


# --- GitHub views ----------------------------------------------------------------------------------------


def _repo(store: GhStore, name: str) -> Repo:
    raw = store.repos[name]
    return Repo(name=name, default_branch=raw["default_branch"], archived=raw.get("archived") is True)


def gh_view(
    store: GhStore,
    repo: str = "mi-bolt",
    number: int = 431,
    *,
    gate: bool = False,
    viewer: bool = False,
    mentions: Sequence[GhComment] | None = None,
    behind_checked: bool | None = None,
    vouch=None,
) -> GhView:
    """The view of one pull request read from the fake store (what ``execute.py`` will fetch). With ``mentions``
    (even empty) the conversation counts as read (``mentions_checked``), and these are the comments that mention
    Pixi (BER-980 D-54). BER-985 D-90: a gate view also holds the behind read (``store.behind``, 0 when not set), unless
    ``behind_checked`` says otherwise. BER-985 D-90: a ready ``Vouch`` makes the update check count as read."""
    raw = store.prs.get((repo, number))
    if raw is None:
        return GhView(repo, number, None)
    pr = parse_pull(repo, raw)
    checked = gate if behind_checked is None else behind_checked
    files = tuple(parse_file_with_patch(f) for f in store.files.get((repo, number), []))
    payload = store.runs.get((repo, pr.head_sha))
    runs = tuple(parse_workflow_run(r) for r in payload["workflow_runs"]) if payload else ()
    return GhView(
        repo, number, pr, _repo(store, repo) if repo in store.repos else None,
        files if gate else (), runs if gate else (), gate_loaded=gate,
        viewer_login=store.login if viewer else None, viewer_checked=viewer,
        mentions=tuple(mentions or ()), mentions_checked=mentions is not None,
        behind_by=store.behind.get((repo, pr.head_sha), 0) if checked else None, behind_checked=checked,
        vouch=vouch, vouch_checked=vouch is not None,
    )


def happy_store() -> GhStore:
    return GhStore.real().happy("mi-bolt", 431)


# === the scenario builders of the stage-2 decision tests =================================================
# Shared by test_mi_issue_forge_exec_logic.py (the steps in progress) and test_mi_issue_forge_exec_resume.py (the
# starts E1, E2, E19, E21). FROZEN after the E19 redesign base (S0): a slice that needs a builder of its own writes it
# in its helper file (_mi_issue_forge_exec_reply_fakes, _mi_issue_forge_exec_resume_fakes,
# _mi_issue_forge_exec_fetch_fakes).


CFG = xcfg()
HUMAN_QUIET = int(CFG.human_quiet_seconds)  # D-45: a person's last change must be this old before the program acts


NOW = at(100_000)


STEP_LABEL = {"implement": IMPL, "pr_review": CR, "fix": FIX}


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
    return xr_mod.decide_exec_start(s, LABELS, XL, eprompts(s, cfg), cfg, now, running, gh)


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


# E2 puts its pixi-needs-human before any prompt: it is stage 2's all the same (E16, E18, E19)
E2_HISTORY = [
    human(1, add=[EXE], to_state="unstarted", from_state="triage"),  # approved: Todo and pixi-execute
    prog(5, add=[NH]),  # E2: Research, or the type label count
]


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
        # D-34: only the first fix after the send-back carries the request; a later fix prompt without the request line
        # in its reply would be an unreadable fix, which uses no round
        steps.append(("fix", fix_reply([(r, "Fixed", "x")] + ([("Request", "Fixed", "covered")] if req else [])),
                      ctx_for("fix", round=r, findings=(f(r),),
                              requests=(xp.Request("a person", at(0).date().isoformat(), "Please also cover the empty cart."),) if req else ())))
        last = r == 3 + n_extra_rounds and final == "approve"
        reply = review_reply("Approve", [(r, "Resolved", "ok")]) if last else review_reply("Changes requested", [(r, "Resolved", "ok")], [finding(r + 1)])
        steps.append(review_step(reply, round=r + 1, next_finding=r + 1, previous_findings=(xp.PrevFinding(f(r), "Fixed", "x"),)))
    history, comments, current = story(*steps, inject=inject)
    return xsnap([current], history=history, comments=comments)


def errored(kind, ctx=None, body="Pixi stopped: silence timeout", sid="e"):
    return (kind, xsession("error", body=body, sid=sid), *([ctx] if ctx else []))


def seconds(t):
    return (t - at(0)).total_seconds()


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


# === the round and webhook tests (BER-980, package C2) ============================================
# Everything below drives the whole second pass: a ``Store`` (Linear) with the stage-2 labels present, a
# ``FakeGitHub`` over a ``GhStore``, and a small Pixi simulation that answers the program's prompts.

from datetime import datetime as _datetime

from _mi_issue_forge_fakes import EXEC_LABEL_INFOS, FIXTURES, Store, install
from _mi_issue_forge_github_fakes import FakeGitHub

GOLDEN_HEAD = "3f9c2a7e5b1d48c0a6e2f7b9d1c3e5a7b9d0f2c4"  # the head sha of the golden examples
REVIEW_TEXT = ("The checkout button overflows the card below 375 px width", "Chrome at 360×740 on the preview, screenshot cart-360.png")
LOC = "frontend/src/cart/CartButton.tsx:42"


def golden(name: str, lang: str = "en") -> bytes:
    return (FIXTURES / "golden_execute" / f"{name}.{lang}.md").read_bytes()


def golden_store(repo: str = "mi-bolt", number: int = 431, head: str = GOLDEN_HEAD) -> GhStore:
    """The happy pull request (open, ready, mergeable, 3 passing GitHub Actions runs, clean files), with the head
    sha of the golden examples, so a prompt built from it equals a golden file byte for byte."""
    store = GhStore.real().happy(repo, number)
    raw = store.prs[(repo, number)]
    old = raw["head"]["sha"]
    raw["head"]["sha"] = head
    store.runs[(repo, head)] = store.runs.pop((repo, old))
    return store


def push_commit(gh: GhStore, repo: str = "mi-bolt", number: int = 431) -> str:
    """Pixi pushes a commit to the pull request's branch: the head moves to a new sha, and the Actions runs of the old head
    are the runs of the new one (a green CI on it). Returns the new head. D-51: a fix that says Fixed must have done this."""
    import hashlib

    raw = gh.prs[(repo, number)]
    old = raw["head"]["sha"]
    new = hashlib.sha1(old.encode()).hexdigest()
    raw["head"]["sha"] = new
    if (repo, old) in gh.runs:
        gh.runs[(repo, new)] = gh.runs.pop((repo, old))
    return new


def exec_setup(monkeypatch, store: Store, gh: GhStore | None = None, **overrides):
    """Switch stage 2 on and route the clients to the fakes. Returns (clients, FakeGitHub)."""
    store.exec_labels_present = True
    github = FakeGitHub(gh if gh is not None else golden_store())
    overrides = {"EXECUTE_ENABLED": True, **overrides}
    clients = install(monkeypatch, store, None, github, **overrides)
    return clients, github


def todo_issue(
    store: Store,
    ident: str = "BER-1",
    *,
    team: str = "BER",
    type_label: str | None = BUG,
    extra: tuple[str, ...] = (),
    state: str = "unstarted",
    execute: bool = True,
    age: int = 7200,
    quiet: bool = True,
):
    """An approved Todo issue: one code type label, pixi-execute put on by a person (a history entry). With ``quiet``
    (the default) the five quiet minutes of D-45 have passed since that change, so the first round starts it; a test of
    the wait itself passes ``quiet=False`` and advances the clock on its own."""
    issue = store.add_issue(ident, state=state, labels_=[type_label] if type_label else [], age_seconds=age, team=team)
    for label in extra:
        issue.label_ids.add(label)
    if execute:
        store.human_change(issue, add=[EXE])
        if quiet:
            store.advance(HUMAN_QUIET)
    return issue


def program_labels(store: Store, issue, add=(), remove=()):
    store.human_change(issue, add=add, remove=remove, actor=PROGRAM_ID)


def add_xprompt(
    store: Store,
    issue,
    kind: str,
    ctx: xp.ExecContext | None = None,
    *,
    reply: str | None = None,
    status: str | None = None,
    terminal_kind: str | None = None,
    lang: str = "en",
    user_id: str | None = PROGRAM_ID,
    ended: _datetime | None = None,
):
    """A stage-2 prompt comment of the program, assembled by the real code. With ``reply`` the session is
    complete and ``session_terminal`` returns the reply; without, the session is ``status`` (active)."""
    body = xp.exec_prompt_body(exec_texts(), kind, lang, ctx or ctx_for(kind))
    rec = store.add_comment(issue, user_id, body)
    if status == "none":  # Linearbot never opened a session on it
        return rec
    status = status or ("complete" if reply is not None else "active")
    sid = f"session-{rec.id}"
    rec.session = Session(sid, status)
    if status not in ("pending", "active", "stale"):
        tk = terminal_kind or {"complete": "response", "error": "error", "awaitingInput": "elicitation"}[status]
        rec.terminal = Session(sid, status, tk, reply, ended or store.now())
    return rec


def xprompts_of(store: Store, issue) -> list:
    """The stage-2 prompt comments on the issue, oldest first."""
    return [c for c in issue.comments if xp.exec_prompt_kind(c.body, exec_heads()) is not None and c.user_id == PROGRAM_ID]


def program_comments(issue) -> list:
    """The program's non-prompt top-level comments (texts that start with ``mi-issue-forge:``)."""
    return [c for c in issue.comments if c.user_id == PROGRAM_ID and c.body.startswith("mi-issue-forge:")]


def kind_of(c) -> str | None:
    return xp.exec_prompt_kind(c.body, exec_heads())


def pixi_replies(store: Store, comment, reply: str, *, status: str = "complete", ended_after: float = 0) -> None:
    """Pixi's session on ``comment`` ends with ``reply``."""
    if ended_after:
        store.advance(int(ended_after))
    ended = store.now()
    sess = comment.session
    comment.session = Session(sess.id, status)
    tk = {"complete": "response", "error": "error", "awaitingInput": "elicitation"}[status]
    comment.terminal = Session(sess.id, status, tk, reply, ended)


def sim_reply(comment, *, verdict: str = "Changes requested", pr: str = PR_URL, preview: str | None = PREVIEW,
              nonblocking: bool = False, risk: str = "LOW") -> str:
    """A valid reply to the program's prompt, built from what the prompt says (its read-back meta)."""
    kind = kind_of(comment)
    meta = xp.parse_exec_prompt(kind, comment.body)
    if kind == "implement":
        return impl_reply(pr, preview)
    if kind == "fix":
        fixes = [(i, "Fixed", f"fixed F{i}") for i in sorted(meta.finding_ids)]
        if meta.has_request:
            fixes.append(("Request", "Fixed", "done as asked"))
        return fix_reply(fixes, preview)
    previous = [(i, "Resolved", "fixed") for i in sorted(meta.previous_ids)]
    n = meta.next_finding or 1
    if verdict == "Changes requested":
        new = [finding(n, "blocking", LOC, f"Problem {n}", "seen on the preview")]
        if nonblocking:
            new.append(finding(n + 1, "non-blocking", LOC, f"Nit {n + 1}", "a style note"))
        return review_reply("Changes requested", previous, new, risk=risk)
    return review_reply(verdict, previous, [], risk=risk)


def round_result(monkeypatch_or_none, store: Store, ctx=None):
    """Run one schedule round and return (result, ctx)."""
    from _support import FakeContext
    from _mi_issue_forge_fakes import run_schedule

    ctx = ctx or FakeContext()
    return run_schedule(ctx), ctx


def labels_of(issue) -> set[str]:
    return set(issue.label_ids)


def names_of(issue_labels) -> set[str]:
    from _mi_issue_forge_fakes import LABEL_ID

    by_id = {v: k for k, v in LABEL_ID.items()} | {i.id: i.name for i in EXEC_LABEL_INFOS}
    return {by_id.get(i, i) for i in issue_labels}


def writes(store: Store) -> list[str]:
    return [op for op, _ in store.calls]
