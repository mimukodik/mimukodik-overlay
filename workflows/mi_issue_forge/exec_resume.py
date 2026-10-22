"""The starts of the stage-2 (execution) modules of mi-issue-forge (BER-980): E1, E2 (a first start), E19 (a person took
pixi-needs-human off), E21 (a person took pixi-awaiting-merge off), E23 (a person took pixi-manual-only off), and the
label swap of a stopped issue (D-40). No I/O, no clock.

The E19 redesign (BER-980): a person who answers a stop gives the program a comment and a label change, and the
program continues the step that stopped, read back from its own history (``stop_context``), not guessed from the
pull request. Without a new comment the gate label goes back with a request (``put_back``); the quiet time of five
minutes comes first. ``decide_reply`` runs the decision on Pixi's reply again, without Pixi, when the stop was the
check after the reply (K6).

Import direction: ``exec_resume`` -> ``exec_logic`` -> ``exec_timeline`` -> ``exec_base``. ``exec_logic`` calls
``decide_label_swap`` through a function-level import.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from mi_issue_forge.config import Config
from mi_issue_forge.exec_base import (
    BUDGET_STOP_CODE,
    GITHUB_STOP_CODES,
    ExecLabels,
    ExecPrompt,
    actor_of,
    parse_pr_url,
)
from mi_issue_forge.exec_logic import (
    ExecDecision,
    ExecView,
    GhView,
    build_label_prompt,
    decide_reply,
    gh_view,
    github_wait_since,
    manual_only,
    needs_human_pr_url,
    noop,
    observed_merge,
    pr_check_failures,
    pr_label,
    stale_would_merge,
    start_blocker,
    to_needs_human,
    type_gate,
)
from mi_issue_forge.exec_prompts import (
    CHECK_WORD,
    EXEC_FIRST_LINES,
    EXEC_WORDS,
    PR_CHECK_TEXT,
    ExecContext,
    FixReply,
    ImplementReply,
    ReviewReply,
    StopLine,
    exec_comment_code,
    finding_line,
    normalize,
)
from mi_issue_forge.exec_timeline import (
    _gate_owner,
    flow_ids,
    flow_timeline,
    gate_ids,
    program_comment_after,  # noqa: F401  (re-exported: the tests read it through this module)
    program_comment_of,
    returning_event,
    stop_origin,
)
from mi_issue_forge.github import PullRequest
from mi_issue_forge.logic import HistoryEntry, IssueSnapshot, Labels, human_quiet

STEP_OF_WORD = {"implement": "implement", "review": "pr_review", "fix": "fix"}  # the step words of a comment
TARGET_NAME = {"implement": "IMPLEMENTING", "pr_review": "CODE_REVIEW", "fix": "FIXING"}
LABEL_NAMES = {
    "implementing": "pixi-implementing",
    "code_review": "pixi-code-review",
    "fixing": "pixi-fixing",
    "awaiting_merge": "pixi-awaiting-merge",
    "needs_human": "pixi-needs-human",
    "manual_only": "pixi-manual-only",
}
TYPE_GATE_STOP_CODES = frozenset({"E1_TYPE_LABEL", "E2_RESEARCH"})  # the checks of E1 / E2 on a return (type_gate)
STOP_REASON_MAX = 500  # K5: the longest reason in the stop line
NO_PR_FAILURES = frozenset({"url", "not_found", "no_pr"})
UPDATE_STOP_CODES = frozenset({"E7_UPDATE_LIMIT", "E25_GITHUB_UPDATE_REFUSED"})  # the stops of the branch update (D-90)
RECHECK_PERSON = frozenset({"E4_PR_CHECK", "E4_PR_CHECK_AFTER_FIX"})  # a person fixed the pull request: K6 "person"

# --- the stop a person is answering (BER-980 K1) --------------------------------------------------------


@dataclass(frozen=True)
class StopContext:
    """What the program stopped on, read back from its own history: the stop a person answers with a comment and a
    label change (BER-980 K1). When the program only put a gate label back after a removal (a missing comment, a
    GitHub error, a failed recheck or swap), the context is the earlier, original stop."""

    gate: HistoryEntry  # the program's original stopping write (needs_human / awaiting_merge / manual_only)
    label: str  # the id of the gate label
    step: str | None  # implement | pr_review | fix: the working label taken off at the stop; None = before the first start
    code: str | None  # the code of the program comment after the gate (``exec_comment_code``), None when there is none
    fields: Mapping[str, str]  # the fields read back from the first line of that comment (E24 {step}, {state})
    prompt: ExecPrompt | None  # the newest prompt of the step before the gate (its reply caused the stop)
    prerun: bool  # E2 / E1_TYPE_LABEL / D-2: a stop before the first start
    signal: str  # "E19" | "E21" | "MANUAL" | "D2": the kind of the person's removal


@dataclass(frozen=True)
class _Return:
    """The person's removal and the stop it answers: indices into ``ExecView.timeline``."""

    removal: int
    removed: str  # the gate label id the person took off
    origin: int  # the program's original stopping write (after the look-through)


def label_name(xl: ExecLabels, label_id: str) -> str:
    """The name of a pixi label as the comments show it."""
    for attr, name in LABEL_NAMES.items():
        if getattr(xl, attr) == label_id:
            return name
    return label_id


