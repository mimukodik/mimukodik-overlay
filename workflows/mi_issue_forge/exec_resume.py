"""The starts of the stage-2 (execution) modules of mi-issue-forge (BER-980): E1, E2 (a first start), E19 (a person took
pixi-needs-human off), E21 (a person took pixi-awaiting-merge off), and the label swap of a stopped issue. No I/O,
no clock.

The decisions moved here from ``exec_logic`` with their behaviour unchanged. ``StopContext``, ``stop_context``,
``put_back`` and ``decide_label_swap`` are the interface of the E19 redesign: skeletons that give today's
behaviour (``stop_context`` finds nothing, ``decide_label_swap`` is today's E6), which the S5b slice fills in.

Import direction: ``exec_resume`` -> ``exec_logic`` -> ``exec_timeline`` -> ``exec_base``. ``exec_logic`` calls
``decide_label_swap`` through a function-level import.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from mi_issue_forge.config import Config
from mi_issue_forge.exec_base import (
    BUDGET_STOP_CODE,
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
    gh_view,
    manual_only,
    noop,
    pr_label,
    start_blocker,
    type_gate,
)
from mi_issue_forge.exec_prompts import ExecContext, finding_line
from mi_issue_forge.exec_timeline import (
    _carried_send_back,
    _gate_owner,
    flow_ids,
    flow_timeline,
    program_comment_after,
    returning_event,
)
from mi_issue_forge.github import PullRequest
from mi_issue_forge.logic import HistoryEntry, IssueSnapshot, Labels

# --- the stop a person is answering (BER-980 K1; skeleton) ----------------------------------------------


@dataclass(frozen=True)
class StopContext:
    """What the program stopped on, read back from its own history: the stop a person answers with a comment and a
    label change (BER-980 K1). SKELETON (S0): ``stop_context`` returns None everywhere until the S5b slice fills it."""

    gate: HistoryEntry  # the program's original stopping write (needs_human / awaiting_merge / manual_only)
    label: str  # the id of the gate label
    step: str | None  # implement | pr_review | fix: the working label taken off at the stop; None = before the first start
    code: str | None  # the code of the program comment after the gate (``exec_comment_code``), None when there is none
    fields: Mapping[str, str]  # the fields read back from the first line of that comment (E24 {step}, {state})
    prompt: ExecPrompt | None  # the newest prompt of the step before the gate (its reply caused the stop)
    prerun: bool  # E2 / E1_TYPE_LABEL / D-2: a stop before the first start
    signal: str  # "E19" | "E21" | "MANUAL" | "D2": the kind of the person's removal


def stop_context(v: ExecView) -> StopContext | None:
    """The stop the issue is waiting to continue from, or None. SKELETON (S0): always None."""
    return None


def put_back(
    row: str, reason: str, label: str, code: str, leftover: frozenset[str] = frozenset(), /, **params: str
) -> ExecDecision:
    """BER-980 K7 (D-39, D-44, D-46): put the gate ``label`` (an id) back with the comment ``code`` and no prompt, and
    take ``leftover`` off. The program asks the person for what is missing instead of guessing. The parameters are
    positional-only, so ``params`` can carry a ``label`` of its own: the label's name in the comment text."""
    return ExecDecision(row=row, reason=reason, add=frozenset({label}), remove=leftover, comment=(code, params))


def decide_label_swap(v: ExecView, current: str, gh: GhView | None) -> ExecDecision:
    """BER-980 D-40: a person put the working label ``current`` on an issue the program had stopped. SKELETON (S0):
    today's E6, the prompt of the label; the S5b slice adds the checks (quiet time, comment, the step's rules)."""
    return build_label_prompt(v, current, gh, "E6", "E6_NO_PROMPT_SINCE_LABEL")


# --- E1, E2, E19, E21: starts ---------------------------------------------------------------------


