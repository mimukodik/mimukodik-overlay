"""The flow timeline of the stage-2 (execution) modules of mi-issue-forge (BER-980): what the history of an issue
says about its pixi-flow labels, and what is read back from it (the latest E1, the send-back, the requests of a
person). No I/O, no clock.

The functions moved here from ``exec_logic`` with their behaviour unchanged; ``requests_of``,
``send_back_missing`` and ``sent_back_at_of`` are the bodies of ``ExecView.requests()``, of the E6 repair check
and of ``ExecView.sent_back_at``, which stay one-line delegations there. Import direction:
``exec_resume`` -> ``exec_logic`` -> ``exec_timeline`` -> ``exec_base``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from mi_issue_forge.config import Config
from mi_issue_forge.exec_base import (
    BUDGET_STOP_CODE,
    GITHUB_STOP_CODES,
    START_STATE_TYPES,
    ExecLabels,
    ExecPrompt,
    actor_of,
)
from mi_issue_forge.exec_prompts import Request, exec_comment_code, is_sent_back
from mi_issue_forge.logic import Comment, HistoryEntry, IssueSnapshot, Labels


def _utc_date(t: datetime) -> str:
    return t.astimezone(timezone.utc).date().isoformat()


# --- history helpers (spec 02, Részletek, Átvétel and Szabályok) ---------------------------------


def flow_ids(labels: Labels, xl: ExecLabels) -> frozenset[str]:
    """Stage-1 and stage-2 pixi-flow ids (``needs_human`` is in both)."""
    return labels.flow | xl.flow


def program_comment_of(snap: IssueSnapshot, entry: HistoryEntry, cfg: Config) -> Comment | None:
    """The first program comment written after the history ``entry`` and before the next label change that
    ``exec_comment_code`` recognises, or None. A stage-2 label write comes first and its comment right after
    it, so this reads back which comment a gate label was written with (and what it said)."""
    later = [e.created_at for e in snap.history if e.created_at > entry.created_at and (e.added | e.removed)]
    until = min(later) if later else None
    for c in sorted(snap.comments, key=lambda c: c.created_at):
        if c.parent_id is not None or c.user_id not in cfg.program_actor_ids or c.created_at < entry.created_at:
            continue
        if until is not None and c.created_at > until:
            break
        if exec_comment_code(c.body) is not None:
            return c
    return None


def program_comment_after(snap: IssueSnapshot, entry: HistoryEntry, cfg: Config) -> str | None:
    """The code (``exec_prompts.exec_comment_code``) of the first program comment written after the history
    ``entry`` and before the next label change, or None (``program_comment_of``). The E10 / M3 stop
    (``BUDGET_STOP_CODE``) and an E25 stop are read back through it. The program stores nothing else."""
    c = program_comment_of(snap, entry, cfg)
    return exec_comment_code(c.body) if c is not None else None


def flow_events(snap: IssueSnapshot, labels: Labels, xl: ExecLabels) -> list[HistoryEntry]:
    """History entries that add or remove any pixi-flow label of either stage, oldest first."""
    ids = flow_ids(labels, xl)
    return [e for e in snap.history if (e.added | e.removed) & ids]


@dataclass(frozen=True)
class FlowEvent:
    """A history entry that adds or removes a pixi-flow label of either stage, classified.

    ``stage2`` is true for a stage-2 program flow write: the program touched a stage-2 flow label other
    than the shared ``needs_human``, or touched ``needs_human`` with a stage-2 prompt written since the
    stage-2 labels were last all off, or added ``needs_human`` while the issue carried pixi-execute in
    an unstarted or started state (the E2 and E1_TYPE_LABEL writes, which come before any prompt). A
    stage-1 needs_human, written in Triage, is not stage 2's, even on an issue that ran stage 2 before.

    ``prerun`` marks the last kind: a stage-2 needs_human write with no stage-2 prompt before it (E2).
    A person taking it off is the E19 continuation of an issue that never ran."""

    entry: HistoryEntry
    actor: str  # program | pixi | human
    stage2: bool
    prerun: bool = False


def flow_timeline(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> list[FlowEvent]:
    ids = flow_ids(labels, xl)
    held: set[str] = set()
    boundary = datetime.min.replace(tzinfo=timezone.utc)  # when the stage-2 labels were last all off
    # The state type and the pixi-execute label as the history shows them, to tell an E2 write (execute
    # on, Todo or In Progress) from a stage-1 write (Triage). No state entry at all: the state never
    # changed. A first state entry without a "from" type leaves it unknown, which counts as not stage 2.
    state: str | None = next((e.from_state_type for e in snap.history if e.to_state_type), None)
    if state is None and not any(e.to_state_type for e in snap.history):
        state = snap.state_type
    touching = next((e for e in snap.history if xl.execute in (e.added | e.removed)), None)
    execute_on = xl.execute in snap.label_ids if touching is None else xl.execute in touching.removed
    out: list[FlowEvent] = []
    for e in snap.history:
        if e.to_state_type:
            state = e.to_state_type
        execute_on = (execute_on and xl.execute not in e.removed) or xl.execute in e.added
        if not (e.added | e.removed) & ids:
            continue
        actor = actor_of(e, cfg)
        touched = (e.added | e.removed) & xl.flow
        stage2 = prerun = False
        if actor == "program" and touched:
            has_prompt = any(boundary < p.created_at <= e.at for p in eprompts)
            pre = bool(
                xl.needs_human in e.added
                and not touched - {xl.needs_human}
                and execute_on
                and state in START_STATE_TYPES
            )
            stage2 = bool(touched - {xl.needs_human}) or has_prompt or pre
            # An E25 stop on a start candidate (E19 / E21 hit a GitHub answer) and the M3 budget stop (E19 / E21
            # whose next step is a fix over the budget) are needs_human writes with no prompt before them too,
            # but they are not an E2: the removal of the first is a plain E19, the rounds go on; the removal of
            # the second is the send-back.
            #
            # DECISION (BER-980 E19 redesign, user 2026-10-20): a write on an issue that already ran does not make
            # the next removal a first start, so the counters stay (D-41). The write is a "prerun" (an E2 before
            # any start) when no prompt was written since the labels were last all off: they went off in some other
            # way (E17, E16, E20, a first approval) or the previous event is a person removing a stage-1 left-over
            # needs_human (D-2). A write that follows a person answering a stop of a run (E19, E21: the type
            # label or Research came up on the return) inherits what that stop was: the E2 of a run work is no
            # first start. Before D-41 the "all labels off" boundary made it one and reset the rounds and the ledger.
            prerun = False
            if pre and program_comment_after(snap, e, cfg) not in (*GITHUB_STOP_CODES, BUDGET_STOP_CODE):
                previous = returning_event(out, len(out) - 1, labels, xl) if out else None
                if previous is None or previous == "D2":
                    prerun = not has_prompt
                else:
                    owner = _gate_owner(out, len(out) - 1)
                    prerun = owner is not None and owner.prerun
        out.append(FlowEvent(e, actor, stage2, prerun))
        held = (held - e.removed) | (e.added & xl.flow)
        if not held:
            boundary = e.at
    return out


def human_after(snap: IssueSnapshot, t: datetime, cfg: Config) -> list[HistoryEntry]:
    """Entries after ``t`` by a human. No actor at all (Linear automation, the GitHub integration's
    botActor) counts as human, as in stage 1."""
    return [e for e in snap.history if e.at > t and actor_of(e, cfg) == "human"]


def returning_event(timeline: Sequence[FlowEvent], i: int, labels: Labels, xl: ExecLabels) -> str | None:
    """What flow event ``timeline[i]`` is, when it is a person taking a gate label off:

    "E19" (the needs_human of stage 2), "E21" (awaiting_merge), "MANUAL" (manual_only, taken off alone: D-46),
    "D2" (a stage-1 needs_human, left over, that a person removes: the first start, D-2), or None. The removed
    label's owner is the newest program flow write before the event.

    DECISION (BER-980 E19 redesign, user 2026-10-20): a person who takes pixi-manual-only off and leaves
    pixi-execute on gives the issue back to the program, which puts the label back and asks which way to go
    (D-46). Taking pixi-execute off with it is no such removal: that is the restart from the beginning."""
    fe = timeline[i]
    e = fe.entry
    if fe.actor != "human":
        return None
    if xl.awaiting_merge in e.removed and not e.added & (labels.flow | xl.flow):
        return "E21"
    if xl.manual_only in e.removed and xl.needs_human not in e.removed and not e.added & (labels.flow | xl.flow):
        return None if xl.execute in e.removed else "MANUAL"
    if xl.needs_human not in e.removed or e.added & (labels.flow | xl.flow):
        return None
    for prev in reversed(timeline[:i]):
        if prev.actor != "program":
            continue
        if prev.stage2:
            return "E19"
        if xl.needs_human in prev.entry.added:
            return "D2"
        return None
    return None


def _gate_owner(timeline: Sequence[FlowEvent], i: int) -> FlowEvent | None:
    """The newest program flow write before ``timeline[i]``: the owner of the label a person removes."""
    return next((prev for prev in reversed(timeline[:i]) if prev.actor == "program"), None)


# The codes of the program's own writes that put a gate label back (or on again) without any step having run since
# the person's removal: the stop a person answers stays the earlier one (BER-980 K1, the look-through).
RESERVED_STOP_CODES = frozenset(
    {
        *GITHUB_STOP_CODES,  # E25 on a start candidate, or on the build of a step's prompt
        "E19_NEEDS_COMMENT",
        "E21_NEEDS_COMMENT",
        "E21_HEAD_MOVED",
        "E23_MANUAL_ONLY_BACK",
        "E6_SWAP_NEEDS_COMMENT",
        "E6_SWAP_CHECK_FAILED",
        "E1_TYPE_LABEL",  # E1 / E2 checks on the return
        "E2_RESEARCH",
        "E4_PR_CHECK",  # the failed recheck of the pull request, without Pixi
        "E4_PR_CHECK_AFTER_FIX",
    }
)


def gate_ids(xl: ExecLabels) -> frozenset[str]:
    """The labels a person answers: needs_human, awaiting_merge and manual_only."""
    return xl.gates | {xl.manual_only}


def stop_origin(
    snap: IssueSnapshot,
    timeline: Sequence[FlowEvent],
    i: int,
    xl: ExecLabels,
    cfg: Config,
    prompts: Sequence[ExecPrompt],
    *,
    through_working: bool = False,
) -> int:
    """BER-980 K1: the index of the stop a person answers, given the program's gate write ``timeline[i]``.

    DECISION (BER-980 E19 redesign, user 2026-10-20): when the write only puts a gate label back or on again after a
    person took one off (``RESERVED_STOP_CODES``), and no prompt was written between the removal and the write,
    the stop that the person answers is the earlier one: the look-through, repeated while it holds (D-27).
    ``through_working`` also looks through the program's own write of a working label that no prompt followed (the
    send-back whose prompt build hit a GitHub error): only the requests are counted over it, the step is not."""
    gates = gate_ids(xl)
    while 0 < i < len(timeline):
        fe = timeline[i]
        if fe.actor != "program" or not fe.entry.added & gates:
            break
        if program_comment_after(snap, fe.entry, cfg) not in RESERVED_STOP_CODES:
            break
        j = i - 1
        if through_working and j > 0:
            wl = timeline[j]
            if wl.actor == "program" and wl.entry.added & xl.working and not wl.entry.added & gates:
                j -= 1  # the working-label write between the person's removal and the stop
        prev = timeline[j]
        if prev.actor != "human" or not prev.entry.removed & gates:
            break
        if any(prev.entry.at < p.created_at <= fe.entry.at for p in prompts):
            break  # a step ran in between: the write is a new stop
        owner = _gate_owner(timeline, j)
        if owner is None or not owner.entry.added & gates:
            break
        i = next(k for k, f in enumerate(timeline) if f is owner)
    return i


def _carried_send_back(
    snap: IssueSnapshot,
    timeline: Sequence[FlowEvent],
    i: int,
    xl: ExecLabels,
    labels: Labels,
    cfg: Config,
    *,
    through_label: Sequence[ExecPrompt] | None = None,
) -> HistoryEntry | None:
    """BER-980 (c): ``timeline[i]`` is the program's needs_human write; return the ``pixi-awaiting-merge`` write
    whose removal by a person (E21, the send-back) it carries over, or None.

    A person sent the pull request back (a comment, then took awaiting_merge off) and the program stopped before
    the fix prompt was posted, only because of a GitHub error: the stage-2 needs_human with an ``E25_GITHUB_*``
    comment. A person who fixes that and takes it off continues the send-back, so the request is counted from
    the send-back and the send-back counts. Repeated GitHub stops (each removed by a person) are looked through.
    Read from the history and the comments the round already has; nothing is stored.

    ``through_label`` (the stage-2 prompts; None = off) also looks through the program's own write of the working
    label that follows the person's E21 when no prompt was posted after it (the SENT_BACK comment is posted, the
    prompt was not, and the next round's E6 stopped on a GitHub error). That case only carries the request and
    the header: the send-back is already counted, so the decisions leave it off."""
    while 0 < i < len(timeline):
        fe = timeline[i]
        if not (
            fe.actor == "program"
            and xl.needs_human in fe.entry.added
            and program_comment_after(snap, fe.entry, cfg) in GITHUB_STOP_CODES
        ):
            return None
        j = i - 1
        if through_label is not None and j > 0:
            wl = timeline[j]
            if (
                wl.actor == "program"
                and wl.entry.added & xl.working
                and not any(p.created_at > wl.entry.at for p in through_label)
            ):
                j -= 1  # the program's working-label write between the person's E21 and the GitHub stop
        kind = returning_event(timeline, j, labels, xl)
        if j != i - 1 and kind != "E21":
            return None
        owner = _gate_owner(timeline, j)
        if owner is None:
            return None
        if kind == "E21":
            return owner.entry if xl.awaiting_merge in owner.entry.added else None
        if kind != "E19":
            return None
        i = next(k for k, f in enumerate(timeline) if f is owner)
    return None


def _latest_e1_origin(
    timeline: Sequence[FlowEvent], xl: ExecLabels, labels: Labels
) -> tuple[datetime | None, HistoryEntry | None]:
    """The start of the newest E1 and, when that start continued an E2 (a person took the E2's
    needs_human off and the run began), the E2's needs_human write: the request is counted from it."""
    held: set[str] = set()
    best: datetime | None = None
    origin: HistoryEntry | None = None
    for i, fe in enumerate(timeline):
        e = fe.entry
        before = set(held)
        held = (held - e.removed) | (e.added & xl.flow)
        if before or fe.actor != "program" or not (e.added & xl.working):
            continue
        gate: HistoryEntry | None = None
        if i > 0:
            kind = returning_event(timeline, i - 1, labels, xl)
            owner = _gate_owner(timeline, i - 1)
            if kind == "E19" and owner is not None and owner.prerun:
                gate = owner.entry  # E2, then a person: the first start of the issue, with the request
            elif kind in ("E19", "E21"):
                continue
        best, origin = e.created_at, gate
    return best, origin