def _return_info(v: ExecView, last: int | None = None) -> _Return | None:
    """The newest person's removal of a gate label that ends the timeline up to ``last`` (it may be followed by more
    events of the same person: the working label of a swap), and the stop it answers."""
    tl, xl = v.timeline, v.xl
    gates = gate_ids(xl)
    j = len(tl) - 1 if last is None else last
    while j >= 0:
        if tl[j].actor != "human":
            return None
        if tl[j].entry.removed & gates:
            break
        j -= 1
    else:
        return None
    removed = next(g for g in (xl.needs_human, xl.awaiting_merge, xl.manual_only) if g in tl[j].entry.removed)
    owner = _gate_owner(tl, j)
    if owner is None or not owner.entry.added & gates:
        return None
    owner_i = next(k for k, f in enumerate(tl) if f is owner)
    origin = stop_origin(v.snap, tl, owner_i, xl, v.cfg, v.all_prompts)
    return _Return(j, removed, origin)


def _first_line_fields(code: str, body: str) -> dict[str, str]:
    """The ``{name}`` fields of the first line of the program comment ``code``, read back from ``body``. A step word is
    given back as the English word, whatever the language of the comment."""
    first = normalize(body.partition("\n")[0])
    for lang, lines in EXEC_FIRST_LINES.items():
        template = lines.get(code)
        if template is None:
            continue
        pieces = re.split(r"\{(\w+)\}", template)
        pattern, seen = "", set()
        for k, piece in enumerate(pieces):
            if k % 2 == 0:
                pattern += re.escape(piece)
            elif piece in seen:
                pattern += f"(?P={piece})"
            else:
                seen.add(piece)
                pattern += f"(?P<{piece}>.+?)"
        m = re.fullmatch(pattern, first)
        if m is None:
            continue
        back = {word: key for key, word in EXEC_WORDS[lang].items()}
        return {name: back.get(value, value) for name, value in m.groupdict().items()}
    return {}


def _context(v: ExecView, info: _Return) -> StopContext:
    tl, xl, snap, cfg = v.timeline, v.xl, v.snap, v.cfg
    fe = tl[info.origin]
    gate = fe.entry
    label = next(g for g in (xl.needs_human, xl.awaiting_merge, xl.manual_only) if g in gate.added)
    working = gate.removed & xl.working
    step = xl.kind_of(next(iter(working))) if working else None
    code = None
    fields: dict[str, str] = {}
    comment = program_comment_of(snap, gate, cfg)
    if comment is not None:
        code = exec_comment_code(comment.body)
        if code is not None:
            fields = _first_line_fields(code, comment.body)
    prerun = fe.prerun
    prompt = None if prerun else next((p for p in reversed(v.ep) if p.created_at <= gate.at), None)
    if label == xl.awaiting_merge:
        signal = "E21"
    elif label == xl.manual_only:
        signal = "MANUAL"
    else:
        signal = "E19" if fe.stage2 else "D2"
    return StopContext(gate, label, step, code, fields, prompt, prerun, signal)


def stop_context(v: ExecView) -> StopContext | None:
    """The stop the issue is waiting to continue from, or None. The person's removal of a gate label ends the flow
    timeline; the stop it answers is the program's newest gate write before it, or the earlier one when that write
    only put a gate label back (``exec_timeline.stop_origin``)."""
    info = _return_info(v)
    return None if info is None else _context(v, info)


def put_back(
    row: str, reason: str, label: str, code: str, leftover: frozenset[str] = frozenset(), /, **params: str
) -> ExecDecision:
    """BER-980 K7 (D-39, D-44, D-46): put the gate ``label`` (an id) back with the comment ``code`` and no prompt, and
    take ``leftover`` off. The program asks the person for what is missing instead of guessing. The parameters are
    positional-only, so ``params`` can carry a ``label`` of its own: the label's name in the comment text."""
    return ExecDecision(row=row, reason=reason, add=frozenset({label}), remove=leftover, comment=(code, params))


# --- the stop line (K5) and the pieces the continuations share ---------------------------------------------


def _one_line(text: str) -> str:
    return " ".join(text.split())[:STOP_REASON_MAX]


def _what_happened(body: str) -> str | None:
    m = re.search(r"^(?:What happened|Mi történt):\s*(.*)$", body, re.M)
    return _one_line(m.group(1)) if m else None


def _readable_reply(v: ExecView, p: ExecPrompt | None) -> ImplementReply | ReviewReply | FixReply | None:
    """Pixi's reply to ``p`` when the session finished and the reply can be read."""
    if p is None or not v.finished_ok(p):
        return None
    reply = v.reply(p)
    return reply if reply.status == "ok" else None


def _stop_line(v: ExecView, sc: StopContext, code: str | None, step: str | None) -> StopLine | None:
    """BER-980 K5 (D-38): where and why the stopped step stopped: Pixi's Needs human line (E5), the reviewer's
    Blocked by line (E12), else the "What happened" line of the program comment."""
    if step is None:
        return None
    reply = _readable_reply(v, sc.prompt)
    if code == "E5_NEEDS_HUMAN" and isinstance(reply, (ImplementReply, FixReply)) and reply.needs_human:
        return StopLine(step, _one_line(reply.needs_human), "pixi")
    if code == "E12_NEEDS_HUMAN" and isinstance(reply, ReviewReply) and reply.blocked_by:
        return StopLine(step, _one_line(reply.blocked_by), "review")
    comment = program_comment_of(v.snap, sc.gate, v.cfg)
    reason = _what_happened(comment.body) if comment is not None else None
    return StopLine(step, reason, "program") if reason else None


