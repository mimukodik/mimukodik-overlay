"""The mi-issue-forge delivery state machine.

Phases: start → plan (planner, plan check, re-planner, gate 1) → implement →
open PRs → [CI → review (code review + security review, security fixer) →
risk → (gate 2) → merge] until merged → done. A run started by a mode switch
(RESUME_TRIGGER) continues from the phase its predecessor saved, or starts
from the beginning without the grace period when there is no such state.

Sandboxes: each task starts in a new sandbox (a new thread key). The
continuations are the single repair turn after an answer failed the schema
check (it goes to the same sandbox, because the answer it fixes is there) and
going on after a model provider error (429, 5xx, overload, a model-API
timeout): the turn waits, until the reset the error gives or 30 seconds
doubling, at most 15 minutes in total for the turn with its retry and
repair, and goes on in the same sandbox; a reset farther away asks a person.
A person's pixi-stop interrupts a running turn: every turn declares
interrupt_on, and the issue is also read right before each turn, so a stop
added just before a turn waits there. After the label comes off,
thread_status decides: when the turn's sandbox still exists, the same
thread gets the continue-after-stop prompt around the turn's own task;
otherwise a new thread gets that task unchanged and the issue gets a comment.
A failed status read asks for help and then asks the platform again. An
interrupted turn whose stop label is already gone always restarts at once.
Any other failed turn is retried once in
a new sandbox. One turn covers every repository of the step. While a turn
runs (its retry and repair included), the issue carries `pixi-working`.

Facts: branches, heads, commits and CI come from GitHub; an agent's answer
only adds its summary, deviations and responses.

Durability rules (the handler may replay from the top after any suspension):
- Every external call runs inside `ctx.step` with a deterministic name built
  from a monotonic sequence, so a replay reuses the checkpointed result.
- A failed call is checkpointed as a failure value, never raised out of the
  step, so a replay takes exactly the same path; the retry runs under the next
  step name. After the retries a person is asked to help (pixi-needs-human).
- Agent turns carry stable `message_id` / `idempotency_key` values derived from
  the step name, so a replayed turn returns the original execution.
- Waits with a timeout run inside a step, so the timeout outcome is
  checkpointed too.
- Wall-clock time is only read inside steps; sampling hashes the issue id.
"""

from __future__ import annotations

import asyncio
import inspect
import math
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from workflows.mi_issue_forge import labels, slots
from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge.agent_output import extract_json_object, final_json_kind
from workflows.mi_issue_forge.ci import CiResult, evaluate_ci
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.events import (
    BELL_EVENT_TYPE,
    EVENT_TYPE,
    RESUME_TRIGGER,
    bell_correlation,
    ci_topic,
    gate_token,
    issue_topic,
    latest_run,
    marker_line,
    run_marker,
    run_tag,
    slot_topic,
    stop_signal_prefix,
    task_topic,
)
from workflows.mi_issue_forge.github import GitHubClient, GitHubError
from workflows.mi_issue_forge.labels import LABEL_SPECS
from workflows.mi_issue_forge.prompts import (
    change_request_prompt,
    ci_fix_prompt,
    conflict_prompt,
    continue_after_stop_prompt,
    continue_prompt,
    implement_prompt,
    plan_check_prompt,
    planner_prompt,
    re_planner_prompt,
    repair_prompt,
    review_prompt,
    risk_prompt,
    security_fix_prompt,
)
from workflows.mi_issue_forge.provider_errors import ProviderFailure, provider_failure
from workflows.mi_issue_forge.risk import (
    Level,
    RiskDecision,
    decide,
    hard_rule_reasons,
    is_sampled,
)
from workflows.mi_issue_forge.schemas import (
    ChangeRequestFix,
    CiFix,
    ConflictFix,
    Implementation,
    Plan,
    PlanCheck,
    RePlan,
    Review,
    ReviewWithoutEarlier,
    Risk,
    SecurityFix,
    format_errors,
)
from workflows.mi_issue_forge.tracker import (
    IssueTracker,
    LabelActor,
    MissingLabelError,
    TrackerComment,
    TrackerIssue,
)

# Labels a new run removes when it starts, so nothing from an earlier run
# (an old approval, a stale risk level) carries over.
STALE_LABELS = tuple(
    name
    for name in LABEL_SPECS
    if name not in (labels.SKIP, labels.HUMAN_REVIEW, labels.PRIORITY, labels.STOP)
)
# Phases at which a run saves its state (workflow key-value store); a run
# started with RESUME_TRIGGER continues from the saved one.
PHASES = ("planning", "plan_gate", "implementing", "loop", "review_gate", "merging")
# Decision gates: a resumed run waits on the one its predecessor posted.
DECISION_GATES = ("plan", "review")
#: Saved phases that wait at a decision gate (a resumed run goes there first).
DECISION_PHASES = ("plan_gate", "review_gate")
# Gates a person opens by removing a label (the others: by adding one).
REMOVAL_GATES = frozenset({"input", "human"})
# What an open question gate also saves, so a resumed run can give the answer
# to the agent that asked: the agent's role and the answers of its turn so far.
GATE_EXTRA_KEYS = ("role", "answers", "label_missing")
# Agents whose prompt shows no issue discussion (only the comments since the
# latest help request): an answer to their question given while nothing ran
# reaches them only through the answers of their turn.
ANSWERED_ROLES = ("ci_fix", "conflict")
# The dedupe key of a stop-label comment whose author cannot be read: a fixed
# key per kind, so it never matches an app addition's own key.
_UNREADABLE = "unreadable"
# Decision labels cleared right before a gate is posted: only a decision made
# for this gate counts.
GATE_DECISION_LABELS: dict[str, tuple[str, ...]] = {
    "plan": (labels.PLAN_APPROVED, labels.PLAN_CHANGES),
    "review": (labels.REVIEW_APPROVED, labels.REVIEW_CHANGES),
}
GATE_OWN_LABELS: dict[str, frozenset[str]] = {
    "plan": frozenset(
        {
            labels.PLAN_READY,
            labels.PLAN_CHECK_FAILED,
            labels.PLAN_APPROVED,
            labels.PLAN_CHANGES,
        }
    ),
    "review": frozenset(
        {labels.REVIEW_READY, labels.REVIEW_APPROVED, labels.REVIEW_CHANGES}
    ),
    "input": frozenset({labels.NEEDS_INPUT}),
    "human": frozenset({labels.NEEDS_HUMAN}),
    "comment": frozenset(),
}
PR_URL_RE = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)")
# A link in an issue description, and the file types that count as a video.
LINK_RE = re.compile(r"https?://[^\s)\]>\"'<]+")
VIDEO_EXTENSIONS = (".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi")
# The first line of a push block in a change summary: **owner/repo** — `branch`.
PUSH_BLOCK_RE = re.compile(r"^\*\*([\w.-]+/[\w.-]+)\*\* — `([^`]+)`$", re.MULTILINE)
TIMEOUT_MARKER = "timed out waiting for event"
# Pauses between in-process retries of one external call (seconds).
RETRY_DELAYS: tuple[float, ...] = (2.0, 10.0)
# A model provider error: the longest a turn waits in total before it asks a
# person, and the first wait when the error gives no reset time (it doubles).
PROVIDER_MAX_WAIT_SECONDS = 15 * 60
PROVIDER_FIRST_WAIT_SECONDS = 30
# Compare-and-swap attempts for the shared slot record.
SLOT_CAS_ATTEMPTS = 20
REDISCOVER = "rediscover"
HELPED = "helped"
# The slot steps that ask the platform about the other runs in the record:
# the ones that take, keep or wait for a slot. Giving one back asks nobody.
SLOT_STATE_CHECKED = frozenset({"take", "renew", "boundary", "adopt"})
# Code review categories that are cleanup, not correctness (Claude Code
# 2.1.310 /code-review). A skipped finding of any other category is treated as
# a correctness finding.
CLEANUP_CATEGORIES = frozenset(
    {"reuse", "simplification", "efficiency", "altitude", "conventions"}
)
# The security review keeps findings with confidence 8 or more (its step 3).
MIN_SECURITY_CONFIDENCE = 8

Check = Callable[[dict[str, Any]], list[str]]


def _epoch_seconds(text: str) -> float | None:
    """A tracker timestamp as Unix time, or None when it cannot be read."""
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def _priority_time_detail(key: str, value: Any) -> str:
    return (
        f"{key}: pixi-priority was added by a person, but its time in the "
        f'Linear history is "{value}"'
    )