def _latest_e1(timeline: Sequence[FlowEvent], xl: ExecLabels, labels: Labels) -> datetime | None:
    return _latest_e1_origin(timeline, xl, labels)[0]


def latest_e1_at(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
) -> datetime | None:
    """The start of the newest E1: a program entry that put a working label on an issue with no stage-2
    flow label, and does not follow a person taking a gate label off. E19 and E21 are not E1s (they
    would reset the rounds), except the D-2 case (a left-over stage-1 needs_human removed), which is
    the first start. A coalesced E1 followed by E3 shows as one entry with the net label, so any
    working label counts. It is the entry's ``createdAt``: the first change of the coalesced run."""
    return _latest_e1(flow_timeline(snap, labels, xl, eprompts, cfg), xl, labels)


def stage2_put_needs_human(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> bool:
    """The program's newest add of needs_human is a stage-2 write. Only that one is taken off by E16 and
    E18; a stage-1 left-over is not touched."""
    for fe in reversed(flow_timeline(snap, labels, xl, eprompts, cfg)):
        if fe.actor == "program" and xl.needs_human in fe.entry.added:
            return fe.stage2
    return False


def exec_owns_needs_human(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> bool:
    """A pixi-needs-human is stage 2's when pixi-execute is on the issue or a stage-2 prompt is on it;
    in Triage only when stage 2 put it there."""
    if xl.needs_human not in snap.label_ids:
        return False
    if snap.state_type == "triage":
        return stage2_put_needs_human(snap, labels, xl, eprompts, cfg)
    # E2 wrote it before any prompt: with pixi-execute taken off since, it is still stage 2's (E16)
    return xl.execute in snap.label_ids or bool(eprompts) or stage2_put_needs_human(snap, labels, xl, eprompts, cfg)


def exec_in_scope(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config
) -> bool:
    """Whether the in-progress pass steps this issue: one of its stage-2 labels is a working or gate
    label, and a needs_human only counts when stage 2 owns it. Finals are never stepped (E23)."""
    held = snap.label_ids & xl.selected
    if not held:
        return False
    if held == {xl.needs_human}:
        return exec_owns_needs_human(snap, labels, xl, eprompts, cfg)
    return True


# --- read back from the timeline: the send-back and the requests --------------------------------------


def sent_back_at_of(snap: IssueSnapshot, cfg: Config, t1: datetime | None) -> datetime | None:
    """The newest send-back comment of the program since the latest E1 (``t1``)."""
    times = [
        c.created_at
        for c in snap.comments
        if c.parent_id is None
        and c.user_id in cfg.program_actor_ids
        and (t1 is None or c.created_at > t1)
        and is_sent_back(c.body)
    ]
    return max(times) if times else None


def requests_of(
    snap: IssueSnapshot,
    timeline: Sequence[FlowEvent],
    xl: ExecLabels,
    labels: Labels,
    cfg: Config,
    all_prompts: Sequence[ExecPrompt],
    t1: datetime | None,
    e2_gate: HistoryEntry | None,
) -> tuple[Request, ...]:
    """Top-level comments of a person since the program's newest stage-2 add of needs_human or
    awaiting_merge after the latest E1, oldest first. A comment without an author (integration,
    synced), and the program's and Pixi's own, are not requests."""
    gates = gate_ids(xl)
    found = next(
        (i for i in range(len(timeline) - 1, -1, -1) if timeline[i].stage2 and timeline[i].entry.added & gates),
        None,
    )
    g = None if found is None else timeline[found].entry
    if found is not None:
        # DECISION (BER-980 E19 redesign, user 2026-10-20): the requests count from the stop the person answers, not
        # from the program's last write: a put-back or a GitHub error between them (E25, the missing comment, the
        # failed swap) does not lose the person's comments, and a send-back that only a GitHub error stopped before
        # the fix prompt still counts from the send-back (D-27, D-37).
        g = timeline[stop_origin(snap, timeline, found, xl, cfg, all_prompts, through_working=True)].entry
    if g is None or (t1 is not None and g.created_at <= t1):
        if e2_gate is None:
            return ()
        g = e2_gate
    excluded = cfg.program_actor_ids | cfg.pixi_user_ids
    # DECISION (BER-980 M2, user 2026-10-20): a send-back (E21, or E19 after the E10 / M3 budget stop)
    # says "Sent back by"; a continuation after any other needs_human says "Answered by".
    sent_back = (
        bool(g.added & {xl.awaiting_merge, xl.manual_only}) or program_comment_after(snap, g, cfg) == BUDGET_STOP_CODE
    )
    return tuple(
        Request(c.user_name or "a person", _utc_date(c.created_at), c.body, sent_back)
        for c in snap.comments
        if c.parent_id is None and c.created_at > g.at and c.user_id is not None and c.user_id not in excluded
    )


def send_back_missing(
    snap: IssueSnapshot,
    timeline: Sequence[FlowEvent],
    xl: ExecLabels,
    labels: Labels,
    cfg: Config,
    current: str,
    sent_back_at: datetime | None,
) -> bool:
    """E6 repair: the label was put on by the program right after a person took off an E10-type
    needs_human or an awaiting_merge, and the send-back comment is not on the issue."""
    add = next((e for e in reversed(snap.history) if current in e.added and actor_of(e, cfg) == "program"), None)
    if add is None:
        return False
    idx = next((i for i, fe in enumerate(timeline) if fe.entry is add), None)
    if idx is None or idx == 0:
        return False
    kind = returning_event(timeline, idx - 1, labels, xl)
    if kind == "E21":
        need = True
    elif kind == "E19":
        # M3: the person removed a needs_human the budget stop (E10 or E19_ROUNDS_SEND_BACK_LEFT) put on
        owner = _gate_owner(timeline, idx - 1)
        need = owner is not None and program_comment_after(snap, owner.entry, cfg) == BUDGET_STOP_CODE
        if owner is not None and not need:
            owner_i = next(j for j, f in enumerate(timeline) if f is owner)
            need = _carried_send_back(snap, timeline, owner_i, xl, labels, cfg) is not None  # (c)
    else:
        return False
    return need and (sent_back_at is None or sent_back_at < add.created_at)