def _with_stop(ctx: ExecContext, stopped: StopLine | None) -> ExecContext:
    """The stop line goes before the person's requests, so only a prompt that has requests carries it."""
    return replace(ctx, stopped=stopped) if stopped is not None and ctx.requests else ctx


def _answered(ctx: ExecContext) -> ExecContext:
    """The requests of a prompt that is no send-back say "Answered by"."""
    return replace(ctx, requests=tuple(replace(r, sent_back=False) for r in ctx.requests))


def _failed_text(failures: Sequence[tuple[str, dict[str, str]]], pr: str, lang: str) -> str:
    """What the checks found, as the ``{failed}`` of ``E6_SWAP_CHECK_FAILED`` (one part per failure)."""
    table = PR_CHECK_TEXT[lang]
    parts = []
    for code, params in failures:
        what, check, fix = table[code]
        what = what.format(**params)
        if code in NO_PR_FAILURES:
            parts.append(what)
        elif lang == "hu":
            parts.append(f"a(z) {pr} pull request {what} ({CHECK_WORD[lang]}: {check}; teendő: {fix.format(**params)})")
        else:
            parts.append(f"pull request {pr} {what} ({CHECK_WORD[lang]}: {check}; to fix: {fix.format(**params)})")
    return "; ".join(parts)


def _work_label(xl: ExecLabels, step: str) -> str:
    return {"implement": xl.implementing, "pr_review": xl.code_review, "fix": xl.fixing}[step]


def _pr_of(v: ExecView, gh: GhView | None) -> tuple[str | None, tuple[str, int] | None, PullRequest | None]:
    """The pull request the issue follows (``pr_url()``, or the link of Pixi's Needs human reply, D-36), its
    reference and its GitHub state (``NeedGitHub`` when the view is missing)."""
    pr_url = v.pr_url() or needs_human_pr_url(v)
    ref = parse_pr_url(pr_url, v.cfg)
    return pr_url, ref, (gh_view(gh, ref).pr if ref is not None else None)


def _step_prompt(
    v: ExecView, step: str, pr_url: str | None, pr: PullRequest | None, round_: int | None = None
) -> tuple[str, ExecContext, str]:
    """(step, context, working label id) of the prompt for ``step``. A review or a fix needs an open pull request;
    without one the step is the implementation (a closed or unknown pull request is a new one, as before)."""
    xl = v.xl
    if step != "implement" and (pr is None or pr.state != "open" or pr_url is None):
        step = "implement"
    if step == "implement":
        return step, v.ctx_implement(), xl.implementing
    assert pr is not None and pr_url is not None
    if step == "pr_review":
        return step, v.ctx_review(pr_url, pr, round_), xl.code_review
    return step, v.ctx_fix(pr_url, round_), xl.fixing


def _swap_checks(
    v: ExecView, step: str, pr_url: str | None, ref: tuple[str, int] | None, gh: GhView | None
) -> tuple[list[tuple[str, dict[str, str]]], PullRequest | None]:
    """The checks of the step a person chose with a label swap (D-40): a review needs the whole pull request check,
    a fix the pull request open. The failures (none = fine) and the pull request."""
    if pr_url is None:
        return [("no_pr", {})], None
    if ref is None:
        return [("url", {"url": pr_url, "owner": v.cfg.github_owner})], None
    view = gh_view(gh, ref)
    failures = pr_check_failures(v.snap.identifier, pr_url, view, v.cfg)
    if step == "fix":
        failures = [f for f in failures if f[0] in (*NO_PR_FAILURES, "not_open")]
    return failures, view.pr


def _legacy_action(v: ExecView, sc: StopContext) -> str:
    """A stop with no program comment (the E5 and the E12 stop wrote none before the redesign, and a stop that was
    live then stays so): the reply of the step decides. Pixi's Needs human is E5, the reviewer's Needs human is E12;
    another readable reply is decided again as it was (the reason is lost); anything else asks the step again."""
    reply = _readable_reply(v, sc.prompt)
    if isinstance(reply, (ImplementReply, FixReply)) and reply.needs_human is not None:
        return "E5_NEEDS_HUMAN"
    if isinstance(reply, ReviewReply) and reply.verdict == "Needs human":
        return "E12_NEEDS_HUMAN"
    return "RECHECK" if reply is not None and sc.prompt is v.p else "REDO"


# --- label swap (D-40) -------------------------------------------------------------------------------------


