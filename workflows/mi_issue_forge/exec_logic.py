"""Pure stage-2 (execution) decisions for mi-issue-forge, transitions E1-E26 (BER-980). No I/O, no clock.

The normative text is the stage-2 part of ``docs/02-allapotgep.md`` (cases 15-26 and the "Részletek"
sheet) of the spec repository, and ``docs/04-specifikacio.md``. This module is the decision half of
the second pass; ``execute.py`` (a later package) reads, calls these functions and writes.

No decision here carries a state change; the pass moves the status forward only in execute._move_forward (D-62).

Inputs are the stage-1 read models (``IssueSnapshot``, ``HistoryEntry``, ``Comment``, ``Session``) plus
``ExecLabels`` and the stage-2 prompts of the issue (``ExecPrompt``, built by ``exec_prompts_of``).
GitHub data is passed in as a ``GhView``. A decision that needs a pull request the view does not hold
raises ``NeedGitHub`` (the stage-1 ``NeedDuplicateTarget`` pattern): the caller fetches it and calls
again, so these functions stay pure and the number of GitHub calls stays minimal.

The program stores nothing. Rounds, send-back, findings and requests are read back from the history,
the program's own prompt comments and Pixi's replies since the latest E1 (``latest_e1_at``).

Two clocks, as in stage 1: a history entry's time is its ``updatedAt`` (``HistoryEntry.at``); the start
of an E1 is the ``createdAt`` of its entry, so a prompt written right after the label is always later.

The stage-2 code is split in four modules (BER-980 E19 redesign): ``exec_base`` (the types and small readers,
re-exported here), ``exec_timeline`` (the flow timeline and what is read back from it), this module (the
decisions of a step in progress, ``ExecView``) and ``exec_resume`` (the starts E1, E2, E19, E21 and the label
swap). The import direction is ``exec_resume`` -> ``exec_logic`` -> ``exec_timeline`` -> ``exec_base``; the one
call upwards, the E6 hook in ``decide_exec_in_progress``, is a function-level import.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import mi_issue_forge.merge_gate as mg
from mi_issue_forge.config import Config
from mi_issue_forge.exec_base import (  # noqa: F401  (the names this module re-exports)
    BUDGET_STOP_CODE,
    GATE_STOP_CODE,
    GITHUB_STOP_CODES,
    START_STATE_TYPES,
    TOO_MANY,
    ExecLabels,
    ExecPrompt,
    actor_of,
    exec_prompts_of,
    exec_session_state,
    parse_pr_url,
    reply_of,
)
from mi_issue_forge.exec_prompts import (
    ASSEMBLY_TEXT,
    CHECK_WORD,
    GATE_CODES,
    GATE_FIX_CODES,
    GITHUB_CAUSES,
    GITHUB_READS,
    NEXT_TEXT,
    PR_CHECK_TEXT,
    ExecContext,
    Finding,
    FixFirst,
    FixReply,
    ImplementReply,
    PrevFinding,
    Request,
    ReviewReply,
    exec_comment_code,
    finding_line,
    fix_first_text,
    gate_base,
    is_sent_back,
)
from mi_issue_forge.exec_timeline import (
    FlowEvent,
    _latest_e1_origin,
    exec_owns_needs_human,
    flow_timeline,
    gate_ids,
    human_after,
    requests_of,
    send_back_missing,
    sent_back_at_of,
    stage2_put_needs_human,
)
from mi_issue_forge.github import GhComment, PrFile, PullRequest, Repo, WorkflowRun
from mi_issue_forge.logic import (
    UNFINISHED_STATUSES,
    HistoryEntry,
    IssueSnapshot,
    GitAutomationRule,
    Labels,
    is_run_limit,
    label_set_at,
    last_human_action_at,
    step_errors,
)
from mi_issue_forge.prompts import description_repo, guides_listed

# --- constants --------------------------------------------------------------------------------

# A human moving the issue into one of these takes it over (E18). Triage is D-5; the others are the
# BER-980 list (completed, canceled, duplicate: closed; backlog). A move to a started or unstarted type
# never counts, whoever makes it: the Linear GitHub automation moves the issue to a review state as the PR
# author or as an integration (real BER-973, MIM-486, MIM-505).
EXEC_TAKEOVER_STATE_TYPES = frozenset({"completed", "canceled", "duplicate", "backlog", "triage"})
# Pixi putting the issue into one of these is an irregular step (E15). Spec 02: Done, Canceled,
# Duplicate or Backlog; the started states are allowed. DECISION (BER-980 M4, user 2026-10-20):
# Triage is an illegal move for Pixi too (E15_PIXI_MOVED); a person decides whether to move it back.
PIXI_FORBIDDEN_STATE_TYPES = frozenset({"completed", "canceled", "duplicate", "backlog", "triage"})
CODE_TYPES = ("Bug", "Feature", "Improvement")
RESEARCH = "Research"
# DECISION (BER-980 D-62, owner 2026-10-21 03:41:47 Budapest: "ha pixi elindul a vegrehajtassal inprogress-be kell rakni, ebbol csak
# user rakhatja visszafele barmelyik statuszba. Ha elkezdodott a review akkor review-ba keruljon az issue es visszafele csak a user
# rakhatja. Ha auto-merg(majd ha be lesz kotve) merge-i akkor done-ba keruljon es csak user mozgathatja vissza."): the program moves
# an issue only forward, at three events. The state of each event is the one Linear itself names: the team's Git automation rule
# (Team.gitAutomationStates, the rule without a target branch is the team's default) for the event start, review and merge. The
# program does not pick a state by its position or its name: a team has several started states
# and which of them is the first or the last is a guess, the Git automation rules are not.
STATUS_EVENT_ORDER = ("start", "review", "merge")  # an event later in this tuple is later in the life of an issue
# The two prompts and the merge that are the three events: the implement prompt (start), the review prompt (review), the program's
# own automatic merge (merge).
PROMPT_STATUS_EVENT = {"implement": "start", "pr_review": "review"}
MERGE_STATUS_EVENT = "merge"
# The state types the program may move an issue out of: Todo-like (unstarted) and the started states. Triage, Backlog, Canceled,
# Duplicate and every completed state are a person's (or Linear's) and are never touched.
MOVABLE_STATE_TYPES = frozenset({"unstarted", "started"})

# What the E15 comment says it expected. A prompt that asks for one json block expects the keys of the block; a
# prompt posted before the json block (``PromptMeta.json_reply`` false) expected the lines.
EXPECTED_REPLY = {
    "implement": "a ```json block with PR, Preview and Translation-only, or Needs human",
    "pr_review": (
        "a ```json block with Verdict, Risk, Risk basis, Needs a person, Previous findings, New findings, Blocked by "
        "and Translation-only"
    ),
    "fix": "a ```json block with Fixes, CI, Preview and Translation-only, or Needs human",
}
EXPECTED_REPLY_LINES = {
    "implement": "PR: and Preview:, or Needs human:",
    "pr_review": "Verdict:",
    "fix": "Fixes:, CI: and Preview:, or Needs human:",
}
CI_WAIT_REASONS = {mg.PENDING_CI: "E7_WAIT_CI", mg.PENDING_MERGEABLE: "E7_WAIT_MERGEABLE"}
LEFTOVER_REASON = "no fix has been made for this finding since the review"
# The word of a prompt kind in a comment (``EXEC_WORDS`` shows it in the language of the text).
STEP_WORD = {"implement": "implement", "pr_review": "review", "fix": "fix"}
NO_PR_CODES = frozenset({"url", "not_found", "no_pr"})  # the E4 failures that mean "no readable pull request"
# DECISION (BER-980 E19 redesign, user 2026-10-20): the row and the reason of the decision that sends the same step back to
# Pixi, by the code of the failure (D-28, D-29, D-30, D-49, D-51).
RETRY_ROWS = {
    "draft_base": ("E4", "E4_RETRY"),  # D-28
    "pr_link": ("E4", "E4_RETRY"),  # D-29
    "format": ("E15", "E15_RETRY_FORMAT"),  # D-30
    "no_commit": ("E13", "E13_NO_COMMIT_RETRY"),  # D-51
    "risk_quote": ("E7", "E7_RISK_QUOTE_RETRY"),  # D-49
    # DECISION (BER-985, owner 2026-10-21, D-64, D-49): the merge gate sends a zero quote, a conflict and a red CI back, and a
    # gate fix that pushed nothing goes back too.
    "risk_quote_none": ("E7", "E7_RISK_QUOTE_RETRY"),
    "conflict": ("E7", "E7_CONFLICT_FIX"),
    "ci_red": ("E7", "E7_CI_RED_FIX"),
    "gate_no_commit": ("E13", "E13_NO_COMMIT_RETRY"),
}
# The condition of the merge gate that each fixable failure covers (``GateResult.failed`` holds the conditions): the gate sends
# a failure back only when the failed conditions are exactly the ones the fixable failures cover.
GATE_COVERS = {"risk_quote": "risk", "risk_quote_none": "risk", "conflict": "head_and_mergeable", "ci_red": "ci"}
DRAFT_BASE_CODES = frozenset({"draft", "base"})  # the pull request failures Pixi fixes (D-28); anything else asks a person
SENT_BACK_BEFORE_RESTART_REASON = "this pull request was sent back before the restart"  # D-47
CLOSED_STATE_TYPES = frozenset({"completed", "canceled", "duplicate"})  # D-48: a person closed the issue
# DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest: "Legfeljebb 3 frissítés"): the program's own merge queue updates
# the branch of an approved pull request that is behind its base at most this many times, counted from the program's own
# E7_BRANCH_UPDATED comments since the latest E1 or the stop a person answered (``branch_updates``). Not a setting.
MAX_BRANCH_UPDATES = 3


# --- labels and read models -----------------------------------------------------------------------



@dataclass(frozen=True)
class GhView:
    """GitHub data of one pull request, fetched by the caller. ``pr`` None means 404; ``repo`` is the
    repository (its default branch is the base the PR-check expects). ``files`` and ``runs`` (the GitHub
    Actions workflow runs of the head commit) are read only when ``gate_loaded``; ``viewer_login``
    (``GET /user``) only when ``viewer_checked``. ``mentions`` are the pull request comments that mention Pixi,
    read only when ``mentions_checked`` (D-54); ``unreadable`` is set when an optional read (``NeedGitHub.optional``)
    failed, so the decision goes on without it. ``others`` are the views of the other pull requests read for the same decision
    (BER-980 D-54, ``execute._decide_with_github``): a decision that needs two pull requests, the one the issue follows and
    the one a reply names, holds both; a view in ``others`` has ``others == ()``."""

    repo_name: str
    number: int
    pr: PullRequest | None
    repo: Repo | None = None
    files: tuple[PrFile, ...] = ()
    runs: tuple[WorkflowRun, ...] = ()
    gate_loaded: bool = False  # files and workflow runs were read
    viewer_login: str | None = None
    viewer_checked: bool = False  # GET /user was read (real mode, merged pull request only)
    mentions: tuple[GhComment, ...] = ()  # BER-980 D-54: pull request comments that mention Pixi (not Pixi's own)
    mentions_checked: bool = False  # the conversation was read
    unreadable: bool = False  # an optional read failed (D-50 E18, D-54): the decision goes on without it
    # BER-985 D-90: how many commits the pull request is behind its base branch (None = unknown); ``behind_checked``: the
    # compare read ran, whatever it answered (a failed read leaves ``behind_by`` None and does not make the view unreadable)
    behind_by: int | None = None
    behind_checked: bool = False
    # BER-985 D-90: what the update check read about the head after the program's own branch update (``vouch`` is the answer of
    # ``merge_gate.vouch_update``); ``vouch_checked``: the reads ran
    vouch: mg.Vouch | None = None
    vouch_checked: bool = False
    others: tuple[GhView, ...] = ()  # BER-980 D-54: the views of the other pull requests this decision read (execute.py)


class NeedGitHub(Exception):
    """The decision needs this pull request. ``gate`` adds the file list and the GitHub Actions runs of the head
    commit; ``viewer`` adds the token's own login (``GET /user``, real mode, an already merged PR); ``mentions``
    adds the pull request's conversation (D-54); ``optional`` marks a read whose failure does not stop the step
    (the caller sets ``GhView.unreadable`` and the decision goes on); ``behind`` (BER-985 D-90) adds how far the head is
    behind its base, a read the caller never lets fail the step. BER-985 D-90: ``behind_required`` makes that read an ordinary
    one (a failure is a GitHub read failure, never "unknown"): a real merge or branch update decides on it; ``vouch_from`` is the
    reviewed commit of an approved pull request whose head moved after the program's own branch update: the caller reads what
    the new head is made of (``GhView.vouch``)."""

    def __init__(
        self,
        repo: str,
        number: int,
        gate: bool = False,
        viewer: bool = False,
        mentions: bool = False,
        optional: bool = False,
        behind: bool = False,
        behind_required: bool = False,
        vouch_from: str | None = None,
    ) -> None:
        super().__init__(f"{repo}#{number}")
        self.repo = repo
        self.number = number
        self.gate = gate
        self.viewer = viewer
        self.mentions = mentions
        self.optional = optional
        self.behind = behind
        self.behind_required = behind_required
        self.vouch_from = vouch_from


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
    # BER-985 D-90: (repo, number, expected head sha): the call that updates the branch, real mode only, before the merge call's
    # place; ``fallback`` is what a refusal other than 403/404 turns into, ``refused`` the stop for a 403/404
    # (``after_failed_update``)
    update: tuple[str, int, str] | None = None
    refused: ExecDecision | None = None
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
        "update": d.update is not None,
    }


# --- small helpers ----------------------------------------------------------------------------------


def noop(reason: str, row: str = "noop") -> ExecDecision:
    return ExecDecision(row=row, reason=reason)


_noop = noop  # the old name stays


def _wait(reason: str) -> ExecDecision:
    return ExecDecision(row="wait", reason=reason)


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


@dataclass(frozen=True)
class StatusMove:
    """BER-980 D-62: what the program does with the status for one event: ``state_id`` to move to (None: no move) and why."""

    state_id: str | None
    why: str  # moved, no_rule, ambiguous_rule, not_movable, already, behind_current, unnamed_started, wrong_target_type


def default_event_states(rules: Sequence[GitAutomationRule]) -> dict[str, str | None]:
    """The state of the team's default rule (no target branch) of each of the three events; None when the team has no such rule,
    or has several default rules for the event that name different states (then Linear does not say which one is the default)."""
    out: dict[str, str | None] = {}
    for event in STATUS_EVENT_ORDER:
        ids = {r.state_id for r in rules if r.event == event and not r.has_target_branch}
        out[event] = next(iter(ids)) if len(ids) == 1 else None
    return out


def forward_status_move(rules: Sequence[GitAutomationRule], current_id: str, current_type: str, event: str) -> StatusMove:
    """BER-980 D-62: the state to move an issue to when ``event`` (start, review or merge) happens, or why it stays where it is.

    The target is the state of the team's default Git automation rule for the event. The present position of the issue is the
    latest event whose target equals its state ("before start" for an unstarted state). The program moves only when the event
    is later than that position. A started state no default rule names is a person's: it is left.
    Triage, Backlog, Canceled, Duplicate and completed states are never moved. Start and review move only to a ``started``-type
    state; a ``completed`` target is accepted for the merge event only (so a rule that names Done for start or review never
    finishes an issue)."""
    if current_type not in MOVABLE_STATE_TYPES:
        return StatusMove(None, "not_movable")
    targets = default_event_states(rules)
    target = targets[event]
    if target is None:
        has_rule = any(r.event == event and not r.has_target_branch for r in rules)
        return StatusMove(None, "ambiguous_rule" if has_rule else "no_rule")
    wanted = "completed" if event == MERGE_STATUS_EVENT else "started"
    if next(r.state_type for r in rules if r.state_id == target) != wanted:
        return StatusMove(None, "wrong_target_type")
    if current_id == target:
        return StatusMove(None, "already")
    if current_type == "unstarted":
        return StatusMove(target, "moved")
    named = [i for i, e in enumerate(STATUS_EVENT_ORDER) if targets[e] == current_id]
    if not named:
        return StatusMove(None, "unnamed_started")
    if STATUS_EVENT_ORDER.index(event) > max(named):
        return StatusMove(target, "moved")
    return StatusMove(None, "behind_current")


def exec_pixi_moved_after(snap: IssueSnapshot, t: datetime, cfg: Config) -> bool:
    """Pixi changed a label, or moved the issue to Done, Canceled, Duplicate or Backlog, after ``t``."""
    for e in snap.history:
        if e.at <= t or actor_of(e, cfg) != "pixi":
            continue
        if e.added or e.removed or e.to_state_type in PIXI_FORBIDDEN_STATE_TYPES:
            return True
    return False


def moved_into_by_pixi(snap: IssueSnapshot, state_type: str, cfg: Config) -> bool:
    """The newest move into ``state_type`` was made by Pixi, or it is the program's own Done (then it is not a takeover).

    DECISION (BER-980 D-62): the Done the program writes after its automatic merge is not a person's closure."""
    for e in reversed(snap.history):
        if e.to_state_type == state_type:
            actor = actor_of(e, cfg)
            return actor == "pixi" or (actor == "program" and state_type == "completed")
    return False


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

    def fix_done(self, ep: ExecPrompt) -> bool:
        """A fix step that finished with a readable reply and no question."""
        if ep.kind != "fix" or not self.finished_ok(ep):
            return False
        reply = self.reply(ep)
        return isinstance(reply, FixReply) and reply.status == "ok" and reply.needs_human is None

    def counts_as_round(self, ep: ExecPrompt) -> bool:
        """A fix step that is a round: it finished, its reply is readable and it did not stop on a question. DECISION
        (BER-980 E19 redesign, user 2026-10-20): a fix that ended in Needs human (or that could not be read) uses no
        round, so the person's answer continues it under the same number (D-34). DECISION (BER-985, D-64): a fix the
        merge gate sent (a conflict, a red CI), its retries and a person's continuation of it under the same number
        are no round either: they answer no finding."""
        return self.fix_done(ep) and ep.meta.round not in self.gate_rounds

    @property
    def gate_rounds(self) -> frozenset[int | None]:
        """The numbers of the fix steps the merge gate sent (D-64)."""
        return frozenset(
            q.meta.round for q in self.ep
            if q.kind == "fix" and q.meta.fix_first is not None and q.meta.fix_first.code in GATE_FIX_CODES
        )

    @property
    def next_fix_number(self) -> int:
        """The number of the next new fix step: one past the highest number of the fix steps that count as a round or that the
        merge gate sent (D-64), so two fix prompts never share a number. A fix that stopped on a question counts neither: a
        step that restarts without a number of its own takes its number again, as it always did (D-34)."""
        return max(
            (q.meta.round or 0 for q in self.ep if q.kind == "fix" and (self.counts_as_round(q) or q.meta.round in self.gate_rounds)),
            default=0,
        ) + 1

    @property
    def rounds_used(self) -> int:
        """Fix steps done: the number of distinct rounds of the fix prompts that count as a round (``counts_as_round``).
        A retry reuses its round, and a step a person continues (E19) is done again under the same number. With
        contiguous numbers (everything written before the gate fixes) this is the highest number, as before."""
        return len({p.meta.round for p in self.ep if self.counts_as_round(p)})

    @property
    def person_boundary(self) -> datetime | None:
        """BER-985 D-64: the time of the newest stage-2 write of a gate label since the latest E1: the stop a person answers
        (the same border the requests are counted from). The tries of the merge gate count from it."""
        gates = gate_ids(self.xl)
        times = [
            fe.entry.created_at for fe in self.timeline
            if fe.stage2 and fe.entry.added & gates and (self.t1 is None or fe.entry.created_at > self.t1)
        ]
        return max(times) if times else None

    @property
    def reviews_done(self) -> int:
        return max((p.meta.round or 0 for p in self.ep if p.kind == "pr_review" and self.finished_ok(p)), default=0)

    @property
    def sent_back_at(self) -> datetime | None:
        """The newest send-back comment of the program since the latest E1."""
        return sent_back_at_of(self.snap, self.cfg, self.t1)

    def pr_sent_back_reason(self, pr_url: str | None) -> str | None:
        """BER-980 D-47: why this pull request may not be merged automatically because it was sent back, or None. A
        send-back comment or a manual-only add of the program counts when the issue followed this pull request then
        (the pull request of the newest earlier review or fix prompt; the reply of an implement step is not read: the
        terminals are filled only since the latest E1). A marker that cannot be placed counts for every pull request.
        The reason differs for a send-back in this run and one before the restart. DECISION (BER-980 E19 redesign, user
        2026-10-20): the mark belongs to the pull request and stays after a restart (D-47)."""
        if pr_url is None:
            return None
        cfg = self.cfg
        markers = [
            c.created_at
            for c in self.snap.comments
            if c.parent_id is None and c.user_id in cfg.program_actor_ids and is_sent_back(c.body)
        ]
        markers += [
            e.created_at for e in self.snap.history if self.xl.manual_only in e.added and actor_of(e, cfg) == "program"
        ]
        with_pr = [p for p in self.all_prompts if p.meta.pr_url]
        reason: str | None = None
        for t in markers:
            followed = next((p.meta.pr_url for p in reversed(with_pr) if p.created_at < t), None)
            if followed is not None and not self.same_pr(followed, pr_url):
                continue
            if self.t1 is None or t > self.t1:
                return mg.SENT_BACK_ONCE_REASON
            reason = SENT_BACK_BEFORE_RESTART_REASON
        return reason

    def pr_sent_back_before(self, pr_url: str | None) -> bool:
        """BER-980 D-47: whether this pull request was sent back before, in this run or before a restart (the merge
        gate's ``rounds`` condition then fails for good)."""
        return self.pr_sent_back_reason(pr_url) is not None

    def same_pr(self, a: str | None, b: str | None) -> bool:
        ra, rb = parse_pr_url(a, self.cfg), parse_pr_url(b, self.cfg)
        return ra == rb if ra is not None and rb is not None else a == b

    @property
    def budget(self) -> int:
        sb = self.sent_back_at
        if sb is None:
            return self.cfg.max_rounds
        before = len({p.meta.round for p in self.ep if self.counts_as_round(p) and p.created_at < sb})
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
        return p is not None and self.fix_done(p)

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

    def preview_reply(self, pr_url: str | None = None) -> ImplementReply | FixReply | None:
        """The newest readable implement or fix reply without a question. BER-980 TECH-B7 (B): with ``pr_url`` only the
        replies of that pull request count (the implement reply that opened it, the fix prompts that name it)."""
        for p in reversed(self.ep):
            if p.kind not in ("implement", "fix") or not self.finished_ok(p):
                continue
            reply = self.reply(p)
            assert isinstance(reply, (ImplementReply, FixReply))
            if reply.status != "ok" or reply.needs_human is not None:
                continue
            of = reply.pr_url if isinstance(reply, ImplementReply) else p.meta.pr_url
            if pr_url is not None and not self.same_pr(of, pr_url):
                continue
            return reply
        return None

    def preview(self, pr_url: str | None = None) -> str | None:
        """``Preview:`` of the newest readable implement or fix reply (a URL), None for "None: <why>" (and, with
        ``pr_url``, for a pull request no reply speaks of)."""
        reply = self.preview_reply(pr_url)
        return reply.preview if reply is not None else None

    def preview_note(self, pr_url: str | None = None) -> str | None:
        """The ``<why>`` of the newest reply's ``Preview: None: <why>``, else None (BER-980 TECH-B7 (C), Q2)."""
        reply = self.preview_reply(pr_url)
        return reply.preview_note if reply is not None and reply.preview is None else None

    # -- the human request

    def requests(self) -> tuple[Request, ...]:
        """Top-level comments of a person since the program's newest stage-2 add of needs_human or
        awaiting_merge after the latest E1, oldest first (``exec_timeline.requests_of``)."""
        return requests_of(
            self.snap, self.timeline, self.xl, self.labels, self.cfg, self.all_prompts, self.t1, self.e2_gate
        )

    # -- contexts of the three prompts

    def guides(self, pr_url: str | None = None) -> bool:
        """BER-980 D-96 (temporary): whether the prompt of this step points at the repository's HOW_TO guides, because the
        repository is on ``cfg.guides_repos``. With ``pr_url`` the pull request's repository decides (the pull request wins).
        Without one (the implement step, which runs before a pull request exists) the description's Repository line decides,
        and when that cannot be read, the repository of the pull request the issue already follows."""
        if not self.cfg.guides_repos:
            return False
        ref = parse_pr_url(pr_url, self.cfg)
        full = None if ref is not None else description_repo(self.snap.description)
        if ref is None and full is None:
            ref = parse_pr_url(self.pr_url(), self.cfg)
        if ref is not None:
            full = f"{self.cfg.github_owner}/{ref[0]}"
        return guides_listed(full, self.cfg.guides_repos)

    def ctx_implement(self, *, requests: tuple[Request, ...] | None = None) -> ExecContext:
        return ExecContext(
            kind="implement",
            requests=self.requests() if requests is None else requests,
            github_owner=self.cfg.github_owner,
            guides=self.guides(),
        )

    def ctx_review(self, pr_url: str, pr: PullRequest, round_: int | None = None) -> ExecContext:
        return ExecContext(
            kind="pr_review",
            requests=self.requests(),
            pr_url=pr_url,
            round=round_ if round_ is not None else self.reviews_done + 1,
            preview=self.preview(pr_url),
            preview_note=self.preview_note(pr_url),  # TECH-B7 (C), D-57: Pixi's reason when there is no preview
            head_sha=pr.head_sha,
            github_owner=self.cfg.github_owner,
            previous_findings=self.previous_findings(pr_url),
            next_finding=self.ledger().next_finding,
            guides=self.guides(pr_url),
        )

    def ctx_fix(self, pr_url: str, round_: int | None = None) -> ExecContext:
        return ExecContext(
            kind="fix",
            requests=self.requests(),
            pr_url=pr_url,
            round=round_ if round_ is not None else self.next_fix_number,
            preview=self.preview(pr_url),
            preview_note=self.preview_note(pr_url),
            findings=self.ledger(pr_url).open_blocking,
            github_owner=self.cfg.github_owner,
            guides=self.guides(pr_url),
        )


