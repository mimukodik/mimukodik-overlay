"""Pure stage-2 (execution) decisions for mi-issue-forge, transitions E1-E25 (BER-980). No I/O, no clock.

The normative text is the stage-2 part of ``docs/02-allapotgep.md`` (cases 15-26 and the "Részletek"
sheet) of the spec repository, and ``docs/04-specifikacio.md``. This module is the decision half of
the second pass; ``execute.py`` (a later package) reads, calls these functions and writes.

Stage 2 never sets the issue status, so no decision here carries a state change.

Inputs are the stage-1 read models (``IssueSnapshot``, ``HistoryEntry``, ``Comment``, ``Session``) plus
``ExecLabels`` and the stage-2 prompts of the issue (``ExecPrompt``, built by ``exec_prompts_of``).
GitHub data is passed in as a ``GhView``. A decision that needs a pull request the view does not hold
raises ``NeedGitHub`` (the stage-1 ``NeedDuplicateTarget`` pattern): the caller fetches it and calls
again, so these functions stay pure and the number of GitHub calls stays minimal.

The program stores nothing. Rounds, send-back, findings and requests are read back from the history,
the program's own prompt comments and Pixi's replies since the latest E1 (``latest_e1_at``).

Two clocks, as in stage 1: a history entry's time is its ``updatedAt`` (``HistoryEntry.at``); the start
of an E1 is the ``createdAt`` of its entry, so a prompt written right after the label is always later.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any

import mi_issue_forge.merge_gate as mg
from mi_issue_forge.config import Config
from mi_issue_forge.exec_prompts import (
    ASSEMBLY_TEXT,
    CHECK_WORD,
    GITHUB_CAUSES,
    GITHUB_READS,
    NEXT_TEXT,
    PR_CHECK_TEXT,
    ExecContext,
    Finding,
    FixReply,
    ImplementReply,
    PrevFinding,
    PromptMeta,
    Request,
    ReviewReply,
    exec_comment_code,
    finding_line,
    is_sent_back,
    parse_exec_prompt,
    parse_fix_reply,
    parse_implement_reply,
    parse_review_reply,
)
from mi_issue_forge.exec_prompts import exec_prompt_kind
from mi_issue_forge.github import PrFile, PullRequest, Repo, WorkflowRun
from mi_issue_forge.logic import (
    NO_SESSION_ERROR,
    UNFINISHED_STATUSES,
    Comment,
    HistoryEntry,
    IssueSnapshot,
    Labels,
    Prompt,
    Session,
    classify_actor,
    is_run_limit,
    label_set_at,
    no_session_expired,
    session_state,
    step_errors,
)

# --- constants --------------------------------------------------------------------------------

TOO_MANY = "too_many"  # the Session.status stand-in for "more activities than can be read" (E15)
# A human moving the issue into one of these takes it over (E18). Triage is D-5; the others are the
# BER-980 list (completed, canceled, duplicate: closed; backlog). A move to a started or unstarted type
# never counts, whoever makes it: the Linear GitHub automation moves the issue to In Review as the PR
# author or as an integration (real BER-973, MIM-486, MIM-505).
EXEC_TAKEOVER_STATE_TYPES = frozenset({"completed", "canceled", "duplicate", "backlog", "triage"})
# Pixi putting the issue into one of these is an irregular step (E15). Spec 02: Done, Canceled,
# Duplicate or Backlog; In Progress and In Review are allowed. DECISION (BER-980 M4, user 2026-10-20):
# Triage is an illegal move for Pixi too (E15_PIXI_MOVED); a person decides whether to move it back.
PIXI_FORBIDDEN_STATE_TYPES = frozenset({"completed", "canceled", "duplicate", "backlog", "triage"})
START_STATE_TYPES = frozenset({"unstarted", "started"})
CODE_TYPES = ("Bug", "Feature", "Improvement")
RESEARCH = "Research"

EXPECTED_REPLY = {
    "implement": "PR: and Preview:, or Needs human:",
    "pr_review": "Verdict:",
    "fix": "Fixes:, CI: and Preview:, or Needs human:",
}
CI_WAIT_REASONS = {mg.PENDING_CI: "E7_WAIT_CI", mg.PENDING_MERGEABLE: "E7_WAIT_MERGEABLE"}
LEFTOVER_REASON = "no fix has been made for this finding since the review"
# DECISION (BER-980 M3, user 2026-10-20): the comment code that marks "the fix rounds are used up, one
# send-back is left": E10 writes it, and so does the E19 whose next step would be a fix beyond the budget.
# A person removing that needs-human is a send-back (+EXTRA_ROUNDS), recognised by this code.
BUDGET_STOP_CODE = "E10_ROUNDS_SEND_BACK_LEFT"
# DECISION (BER-980 J2 / V12, user 2026-10-20): the comment codes of a GitHub stop (E25). A start candidate
# that carries one is not an E2 first start when a person takes the needs-human off.
GITHUB_STOP_CODES = frozenset({"E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE"})
GATE_STOP_CODE = "E25_GITHUB_UNREADABLE_GATE"
# The word of a prompt kind in a comment (``EXEC_WORDS`` shows it in the language of the text).
STEP_WORD = {"implement": "implement", "pr_review": "review", "fix": "fix"}
NO_PR_CODES = frozenset({"url", "not_found", "no_pr"})  # the E4 failures that mean "no readable pull request"

_PR_URL_CACHE: dict[str, re.Pattern[str]] = {}


# --- labels and read models -----------------------------------------------------------------------


@dataclass(frozen=True)
class ExecLabels:
    """Label ids of stage 2, resolved once per round. ``needs_human`` is the stage-1 label (shared)."""

    implementing: str
    code_review: str
    fixing: str
    awaiting_merge: str
    needs_human: str
    manual_only: str
    auto_merged: str
    execute: str
    post_review: str
    would_merge: str | None = None  # optional: without it the merge-jelzes comment still goes

    @property
    def working(self) -> frozenset[str]:
        return frozenset({self.implementing, self.code_review, self.fixing})

    @property
    def gates(self) -> frozenset[str]:
        return frozenset({self.awaiting_merge, self.needs_human})

    @property
    def finals(self) -> frozenset[str]:
        return frozenset({self.manual_only, self.auto_merged})

    @property
    def flow(self) -> frozenset[str]:
        return self.working | self.gates | self.finals

    @property
    def selected(self) -> frozenset[str]:
        """The labels an in-progress pass steps: the working and the gate labels (never the finals)."""
        return self.working | self.gates

    def kind_of(self, label_id: str) -> str:
        """The prompt kind of a working label."""
        if label_id == self.implementing:
            return "implement"
        if label_id == self.code_review:
            return "pr_review"
        if label_id == self.fixing:
            return "fix"
        raise ValueError("not a working label")


@dataclass(frozen=True)
class ExecPrompt:
    """A stage-2 prompt of the program: the comment, its kind, and the state read back from its body."""

    prompt: Prompt  # kind in EXEC_KINDS
    meta: PromptMeta

    @property
    def kind(self) -> str:
        return self.prompt.kind

    @property
    def created_at(self) -> datetime:
        return self.prompt.created_at

    @property
    def session(self) -> Session | None:
        return self.prompt.session

    @property
    def comment(self) -> Comment:
        return self.prompt.comment


@dataclass(frozen=True)
class GhView:
    """GitHub data of one pull request, fetched by the caller. ``pr`` None means 404; ``repo`` is the
    repository (its default branch is the base the PR-check expects). ``files`` and ``runs`` (the GitHub
    Actions workflow runs of the head commit) are read only when ``gate_loaded``; ``viewer_login``
    (``GET /user``) only when ``viewer_checked``."""

    repo_name: str
    number: int
    pr: PullRequest | None
    repo: Repo | None = None
    files: tuple[PrFile, ...] = ()
    runs: tuple[WorkflowRun, ...] = ()
    gate_loaded: bool = False  # files and workflow runs were read
    viewer_login: str | None = None
    viewer_checked: bool = False  # GET /user was read (real mode, merged pull request only)


class NeedGitHub(Exception):
    """The decision needs this pull request. ``gate`` adds the file list and the GitHub Actions runs of the head
    commit; ``viewer`` adds the token's own login (``GET /user``, real mode, an already merged PR)."""

    def __init__(self, repo: str, number: int, gate: bool = False, viewer: bool = False) -> None:
        super().__init__(f"{repo}#{number}")
        self.repo = repo
        self.number = number
        self.gate = gate
        self.viewer = viewer