def exec_start_kind(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> str | None:
    """"new" (E1, E2), "E19", "E21" or None for an issue that carries pixi-execute and no stage-2 flow
    label. A person taking a gate label off makes it returning, when the gate label was the newest
    flow event of either stage (a stage-1 write after it hides an old removal)."""
    if xl.execute not in snap.label_ids or snap.label_ids & xl.flow:
        return None
    timeline = flow_timeline(snap, labels, xl, eprompts, cfg)
    if timeline:
        kind = returning_event(timeline, len(timeline) - 1, labels, xl)
        if kind in ("E19", "E21"):
            return kind
        if kind == "D2":
            return "E19"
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
    """A necessary condition of E19 and E21, from the history alone: the newest flow event is a person
    taking pixi-needs-human or pixi-awaiting-merge off. A started issue that fails it cannot start."""
    ids = flow_ids(labels, xl)
    events = [e for e in history if (e.added | e.removed) & ids]
    return bool(events) and actor_of(events[-1], cfg) == "human" and bool(events[-1].removed & {xl.needs_human, xl.awaiting_merge})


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
    no candidate until a person puts pixi-execute on again: that is a new E1, the rounds start from zero."""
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
        prompt=("implement", ExecContext(kind="implement")),
    )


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
    """E19 (a person took the stage-2 needs_human off) and E21 (took awaiting_merge off). The target is
    read from the pull request on GitHub; a send-back adds ``EXTRA_ROUNDS`` once per issue."""
    kind = exec_start_kind(snap, labels, xl, eprompts, cfg)
    if kind not in ("E19", "E21"):
        return noop("RETURN_NOT_A_CANDIDATE")
    row = kind
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    blocked = start_blocker(snap, labels, xl, v, cfg, row)
    if blocked:
        return noop(blocked)
    d2 = _is_d2(snap, labels, xl, eprompts, cfg)
    e2c = not d2 and _is_e2_continuation(snap, labels, xl, eprompts, cfg)
    gate = type_gate(snap, labels, xl, cfg, count_rule=d2 or e2c)
    if gate is not None:
        return gate
    leftover = frozenset({labels.awaiting}) & snap.label_ids
    if d2 or e2c:
        # The first start after a needs_human: E1's checks, implementing. After a stage-1 needs_human
        # there is no request (D-2); after E2's own needs_human the person's request goes into the prompt.
        if running >= cfg.execution_concurrency:
            return noop("E19_LIMIT")
        return ExecDecision(
            row="E19",
            reason="E19_D2_FIRST_START" if d2 else "E19_E2_FIRST_START",
            add=frozenset({xl.implementing}),
            remove=leftover,
            prompt=("implement", ExecContext(kind="implement", requests=v.requests() if e2c else ())),
        )
    sb = v.sent_back_at
    if row == "E21" and sb is not None:
        return manual_only("E21", "E21_MANUAL_ONLY", xl)
    if running >= cfg.execution_concurrency:
        return noop(f"{row}_LIMIT")
    # M3: an E19 after the budget stop of E10 (or of this very rule) is the person's send-back (+EXTRA_ROUNDS).
    owner = _gate_owner(v.timeline, len(v.timeline) - 1)
    budget_stop = (
        row == "E19" and owner is not None and program_comment_after(snap, owner.entry, cfg) == BUDGET_STOP_CODE
    )
    # DECISION (BER-980 (c), user 2026-10-20): an E19 that continues a send-back which only a GitHub error
    # (E25_*) stopped before the fix prompt is that send-back: it counts like E21 (a SENT_BACK comment, +EXTRA_ROUNDS).
    carried = False
    if row == "E19" and owner is not None:
        owner_i = next(j for j, f in enumerate(v.timeline) if f is owner)
        carried = _carried_send_back(snap, v.timeline, owner_i, xl, labels, cfg) is not None
    if carried and sb is not None:
        return manual_only("E19", "E19_MANUAL_ONLY", xl)  # the one send-back is used, like E21_MANUAL_ONLY
    send_back = row == "E21" or budget_stop or carried
    pr_url = v.pr_url()
    ref = parse_pr_url(pr_url, cfg)
    pr: PullRequest | None = None
    if ref is not None:
        pr = gh_view(gh, ref).pr
    if pr is not None and pr.merged:
        # V10: the pull request is merged already, so there is nothing to implement, review or fix. Take
        # pixi-execute off like E20 (and a left-over stage-1 awaiting-approval); a person restarts it.
        return ExecDecision(row=row, reason=f"{row}_PR_MERGED", remove=frozenset({xl.execute}) | leftover)
    if pr is None or pr.state != "open":
        target = "implementing"
    elif row == "E19" and v.fix_awaits_review() and program_comment_after(snap, owner.entry, cfg) == "E4_PR_CHECK":
        # DECISION (BER-980 (b), user 2026-10-20): the PR check failed after a fix (E4) and a person fixed the
        # pull request: the next step is the review of that fix, not a new fix and not a round.
        target = "code_review"
    elif row == "E21" or carried or v.reviewed(pr_url or ""):
        target = "fixing"
    else:
        target = "code_review"
    if row == "E19" and not send_back and target == "fixing" and v.rounds_used + 1 > v.budget:
        # M3: the continuation's next step is a fix beyond the budget: like E10 / E11. No send-back yet ->
        # pixi-needs-human (one send-back gives +EXTRA_ROUNDS); else pixi-manual-only.
        if sb is None:
            assert pr_url is not None
            lines = "\n".join(finding_line(f) for f in v.ledger(pr_url).open_blocking)
            return ExecDecision(
                row="E19",
                reason="E19_ROUNDS_SEND_BACK_LEFT",
                add=frozenset({xl.needs_human}),
                remove=leftover,
                comment=(
                    BUDGET_STOP_CODE,
                    {"pr": pr_label(ref, pr_url), "rounds": v.rounds_used, "findings": lines, "extra": cfg.extra_rounds},
                ),
            )
        return replace(manual_only("E19", "E19_MANUAL_ONLY", xl), remove=leftover)
    if target == "implementing":
        prompt = ("implement", v.ctx_implement())
        add = xl.implementing
    elif target == "code_review":
        assert pr is not None and pr_url is not None
        prompt = ("pr_review", v.ctx_review(pr_url, pr))
        add = xl.code_review
    else:
        assert pr_url is not None
        ctx = v.ctx_fix(pr_url)
        prompt = ("fix", ctx)
        add = xl.fixing
    return ExecDecision(
        row=row,
        reason=f"{row}_TO_{target.upper()}",
        add=frozenset({add}),
        remove=leftover,
        send_back=send_back,
        prompt=prompt,
    )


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
    """The decision for a candidate (no stage-2 flow label, pixi-execute on): E1/E2 or E19/E21."""
    kind = exec_start_kind(snap, labels, xl, eprompts, cfg)
    if kind is None:
        return noop("NOT_A_CANDIDATE")
    if kind == "new":
        return decide_exec_new(snap, labels, xl, eprompts, cfg, now, running)
    return decide_exec_returning(snap, labels, xl, eprompts, cfg, now, running, gh)