# --- GitHub ---------------------------------------------------------------------------------------


def view_of(gh: GhView | None, ref: tuple[str, int]) -> GhView | None:
    """The view of the pull request ``ref`` among ``gh`` and ``gh.others``, or None."""
    if gh is None:
        return None
    return next((v for v in (gh, *gh.others) if (v.repo_name, v.number) == ref), None)


def gh_view(
    gh: GhView | None,
    ref: tuple[str, int],
    *,
    gate: bool = False,
    viewer: bool = False,
    mentions: bool = False,
    optional: bool = False,
    behind: bool = False,
    behind_required: bool = False,
    vouch_from: str | None = None,
) -> GhView:
    """The view of the pull request ``ref``, or ``NeedGitHub`` when ``gh`` is not (yet) that. ``behind`` (BER-985 D-90)
    asks for the compare read of the head with its base, once; ``behind_required`` (D-90) makes a failure of it a GitHub read
    failure; ``vouch_from`` (D-90) asks for the reads that show what the head is made of, once. ``mentions`` asks for the
    conversation (D-54) and ``optional`` marks a read whose failure the decision lives with (``GhView.unreadable``); a view
    of the pull request answers both asks, and holds the conversation only when the caller read it (``mentions_checked``).
    A view that an optional read left unreadable answers only an optional ask: a decision that needs the pull request for
    real asks again."""
    repo, number = ref
    view = view_of(gh, ref)
    if (
        view is None
        or (gate and not view.gate_loaded and view.pr is not None)
        or (viewer and not view.viewer_checked)
        or (behind and not view.behind_checked and view.pr is not None)
        or (vouch_from is not None and not view.vouch_checked and view.pr is not None)
        or (view.unreadable and not optional)
    ):
        raise NeedGitHub(
            repo, number, gate=gate, viewer=viewer, mentions=mentions, optional=optional, behind=behind,
            behind_required=behind_required, vouch_from=vouch_from,
        )
    return view