@dataclass(frozen=True)
class ExecDecision:
    row: str  # "E1".."E24", "E7-E8" waits as "wait", "noop"
    reason: str
    add: frozenset[str] = frozenset()
    remove: frozenset[str] = frozenset()
    send_back: bool = False  # SENT_BACK comment before the prompt, after the label
    prompt: tuple[str, ExecContext] | None = None  # (kind, ctx)
    comment: tuple[str, Mapping[str, Any]] | None = None  # (code, params), after the labels and the prompt
    comment_text: str | None = None  # the comment already rendered (the merge-jelzes comment)
    merge: tuple[str, int, str] | None = None  # (repo, number, head_sha): E7 in real mode only
    fallback: ExecDecision | None = None  # E8, when the PUT answers other than 200 (``e8_after_failed_put``)
    log_event: str | None = None  # an extra log line (mi_issue_forge_would_merge)
    log: Mapping[str, Any] = field(default_factory=dict)


def exec_decision_log_fields(d: ExecDecision) -> dict[str, Any]:
    return {
        "row": d.row,
        "reason": d.reason,
        "add": sorted(d.add),
        "remove": sorted(d.remove),
        "send_back": d.send_back,
        "prompt": d.prompt[0] if d.prompt else None,
        "program_comment": d.comment[0] if d.comment else None,
        "merge": d.merge is not None,
    }


# --- small helpers ----------------------------------------------------------------------------------


def _noop(reason: str, row: str = "noop") -> ExecDecision:
    return ExecDecision(row=row, reason=reason)


def _wait(reason: str) -> ExecDecision:
    return ExecDecision(row="wait", reason=reason)


def _utc_date(t: datetime) -> str:
    return t.astimezone(timezone.utc).date().isoformat()


def actor_of(e: HistoryEntry, cfg: Config) -> str:
    return classify_actor(e.actor_id, e.bot_actor_id, cfg)


def parse_pr_url(url: str | None, cfg: Config) -> tuple[str, int] | None:
    """(repo, number) of ``https://github.com/<owner>/<repo>/pull/<n>``, or None for any other form."""
    if not url:
        return None
    pattern = _PR_URL_CACHE.get(cfg.github_owner)
    if pattern is None:
        pattern = re.compile(r"https://github\.com/" + re.escape(cfg.github_owner) + r"/([A-Za-z0-9._-]+)/pull/(\d+)")
        _PR_URL_CACHE[cfg.github_owner] = pattern
    m = pattern.fullmatch(url)
    return (m.group(1), int(m.group(2))) if m else None


def exec_session_state(s: Session | None) -> str:
    """"unfinished" | "question" | "error" | "stopped" | "ok" | "too_many"."""
    if s is not None and s.status == TOO_MANY:
        return TOO_MANY
    return session_state(s)


def exec_prompts_of(
    snap: IssueSnapshot,
    heads: Mapping[tuple[str, str], str],
    cfg: Config,
    now: datetime | None = None,
) -> list[ExecPrompt]:
    """The program's stage-2 prompts: top level, written by the program's app, recognised text.

    With ``now`` a prompt without a session ``cfg.no_session_error_after_seconds`` after it was
    written gets the ``NO_SESSION_ERROR`` session, so it reads as an error (stage-1 rule)."""
    out: list[ExecPrompt] = []
    for c in snap.comments:
        if c.parent_id is not None or c.user_id is None or c.user_id not in cfg.program_actor_ids:
            continue
        kind = exec_prompt_kind(c.body, heads)
        if kind is None:
            continue
        if now is not None and c.session is None and no_session_expired(c, now, cfg):
            c = replace(c, session=NO_SESSION_ERROR)
        try:
            meta = parse_exec_prompt(kind, c.body)
        except ValueError:  # recognised by its head, but the body cannot be read back: replies fail closed
            meta = PromptMeta(None, None, None, "en", None, frozenset(), frozenset(), False)
        out.append(ExecPrompt(Prompt(c, kind), meta))
    out.sort(key=lambda p: p.created_at)
    return out


def reply_of(ep: ExecPrompt, cfg: Config) -> ImplementReply | ReviewReply | FixReply:
    """Pixi's reply to ``ep``, read with the values of the posted prompt (never recomputed)."""
    body = ep.session.terminal_body if ep.session is not None else None
    fences = cfg.reply_ignore_code_fences
    if ep.kind == "implement":
        return parse_implement_reply(body, fences)
    if ep.kind == "pr_review":
        return parse_review_reply(body, fences, ep.meta.previous_ids, ep.meta.next_finding or 1)
    return parse_fix_reply(body, fences, ep.meta.finding_ids, ep.meta.has_request)


# --- history helpers (spec 02, Részletek, Átvétel and Szabályok) ---------------------------------


def flow_ids(labels: Labels, xl: ExecLabels) -> frozenset[str]:
    """Stage-1 and stage-2 pixi-flow ids (``needs_human`` is in both)."""
    return labels.flow | xl.flow


def program_comment_after(snap: IssueSnapshot, entry: HistoryEntry, cfg: Config) -> str | None:
    """The code (``exec_prompts.exec_comment_code``) of the first program comment written after the history
    ``entry`` and before the next label change, or None. A stage-2 label write comes first and its comment
    right after it, so this reads back which comment a gate label was written with: the E10 / M3 stop
    (``BUDGET_STOP_CODE``) or an E25 stop. The program stores nothing else."""
    later = [e.created_at for e in snap.history if e.created_at > entry.created_at and (e.added | e.removed)]
    until = min(later) if later else None
    for c in sorted(snap.comments, key=lambda c: c.created_at):
        if c.parent_id is not None or c.user_id not in cfg.program_actor_ids or c.created_at < entry.created_at:
            continue
        if until is not None and c.created_at > until:
            break
        code = exec_comment_code(c.body)
        if code is not None:
            return code
    return None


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
            prerun = (
                pre
                and not has_prompt
                and program_comment_after(snap, e, cfg) not in (*GITHUB_STOP_CODES, BUDGET_STOP_CODE)
            )
        out.append(FlowEvent(e, actor, stage2, prerun))
        held = (held - e.removed) | (e.added & xl.flow)
        if not held:
            boundary = e.at
    return out


def human_after(snap: IssueSnapshot, t: datetime, cfg: Config) -> list[HistoryEntry]:
    """Entries after ``t`` by a human. No actor at all (Linear automation, the GitHub integration's
    botActor) counts as human, as in stage 1."""
    return [e for e in snap.history if e.at > t and actor_of(e, cfg) == "human"]