class StopRun(Exception):
    """Ends the run early (pixi-skip)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class TurnFailure:
    title: str
    details: tuple[str, ...]
    #: No answer passed the check: the first answer failed it, and the repair
    #: turn's answer failed it too (a repair turn that gave no answer is a
    #: technical failure or a model provider stop).
    invalid: bool = False


@dataclass
class GateHold:
    """A run at a human step: when its slot is due back (wall clock) and the
    newest human activity it has seen (tracker time)."""

    seen: str
    until: float | None = None


@dataclass
class WaitBudget:
    """The provider waits of one turn with its retry and repair: at most 15
    minutes in all, and the backoff goes on where it was."""

    waited: int = 0
    waits: int = 0


@dataclass(frozen=True)
class TurnResult:
    """One agent turn: its answer, or why it failed."""

    ok: bool
    text: str = ""
    error: str = ""
    #: The failed turn's terminal event as the host reports it (status,
    #: error, error_code, reason); empty when the turn had none.
    detail: Mapping[str, Any] | None = None
    #: Set when a provider error outlasted the wait: a person must help.
    provider: ProviderFailure | None = None
    #: The thread the turn ended in, including a restart after a stop: the
    #: interrupted sandbox is reused when it still exists.
    thread: str = ""


def _is_video(name: str) -> bool:
    path = name.split("?", 1)[0].split("#", 1)[0].rstrip(".,;:!")
    return path.lower().endswith(VIDEO_EXTENSIONS)


def existing_video(issue: TrackerIssue) -> str:
    """A video of the issue (an attachment, or a link to a video file in the
    description): it counts as the before recording of a UI change."""
    for attachment in issue.attachments:
        url = str(attachment.get("url") or "")
        if url and (_is_video(str(attachment.get("title") or "")) or _is_video(url)):
            return url
    for link in LINK_RE.findall(issue.description):
        link = link.rstrip(".,;:!")
        if _is_video(link):
            return link
    return ""


def ui_check(ui: Mapping[str, Any], before_video: str) -> Check:
    """A finished implementation of a UI change reports the browser test and
    every recording it needs, or says in `missing` why one was not made."""

    def check(data: dict[str, Any]) -> list[str]:
        if data.get("status") != "done":
            return []
        verification = data.get("ui_verification")
        if not verification:
            return [
                (
                    "ui_verification: the plan changes the UI; report the browser test "
                    "and the recordings"
                )
            ]
        missing = {m["what"] for m in verification["missing"]}
        errors = []
        if verification["browser_test"] == "not_done" and "browser_test" not in missing:
            errors.append(
                "ui_verification: the browser test was not done; say in missing why not"
            )
        moments = ["after"]
        if ui.get("before_recording") and not before_video:
            moments.insert(0, "before")
        for moment in moments:
            made = [r for r in verification["recordings"] if r["moment"] == moment]
            if not made and moment not in missing:
                errors.append(
                    f"ui_verification: no {moment} recording; record it or say in "
                    "missing why not"
                )
            if ui.get("kind") == "interaction" and made and not any(
                r["kind"] == "video" for r in made
            ):
                errors.append(
                    "ui_verification: an interaction needs a video, not a screenshot "
                    f"({moment})"
                )
        return errors

    return check


def repo_check(expected: Sequence[str]) -> Check:
    """Every expected repository appears once, nothing else."""

    def check(data: dict[str, Any]) -> list[str]:
        got = [str(r["repo"]) for r in data.get("repositories") or []]
        errors = []
        missing = [r for r in expected if r not in got]
        extra = [r for r in got if r not in expected]
        if missing:
            errors.append(f"repositories: missing {', '.join(missing)}")
        if extra:
            errors.append(f"repositories: not part of this step: {', '.join(extra)}")
        return errors

    return check


_RESPONSES_KEY = "responses"


def _valid_ids_line(key: str, ids: Sequence[str]) -> str:
    if not ids:
        return f"{key}: the valid ids are none; leave `{key}` empty"
    return f"{key}: the valid ids are {', '.join(ids)}"


def responses_check(
    field: str, ids: Sequence[str], *, when_done: bool = True, key: str = _RESPONSES_KEY
) -> Check:
    """Every id gets exactly one entry in `key` (with `when_done`, only for a
    final answer: status `done`, or `plan` for a re-plan).
    Any id error ends with the valid ids line."""

    def check(data: dict[str, Any]) -> list[str]:
        if when_done and data.get("status") not in ("done", "plan"):
            return []
        got = [str(r[field]) for r in data.get(key) or []]
        errors = []
        missing = [i for i in ids if i not in got]
        if missing:
            errors.append(f"{key}: no response for {', '.join(missing)}")
        unknown = sorted({i for i in got if i not in ids})
        if unknown:
            errors.append(f"{key}: unknown ids {', '.join(unknown)}")
        twice = sorted({i for i in got if got.count(i) > 1})
        if twice:
            errors.append(f"{key}: more than one response for {', '.join(twice)}")
        if errors:
            errors.append(_valid_ids_line(key, ids))
        return errors

    return check


def human_requests_followed(ids: Sequence[str]) -> Check:
    """A finished re-plan must follow people's requests.

    Only the round's H ids count as requests of people.
    Only checked when `status` is `plan`: a re-planner that asks a question
    has not changed the plan yet, so its responses may say so.
    """
    human_ids = {i for i in ids if i.startswith("H")}

    def check(data: dict[str, Any]) -> list[str]:
        if data.get("status") != "plan":
            return []
        return [
            f"{_RESPONSES_KEY}: {r['request']} is a request of people; follow it (outcome "
            "changed) or ask with status question"
            for r in data.get("responses") or []
            if r["request"] in human_ids and r["outcome"] != "changed"
        ]

    return check


def all_checks(*checks: Check | None) -> Check:
    def check(data: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        for item in checks:
            if item is not None:
                errors += item(data)
        return errors

    return check


class ForgeEngine:
    def __init__(
        self,
        ctx: Any,
        *,
        cfg: ForgeConfig,
        tracker: IssueTracker,
        github: GitHubClient,
        issue_id: str,
        trigger: str = "",
        triage_key: str = "",
        resume_task: str = "",
        resume_owners: Sequence[str] = (),
        resume_stopped: Sequence[str] = (),
    ) -> None:
        self.ctx = ctx
        self.cfg = cfg
        self.tracker = tracker
        self.github = github
        self.issue_id = issue_id
        self.trigger = trigger
        self.triage_key = triage_key
        #: For a mode-resume run: the task id of the run the switch stopped.
        self.resume_task = resume_task
        #: The task ids whose saved state this run may take over: the stopped
        #: run first, then (when that was a mode-resume run itself, stopped
        #: before it took the state over) the runs it could take it from.
        self.resume_owners = tuple(resume_owners)
        #: For a mode-resume run: the task ids of every run the switch stopped
        #: that gets a continuation. A holder or queue place of another issue
        #: owned by one of them is left to that issue's continuation unless
        #: its continuing marker names a run confirmed inactive that this
        #: switch does not list itself.
        self.resume_stopped = tuple(resume_stopped)
        self.tag = run_tag(str(getattr(ctx, "task_id", "") or ""))
        self.my_run = ""
        self.retry_delays = RETRY_DELAYS
        self.provider_max_wait = PROVIDER_MAX_WAIT_SECONDS
        self.now_fn: Callable[[], float] = time.time
        self._escalating = False
        #: A slot step failed and its help request is open: the guard and the
        #: gate leave the slot alone (its store is the thing that failed).
        self._slot_help = False
        self.issue: TrackerIssue | None = None
        self.plan: dict[str, Any] = {}
        self.repo_info: dict[str, dict[str, Any]] = {}
        self.prs: list[dict[str, Any]] = []
        self.code_findings: list[dict[str, Any]] = []
        #: Skipped correctness findings of the run (repo, file, line, summary,
        #: failure_scenario, skip_reason); a later review round closes one
        #: when it reports it fixed.
        self.skipped_findings: list[dict[str, Any]] = []
        self.conflict_resolved = False
        #: Per role (ANSWERED_ROLES): the answers a resumed run got to the
        #: question its predecessor's agent asked, for that agent's next turn.
        self.answered: dict[str, list[str]] = {}
        self.max_level: Level | None = None
        self.approved_by = ""
        self.implementer_checks: dict[str, list[dict[str, str]]] = {}
        #: For the pull request descriptions and Gate 2: the notes of the plan
        #: check that accepted the plan (`plan_check`) and the implementer's
        #: deviations from the plan (`deviations`).
        self.reviewer_notes: dict[str, list[Any]] = {
            "plan_check": [],
            "deviations": [],
            "later": [],
        }
        #: A UI change: the plan's `ui`, the video of the issue that counts as
        #: the before recording, and the implementer's `ui_verification`.
        self.ui_state: dict[str, Any] = {}
        #: The run's latest help request (pixi-needs-human): the comments people
        #: wrote since then go to the roles whose prompt shows no discussion.
        self.help_anchor: TrackerComment | None = None
        #: Those comments, read at the start of each such turn's round.
        self.help_comments: list[TrackerComment] = []
        self._seq = 0
        self._threads = 0
        self._thread_status_seq = 0
        self._turn_guard_seq = 0
        self._stopped_turn: dict[str, str] | None = None
        self._sandbox_answer: tuple[str, bool] | None = None
        self._gate_seq: dict[str, int] = {}
        self._last_actor = ""
        #: The saved phase, its data, and the gate the run waits at (if any).
        self._phase = ""
        self._phase_data: dict[str, Any] = {}
        self._open_gate: dict[str, Any] | None = None
        #: A resumed run whose saved state waits at a decision gate counts
        #: that gate as open until `gate()` enters it again or a moved head
        #: closes it: a stop label or a help request waited out before it
        #: neither puts `pixi-working` back nor takes a slot, and its holder
        #: entry says it waits for a person.
        self._decision_gate_pending = False
        #: False until the run has state of its own (a phase started, or the
        #: saved state was loaded): nothing is saved before, so a gate opened
        #: while loading cannot overwrite the saved state.
        self._state_ready = False
        self._status_note: dict[str, Any] | None = None
        self._terminal_note_recovery = False
        self._restoring_status = False
        # State steps count on their own, so the other steps keep the names a
        # run started before state saving existed replays with.
        self._state_seq = 0
        # The same for the pixi-working label steps and the label step of a
        # resumed run.
        self._working_seq = 0
        #: Whether this run put `pixi-working` on the issue, and how many
        #: human waits are open (a help request inside a gate counts twice):
        #: the label is on for the whole run except while a person is asked.
        self._working = False
        self._human_waits = 0
        #: Whether the run is past its start (it set the issue to In Progress
        #: or took over the state of a run that did): `pixi-working` is on
        #: from there on, so a gate before it leaves the issue without it.
        self._started = False
        self._working_help = False
        # The comment reads numbered on their own, per kind: the help answers
        # ("help.comments") and the discussion read again for a step's next
        # try ("help.discussion").
        self._read_seq: Counter[str] = Counter()
        # pixi-stop / pixi-skip: whether the run waits for the label to come
        # off right now, the own counter of the label reads, and the addition
        # of each label the run has already explained (one comment per
        # addition of a label nobody can attribute to a person).
        self._stopping = False
        self._stop_seq = 0
        self._stop_notices: dict[str, str] = {}
        #: Selects the status restoration comment during the merge window.
        self._merging = False
        # The same for the slot steps (slots.py).
        self._slot_seq = 0
        #: Whether the issue was already told that this run waits for a free
        #: slot: one wait, one comment, also when the wait is nested (a stop
        #: label makes the run wait for a slot inside another wait).
        self._slot_announced = False
        #: The kind of slot this run holds ("regular", "extra"), or "".
        self.slot = ""
        #: When this run began (its first slot step): a later run of the issue
        #: takes its slot over, an earlier one never takes it back.
        self._born: float | None = None
        # pixi-priority: when its label was added and the priority step counter.
        self._priority_at: float | None = None
        self._priority_read = False
        self._priority_help = False
        self._priority_seq = 0
        # Where the run is for the slot record: how many gates (waits for a
        # person) are open, and whether an agent works on the issue.
        self._person_waits = 0
        self._agent_active = False
        # pixi-priority label times of the other holders, as last read.
        self._holder_priority: dict[str, float | None] = {}
        self._checked: dict[str, Any] | None = None
        self._slot_deps: dict[str, set[str]] = {"tasks": set(), "issues": set()}
        self._take_deps: dict[str, list[str]] = {"tasks": [], "issues": []}
        self._priority_asked = False
        # An answered holder check ends the current observation.
        self._holder_asked = False
        self._observation_seq = 0
        self._subscribe_seq = 0
        # How many acquire_slot waits are in progress (a help request opened
        # inside one leaves the slot to that wait).
        self._acquiring = 0

    # ------------------------------------------------------------------ plumbing

    def _name(self, label: str) -> str:
        self._seq += 1
        return f"{self._seq:04d}:{label}"

    async def _attempt(
        self,
        name: str,
        fn: Callable[[], Any],
        *,
        retries: int | None = None,
        on_failed: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """One checkpointed call. Errors are retried in process, then returned
        as `{"ok": False, "error": ...}` instead of raised, so a replay reads
        the same outcome and follows the same path. `on_failed` runs inside the
        step when the call failed for good, so a replay does not run it again."""
        delays = self.retry_delays if retries is None else self.retry_delays[:retries]

        async def run() -> dict[str, Any]:
            error = ""
            for attempt in range(len(delays) + 1):
                try:
                    value = fn()
                    if inspect.isawaitable(value):
                        value = await value
                    return {"ok": True, "value": value}
                except Exception as exc:  # noqa: BLE001 - checkpointed as a failure value
                    error = f"{exc.__class__.__name__}: {exc}"
                if attempt < len(delays) and delays[attempt] > 0:
                    await asyncio.sleep(delays[attempt])
            if on_failed is not None:
                on_failed(error)
            return {"ok": False, "error": error}

        return await self.ctx.step(name, run)

    async def _step(self, label: str, fn: Callable[[], Any]) -> Any:
        """Run an external call; on failure ask a person, then try again."""
        while True:
            data = await self._attempt(self._name(label), fn)
            if data.get("ok"):
                return data.get("value")
            await self._on_failure(label, str(data.get("error") or ""))

    async def _on_failure(self, label: str, error: str) -> None:
        if self._escalating and not label.startswith("slot."):
            # The tracker itself is failing while we report a failure: wait
            # quietly and let the caller retry. A failed slot step never waits
            # quietly: its help request opens, or re-opens, even while another
            # help request is open, so a person hears about the store.
            await self._sleep(f"retry.{label}", self.cfg.failure_retry_seconds)
            return
        # A step that fails while a gate is open asks inside that gate; the
        # run waits at the gate again once the request is answered, so a
        # resume in between must not forget it.
        outer_gate = self._open_gate
        # A slot step that fails inside another help request opens one of its
        # own; once it is answered the outer request is still open, so its
        # flags come back as they were, not off.
        outer_flags = (self._escalating, self._slot_help)
        self._escalating = True
        # A failed slot step means the slot record's store is unreachable, so
        # the help request must not touch the slot until a person answers.
        self._slot_help = label.startswith("slot.")
        try:
            if self._terminal_note_recovery and self._status_note is not None:
                self._status_note["help"] = True
            await self.needs_human(
                M.technical_failure_title(label), [M.value_line(error)]
            )
        finally:
            self._escalating, self._slot_help = outer_flags
            if outer_gate is not None:
                self._open_gate = outer_gate
        if outer_gate is not None:
            # Only a request that ended normally saves: a run that stops (or a
            # cancellation) while the request is open writes no state, so it
            # cannot overwrite the newer run's.
            await self.save_state()

    async def _sleep(self, label: str, seconds: int) -> None:
        await self.ctx.sleep(self._name(label), seconds)

    async def _subscribe(
        self, purpose: str, topics: Sequence[Mapping[str, str]]
    ) -> str:
        self._observation_seq += 1
        correlation = bell_correlation(
            self.tracker.name, self.issue_id, self.tag, self._observation_seq, purpose
        )
        await self._add_topics(correlation, topics)
        return correlation

    async def _add_topics(
        self, correlation: str, topics: Sequence[Mapping[str, str]]
    ) -> bool:
        helped = False
        for start in range(0, len(topics), 100):
            batch = topics[start : start + 100]
            while True:
                self._subscribe_seq += 1
                data = await self._attempt(
                    f"bell.subscribe.{self._subscribe_seq:04d}",
                    lambda batch=batch: self.ctx.subscribe_bell(
                        BELL_EVENT_TYPE, correlation, batch
                    ),
                )
                if data.get("ok"):
                    break
                await self._on_failure("bell.subscribe", str(data.get("error") or ""))
                helped = True
        return helped

    async def _wait_bell(
        self, label: str, correlation: str, timeout: int | None
    ) -> bool:
        return await self._wait(label, BELL_EVENT_TYPE, correlation, timeout)

    async def _wait(
        self, label: str, event_type: str, correlation: str, timeout: int | None
    ) -> bool:
        """Wait for a durable event or the timeout; True when the event came.

        The wait runs inside a step so the timeout outcome is checkpointed:
        the runtime does not record timeouts itself.
        """
        return await self._wait_named(
            self._name(label), event_type, correlation, timeout
        )

    async def _wait_named(
        self, name: str, event_type: str, correlation: str, timeout: int | None
    ) -> bool:
        """A wait that fails (not a timeout) is retried in process under a new
        name, then checkpointed as a failure and asked to a person like any
        other external call; after that it counts as no event, so the caller
        looks again."""

        async def run() -> dict[str, Any]:
            error = ""
            delays = self.retry_delays
            for attempt in range(len(delays) + 1):
                wait = f"{name}:wait" if attempt == 0 else f"{name}:wait.{attempt}"
                try:
                    await self.ctx.wait_for_event(
                        wait, event_type, correlation, timeout=timeout
                    )
                except Exception as exc:  # noqa: BLE001 - checkpointed as a failure value
                    if isinstance(exc, RuntimeError) and TIMEOUT_MARKER in str(exc):
                        return {"event": False}
                    error = f"{exc.__class__.__name__}: {exc}"
                    self.ctx.log(
                        "mi_issue_forge_wait_failed",
                        level="error",
                        wait=wait,
                        event_type=event_type,
                        correlation_id=correlation,
                        error=str(exc),
                    )
                else:
                    return {"event": True}
                if attempt < len(delays) and delays[attempt] > 0:
                    await asyncio.sleep(delays[attempt])
            return {"event": False, "error": error}

        data = await self.ctx.step(name, run)
        if data.get("error"):
            await self._on_failure(
                f"wait.{name.split(':', 1)[-1]}", str(data.get("error"))
            )
        return bool(data.get("event"))

    async def _now(self, label: str) -> float:
        return float(await self.ctx.step(self._name(f"clock.{label}"), self.now_fn))

    @property
    def key(self) -> str:
        if self.issue and self.issue.key:
            return self.issue.key
        return self.issue_id

    def _new_thread(self, role: str) -> str:
        """A thread key nobody used before: a new sandbox."""
        self._threads += 1
        return f"{self.ctx.workflow_name}-{role}:{self.key}:{self.tag}:{self._threads}"

    def _require_issue(self) -> TrackerIssue:
        if self.issue is None:
            raise RuntimeError("issue not loaded")
        return self.issue

    # ---------------------------------------------------------------- tracker ops

    async def read_issue(self) -> TrackerIssue:
        issue_id = self.issue_id
        data = await self._step(
            "issue.read", lambda: self.tracker.get_issue(issue_id).to_dict()
        )
        self.issue = TrackerIssue.from_dict(data)
        return self.issue

    async def comment(self, body: str) -> TrackerComment:
        issue = self._require_issue()
        data = await self._step(
            "comment", lambda: self.tracker.comment(issue, body).to_dict()
        )
        return TrackerComment.from_dict(data)

    def _label_change(self, name: str, on: bool) -> dict[str, Any]:
        issue = self._require_issue()
        try:
            if on:
                self.tracker.add_label(issue, name)
            else:
                self.tracker.remove_label(issue, name)
        except MissingLabelError as exc:
            return {
                "missing": True,
                "team": exc.team,
                "label": exc.label,
                "error": f"{exc.__class__.__name__}: {exc}",
            }
        return {}

    async def _missing_help(self, value: Mapping[str, Any]) -> None:
        outer_gate = self._open_gate
        outer_flags = (self._escalating, self._slot_help)
        self._escalating = True
        self._slot_help = False
        try:
            await self.needs_human(
                M.label_missing_title(str(value["label"]), str(value["team"])),
                [str(value["error"])],
            )
        finally:
            self._escalating, self._slot_help = outer_flags
            if outer_gate is not None:
                self._open_gate = outer_gate
        if outer_gate is not None:
            await self.save_state()

    async def _change_label(self, name: str, on: bool) -> dict[str, Any]:
        action = "add" if on else "remove"
        return await self._step(
            f"label.{action}.{name}", lambda: self._label_change(name, on)
        )

    async def add_label(self, name: str) -> None:
        while True:
            value = await self._change_label(name, True)
            if not value.get("missing"):
                return
            await self._missing_help(value)

    async def remove_label(self, name: str) -> None:
        while True:
            value = await self._change_label(name, False)
            if not value.get("missing"):
                return
            await self._missing_help(value)

    async def _set_working(self, on: bool, *, best_effort: bool = False) -> None:
        """Put `pixi-working` on the issue or take it off. A failure asks a
        person like any other label change, then tries again; a `best_effort`
        change (a stop path, which must not open a gate) logs it instead."""
        issue = self._require_issue()
        action = "add" if on else "remove"

        def change() -> dict[str, Any]:
            return self._label_change(labels.WORKING, on)

        def logged(error: str) -> None:
            self.ctx.log(
                "mi_issue_forge_label_failed",
                level="error",
                label=labels.WORKING,
                action=action,
                issue=self.issue_id,
                error=error,
            )

        # The step names say `run`: the label follows the whole run now, so a
        # run started when it followed the agent turns does not read these
        # steps' checkpoints as its own.
        while self._working != on:
            self._working_seq += 1
            data = await self._attempt(
                f"working.run.{action}.{self._working_seq:04d}",
                change,
                on_failed=logged if best_effort else None,
            )
            value = data.get("value") or {}
            if data.get("ok") and value.get("missing"):
                if best_effort:
                    error = str(value["error"])
                    logged(error)
                    self._working = False
                    await self._attempt(
                        self._name("comment.label_missing"),
                        lambda team=str(value["team"]), error=error: (
                            self.tracker.comment(
                                issue,
                                M.label_missing_notice(labels.WORKING, team, error),
                            ).to_dict()
                        ),
                        on_failed=logged,
                    )
                    return
                self._working_help = True
                try:
                    await self._missing_help(value)
                finally:
                    self._working_help = False
            elif data.get("ok"):
                self._working = on
            elif best_effort:
                return
            else:
                # The help request's own gate makes the change when it ends
                # (or opens), so the loop then ends.
                await self._on_failure(
                    f"label.{action}.{labels.WORKING}", str(data.get("error") or "")
                )

    async def _working_on(self) -> None:
        """The run works: `pixi-working` on, unless a person is being asked."""
        if not self._working_help and not self._working and self._human_waits == 0:
            await self._set_working(True)

    async def _working_off(self, *, best_effort: bool = False) -> None:
        if not self._working_help and self._working:
            await self._set_working(False, best_effort=best_effort)

    def _may_work(self) -> bool:
        """Whether the run may carry `pixi-working` on the issue: the label is
        on it for this run already, or the run is past its start (it set the
        issue to In Progress or took over the state of a run that did)."""
        return self._working or self._started

    def _decision_gate_open(self) -> bool:
        """A saved decision gate still waits for its person. A resumed run
        restores the gate before it enters `gate()`, so no person is being
        asked yet (`_human_waits` is zero); that gate puts `pixi-working` back
        when its decision completes. Once no other gate is open, a gate
        saved in the phase data counts too while the run has not entered it
        again and no moved head has closed it: a help request or a stop
        waited out before it leaves no open gate behind."""
        gate = self._open_gate
        if gate is not None:
            return gate.get("kind") in DECISION_GATES
        return self._decision_gate_pending

    async def remove_labels_present(self, names: Sequence[str]) -> None:
        issue = self._require_issue()
        for name in names:
            if issue.has(name):
                await self.remove_label(name)
                if name == labels.WORKING:
                    # The label is off the issue now, so the run has to put it
                    # back on itself.
                    self._working = False

    async def list_comments(self) -> list[TrackerComment]:
        issue = self._require_issue()
        data = await self._step(
            "comments.list",
            lambda: [c.to_dict() for c in self.tracker.list_comments(issue)],
        )
        return [TrackerComment.from_dict(c) for c in data]

    async def human_comments_since(self, anchor: TrackerComment) -> list[str]:
        comments = await self.list_comments()
        return [
            f"{c.author or 'someone'}: {c.body.strip()}"
            for c in comments
            if not c.from_workflow
            and c.body.strip()
            and c.created_at > anchor.created_at
        ]

    def _finished(self, issue: TrackerIssue, *, started: bool | None = None) -> bool:
        if started is None:
            started = self._started
        return issue.status_name == self.cfg.status_canceled or (
            not started and issue.status_name == self.cfg.status_done
        )

    def _require_unfinished(
        self, issue: TrackerIssue, *, started: bool | None = None
    ) -> None:
        if self._finished(issue, started=started):
            raise StopRun("finished")

    async def _status_history(self, issue: TrackerIssue) -> list[dict[str, str]]:
        return await self._step(
            "status.history", lambda: self.tracker.status_history(issue)
        )

    async def _restore_status(
        self, issue: TrackerIssue, name: str, body: str, step: str
    ) -> TrackerIssue:
        if self._state_ready:
            comments = await self.list_comments()
            self._status_note = {
                "body": body,
                "from": issue.status_name,
                "to": name,
                "step": step,
                "posted_before": sum(
                    c.from_workflow and c.body == body for c in comments
                ),
            }
            await self.save_state()
        await self._step(step, lambda: self.tracker.set_status(issue, name))
        await self.comment(body)
        if self._state_ready:
            self._status_note = None
            await self.save_state()
        return await self.read_issue()

    async def _finish_status_note(
        self, issue: TrackerIssue, *, finished: bool = False
    ) -> TrackerIssue:
        note = self._status_note
        if note:
            if not finished and issue.status_name == note["from"]:
                await self._step(
                    note["step"], lambda: self.tracker.set_status(issue, note["to"])
                )
                issue = await self.read_issue()
            comments = await self.list_comments()
            count = sum(c.from_workflow and c.body == note["body"] for c in comments)
            if count == note["posted_before"]:
                await self.comment(note["body"])
            self._status_note = None
        return issue

    async def _restore_triage(self, issue: TrackerIssue) -> TrackerIssue:
        while True:
            issue = await self.read_issue()
            if issue.status_name != self.cfg.status_triage:
                return issue
            history = await self._status_history(issue)
            moves = [move for move in history if move["to"] == self.cfg.status_triage]
            previous = moves[-1]["from"] if moves else ""
            if previous:
                return await self._restore_status(
                    issue, previous, M.triage_restored(previous), "status.back"
                )
            detail = (
                "the newest move into Triage in the Linear history has no previous status"
                if moves
                else "the Linear history has no move into Triage"
            )
            await self.needs_human(
                "I could not read the status this issue had before Triage.",
                [f"{issue.key}: {detail}"],
            )

    async def _keep_in_progress(self, issue: TrackerIssue) -> TrackerIssue:
        if not self._started or self._stopping or self._restoring_status:
            return issue
        self._restoring_status = True
        try:
            while issue.status_name not in (
                self.cfg.status_in_progress,
                self.cfg.status_canceled,
            ):
                if issue.status_name == self.cfg.status_triage:
                    issue = await self._restore_triage(issue)
                    self._require_unfinished(issue)
                else:
                    body = (
                        M.still_merging(
                            self._active(),
                            issue.status_name,
                            self.cfg.status_in_progress,
                            self.cfg.status_canceled,
                        )
                        if self._merging
                        else M.status_restored(
                            issue.status_name,
                            self.cfg.status_in_progress,
                            self.cfg.status_canceled,
                        )
                    )
                    issue = await self._restore_status(
                        issue, self.cfg.status_in_progress, body, "status.restore"
                    )
                    self._require_unfinished(issue)
            return issue
        finally:
            self._restoring_status = False

    async def guard(self, issue: TrackerIssue | None = None) -> TrackerIssue:
        """Check the newer run and stop labels, enforce status, then renew the slot."""
        if issue is None:
            issue = await self.read_issue()
        await self._check_newer_run()
        if not self._stopping and not self._terminal_note_recovery:
            label = await self._stop_label(issue)
            if label:
                await self._stop_wait(label, issue)
                issue = self._require_issue()
        if not self._stopping and not self._terminal_note_recovery:
            self._require_unfinished(issue)
            await self._keep_in_progress(issue)
        if not self._slot_help:
            await self._renew_slot()
        return self._require_issue()

    async def _check_newer_run(self) -> None:
        if self.my_run:
            comments = await self.list_comments()
            newest = latest_run([c.body for c in comments if c.from_workflow])
            if newest and newest != self.my_run:
                # A newer run owns the issue now.
                raise StopRun("superseded")

    async def _stop_label(self, issue: TrackerIssue, *, only_stop: bool = False) -> str:
        """pixi-stop or pixi-skip, when a person added it; "" otherwise. A
        label an app added, or one whose author cannot be read, never stops
        the run: it writes why, once per addition, and the next check reads
        the label again. With only_stop, pixi-skip is ignored: it never
        interrupts a turn or stops one about to start."""
        for name in (labels.STOP,) if only_stop else (labels.STOP, labels.SKIP):
            if not issue.has(name):
                # Gone: a later addition is a new one, with its own comment.
                self._stop_notices.pop(name, None)
                continue
            self._stop_seq += 1
            data = await self._attempt(
                f"stop.actor.{self._stop_seq:04d}",
                lambda name=name: self.tracker.label_actor(issue, name).to_dict(),
            )
            if not data.get("ok"):
                await self._stop_notice(
                    name,
                    _UNREADABLE,
                    M.stop_author_unreadable(name, data.get("error", "")),
                )
                continue
            actor = LabelActor.from_dict(data.get("value") or {})
            if actor.by_human:
                return name
            if actor.added:
                await self._stop_notice(
                    name, f"app:{actor.added_at}", M.stop_added_by_app(name)
                )
            else:
                # No change in the history to read an author from.
                await self._stop_notice(name, _UNREADABLE, M.stop_author_missing(name))
        return ""

    async def _stop_notice(self, name: str, addition: str, body: str) -> None:
        """A stop label nobody can attribute to a person: say why the run does
        not stop. One comment per addition, so a label that comes off and goes
        on again gets a new one; the addition is saved with the state, so a
        resumed run does not repeat the comment. `addition` names the reason
        too, so the unreadable case and an app addition without a time never
        share a key and a changed reason always gets its comment."""
        if self._stop_notices.get(name) == addition:
            return
        self._stop_notices[name] = addition
        await self.comment(body)
        await self.save_state()

    async def _stop_wait(self, label: str, issue: TrackerIssue) -> None:
        """Observe the issue on a fresh bell until the stop label is removed."""
        self._stopping = True
        token = self._next_token("stop")
        body = M.stopped_by_stop() if label == labels.STOP else M.stopped_by_skip()
        await self.comment(f"{body}\n\n{marker_line(token)}")
        if issue.has(labels.WORKING):
            # The label is on the issue, whether this run put it there or an
            # earlier run left it on: it comes off now.
            self._working = True
        await self._working_off(best_effort=True)
        # Frees the slot and leaves the queue (a run waiting for a slot).
        await self.release_slot(best_effort=True)
        while True:
            bell = await self._subscribe(
                token.rsplit(":", 1)[-1], [issue_topic(self.issue_id)]
            )
            issue = await self.read_issue()
            await self._check_newer_run()
            if not await self._stop_label(issue):
                break
            await self._wait_bell("stop.wait", bell, None)
        self._require_unfinished(issue)
        self._stopping = False
        await self._keep_in_progress(issue)
        # The run goes on: the label it took off comes back (not while a gate
        # still waits for a person, a saved decision gate included: that gate
        # puts it back when it ends). It comes back only if the run had
        # started: a run that waits for its first slot has not, so the issue
        # does not carry the label yet. The same holds for the slot: only that
        # gate takes one back, when its decision completes.
        if self._may_work() and not self._decision_gate_open():
            await self._working_on()
        if self._open_gate is None and not self._decision_gate_open():
            await self._ensure_slot()

    async def _wait_for_a_stop_label(self) -> None:
        """Wait for a person's pixi-stop or pixi-skip to come off, as the
        guard does, when a resumed run has one on the issue. A stopped issue
        keeps its branch and pull request while the label is on, so a resumed
        run calls this before it goes on from the saved phase and before the
        fresh-start clean-up. The issue the run already read decides, as it did
        before this wait existed: the wait adds no read step of its own. The
        run's own entry and the ones its predecessors left leave the slot
        record first, so a stopped run holds no slot or queue place for the
        issue; its continuing marker stays, the run is alive."""
        issue = self._require_issue()
        label = await self._stop_label(issue)
        if label:
            await self._release_predecessor_holdings()
            await self._stop_wait(label, issue)

    async def _release_predecessor_holdings(self) -> None:
        """A resumed run that waits for a person's stop label holds no slot or
        queue place for the issue: what its predecessors (`resume_task`,
        `resume_owners`) left goes too, not only the run's own entry. The
        continuing marker stays (the run is alive). An entry of any other run
        of the issue, a later one included, stays. Best effort, like every
        stop path."""
        earlier = [o for o in (self.resume_task, *self.resume_owners) if o]
        await self._slot_change(
            "release",
            lambda record, now: (
                slots.release_earlier(record, self.issue_id, earlier),
                None,
            ),
            best_effort=True,
        )

    # --------------------------------------------------------------------- slots

    @property
    def _owner(self) -> str:
        return str(self.ctx.task_id)

    def _slot_key(self) -> str:
        return f"slots:{self.tracker.name}"

    async def _own_step(
        self,
        kind: str,
        fn: Callable[[], Any],
        *,
        best_effort: bool = False,
        return_after_help: bool = False,
    ) -> Any:
        """A slot step, numbered on its own (like the state steps) so the other
        steps keep their names; a failure asks a person and tries again. A
        `best_effort` step logs the failure instead and returns None: a stop
        path must not open a gate."""
        while True:
            self._slot_seq += 1
            data = await self._attempt(
                f"slot.{kind}.{self._slot_seq:04d}",
                fn,
                on_failed=(
                    (lambda error: self._log_slot_failure(kind, error))
                    if best_effort
                    else None
                ),
            )
            if data.get("ok"):
                return data.get("value")
            if best_effort:
                return None
            await self._on_failure(f"slot.{kind}", str(data.get("error") or ""))
            if return_after_help:
                return HELPED

    def _log_slot_failure(self, kind: str, error: str) -> None:
        """A best-effort slot step failed: other runs check this run's state."""
        self.ctx.log(
            "mi_issue_forge_slot_step_failed",
            level="error",
            step=f"slot.{kind}",
            issue=self.issue_id,
            error=error,
        )

    def _log_slot_issue_read_failed(
        self, issue: str, owner: str, error: Exception
    ) -> None:
        """A listed entry's issue could not be read, so the entry stays
        protected as before."""
        self.ctx.log(
            "mi_issue_forge_slot_issue_read_failed",
            level="warn",
            issue=issue,
            owner=owner,
            error=str(error),
        )

    def _slot_dependencies(self, record: dict[str, Any]) -> dict[str, list[str]]:
        tasks: set[str] = set()
        issues: set[str] = set()
        for issue, entry in [
            *record["holders"].items(),
            *((e["issue"], e) for e in record["queue"]),
        ]:
            if issue == self.issue_id:
                continue
            owner = entry.get("owner")
            if owner:
                tasks.add(owner)
            if issue in record["holders"] or (
                owner in self.resume_stopped and issue not in record["continuing"]
            ):
                issues.add(issue)
        tasks.update(
            owner
            for owner in record["continuing"].values()
            if owner and owner != self._owner
        )
        return {"tasks": sorted(tasks), "issues": sorted(issues)}

    async def _slot_change(
        self,
        kind: str,
        change: Callable[[dict[str, Any], float], tuple[Any, Any]],
        *,
        best_effort: bool = False,
        guard: Callable[[dict[str, Any], dict[str, Any]], bool] | None = None,
        return_after_help: bool = False,
    ) -> Any:
        """Apply `change(record, now) -> (new record, result)` to the shared slot
        record with a compare-and-swap write, reading again when another run
        wrote first; returns the result."""
        key = self._slot_key()

        async def apply() -> Any:
            for _ in range(SLOT_CAS_ATTEMPTS):
                current = await self.ctx.kv_get(key)
                original = slots.normalized(current)
                inactive: dict[str, str] = {}
                inactive_continuing: set[str] = set()
                entries = [
                    *((i, e) for i, e in original["holders"].items()),
                    *((e["issue"], e) for e in original["queue"]),
                ]
                if kind in SLOT_STATE_CHECKED:
                    for continuing in original["continuing"].values():
                        if continuing != self._owner:
                            status = await self.ctx.run_status(continuing)
                            if not status["active"]:
                                inactive_continuing.add(continuing)
                    for issue, entry in entries:
                        owner = entry.get("owner")
                        # An earlier run of this issue is not asked about: the
                        # change hands its slot or queue place to this run. The
                        # owner of another issue that a mode switch stopped and
                        # that gets a continuation is left alone while that
                        # continuation has not started or is active. Without a
                        # marker that owner is protected only while its issue is
                        # still open: a closed issue gets no continuation, so the
                        # entry is checked like any other, while a failed read
                        # frees nothing. A marker that names a run the switch
                        # stopped is a leftover from the switch before: the
                        # issue's continuation is a new run that has not written
                        # its marker yet, so the listed entry stays protected and
                        # the stale marker goes.
                        marker = original["continuing"].get(issue)
                        ended = (
                            marker not in self.resume_stopped
                            and marker in inactive_continuing
                        )
                        if issue != self.issue_id and owner != self._owner:
                            protected = owner in self.resume_stopped and not ended
                            if protected and marker is None:
                                try:
                                    other = self.tracker.get_issue(issue)
                                except Exception as error:
                                    if kind == "take":
                                        entry_key = entry.get("key") or issue
                                        raise RuntimeError(
                                            f"{entry_key}: reading the issue failed: "
                                            f"{error.__class__.__name__}: {error}"
                                        ) from error
                                    self._log_slot_issue_read_failed(
                                        issue, owner, error
                                    )
                                else:
                                    if other.status_name in (
                                        self.cfg.status_done,
                                        self.cfg.status_canceled,
                                    ):
                                        protected = False
                            if not protected:
                                status = await self.ctx.run_status(owner)
                                if not status["active"]:
                                    inactive[owner] = status["state"]
                pruned = slots.prune_continuing(
                    slots.prune(original, inactive), inactive_continuing
                )
                original_deps = self._slot_dependencies(original)
                pruned_deps = self._slot_dependencies(pruned)
                deps = {
                    name: sorted(set(original_deps[name]) | set(pruned_deps[name]))
                    for name in ("tasks", "issues")
                }
                if guard is not None and not guard(original, pruned):
                    new, result = pruned, REDISCOVER
                else:
                    new, result = change(pruned, float(self.now_fn()))
                if new == original:
                    return {"result": result, **deps}
                stored = await self.ctx.kv_put(
                    key, new, expected=current, notify_slot=self.tracker.name
                )
                if stored is not False:
                    for issue, entry in entries:
                        if entry.get("owner") in inactive:
                            self.ctx.log(
                                "mi_issue_forge_slot_inactive",
                                issue=issue,
                                state=inactive[entry["owner"]],
                            )
                    return {"result": result, **deps}
            raise RuntimeError("the slot record kept changing")

        value = await self._own_step(
            kind, apply, best_effort=best_effort, return_after_help=return_after_help
        )
        if value is None or value == HELPED:
            return value
        if kind == "take":
            self._take_deps = {name: value[name] for name in ("tasks", "issues")}
        return value["result"]

    async def _slot_now(self) -> float:
        return float(await self._own_step("clock", self.now_fn))

    async def _run_born(self) -> float:
        if self._born is None:
            self._born = await self._slot_now()
        return self._born

    async def _take_slot(self, *, returning: bool) -> str:
        """Take or queue only after a checked observation; otherwise prune."""
        born = await self._run_born()
        priority = await self._priority()

        def guard(original: dict[str, Any], pruned: dict[str, Any]) -> bool:
            deps_before = self._slot_dependencies(original)
            deps_after = self._slot_dependencies(pruned)
            return (
                self._checked is not None
                and original == self._checked["record"]
                and all(
                    issue == self.issue_id or issue in self._holder_priority
                    for issue in pruned["holders"]
                )
                and all(
                    set(deps_before[name]) | set(deps_after[name])
                    <= self._slot_deps[name]
                    for name in ("tasks", "issues")
                )
            )

        kind = await self._slot_change(
            "take",
            lambda record, now: slots.take(
                record,
                issue_id=self.issue_id,
                key=self.key,
                owner=self._owner,
                returning=returning,
                now=now,
                regular=self.cfg.regular_slots,
                extra=self.cfg.extra_slots,
                born=born,
                priority=priority,
                at_boundary=self._boundary(),
                known=dict(self._holder_priority),
            ),
            guard=guard,
            return_after_help=True,
        )
        if kind in (REDISCOVER, HELPED):
            return kind
        if kind == slots.TAKEN:
            raise StopRun("superseded")
        self.slot = str(kind or "")
        return self.slot

    async def acquire_slot(
        self,
        *,
        returning: bool,
        still_wanted: Callable[[], Any],
    ) -> str:
        """Wait until the issue holds a slot; "" then. A returning issue that has
        to wait says so once. `still_wanted` (in each observation) names a reason
        to stop waiting, or stops the run itself; the issue then leaves the
        queue and that reason is returned."""
        self._acquiring += 1
        try:
            return await self._acquire_slot(returning, still_wanted)
        finally:
            self._acquiring -= 1

    async def _acquire_slot(
        self, returning: bool, still_wanted: Callable[[], Any]
    ) -> str:
        """Subscribe, read and check each observation before taking or waiting."""
        self._slot_deps = {"tasks": set(), "issues": set()}
        self._priority_asked = False
        while True:
            self._holder_priority = {}
            self._checked = None
            subscribed = {name: set(values) for name, values in self._slot_deps.items()}
            topics = [issue_topic(self.issue_id), slot_topic(self.tracker.name)]
            topics += [task_topic(task) for task in sorted(subscribed["tasks"])]
            topics += [issue_topic(issue) for issue in sorted(subscribed["issues"])]
            bell = await self._subscribe("slot", topics)
            reason = await still_wanted()
            if reason:
                # Leaving also gives back a slot a holder handed over during
                # the wait (it names this run): the run ends without it, so
                # its continuing marker goes too.
                await self._slot_change(
                    "leave",
                    lambda record, now: (
                        slots.clear_continuing(
                            slots.release(record, self.issue_id, self._owner),
                            self.issue_id,
                            self._owner,
                        ),
                        None,
                    ),
                )
                self._slot_announced = False
                return str(reason)
            self._priority_read = False
            await self._priority(return_after_help=True)
            if self._priority_asked:
                self._priority_asked = False
                continue
            result = await self._take_slot(returning=returning)
            if result == HELPED:
                continue
            for name in self._slot_deps:
                self._slot_deps[name].update(self._take_deps[name])
            while True:
                await self._check_holders()
                if self._checked is None or self._holder_asked:
                    self._holder_asked = False
                    break
                for name in self._slot_deps:
                    self._slot_deps[name].update(self._checked[name])
                missing = {
                    name: self._slot_deps[name] - subscribed[name]
                    for name in subscribed
                }
                if any(missing.values()):
                    topics = [task_topic(task) for task in sorted(missing["tasks"])]
                    topics += [
                        issue_topic(issue) for issue in sorted(missing["issues"])
                    ]
                    if await self._add_topics(bell, topics):
                        break
                    for name, values in subscribed.items():
                        values.update(missing[name])
                    continue
                result = await self._take_slot(returning=returning)
                if result == HELPED:
                    break
                if result == REDISCOVER:
                    for name in self._slot_deps:
                        self._slot_deps[name].update(self._take_deps[name])
                    missing = {
                        name: self._slot_deps[name] - subscribed[name]
                        for name in subscribed
                    }
                    topics = [task_topic(task) for task in sorted(missing["tasks"])]
                    topics += [
                        issue_topic(issue) for issue in sorted(missing["issues"])
                    ]
                    if topics and await self._add_topics(bell, topics):
                        break
                    for name, values in subscribed.items():
                        values.update(missing[name])
                    continue
                if result:
                    self._slot_announced = False
                    return ""
                if returning and not self._slot_announced:
                    await self.comment(
                        M.waiting_for_slot(self.cfg.regular_slots, self.cfg.extra_slots)
                    )
                    self._slot_announced = True
                self._slot_seq += 1
                await self._wait_named(
                    f"slot.wait.{self._slot_seq:04d}", BELL_EVENT_TYPE, bell, None
                )
                break

    async def _ensure_slot(self) -> None:
        """Work needs a slot: a run without one (back from a person, or resumed)
        takes one as a returning issue."""
        if not self.slot:
            await self.acquire_slot(returning=True, still_wanted=self._still_working)

    async def _still_working(self) -> str:
        """While a run waits for a slot mid-run: a newer run or a closed issue
        (the guard) stops it, so it leaves the queue. A person's pixi-stop or
        pixi-skip makes the guard wait for the label to come off first (in
        `_stop_wait`), and the run goes on afterwards."""
        await self.guard()
        return ""

    async def _renew_slot(self, *, full: bool = False) -> None:
        """Check slot ownership (`full`: before an agent turn); a run that
        lost its slot takes one again."""
        if not self.slot:
            return
        born = await self._run_born()
        priority = await self._priority()
        held = await self._slot_change(
            "renew",
            lambda record, now: slots.renew(
                record,
                self.issue_id,
                self._owner,
                now,
                full=full,
                born=born,
                priority=priority,
            ),
        )
        if held == slots.TAKEN:
            raise StopRun("superseded")
        if held != "held":
            await self._slot_gone()

    async def _slot_gone(self) -> None:
        """The run lost its slot: it gave it to a priority issue, or the
        record no longer names it. At a gate it waits for the person without one
        (the decision takes a slot back); a saved decision gate still waiting
        for its person counts as a gate here too. Elsewhere it waits for the
        next free slot (before returning issues when it gave way)."""
        self.slot = ""
        if self._open_gate is None and not self._decision_gate_open():
            await self.acquire_slot(returning=True, still_wanted=self._still_working)

    def _boundary(self) -> str | bool:
        """Where the run is: waiting for a person (also before a saved
        decision gate that still waits), in an agent turn (False), or
        working without an agent (CI, GitHub, merge, labels)."""
        if self._person_waits or self._decision_gate_pending:
            return slots.PERSON
        return False if self._agent_active else slots.WORK

    async def _mark(self) -> None:
        """Write where the run is into its holder entry. When no agent works
        on the issue, a priority issue it stands behind may take its slot, at
        once (the slot write rings the waiters) or later
        (see slots.py). Not while a help request about the slot store is
        open: the store is the thing that failed."""
        if not self.slot or self._slot_help:
            return
        marked = self._boundary()
        priority = await self._priority()
        born = await self._run_born()
        status = await self._slot_change(
            "boundary",
            lambda record, now: slots.boundary(
                record,
                self.issue_id,
                self._owner,
                now,
                at=marked,
                regular=self.cfg.regular_slots,
                extra=self.cfg.extra_slots,
                priority=priority,
                born=born,
            ),
        )
        if status == slots.TAKEN:
            raise StopRun("superseded")
        if status != "held":
            await self._slot_gone()

    async def _person_wait(self, start: bool) -> None:
        """A gate starts or stops waiting for a person."""
        self._person_waits += 1 if start else -1
        await self._mark()

    async def _priority(self, *, return_after_help: bool = False) -> float | None:
        """When a person added pixi-priority to the issue (its latest read),
        or None: no label, or one added by an app. Check the label on every
        call and cache the read only while it stays. Each iteration re-reads
        the issue as of now: while the unreadable-time
        help request is open the label may be removed, and then the wait ends
        without asking about the stale object's label again."""
        if self._priority_help:
            return self._priority_at
        issue = self.issue
        if issue is None or not issue.has(labels.PRIORITY):
            self._priority_at = None
            self._priority_read = False
            return None
        while not self._priority_read:
            issue = self.issue
            if issue is None or not issue.has(labels.PRIORITY):
                self._priority_at = None
                self._priority_read = False
                return None
            self._priority_seq += 1
            data = await self._attempt(
                f"priority.when.{self._priority_seq:04d}",
                lambda issue=issue: self.tracker.label_actor(
                    issue, labels.PRIORITY
                ).to_dict(),
            )
            if not data.get("ok"):
                self._priority_help = True
                try:
                    await self._on_failure(
                        "priority.when", str(data.get("error") or "")
                    )
                finally:
                    self._priority_help = False
                self._priority_asked = True
                if return_after_help:
                    return None
                continue
            value = data.get("value") or {}
            when = None
            if value.get("by_human"):
                added = str(value.get("added_at") or "")
                when = _epoch_seconds(added)
                if when is None:
                    self._priority_help = True
                    try:
                        await self.needs_human(
                            M.priority_time_unreadable_title(),
                            [_priority_time_detail(issue.key, added)],
                        )
                    finally:
                        self._priority_help = False
                    self._priority_asked = True
                    if return_after_help:
                        return None
                    continue
            self._priority_at = when
            self._priority_read = True
        return self._priority_at

    async def release_slot(
        self, *, best_effort: bool = False, ending: bool = False
    ) -> None:
        """Give the slot back and leave the queue (only what this run holds).
        `best_effort`: a failure is logged and other runs check this run's state
        (a stop path must not open a gate). `ending`: the run ends or stops for
        good, so its continuing marker goes too; giving the slot back at a gate
        keeps it, the run is still alive."""

        def change(record: Any, now: float) -> tuple[Any, Any]:
            released = slots.release(record, self.issue_id, self._owner)
            if ending:
                released = slots.clear_continuing(released, self.issue_id, self._owner)
            return released, None

        await self._slot_change("release", change, best_effort=best_effort)
        self.slot = ""

    async def _release_earlier_runs(self) -> None:
        """A resumed run ends without taking over what its predecessor left:
        the slot, queue place and precedence of the issue that this run or the
        stopped runs (`resume_task`, `resume_owners`) own go. What any other
        run of the issue owns stays.
        Best effort, like every stop path."""
        earlier = [o for o in (self.resume_task, *self.resume_owners) if o]
        await self._slot_change(
            "release",
            lambda record, now: (
                slots.clear_continuing(
                    slots.release(
                        slots.release_earlier(record, self.issue_id, earlier),
                        self.issue_id,
                        self._owner,
                    ),
                    self.issue_id,
                    self._owner,
                ),
                None,
            ),
            best_effort=True,
        )

    async def _check_holders(self) -> None:
        """Read the other holders' human priority label times, asking on bad
        reads. An answered help request ends the observation. The next one
        reads the issue and its priority, then prunes ended holders before
        checking the remaining holders."""
        key = self._slot_key()

        async def check() -> dict[str, Any]:
            record = slots.normalized(await self.ctx.kv_get(key))
            priority: dict[str, float | None] = {}
            errors: list[str] = []
            for issue_id, entry in record["holders"].items():
                if issue_id == self.issue_id:
                    continue
                issue_key = str(entry.get("key") or "")
                try:
                    other = self.tracker.get_issue(issue_id)
                    when = None
                    if other.has(labels.PRIORITY):
                        actor = self.tracker.label_actor(other, labels.PRIORITY)
                        if actor.by_human:
                            added = str(actor.added_at or "")
                            when = _epoch_seconds(added)
                            if when is None:
                                errors.append(_priority_time_detail(issue_key, added))
                                continue
                    priority[issue_id] = when
                except Exception as exc:  # noqa: BLE001 - report each failed read
                    errors.append(
                        f"{issue_key}: reading the pixi-priority label failed: "
                        f"{exc.__class__.__name__}: {exc}"
                    )
            return {
                "priority": priority,
                "errors": errors,
                "record": record,
                **self._slot_dependencies(record),
            }

        self._holder_asked = False
        self._slot_seq += 1
        data = await self._attempt(f"slot.check.{self._slot_seq:04d}", check)
        if not data.get("ok"):
            self._holder_priority = {}
            self._checked = None
            await self._on_failure("slot.check", str(data.get("error") or ""))
            return
        value = data["value"]
        self._checked = {name: value[name] for name in ("record", "tasks", "issues")}
        if not value.get("errors"):
            self._holder_priority = dict(value.get("priority") or {})
            return
        self._holder_priority = {}
        # Start a fresh observation after the answer.
        self._holder_asked = True
        await self.needs_human(M.priority_time_unreadable_title(), value["errors"])

    async def _human_activity(self) -> str:
        """When a person last acted on the issue; "" when it cannot be read."""
        issue = self._require_issue()
        self._slot_seq += 1
        data = await self._attempt(
            f"slot.activity.{self._slot_seq:04d}",
            lambda: self.tracker.last_human_activity(issue),
        )
        return str(data.get("value") or "") if data.get("ok") else ""

    async def _hold_at_gate(self, hold: GateHold) -> int | None:
        """One look at a human step: keep the slot while people react (the
        grace period from the last reaction) and give it back after that.
        Only the decision takes a slot back (`_slot_back`): a later reaction
        that decides nothing (a question in a comment) is noted, but the run
        waits on without a slot, so it neither queues nor blocks a new issue.
        Returns the remaining hold time, or None when no timer is needed.
        A slot-step help request in flight leaves the slot as it is."""
        grace = self.cfg.grace_seconds
        if self._slot_help:
            # The slot record's store failed and a person is being asked about
            # it: no slot step runs here until help arrives.
            return None
        activity = await self._human_activity()
        reacted = activity > hold.seen
        if reacted:
            hold.seen = activity
            # A resumed run must not count this reaction again: it goes into
            # the saved open gate.
            open_gate = self._open_gate
            assert open_gate is not None  # the gate opened before the loop
            open_gate["seen"] = activity
            await self.save_state()
        if self.slot:
            now = await self._slot_now()
            if hold.until is None:
                hold.until = now + grace
            elif reacted:
                # The grace period runs from the person's step, not from the
                # look that noticed it; an unreadable time counts as now.
                seen_at = _epoch_seconds(activity)
                hold.until = max(hold.until, (seen_at or now) + grace)
            if now >= hold.until:
                await self.release_slot()
                hold.until = None
                return None
            return max(1, math.ceil(hold.until - now))
        return None

    # --------------------------------------------------------------------- gates

    def _next_token(self, kind: str) -> str:
        self._gate_seq[kind] = self._gate_seq.get(kind, 0) + 1
        return gate_token(self.tag, kind, self._gate_seq[kind])

    async def _gate_outcome(
        self, kind: str, issue: TrackerIssue, anchor: TrackerComment
    ) -> tuple[str, str] | None:
        """(outcome, label to verify) when the gate's condition holds."""
        if kind == "comment":
            if await self.human_comments_since(anchor):
                return ("commented", "")
            return None
        if kind == "plan":
            if issue.has(labels.PLAN_CHANGES):
                return ("changes", labels.PLAN_CHANGES)
            if issue.has(labels.PLAN_APPROVED):
                return ("approved", labels.PLAN_APPROVED)
        elif kind == "review":
            if issue.has(labels.REVIEW_CHANGES):
                return ("changes", labels.REVIEW_CHANGES)
            if issue.has(labels.REVIEW_APPROVED):
                return ("approved", labels.REVIEW_APPROVED)
        elif kind == "input":
            if not issue.has(labels.NEEDS_INPUT):
                return ("answered", labels.NEEDS_INPUT)
        elif not issue.has(labels.NEEDS_HUMAN):  # the "human" gate
            return ("resolved", labels.NEEDS_HUMAN)
        return None

    async def _gate_opened(
        self,
        kind: str,
        token: str,
        anchor: TrackerComment,
        extra: Mapping[str, Any],
        *,
        seen: str = "",
    ) -> None:
        """Save which gate the run waits at, so a resumed run waits there too.
        `seen` is the newest human activity this run has already handled at
        the gate."""
        self._open_gate = {
            "kind": kind,
            "token": token,
            "anchor": anchor.to_dict(),
            "seen": seen or anchor.created_at,
            **extra,
        }
        if kind in DECISION_GATES:
            self._phase_data["decision_gate"] = self._open_gate
        await self.save_state()

    async def gate(
        self,
        kind: str,
        body: Callable[[str], str],
        *,
        resume: Mapping[str, Any] | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> tuple[str, TrackerComment]:
        """Every gate waits for a person (Gate 1, Gate 2, a question, a help
        request, a comment request): `pixi-working` is off while it waits and
        back on when the run goes on. The label is back on before the run
        takes its slot back: waiting for a free slot is not waiting for a
        person. It comes back only if the run had started: a gate before that
        (a new issue in Triage waiting for its first slot) leaves the issue
        without the label. Entering a saved decision gate here clears its
        pending marker; from then on the open gate and the wait counters
        stand for its wait."""
        if kind in DECISION_GATES:
            # The saved decision gate is here again: from now its own end puts
            # `pixi-working` and the slot back.
            self._decision_gate_pending = False
        self._human_waits += 1
        # The label comes back on only if the run had started: it was on
        # before the gate, or the run is past its start.
        started = self._may_work()
        await self._working_off()
        outcome = await self._gate(kind, body, resume=resume, extra=extra)
        self._human_waits -= 1
        # The flag of the answered failure is cleared before the label goes
        # back on: the person answered, so a later failure asks a person
        # again instead of waiting quietly.
        if self._slot_back_now():
            self._escalating = False
        # A gate waited out inside a saved decision gate leaves both the label
        # and the slot to that gate: it is still waiting for its person.
        if started and not self._decision_gate_open():
            await self._working_on()
        if not self._decision_gate_open():
            await self._slot_back()
        return outcome

    async def _gate(
        self,
        kind: str,
        body: Callable[[str], str],
        *,
        resume: Mapping[str, Any] | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> tuple[str, TrackerComment]:
        """Post the gate comment and wait until a human opens the gate.

        Each observation subscribes a bell to the issue before reading it.
        The tracker ingress rings for every label, status and comment change.
        A label change that does not open the gate can produce a comment, as
        can waiting for a slot after a decision. Only the slot hold has a
        timeout. `resume` is a gate an
        earlier run posted (token, anchor): no new comment, and its decision
        labels stay, so a decision made while no run waited still counts.
        `extra` is saved with the open gate (GATE_EXTRA_KEYS); once the gate is
        over it is no longer the open gate, so a later save does not hold it.
        """
        if resume:
            token = str(resume["token"])
            anchor = TrackerComment.from_dict(resume["anchor"])
            extra = {k: resume[k] for k in GATE_EXTRA_KEYS if k in resume}
            # A resumed gate starts from the activity the stopped run had
            # already handled; without it (an older state) from the comment.
            seen = str(resume.get("seen") or anchor.created_at)
            if extra.get("label_missing"):
                token = self._next_token(kind)
        else:
            decision_labels = GATE_DECISION_LABELS.get(kind, ())
            if decision_labels:
                await self.read_issue()
                await self.remove_labels_present(decision_labels)
            token = self._next_token(kind)
            anchor = await self.comment(body(token))
            seen = anchor.created_at
        await self._gate_opened(kind, token, anchor, extra or {}, seen=seen)
        # A person's step: a step boundary, where a priority issue may take
        # the slot; otherwise it is kept for the grace period from the last
        # reaction.
        await self._person_wait(True)
        hold = GateHold(seen=seen)
        previous: frozenset[str] | None = None
        while True:
            bell = await self._subscribe(
                token.rsplit(":", 1)[-1], [issue_topic(self.issue_id)]
            )
            issue = await self.read_issue()
            issue = await self.guard(issue)
            outcome = await self._gate_outcome(kind, issue, anchor)
            if outcome is not None:
                result, label = outcome
                if not label:
                    await self._person_wait(False)
                    self._open_gate = None
                    return result, anchor
                # input/human gates open when their label is removed; the
                # others when a decision label is added. Either way only a
                # person's change counts.
                removed = kind in REMOVAL_GATES
                actor_data = await self._step(
                    f"label.actor.{label}",
                    lambda label=label, issue=issue, removed=removed: (
                        self.tracker.label_actor(
                            issue, label, removed=removed
                        ).to_dict()
                    ),
                )
                actor = LabelActor.from_dict(actor_data)
                missing_gate = kind == "human" and bool(
                    (extra or {}).get("label_missing")
                )
                if actor.by_human and (
                    not missing_gate or actor.added_at > anchor.created_at
                ):
                    self._last_actor = actor.actor_name
                    await self._person_wait(False)
                    self._open_gate = None
                    return result, anchor
                if missing_gate:
                    outcome = None
                else:
                    token = self._next_token(kind)
                if missing_gate:
                    pass
                elif removed:
                    await self.add_label(label)
                    await self.comment(M.unverified_removal(label, token, actor))
                else:
                    await self.remove_label(label)
                    await self.comment(M.unverified_label(label, token, actor))
                if not missing_gate:
                    await self._gate_opened(
                        kind, token, anchor, extra or {}, seen=hold.seen
                    )
                    previous = None
                    continue
            own = GATE_OWN_LABELS[kind] & frozenset(issue.labels)
            if previous is not None and own != previous:
                token = self._next_token(kind)
                if not (extra or {}).get("label_missing"):
                    await self.comment(M.still_waiting(token, kind))
                await self._gate_opened(
                    kind, token, anchor, extra or {}, seen=hold.seen
                )
            previous = own
            wait = await self._hold_at_gate(hold)
            await self._wait_bell(f"gate.{token}", bell, wait)

    def _slot_back_now(self) -> bool:
        """Whether the run takes its slot back now: it holds none, it is not
        waiting for one, and no other gate waits for a person."""
        return not self.slot and not self._acquiring and not self._person_waits

    async def _slot_back(self) -> None:
        """The person decided: the run goes on, so it needs its slot back. The
        take is a step of its own, so its failure asks a person again instead
        of waiting quietly, whatever help request the person just answered.
        Not for a help request opened while the run waits for a slot: that
        wait goes on as it was (a new issue stays new) once it is answered.
        Nor for a gate opened inside another gate (still counted in
        `_person_waits`): the run waits for a person there again, and that
        gate's own decision takes the slot back."""
        if not self._terminal_note_recovery and self._slot_back_now():
            await self.acquire_slot(
                returning=True,
                still_wanted=self._still_working,
            )

    async def labelled_gate(
        self,
        kind: str,
        gate_labels: Sequence[str],
        body: Callable[[str], str],
        *,
        resume: Mapping[str, Any] | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> tuple[str, TrackerComment]:
        """Check pixi-skip, add the gate's labels, then post the gate and wait.

        The guard comes first so a stopped run puts up no labels or gate
        comment. A resumed gate already has its labels.
        """
        if resume:
            return await self.gate(kind, body, resume=resume)
        await self.guard()
        for label in gate_labels:
            await self.add_label(label)
        return await self.gate(kind, body, extra=extra)

    async def ask_input(
        self, questions: Sequence[str], *, role: str = "", earlier: Sequence[str] = ()
    ) -> list[str]:
        """Ask people and return their answers. `role` and the answers of the
        turn so far (`earlier`) are saved with the gate."""
        _, anchor = await self.labelled_gate(
            "input",
            [labels.NEEDS_INPUT],
            lambda t: M.question(questions, t),
            extra={"role": role, "answers": list(earlier)} if role else None,
        )
        return await self._answer_in_a_comment(anchor, role, earlier)

    async def _answer_in_a_comment(
        self, anchor: TrackerComment, role: str, answers: Sequence[str]
    ) -> list[str]:
        """Comments people wrote since the question. The label came off
        without one: the agent would only ask the same question again, so the
        run asks for the answer in a comment and puts the label back; that
        repeats until the label comes off with a new human comment. `role` and
        the answers of the turn so far (`answers`) go with the new gate, so a
        run resumed there waits the same way."""
        extra = {"role": role, "answers": list(answers)} if role else None
        while True:
            found = await self.human_comments_since(anchor)
            if found:
                return found
            # The guard comes first, as in `labelled_gate`: a stopped or
            # closed run puts up no label and no gate comment.
            await self.guard()
            await self.add_label(labels.NEEDS_INPUT)
            await self.gate("input", M.answer_request, extra=extra)

    async def needs_human(self, title: str, details: Sequence[str]) -> None:
        await self.guard()
        value = await self._change_label(labels.NEEDS_HUMAN, True)
        if value.get("missing"):
            team = str(value["team"])
            _, anchor = await self.gate(
                "human",
                lambda t: M.needs_human_label_missing(title, details, team, t),
                extra={"label_missing": team},
            )
        else:
            _, anchor = await self.gate(
                "human", lambda t: M.needs_human(title, details, t)
            )
        await self._helped(anchor)

    async def _helped(self, anchor: TrackerComment) -> None:
        """A help request is over: from now on its answers go to the next turns."""
        self.help_anchor = anchor
        await self.save_state()

    async def _read_comments(self, label: str) -> list[TrackerComment]:
        """Every comment of the issue, read in a step numbered on its own per
        `label`, like the state steps, so a run that started before such a
        read existed keeps its step names. A failure asks a person and reads
        again."""
        issue = self._require_issue()
        while True:
            self._read_seq[label] += 1
            data = await self._attempt(
                f"{label}.{self._read_seq[label]:04d}",
                lambda: [c.to_dict() for c in self.tracker.list_comments(issue)],
            )
            if data.get("ok"):
                break
            await self._on_failure(label, str(data.get("error") or ""))
        return [TrackerComment.from_dict(d) for d in data.get("value") or []]

    async def _read_help_comments(self) -> list[TrackerComment]:
        """People's comments since the latest help request (none before one)."""
        anchor = self.help_anchor
        if anchor is None:
            return []
        return [
            c
            for c in await self._read_comments("help.comments")
            if not c.from_workflow
            and c.body.strip()
            and c.created_at > anchor.created_at
        ]

    def _prompt(
        self,
        make: Callable[[Sequence[TrackerComment]], str],
        comments: Sequence[TrackerComment] | None = None,
        *,
        with_help: bool = False,
    ) -> Callable[[], Awaitable[str]]:
        """A step's prompt, built again for every try, so what people wrote
        for a help request or a question in between reaches the next try:
        `make` gets the issue as last read (`self.issue`) and the
        discussion. The first try uses `comments`, the ones the step read;
        each later try reads them again (None: the prompt shows no
        discussion, nothing is read). `with_help`: `help_comments` is read
        again before each try."""
        current = list(comments or [])
        tries = 0

        async def build() -> str:
            nonlocal current, tries
            if with_help:
                self.help_comments = await self._read_help_comments()
            if tries and comments is not None:
                current = await self._read_comments("help.discussion")
            tries += 1
            return make(current)

        return build

    async def change_requests(
        self, anchor: TrackerComment, label: str, *, answered: Sequence[str] = ()
    ) -> list[str]:
        """Comments that explain a `*-changes` decision; waits for one if missing.
        `answered`: comments that already were answers to an agent's question."""
        requests = _without(await self.human_comments_since(anchor), answered)
        if requests:
            return requests
        await self.gate("comment", lambda t: M.comment_request(label, t))
        return _without(await self.human_comments_since(anchor), answered)

    # -------------------------------------------------------------------- agents

    def _agent_kwargs(self, role: str, label: str) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "interrupt_on": {
                "event_type": EVENT_TYPE,
                "correlation_prefix": stop_signal_prefix(
                    self.tracker.name, self.issue_id
                ),
            },
            "harness": self.cfg.harness,
            "model": self.cfg.model,
            "reasoning": self.cfg.effort(role),
            "metadata": {
                "forge_role": role,
                "forge_step": label,
                "forge_issue": self.key,
                "forge_tracker": self.tracker.name,
            },
        }
        if self.cfg.agent_principal:
            kwargs["principal"] = self.cfg.agent_principal
        sandbox_config: dict[str, Any] = {}
        if self.cfg.skills_off:
            sandbox_config["skill_overrides"] = {
                name: "off" for name in self.cfg.skills_off
            }
            sandbox_config["skill_overrides_mode"] = self.cfg.skills_mode
        if self.cfg.system_prompt_paths:
            sandbox_config["system_prompt_paths"] = list(self.cfg.system_prompt_paths)
        if sandbox_config:
            kwargs["sandbox_config"] = sandbox_config
        return kwargs

    async def _agent_turn(
        self, role: str, label: str, prompt: str, thread: str
    ) -> TurnResult:
        """One turn. A failed turn is checkpointed as a failure, with the
        detail the host reported. The slot's ownership is checked first
        (again for the first turn, see _agent_once): the turn may last the
        whole turn limit."""
        await self._renew_slot(full=True)
        # Deliberate issue read immediately before every turn: interrupt_on
        # sees only signals emitted after the turn starts, so close that gap.
        while True:
            self._turn_guard_seq += 1
            data = await self._attempt(
                f"stop.before_turn.{self._turn_guard_seq:04d}",
                lambda: self.tracker.get_issue(self.issue_id).to_dict(),
            )
            if data.get("ok"):
                break
            await self._on_failure("stop.before_turn", str(data.get("error") or ""))
        self.issue = TrackerIssue.from_dict(data["value"])
        stop = await self._stop_label(self.issue, only_stop=True)
        if stop:
            await self._stop_wait(stop, self.issue)
        saved = self._stopped_turn
        consumed = False
        if saved and ".restart" in label:
            # Only this turn's own key: another turn's restart leaves the saved
            # turn's key for that turn.
            restarted = (
                label.split(".restart", 1)[0]
                .removesuffix(".retry")
                .removesuffix(".repair")
            )
            consumed = (saved["role"], saved["label"]) == (role, restarted)
        name = self._name(f"agent.{label}")
        task = str(getattr(self.ctx, "task_id", "") or "")

        async def run() -> dict[str, Any]:
            message_id = f"mi-issue-forge:{task}:{name}"
            try:
                result = await self.ctx.agent_turn(
                    prompt,
                    thread_key=thread,
                    message_id=message_id,
                    idempotency_key=message_id,
                    **self._agent_kwargs(role, label),
                )
            except Exception as exc:  # noqa: BLE001 - checkpointed as a failure value
                detail = getattr(exc, "detail", None)
                return {
                    "failed": True,
                    "error": f"{exc.__class__.__name__}: {exc}",
                    "detail": dict(detail) if isinstance(detail, Mapping) else {},
                }
            return {
                "result_text": str((result or {}).get("result_text") or ""),
                "execution_id": str((result or {}).get("execution_id") or ""),
            }

        data = await self._attempt(name, run, retries=0)
        if consumed:
            # The key goes when the restarted turn returns, not before its
            # platform call: a run a mode switch stops inside that call keeps
            # it, so its continuation finds the sandbox.
            self._stopped_turn = None
            await self.save_state()
        value = data.get("value") or {}
        if not data.get("ok"):
            # A failure checkpointed before turns kept their detail.
            return TurnResult(
                False, error=str(data.get("error") or "agent turn failed")
            )
        if value.get("failed"):
            return TurnResult(
                False,
                error=str(value.get("error") or "agent turn failed"),
                detail=value.get("detail") or {},
            )
        return TurnResult(True, text=str(value.get("result_text") or ""))

    async def _sandbox_exists(self, thread: str) -> bool:
        """Read sandbox existence in durable steps, asking for help on failure."""
        while True:
            self._thread_status_seq += 1
            data = await self._attempt(
                f"thread.status.{self._thread_status_seq:04d}",
                lambda: self.ctx.thread_status(thread),
                on_failed=lambda error: self._log_thread_status_failure(thread, error),
            )
            if not data.get("ok"):
                await self._on_failure("thread.status", str(data.get("error") or ""))
                continue
            return bool(data["value"]["exists"])

    async def _restart_thread(
        self, role: str, task: str, thread: str
    ) -> tuple[str, str]:
        if self._sandbox_answer and self._sandbox_answer[0] == thread:
            exists = self._sandbox_answer[1]
            self._sandbox_answer = None
        else:
            exists = await self._sandbox_exists(thread)
        if exists:
            return thread, continue_after_stop_prompt(task)
        issue = self._require_issue()
        await self._step(
            f"comment.thread.status.{self._thread_status_seq:04d}",
            lambda issue=issue: self.tracker.comment(
                issue, M.sandbox_missing()
            ).to_dict(),
        )
        return self._new_thread(role), task

    def _log_thread_status_failure(self, thread: str, error: str) -> None:
        """The sandbox read failed after its retries; the run asks for help."""
        self.ctx.log(
            "mi_issue_forge_thread_status_failed",
            level="error",
            thread=thread,
            error=error,
        )

    async def _patient_turn(
        self,
        role: str,
        label: str,
        prompt: str,
        thread: str,
        budget: WaitBudget,
        *,
        task: str | None = None,
    ) -> TurnResult:
        """A turn that waits out a model provider error and then goes on in
        the same sandbox and thread: until the reset the error gives (at least
        30 seconds), or 30 seconds doubling, at most 15 minutes in total over
        the whole turn (`budget`). A reset farther away, or an error that
        outlasts the wait, is returned with `provider` set.
        A turn that a person's stop interrupted waits for the label to come
        off (with the label already gone it restarts at once)
        and restarts through _restart_thread with task, the turn's own task
        (prompt when not given). A saved stopped_turn whose role and base
        label match is restarted the same way, once, during the first pass of
        the resumed phase; the key is cleared when that restarted turn
        returns, so a run stopped inside it keeps the key."""
        own_task = task if task is not None else prompt
        restarts = 0
        saved = self._stopped_turn
        if (
            saved
            and saved["role"] == role
            and saved["label"] == label.removesuffix(".retry").removesuffix(".repair")
        ):
            thread, prompt = await self._restart_thread(role, own_task, saved["thread"])
            restarts = 1
        turn = await self._agent_turn(
            role, f"{label}.restart{restarts}" if restarts else label, prompt, thread
        )
        n = 0
        while not turn.ok:
            if not turn.detail:
                return replace(turn, thread=thread)
            if (turn.detail or {}).get("reason") == "turn_interrupted":
                issue = await self.read_issue()
                stop = await self._stop_label(issue, only_stop=True)
                if stop:
                    self._stopped_turn = {
                        "role": role,
                        "label": label.removesuffix(".retry").removesuffix(".repair"),
                        "thread": thread,
                    }
                    await self.save_state()
                    await self._stop_wait(stop, issue)
                restarts += 1
                thread, restart_prompt = await self._restart_thread(
                    role, own_task, thread
                )
                turn = await self._agent_turn(
                    role, f"{label}.restart{restarts}", restart_prompt, thread
                )
                continue
            now = await self._now(f"provider.{label}")
            failure = provider_failure(turn.detail, now)
            if failure is None:
                return replace(turn, thread=thread)
            left = self.provider_max_wait - budget.waited
            if failure.reset_in is not None and failure.reset_in > 0:
                reset = math.ceil(failure.reset_in)
                if reset > left:
                    return replace(turn, provider=failure, thread=thread)
                # At least 30 seconds, but never past the budget: a reset
                # within it is waited for even when less than 30 s are left.
                delay = min(max(reset, PROVIDER_FIRST_WAIT_SECONDS), left)
            else:
                # No reset time, or one already past: back off.
                delay = min(PROVIDER_FIRST_WAIT_SECONDS * 2**budget.waits, left)
                if delay <= 0:
                    return replace(turn, provider=failure, thread=thread)
            await self._sleep(f"provider.{label}", delay)
            budget.waited += delay
            budget.waits += 1
            n += 1
            turn = await self._agent_turn(
                role,
                f"{label}.continue{n}",
                continue_prompt(failure.description),
                thread,
            )
        return replace(turn, thread=thread)

    def _turn_failure(self, label: str, turn: TurnResult) -> TurnFailure:
        if turn.provider is not None:
            return TurnFailure(
                M.provider_failure_title(label),
                (
                    M.provider_failure_reason(
                        turn.provider.description,
                        turn.provider.reset_at,
                        passed=turn.provider.reset_passed,
                    ),
                    turn.error,
                ),
            )
        return TurnFailure(M.technical_failure_title(label), (turn.error,))

    @staticmethod
    def _validate(
        text: str,
        model: type[BaseModel],
        check: Check | None,
        *,
        replan_ids: Sequence[str] | None = None,
    ) -> tuple[dict[str, Any] | None, list[str]]:
        if final_json_kind(text) == "array":
            # The embedded /code-review asks for an array of findings; say so
            # instead of validating one of its elements.
            return None, [
                (
                    "(root): the final JSON block is an array; reply with one JSON "
                    "object that matches the schema"
                )
            ]
        parsed = extract_json_object(text)
        if parsed is None:
            return None, ["the answer has no JSON object (a fenced ```json block)"]
        try:
            data = model.model_validate(parsed).model_dump(mode="json")
        except ValidationError as exc:
            errors = format_errors(exc)
            if replan_ids is not None:
                errors.append(_valid_ids_line(_RESPONSES_KEY, replan_ids))
            return None, errors
        errors = check(data) if check else []
        return (None, errors) if errors else (data, [])

    async def _agent_once(
        self,
        role: str,
        label: str,
        prompt: str,
        model: type[BaseModel],
        check: Check | None,
        *,
        replan_ids: Sequence[str] | None = None,
    ) -> dict[str, Any] | TurnFailure:
        """One turn with its retry and repair. The slot comes first: renewing
        it may wait for a free slot, ask a person about the slot store or stop
        the run, and none of that is an agent working on the issue.
        `pixi-working` is on for the whole run (see `_working_on`); the turn
        makes sure of it and leaves it on when it ends."""
        await self._renew_slot(full=True)
        await self._working_on()
        self._agent_active = True
        outcome = await self._turn_with_repair(
            role, label, prompt, model, check, replan_ids=replan_ids
        )
        self._agent_active = False
        # No agent works on the issue now: a priority issue it stands behind
        # may take its slot.
        await self._mark()
        return outcome

    async def _turn_with_repair(
        self,
        role: str,
        label: str,
        prompt: str,
        model: type[BaseModel],
        check: Check | None,
        *,
        replan_ids: Sequence[str] | None = None,
    ) -> dict[str, Any] | TurnFailure:
        budget = WaitBudget()
        thread = self._new_thread(role)
        turn = await self._patient_turn(role, label, prompt, thread, budget)
        thread = turn.thread or thread
        if not turn.ok and turn.provider is None:
            # The turn itself failed: try once more, in a new sandbox.
            thread = self._new_thread(role)
            turn = await self._patient_turn(
                role, f"{label}.retry", prompt, thread, budget
            )
            thread = turn.thread or thread
        if not turn.ok:
            return self._turn_failure(label, turn)
        data, errors = self._validate(turn.text, model, check, replan_ids=replan_ids)
        if data is not None:
            return data
        # The repair quotes the answer it fixes. A stop restart also carries
        # the full task, because a lost conversation loses its rules and schema.
        request = repair_prompt(errors, turn.text)
        repair = await self._patient_turn(
            role,
            f"{label}.repair",
            request,
            thread,
            budget,
            task=f"{prompt}\n\n{request}",
        )
        if not repair.ok:
            # The repair turn gave no answer at all (a provider stop or a
            # technical failure): not an answer that failed the check twice.
            return self._turn_failure(label, repair)
        data, errors = self._validate(repair.text, model, check, replan_ids=replan_ids)
        if data is not None:
            return data
        return TurnFailure(M.invalid_answer_title(label), tuple(errors), invalid=True)

    async def agent(
        self,
        role: str,
        label: str,
        prompt: Callable[[], Awaitable[str]],
        model: type[BaseModel],
        *,
        check: Check | None = None,
        replan_ids: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Run one agent turn in a new sandbox and return its checked answer.

        An answer that fails the check gets one repair turn in the same
        sandbox, with the previous answer quoted in the prompt; after that a
        person is asked to help, then the step starts again in a new sandbox.
        `prompt` builds the prompt for each try (`_prompt`), so the try after
        a help request shows the answer to it.
        `replan_ids` gives the re-plan's round ids. With a schema error, they
        are listed in the repair message and, if repair also fails, the help
        request.
        """
        while True:
            outcome = await self._agent_once(
                role, label, await prompt(), model, check, replan_ids=replan_ids
            )
            if not isinstance(outcome, TurnFailure):
                return outcome
            await self.needs_human(outcome.title, outcome.details)

    # ------------------------------------------------------------ change turns

    async def _head(self, repo: str, branch: str) -> str:
        head = await self._step(
            f"github.branch.{repo}",
            lambda: self.github.branch_head(repo, branch),
        )
        return str(head or "")

    async def _pushes(
        self, scope: Sequence[Mapping[str, Any]], before: Mapping[str, str]
    ) -> list[dict[str, Any]]:
        """What GitHub shows per repository after a turn."""
        pushes = []
        for row in scope:
            repo, branch = str(row["repo"]), str(row["branch"])
            after = await self._head(repo, branch)
            moved = bool(after) and after != before.get(repo, "")
            commits: list[dict[str, str]] = []
            if moved:
                since = before.get(repo) or str(row["base"])
                commits = await self._step(
                    f"github.compare.{repo}",
                    lambda repo=repo, since=since, after=after: self.github.compare(
                        repo, since, after
                    ),
                )
            pushes.append(
                {
                    "repo": repo,
                    "branch": branch,
                    "head_sha": after,
                    "moved": moved,
                    "commits": commits,
                }
            )
        return pushes

    def _apply_pushes(self, pushes: Sequence[Mapping[str, Any]]) -> None:
        for push in pushes:
            for pr in self.prs:
                if pr["repo"] == push["repo"] and push["moved"]:
                    pr["head_sha"] = push["head_sha"]

    async def change_turn(
        self,
        role: str,
        label: str,
        make_prompt: Callable[[Sequence[str], Sequence[TrackerComment]], str],
        model: type[BaseModel],
        scope: Sequence[Mapping[str, Any]],
        title: str,
        *,
        check: Check | None = None,
        return_blocked: bool = False,
        summarize: Callable[[dict[str, Any], list[dict[str, Any]]], str] | None = None,
        details: Callable[[dict[str, Any]], list[str]] | None = None,
        rounds: list[dict[str, Any]] | None = None,
        with_help: bool = False,
        comments: Sequence[TrackerComment] | None = None,
        measured_from: Mapping[str, str] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """One agent turn over every repository in `scope`, checked against GitHub.

        Questions go to the tracker (pixi-needs-input) and the turn runs again
        with the answers; `blocked` asks a person (pixi-needs-human) and runs
        again, unless `return_blocked`. A repository the agent says it pushed
        but whose branch did not move on GitHub during that round is a mismatch
        for a person.

        The returned pushes are measured from the heads before the first round,
        so a push made in a round that ended with a question or a block still
        counts for the caller; each round's comment shows that round's pushes.
        `rounds`, when given, collects every round's answer, not only the last.
        `with_help`: before each try, `help_comments` is read again, for a
        prompt that shows the answers to the latest help request.
        `make_prompt` gets the answers and the discussion: `comments` (read by
        the caller) for the first try, read again for every later round and
        try; None for a prompt that shows no discussion.
        """
        # The answers a resumed run got while nothing ran, to the question this
        # agent asked before the stop.
        answers: list[str] = self.answered.pop(role, [])
        repos = [str(r["repo"]) for r in scope]
        start: dict[str, str] = dict(measured_from) if measured_from is not None else {}
        prompt = self._prompt(
            lambda discussion: make_prompt(answers, discussion),
            comments,
            with_help=with_help,
        )
        while True:
            await self.guard()
            round_before = {
                str(r["repo"]): await self._head(str(r["repo"]), str(r["branch"]))
                for r in scope
            }
            if not start:
                # Taken after the first guard: a stopped run reads nothing from GitHub.
                start = round_before
            data = await self.agent(
                role,
                label,
                prompt,
                model,
                check=all_checks(repo_check(repos), check),
            )
            if rounds is not None:
                rounds.append(data)
            pushes = await self._pushes(scope, round_before)
            claims = {str(r["repo"]): r for r in data["repositories"]}
            mismatches = [
                M.push_mismatch(p["repo"], p["branch"])
                for p in pushes
                if claims[p["repo"]]["status"] == "pushed" and not p["moved"]
            ]
            if mismatches:
                await self.needs_human(M.agent_blocked_title(label), mismatches)
                continue
            self._apply_pushes(pushes)
            if role != "implement":
                self._note_later_changes(title, data, pushes)
            status = str(data.get("status"))
            if status == "done" or any(p["moved"] for p in pushes):
                if summarize is not None:
                    body = summarize(data, pushes)
                else:
                    body = M.change_summary(
                        title,
                        pushes,
                        {
                            str(r["repo"]): str(r["summary"])
                            for r in data["repositories"]
                        },
                        checks={
                            str(r["repo"]): r["checks"] for r in data["repositories"]
                        },
                        deviations=data.get("deviations") or [],
                        responses=[
                            " — ".join(str(v) for v in r.values() if str(v))
                            for r in data.get("responses") or []
                        ],
                        details=details(data) if details else [],
                    )
                await self.comment(body)
            if status == "question":
                answers = answers + await self.ask_input(
                    data["questions"], role=role, earlier=answers
                )
                continue
            if status == "blocked" and not return_blocked:
                lines = list(data.get("questions") or data.get("blockers") or [])
                if details:
                    lines += details(data)
                await self.needs_human(M.agent_blocked_title(label), lines)
                continue
            if round_before != start:
                pushes = await self._pushes(scope, start)
            if measured_from is not None:
                for push in pushes:
                    push["moved"] = bool(push["commits"])
            return data, pushes

    def _note_later_changes(
        self,
        title: str,
        data: Mapping[str, Any],
        pushes: Sequence[Mapping[str, Any]],
    ) -> None:
        """A round after the implementation pushed: Gate 2's notes say what it
        changed, so a deviation the implementer reported earlier is not the
        last word (the review may have changed that very file)."""
        claims = {str(r["repo"]): r for r in data.get("repositories") or []}
        for push in pushes:
            if not push["moved"]:
                continue
            claim = claims.get(str(push["repo"])) or {}
            fixed = [
                f"{f['file']}:{f['line']} {f['summary']}"
                if f.get("line") is not None
                else f"{f['file']} {f['summary']}"
                for f in (claim.get("code_review") or {}).get("findings") or []
                if f.get("outcome") == "fixed"
            ]
            self.reviewer_notes["later"].append(
                M.later_change(
                    title, str(push["repo"]), str(claim.get("summary") or ""), fixed
                )
            )

    # --------------------------------------------------------------------- state

    def _state_key(self) -> str:
        return f"{self.tracker.name}:{self.issue_id}"

    def _snapshot(self) -> dict[str, Any]:
        return {
            "owner": str(getattr(self.ctx, "task_id", "") or ""),
            "phase": self._phase,
            "phase_data": self._phase_data,
            "open_gate": self._open_gate,
            "plan": self.plan,
            "repo_info": self.repo_info,
            "prs": self.prs,
            "code_findings": self.code_findings,
            "skipped_findings": self.skipped_findings,
            "conflict_resolved": self.conflict_resolved,
            "answered": self.answered,
            "max_level": self.max_level,
            "approved_by": self.approved_by,
            "reviewer_notes": self.reviewer_notes,
            "implementer_checks": self.implementer_checks,
            "ui_state": self.ui_state,
            "help_anchor": self.help_anchor.to_dict() if self.help_anchor else None,
            "stop_notices": self._stop_notices,
            "stopped_turn": self._stopped_turn,
            "status_note": self._status_note,
            "merging": self._merging,
        }

    def _restore(self, snapshot: Mapping[str, Any]) -> None:
        self._phase = str(snapshot.get("phase") or "")
        saved_turn = snapshot.get("stopped_turn")
        self._stopped_turn = (
            dict(saved_turn)
            if saved_turn
            and self._phase in ("implementing", "loop", "review_gate", "merging")
            else None
        )
        self._phase_data = dict(snapshot.get("phase_data") or {})
        self._open_gate = snapshot.get("open_gate") or None
        self.plan = dict(snapshot.get("plan") or {})
        self.repo_info = dict(snapshot.get("repo_info") or {})
        self.prs = [dict(pr) for pr in snapshot.get("prs") or []]
        self.code_findings = list(snapshot.get("code_findings") or [])
        self.skipped_findings = list(snapshot.get("skipped_findings") or [])
        self.conflict_resolved = bool(snapshot.get("conflict_resolved"))
        self.answered = {
            str(role): [str(a) for a in answers]
            for role, answers in (snapshot.get("answered") or {}).items()
        }
        self.max_level = snapshot.get("max_level") or None
        self.approved_by = str(snapshot.get("approved_by") or "")
        self.implementer_checks = dict(snapshot.get("implementer_checks") or {})
        self.ui_state = dict(snapshot.get("ui_state") or {})
        anchor = snapshot.get("help_anchor")
        self.help_anchor = TrackerComment.from_dict(anchor) if anchor else None
        self._stop_notices = {
            str(name): str(addition)
            for name, addition in (snapshot.get("stop_notices") or {}).items()
        }
        notes = snapshot.get("reviewer_notes") or {}
        self.reviewer_notes = {
            "plan_check": list(notes.get("plan_check") or []),
            "deviations": [str(d) for d in notes.get("deviations") or []],
            "later": [str(d) for d in notes.get("later") or []],
        }
        self._status_note = snapshot.get("status_note") or None
        self._merging = bool(snapshot.get("merging"))

    async def _state_call(self, action: str, fn: Callable[[], Any]) -> None:
        """A save or delete; a failure is logged, the run goes on (only a later
        resume would miss the state)."""
        self._state_seq += 1

        def log_failure(error: str) -> None:
            self.ctx.log(
                "mi_issue_forge_state_failed",
                level="error",
                action=action,
                key=self._state_key(),
                error=error,
            )

        await self._attempt(
            f"state.{action}.{self._state_seq:04d}", fn, on_failed=log_failure
        )

    async def save_state(
        self, phase: str | None = None, data: Mapping[str, Any] | None = None
    ) -> None:
        """Save the run's state; with `phase`, a new phase starts (no gate open)."""
        if phase is not None:
            self._phase = phase
            self._phase_data = dict(data or {})
            self._open_gate = None
            self._state_ready = True
        if not self._state_ready:
            return
        snapshot = self._snapshot()
        await self._state_call(
            "save", lambda: self.ctx.kv_put(self._state_key(), snapshot)
        )

    async def clear_state(self) -> None:
        await self._state_call("delete", lambda: self.ctx.kv_delete(self._state_key()))

    async def resume(self) -> tuple[str, str]:
        """Where a run started by a mode switch goes on: (entry, skip reason).

        The issue decides first: finished ends it (and deletes the saved
        state); a person's `pixi-stop` or `pixi-skip` on the issue makes the
        run wait for the label to come off before any clean-up or step of the
        saved phase, so the stopped run's branch and pull request stay while it
        is on and no phase of the saved state starts (a fresh start waits the
        same way inside `run()`); it waits without a slot or queue place for
        the issue. Triage is checked after the saved state and history.
        Then the saved state: only state owned by `resume_task` or one of
        `resume_owners` is resumed; without it the run starts from the
        beginning without the grace period ("start_resumed"). Otherwise the
        run takes the state over and continues from the saved phase, after
        waiting out an open question, help request or comment request first.
        """
        issue = await self.read_issue()
        finished = self._finished(issue, started=False)
        if finished:
            snapshot = await self._step(
                "state.load", lambda: self.ctx.kv_get(self._state_key())
            )
            if (
                snapshot
                and snapshot.get("phase") in PHASES
                and snapshot.get("owner") in (self.resume_task, *self.resume_owners)
            ):
                self._restore(snapshot)
                self._state_ready = True
                self._terminal_note_recovery = True
                try:
                    note = self._status_note
                    gate = self._open_gate
                    if note and note.get("help") and gate and gate["kind"] == "human":
                        _, anchor = await self.gate("human", lambda t: "", resume=gate)
                        await self._helped(anchor)
                    await self._finish_status_note(issue, finished=True)
                finally:
                    self._terminal_note_recovery = False
            await self.clear_state()
            # A stop path: a failure must not open a help request on a
            # closed issue; other runs check its run state.
            await self._release_earlier_runs()
            # A pixi-working the stopped run left: nothing works on it now.
            self._working = issue.has(labels.WORKING)
            await self._working_off(best_effort=True)
            return "", "finished"
        snapshot = await self._step(
            "state.load", lambda: self.ctx.kv_get(self._state_key())
        )
        if (
            not snapshot
            or snapshot.get("phase") not in PHASES
            or snapshot.get("owner") not in (self.resume_task, *self.resume_owners)
        ):
            # No state belongs to this run. History distinguishes a fresh issue.
            if issue.status_name == self.cfg.status_triage:
                history = await self._status_history(issue)
                if not any(
                    move["to"]
                    in (
                        self.cfg.status_in_progress,
                        self.cfg.status_done,
                        self.cfg.status_canceled,
                    )
                    for move in history
                ):
                    self.triage_key = issue.triage_entered_at
                    return "start", ""
                self._restoring_status = True
                try:
                    issue = await self._restore_triage(issue)
                finally:
                    self._restoring_status = False
                self._require_unfinished(issue, started=False)
            return "start_resumed", ""
        self._restore(snapshot)
        self._state_ready = True
        issue = await self._finish_status_note(issue)
        # A decision gate in a decision phase waits for its person still, also
        # when the open gate saved next to it is a help request or a comment
        # request that is waited out first.
        self._decision_gate_pending = self._phase in DECISION_PHASES and bool(
            self._phase_data.get("decision_gate")
        )
        # The slot the stopped run held, if it still has one.
        born = await self._run_born()
        kind = await self._slot_change(
            "adopt",
            lambda record, now: slots.adopt(
                record, self.issue_id, self._owner, now, born
            ),
        )
        if kind == slots.TAKEN:
            raise StopRun("superseded")
        self.slot = str(kind or "")
        # The stopped run's pixi-working, if it left one: this run goes on
        # with it, and a gate it waits at first takes it off.
        self._working = issue.has(labels.WORKING)
        # The run takes over an issue that is already In Progress: it is past
        # its start, so `pixi-working` is on from here on.
        self._started = True
        run_id = str(getattr(self.ctx, "run_id", "") or self.tag)
        resumed = await self.comment(M.resumed(run_id))
        self.my_run = run_marker(resumed.body) or run_id
        # The state is this run's now: stopped by the next switch, it resumes.
        await self.save_state()
        if issue.status_name == self.cfg.status_triage:
            self._restoring_status = True
            try:
                issue = await self._restore_triage(issue)
            finally:
                self._restoring_status = False
            self._require_unfinished(issue, started=False)
            await self._keep_in_progress(issue)
        gate = self._open_gate
        if gate and gate["kind"] not in DECISION_GATES:
            # A question, help request or comment request: wait it out, then
            # the phase starts again with the answer in the comments.
            kind = str(gate["kind"])
            _, anchor = await self.gate(kind, lambda t: "", resume=gate)
            if kind == "human":
                await self._helped(anchor)
            role = str(gate.get("role") or "")
            if kind == "input":
                # A removal without a comment does not start the step again:
                # the run asks for the comment and puts the label back, as a
                # run that never stopped does.
                earlier = [str(answer) for answer in gate.get("answers") or []]
                answers = await self._answer_in_a_comment(anchor, role, earlier)
                if (
                    role in ANSWERED_ROLES
                    or (role == "re_planner" and self._phase == "plan_gate")
                    or (role == "fix" and self._phase == "review_gate")
                ):
                    # The answer goes to that agent's next turn like an answer
                    # given while the run waited. (The re-planner of Gate 1 and
                    # the change-request fixer of Gate 2 read the comments, but
                    # the old gate would count them as requests.)
                    self.answered[role] = [*earlier, *answers]
        # A person's pixi-stop or pixi-skip on the issue: the run waits for
        # the label to come off before any clean-up or step of the saved
        # phase, so the stopped run's branch and pull request stay while it is
        # on, and it holds no slot or queue place for the issue meanwhile
        # (its predecessor's included). Then pixi-working goes on, except at a
        # saved decision gate: the stop wait leaves it off and the gate puts it
        # back when its decision completes.
        await self._wait_for_a_stop_label()
        if self._phase not in DECISION_PHASES:
            await self._working_on()
        return self._phase, ""

    async def _drop_stopped_branch(self, branch: str) -> None:
        """The implementation branch of the stopped run: its pull request (if
        it got one) is closed and the branch deleted, the work starts again on
        this run's branch."""
        if not branch or branch == self._branch():
            return
        for repo in self._plan_repos(self.plan):
            # A failure is retried and then asked to a person like any other
            # GitHub call; a retry after a half-done drop finds what is left.
            def drop(repo: str = repo) -> dict[str, Any]:
                pull = self.github.find_open_pull(repo, branch)
                if pull:
                    self.github.close_pull(repo, int(pull["number"]))
                return {"deleted": self.github.delete_branch(repo, branch)}

            await self._step(f"github.branch.stopped.{repo}", drop)

    # --------------------------------------------------------------------- start

    async def start(self, *, resumed: bool = False) -> str:
        """Returns "" when the run proceeds, otherwise the skip reason.

        `resumed`: a mode switch started the run and no state it may take over
        was saved; the issue already left Triage, so there is no grace period
        or Triage check.
        """
        if not resumed:
            # The grace period; pixi-priority does not shorten it: it only
            # decides which waiting issue gets the next free slot.
            await self._sleep("grace.wait", self.cfg.grace_seconds)
        issue = await self.read_issue()
        if not resumed and issue.status_name != self.cfg.status_triage:
            return "not_in_triage"
        if (
            not resumed
            and self.triage_key
            and issue.triage_entered_at
            and issue.triage_entered_at != self.triage_key
        ):
            # The issue left Triage and came back during the grace period; the
            # run started for the newer Triage entry takes over.
            return "superseded"
        if not resumed and await self._stop_label(issue):
            # Not started yet: a person's pixi-skip (or pixi-stop) in Triage
            # keeps the issue away from the forge. A resumed run waits for the
            # label in `run()` before this start; one added after that wait
            # stops it at its first check.
            return "pixi_skip"
        # A slot first. A new issue without a free regular slot
        # stays untouched in Triage; a mode switch's start is a returning issue.
        reason = await self.acquire_slot(
            returning=resumed,
            still_wanted=self._still_resumable if resumed else self._still_in_triage,
        )
        if reason:
            return reason
        issue = self._require_issue()
        await self.remove_labels_present(STALE_LABELS)
        await self._step(
            "status.in_progress",
            lambda: self.tracker.set_status(issue, self.cfg.status_in_progress),
        )
        # The run has started: `pixi-working` is on from here on.
        self._started = True
        await self._working_on()
        run_id = str(getattr(self.ctx, "run_id", "") or self.tag)
        started = await self.comment(M.started(run_id))
        self.my_run = run_marker(started.body) or run_id
        await self.close_superseded_prs()
        return ""

    async def _still_in_triage(self) -> str:
        """Why a new issue waiting for a slot should stop waiting, or ""."""
        issue = await self.read_issue()
        if issue.status_name != self.cfg.status_triage:
            return "not_in_triage"
        if (
            self.triage_key
            and issue.triage_entered_at
            and issue.triage_entered_at != self.triage_key
        ):
            return "superseded"
        if await self._stop_label(issue):
            return "pixi_skip"
        return ""

    async def _still_resumable(self) -> str:
        """Why a resumed issue waiting for a slot should stop waiting, or "";
        a person's pixi-stop or pixi-skip makes it wait for the label to come
        off first."""
        issue = await self.read_issue()
        if self._finished(issue, started=False):
            return "finished"
        label = await self._stop_label(issue)
        if label:
            await self._stop_wait(label, issue)
        return ""

    def _delete_branch(self, repo: str, branch: str) -> dict[str, Any]:
        try:
            return {"deleted": self.github.delete_branch(repo, branch)}
        except (GitHubError, ValueError) as exc:
            return {"deleted": False, "error": str(exc)}

    async def close_superseded_prs(self) -> None:
        """Close pull requests that earlier runs on this issue left open (and
        delete their branches), and delete the branches they pushed that never
        had a pull request.

        They are found from the PR links in the workflow's comments and, for a
        run that stopped before posting its links, from the branches named in
        its change summaries. A branch whose pull request a person closed or
        merged stays. Only this issue's branches count, never this run's own.
        """
        comments = await self.list_comments()
        seen: list[tuple[str, int]] = []
        branches: list[tuple[str, str]] = []
        for comment in comments:
            if not comment.from_workflow:
                continue
            for repo, number in PR_URL_RE.findall(comment.body):
                if (repo, int(number)) not in seen:
                    seen.append((repo, int(number)))
            if not M.is_change_summary(comment.body):
                continue
            for repo, branch in PUSH_BLOCK_RE.findall(comment.body):
                if (repo, branch) not in branches:
                    branches.append((repo, branch))
        # The trailing hyphen keeps one issue's branches apart from a longer
        # key that starts with the same characters.
        prefix = f"{self.cfg.branch_prefix}{self.key.lower()}-"
        for repo, branch in branches:
            if not branch.startswith(prefix) or branch == self._branch():
                continue

            def find(repo: str = repo, branch: str = branch) -> dict[str, Any]:
                try:
                    return self.github.find_open_pull(repo, branch) or {}
                except (GitHubError, ValueError) as exc:
                    return {"error": str(exc)}

            found = await self._step(f"github.pr.supersede.find.{repo}.{branch}", find)
            if found.get("error"):
                continue
            number = int(found.get("number") or 0)
            if not number:
                # Pushed, but no pull request is open: a person may have closed
                # or merged one, and that branch must stay.

                def any_pull(repo: str = repo, branch: str = branch) -> dict[str, Any]:
                    try:
                        return {"exists": self.github.any_pull_exists(repo, branch)}
                    except (GitHubError, ValueError) as exc:
                        return {"error": str(exc)}

                ever = await self._step(
                    f"github.pr.supersede.any.{repo}.{branch}", any_pull
                )
                if ever.get("error") or ever.get("exists"):
                    continue
                # Never had a pull request: delete the branch.
                await self._step(
                    f"github.branch.supersede.delete.{repo}.{branch}",
                    lambda repo=repo, branch=branch: self._delete_branch(repo, branch),
                )
            elif (repo, number) not in seen:
                seen.append((repo, number))
        closed: list[str] = []
        for repo, number in seen:

            def to_close(repo: str = repo, number: int = number) -> dict[str, Any]:
                try:
                    info = self.github.pull(repo, number)
                except (GitHubError, ValueError) as exc:
                    return {"close": False, "error": str(exc)}
                head = str(info.get("head_ref") or "")
                if (
                    info.get("state") != "open"
                    or not head.startswith(prefix)
                    or head == self._branch()
                ):
                    return {"close": False}
                return {"close": True, "head": head, "url": str(info.get("url") or "")}

            found = await self._step(f"github.pr.supersede.{repo}.{number}", to_close)
            if not found.get("close"):
                continue
            # Each call is its own step: a retry after GitHub closed the pull
            # request (and then the call failed) must not read it as closed by
            # someone else and keep its branch. Closing a closed pull request
            # and deleting a deleted branch are both harmless.
            head = str(found["head"])
            await self._step(
                f"github.pr.supersede.close.{repo}.{number}",
                lambda repo=repo, number=number: self.github.close_pull(repo, number),
            )
            await self._step(
                f"github.branch.supersede.delete.{repo}.{head}",
                lambda repo=repo, head=head: self.github.delete_branch(repo, head),
            )
            closed.append(str(found.get("url") or f"{repo}#{number}"))
        if closed:
            await self.comment(M.superseded_prs(closed))

    # ---------------------------------------------------------------------- plan

    @staticmethod
    def _plan_repos(plan: Mapping[str, Any]) -> list[str]:
        return [str(entry["repo"]) for entry in plan.get("repositories") or []]

    async def _check_repos(self, repos: Sequence[str]) -> list[tuple[str, str]]:
        unreachable = []
        for repo in repos:

            def probe(repo: str = repo) -> dict[str, Any]:
                try:
                    return {"ok": True, **self.github.repo(repo)}
                except (GitHubError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}

            info = await self._step(f"github.repo.{repo}", probe)
            if info.get("ok"):
                self.repo_info[repo] = info
            else:
                unreachable.append((repo, info["error"]))
        return unreachable

    async def _make_plan(
        self,
        previous: Mapping[str, Any] | None = None,
        *,
        objections: Sequence[Mapping[str, Any]] = (),
        requests: Sequence[str] = (),
        answers: Sequence[str] = (),
    ) -> dict[str, Any]:
        """A planner turn, or a re-planner turn when there is a previous plan.

        Questions and unreachable repositories go to people; the same role
        then runs again, in a new sandbox, with their answers (`answers`: the
        ones a resumed run already has).
        """
        role = "planner" if previous is None else "re_planner"
        answers = list(answers)
        ids = [f"O{n}" for n in range(1, len(objections) + 1)] + [
            f"H{n}" for n in range(1, len(requests) + 1)
        ]
        while True:
            await self.guard()
            comments = await self.list_comments()
            if previous is None:
                plan = await self.agent(
                    "planner",
                    "plan",
                    self._prompt(
                        lambda discussion, answers=answers: planner_prompt(
                            self._require_issue(), discussion, answers=answers
                        ),
                        comments,
                    ),
                    Plan,
                )
            else:
                plan = await self.agent(
                    "re_planner",
                    "replan",
                    self._prompt(
                        lambda discussion, answers=answers: re_planner_prompt(
                            self._require_issue(),
                            discussion,
                            previous,
                            ids=ids,
                            objections=objections,
                            requests=requests,
                            answers=answers,
                        ),
                        comments,
                    ),
                    RePlan,
                    replan_ids=ids,
                    check=all_checks(
                        responses_check("request", ids), human_requests_followed(ids)
                    ),
                )
            if plan["status"] != "plan":
                answers = answers + await self.ask_input(
                    plan["questions"], role=role, earlier=answers
                )
                continue
            unreachable = await self._check_repos(self._plan_repos(plan))
            if unreachable:
                answers = answers + await self.ask_input(
                    M.unreachable_repos(unreachable), role=role, earlier=answers
                )
                continue
            return plan

    async def _plan_gate_limit_posted(self) -> bool:
        bodies = [c.body for c in await self.list_comments() if c.from_workflow]
        last_start = max(
            (i for i, b in enumerate(bodies) if M.is_started(b)), default=-1
        )
        return any(M.is_plan_gate_limit(b) for b in bodies[last_start + 1 :])

    async def _close_plan_gate_limit(self, gates: int, *, posted: bool = False) -> None:
        await self.add_label(labels.NEEDS_HUMAN)
        if not posted:
            await self.comment(M.plan_gate_limit(gates))
        await self.clear_state()
        await self._working_off(best_effort=True)
        raise StopRun("plan_gate_limit")

    async def plan_phase(
        self, resume: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """`resume`: the saved Gate 1 (plan, check, the posted gate) to wait at."""
        pending = dict(resume) if resume else None
        if not pending:
            await self._ensure_slot()
        plan = dict(pending["plan"]) if pending else await self._make_plan()
        check_round = 0
        gate_count = int(pending.get("gate_count", 1)) if pending else 0
        if pending and gate_count >= self.cfg.plan_max_gates:
            if await self._plan_gate_limit_posted():
                await self._close_plan_gate_limit(gate_count, posted=True)
        while True:
            resume_gate: Mapping[str, Any] | None = None
            if pending:
                check = dict(pending["check"])
                resume_gate = pending.get("decision_gate")
                pending = None
            else:
                check_round += 1
                await self.guard()
                comments = await self.list_comments()
                check = await self.agent(
                    "plan_check",
                    "plancheck",
                    self._prompt(
                        lambda discussion, plan=plan: plan_check_prompt(
                            self._require_issue(),
                            discussion,
                            _without_responses(plan),
                        ),
                        comments,
                    ),
                    PlanCheck,
                )
                if (
                    check["verdict"] == "fail"
                    and check_round < self.cfg.plan_max_rounds
                ):
                    plan = await self._make_plan(
                        _without_responses(plan),
                        objections=check["objections"],
                    )
                    continue
                gate_count += 1
                await self.save_state(
                    "plan_gate", {"plan": plan, "check": check, "gate_count": gate_count}
                )

            check_failed = check["verdict"] == "fail"
            gate_labels = [labels.PLAN_CHECK_FAILED] if check_failed else []
            outcome, anchor = await self.labelled_gate(
                "plan",
                [*gate_labels, labels.PLAN_READY],
                lambda t, plan=plan, check=check, check_failed=check_failed: M.plan(
                    plan,
                    check,
                    check_failed=check_failed,
                    token=t,
                    rounds=self.cfg.plan_max_rounds,
                    responses=plan.get("responses") or [],
                ),
                resume=resume_gate,
            )
            await self.remove_label(labels.PLAN_READY)
            if check_failed:
                await self.remove_label(labels.PLAN_CHECK_FAILED)
            # A resumed run: the re-planner asked a question while the saved
            # Gate 1 was still the old one. The answers are not change requests.
            answered = self.answered.pop("re_planner", [])
            if outcome == "approved":
                self.plan = _without_responses(plan)
                # A plan approved over a failed check has no accepting round.
                self.reviewer_notes["plan_check"] = (
                    list(check["objections"]) if not check_failed else []
                )
                return self.plan
            if gate_count >= self.cfg.plan_max_gates:
                await self._close_plan_gate_limit(gate_count)
            requests = await self.change_requests(
                anchor, labels.PLAN_CHANGES, answered=answered
            )
            plan = await self._make_plan(
                _without_responses(plan), requests=requests, answers=answered
            )
            check_round = 0

    # ----------------------------------------------------------------- implement

    def _branch(self) -> str:
        # One branch per run: a superseded run's agent may still push to its own.
        return f"{self.cfg.branch_prefix}{self.key.lower()}-{self.tag[:8]}"

    def _active(self) -> list[dict[str, Any]]:
        return [pr for pr in self.prs if not pr.get("merged")]

    async def implement_phase(
        self, *, branch: str | None = None, kept: bool = False
    ) -> list[dict[str, Any]]:
        await self._ensure_slot()
        issue = self._require_issue()
        comments = await self.list_comments()
        scope = [
            {
                "repo": repo,
                "base": str(
                    self.repo_info.get(repo, {}).get("default_branch") or "main"
                ),
                "branch": branch or self._branch(),
            }
            for repo in self._plan_repos(self.plan)
        ]
        measured_from = (
            {
                str(row["repo"]): await self._head(str(row["repo"]), str(row["base"]))
                for row in scope
            }
            if kept
            else None
        )
        ui = dict(self.plan.get("ui") or {})
        before_video = existing_video(issue) if ui.get("touches_ui") else ""
        # Every round's answer, also of an implementation that changed nothing
        # and was asked again after a person's help.
        rounds: list[dict[str, Any]] = []
        while True:
            data, pushes = await self.change_turn(
                "implement",
                "impl",
                lambda answers, discussion: implement_prompt(
                    self._require_issue(),
                    discussion,
                    self.plan,
                    scope,
                    answers=answers,
                    before_video=before_video,
                ),
                Implementation,
                scope,
                M.implement_title(),
                check=ui_check(ui, before_video) if ui.get("touches_ui") else None,
                rounds=rounds,
                comments=comments,
                measured_from=measured_from,
            )
            self.implementer_checks.update(
                (str(repo["repo"]), repo["checks"])
                for result in rounds
                for repo in result["repositories"]
            )
            # Every round's deviations, each once (a round that asked a
            # question, or pushed nothing, may already have deviated).
            self.reviewer_notes["deviations"] = list(
                dict.fromkeys(str(d) for r in rounds for d in r.get("deviations") or [])
            )
            bases = {str(r["repo"]): str(r["base"]) for r in scope}
            self.prs = [
                {
                    "repo": p["repo"],
                    "base": bases[p["repo"]],
                    "branch": p["branch"],
                    "number": 0,
                    "url": "",
                    "head_sha": p["head_sha"],
                    "merged": False,
                    "no_ci": False,
                    "changed_lines": 0,
                    "reran_sha": "",
                    "reran": [],
                }
                for p in pushes
                if p["moved"]
            ]
            if self.prs:
                if ui.get("touches_ui") and data.get("ui_verification"):
                    self.ui_state = {
                        "kind": ui.get("kind"),
                        "before_video": before_video,
                        "verification": data["ui_verification"],
                    }
                    await self.comment(
                        M.ui_recordings(
                            str(ui.get("kind")), before_video, data["ui_verification"]
                        )
                    )
                return self.prs
            await self.needs_human(
                M.agent_blocked_title("impl"),
                M.no_changes_anywhere(data["repositories"]),
            )
            # The person's answer (and an edited issue) for the next try.
            comments = await self._read_comments("help.discussion")

    def _missing_ui(self) -> list[str]:
        return M.missing_ui(self.ui_state.get("verification"))

    def _notes_for_reviewer(self, *, later: bool = True) -> list[str]:
        return M.reviewer_notes(
            self.reviewer_notes["plan_check"],
            self.reviewer_notes["deviations"],
            self.reviewer_notes["later"] if later else [],
        )

    async def open_prs(self) -> None:
        await self.guard()
        issue = self._require_issue()
        summary = str(self.plan.get("summary") or "")
        notes = M.pr_notes(self._notes_for_reviewer(later=False))
        for pr in self.prs:
            body = "\n\n".join(
                p
                for p in [
                    summary,
                    notes,
                    f"Tracker issue: {issue.url}" if issue.url else "",
                    f"Refs {issue.key}",
                    (
                        "Opened by Pixi (mi-issue-forge). Discussion and approvals happen on the "
                        "tracker issue, not on this pull request."
                    ),
                ]
                if p
            )

            def create(pr: dict[str, Any] = pr, body: str = body) -> dict[str, Any]:
                return self.github.create_pull(
                    str(pr["repo"]),
                    head=str(pr["branch"]),
                    base=str(pr["base"]),
                    title=f"{issue.key}: {issue.title}",
                    body=body,
                )

            created = await self._step(f"github.pr.create.{pr['repo']}", create)
            pr["number"] = int(created.get("number") or 0)
            pr["url"] = str(created.get("url") or "")
            pr["head_sha"] = str(created.get("head_sha") or pr["head_sha"])
            pr["changed_lines"] = int(created.get("changed_lines") or 0)
        await self.comment(M.prs_opened(self.prs))

    # ------------------------------------------------------------------------ CI

    async def _refresh_pr(
        self, pr: dict[str, Any], *, adopt_head: bool = True
    ) -> dict[str, Any]:
        """Reads the PR from GitHub. `adopt_head=False` only notes a merge by
        hand: the head the workflow works on stays, so a push made since then
        is still a change for the merge phase (which runs the loop again)."""
        info = await self._step(
            f"github.pr.read.{pr['repo']}",
            lambda pr=pr: self.github.pull(str(pr["repo"]), int(pr["number"])),
        )
        if adopt_head:
            pr["head_sha"] = str(info.get("head_sha") or pr["head_sha"])
            pr["changed_lines"] = int(
                info.get("changed_lines") or pr.get("changed_lines") or 0
            )
        if info.get("merged") and not pr.get("merged"):
            # Merged, but not by this workflow (it marks its own merges).
            pr["merged"] = True
            pr["merged_by"] = "outside"
            pr["merged_by_login"] = str(info.get("merged_by") or "")
            await self.comment(M.outside_merge(pr))
        return info

    async def _open_prs(self, *, adopt_head: bool = True) -> list[dict[str, Any]]:
        """The open pull requests after reading each from GitHub: one merged by
        hand in the meantime drops out here (and gets its comment)."""
        for pr in self._active():
            await self._refresh_pr(pr, adopt_head=adopt_head)
        return self._active()

    async def _read_ci(self, repo: str, sha: str) -> tuple[CiResult, float]:
        data = await self._step(
            f"ci.read.{repo}",
            lambda: {
                **evaluate_ci(
                    self.github.check_runs(repo, sha), self.github.statuses(repo, sha)
                ).to_dict(),
                "now": self.now_fn(),
            },
        )
        return CiResult.from_dict(data), float(data.get("now") or 0)

    async def wait_ci(self, pr: Mapping[str, Any]) -> CiResult | None:
        """Observe the head and its CI after subscribing to their bell."""
        repo, sha = str(pr["repo"]), str(pr["head_sha"])
        first_seen = await self._now(f"ci.{repo}")
        while True:
            bell = await self._subscribe(
                "ci", [issue_topic(self.issue_id), ci_topic(repo, sha)]
            )
            await self.guard()
            head = await self._step(
                f"github.pr.head.{repo}",
                lambda: self.github.pull(repo, int(pr["number"])),
            )
            if head.get("head_sha") != sha:
                return None
            result, now = await self._read_ci(repo, sha)
            old_runs = pr.get("reran_runs") or []
            old_attempt = (
                pr.get("reran_sha") == sha
                and bool(old_runs)
                and all(identity in old_runs for identity in result.runs)
            )
            if not old_attempt and result.state in ("success", "failure"):
                return result
            if not old_attempt and result.state == "none":
                if now - first_seen >= self.cfg.no_ci_grace_seconds:
                    return result
                timeout = self.cfg.ci_poll_seconds
            else:
                timeout = self.cfg.ci_fallback_poll_seconds
            await self._wait(f"ci.wait.{repo}", BELL_EVENT_TYPE, bell, timeout)

    def _ci_rows(
        self, results: Mapping[str, CiResult], prs: Sequence[Mapping[str, Any]]
    ) -> list[dict[str, Any]]:
        return [
            {
                "repo": pr["repo"],
                "number": pr["number"],
                "head_sha": pr["head_sha"],
                "state": results[str(pr["repo"])].state,
                "checks": list(results[str(pr["repo"])].checks),
                "reran": pr["reran"] if pr.get("reran_sha") == pr["head_sha"] else [],
            }
            for pr in prs
        ]

    async def ci_phase(self) -> None:
        """Wait for CI on every open PR; one CI-fix turn covers every red one.

        When the CI fixer finds no fault in the change (flaky test or
        infrastructure) and pushed nothing, the failed jobs are re-run once
        per head; a second time a person is asked.
        """
        attempts = 0
        while True:
            await self.guard()
            prs = await self._open_prs()
            if not prs:
                return
            results: dict[str, CiResult] = {}
            head_moved = False
            for pr in prs:
                result = await self.wait_ci(pr)
                if result is None:
                    head_moved = True
                    break
                results[str(pr["repo"])] = result
            if head_moved:
                continue
            red = [pr for pr in prs if results[str(pr["repo"])].state == "failure"]
            if red:
                # Before a fix turn: a PR merged by hand while CI ran is left out.
                await self._open_prs(adopt_head=False)
                prs = [pr for pr in prs if not pr.get("merged")]
                if not prs:
                    return
                red = [pr for pr in red if not pr.get("merged")]
            if not red:
                for pr in prs:
                    pr["no_ci"] = results[str(pr["repo"])].state == "none"
                await self.comment(M.ci_results(self._ci_rows(results, prs)))
                return
            if attempts >= self.cfg.ci_fix_max_attempts:
                await self.needs_human(
                    M.ci_stuck_title(attempts),
                    [
                        f"{pr['repo']}#{pr['number']}: "
                        + ", ".join(results[str(pr["repo"])].failing)
                        for pr in red
                    ],
                )
                attempts = 0
                continue
            attempts += 1
            items = []
            for pr in red:
                runs = await self._step(
                    f"github.runs.failed.{pr['repo']}",
                    lambda pr=pr: self.github.failed_runs(
                        str(pr["repo"]), str(pr["head_sha"])
                    ),
                )
                items.append(
                    {
                        **pr,
                        "failing": list(results[str(pr["repo"])].failing),
                        "run_urls": [str(r["url"]) for r in runs if r.get("url")],
                    }
                )
            attempt = attempts
            data, pushes = await self.change_turn(
                "ci_fix",
                "cifix",
                lambda answers, _, items=items, attempt=attempt: ci_fix_prompt(
                    self._require_issue(),
                    self.plan,
                    items,
                    attempt=attempt,
                    max_attempts=self.cfg.ci_fix_max_attempts,
                    answers=answers,
                    help_comments=self.help_comments,
                ),
                CiFix,
                items,
                M.ci_fix_title(attempt, self.cfg.ci_fix_max_attempts),
                with_help=True,
                return_blocked=True,
                details=_diagnoses,
            )
            if any(p["moved"] for p in pushes):
                continue
            flaky = all(
                r["diagnosis"]["failure_type"] == "flaky_or_infra"
                for r in data["repositories"]
            )
            fresh = [pr for pr in red if pr.get("reran_sha") != pr["head_sha"]]
            if flaky and len(fresh) == len(red):
                await self.guard()
                bell = await self._subscribe(
                    "ci",
                    [issue_topic(self.issue_id)]
                    + [ci_topic(str(pr["repo"]), str(pr["head_sha"])) for pr in red],
                )
                jobs: list[str] = []
                for pr in red:
                    names = await self._step(
                        f"github.runs.rerun.{pr['repo']}",
                        lambda pr=pr: self.github.rerun_failed_jobs(
                            str(pr["repo"]), str(pr["head_sha"])
                        ),
                    )
                    pr["reran_sha"] = pr["head_sha"]
                    pr["reran"] = list(names)
                    pr["reran_runs"] = (
                        list(results[str(pr["repo"])].runs) if names else []
                    )
                    jobs += [f"{pr['repo']}: {n}" for n in names]
                await self.comment(M.rerun_note(jobs))
                await self.save_state()
                await self._wait(
                    "ci.rerun", BELL_EVENT_TYPE, bell, self.cfg.ci_fallback_poll_seconds
                )
                attempts -= 1
                continue
            await self.needs_human(
                M.agent_blocked_title("cifix"),
                list(data.get("questions") or [])
                + [
                    f"{pr['repo']}#{pr['number']}: "
                    + ", ".join(results[str(pr["repo"])].failing)
                    for pr in red
                ]
                + _diagnoses(data),
            )

    # -------------------------------------------------------------------- review

    def _pr_rows(self, prs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return [dict(pr) for pr in prs]

    async def review_phase(self) -> None:
        """One review turn (code review --fix, then security review); security
        findings go to a security fixer, then the review runs again.

        The review runs again as well when commits that are not the reviewer's
        own arrived during its turn, and when the head moved after the turn
        (a CI fix). At the end each open PR's `reviewed_sha` is the head the
        review accepted; only that head is merged."""
        rounds = 0
        while True:
            await self.guard()
            prs = await self._open_prs()
            if not prs:
                return
            accepted = {str(pr["repo"]): str(pr["head_sha"]) for pr in prs}
            scope = self._pr_rows(prs)
            in_scope = {str(pr["repo"]) for pr in prs}
            earlier = [f for f in self.skipped_findings if f["repo"] in in_scope]
            earlier_ids = [f"K{n}" for n in range(1, len(earlier) + 1)]
            answers: list[dict[str, Any]] = []
            ci_results = {
                str(pr["repo"]): (
                    await self._read_ci(str(pr["repo"]), str(pr["head_sha"]))
                )[0].checks
                for pr in scope
            }
            data, pushes = await self.change_turn(
                "review",
                "review",
                lambda _answers, _, scope=scope, earlier=earlier, ci_results=ci_results: review_prompt(
                    self._require_issue(),
                    scope,
                    self.implementer_checks,
                    ci_results,
                    earlier,
                    self.help_comments,
                ),
                # Without earlier findings the field is not asked for: it is
                # dropped before checking instead of costing a repair round.
                Review if earlier_ids else ReviewWithoutEarlier,
                scope,
                "Review",
                with_help=True,
                check=(
                    responses_check("finding", earlier_ids, key="earlier_skipped")
                    if earlier_ids
                    else None
                ),
                summarize=lambda data, pushes: M.review_summary(
                    data["repositories"], pushes
                ),
                rounds=answers,
            )
            # Every round counts: a round that ended blocked may have pushed and
            # skipped findings the last round does not repeat.
            self._record_review(answers, dict(zip(earlier_ids, earlier, strict=True)))
            # Only the run knows the findings: saved before the CI wait that
            # follows a push, so a stop there does not lose them.
            await self.save_state()
            claims = _review_claims(answers)
            foreign = []
            for push in pushes:
                if not push["moved"]:
                    continue
                if self._own_push(push, claims[str(push["repo"])]):
                    accepted[str(push["repo"])] = str(push["head_sha"])
                else:
                    foreign.append(push)
            if foreign:
                # A PR merged by hand meanwhile gets its own comment and no new
                # review: say "runs again" only for the ones still open.
                open_repos = {
                    str(pr["repo"]) for pr in await self._open_prs(adopt_head=False)
                }
                foreign = [p for p in foreign if str(p["repo"]) in open_repos]
            for push in foreign:
                pr = next(p for p in self.prs if p["repo"] == push["repo"])
                await self.comment(M.foreign_push(pr))
            if any(p["moved"] for p in pushes):
                await self.ci_phase()
            if foreign:
                continue
            findings = [
                {"repo": r["repo"], **f}
                for r in data["repositories"]
                for f in r["security_review"]["findings"]
                if f["confidence"] >= MIN_SECURITY_CONFIDENCE
            ]
            if findings:
                # Before the fix turn: a PR merged by hand during the review is
                # left out.
                open_prs = await self._open_prs(adopt_head=False)
                open_repos = {str(pr["repo"]) for pr in open_prs}
                findings = [f for f in findings if f["repo"] in open_repos]
            if not findings:
                if self._accept_review(accepted):
                    return
                continue
            if rounds >= self.cfg.security_fix_max_rounds:
                await self.needs_human(
                    M.security_stuck_title(rounds),
                    [
                        "\n".join(
                            [
                                f"{f['repo']}:{f['file']}"
                                + (f":{f['line']}" if f["line"] is not None else "")
                                + f" [{f['severity']}] {f['description']}",
                                M._value_line(
                                    "Exploit scenario:", f["exploit_scenario"]
                                ),
                                M._value_line("Recommendation:", f["recommendation"]),
                            ]
                        )
                        for f in findings
                    ],
                )
                rounds = 0
                continue
            rounds += 1
            repos = list(dict.fromkeys(f["repo"] for f in findings))
            fix_scope = self._pr_rows(
                [pr for pr in self._active() if pr["repo"] in repos]
            )
            comments = await self.list_comments()
            ids = [f"S{n}" for n in range(1, len(findings) + 1)]
            _, fix_pushes = await self.change_turn(
                "security_fix",
                "secfix",
                lambda answers, discussion, fix_scope=fix_scope, findings=findings: (
                    security_fix_prompt(
                        self._require_issue(),
                        discussion,
                        self.plan,
                        fix_scope,
                        findings,
                        answers=answers,
                    )
                ),
                SecurityFix,
                fix_scope,
                M.security_fix_title(rounds, self.cfg.security_fix_max_rounds),
                check=responses_check("finding", ids),
                comments=comments,
            )
            if any(p["moved"] for p in fix_pushes):
                await self.ci_phase()

    def _own_push(self, push: Mapping[str, Any], claim: Mapping[str, Any]) -> bool:
        """The reviewer's own push: it reported one, GitHub's head is the head
        it reported, and the agents' committer made every new commit."""
        committer = self.cfg.agent_committer_email
        return (
            claim["status"] == "pushed"
            and push["head_sha"] == claim["head_sha"]
            and all(
                str(c.get("committer_email") or "").lower() == committer
                for c in push["commits"]
            )
        )

    def _accept_review(self, accepted: Mapping[str, str]) -> bool:
        """False when an open PR's head is no longer the one the review
        accepted (a CI fix after the review's push): review again."""
        prs = self._active()
        if any(str(pr["head_sha"]) != accepted[str(pr["repo"])] for pr in prs):
            return False
        for pr in prs:
            pr["reviewed_sha"] = accepted[str(pr["repo"])]
        return True

    def _record_review(
        self,
        answers: Sequence[Mapping[str, Any]],
        earlier: Mapping[str, Mapping[str, Any]],
    ) -> None:
        findings: list[dict[str, Any]] = []
        for data in answers:
            for r in data["repositories"]:
                for f in r["code_review"]["findings"]:
                    finding = {"repo": r["repo"], **f}
                    if finding not in findings:
                        findings.append(finding)
        self.code_findings = findings
        # Skipped correctness findings count for the whole run, from any review
        # round: a later round that does not report one again has not judged it
        # fixed. Only a later round that was asked about it (K1, K2, ...) and
        # answered `fixed` closes it.
        fixed_ids = {
            str(a["finding"])
            for data in answers
            for a in data.get("earlier_skipped") or []
            if a["status"] == "fixed"
        }
        # A round that ended blocked is not checked: ignore ids it made up.
        fixed = [earlier[i] for i in fixed_ids if i in earlier]
        self.skipped_findings = [f for f in self.skipped_findings if f not in fixed]
        for f in self.code_findings:
            if f["outcome"] != "skipped" or f["category"] in CLEANUP_CATEGORIES:
                continue
            item = {
                k: f[k]
                for k in (
                    "repo",
                    "file",
                    "line",
                    "summary",
                    "failure_scenario",
                    "skip_reason",
                )
            }
            if item not in self.skipped_findings:
                self.skipped_findings.append(item)

    def _skipped_lines(self) -> list[str]:
        return list(
            dict.fromkeys(
                f"{f['repo']}:{f['file']} {f['summary']} ({f['skip_reason']})"
                for f in self.skipped_findings
            )
        )

    # ---------------------------------------------------------------------- risk

    def _notes(self) -> list[str]:
        notes = [
            f"CI on {pr['repo']} passed only after re-running: {', '.join(pr['reran'])}"
            for pr in self._active()
            if pr.get("reran_sha") and pr.get("reran_sha") == pr.get("head_sha")
        ]
        if self.conflict_resolved:
            notes.append("an agent resolved merge conflicts in this run")
        return notes

    async def risk_phase(self) -> RiskDecision:
        issue = self._require_issue()
        files: list[dict[str, Any]] = []
        prs = self._active()
        for pr in prs:
            rows = await self._step(
                f"github.pr.files.{pr['repo']}",
                lambda pr=pr: self.github.pull_files(
                    str(pr["repo"]), int(pr["number"])
                ),
            )
            files.extend({**row, "repo": pr["repo"]} for row in rows)
        hard = hard_rule_reasons(
            files,
            patterns=self.cfg.high_risk_patterns,
            max_changed_lines=self.cfg.max_changed_lines,
            max_changed_files=self.cfg.max_changed_files,
        )
        await self.guard()
        assessment: dict[str, Any] | None
        validation_errors: tuple[str, ...] = ()
        while True:
            # Read again after each help request: its answer is for this turn.
            prompt = risk_prompt(
                issue,
                self.plan,
                prs,
                files,
                self.code_findings,
                self._notes(),
                await self._read_help_comments(),
            )
            outcome = await self._agent_once("risk", "risk", prompt, Risk, None)
            if not isinstance(outcome, TurnFailure):
                assessment = outcome
                break
            if outcome.invalid:
                # No usable answer even after the repair turn: decide() makes
                # that high, and a person reviews at Gate 2.
                assessment = None
                validation_errors = outcome.details
                break
            await self.needs_human(outcome.title, outcome.details)
        issue = await self.guard()
        decision = decide(
            hard_reasons=hard,
            classifier=assessment,
            validation_errors=validation_errors,
            changed_files=[(str(f["repo"]), str(f["filename"])) for f in files],
            previous_level=self.max_level,
            skipped_correctness=self._skipped_lines(),
            conflict_resolved=self.conflict_resolved,
            human_review_requested=issue.has(labels.HUMAN_REVIEW),
            auto_merge_enabled=self.cfg.auto_merge_enabled,
            missing_ui=self._missing_ui(),
        )
        self.max_level = decision.level
        target = labels.RISK_LABELS[decision.level]
        await self.remove_labels_present(
            [lab for lab in labels.RISK_LABELS.values() if lab != target]
        )
        if not issue.has(target):
            await self.add_label(target)
        await self.comment(
            M.risk(decision.level, decision.route, decision.shadow, decision.reasons)
        )
        return decision

    # -------------------------------------------------------------- human review

    async def review_gate(
        self,
        decision: RiskDecision,
        resume: Mapping[str, Any] | None = None,
        *,
        answered: Sequence[str] = (),
    ) -> str:
        """Gate 2. Returns "approved"; "changes" when the change-request fixer
        pushed (the whole loop runs again); "answered" when it pushed
        nothing, only answered: the code, CI, review and risk still hold, so
        the caller opens a new gate right away; or "merged" when changes were
        asked for but every pull request had been merged by hand."""
        if not resume:
            await self.save_state("review_gate", {"decision": asdict(decision)})
        outcome, anchor = await self.labelled_gate(
            "review",
            [labels.REVIEW_READY],
            lambda t: M.review_gate(
                self._active(),
                t,
                merged=[p for p in self.prs if p.get("merged")],
                notes=self._notes_for_reviewer(),
                missing_ui=self._missing_ui(),
            ),
            resume=resume,
        )
        await self.remove_label(labels.REVIEW_READY)
        if outcome == "approved":
            self.approved_by = self._last_actor
            return "approved"
        open_prs = await self._open_prs(adopt_head=False)
        if not open_prs:
            await self.comment(M.changes_not_made())
            await self.remove_label(labels.REVIEW_CHANGES)
            return "merged"
        # `answered`: a resumed run whose change-request fixer asked a question
        # while the saved Gate 2 was still the old one. The answers are not
        # change requests; the fixer's next turn gets them as answers.
        requests = await self.change_requests(
            anchor, labels.REVIEW_CHANGES, answered=answered
        )
        self.answered["fix"] = list(answered)
        comments = await self.list_comments()
        scope = self._pr_rows(open_prs)
        ids = [f"R{n}" for n in range(1, len(requests) + 1)]
        _, pushes = await self.change_turn(
            "fix",
            "changes",
            lambda answers, discussion: change_request_prompt(
                self._require_issue(),
                discussion,
                self.plan,
                scope,
                requests,
                answers=answers,
            ),
            ChangeRequestFix,
            scope,
            M.change_fix_title(),
            check=responses_check("request", ids),
            comments=comments,
        )
        await self.remove_label(labels.REVIEW_CHANGES)
        return "changes" if any(p["moved"] for p in pushes) else "answered"

    # --------------------------------------------------------------------- merge

    async def _resolve_conflicts(self, pr: dict[str, Any]) -> bool:
        """One conflict turn for every PR that conflicts now; True when it pushed."""
        dirty = []
        for other in self._active():
            if other is pr:
                dirty.append(other)
                continue
            info = await self._refresh_pr(other)
            if str(info.get("mergeable_state") or "") == "dirty":
                dirty.append(other)
        scope = self._pr_rows(dirty)
        # A run stopped while the agent works cannot know from its own memory
        # whether the agent pushed: the saved marker lets the resumed run read
        # that from the pull request heads.
        self._phase_data["conflict_turn"] = True
        await self.save_state()
        _, pushes = await self.change_turn(
            "conflict",
            "conflict",
            lambda answers, _: conflict_prompt(
                self._require_issue(),
                self.plan,
                scope,
                answers=answers,
                help_comments=self.help_comments,
            ),
            ConflictFix,
            scope,
            M.conflict_fix_title(),
            with_help=True,
            details=_resolutions,
        )
        self._phase_data.pop("conflict_turn", None)
        pushed = any(p["moved"] for p in pushes)
        if pushed:
            self.conflict_resolved = True
        await self.save_state()
        return pushed

    async def merge_phase(self, *, auto: bool) -> str:
        """Returns "merged", "changed" when a branch moved and the loop must re-run
        (a new head on GitHub, an updated branch, a pushed conflict fix, or a
        merge GitHub refused with 409), or "review" when an auto merge must go
        to a person after all: someone added pixi-human-review after the risk
        decision."""
        issue = self._require_issue()
        for pr in self.prs:
            if pr.get("merged"):
                continue
            approved_sha = str(pr["reviewed_sha"])
            polls = 0
            refused = False
            retry_ready = False
            last_message = str(pr.get("merge_last_message") or "")
            conflicts = 0
            while True:
                current = await self.guard()
                if auto and current.has(labels.HUMAN_REVIEW):
                    return "review"
                info = await self._refresh_pr(pr)
                if info.get("merged"):
                    break
                if str(info.get("head_sha") or "") != approved_sha:
                    return "changed"
                state = str(info.get("mergeable_state") or "unknown")
                if state == "behind":
                    refused, polls, retry_ready = False, 0, False
                    # No conflict: GitHub's "Update branch" (a merge commit), no
                    # sandbox needed.
                    updated = await self._step(
                        f"github.pr.update.{pr['repo']}",
                        lambda pr=pr: self.github.update_branch(
                            str(pr["repo"]), int(pr["number"]), str(pr["head_sha"])
                        ),
                    )
                    if updated:
                        return "changed"
                    state = "dirty"
                if state == "dirty":
                    refused, polls, retry_ready = False, 0, False
                    if conflicts >= self.cfg.conflict_max_attempts:
                        await self.needs_human(
                            M.conflict_stuck_title(
                                str(pr["repo"]), int(pr["number"]), conflicts
                            ),
                            [],
                        )
                        conflicts = 0
                        continue
                    conflicts += 1
                    if await self._resolve_conflicts(pr):
                        return "changed"
                    continue
                # Re-check CI on exactly the sha that will be merged.
                ci, _ = await self._read_ci(str(pr["repo"]), approved_sha)
                ci_ok = ci.state == "success" or (
                    pr.get("no_ci") and ci.state == "none"
                )
                if not ci_ok:
                    refused, polls, retry_ready = False, 0, False
                    await self.ci_phase()
                    if str(pr["head_sha"]) != approved_sha:
                        return "changed"
                    continue
                unknown = info.get("mergeable") is None or state == "unknown"
                blocked = (
                    state in ("blocked", "draft")
                    or info.get("draft")
                    or info.get("mergeable") is False
                )
                if blocked or (
                    refused
                    and (
                        not unknown
                        or (not retry_ready and polls >= self.cfg.mergeable_max_polls)
                    )
                ):
                    details = ([last_message] if last_message else []) + [
                        M.merge_state_line(info.get("mergeable"), state)
                    ]
                    await self.needs_human(
                        M.merge_stuck_title(str(pr["repo"]), int(pr["number"]), state),
                        details,
                    )
                    refused, polls, retry_ready = False, 0, False
                    continue
                if refused and unknown and not retry_ready:
                    polls += 1
                    await self._sleep(
                        f"merge.retry.{pr['repo']}", self.cfg.mergeable_poll_seconds
                    )
                    retry_ready = True
                    continue
                retry_ready = False
                # A run resumed after a stop here knows a merge it finds was its own.
                label = f"github.pr.merge.{pr['repo']}"
                while True:
                    self._phase_data["merging_pr"] = [pr["repo"], pr["number"]]
                    await self.save_state()
                    attempt = await self._attempt(
                        self._name(label),
                        lambda pr=pr, approved_sha=approved_sha: self.github.merge_pull(
                            str(pr["repo"]),
                            int(pr["number"]),
                            sha=approved_sha,
                            method=self.cfg.merge_method,
                            title=f"Merge {issue.key}: {issue.title} (#{pr['number']})",
                            message=f"Refs {issue.key}\n\n{issue.url}".strip(),
                        ),
                    )
                    # GitHub answered, or the request failed: a later merge of
                    # this PR is no longer the workflow's own.
                    self._phase_data.pop("merging_pr", None)
                    if attempt.get("ok"):
                        break
                    await self._on_failure(label, str(attempt.get("error") or ""))
                result = attempt["value"]
                merged = bool(result.get("merged"))
                if merged:
                    pr["merged"] = True
                    pr["merged_by"] = "auto" if auto else "human"
                    pr["merge_sha"] = str(result.get("sha") or "")
                await self.save_state()
                if merged:
                    await self._step(
                        f"github.branch.delete.{pr['repo']}",
                        lambda pr=pr: self.github.delete_branch(
                            str(pr["repo"]), str(pr["branch"])
                        ),
                    )
                    break
                if result.get("status") == 409:
                    return "changed"
                last_message = str(result.get("message") or "")
                pr["merge_last_message"] = last_message
                await self.save_state()
                if result.get("status") == 405:
                    refused = True
                    continue
                await self.needs_human(
                    M.merge_stuck_title(str(pr["repo"]), int(pr["number"]), state),
                    ([last_message] if last_message else [])
                    + [M.merge_state_line(info.get("mergeable"), state)],
                )
                refused, polls, retry_ready = False, 0, False
        return "merged"

    # ---------------------------------------------------------------------- done

    async def _done_posted(self) -> bool:
        """Whether the Done comment of this delivery is on the issue already:
        a run stopped in `finish` after posting it. Only the comments since the
        newest run start count, so an earlier delivery's one does not."""
        bodies = [c.body for c in await self.list_comments() if c.from_workflow]
        last_start = max(
            (i for i, b in enumerate(bodies) if M.is_started(b)), default=-1
        )
        return any(M.is_done(b) for b in bodies[last_start + 1 :])

    async def finish(self, decision: RiskDecision | None) -> dict[str, Any]:
        """`decision` is None when every pull request was merged by hand
        before the first risk decision."""
        level = decision.level if decision else None
        issue = await self.read_issue()
        # pixi-auto-merged as soon as any pull request went in through the
        # workflow's auto merge, also when others had a human review.
        auto_merged = any(p.get("merged_by") == "auto" for p in self.prs)
        sampled = auto_merged and is_sampled(issue.id, self.cfg.sample_rate)
        # The status comes last: a Done issue gets no resumed run, so a stop
        # after it would lose the labels and the comment. A run stopped before
        # it finishes again here.
        if auto_merged:
            await self.add_label(labels.AUTO_MERGED)
        if sampled:
            await self.add_label(labels.SAMPLED)
        if not await self._done_posted():
            await self.comment(
                M.done(
                    self.prs,
                    summary=str(self.plan.get("summary") or ""),
                    level=level,
                    approved_by=self.approved_by,
                    auto_merged=auto_merged,
                    sampled=sampled,
                )
            )
        await self._working_off()
        await self._step(
            "status.done", lambda: self.tracker.set_status(issue, self.cfg.status_done)
        )
        await self.clear_state()
        await self.release_slot(best_effort=True, ending=True)
        return {
            "status": "merged",
            "issue": issue.key,
            "risk": level,
            "auto_merged": auto_merged,
            "sampled": sampled,
            "pull_requests": [
                {"repo": p["repo"], "number": p["number"], "url": p["url"]}
                for p in self.prs
            ],
        }

    # ----------------------------------------------------------------------- run

    async def run(self) -> dict[str, Any]:
        try:
            if self.trigger == RESUME_TRIGGER:
                await self._slot_change(
                    "continuing.set",
                    lambda record, now: (
                        slots.set_continuing(record, self.issue_id, self._owner),
                        None,
                    ),
                )
            entry = "start"
            if self.trigger == RESUME_TRIGGER:
                entry, reason = await self.resume()
                if reason:
                    return {
                        "status": "skipped",
                        "reason": reason,
                        "issue_id": self.issue_id,
                    }
            if entry in ("start", "start_resumed"):
                if entry == "start_resumed":
                    # A person's stop label keeps the dead run's labels,
                    # branches and pull requests in place until it comes off,
                    # so the start's clean-up waits for it.
                    await self._wait_for_a_stop_label()
                skipped = await self.start(resumed=entry == "start_resumed")
                if skipped:
                    if self.trigger == RESUME_TRIGGER and entry == "start":
                        # The issue was back in Triage, so the run starts
                        # fresh and may end before it took the predecessor's
                        # entries over.
                        await self._release_earlier_runs()
                    return {
                        "status": "skipped",
                        "reason": skipped,
                        "issue_id": self.issue_id,
                    }
                entry = "planning"
            return await self._run_from(entry)
        except StopRun as stop:
            if stop.reason == "finished":
                await self.clear_state()
                assert self.issue is not None  # a finished stop read the issue
                # The label of a closed issue comes off, also when the run
                # ended before resume() got to read it (a failed slot step
                # there).
                self._working = self.issue.has(labels.WORKING)
                # A superseded run leaves the label to the newer run.
                await self._working_off(best_effort=True)
            if self.trigger == RESUME_TRIGGER:
                # Stopped before it took the stopped run's entries over (once
                # taken, none are left under their owner): they go with it.
                await self._release_earlier_runs()
            await self.release_slot(best_effort=True, ending=True)
            # A mode-resume run whose issue was closed before it got past its
            # first reads did nothing: it ends like a resume that finds the
            # issue closed.
            never_started = stop.reason == "finished" and not self._started
            if never_started and self.trigger == RESUME_TRIGGER:
                status = "skipped"
            else:
                status = "stopped"
            return {
                "status": status,
                "reason": stop.reason,
                "issue_id": self.issue_id,
            }

    async def _run_from(self, entry: str) -> dict[str, Any]:
        if entry in ("planning", "plan_gate"):
            resume = self._phase_data if entry == "plan_gate" else None
            if not resume:
                await self.save_state("planning")
            await self.plan_phase(resume)
            entry = "implementing"
        if entry == "implementing":
            stopped = str(self._phase_data.get("branch") or "")
            saved = self._stopped_turn
            kept = False
            if (
                saved
                and saved["role"] == "implement"
                and stopped
                and stopped != self._branch()
            ):
                await self._ensure_slot()
                thread = saved["thread"]
                if await self._sandbox_exists(thread):
                    self._sandbox_answer = (thread, True)
                    kept = True
                else:
                    await self.comment(M.implementation_sandbox_missing())
                    self._stopped_turn = None
                    await self.save_state()
            if not kept:
                await self._drop_stopped_branch(stopped)
            branch = stopped if kept else self._branch()
            await self.save_state("implementing", {"branch": branch})
            await self.implement_phase(branch=branch, kept=kept)
            await self.open_prs()
            entry = "loop"
        return await self._loop(entry)

    async def _merge(self, decision: RiskDecision, *, auto: bool) -> str:
        await self._ensure_slot()
        self._merging = True
        await self.save_state("merging", {"decision": asdict(decision), "auto": auto})
        outcome = await self.merge_phase(auto=auto)
        # A moved branch starts another round within the merge window, so
        # status restoration still lists the pull requests not merged yet.
        if outcome != "changed":
            self._merging = False
        return outcome

    async def _claim_own_merge(self) -> None:
        """The stopped run asked GitHub to merge a pull request and stopped
        before it saw the answer: a merge found now is the workflow's own, not
        one made outside the workflow."""
        merging = self._phase_data.get("merging_pr")
        pr = next(
            (
                p
                for p in self._active()
                if merging and [p["repo"], p["number"]] == list(merging)
            ),
            None,
        )
        if pr is None:
            return
        info = await self._step(
            f"github.pr.read.{pr['repo']}",
            lambda pr=pr: self.github.pull(str(pr["repo"]), int(pr["number"])),
        )
        if info.get("merged"):
            pr["merged"] = True
            pr["merged_by"] = "auto" if self._phase_data.get("auto") else "human"
            await self._step(
                f"github.branch.delete.{pr['repo']}",
                lambda pr=pr: self.github.delete_branch(
                    str(pr["repo"]), str(pr["branch"])
                ),
            )

    def _reviewed_heads_hold(self) -> bool:
        """Every open pull request is still at the head its review saw."""
        return all(
            pr.get("head_sha") and pr.get("head_sha") == pr.get("reviewed_sha")
            for pr in self._active()
        )

    async def _loop(self, entry: str) -> dict[str, Any]:
        """CI, review, risk, Gate 2 and merge until done. `entry` is "loop", or
        "review_gate" / "merging" for a run that resumes there."""
        decision = _decision(self._phase_data.get("decision"))
        resume_gate = self._phase_data.get("decision_gate")
        if entry != "loop":
            # A resumed run checks GitHub first: merged by hand, or a push
            # since the review, sends it back through the loop.
            await self._claim_own_merge()
            if not await self._open_prs():
                return await self.finish(decision)
            if not self._reviewed_heads_hold():
                if entry == "review_gate":
                    # The saved Gate 2 is over: no person is asked to review
                    # while the run goes back to CI. Its gate closes for good,
                    # so it neither counts as open nor holds the label off, and
                    # the label goes on before the CI phase.
                    await self.remove_labels_present([labels.REVIEW_READY])
                    self._open_gate = None
                    self._decision_gate_pending = False
                    await self._working_on()
                if self._phase_data.get("conflict_turn"):
                    # Stopped while the conflict agent worked, and a head moved:
                    # the agent's resolution, as far as the run can tell.
                    self.conflict_resolved = True
                # The saved fix or conflict turn is not where the run goes on: a head
                # moved since the review, so the run goes back through the loop.
                self._stopped_turn = None
                entry = "loop"
        while True:
            if entry == "loop":
                await self._ensure_slot()
                await self.save_state("loop", {"decision": _decision_dict(decision)})
                await self.ci_phase()
                await self.review_phase()
                # Every PR merged by hand: nothing left to assess, review or merge.
                if not await self._open_prs(adopt_head=False):
                    return await self.finish(decision)
                decision = await self.risk_phase()
                if not await self._open_prs(adopt_head=False):
                    return await self.finish(decision)
                if decision.route == "human":
                    outcome = "review"
                else:
                    outcome = await self._merge(decision, auto=True)
                resume_gate = None
            elif entry == "review_gate":
                outcome = "review"
            else:
                outcome = await self._merge(
                    decision, auto=bool(self._phase_data.get("auto"))
                )
            entry = "loop"
            # The answers to the change-request fixer's question are for the
            # resumed Gate 2; an answer not used in the pass that resumed is
            # not for a later turn.
            fix_answers = self.answered.pop("fix", []) if resume_gate else []
            self.answered.clear()
            assert decision is not None
            if outcome == "review":
                # A person decides now, so status restoration uses the
                # ordinary comment instead of the merge-window comment.
                self._merging = False
                if decision.route == "auto":
                    decision = replace(
                        decision,
                        route="human",
                        shadow=False,
                        reasons=(
                            *decision.reasons,
                            "human review requested with pixi-human-review",
                        ),
                    )
                    await self.comment(M.human_review_switch())
                gate = await self.review_gate(
                    decision, resume_gate, answered=fix_answers
                )
                resume_gate = None
                while gate == "answered":
                    gate = await self.review_gate(decision)
                if gate == "merged":
                    return await self.finish(decision)
                if gate == "changes":
                    # A key no turn of this pass used would wrap a later
                    # round's task in an old sandbox: the change turns keep
                    # their labels every round.
                    self._stopped_turn = None
                    continue
                outcome = await self._merge(decision, auto=False)
            if outcome == "changed":
                # A new push invalidates an earlier human approval.
                await self.read_issue()
                await self.remove_labels_present([labels.REVIEW_APPROVED])
                # A key no turn of this pass used is not for the next round.
                self._stopped_turn = None
                continue
            return await self.finish(decision)


def _decision_dict(decision: RiskDecision | None) -> dict[str, Any] | None:
    return asdict(decision) if decision else None


def _decision(data: Mapping[str, Any] | None) -> RiskDecision | None:
    if not data:
        return None
    return RiskDecision(
        level=data["level"],
        route=data["route"],
        shadow=bool(data["shadow"]),
        reasons=tuple(data.get("reasons") or ()),
    )


def _review_claims(
    answers: Sequence[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    """Per repository the review's push claim over all rounds of one turn: the
    latest round that reported a push, otherwise the last round."""
    claims: dict[str, Mapping[str, Any]] = {}
    for data in answers:
        for r in data["repositories"]:
            repo = str(r["repo"])
            if (
                r["status"] == "pushed"
                or claims.get(repo, {}).get("status") != "pushed"
            ):
                claims[repo] = r
    return claims


def _without(comments: Sequence[str], answers: Sequence[str]) -> list[str]:
    """`comments` without the answers (each answer takes out one comment)."""
    skip = Counter(answers)
    kept = []
    for comment in comments:
        if skip[comment] > 0:
            skip[comment] -= 1
        else:
            kept.append(comment)
    return kept


def _without_responses(plan: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in plan.items() if k != "responses"}


def _diagnoses(data: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for repo in data.get("repositories") or []:
        lines += M.diagnosis_lines(str(repo["repo"]), repo["diagnosis"])
    return lines


def _resolutions(data: Mapping[str, Any]) -> list[str]:
    return [
        f"{repo['repo']}:{r['file']} — resolved: {r['rationale']}"
        for repo in data.get("repositories") or []
        for r in repo["resolutions"]
    ]