def decide_label_swap(v: ExecView, current: str, gh: GhView | None) -> ExecDecision:
    """BER-980 D-40: a working label ``current`` on an issue whose newest flow event is not the program's own stage-2
    write. When a person put it on in the same breath as taking a gate label off (a stop answered by a label swap),
    the chosen step starts only after the checks: the quiet time, the comment (K2), and the step's own rules
    (the type gate; the whole pull request check before a review; the budget and the send-back before a fix); a
    failed check gives pixi-needs-human with a comment, and Pixi gets nothing. The program's own E6 (a repair after a
    crash, the missing SENT_BACK) is today's: the prompt of the label.

    DECISION (BER-980 E19 redesign, user 2026-10-20): a swap from pixi-manual-only to pixi-fixing runs one fix beyond
    the budget and a person merges (M1); a swap from pixi-awaiting-merge to pixi-code-review is a new review of
    the head, with no round and no send-back (M5); a swap out of a stop before the first start needs no comment
    (D-35) (D-40, D-44, D-46)."""

    def todays() -> ExecDecision:
        return build_label_prompt(v, current, gh, "E6", "E6_NO_PROMPT_SINCE_LABEL")

    xl, cfg, snap = v.xl, v.cfg, v.snap
    add = next((e for e in reversed(snap.history) if current in e.added), None)
    if add is None:
        return todays()
    k = next((i for i, f in enumerate(v.timeline) if f.entry is add), None)
    if actor_of(add, cfg) != "human":
        return _repair_with_stop_line(v, k, todays())
    info = _return_info(v)
    if info is None or k is None or k < info.removal:
        return todays()
    sc = _context(v, info)
    if not human_quiet(snap, cfg, v.now):
        return noop("E6_WAIT_QUIET")
    first_start = sc.prerun or sc.signal == "D2"
    if not first_start and not v.requests():
        return put_back(
            "E6", "E6_SWAP_NEEDS_COMMENT", info.removed, "E6_SWAP_NEEDS_COMMENT", frozenset({current}),
            label=label_name(xl, current), gate=label_name(xl, info.removed),
        )
    step = xl.kind_of(current)
    stopped = None
    if not first_start and sc.signal == "E19" and sc.code != BUDGET_STOP_CODE:
        stopped = _stop_line(v, sc, sc.code or _legacy_action(v, sc), sc.step or (sc.prompt.kind if sc.prompt else None))
    if step == "implement":
        gate = type_gate(snap, v.labels, xl, cfg, count_rule=first_start)
        if gate is not None:
            return replace(gate, remove=gate.remove | {current})
        return ExecDecision(
            row="E6", reason="E6_SWAP_START", prompt=("implement", _with_stop(v.ctx_implement(), stopped))
        )
    pr_url = v.pr_url() or needs_human_pr_url(v)
    ref = parse_pr_url(pr_url, cfg)
    failures, pr = _swap_checks(v, step, pr_url, ref, gh)
    if failures:
        failed = _failed_text(failures, pr_label(ref, pr_url), cfg.language)
        d = to_needs_human("E6", "E6_SWAP_CHECK_FAILED", current, xl, "E6_SWAP_CHECK_FAILED", failed=failed)
        return replace(d, remove=d.remove | (frozenset({v.labels.awaiting}) & snap.label_ids))
    assert pr is not None and pr_url is not None
    if step == "pr_review":
        # M5: after pixi-awaiting-merge and after any other gate: the next review, no round and no send-back
        ctx = _answered(v.ctx_review(pr_url, pr))
        # D-50: a new review of the head makes the old "would merge" judgement stale
        stale = stale_would_merge(v) if sc.label == xl.awaiting_merge else frozenset()
        return ExecDecision(row="E6", reason="E6_SWAP_START", remove=stale, prompt=("pr_review", _with_stop(ctx, stopped)))
    # a fix: the budget and the send-back
    send_back = False
    if sc.label == xl.awaiting_merge or sc.code == BUDGET_STOP_CODE:
        if v.sent_back_at is not None:  # the one send-back is used: a person takes it from here
            return replace(manual_only("E21", "E21_MANUAL_ONLY", xl), remove=frozenset({current}))
        send_back = True
    elif sc.label != xl.manual_only and v.rounds_used + 1 > v.budget:
        # Over the budget: the E10 / E11 rule of the review holds (M1 is the exception: a swap from
        # pixi-manual-only runs one more fix, and a person merges).
        lines = "\n".join(finding_line(f) for f in v.ledger(pr_url).open_blocking)
        if v.sent_back_at is None:
            return to_needs_human(
                "E10", "E10_ROUNDS_SEND_BACK_LEFT", current, xl, BUDGET_STOP_CODE,
                pr=pr_label(ref, pr_url), rounds=v.rounds_used, findings=lines, extra=cfg.extra_rounds,
            )
        return ExecDecision(
            row="E11", reason="E11_MANUAL_ONLY", add=frozenset({xl.manual_only}), remove=frozenset({current}),
            comment=("E11_MANUAL_ONLY", {"pr": pr_label(ref, pr_url), "findings": lines}),
        )
    ctx = v.ctx_fix(pr_url)
    return ExecDecision(
        row="E6", reason="E6_SWAP_START", send_back=send_back,
        remove=stale_would_merge(v) if sc.label == xl.awaiting_merge else frozenset(),  # D-50
        prompt=("fix", ctx if send_back else _with_stop(ctx, stopped)),
    )