def exec_takeover_after(
    snap: IssueSnapshot, t: datetime, labels: Labels, xl: ExecLabels, cfg: Config
) -> str | None:
    """The first human takeover after ``t``: "skip" (pixi-skip added), "execute" (pixi-execute removed),
    "closing" (moved to a completed, canceled, duplicate, backlog or triage state), or "flow" (a
    stage-2 flow label added or removed). A move to a started or unstarted state never counts."""
    for e in human_after(snap, t, cfg):
        if labels.skip in e.added:
            return "skip"
        if xl.execute in e.removed:
            return "execute"
        if e.to_state_type in EXEC_TAKEOVER_STATE_TYPES:
            return "closing"
        if (e.added | e.removed) & xl.flow:
            return "flow"
    return None


def exec_pixi_moved_after(snap: IssueSnapshot, t: datetime, cfg: Config) -> bool:
    """Pixi changed a label, or moved the issue to Done, Canceled, Duplicate or Backlog, after ``t``."""
    for e in snap.history:
        if e.at <= t or actor_of(e, cfg) != "pixi":
            continue
        if e.added or e.removed or e.to_state_type in PIXI_FORBIDDEN_STATE_TYPES:
            return True
    return False


def moved_into_by_pixi(snap: IssueSnapshot, state_type: str, cfg: Config) -> bool:
    """The newest move into ``state_type`` was made by Pixi (then it is not a takeover)."""
    for e in reversed(snap.history):
        if e.to_state_type == state_type:
            return actor_of(e, cfg) == "pixi"
    return False


def returning_event(timeline: Sequence[FlowEvent], i: int, labels: Labels, xl: ExecLabels) -> str | None:
    """What flow event ``timeline[i]`` is, when it is a person taking a gate label off:

    "E19" (the needs_human of stage 2), "E21" (awaiting_merge), "D2" (a stage-1 needs_human, left over,
    that a person removes: the first start, D-2), or None. The removed label's owner is the newest
    program flow write before the event."""
    fe = timeline[i]
    e = fe.entry
    if fe.actor != "human":
        return None
    if xl.awaiting_merge in e.removed and not e.added & (labels.flow | xl.flow):
        return "E21"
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


# --- ledger ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ledger:
    open_blocking: tuple[Finding, ...]  # sorted by id
    non_blocking: tuple[Finding, ...]  # every new non-blocking finding, in the order reported
    max_id: int  # the highest finding number seen (0 for none)
    reviews: int

    @property
    def next_finding(self) -> int:
        return self.max_id + 1


def findings_ledger(reviews: Sequence[tuple[str | None, ReviewReply]], pr_url: str | None = None) -> Ledger:
    """Replay the readable reviews in order: ``open = (open - Resolved) | new blocking``; an ``Open`` id
    stays open. With ``pr_url`` only the reviews of that pull request change the open set; the
    numbering and the non-blocking list run over every review."""
    open_: dict[int, Finding] = {}
    non_blocking: list[Finding] = []
    max_id = 0
    used = 0
    for url, reply in reviews:
        if reply.status != "ok":
            continue
        used += 1
        scoped = pr_url is None or url == pr_url
        for p in reply.previous:
            max_id = max(max_id, p.id)
            if scoped and p.state == "Resolved":
                open_.pop(p.id, None)
        for f in reply.new_findings:
            max_id = max(max_id, f.id)
            if f.severity == "blocking":
                if scoped:
                    open_[f.id] = f
            else:
                non_blocking.append(f)
    return Ledger(tuple(open_[i] for i in sorted(open_)), tuple(non_blocking), max_id, used)


# --- the view of one issue's stage-2 state ---------------------------------------------------------