_gh_view = gh_view  # the old name stays


def pr_label(ref: tuple[str, int] | None, pr_url: str | None) -> str:
    """``<repo>#<number>`` for the comments; the bare URL (or a placeholder) when it cannot be read."""
    if ref is not None:
        return f"{ref[0]}#{ref[1]}"
    return pr_url or "(unknown)"


_pr_label = pr_label  # the old name stays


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
    # BER-980 TECH-B4: the identifier is a whole word of the branch name (MIM-48 is not in a mim-482 branch): no letter
    # or digit before it, no digit after it.
    if not re.search(rf"(?<![A-Za-z0-9]){re.escape(identifier)}(?![0-9])", pr.head_ref, re.IGNORECASE):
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
    tries: int = 1,
) -> ExecDecision:
    """E4 / E6: the pull request cannot be worked on. Needs-human, with the three-part comment: ``E4_NO_PR``
    when no pull request could be read (``step`` is the step that was not started), else ``E4_PR_CHECK``
    (``after``: ``review`` after implement, ``continue`` after a fix). ``tries`` is how many times Pixi tried the step (D-28)."""
    lang = cfg.language
    table = PR_CHECK_TEXT[lang]
    if any(code in NO_PR_CODES for code, _ in failures):
        failed = "; ".join(table[code][0].format(**params) for code, params in failures if code in NO_PR_CODES)
        return _to_needs_human(row, reason, current, xl, "E4_NO_PR", failed=failed, step=step)
    shown = [(table[code][0].format(**params), table[code][1], table[code][2].format(**params)) for code, params in failures]
    failed = "; ".join(f"{what} ({CHECK_WORD[lang]}: {check})" for what, check, _ in shown)
    fix = ", ".join(dict.fromkeys(fix for _, _, fix in shown))
    return _to_needs_human(
        row, reason, current, xl, "E4_PR_CHECK", pr=pr, failed=failed, fix=fix, next=NEXT_TEXT[lang][after],
        tries=str(tries),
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


def to_needs_human(
    row: str, reason: str, current: str, xl: ExecLabels, code: str | None = None, **params: Any
) -> ExecDecision:
    return ExecDecision(
        row=row,
        reason=reason,
        add=frozenset({xl.needs_human}),
        remove=frozenset({current}),
        comment=(code, params) if code else None,
    )


_to_needs_human = to_needs_human  # the old name stays


def _e15(code: str, current: str, xl: ExecLabels, **params: Any) -> ExecDecision:
    """An E15 stop. ``step`` (the step Pixi was in) is added from the working label (M1)."""
    if "step" not in params:
        params["step"] = STEP_WORD[xl.kind_of(current)]
    return _to_needs_human("E15", code, current, xl, code, **params)


def _stop_before_prompt(
    d: ExecDecision, xl: ExecLabels, current: str | None, reason: str, comment: tuple[str, dict[str, Any]]
) -> ExecDecision:
    """The decision ``d`` that would post a prompt, turned into a stop that posts nothing: the flow label ``current`` (None
    for a start, whose ``remove`` already holds the label a person took off) comes off, pixi-needs-human goes on, and the
    program comment ``comment`` asks a person. The label and comment parts of ``d`` that belonged to the step (its flow
    label, SENT_BACK, a merge) are dropped."""
    return replace(
        d,
        reason=reason,
        add=frozenset({xl.needs_human}),
        remove=d.remove | (frozenset({current}) if current else frozenset()),
        send_back=False,
        prompt=None,
        comment=comment,
        comment_text=None,
        merge=None,
        update=None,
        fallback=None,
        refused=None,
        log_event=None,
        log={},
    )


def without_review_method(d: ExecDecision, xl: ExecLabels, current: str | None, path: str, owner: str) -> ExecDecision:
    """A decision that would post a review prompt, when the review method file cannot be read: the
    prompt tells the reviewer to read that file first, so the program posts nothing, takes the flow label ``current``
    (None for a start, whose ``remove`` already holds the label a person took off) off, and asks a person with
    pixi-needs-human and a comment. The continuation of that stop runs the review (``exec_resume._continue_stop``)."""
    assert d.prompt is not None and d.prompt[0] == "pr_review"
    return _stop_before_prompt(d, xl, current, "REVIEW_METHOD_UNREADABLE", ("REVIEW_METHOD_UNREADABLE", {"path": path, "owner": owner}))


def without_reply_format(
    d: ExecDecision, xl: ExecLabels, current: str | None, path: str, owner: str, detail: str
) -> ExecDecision:
    """A decision that would post a prompt of any step, when the reply format file that prompt names cannot be used (it
    cannot be read, or its keys differ from what the program's reader of the step knows): the program posts nothing,
    takes the flow label ``current`` off, and asks a person with pixi-needs-human and a comment that names the step, the
    file and what is wrong with it. The continuation of that stop runs the step the comment names
    (``exec_resume._continue_stop``)."""
    assert d.prompt is not None
    params = {"step": STEP_WORD[d.prompt[0]], "path": path, "owner": owner, "detail": detail}
    return _stop_before_prompt(d, xl, current, "REPLY_FORMAT_UNREADABLE", ("REPLY_FORMAT_UNREADABLE", params))


def e8_after_failed_put(d: ExecDecision, status: int, message: str) -> ExecDecision:
    """The E8 that replaces an E7 whose PUT did not answer 200 (spec: "merge call returned …")."""
    assert d.fallback is not None and d.fallback.comment is not None
    code, params = d.fallback.comment
    failed = f"merge call returned {status}: {message}"
    return replace(d.fallback, comment=(code, {**params, "failed": failed}), log={**d.fallback.log, "merge_status": status})


def after_failed_update(d: ExecDecision, status: int, message: str) -> ExecDecision:
    """BER-985 D-90: what replaces an E7 branch update whose PUT did not answer 202. A 403 or 404 is a refusal that every round
    would meet again (the token or the proxy lacks the right): the stop ``d.refused``, with GitHub's answer in it. Any other
    status (422, 5xx, ...) writes nothing now and is tried again next round (``d.fallback``: a noop inside the clock, the E8
    after it, ``mirrors e8_after_failed_put``)."""
    if status in (403, 404):
        assert d.refused is not None and d.refused.comment is not None
        code, params = d.refused.comment
        return replace(
            d.refused, comment=(code, {**params, "answer": f"HTTP {status}: {message}"}),
            log={**d.refused.log, "update_status": status},
        )
    assert d.fallback is not None
    log = {**d.fallback.log, "update_status": status}
    if d.fallback.comment is None:
        return replace(d.fallback, log=log)
    code, params = d.fallback.comment
    return replace(
        d.fallback, comment=(code, {**params, "failed": f"update-branch answered {status}: {message}"}), log=log
    )


# --- E1, E2, E19, E21: starts ---------------------------------------------------------------------


def start_blocker(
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


def type_gate(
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


def manual_only(row: str, code: str, xl: ExecLabels) -> ExecDecision:
    return ExecDecision(row=row, reason=code, add=frozenset({xl.manual_only}), comment=(code, {}))


_start_blocker = start_blocker  # the old names stay
_type_gate = type_gate
_manual_only = manual_only


# --- in progress: E3-E18, E20, E22, E24 ------------------------------------------------------------


def tries_of(p: ExecPrompt) -> int:
    """BER-980 K4: which try of its step the prompt ``p`` is: the number in its "Fix this first (try n of max)" paragraph,
    1 for a prompt without one. The program stores no counter; the number lives in the posted prompt (``PromptMeta``)."""
    return p.meta.fix_first.try_no if p.meta.fix_first is not None else 1


def retry_context(v: ExecView, p: ExecPrompt, gh: GhView | None) -> ExecContext | None:
    """The context that posts the prompt ``p`` again: the same kind, round, review number, requests and stop line, with the
    state of the findings and of the preview as they were when ``p`` was written (the view without ``p`` and what came
    after it, so a readable reply of ``p`` itself is not counted twice). None when the step cannot be posted again: the pull
    request is gone or not open (the caller then asks a person)."""
    before = replace(v, ep=tuple(q for q in v.ep if q.created_at < p.created_at))
    if p.kind == "implement":
        ctx = before.ctx_implement()
    else:
        pr_url = p.meta.pr_url
        ref = parse_pr_url(pr_url, v.cfg)
        if ref is None or pr_url is None:
            return None
        pr = _gh_view(gh, ref).pr
        if pr is None or pr.state != "open":
            return None
        ctx = before.ctx_review(pr_url, pr, p.meta.round) if p.kind == "pr_review" else before.ctx_fix(pr_url, p.meta.round)
    return replace(ctx, stopped=p.meta.stopped)


def auto_retry(
    v: ExecView, current: str, p: ExecPrompt, code: str, fallback: ExecDecision, *, gh: GhView | None = None,
    try_no: int | None = None, **params: Any
) -> ExecDecision:
    """BER-980 K4 (D-28..D-32, D-49, D-51): send the same step back to Pixi with the failure ``code`` named, while it has tries
    left; else ``fallback``, the decision that asks a person.

    The decision posts the prompt ``p`` again (``retry_context``) with a closing paragraph "Fix this first (try n of max)": the
    label stays, nothing else is written. The try is counted in the prompt itself (``tries_of``), one counter for every failure
    kind of the step (the E14 technical retry copies the paragraph and does not count). ``params`` are the facts of the failure,
    handed to ``fix_first_text`` under the names its renderer reads (``exec_prompts.fix_first_text``, byte-equal to the spec
    goldens): ``draft_base``: ``pr`` (the pull request as ``repo#number``), ``failures`` (``["draft", "base"]`` in the order they
    failed), ``base`` and ``default`` (when the base is wrong); ``pr_link``: ``failure`` (``url`` | ``not_found``), ``got`` (the
    PR: line) and ``pr``; ``format``: ``problem`` (the ``ReplyProblem`` of the reply);
    ``no_commit`` and ``gate_no_commit``: ``sha``; ``risk_quote``: ``lines``; ``risk_quote_none``: none. ``gh`` is the pull
    request of a review or fix prompt (read again, as the E14 retry does). DECISION (BER-980 E19 redesign, user 2026-10-20):
    three tries, then a person (D-32).

    DECISION (BER-985, D-64): ``try_no`` is the tries so far when the caller counts them itself (the merge gate counts them
    per pull request, ``gate_try_no``). A retry of a prompt that carries a merge-gate paragraph (a gate fix whose reply
    could not be read, or pushed nothing) keeps the gate sentence and adds its own after it (" Also: "), under the gate's
    code, so the counter goes on and the prompt still says what the gate wants."""
    cfg = v.cfg
    n = tries_of(p) if try_no is None else try_no
    if n >= cfg.max_tries_per_step:
        return fallback
    ctx = retry_context(v, p, gh)
    if ctx is None:
        return fallback
    row, reason = RETRY_ROWS[code]
    structured = ("failures", "problem", "problem_params")  # a list and a ReplyProblem go to the renderer as they are
    text = fix_first_text(code, p.kind, cfg.language, **{k: val if k in structured else str(val) for k, val in params.items()})
    keep = p.meta.fix_first
    if keep is not None and keep.code in GATE_CODES and code not in GATE_CODES:
        also = ASSEMBLY_TEXT[cfg.language]["fix_first_also"].format(text=text)
        fix = FixFirst(n + 1, cfg.max_tries_per_step, keep.code, gate_base(cfg.language, keep) + also)
    else:
        fix = FixFirst(n + 1, cfg.max_tries_per_step, code, text)
    return ExecDecision(row=row, reason=reason, prompt=(p.kind, replace(ctx, fix_first=fix)))


def _auto(
    v: ExecView, current: str, p: ExecPrompt, code: str, fallback: ExecDecision, recheck: str | None, gh: GhView | None,
    **params: Any,
) -> ExecDecision:
    """``auto_retry``, except for a person's recheck (K6): a person fixed what the check found, so a failure asks a person."""
    if recheck == "person":
        return fallback
    return auto_retry(v, current, p, code, fallback, gh=gh, **params)


def needs_human_pr_url(v: ExecView) -> str | None:
    """BER-980 D-36: the pull request URL in the newest implement or fix prompt's ``Needs human:`` reply, when there is
    one (``ExecView.pr_url()`` never sees it: that URL feeds the review, the awaiting-merge gate and the E14 retry)."""
    for p in reversed(v.ep):
        if p.kind == "pr_review":
            continue
        if not v.finished_ok(p):
            return None
        reply = v.reply(p)
        assert isinstance(reply, (ImplementReply, FixReply))
        link = reply.needs_human_pr_url if reply.status == "ok" and reply.needs_human is not None else None
        # D-42: the reader takes the first pull request URL of any owner; only one of the issue's repository owner
        # counts (``parse_pr_url``), anything else is no link and a person decides
        return link if parse_pr_url(link, v.cfg) is not None else None
    return None


def _reply_error(
    v: ExecView, current: str, p: ExecPrompt, reply: ImplementReply | ReviewReply | FixReply, gh: GhView | None,
    recheck: str | None = None,
) -> ExecDecision:
    """E15 for a reply that cannot be read. DECISION (BER-980 E19 redesign, user 2026-10-20): while the step has tries left it
    goes back to Pixi with the exact problem (D-30); the third failure is the E15 stop. A reply without a named problem asks
    a person at once."""
    status, kind = reply.status, p.kind
    expected = (EXPECTED_REPLY if p.meta.json_reply else EXPECTED_REPLY_LINES)[kind]
    if status == "truncated":
        stop = _e15("E15_TRUNCATED", current, v.xl)
    elif status == "wrong_step":
        stop = _e15("E15_WRONG_STEP", current, v.xl, expected=expected)
    else:
        stop = _e15("E15_UNREADABLE", current, v.xl, expected=expected)
    problem = reply.problem
    if problem is None:
        return stop
    return _auto(v, current, p, "format", stop, recheck, gh, problem=problem)


def _send_back_missing(v: ExecView, current: str) -> bool:
    return send_back_missing(v.snap, v.timeline, v.xl, v.labels, v.cfg, current, v.sent_back_at)


def build_label_prompt(v: ExecView, current: str, gh: GhView | None, row: str, reason: str) -> ExecDecision:
    """E6 and E14: the prompt of the label (or the retry of the failed prompt), after a fresh PR read."""
    # E14 repeats the failed prompt (its own kind); E6 posts the prompt of the label.
    kind = v.p.kind if row == "E14" and v.p is not None else v.xl.kind_of(current)
    send_back = False
    if row == "E6":
        send_back = _send_back_missing(v, current)
    p = v.p
    # DECISION (BER-980 E19 redesign, user 2026-10-20): a prompt posted again carries what the posted one carried: the E14 retry
    # the try of its "Fix this first" paragraph (it does not count as a try, so the loop is closed, D-30) and the stop line
    # (D-38); the program's own E6 the stop line when it posts the step of the prompt it repairs.
    keep = p is not None and (row == "E14" or p.kind == kind)

    def again(ctx: ExecContext) -> ExecContext:
        if not keep or p is None:
            return ctx
        return replace(ctx, stopped=p.meta.stopped, fix_first=p.meta.fix_first if row == "E14" else None)

    if kind == "implement":
        return ExecDecision(row=row, reason=reason, send_back=send_back, prompt=("implement", again(v.ctx_implement())))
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
    return ExecDecision(row=row, reason=reason, send_back=send_back, prompt=(kind, again(ctx)))


_build_label_prompt = build_label_prompt  # the old name stays


def _text_list(lines: Sequence[str], lang: str) -> str:
    return "\n".join(lines) if lines else ASSEMBLY_TEXT.get(lang, ASSEMBLY_TEXT["en"])["none"]


def _decide_needs_human(v: ExecView, current: str, p: ExecPrompt) -> ExecDecision:
    """E5: Pixi replied ``Needs human:``. DECISION (BER-980 E19 redesign, owner 2026-10-22): "pixi szabalyosan ahogy elvarjuk
    needs human -t kert, ezt fel tudjuk ismerni, nem? ilyenkor nem kene automatanak rogton needs human cimket raknia ra es
    varnia emberre?" The stop for a person is the only answer, whatever the pull request the text names: D-31 (a draft with a
    green CI goes back to Pixi to be marked ready) and D-56 (a CI that still runs is waited for) are withdrawn. The stop says
    so in a comment (D-37)."""
    xl = v.xl
    return ExecDecision(
        row="E5", reason="E5_NEEDS_HUMAN", add=frozenset({xl.needs_human}), remove=frozenset({current}),
        comment=("E5_NEEDS_HUMAN", {"step": STEP_WORD[p.kind]}),
    )


def _decide_implement(
    v: ExecView, current: str, p: ExecPrompt, reply: ImplementReply, gh: GhView | None, recheck: str | None = None,
) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    if reply.needs_human is not None:
        return _decide_needs_human(v, current, p)
    ref = parse_pr_url(reply.pr_url, cfg)
    view = _gh_view(gh, ref) if ref is not None else None
    failed = pr_check_failures(v.snap.identifier, reply.pr_url, view, cfg)
    if failed:
        return _pr_check_stop(
            v, current, p, failed, ref, reply.pr_url, "E4_PR_CHECK", "review", gh, recheck
        )
    assert view is not None and view.pr is not None and reply.pr_url is not None
    return ExecDecision(
        row="E3",
        reason="E3_REVIEW",
        add=frozenset({xl.code_review}),
        remove=frozenset({current}),
        prompt=("pr_review", v.ctx_review(reply.pr_url, view.pr)),
    )


def _pr_check_stop(
    v: ExecView, current: str, p: ExecPrompt, failed: Sequence[tuple[str, dict[str, str]]],
    ref: tuple[str, int] | None, url: str | None, reason: str, after: str, gh: GhView | None, recheck: str | None,
) -> ExecDecision:
    """E4: the pull request of a reply failed the check. DECISION (BER-980 E19 redesign, user 2026-10-20): Pixi gets the same
    step back when it is only a draft and a wrong base (D-28) or a link that is not a pull request or not found after an
    implement (D-29); any other failure, alone or with those, asks a person with every failure in the comment."""
    stop = _e4(
        "E4", reason, current, v.xl, v.cfg, failed, step="review", pr=_pr_label(ref, url), after=after,
        tries=tries_of(p),
    )
    codes = {code for code, _ in failed}
    if p.kind == "implement" and codes <= {"url", "not_found"}:
        got = "url" if "url" in codes else "not_found"
        return _auto(v, current, p, "pr_link", stop, recheck, gh, failure=got, got=url or "(none)", pr=_pr_label(ref, url))
    if codes <= DRAFT_BASE_CODES:
        params: dict[str, Any] = {"pr": _pr_label(ref, url), "failures": [code for code, _ in failed]}
        for code, facts in failed:
            if code == "base":
                params.update(base=facts["base"], default=facts["default"])
        return _auto(v, current, p, "draft_base", stop, recheck, gh, **params)
    return stop


def _decide_fix(
    v: ExecView, current: str, p: ExecPrompt, reply: FixReply, gh: GhView | None, recheck: str | None = None,
) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    if reply.needs_human is not None:
        return _decide_needs_human(v, current, p)
    pr_url = p.meta.pr_url or v.pr_url()
    ref = parse_pr_url(pr_url, cfg)
    if ref is None or pr_url is None:
        return _no_pr("E4", "E4_PR_CHECK", current, xl, cfg, step="review")
    view = _gh_view(gh, ref)
    if view.pr is None or view.pr.state != "open":
        return _e24(current, xl, view.pr, "review", _pr_label(ref, pr_url))
    failed = [f for f in pr_check_failures(v.snap.identifier, pr_url, view, cfg) if f[0] != "not_open"]
    if failed:
        return _pr_check_stop(v, current, p, failed, ref, pr_url, "E4_PR_CHECK_AFTER_FIX", "continue", gh, recheck)
    # DECISION (BER-980 E19 redesign, user 2026-10-20): a reply with a Fixed line (the request's too) and no new commit on the
    # pull request goes back to Pixi in the same round: the fix has to be pushed (D-51). Only Not fixed lines need no commit.
    claimed = [r for r in (*reply.fixes, reply.request) if r is not None and r.status == "Fixed"]
    # DECISION (BER-985, owner 2026-10-21, D-64): a fix the merge gate sent (a conflict, a red CI) answers no finding, so its
    # reply claims nothing; it always needs a new head, whatever the reply says. The step is a gate fix by its number, so a
    # person's continuation of it counts too.
    if p.meta.round in v.gate_rounds and view.pr.head_sha == last_review_head(v, pr_url):
        # The {failed} slot of the stop comment is English in en and hu alike: every gate reason (``merge_gate`` conditions,
        # ``failed_summary``) is English by design, because it carries names, numbers and paths. This sentence follows them.
        stop = to_needs_human(
            "E13", "E13_GATE_NO_COMMIT", current, xl, "E7_GATE_NEEDS_HUMAN", pr_url=pr_url, tries=tries_of(p),
            failed=f"no new commit after the fix: the head is still {view.pr.head_sha[:7]}",
        )
        return _auto(v, current, p, "gate_no_commit", stop, recheck, gh, sha=view.pr.head_sha[:7])
    if claimed and view.pr.head_sha == last_review_head(v, pr_url):
        # The stop after the third try has a comment of its own (E13_NO_COMMIT, en + hu): it says what is missing and what a
        # person can do (the text is Claude-written, D-22).
        stop = to_needs_human(
            "E13", "E13_NO_COMMIT", current, xl, "E13_NO_COMMIT",
            tries=tries_of(p), pr=_pr_label(ref, pr_url), sha=view.pr.head_sha[:7],
        )
        return _auto(v, current, p, "no_commit", stop, recheck, gh, sha=view.pr.head_sha)
    return ExecDecision(
        row="E13",
        reason="E13_REVIEW",
        add=frozenset({xl.code_review}),
        remove=frozenset({current}),
        prompt=("pr_review", v.ctx_review(pr_url, view.pr)),
    )


def last_review_head(v: ExecView, pr_url: str | None = None) -> str | None:
    """BER-980 K8, D-51: the commit the newest review prompt of the pull request judged (its ``head_sha``); None without one."""
    for q in reversed(v.ep):
        if q.kind == "pr_review" and q.meta.head_sha and (pr_url is None or v.same_pr(q.meta.pr_url, pr_url)):
            return q.meta.head_sha
    return None


def observed_merge(v: ExecView, pr: PullRequest, pr_url: str | None) -> tuple[frozenset[str], dict[str, Any]]:
    """BER-980 D-50, TECH-26: a merged pull request has been seen (E20, V10; E18 no longer reads it, TECH-26 override). Returns the labels to take off besides the
    flow label ((pixi-would-merge when the merged commit is not the one the review judged), and the fields of the
    ``mi_issue_forge_merge_seen`` line, which write every judgement with its commit and the merged commit."""
    judged = last_review_head(v, pr_url)
    xl = v.xl
    stale = xl.would_merge is not None and xl.would_merge in v.snap.label_ids and judged != pr.head_sha
    fields = {
        "issue": v.snap.identifier,
        "repo": pr.repo,
        "pr": pr.number,
        "judged_sha": judged,
        "merged_head_sha": pr.head_sha,
        "merge_commit_sha": pr.merge_commit_sha,
        "would_merge_removed": stale,
    }
    return (frozenset({xl.would_merge}) if stale and xl.would_merge is not None else frozenset()), fields


def stale_would_merge(v: ExecView) -> frozenset[str]:
    """BER-980 D-50: ``{pixi-would-merge}`` when the label is on the issue (a new judgement or a send-back makes it stale),
    else nothing. ``ExecLabels.would_merge`` may be None."""
    would = v.xl.would_merge
    return frozenset({would}) if would is not None and would in v.snap.label_ids else frozenset()


def _decide_review(
    v: ExecView, current: str, p: ExecPrompt, reply: ReviewReply, gh: GhView | None,
    recheck: str | None = None, wait_since: datetime | None = None,
) -> ExecDecision:
    xl, cfg = v.xl, v.cfg
    if reply.verdict == "Needs human":
        # DECISION (BER-980 E19 redesign, user 2026-10-20): the stop of a review says so in a comment, as every stop that
        # waits for a person does (D-37); a person's answer runs the review again (D-33).
        return ExecDecision(
            row="E12", reason="E12_NEEDS_HUMAN", add=frozenset({xl.needs_human}), remove=frozenset({current}),
            comment=("E12_NEEDS_HUMAN", {}),
        )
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
    return _decide_approve(v, current, p, reply, ledger, gh, recheck, wait_since)


def gate_try_no(v: ExecView, pr_url: str) -> int:
    """BER-985 D-64, D-32: the tries of the merge gate so far for this pull request: the highest ``try`` of the send-back
    paragraphs of a gate failure (conflict, red CI, a Risk basis without a usable quote) since the latest E1 or the latest
    stop a person answered (``ExecView.person_boundary``), 1 when none was sent. One counter for all four failures."""
    boundary = v.person_boundary
    return max(
        (
            q.meta.fix_first.try_no for q in v.ep
            if q.meta.fix_first is not None and q.meta.fix_first.code in GATE_CODES
            and v.same_pr(q.meta.pr_url, pr_url) and (boundary is None or q.created_at > boundary)
        ),
        default=1,
    )


@dataclass(frozen=True)
class UpdateMark:
    """One ``E7_BRANCH_UPDATED`` comment of the program for a pull request: when it was written and the commit the branch was
    updated from (the head GitHub was asked to update)."""

    created_at: datetime
    from_sha: str | None


_BACKTICKED_SHA = re.compile(r"`([0-9a-f]{40})`")


def update_marks(v: ExecView, pr_url: str) -> list[UpdateMark]:
    """BER-985 D-90: the program's own branch updates of this pull request since the latest E1, oldest first. The program
    stores nothing: a mark is its ``E7_BRANCH_UPDATED`` comment on the Linear issue (top level, written by the program's app,
    read back from its first line in either language), for this pull request (the link in the text), with the commit it was
    updated from (the first backticked 40-hex word). A person's comment that copies the text is no mark."""
    cfg = v.cfg
    want = parse_pr_url(pr_url, cfg)
    marks: list[UpdateMark] = []
    for c in v.snap.comments:
        if c.parent_id is not None or c.user_id not in cfg.program_actor_ids:
            continue
        if v.t1 is not None and c.created_at <= v.t1:
            continue
        if exec_comment_code(c.body) != "E7_BRANCH_UPDATED":
            continue
        if want is None or want not in {parse_pr_url(word.rstrip(".,;:)"), cfg) for word in c.body.split()}:
            continue
        found = _BACKTICKED_SHA.search(c.body)
        marks.append(UpdateMark(c.created_at, found.group(1) if found else None))
    return sorted(marks, key=lambda m: m.created_at)


def branch_updates(v: ExecView, pr_url: str) -> int:
    """BER-985 D-90 (Q2): how many branch updates the program made to this pull request since the latest E1 or the stop a person
    answered (``ExecView.person_boundary``, the border ``gate_try_no`` counts from too). Not the D-64 counter: that one counts
    Pixi's tries at what Pixi can fix (a conflict, a red CI, a Risk quote); an update is the base moving under the pull
    request, which is other people's merges and not Pixi failing. One person's answer resets both."""
    boundary = v.person_boundary
    return sum(1 for m in update_marks(v, pr_url) if boundary is None or m.created_at > boundary)


def _gate_fix_text(
    cfg: Config, code: str, result: mg.GateResult, pr: PullRequest, ref: tuple[str, int], pr_url: str
) -> str:
    """The gate sentence of a fix step for a conflict or a red CI (the closing paragraph of the fix prompt)."""
    if code == "conflict":
        return fix_first_text(code, "fix", cfg.language, pr=_pr_label(ref, pr_url), base=pr.base_ref)
    return fix_first_text(code, "fix", cfg.language, sha=pr.head_sha[:7], failed=result.condition("ci").reason)


def _gate_continue(
    v: ExecView, current: str, code: str, result: mg.GateResult, pr: PullRequest, ref: tuple[str, int], pr_url: str,
    not_merged: Any,
) -> ExecDecision:
    """BER-985 (away decision 3, 2026-10-21): a person answered the stop after the third failure of the merge gate, the pull
    request head did not move, and the gate was read again (``recheck == "continue"``, from ``exec_resume``). The gate has
    failed on something Pixi can fix, so the step that can fix it runs, not the step that stopped: the comment does not tell
    why the gate stopped (its ``{failed}`` is free text), the gate read now does.

    - a Risk basis (no quote, or quotes that are not in the diff) is the reviewer's own output, and only a review can make
      it good: the review runs again under the next review number, with the person's comment;
    - a conflict or a red CI (in that order, as everywhere) is for Pixi: a fix step with the person's comment as the
      request. Its number is a gate-fix number, so it eats no review round and keeps the no-commit check (D-64): the last
      gate fix's number of this pull request again, and when there is none, a new number that the gate paragraph below
      puts in ``gate_rounds``.
      The paragraph is always carried: it is the try counter, which starts again after the person (``gate_try_no``), so this
      fix is try 2 of 3 (the first reading counted as try 1, as everywhere else), it uses that try, and the third failure
      after it stops again."""
    xl, cfg = v.xl, v.cfg
    stale = stale_would_merge(v)  # a send-back is not a yes (D-50)
    if code in ("risk_quote", "risk_quote_none"):
        return ExecDecision(
            row="E19", reason="E19_TO_CODE_REVIEW", add=frozenset({xl.code_review}), remove=frozenset({current}) | stale,
            prompt=("pr_review", v.ctx_review(pr_url, pr)),
        )
    n = gate_try_no(v, pr_url)
    if n >= cfg.max_tries_per_step:  # (cannot happen after a person, who resets the count; a guard for a tiny limit)
        return not_merged(mg.failed_summary(result))
    last = next(
        (q.meta.round for q in reversed(v.ep)
         if q.kind == "fix" and q.meta.round is not None and q.meta.fix_first is not None and q.meta.fix_first.code in GATE_FIX_CODES
         and v.same_pr(q.meta.pr_url, pr_url)),
        None,
    )
    fix = FixFirst(n + 1, cfg.max_tries_per_step, code, _gate_fix_text(cfg, code, result, pr, ref, pr_url))
    return ExecDecision(
        row="E19", reason="E19_TO_FIXING", add=frozenset({xl.fixing}), remove=frozenset({current}) | stale,
        prompt=("fix", replace(v.ctx_fix(pr_url, round_=last if last is not None else v.next_fix_number), fix_first=fix)),
    )


def gate_send_back(
    v: ExecView, current: str, p: ExecPrompt, code: str, result: mg.GateResult, pr: PullRequest,
    ref: tuple[str, int], pr_url: str, recheck: str | None, gh: GhView | None, not_merged: Any,
) -> ExecDecision:
    """BER-985 D-64, D-49, D-32: the approved pull request fails the merge gate on something Pixi can fix. The Risk basis
    failures send the review back (the same review number), a conflict and a red CI start a fix step; the third failure asks
    a person (``E7_GATE_NEEDS_HUMAN``). A person's recheck (K6) goes to E8 as before: a person has just looked at it. The continuation after the stop
    (``recheck == "continue"``) has its own route, ``_gate_continue``."""
    xl, cfg = v.xl, v.cfg
    if recheck == "person":
        return not_merged(mg.failed_summary(result))
    if recheck == "continue":
        return _gate_continue(v, current, code, result, pr, ref, pr_url, not_merged)
    stale = stale_would_merge(v)
    n = max(gate_try_no(v, pr_url), tries_of(p) if code in ("risk_quote", "risk_quote_none") else 1)
    stop = to_needs_human(
        "E7", "E7_GATE_NEEDS_HUMAN", current, xl, "E7_GATE_NEEDS_HUMAN", pr_url=pr_url, tries=n,
        failed=mg.failed_summary(result),
    )
    stop = replace(stop, remove=stop.remove | stale)  # a judgement that is not a yes takes a stale pixi-would-merge off (D-50)
    if n >= cfg.max_tries_per_step:
        return stop
    if code == "risk_quote":
        return auto_retry(v, current, p, code, stop, gh=gh, try_no=n, lines="; ".join(result.risk_quote_missing))
    if code == "risk_quote_none":
        return auto_retry(v, current, p, code, stop, gh=gh, try_no=n)
    # a conflict or a red CI: the fix step, with a number of its own that answers no finding
    fix = FixFirst(n + 1, cfg.max_tries_per_step, code, _gate_fix_text(cfg, code, result, pr, ref, pr_url))
    return ExecDecision(
        row=RETRY_ROWS[code][0], reason=RETRY_ROWS[code][1], add=frozenset({xl.fixing}),
        remove=frozenset({current}) | stale,
        prompt=("fix", replace(v.ctx_fix(pr_url, round_=v.next_fix_number), fix_first=fix)),
    )


def translation_claimed(v: ExecView, pr_url: str, reply: ReviewReply) -> bool:
    """BER-985 D-76: Pixi's newest readable implement or fix reply for this pull request says ``Translation-only: yes``
    (with the project's check, its command and output) and the review says ``confirmed``. A reply with no line, or any
    other value, is no claim. This is only the claim: the merge gate still needs the CI of the head to be green before it
    grants the translation limits (``merge_gate._size``), and a ``yes`` that is not true is a blocking finding."""
    pixi = v.preview_reply(pr_url)
    return pixi is not None and pixi.translation_only == "yes" and reply.translation_only == "confirmed"


def _decide_approve(
    v: ExecView, current: str, p: ExecPrompt, reply: ReviewReply, ledger: Ledger, gh: GhView | None,
    recheck: str | None = None, wait_since: datetime | None = None,
) -> ExecDecision:
    """E7 (real merge), E8 (not merged, or the merge-jelzes), or a wait for CI / mergeable. ``wait_since`` (K6) is
    the time the CI wait is counted from; None = the end of the review session."""
    xl, cfg = v.xl, v.cfg
    pr_url = p.meta.pr_url or ""
    lang = cfg.language
    shadow = (not cfg.auto_merge) and cfg.auto_merge_shadow
    real = cfg.auto_merge is True
    non_blocking = [finding_line(f) for f in ledger.non_blocking]
    # DECISION (BER-980 E19 redesign, user 2026-10-20): a judgement that is not a "yes" takes a stale pixi-would-merge off
    # (D-50).
    stale = stale_would_merge(v)

    def not_merged(failed: str) -> ExecDecision:
        return ExecDecision(
            row="E8",
            reason="E8_NOT_MERGED",
            add=frozenset({xl.awaiting_merge}),
            remove=frozenset({current}) | stale,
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
            step="merge check", pr=_pr_label(ref, pr_url), after="review", tries=tries_of(p),
        )
    # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest): the program's own queue updates a branch that is behind its base, so
    # the head can be a commit the review never saw. It is the reviewed commit with the base merged in only when
    # ``vouch_update`` can show it from GitHub's own answers; the reads are asked only when the head moved and the program
    # updated this pull request (an ``E7_BRANCH_UPDATED`` comment of its own). A head that moved any other way is a moved head
    # as before (the head condition fails). Never in shadow mode: the program updates nothing there.
    reviewed = p.meta.head_sha or ""
    # Only an update written after this review was asked can have moved the head under it: an earlier one belongs to a review
    # before (the update's own new review), and a push that came after that review is a moved head for a person (E8).
    marks = [m for m in update_marks(v, pr_url) if m.created_at > p.created_at]
    vouch: mg.Vouch | None = None
    if real and marks and pr.head_sha != reviewed:
        vouch = _gh_view(gh, ref, gate=True, vouch_from=reviewed).vouch
    if real and pr.merged:
        view = _gh_view(gh, ref, gate=True, viewer=True)
        if (
            (pr.head_sha == p.meta.head_sha or (vouch is not None and vouch.ok and vouch.head == pr.head_sha))
            and view.viewer_login is not None
            and pr.merged_by == view.viewer_login
        ):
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
    if vouch is not None and not vouch.ok and pr.state == "open" and not pr.merged and not pr.draft:
        # Q1 (D-90): the program moved the head itself and cannot vouch for the result: the approval has to be given again, so
        # the new head gets a new review at once (no person first). Each update costs at most one review, and updates stop at
        # ``MAX_BRANCH_UPDATES``.
        return ExecDecision(
            row="E7",
            reason="E7_UPDATE_REVIEW",
            prompt=("pr_review", v.ctx_review(pr_url, pr)),
            comment=(
                "E7_UPDATE_NEW_REVIEW",
                {"pr_url": pr_url, "reviewed": reviewed[:7], "head": pr.head_sha[:7], "base": pr.base_ref,
                 "why": mg.vouch_why_text(vouch, pr.base_ref, lang)},
            ),
            log_event="mi_issue_forge_exec_update_review",
            log={"issue": v.snap.identifier, "repo": pr.repo, "pr": pr.number, "reviewed_sha": reviewed,
                 "head_sha": pr.head_sha, "why": vouch.why},
        )
    since = wait_since or (p.session.ended_at if p.session is not None else None) or p.created_at
    if marks:  # the CI of the updated head runs from the update, not from the review (D-90)
        since = max(since, marks[-1].created_at)
    waited = (v.now - since).total_seconds()
    # DECISION (BER-980 E19 redesign, user 2026-10-20): the "sent back" mark belongs to the pull request, not to the issue,
    # and survives a restart (D-47).
    sent_back_reason = v.pr_sent_back_reason(pr_url)
    result = mg.merge_gate(
        pr=pr, files=view.files, runs=view.runs, review=reply, review_head_sha=p.meta.head_sha or "",
        rounds_used=v.rounds_used, sent_back=sent_back_reason is not None, repo_name=ref[0],
        waited_seconds=waited, cfg=cfg, shadow=shadow,
        default_branch=view.repo.default_branch if view.repo is not None else None,  # D-43
        sent_back_reason=sent_back_reason,  # D-47
        translation_claimed=translation_claimed(v, pr_url, reply),  # D-76
        vouch=vouch if real else None,  # D-90
    )
    if result.pending is not None:
        return _wait(CI_WAIT_REASONS[result.pending])
    if shadow:
        # DECISION (BER-985, owner 2026-10-21, D-90): the verdict says how far the pull request is behind its base. One
        # compare read, asked only now that the verdict is due (never in the CI wait), only in shadow mode; it changes
        # nothing, and a read that failed leaves ``behind_by`` None ("unknown").
        behind_by = _gh_view(gh, ref, gate=True, behind=True).behind_by
        add = {xl.awaiting_merge}
        if result.would_merge and xl.would_merge is not None:
            add.add(xl.would_merge)
        return ExecDecision(
            row="E8",
            reason="E8_SHADOW_YES" if result.would_merge else "E8_SHADOW_NO",
            add=frozenset(add),
            remove=frozenset({current}) | (frozenset() if result.would_merge else stale),
            comment=("E8_SHADOW", {}),
            comment_text=mg.shadow_comment(
                result, pr=pr, method=cfg.merge_method, non_blocking=non_blocking, lang=lang, behind_by=behind_by
            ),
            log_event="mi_issue_forge_would_merge",
            log=mg.would_merge_log_fields(
                result, issue=v.snap.identifier, pr=pr, method=cfg.merge_method, behind_by=behind_by
            ),
        )
    if not result.would_merge:
        # DECISION (BER-985, owner 2026-10-21, D-64, D-49): with AUTO_MERGE on, a failure that only Pixi can fix (a Risk basis that
        # quotes no line or lines that are not in the diff, a merge conflict, a red CI), when it is the only thing that failed,
        # goes back to Pixi; anything else is E8. A CI that was not waited for under a lone conflict does not count.
        failed = {c.name for c in result.failed} - set(result.neutral)
        fixable = [c for c in result.pixi_fixable if GATE_COVERS[c] in failed]
        if fixable and failed == {GATE_COVERS[c] for c in fixable}:
            return gate_send_back(v, current, p, fixable[0], result, pr, ref, pr_url, recheck, gh, not_merged)
        return not_merged(mg.failed_summary(result))
    # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest, "A program saját queue-ja"): before a real merge the lag is read
    # again (a required read: a failure is a GitHub read failure, never "unknown"). A branch that is behind is updated
    # (GitHub merges the base into it, CI runs again on the new head); the merge comes only when the lag is 0, with the
    # sha of the head that was vouched for.
    behind = _gh_view(gh, ref, gate=True, behind=True, behind_required=True).behind_by
    if behind is None:  # (cannot happen with a required read: a guard)
        return _wait("E7_WAIT_BEHIND")
    if behind > 0:
        return _update_or_wait(v, current, pr, ref, pr_url, behind, marks, waited, stale, not_merged)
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


def _commits(lang: str, n: int) -> str:
    return f"{n} commit" if lang == "hu" or n == 1 else f"{n} commits"


def _update_or_wait(
    v: ExecView, current: str, pr: PullRequest, ref: tuple[str, int], pr_url: str, behind: int, marks: Sequence[UpdateMark],
    waited: float, stale: frozenset[str], not_merged: Any,
) -> ExecDecision:
    """BER-985 D-90: the approved pull request passes every merge condition but is ``behind`` commits behind its base.

    - the newest update was asked from this very head and the head has not changed: GitHub has not done it yet, so wait
      (``E7_WAIT_UPDATE``), and give up with E8 after ``CI_WAIT_MAX_SECONDS`` since that update;
    - ``MAX_BRANCH_UPDATES`` updates are made already: a person (``E7_UPDATE_LIMIT``);
    - otherwise ask GitHub to update the branch (``E7_UPDATE_BRANCH``): nothing but the call and a comment is written here,
      the labels stay. A refusal (403, 404) is a stop that names the missing right; any other answer writes nothing and is
      tried again next round, until the clock of the review (or the last update) runs out (``after_failed_update``)."""
    xl, cfg = v.xl, v.cfg
    lang = cfg.language
    last = marks[-1] if marks else None
    if last is not None and last.from_sha == pr.head_sha:
        since_update = (v.now - last.created_at).total_seconds()
        if since_update < cfg.ci_wait_max_seconds:
            return _wait("E7_WAIT_UPDATE")
        return not_merged(
            f"the branch update was accepted, but the head is still {pr.head_sha[:7]} after {int(since_update // 60)} min"
        )
    done = branch_updates(v, pr_url)
    if done >= MAX_BRANCH_UPDATES:
        stop = to_needs_human(
            "E7", "E7_UPDATE_LIMIT", current, xl, "E7_UPDATE_LIMIT", pr_url=pr_url, base=pr.base_ref,
            behind=_commits(lang, behind), limit=MAX_BRANCH_UPDATES,
        )
        return replace(stop, remove=stop.remove | stale)  # a judgement that is not a yes takes a stale pixi-would-merge off (D-50)
    fields = {
        "pr_url": pr_url, "base": pr.base_ref, "behind": _commits(lang, behind), "from_sha": pr.head_sha,
        "count": done + 1, "limit": MAX_BRANCH_UPDATES,
    }
    retry = (
        noop("E7_UPDATE_RETRY", "E7")
        if waited < cfg.ci_wait_max_seconds
        else not_merged("update-branch answered {status}: {message}")
    )
    refused = to_needs_human(
        "E25", "E25_GITHUB_UPDATE_REFUSED", current, xl, "E25_GITHUB_UPDATE_REFUSED", pr_url=pr_url, base=pr.base_ref,
        behind=_commits(lang, behind), owner=cfg.github_owner, repo=ref[0], number=ref[1], answer="",
    )
    return ExecDecision(
        row="E7",
        reason="E7_UPDATE_BRANCH",
        update=(ref[0], ref[1], pr.head_sha),
        comment=("E7_BRANCH_UPDATED", fields),
        fallback=retry,
        refused=replace(refused, remove=refused.remove | stale),
        log_event="mi_issue_forge_exec_branch_update",
        log={"issue": v.snap.identifier, "repo": ref[0], "pr": ref[1], "from_sha": pr.head_sha, "base": pr.base_ref,
             "behind_by": behind, "update_no": done + 1},
    )


def decide_reply(
    v: ExecView,
    current: str,
    p: ExecPrompt,
    gh: GhView | None,
    *,
    recheck: Literal["person", "technical", "continue"] | None = None,
    wait_since: datetime | None = None,
) -> ExecDecision:
    """The decision on Pixi's reply to the prompt ``p`` of the working label ``current``: the reply error (E15), or
    the implement, fix or review branch (E3-E13). ``decide_exec_in_progress`` ends here.

    BER-980 K6 (D-27 addition): ``exec_resume`` runs it again for a stopped step with ``recheck`` ("person": a
    person fixed what the check found, so a failure asks a person instead of sending the step back to Pixi;
    "technical": the stop was not the reply's fault, so the whole decision, the automatic send-back too, runs) and
    ``wait_since`` (the time the CI wait is counted from, passed on to the merge gate).
    BER-985: "continue" is the answer to the stop of the merge gate after a review that approved (``_gate_continue``)."""
    reply = v.reply(p)
    if reply.status != "ok":
        return _reply_error(v, current, p, reply, gh, recheck)
    if isinstance(reply, ImplementReply):
        return _decide_implement(v, current, p, reply, gh, recheck)
    if isinstance(reply, FixReply):
        return _decide_fix(v, current, p, reply, gh, recheck)
    return _decide_review(v, current, p, reply, gh, recheck, wait_since)


def _decide_takeover(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config, now: datetime,
    gh: GhView | None, current: str, state_type: str,
) -> ExecDecision:
    """E18: a person moved the issue to a closed, Backlog or Triage state. DECISION (BER-980 E19 redesign, user 2026-10-20):
    Done, Canceled and Duplicate take the working label and pixi-execute off, Backlog and Triage only the working label
    (D-48). TECH-26 override (owner, 2026-10-21T08:40:20Z, "Minden címke lemegy"): Done, Canceled and Duplicate take
    pixi-would-merge off too, when it is on the issue, whether or not the merged commit is the judged one and whether or not
    anything was merged; Pixi's verdict stays in the shadow comment. Nothing is read from GitHub for it. The type label is
    never touched (owner, 2026-10-21T09:10:49Z, "Maradjon")."""
    if state_type not in CLOSED_STATE_TYPES:
        return ExecDecision(row="E18", reason="E18_TAKEOVER_STATE", remove=frozenset({current}))
    remove = {current, xl.execute}
    if xl.would_merge is not None and xl.would_merge in snap.label_ids:
        remove.add(xl.would_merge)
    return ExecDecision(row="E18", reason="E18_TAKEOVER_CLOSED", remove=frozenset(remove))


def _mentions_pixi(body: str, login: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_-])@{re.escape(login)}(?![A-Za-z0-9_-])", body, re.IGNORECASE) is not None


def _pixi_mention(v: ExecView, gh: GhView | None) -> GhComment | None:
    """BER-980 D-54: the oldest comment of the pull request this issue follows that mentions Pixi, written since the border
    (the later of the latest E1 and the latest ``E26_PIXI_IN_PR`` comment) by anyone but Pixi itself; None when there is
    none, when the issue follows no pull request yet, or when the conversation could not be read (the step then goes on, as if
    nobody had mentioned Pixi). The decision asks for the conversation only here, at a working label. The check always runs
    on the pull request the issue follows, also when a reply names another one (the decision holds a view of each)."""
    cfg = v.cfg
    ref = parse_pr_url(v.pr_url(), cfg)
    if ref is None:
        return None
    view = _gh_view(gh, ref, mentions=True, optional=True)
    if view.unreadable or not view.mentions_checked:
        return None
    border = v.t1
    for c in v.snap.comments:
        if c.parent_id is None and c.user_id in cfg.program_actor_ids and exec_comment_code(c.body) == "E26_PIXI_IN_PR":
            border = c.created_at if border is None else max(border, c.created_at)
    login = cfg.pixi_github_login
    for c in sorted(view.mentions, key=lambda c: c.created_at):
        if (c.author or "").lower() == login.lower() or not _mentions_pixi(c.body, login):
            continue
        try:
            when = datetime.fromisoformat(c.created_at.replace("Z", "+00:00"))
        except ValueError:
            return c  # a time that cannot be read cannot be shown to be old
        if border is None or when > border:
            return c
    return None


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
            return _decide_takeover(snap, labels, xl, eprompts, cfg, now, gh, current, st)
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
            # DECISION (BER-980 E19 redesign, user 2026-10-20): when another commit was merged than the one the review judged,
            # pixi-would-merge goes too, and the line writes both commits (D-50).
            stale, fields = observed_merge(v, pr, v.pr_url())
            return ExecDecision(
                row="E20", reason="E20_MERGED", remove=frozenset({current, xl.execute}) | stale,
                log_event="mi_issue_forge_merge_seen", log=fields,
            )
        if pr.state == "closed":
            return _noop("E22_PR_CLOSED", "E22")
        return _noop("gate_waiting")

    # --- a working label
    p = v.p
    state = v.state
    mention = _pixi_mention(v, gh)
    if mention is not None:
        # DECISION (BER-980 E19 redesign, user 2026-10-20): Pixi mentioned in the pull request since the step began would start a
        # second Pixi on it: stop and ask a person (E26, D-54).
        ref = parse_pr_url(v.pr_url(), cfg)
        return _to_needs_human(
            "E26", "E26_PIXI_IN_PR", current, xl, "E26_PIXI_IN_PR", pr=_pr_label(ref, v.pr_url()), url=mention.html_url
        )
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
        # DECISION (BER-980 label swap, user 2026-10-20): a working label a person put on a stopped issue is
        # checked before its step starts (D-40). The checks live in ``exec_resume`` (imported here, inside the
        # function: ``exec_resume`` imports this module). SKELETON (S0): ``decide_label_swap`` is today's E6 for every
        # label; the S5b slice adds the checks and leaves the program's own E6 (a repair after a crash) as it is.
        from mi_issue_forge.exec_resume import decide_label_swap

        return decide_label_swap(v, current, gh)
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
    return decide_reply(v, current, p, gh)


# --- E25: GitHub answers that stop a step (BER-980 J2 and V12, user 2026-10-20) --------------------------


@dataclass(frozen=True)
class GhProblem:
    """What the last failed GitHub read said. ``status`` 0 means no HTTP answer (network error or timeout,
    ``message`` is the exception class); ``permanent`` is an answer a retry will not change; ``cause_key`` is
    a key of ``GITHUB_CAUSES``."""

    repo: str
    number: int
    read: str  # pull | repo | pull_files | workflow_runs | pr_conversation | user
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


def github_transient_since(v: ExecView) -> datetime:
    """V12: the moment the grace for a transient GitHub error starts: ``github_wait_since``, and, when the newest flow event is
    a person's (a returning issue or a label swap), not before the quiet time ends.

    DECISION (BER-980 E19 redesign, user 2026-10-20) D-45, D-52, V12: such a step reads GitHub only after the quiet time (the last
    person's action plus ``HUMAN_QUIET_SECONDS``). Counted from the removal, the first read after the 5 minutes could already be
    due, and one transient error plus the retry in the same round would stop the step with E25 at once, although the grace of
    ``GITHUB_TRANSIENT_MAX_ROUNDS`` rounds was meant to start when the program can first act. The 60 minutes of the CI wait
    keep counting from ``github_wait_since`` (D-25)."""
    since = github_wait_since(v)
    if v.timeline and v.timeline[-1].actor == "human":
        last = last_human_action_at(v.snap, v.cfg)
        if last is not None:
            since = max(since, last + timedelta(seconds=v.cfg.human_quiet_seconds))
    return since


def github_transient_due(
    snap: IssueSnapshot, labels: Labels, xl: ExecLabels, eprompts: Sequence[ExecPrompt], cfg: Config, now: datetime
) -> bool:
    """A transient GitHub error has lasted ``GITHUB_TRANSIENT_MAX_ROUNDS`` rounds since the step became due.
    Only a working label or a start candidate can stop on it; a gate (pixi-awaiting-merge) never does."""
    if (snap.label_ids & xl.flow) - xl.working:
        return False
    v = ExecView.build(snap, labels, xl, eprompts, cfg, now)
    return (now - github_transient_since(v)).total_seconds() >= cfg.github_transient_max_rounds * cfg.schedule_interval_seconds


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
      when the step has waited ``GITHUB_TRANSIENT_MAX_ROUNDS`` rounds (``github_transient_since``) and the read
      was tried once more in this round (``retried``).
    - ``pixi-awaiting-merge``: nobody waits on the read and a person owns the gate, so the label stays. An
      answer that will not change gets one comment per gate (``E25_GITHUB_UNREADABLE_GATE``); a transient
      error gets none.
    """
    held = snap.label_ids & xl.flow
    lang = cfg.language
    cause, fix = (t.format(repo=problem.repo, login=cfg.pixi_github_login) for t in GITHUB_CAUSES[lang][problem.cause_key])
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
        since = github_transient_since(v)
        waited = (now - since).total_seconds()
        if not retried or waited < cfg.github_transient_max_rounds * cfg.schedule_interval_seconds:
            return None
        code = "E25_GITHUB_UNAVAILABLE"
        params["minutes"] = int(waited // 60)
        params["since"] = since.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return ExecDecision(
        row="E25", reason=code, add=frozenset({xl.needs_human}), remove=working | leftover, comment=(code, params)
    )