def _repair_with_stop_line(v: ExecView, k: int | None, d: ExecDecision) -> ExecDecision:
    """The program's own E6 after a crash between its working-label write and the prompt of an E19 continuation: the
    prompt it posts now has the stop line the lost one would have had (K5: the earlier prompts do not hold it)."""
    if k is None or k == 0 or d.prompt is None or v.timeline[k - 1].actor != "human":
        return d
    info = _return_info(v, k - 1)
    if info is None or any(v.timeline[k - 1].entry.at < p.created_at for p in v.all_prompts):
        return d
    sc = _context(v, info)
    if sc.prerun or sc.signal != "E19" or sc.code == BUDGET_STOP_CODE:
        return d
    kind, ctx = d.prompt
    code = sc.code if sc.code is not None else _legacy_action(v, sc)
    return replace(d, prompt=(kind, _with_stop(replace(ctx, stopped=None), _stop_line(v, sc, code, sc.step or kind))))


# --- E1, E2, E19, E21, E23: starts ------------------------------------------------------------------


def exec_start_kind(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> str | None:
    """"new" (E1, E2), "E19", "E21", "MANUAL" or None for an issue that carries pixi-execute and no stage-2 flow
    label. A person taking a gate label off makes it returning, when the gate label was the newest flow event of
    either stage (a stage-1 write after it hides an old removal). "MANUAL" is a plain removal of pixi-manual-only
    (D-46): not when pixi-execute was taken off with it or put on again after it, which is the restart."""
    if xl.execute not in snap.label_ids or snap.label_ids & xl.flow:
        return None
    timeline = flow_timeline(snap, labels, xl, eprompts, cfg)
    if timeline:
        kind = returning_event(timeline, len(timeline) - 1, labels, xl)
        if kind in ("E19", "E21"):
            return kind
        if kind == "D2":
            return "E19"
        if kind == "MANUAL":
            last = timeline[-1].entry
            if not any(e.at > last.at and xl.execute in e.added and actor_of(e, cfg) == "human" for e in snap.history):
                return "MANUAL"
    return "new"


def _is_d2(snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config) -> bool:
    timeline = flow_timeline(snap, labels, xl, eprompts, cfg)
    return bool(timeline) and returning_event(timeline, len(timeline) - 1, labels, xl) == "D2"


def _is_e2_continuation(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> bool:
    """A person took off the needs_human that E2 (Research or the type label count) put on: the issue
    never ran, so this is its first start, with the person's request (spec: E19, "E1 type label and E2")."""
    timeline = flow_timeline(snap, labels, xl, eprompts, cfg)
    if not timeline or returning_event(timeline, len(timeline) - 1, labels, xl) != "E19":
        return False
    owner = _gate_owner(timeline, len(timeline) - 1)
    return owner is not None and owner.prerun


def may_be_returning(history: Sequence[HistoryEntry], labels: Labels, xl: ExecLabels, cfg: Config) -> bool:
    """A necessary condition of E19, E21 and E23, from the history alone: the newest flow event is a person
    taking pixi-needs-human, pixi-awaiting-merge or pixi-manual-only off. A started issue that fails it cannot start."""
    ids = flow_ids(labels, xl)
    events = [e for e in history if (e.added | e.removed) & ids]
    return (
        bool(events)
        and actor_of(events[-1], cfg) == "human"
        and bool(events[-1].removed & {xl.needs_human, xl.awaiting_merge, xl.manual_only})
    )


def decide_exec_new(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
    now: datetime,
    running: int,
) -> ExecDecision:
    """E1 and E2: an approved Todo issue with pixi-execute. D-2: a left-over stage-1
    pixi-awaiting-approval counts as no flow label and is swapped in the same label update.

    After a merge (BER-980 J1) E20 and E7 take pixi-execute off with the flow label, so a merged issue is
    no candidate until a person puts pixi-execute on again: that is a new E1, the rounds start from zero.

    DECISION (BER-980 E19 redesign, user 2026-10-20): the start waits until a person's last change on the issue is
    five minutes old (E1_WAIT_QUIET), so a half-made set of changes is not caught (D-45)."""
    if xl.execute not in snap.label_ids or snap.label_ids & xl.flow:
        return noop("E1_NOT_A_CANDIDATE")
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    if snap.state_type != "unstarted":
        return noop("E1_NOT_TODO")
    blocked = start_blocker(snap, labels, xl, v, cfg, "E1")
    if blocked:
        return noop(blocked)
    # E17: a person took a working label off during a run. Pixi starts over only after a person moved
    # the issue into Todo again (spec: "amíg ember Todo-ba nem teszi").
    if v.timeline:
        last = v.timeline[-1].entry
        if (
            v.timeline[-1].actor == "human"
            and last.removed & xl.working
            and not last.added & flow_ids(labels, xl)
            and not any(e.at > last.at and actor_of(e, cfg) == "human" and e.to_state_type == "unstarted" for e in snap.history)
        ):
            return noop("E1_E17_GUARD")
    if not human_quiet(snap, cfg, now):
        return noop("E1_WAIT_QUIET")
    gate = type_gate(snap, labels, xl, cfg, count_rule=True)
    if gate is not None:
        return gate
    if running >= cfg.execution_concurrency:
        return noop("E1_LIMIT")
    return ExecDecision(
        row="E1",
        reason="E1_START",
        add=frozenset({xl.implementing}),
        remove=frozenset({labels.awaiting}) & snap.label_ids,
        prompt=("implement", v.ctx_implement(requests=())),
    )


def _adopt(
    d: ExecDecision, work: str, leftover: frozenset[str], stopped: StopLine | None, running: int, row: str, v: ExecView
) -> ExecDecision:
    """The decision on a reply, run again for the step that stopped (K6), as the decision of the return: the working
    label of the step is not on the issue (nothing to take off), a CI wait is the wait of the return, the next
    prompt carries the stop line, and only a prompt needs a free slot (a failed or waiting recheck takes none)."""
    if d.row == "wait":
        return ExecDecision(row="wait", reason="E19_WAIT_CI")
    if d.update is not None or d.reason == "E7_UPDATE_REVIEW":
        # BER-985 D-90: these two decisions carry no labels in the in-progress path (the working label is on the issue). After a
        # stop it is not, so it goes back on: the update and the review it asks for run under the step's own working label.
        d = replace(d, add=d.add | {work})
    if d.add or d.remove:
        d = replace(d, remove=(d.remove - {work}) | leftover)
    if d.reason in ("E3_REVIEW", "E13_REVIEW"):
        d = replace(d, row="E19", reason="E19_RECHECK_TO_REVIEW")
    elif d.reason == "E9_FIX":
        d = replace(d, row="E19", reason="E19_TO_FIXING")
    elif d.reason == "E10_ROUNDS_SEND_BACK_LEFT":
        d = replace(d, row="E19", reason="E19_ROUNDS_SEND_BACK_LEFT")
    elif d.reason == "E11_MANUAL_ONLY":
        d = replace(manual_only("E19", "E19_MANUAL_ONLY", v.xl), remove=d.remove)
    if d.prompt is not None:
        kind, ctx = d.prompt
        d = replace(d, prompt=(kind, _with_stop(ctx, stopped)))
        if running >= v.cfg.execution_concurrency:
            return noop(f"{row}_LIMIT")
    return d


def _judged_head(v: ExecView, sc: StopContext) -> str | None:
    """The commit the last review checked: the head of the review prompt of the approval."""
    p = sc.prompt if sc.prompt is not None and sc.prompt.kind == "pr_review" else None
    if p is None:
        p = next((q for q in reversed(v.ep) if q.kind == "pr_review"), None)
    return p.meta.head_sha if p is not None else None


def _work_label_added_at(v: ExecView, sc: StopContext) -> datetime | None:
    """When the working label that the stop took off was put on last before the stop."""
    working = sc.gate.removed & v.xl.working
    times = [e.at for e in v.snap.history if e.added & working and e.at <= sc.gate.at]
    return max(times) if times else None


def decide_exec_returning(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
    now: datetime,
    running: int,
    gh: GhView | None = None,
) -> ExecDecision:
    """E19 (a person took the stage-2 needs_human off), E21 (took awaiting_merge off) and E23 (took manual_only off).

    DECISION (BER-980 E19 redesign, user 2026-10-20): the step that continues is the step that stopped, read back
    from the program's own history (``stop_context``), not guessed from the pull request. After the quiet time and
    the type gate, a merged pull request ends the work and needs no comment (D-36); a person's answer needs a new
    comment, else the gate label goes back with a request (D-27, D-37, D-39); then the stop decides: Pixi's own stop
    and a format error continue the same step with the same fix number, a review that could not finish runs again
    (D-33, D-34), a failed check of the pull request is decided again without Pixi (K6), and a pull request the
    review judged that moved since goes back (D-44). A plain removal of pixi-manual-only goes back too (D-46).
    Before the first start no comment is asked for (D-35), and the stop the program only put back is looked through
    (K1) (D-27, D-33, D-34, D-35, D-36, D-37, D-39, D-44, D-46)."""
    kind = exec_start_kind(snap, labels, xl, eprompts, cfg)
    if kind not in ("E19", "E21", "MANUAL"):
        return noop("RETURN_NOT_A_CANDIDATE")
    row = {"E19": "E19", "E21": "E21", "MANUAL": "E23"}[kind]
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    blocked = start_blocker(snap, labels, xl, v, cfg, row)
    if blocked:
        return noop(blocked)
    if not human_quiet(snap, cfg, now):
        return noop(f"{row}_WAIT_QUIET")
    leftover = frozenset({labels.awaiting}) & snap.label_ids
    if kind == "MANUAL":
        return put_back("E23", "E23_MANUAL_ONLY_BACK", xl.manual_only, "E23_MANUAL_ONLY_BACK", leftover)
    d2 = _is_d2(snap, labels, xl, eprompts, cfg)
    e2c = not d2 and _is_e2_continuation(snap, labels, xl, eprompts, cfg)
    gate = type_gate(snap, labels, xl, cfg, count_rule=d2 or e2c)
    if gate is not None:
        return gate
    if d2 or e2c:
        # D-35: the first start after a needs_human before any run: E1's checks, implementing, and no comment is
        # asked for. After a stage-1 needs_human there is no request (D-2); after E2's own needs_human the
        # person's request goes into the prompt.
        if running >= cfg.execution_concurrency:
            return noop("E19_LIMIT")
        return ExecDecision(
            row="E19",
            reason="E19_D2_FIRST_START" if d2 else "E19_E2_FIRST_START",
            add=frozenset({xl.implementing}),
            remove=leftover,
            prompt=("implement", v.ctx_implement(requests=v.requests() if e2c else ())),
        )
    info = _return_info(v)
    if info is None:
        return noop(f"{row}_NO_STOP")
    sc = _context(v, info)
    if sc.signal == "MANUAL":  # a failed swap or a GitHub error between pixi-manual-only and this removal
        return put_back("E23", "E23_MANUAL_ONLY_BACK", xl.manual_only, "E23_MANUAL_ONLY_BACK", leftover)
    pr_url, ref, pr = _pr_of(v, gh)
    if pr is not None and pr.merged:
        # D-36 (V10): the pull request is merged already, so there is nothing to implement, review or fix, and no
        # comment is needed. Take pixi-execute off like E20 (and a left-over stage-1 awaiting-approval); a person
        # restarts it.
        # D-50, K8: when the commit that was merged is not the one the review judged, pixi-would-merge goes with them, and
        # the line mi_issue_forge_merge_seen writes both commits.
        stale, fields = observed_merge(v, pr, pr_url)
        return ExecDecision(
            row=row, reason=f"{row}_PR_MERGED", remove=frozenset({xl.execute}) | leftover | stale,
            log_event="mi_issue_forge_merge_seen", log=fields,
        )
    if row == "E21" and pr is not None and pr.state == "open":
        judged = _judged_head(v, sc)
        if judged and pr.head_sha != judged:
            # D-44: someone pushed after the review, so the plain removal cannot say what the person wants.
            return put_back(
                "E21", "E21_HEAD_MOVED", xl.awaiting_merge, "E21_HEAD_MOVED", leftover,
                pr=pr_label(ref, pr_url), judged=judged[:7], head=pr.head_sha[:7],
            )
    if not v.requests():
        code = f"{row}_NEEDS_COMMENT"
        return put_back(row, code, info.removed, code, leftover, label=label_name(xl, info.removed))
    # DECISION (BER-980 E19 redesign): the send-back a GitHub error (or a type label) held up is carried; a stop that
    # is only a failed swap out of pixi-awaiting-merge (E6_SWAP_CHECK_FAILED) is not: the person asked for a step, not
    # for the once-per-issue send-back, and guessing it would be D-42 (D-39, D-42, D-60).
    carried = row == "E19" and sc.signal == "E21" and _held_up_send_back(v, info)
    if (row == "E21" or carried) and v.sent_back_at is not None:
        return replace(manual_only(row, f"{row}_MANUAL_ONLY", xl), remove=leftover)  # the one send-back is used
    if row == "E21" or carried or sc.code == BUDGET_STOP_CODE:
        if running >= cfg.execution_concurrency:
            return noop(f"{row}_LIMIT")
        # E21, the same send-back through a GitHub error, and the answer to the stop of the rounds (M3): a fix of the
        # open pull request with +EXTRA_ROUNDS once per issue; a pull request that is no longer open is implemented
        # again.
        step, ctx, work = _step_prompt(v, "fix", pr_url, pr)
        return ExecDecision(
            row=row, reason=f"{row}_TO_{TARGET_NAME[step]}", add=frozenset({work}),
            remove=leftover | stale_would_merge(v),  # D-50: a send-back makes the "would merge" judgement stale
            send_back=True, prompt=(step, ctx),
        )
    return _continue_stop(v, sc, row, running, leftover, pr_url, pr, gh)


def _held_up_send_back(v: ExecView, info: _Return) -> bool:
    """True when the needs_human a person took off was the program's stop on a GitHub error or on the type gate:
    only then the removal carries the send-back of an earlier pixi-awaiting-merge removal (D-39). Any other put-back
    that the look-through reads past (a failed swap out of pixi-awaiting-merge, D-40) is not a send-back (D-42)."""
    owner = _gate_owner(v.timeline, info.removal)
    code = None if owner is None else program_comment_after(v.snap, owner.entry, v.cfg)
    return code in GITHUB_STOP_CODES or code in TYPE_GATE_STOP_CODES


def _continue_stop(
    v: ExecView,
    sc: StopContext,
    row: str,
    running: int,
    leftover: frozenset[str],
    pr_url: str | None,
    pr: PullRequest | None,
    gh: GhView | None,
) -> ExecDecision:
    """The continuation of the stop that a person answered with a comment (the table of D-27)."""
    xl = v.xl
    p = sc.prompt
    code = sc.code if sc.code is not None else _legacy_action(v, sc)
    step = sc.step or (p.kind if p is not None else None) or "implement"
    if code == "REVIEW_METHOD_UNREADABLE":
        step = "pr_review"  # D-70: the review that could not start (no review prompt was posted): it is the step that stopped
    elif code == "REPLY_FORMAT_UNREADABLE":
        # the prompt that could not be posted is the step that stopped: the comment names it ({step}), and the working
        # label the stop took off may be the one of the step before
        step = STEP_OF_WORD.get(sc.fields.get("step", ""), step)
    stopped = _stop_line(v, sc, code, step)
    action = "same"
    round_: int | None = None
    reply = _readable_reply(v, p)
    if (
        code == "E7_GATE_NEEDS_HUMAN" and p is not None and p.kind == "pr_review" and p is v.p
        and isinstance(reply, ReviewReply) and reply.verdict == "Approve"
        and pr is not None and pr.state == "open" and p.meta.head_sha and pr.head_sha == p.meta.head_sha
    ):
        # BER-985 (away decision 3): the stop after the third failure of the merge gate, after a review that approved, and
        # the head did not move. The comment does not say why the gate stopped, so the gate is read again and the step that
        # can fix the failure runs (``exec_logic._gate_continue``): a fix for a conflict or a red CI, the review for a Risk
        # basis, the merge when it passes now, a wait while CI runs, a person (E8) for what Pixi cannot fix. A moved head
        # (the person pushed) falls through to the review below, under the next review number. A stop after a fix that
        # pushed nothing (E13_GATE_NO_COMMIT) has a fix prompt and keeps the same fix, the same number.
        action = "continue"
    elif (
        code in UPDATE_STOP_CODES and p is not None and p.kind == "pr_review" and p is v.p
        and isinstance(reply, ReviewReply) and reply.verdict == "Approve" and pr is not None and pr.state == "open"
    ):
        # BER-985 D-90: the stop of the branch update (the limit was reached, or GitHub refused the update). The person's answer
        # starts the update count again (``person_boundary``) and the merge conditions are read again from the same approval:
        # the update, the new review, the merge or a wait, whichever the pull request needs now.
        action = "continue"
    elif code in RECHECK_PERSON:
        action = "person"
    elif code == "E4_NO_PR":
        step = "implement"  # M2: the third bad pull request link: Pixi implements again, with the comment
    elif code == "E24_PR_NOT_OPEN":
        step = STEP_OF_WORD.get(sc.fields.get("step", ""), step)
    elif code in GITHUB_STOP_CODES:
        put_on = _work_label_added_at(v, sc)
        if p is not None and put_on is not None and put_on < p.created_at and reply is not None:
            action = "technical"  # the stop came after the reply was read; before it, the prompt was not built
    elif code in ("E26_PIXI_IN_PR", "RECHECK") and reply is not None and p is v.p:
        action = "technical"
    elif code == "E12_NEEDS_HUMAN":
        step = "pr_review"
    elif p is not None and p.kind == "fix" and step == "fix":
        round_ = p.meta.round  # E5, E15 or a stop with no reason: the same fix, the same number (D-34)
    elif p is not None and p.kind == "pr_review" and step == "pr_review" and p is v.p and reply is None:
        # E15: the review's session ended but its reply could not be read. ``reviews_done`` counts that review, so the
        # default would number the next one on; the person's answer runs the same review number again (D-30, D-33).
        round_ = p.meta.round
    if isinstance(reply, (ImplementReply, FixReply)) and reply.needs_human is not None:
        action = "same"  # Pixi asked for a person: a question has no result to decide again
    if action != "same" and pr_url is not None and (pr is None or pr.state != "open"):
        action, step = "same", "implement"  # a pull request that is closed or gone is a new one (as before)
    if action != "same":
        if reply is None or p is None or p is not v.p:
            action = "same"
        else:
            work = _work_label(xl, p.kind)
            d = decide_reply(v, work, p, gh, recheck=action, wait_since=github_wait_since(v))  # type: ignore[arg-type]
            return _adopt(d, work, leftover, stopped, running, row, v)
    if running >= v.cfg.execution_concurrency:
        return noop(f"{row}_LIMIT")
    step, ctx, work = _step_prompt(v, step, pr_url, pr, round_ if step in ("fix", "pr_review") else None)
    return ExecDecision(
        row=row, reason=f"{row}_TO_{TARGET_NAME[step]}", add=frozenset({work}), remove=leftover,
        prompt=(step, _with_stop(ctx, stopped)),
    )


CLOSED_STATE_TYPES = frozenset({"completed", "canceled", "duplicate"})


def _closed_by_a_person(snap: IssueSnapshot, xl: ExecLabels, cfg: Config) -> bool:
    """pixi-execute on an issue with no working or gate label that a person moved to Done, Canceled or Duplicate:
    the issue the in-progress E18 cannot see because no working label is left on it."""
    if xl.execute not in snap.label_ids or snap.label_ids & xl.selected or snap.state_type not in CLOSED_STATE_TYPES:
        return False
    move = next((e for e in reversed(snap.history) if e.to_state_type == snap.state_type), None)
    return move is not None and actor_of(move, cfg) == "human"


def decide_exec_start(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
    now: datetime,
    running: int,
    gh: GhView | None = None,
) -> ExecDecision:
    """The decision for a candidate (no stage-2 flow label, pixi-execute on): E1/E2 or E19/E21/E23.

    DECISION (BER-980 E19 redesign, user 2026-10-20): an issue with pixi-execute and no working or gate label that a
    person closed (Done, Canceled, Duplicate) loses pixi-execute too, and keeps a final label (M4, D-48)."""
    if _closed_by_a_person(snap, xl, cfg):
        # DECISION (BER-985, owner 2026-10-21, D-59): a stale pixi-would-merge goes with pixi-execute, as in the in-progress E18.
        remove = {xl.execute}
        if xl.would_merge is not None and xl.would_merge in snap.label_ids:
            remove.add(xl.would_merge)
        return ExecDecision(row="E18", reason="E18_CLOSED_EXECUTE_OFF", remove=frozenset(remove))
    kind = exec_start_kind(snap, labels, xl, eprompts, cfg)
    if kind is None:
        return noop("NOT_A_CANDIDATE")
    if kind == "new":
        return decide_exec_new(snap, labels, xl, eprompts, cfg, now, running)
    return decide_exec_returning(snap, labels, xl, eprompts, cfg, now, running, gh)