@dataclass(frozen=True)
class ExecView:
    snap: IssueSnapshot
    labels: Labels
    xl: ExecLabels
    cfg: Config
    now: datetime
    all_prompts: tuple[ExecPrompt, ...]
    timeline: tuple[FlowEvent, ...]
    t1: datetime | None
    ep: tuple[ExecPrompt, ...]  # the prompts since the latest E1 (all of them when there is none)
    # The needs_human write of an E2 that the latest E1 continued (a person took it off): the human
    # request is counted from it, although it is older than the E1.
    e2_gate: HistoryEntry | None = None

    @classmethod
    def build(
        cls,
        snap: IssueSnapshot,
        labels: Labels,
        xl: ExecLabels,
        eprompts: Sequence[ExecPrompt],
        cfg: Config,
        now: datetime,
    ) -> ExecView:
        timeline = tuple(flow_timeline(snap, labels, xl, eprompts, cfg))
        t1, e2_gate = _latest_e1_origin(timeline, xl, labels)
        ep = tuple(p for p in eprompts if t1 is None or p.created_at > t1)
        return cls(snap, labels, xl, cfg, now, tuple(eprompts), timeline, t1, ep, e2_gate)

    # -- prompts and replies

    @property
    def p(self) -> ExecPrompt | None:
        return self.ep[-1] if self.ep else None

    @property
    def state(self) -> str | None:
        return exec_session_state(self.p.session) if self.p else None

    def reply(self, ep: ExecPrompt) -> ImplementReply | ReviewReply | FixReply:
        return reply_of(ep, self.cfg)

    def finished_ok(self, ep: ExecPrompt) -> bool:
        return exec_session_state(ep.session) == "ok"

    # -- rounds and budget

    @property
    def rounds_used(self) -> int:
        """Fix steps done: the highest round of the fix prompts whose session finished. A retry reuses
        its round, and an errored step a person continues (E19) is done again under the same number."""
        return max((p.meta.round or 0 for p in self.ep if p.kind == "fix" and self.finished_ok(p)), default=0)

    @property
    def reviews_done(self) -> int:
        return max((p.meta.round or 0 for p in self.ep if p.kind == "pr_review" and self.finished_ok(p)), default=0)

    @property
    def sent_back_at(self) -> datetime | None:
        """The newest send-back comment of the program since the latest E1."""
        times = [
            c.created_at
            for c in self.snap.comments
            if c.parent_id is None
            and c.user_id in self.cfg.program_actor_ids
            and (self.t1 is None or c.created_at > self.t1)
            and is_sent_back(c.body)
        ]
        return max(times) if times else None

    @property
    def budget(self) -> int:
        sb = self.sent_back_at
        if sb is None:
            return self.cfg.max_rounds
        before = max(
            (p.meta.round or 0 for p in self.ep if p.kind == "fix" and self.finished_ok(p) and p.created_at < sb),
            default=0,
        )
        return before + self.cfg.extra_rounds

    # -- findings

    def review_replies(self) -> list[tuple[str | None, ReviewReply]]:
        out: list[tuple[str | None, ReviewReply]] = []
        for p in self.ep:
            if p.kind == "pr_review" and self.finished_ok(p):
                reply = self.reply(p)
                assert isinstance(reply, ReviewReply)
                out.append((p.meta.pr_url, reply))
        return out

    def ledger(self, pr_url: str | None = None) -> Ledger:
        return findings_ledger(self.review_replies(), pr_url)

    def reviewed(self, pr_url: str) -> bool:
        """A readable review of this pull request exists since the latest E1."""
        return any(
            p.kind == "pr_review" and p.meta.pr_url == pr_url and self.finished_ok(p) and self.reply(p).status == "ok"
            for p in self.ep
        )

    def fix_awaits_review(self) -> bool:
        """The newest prompt since the latest E1 is a fix that finished with a readable reply and no question:
        its result has not been reviewed yet (BER-980 (b))."""
        p = self.p
        if p is None or p.kind != "fix" or not self.finished_ok(p):
            return False
        reply = self.reply(p)
        return isinstance(reply, FixReply) and reply.status == "ok" and reply.needs_human is None

    def previous_findings(self, pr_url: str) -> tuple[PrevFinding, ...]:
        """The open blocking findings of the pull request, each with the answer of the newest fix reply
        that came after the latest review of it."""
        open_ = self.ledger(pr_url).open_blocking
        if not open_:
            return ()
        last_review: datetime | None = None
        for p in self.ep:
            if (
                p.kind == "pr_review"
                and p.meta.pr_url == pr_url
                and self.finished_ok(p)
                and self.reply(p).status == "ok"
            ):
                last_review = p.created_at
        answers: dict[int, tuple[str, str]] = {}
        for p in reversed(self.ep):
            if p.kind != "fix" or not self.finished_ok(p) or (last_review is not None and p.created_at < last_review):
                continue
            reply = self.reply(p)
            assert isinstance(reply, FixReply)
            if reply.status == "ok" and reply.needs_human is None:
                answers = {r.id: (r.status, r.note) for r in reply.fixes}
                break
        return tuple(
            PrevFinding(f, *answers.get(f.id, ("Not fixed", LEFTOVER_REASON))) for f in open_
        )

    # -- the pull request and the preview

    def pr_url(self) -> str | None:
        """The pull request this issue follows: the newest, by prompt time, of a readable implement
        reply's ``PR:`` and a review or fix prompt's own ``pr_url``."""
        for p in reversed(self.ep):
            if p.kind == "implement":
                if self.finished_ok(p):
                    reply = self.reply(p)
                    assert isinstance(reply, ImplementReply)
                    if reply.status == "ok" and reply.pr_url:
                        return reply.pr_url
            elif p.meta.pr_url:
                return p.meta.pr_url
        return None

    def preview(self) -> str | None:
        """``Preview:`` of the newest readable implement or fix reply (a URL), None for "None: <why>"."""
        for p in reversed(self.ep):
            if p.kind in ("implement", "fix") and self.finished_ok(p):
                reply = self.reply(p)
                assert isinstance(reply, (ImplementReply, FixReply))
                if reply.status == "ok" and reply.needs_human is None:
                    return reply.preview
        return None

    # -- the human request

    def requests(self) -> tuple[Request, ...]:
        """Top-level comments of a person since the program's newest stage-2 add of needs_human or
        awaiting_merge after the latest E1, oldest first. A comment without an author (integration,
        synced), and the program's and Pixi's own, are not requests."""
        found = next(
            (
                i
                for i in range(len(self.timeline) - 1, -1, -1)
                if self.timeline[i].stage2 and self.timeline[i].entry.added & {self.xl.needs_human, self.xl.awaiting_merge}
            ),
            None,
        )
        g = None if found is None else self.timeline[found].entry
        if found is not None:
            # DECISION (BER-980 (c), user 2026-10-20): a send-back that only a GitHub error stopped before the fix
            # prompt: the request counts from the send-back (its comments and the later ones), not from the stop.
            carried = _carried_send_back(
                self.snap, self.timeline, found, self.xl, self.labels, self.cfg, through_label=self.all_prompts
            )
            g = carried or g
        if g is None or (self.t1 is not None and g.created_at <= self.t1):
            if self.e2_gate is None:
                return ()
            g = self.e2_gate
        excluded = self.cfg.program_actor_ids | self.cfg.pixi_user_ids
        # DECISION (BER-980 M2, user 2026-10-20): a send-back (E21, or E19 after the E10 / M3 budget stop)
        # says "Sent back by"; a continuation after any other needs_human says "Answered by".
        sent_back = self.xl.awaiting_merge in g.added or program_comment_after(self.snap, g, self.cfg) == BUDGET_STOP_CODE
        return tuple(
            Request(c.user_name or "a person", _utc_date(c.created_at), c.body, sent_back)
            for c in self.snap.comments
            if c.parent_id is None and c.created_at > g.at and c.user_id is not None and c.user_id not in excluded
        )

    # -- contexts of the three prompts

    def ctx_implement(self, *, requests: tuple[Request, ...] | None = None) -> ExecContext:
        return ExecContext(kind="implement", requests=self.requests() if requests is None else requests)

    def ctx_review(self, pr_url: str, pr: PullRequest, round_: int | None = None) -> ExecContext:
        return ExecContext(
            kind="pr_review",
            requests=self.requests(),
            pr_url=pr_url,
            round=round_ if round_ is not None else self.reviews_done + 1,
            preview=self.preview(),
            head_sha=pr.head_sha,
            previous_findings=self.previous_findings(pr_url),
            next_finding=self.ledger().next_finding,
        )

    def ctx_fix(self, pr_url: str, round_: int | None = None) -> ExecContext:
        return ExecContext(
            kind="fix",
            requests=self.requests(),
            pr_url=pr_url,
            round=round_ if round_ is not None else self.rounds_used + 1,
            preview=self.preview(),
            findings=self.ledger(pr_url).open_blocking,
        )


# --- GitHub ---------------------------------------------------------------------------------------


def _gh_view(
    gh: GhView | None, ref: tuple[str, int], *, gate: bool = False, viewer: bool = False
) -> GhView:
    repo, number = ref
    if (
        gh is None
        or (gh.repo_name, gh.number) != (repo, number)
        or (gate and not gh.gate_loaded and gh.pr is not None)
        or (viewer and not gh.viewer_checked)
    ):
        raise NeedGitHub(repo, number, gate=gate, viewer=viewer)
    return gh


def _pr_label(ref: tuple[str, int] | None, pr_url: str | None) -> str:
    """``<repo>#<number>`` for the comments; the bare URL (or a placeholder) when it cannot be read."""
    if ref is not None:
        return f"{ref[0]}#{ref[1]}"
    return pr_url or "(unknown)"


def pr_check_failures(
    identifier: str, url: str | None, view: GhView | None, cfg: Config
) -> list[tuple[str, dict[str, str]]]:
    """Every failed check of a pull request (spec: PR-ellenőrzés), as (code, params) for ``PR_CHECK_TEXT``:
    ``url``, ``not_found`` and ``no_pr`` (no readable pull request), ``not_open``, ``draft``, ``base``,
    ``base_unknown``, ``head_ref``. ``view`` is None when the URL has a wrong form, so no pull request was
    read."""
    ref = parse_pr_url(url, cfg)
    if ref is None or view is None:
        return [("url", {"url": url or "(none)", "owner": cfg.github_owner})]
    pr = view.pr
    if pr is None:
        return [("not_found", {"pr": _pr_label(ref, url)})]
    failed: list[tuple[str, dict[str, str]]] = []
    if pr.state != "open":
        failed.append(("not_open", {}))
    if pr.draft:
        failed.append(("draft", {}))
    default = view.repo.default_branch if view.repo is not None else None
    if default is None:
        failed.append(("base_unknown", {}))
    elif pr.base_ref != default:
        failed.append(("base", {"base": pr.base_ref, "default": default}))
    if identifier.lower() not in pr.head_ref.lower():
        failed.append(("head_ref", {"head": pr.head_ref, "identifier": identifier}))
    return failed


def _e4(
    row: str,
    reason: str,
    current: str,
    xl: ExecLabels,
    cfg: Config,
    failures: Sequence[tuple[str, dict[str, str]]],
    *,
    step: str,
    pr: str,
    after: str,
) -> ExecDecision:
    """E4 / E6: the pull request cannot be worked on. Needs-human, with the three-part comment: ``E4_NO_PR``
    when no pull request could be read (``step`` is the step that was not started), else ``E4_PR_CHECK``
    (``after``: ``review`` after implement, ``continue`` after a fix)."""
    lang = cfg.language
    table = PR_CHECK_TEXT[lang]
    if any(code in NO_PR_CODES for code, _ in failures):
        failed = "; ".join(table[code][0].format(**params) for code, params in failures if code in NO_PR_CODES)
        return _to_needs_human(row, reason, current, xl, "E4_NO_PR", failed=failed, step=step)
    shown = [(table[code][0].format(**params), table[code][1], table[code][2].format(**params)) for code, params in failures]
    failed = "; ".join(f"{what} ({CHECK_WORD[lang]}: {check})" for what, check, _ in shown)
    fix = ", ".join(dict.fromkeys(fix for _, _, fix in shown))
    return _to_needs_human(
        row, reason, current, xl, "E4_PR_CHECK", pr=pr, failed=failed, fix=fix, next=NEXT_TEXT[lang][after]
    )


def _no_pr(row: str, reason: str, current: str, xl: ExecLabels, cfg: Config, *, step: str) -> ExecDecision:
    """E6 / E4 / E8: no pull request is known for this issue (the ``no_pr`` failure of ``E4_NO_PR``)."""
    return _e4(row, reason, current, xl, cfg, [("no_pr", {})], step=step, pr="", after="review")


def _e24(current: str, xl: ExecLabels, pr: PullRequest | None, step: str, pr_label: str) -> ExecDecision:
    state = "merged" if pr is not None and pr.merged else "closed"
    return ExecDecision(
        row="E24",
        reason="E24_PR_NOT_OPEN",
        add=frozenset({xl.needs_human}),
        remove=frozenset({current}),
        comment=("E24_PR_NOT_OPEN", {"state": state, "step": step, "pr": pr_label}),
    )


def _to_needs_human(
    row: str, reason: str, current: str, xl: ExecLabels, code: str | None = None, **params: Any
) -> ExecDecision:
    return ExecDecision(
        row=row,
        reason=reason,
        add=frozenset({xl.needs_human}),
        remove=frozenset({current}),
        comment=(code, params) if code else None,
    )


def _e15(code: str, current: str, xl: ExecLabels, **params: Any) -> ExecDecision:
    """An E15 stop. ``step`` (the step Pixi was in) is added from the working label (M1)."""
    if "step" not in params:
        params["step"] = STEP_WORD[xl.kind_of(current)]
    return _to_needs_human("E15", code, current, xl, code, **params)


def e8_after_failed_put(d: ExecDecision, status: int, message: str) -> ExecDecision:
    """The E8 that replaces an E7 whose PUT did not answer 200 (spec: "merge call returned …")."""
    assert d.fallback is not None and d.fallback.comment is not None
    code, params = d.fallback.comment
    failed = f"merge call returned {status}: {message}"
    return replace(d.fallback, comment=(code, {**params, "failed": failed}), log={**d.fallback.log, "merge_status": status})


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


def _start_blocker(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, v: ExecView, cfg: Config, row: str
) -> str | None:
    """The common reasons a start waits (E1, E19, E21), or None."""
    if snap.state_type not in START_STATE_TYPES:
        return f"{row}_STATE"
    if labels.skip in snap.label_ids:
        return f"{row}_SKIP"
    if snap.delegate_id is not None and snap.delegate_id in cfg.pixi_user_ids:
        return f"{row}_PIXI_DELEGATE"
    if snap.label_ids & {labels.elaborating, labels.plan_review, labels.needs_human}:
        return f"{row}_STAGE1_LABEL"
    if v.p is not None and exec_session_state(v.p.session) == "unfinished":
        return f"{row}_UNFINISHED_PROMPT"
    if cfg.row1_blocking_sessions == "any" and any(
        c.session is not None and c.session.status in UNFINISHED_STATUSES for c in snap.comments
    ):
        return f"{row}_UNFINISHED_SESSION"
    return None


def _type_gate(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, cfg: Config, *, count_rule: bool
) -> ExecDecision | None:
    """Research goes to E2 (E2_RESEARCH). With ``count_rule`` (E1, and the D-2 first start) anything but
    exactly one of pixi-bug, pixi-feature, pixi-improvement goes to E2 as well (E1_TYPE_LABEL)."""
    leftover = frozenset({labels.awaiting}) & snap.label_ids  # D-2: the exclusive group takes one label
    if labels.types[RESEARCH] in snap.label_ids:
        return ExecDecision(
            row="E2", reason="E2_RESEARCH", add=frozenset({xl.needs_human}), remove=leftover,
            comment=("E2_RESEARCH", {}),
        )
    if count_rule:
        present = snap.label_ids & {labels.types[n] for n in CODE_TYPES}
        if len(present) != 1:
            return ExecDecision(
                row="E2", reason="E1_TYPE_LABEL", add=frozenset({xl.needs_human}), remove=leftover,
                comment=("E1_TYPE_LABEL", {"n": str(len(present))}),
            )
    return None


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
        return _noop("E1_NOT_A_CANDIDATE")
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    if snap.state_type != "unstarted":
        return _noop("E1_NOT_TODO")
    blocked = _start_blocker(snap, labels, xl, v, cfg, "E1")
    if blocked:
        return _noop(blocked)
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
            return _noop("E1_E17_GUARD")
    gate = _type_gate(snap, labels, xl, cfg, count_rule=True)
    if gate is not None:
        return gate
    if running >= cfg.execution_concurrency:
        return _noop("E1_LIMIT")
    return ExecDecision(
        row="E1",
        reason="E1_START",
        add=frozenset({xl.implementing}),
        remove=frozenset({labels.awaiting}) & snap.label_ids,
        prompt=("implement", ExecContext(kind="implement")),
    )


def _manual_only(row: str, code: str, xl: ExecLabels) -> ExecDecision:
    return ExecDecision(row=row, reason=code, add=frozenset({xl.manual_only}), comment=(code, {}))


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
        return _noop("RETURN_NOT_A_CANDIDATE")
    row = kind
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    blocked = _start_blocker(snap, labels, xl, v, cfg, row)
    if blocked:
        return _noop(blocked)
    d2 = _is_d2(snap, labels, xl, eprompts, cfg)
    e2c = not d2 and _is_e2_continuation(snap, labels, xl, eprompts, cfg)
    gate = _type_gate(snap, labels, xl, cfg, count_rule=d2 or e2c)
    if gate is not None:
        return gate
    leftover = frozenset({labels.awaiting}) & snap.label_ids
    if d2 or e2c:
        # The first start after a needs_human: E1's checks, implementing. After a stage-1 needs_human
        # there is no request (D-2); after E2's own needs_human the person's request goes into the prompt.
        if running >= cfg.execution_concurrency:
            return _noop("E19_LIMIT")
        return ExecDecision(
            row="E19",
            reason="E19_D2_FIRST_START" if d2 else "E19_E2_FIRST_START",
            add=frozenset({xl.implementing}),
            remove=leftover,
            prompt=("implement", ExecContext(kind="implement", requests=v.requests() if e2c else ())),
        )
    sb = v.sent_back_at
    if row == "E21" and sb is not None:
        return _manual_only("E21", "E21_MANUAL_ONLY", xl)
    if running >= cfg.execution_concurrency:
        return _noop(f"{row}_LIMIT")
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
        return _manual_only("E19", "E19_MANUAL_ONLY", xl)  # the one send-back is used, like E21_MANUAL_ONLY
    send_back = row == "E21" or budget_stop or carried
    pr_url = v.pr_url()
    ref = parse_pr_url(pr_url, cfg)
    pr: PullRequest | None = None
    if ref is not None:
        pr = _gh_view(gh, ref).pr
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
                    {"pr": _pr_label(ref, pr_url), "rounds": v.rounds_used, "findings": lines, "extra": cfg.extra_rounds},
                ),
            )
        return replace(_manual_only("E19", "E19_MANUAL_ONLY", xl), remove=leftover)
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
        return _noop("NOT_A_CANDIDATE")
    if kind == "new":
        return decide_exec_new(snap, labels, xl, eprompts, cfg, now, running)
    return decide_exec_returning(snap, labels, xl, eprompts, cfg, now, running, gh)


# --- in progress: E3-E18, E20, E22, E24 ------------------------------------------------------------


def _reply_error(status: str, current: str, xl: ExecLabels, kind: str) -> ExecDecision:
    if status == "truncated":
        return _e15("E15_TRUNCATED", current, xl)
    if status == "wrong_step":
        return _e15("E15_WRONG_STEP", current, xl, expected=EXPECTED_REPLY[kind])
    return _e15("E15_UNREADABLE", current, xl, expected=EXPECTED_REPLY[kind])


def _send_back_missing(v: ExecView, current: str) -> bool:
    """E6 repair: the label was put on by the program right after a person took off an E10-type
    needs_human or an awaiting_merge, and the send-back comment is not on the issue."""
    add = next(
        (e for e in reversed(v.snap.history) if current in e.added and actor_of(e, v.cfg) == "program"), None
    )
    if add is None:
        return False
    idx = next((i for i, fe in enumerate(v.timeline) if fe.entry is add), None)
    if idx is None or idx == 0:
        return False
    kind = returning_event(v.timeline, idx - 1, v.labels, v.xl)
    if kind == "E21":
        need = True
    elif kind == "E19":
        # M3: the person removed a needs_human the budget stop (E10 or E19_ROUNDS_SEND_BACK_LEFT) put on
        owner = _gate_owner(v.timeline, idx - 1)
        need = owner is not None and program_comment_after(v.snap, owner.entry, v.cfg) == BUDGET_STOP_CODE
        if owner is not None and not need:
            owner_i = next(j for j, f in enumerate(v.timeline) if f is owner)
            need = _carried_send_back(v.snap, v.timeline, owner_i, v.xl, v.labels, v.cfg) is not None  # (c)
    else:
        return False
    sb = v.sent_back_at
    return need and (sb is None or sb < add.created_at)


def _build_label_prompt(v: ExecView, current: str, gh: GhView | None, row: str, reason: str) -> ExecDecision:
    """E6 and E14: the prompt of the label (or the retry of the failed prompt), after a fresh PR read."""
    # E14 repeats the failed prompt (its own kind); E6 posts the prompt of the label.
    kind = v.p.kind if row == "E14" and v.p is not None else v.xl.kind_of(current)
    send_back = False
    if row == "E6":
        send_back = _send_back_missing(v, current)
    if kind == "implement":
        return ExecDecision(row=row, reason=reason, send_back=send_back, prompt=("implement", v.ctx_implement()))
    p = v.p
    pr_url = (p.meta.pr_url if row == "E14" and p is not None else None) or v.pr_url()
    ref = parse_pr_url(pr_url, v.cfg)
    step = "review" if kind == "pr_review" else "fix"
    if ref is None or pr_url is None:
        return _no_pr(row, "E6_NO_PR", current, v.xl, v.cfg, step=step)
    pr = _gh_view(gh, ref).pr
    if pr is None or pr.state != "open":
        return _e24(current, v.xl, pr, step, _pr_label(ref, pr_url))
    round_ = p.meta.round if row == "E14" and p is not None else None
    if kind == "pr_review":
        ctx = v.ctx_review(pr_url, pr, round_)
    else:
        ctx = v.ctx_fix(pr_url, round_)
    return ExecDecision(row=row, reason=reason, send_back=send_back, prompt=(kind, ctx))


def _text_list(lines: Sequence[str], lang: str) -> str:
    return "\n".join(lines) if lines else ASSEMBLY_TEXT.get(lang, ASSEMBLY_TEXT["en"])["none"]


def _decide_implement(v: ExecView, current: str, reply: ImplementReply, gh: GhView | None) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    if reply.needs_human is not None:
        return ExecDecision(row="E5", reason="E5_NEEDS_HUMAN", add=frozenset({xl.needs_human}), remove=frozenset({current}))
    ref = parse_pr_url(reply.pr_url, cfg)
    view = _gh_view(gh, ref) if ref is not None else None
    failed = pr_check_failures(v.snap.identifier, reply.pr_url, view, cfg)
    if failed:
        return _e4(
            "E4", "E4_PR_CHECK", current, xl, cfg, failed, step="review", pr=_pr_label(ref, reply.pr_url), after="review"
        )
    assert view is not None and view.pr is not None and reply.pr_url is not None
    return ExecDecision(
        row="E3",
        reason="E3_REVIEW",
        add=frozenset({xl.code_review}),
        remove=frozenset({current}),
        prompt=("pr_review", v.ctx_review(reply.pr_url, view.pr)),
    )


def _decide_fix(v: ExecView, current: str, reply: FixReply, gh: GhView | None) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    if reply.needs_human is not None:
        return ExecDecision(row="E5", reason="E5_NEEDS_HUMAN", add=frozenset({xl.needs_human}), remove=frozenset({current}))
    p = v.p
    assert p is not None
    pr_url = p.meta.pr_url or v.pr_url()
    ref = parse_pr_url(pr_url, cfg)
    if ref is None or pr_url is None:
        return _no_pr("E4", "E4_PR_CHECK", current, xl, cfg, step="review")
    view = _gh_view(gh, ref)
    if view.pr is None or view.pr.state != "open":
        return _e24(current, xl, view.pr, "review", _pr_label(ref, pr_url))
    failed = [f for f in pr_check_failures(v.snap.identifier, pr_url, view, cfg) if f[0] != "not_open"]
    if failed:
        return _e4(
            "E4", "E4_PR_CHECK_AFTER_FIX", current, xl, cfg, failed, step="review", pr=_pr_label(ref, pr_url), after="continue"
        )
    return ExecDecision(
        row="E13",
        reason="E13_REVIEW",
        add=frozenset({xl.code_review}),
        remove=frozenset({current}),
        prompt=("pr_review", v.ctx_review(pr_url, view.pr)),
    )


def _decide_review(v: ExecView, current: str, reply: ReviewReply, gh: GhView | None) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    p = v.p
    assert p is not None
    if reply.verdict == "Needs human":
        return ExecDecision(row="E12", reason="E12_NEEDS_HUMAN", add=frozenset({xl.needs_human}), remove=frozenset({current}))
    pr_url = p.meta.pr_url
    ref = parse_pr_url(pr_url, cfg)
    ledger = v.ledger(pr_url)
    if reply.verdict == "Changes requested":
        if v.rounds_used + 1 > v.budget:
            lines = "\n".join(finding_line(f) for f in ledger.open_blocking)
            if v.sent_back_at is None:
                return _to_needs_human(
                    "E10", "E10_ROUNDS_SEND_BACK_LEFT", current, xl, BUDGET_STOP_CODE,
                    pr=_pr_label(ref, pr_url), rounds=v.rounds_used, findings=lines, extra=cfg.extra_rounds,
                )
            return ExecDecision(
                row="E11", reason="E11_MANUAL_ONLY", add=frozenset({xl.manual_only}), remove=frozenset({current}),
                comment=("E11_MANUAL_ONLY", {"pr": _pr_label(ref, pr_url), "findings": lines}),
            )
        if ref is None or pr_url is None:
            return _e24(current, xl, None, "fix", _pr_label(ref, pr_url))
        pr = _gh_view(gh, ref).pr
        if pr is None or pr.state != "open":
            return _e24(current, xl, pr, "fix", _pr_label(ref, pr_url))
        return ExecDecision(
            row="E9",
            reason="E9_FIX",
            add=frozenset({xl.fixing}),
            remove=frozenset({current}),
            prompt=("fix", v.ctx_fix(pr_url)),
        )
    return _decide_approve(v, current, reply, ledger, gh)


def _decide_approve(v: ExecView, current: str, reply: ReviewReply, ledger: Ledger, gh: GhView | None) -> ExecDecision:
    """E7 (real merge), E8 (not merged, or the merge-jelzes), or a wait for CI / mergeable."""
    xl, cfg = v.xl, v.cfg
    p = v.p
    assert p is not None
    pr_url = p.meta.pr_url or ""
    lang = cfg.language
    shadow = (not cfg.auto_merge) and cfg.auto_merge_shadow
    real = cfg.auto_merge is True
    non_blocking = [finding_line(f) for f in ledger.non_blocking]

    def not_merged(failed: str) -> ExecDecision:
        return ExecDecision(
            row="E8",
            reason="E8_NOT_MERGED",
            add=frozenset({xl.awaiting_merge}),
            remove=frozenset({current}),
            comment=("E8_NOT_MERGED", {"pr_url": pr_url, "failed": failed, "non_blocking": _text_list(non_blocking, lang)}),
        )

    if not real and not shadow:
        # No merge-jelzes either: the approved pull request waits for a person at once (spec 02, 20).
        return not_merged("auto_merge: AUTO_MERGE is False")
    ref = parse_pr_url(pr_url, cfg)
    if ref is None:
        return _no_pr("E4", "E4_PR_CHECK", current, xl, cfg, step="merge check")
    view = _gh_view(gh, ref, gate=True)
    pr = view.pr
    if pr is None:
        return _e4(
            "E4", "E4_PR_CHECK", current, xl, cfg, [("not_found", {"pr": _pr_label(ref, pr_url)})],
            step="merge check", pr=_pr_label(ref, pr_url), after="review",
        )
    if real and pr.merged:
        view = _gh_view(gh, ref, gate=True, viewer=True)
        if pr.head_sha == p.meta.head_sha and view.viewer_login is not None and pr.merged_by == view.viewer_login:
            # E7 again after a stop between the PUT and the labels: finish without the PUT.
            return ExecDecision(
                row="E7",
                reason="E7_ALREADY_MERGED",
                add=frozenset({xl.auto_merged, xl.post_review}),
                remove=frozenset({current, xl.execute}),  # J1: the work is done, execution lets go of the issue
                comment=(
                    "E7_MERGED",
                    {"pr_url": pr_url, "method": cfg.merge_method, "sha": pr.merge_commit_sha or pr.head_sha,
                     "conditions": "- the merge was made in an earlier round, after these conditions were checked",
                     "risk_basis": "\n".join(reply.risk_basis)},
                ),
            )
    waited = (v.now - ((p.session.ended_at if p.session is not None else None) or p.created_at)).total_seconds()
    result = mg.merge_gate(
        pr=pr, files=view.files, runs=view.runs, review=reply, review_head_sha=p.meta.head_sha or "",
        rounds_used=v.rounds_used, sent_back=v.sent_back_at is not None, repo_name=ref[0],
        waited_seconds=waited, cfg=cfg, shadow=shadow,
    )
    if result.pending is not None:
        return _wait(CI_WAIT_REASONS[result.pending])
    if shadow:
        add = {xl.awaiting_merge}
        if result.would_merge and xl.would_merge is not None:
            add.add(xl.would_merge)
        return ExecDecision(
            row="E8",
            reason="E8_SHADOW_YES" if result.would_merge else "E8_SHADOW_NO",
            add=frozenset(add),
            remove=frozenset({current}),
            comment=("E8_SHADOW", {}),
            comment_text=mg.shadow_comment(result, pr=pr, method=cfg.merge_method, non_blocking=non_blocking, lang=lang),
            log_event="mi_issue_forge_would_merge",
            log=mg.would_merge_log_fields(result, issue=v.snap.identifier, pr=pr, method=cfg.merge_method),
        )
    if not result.would_merge:
        return not_merged(mg.failed_summary(result))
    fallback = not_merged("merge call returned {status}: {message}")
    return ExecDecision(
        row="E7",
        reason="E7_MERGE",
        add=frozenset({xl.auto_merged, xl.post_review}),
        remove=frozenset({current, xl.execute}),  # J1
        merge=(ref[0], ref[1], pr.head_sha),
        comment=(
            "E7_MERGED",
            {"pr_url": pr_url, "method": cfg.merge_method, "conditions": "\n".join(mg.condition_lines(result, lang)),
             "risk_basis": "\n".join(reply.risk_basis)},
        ),
        fallback=fallback,
    )


def decide_exec_in_progress(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
    now: datetime,
    gh: GhView | None = None,
) -> ExecDecision:
    """An issue with a stage-2 working or gate label. The evaluation order is spec 02 "Sorrend a futás
    végén": E16, E18, (E17 and) the wait, E6 / E15 for a label set after the prompt, the errors (E14,
    E15), Pixi's irregular steps, a question or a stop, a prompt of the wrong kind (E6), and only then
    the reply (E3-E5, E7-E13, E24). A gate label: E16, E18, then E20 or E22, otherwise nothing."""
    held = snap.label_ids & xl.flow
    if len(held) > 1 or snap.label_ids & (labels.flow - xl.flow):
        return _noop("multi_flow")  # a person decides
    if not held:
        return _noop("no_flow_label")
    (current,) = held
    if current in xl.finals:
        return _noop("final_label")  # E23: pixi-manual-only and pixi-auto-merged are never touched
    needs_human = current == xl.needs_human
    put_here = stage2_put_needs_human(snap, labels, xl, eprompts, cfg) if needs_human else True
    if needs_human and not exec_owns_needs_human(snap, labels, xl, eprompts, cfg):
        return _noop("not_stage2")
    # E16: pixi-skip, or pixi-execute taken off. Also while a session is unfinished.
    if labels.skip in snap.label_ids or xl.execute not in snap.label_ids:
        if not put_here:
            return _noop("leftover_needs_human")
        return ExecDecision(row="E16", reason="E16_SKIP_OR_EXECUTE", remove=frozenset({current}))
    st = snap.state_type
    # E18: closed, Backlog or back in Triage (D-5) by a person; the PR is not touched.
    if st in EXEC_TAKEOVER_STATE_TYPES:
        # A move by Pixi is no takeover: a working label waits for the session and then reads it as
        # E15_PIXI_MOVED (M4: Triage included); a needs_human gate stays a gate.
        if not moved_into_by_pixi(snap, st, cfg):
            if not put_here:
                return _noop("leftover_needs_human")
            return ExecDecision(row="E18", reason="E18_TAKEOVER_STATE", remove=frozenset({current}))
    if needs_human:
        return _noop("leftover_needs_human" if not put_here else "gate_needs_human")  # E22 needs no read
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    if current == xl.awaiting_merge:
        ref = parse_pr_url(v.pr_url(), cfg)
        if ref is None:
            return _noop("gate_no_pr")
        pr = _gh_view(gh, ref).pr
        if pr is None:
            return _noop("gate_pr_not_found")
        if pr.merged:
            # J1 (user 2026-10-20): the work is done, so pixi-execute goes with the flow label, in one write.
            # Restart = a person puts pixi-execute on again (E1, the rounds start from zero).
            return ExecDecision(row="E20", reason="E20_MERGED", remove=frozenset({current, xl.execute}))
        if pr.state == "closed":
            return _noop("E22_PR_CLOSED", "E22")
        return _noop("gate_waiting")

    # --- a working label
    p = v.p
    state = v.state
    if p is not None and state == "unfinished":
        return _wait("C2_UNFINISHED")
    tl = label_set_at(snap, current)
    if p is None or (tl is not None and tl > p.created_at):
        if (
            p is not None
            and exec_pixi_moved_after(snap, p.created_at, cfg)
            and exec_takeover_after(snap, p.created_at, labels, xl, cfg) is None
        ):
            return _e15("E15_PIXI_MOVED", current, xl)
        return _build_label_prompt(v, current, gh, "E6", "E6_NO_PROMPT_SINCE_LABEL")
    assert p is not None
    if state == "error":
        if is_run_limit(p.session):
            return _e15("E15_RUN_LIMIT", current, xl)
        if step_errors([q.prompt for q in v.ep], p.prompt) >= cfg.max_runs_per_step:
            return _e15("E15_THIRD_ERROR", current, xl, runs=cfg.max_runs_per_step)
        return _build_label_prompt(v, current, gh, "E14", "E14_RETRY")
    if state == TOO_MANY:
        return _e15("E15_TOO_MANY_ACTIVITIES", current, xl)
    if exec_pixi_moved_after(snap, p.created_at, cfg):
        return _e15("E15_PIXI_MOVED", current, xl)
    if state == "question":
        return _e15("E15_QUESTION", current, xl)
    if state == "stopped":
        return _e15("E15_STOPPED", current, xl)
    kind = xl.kind_of(current)
    if p.kind != kind:
        return _build_label_prompt(v, current, gh, "E6", "E6_KIND_MISMATCH")
    reply = v.reply(p)
    if reply.status != "ok":
        return _reply_error(reply.status, current, xl, kind)
    if isinstance(reply, ImplementReply):
        return _decide_implement(v, current, reply, gh)
    if isinstance(reply, FixReply):
        return _decide_fix(v, current, reply, gh)
    return _decide_review(v, current, reply, gh)


# --- E25: GitHub answers that stop a step (BER-980 J2 and V12, user 2026-10-20) --------------------------


@dataclass(frozen=True)
class GhProblem:
    """What the last failed GitHub read said. ``status`` 0 means no HTTP answer (network error or timeout,
    ``message`` is the exception class); ``permanent`` is an answer a retry will not change; ``cause_key`` is
    a key of ``GITHUB_CAUSES``."""

    repo: str
    number: int
    read: str  # pull | repo | pull_files | workflow_runs | user
    status: int
    message: str
    permanent: bool
    cause_key: str


def github_wait_since(v: ExecView) -> datetime:
    """V12: the moment the step that needs GitHub became due. The later of the newest pixi-flow history event
    of either stage and the end of the latest stage-2 prompt's session (its creation time when the session
    has no end time). That is the end of Pixi's session for a reply-driven step, the label time for an E6
    prompt build, and the person's gate removal for E19 and E21: the clock of the 60-minute CI wait."""
    times: list[datetime] = []
    if v.timeline:
        times.append(v.timeline[-1].entry.at)
    if v.all_prompts:
        last = v.all_prompts[-1]
        times.append((last.session.ended_at if last.session is not None else None) or last.created_at)
    return max(times, default=v.now)


def github_transient_due(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config, now: datetime
) -> bool:
    """A transient GitHub error has lasted ``GITHUB_TRANSIENT_MAX_ROUNDS`` rounds since the step became due.
    Only a working label or a start candidate can stop on it; a gate (pixi-awaiting-merge) never does."""
    if (snap.label_ids & xl.flow) - xl.working:
        return False
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    return (now - github_wait_since(v)).total_seconds() >= cfg.github_transient_max_rounds * cfg.schedule_interval_seconds


def _gate_stop_written(snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config) -> bool:
    """A ``GATE_STOP_CODE`` comment was written since the newest program add of pixi-awaiting-merge."""
    since = datetime.min.replace(tzinfo=timezone.utc)
    for fe in flow_timeline(snap, labels, xl, eprompts, cfg):
        if fe.actor == "program" and xl.awaiting_merge in fe.entry.added:
            since = fe.entry.created_at
    return any(
        c.parent_id is None
        and c.user_id in cfg.program_actor_ids
        and c.created_at >= since
        and exec_comment_code(c.body) == GATE_STOP_CODE
        for c in snap.comments
    )


def decide_github_stop(
    snap: IssueSnapshot,
    labels: Labels,
    xl: ExecLabels,
    eprompts: Sequence[ExecPrompt],
    cfg: Config,
    now: datetime,
    problem: GhProblem,
    retried: bool = False,
) -> ExecDecision | None:
    """E25. What to do with an issue whose GitHub read failed; None = no decision this round (log only, the
    next round tries again, as before).

    - A working label or a start candidate (E19, E21) and an answer a retry will not change (the pull
      request and the repository both 404, 410, 422, other 4xx): ``E25_GITHUB_UNREADABLE`` at once.
    - The same with a transient error (network, 5xx, 401, 403, 408, 429): ``E25_GITHUB_UNAVAILABLE`` only
      when the step has waited ``GITHUB_TRANSIENT_MAX_ROUNDS`` rounds (``github_wait_since``) and the read
      was tried once more in this round (``retried``).
    - ``pixi-awaiting-merge``: nobody waits on the read and a person owns the gate, so the label stays. An
      answer that will not change gets one comment per gate (``E25_GITHUB_UNREADABLE_GATE``); a transient
      error gets none.
    """
    held = snap.label_ids & xl.flow
    lang = cfg.language
    cause, fix = (t.format(repo=problem.repo) for t in GITHUB_CAUSES[lang][problem.cause_key])
    message = " ".join(problem.message.split())
    if problem.status > 0:
        answer = f"HTTP {problem.status}: {message}"
    else:
        answer = ("no answer (%s)" if lang == "en" else "nincs válasz (%s)") % message
    params: dict[str, Any] = {
        "pr": f"{problem.repo}#{problem.number}",
        "what": GITHUB_READS[lang].get(problem.read, problem.read),
        "answer": answer,
        "cause": cause,
        "fix": fix,
    }
    if xl.awaiting_merge in held:
        if not problem.permanent or _gate_stop_written(snap, labels, xl, eprompts, cfg):
            return None
        return ExecDecision(row="E25", reason=GATE_STOP_CODE, comment=(GATE_STOP_CODE, params))
    working = held & xl.working
    if held - working:  # needs_human, a final label: not a step that reads GitHub
        return None
    leftover = frozenset({labels.awaiting}) & snap.label_ids
    if problem.permanent:
        code = "E25_GITHUB_UNREADABLE"
    else:
        v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
        since = github_wait_since(v)
        waited = (now - since).total_seconds()
        if not retried or waited < cfg.github_transient_max_rounds * cfg.schedule_interval_seconds:
            return None
        code = "E25_GITHUB_UNAVAILABLE"
        params["minutes"] = int(waited // 60)
        params["since"] = since.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return ExecDecision(
        row="E25", reason=code, add=frozenset({xl.needs_human}), remove=working | leftover, comment=(code, params)
    )
