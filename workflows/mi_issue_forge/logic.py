"""Pure model and decisions for mi-issue-forge. No I/O, no clock (the round passes its "now").

``decide_new`` implements transition row 1 and ``decide_in_progress`` rows
2-14 plus the main-page case 13 of the state machine (spec 02, normative).
Row 14 (BER-980 K1, user 2026-10-20) also removes, outside Triage and whatever ``EXECUTE_ENABLED`` says, a
``pixi-awaiting-approval`` (unless stage 2's E1 swaps it) and a ``pixi-needs-human`` without ``pixi-execute``
(except the one row 2 put on when it closed the issue as a duplicate).
The evaluation order is documented next to each step ("C1".."C10") and follows
the overlay design, section 5.4.

History time: Linear merges consecutive history changes by one actor into a
single entry, even minutes apart (probe 6). An entry's time is therefore its
``updatedAt``. Residual risks, accepted:
- one same-actor entry that started before a prompt and continued after it
  counts as "after" the prompt;
- a same-actor add-then-remove nets to nothing and is missed.
The program never infers its own step times from history; it uses the
``createdAt`` of its own prompt comments.

Session timeout (audit F1): the program's app writes the prompt comment and Linearbot opens
Pixi's agent session on it. A prompt with no session 15 minutes after it was written
(``NO_SESSION_ERROR_AFTER_SECONDS``) is read as an error session; a younger one waits.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any

from mi_issue_forge.config import Config
from mi_issue_forge.prompts import (
    ISSUE_TYPES,
    Reply,
    Templates,
    fix_sentence,
    has_fix,
    heading_detail,
    heading_problem,
    hu_from,
    hu_to,
    json_reply_prompt,
    parse_reply,
    parse_reply_json,
    program_text,
    prompt_kind,
    stop_comment_code,
)

UNFINISHED_STATUSES = frozenset({"pending", "active", "stale"})
# The status each terminal kind implies for the run that produced it.
_KIND_STATUS = {"response": "complete", "error": "error", "elicitation": "awaitingInput"}
FINISHED_STATUSES = frozenset(_KIND_STATUS.values())
# Within a closing burst the answer is chosen in this order.
_BURST_RANK = {"response": 0, "elicitation": 1, "error": 2}
STOPPED_TEXT = "Stopped on request."
DONE_STATE_TYPES = frozenset({"completed", "canceled", "duplicate"})
_RUN_LIMIT_RE = re.compile(r"run limit", re.IGNORECASE)
_MIN_TIME = datetime.min.replace(tzinfo=timezone.utc)
WEBHOOK_FUTURE_SKEW_SECONDS = 60  # tolerated clock difference for a webhookTimestamp ahead of now


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --- read models (what the Linear client returns) ----------------------------


@dataclass(frozen=True)
class TeamInfo:
    id: str
    key: str
    triage_id: str | None
    duplicate_id: str | None
    # BER-980 D-61: the team's states as ``id -> (name, type)``, for the state names in the row-14 comments.
    # Empty when a caller has no names: ``state_name`` then falls back to the default name of the type.
    states: Mapping[str, tuple[str, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class GitAutomationRule:
    """BER-980 D-62: one Git automation rule of a team as Linear defines it (``GitAutomationState``): the ``event`` (draft, start,
    review, mergeable, merge), the workflow state the rule names, and whether the rule is bound to a target branch. A rule without a
    target branch is the team's default for its event."""

    event: str
    state_id: str
    state_type: str
    has_target_branch: bool


@dataclass(frozen=True)
class LabelInfo:
    id: str
    name: str
    is_group: bool
    team_id: str | None
    parent_name: str | None


@dataclass(frozen=True)
class IssueRef:
    id: str
    identifier: str
    created_at: datetime | None = None
    label_ids: frozenset[str] = frozenset()
    state_type: str | None = None


@dataclass(frozen=True)
class IssueCore:
    id: str
    identifier: str
    team_id: str
    created_at: datetime
    state_id: str
    state_type: str
    label_ids: frozenset[str]
    creator_id: str | None
    creator_bot_actor_id: str | None
    delegate_id: str | None
    label_names: Mapping[str, str] = field(default_factory=dict)  # label id -> name, as read
    description: str = ""


@dataclass(frozen=True)
class CreatedComment:
    id: str
    created_at: datetime
    user_id: str | None


@dataclass(frozen=True)
class HistoryEntry:
    id: str
    at: datetime  # updatedAt, or createdAt when absent
    created_at: datetime
    actor_id: str | None
    bot_actor_id: str | None
    added: frozenset[str] = frozenset()
    removed: frozenset[str] = frozenset()
    to_state_type: str | None = None
    from_state_type: str | None = None


@dataclass(frozen=True)
class Session:
    id: str
    status: str  # pending | active | stale | awaitingInput | complete | error | other
    terminal_kind: str | None = None  # response | error | elicitation
    # The text the readers parse. Linear's terminal activity body, except for a complete/response session:
    # there it is porta's exact final answer, or only the truncation marker when porta's text is over its cap
    # (run.porta_final_answer). The Linear body of such a session is never parsed.
    terminal_body: str | None = None
    ended_at: datetime | None = None  # BER-980 (stage 2): ``endedAt``, the clock of the 60-minute CI wait


# The stand-in for "Linearbot never opened a session on the prompt": an error session without
# a terminal activity, so it is never a run limit (``is_run_limit``).
NO_SESSION_ERROR = Session("no-session", "error")


@dataclass(frozen=True)
class Comment:
    id: str
    created_at: datetime
    parent_id: str | None
    user_id: str | None
    body: str
    session: Session | None = None
    user_name: str | None = None  # BER-980 (stage 2): the name quoted in a human request
    # BER-980 V5: the author ids of the replies in this comment's thread (None = a reply without an author).
    # Pixi's answer to the prompt is a reply too; a person's follow-up is one with another author.
    reply_user_ids: frozenset[str | None] = frozenset()


@dataclass(frozen=True)
class Prompt:
    comment: Comment
    kind: str  # elaborate | review

    @property
    def created_at(self) -> datetime:
        return self.comment.created_at

    @property
    def session(self) -> Session | None:
        return self.comment.session


@dataclass(frozen=True)
class IssueSnapshot:
    id: str
    identifier: str
    team_id: str
    created_at: datetime
    state_id: str
    state_type: str
    label_ids: frozenset[str]
    creator_id: str | None
    creator_bot_actor_id: str | None
    delegate_id: str | None
    history: tuple[HistoryEntry, ...]  # oldest -> newest by ``at``
    comments: tuple[Comment, ...]  # top level only, oldest -> newest
    label_names: Mapping[str, str] = field(default_factory=dict)  # label id -> name, as read
    description: str = ""


@dataclass(frozen=True)
class DupTarget:
    id: str
    identifier: str
    created_at: datetime
    state_type: str


@dataclass(frozen=True)
class Labels:
    """Label ids by role, resolved once per round."""

    elaborating: str
    plan_review: str
    needs_human: str
    awaiting: str
    skip: str
    types: Mapping[str, str]  # "Bug" -> id
    # BER-980 (stage 2): the stage-2 pixi-flow labels that are not stage-1's (the shared needs-human is
    # in ``flow``). Empty only when its labels are missing (J5: stage 1 asks for them in both positions of
    # the EXECUTE_ENABLED switch).
    other_flow: frozenset[str] = frozenset()
    # BER-980 K1b: ``pixi-execute``, None while that label does not exist. A needs-human outside Triage
    # without it is removed by stage 1 (row 14); with it, execution owns the wait.
    execute: str | None = None
    # True when the name ``pixi-execute`` exists on more than one workspace label: stage 2 stops on
    # ``exec_label_mismatch`` then, and stage 1 cannot tell which one an issue carries, so it leaves every
    # needs-human outside Triage alone instead of stripping the gates of stage-2 issues.
    execute_ambiguous: bool = False

    @property
    def flow(self) -> frozenset[str]:
        return frozenset({self.elaborating, self.plan_review, self.needs_human, self.awaiting})

    @property
    def type_ids(self) -> frozenset[str]:
        return frozenset(self.types.values())

    def type_name(self, label_id: str) -> str | None:
        for name, value in self.types.items():
            if value == label_id:
                return name
        return None


@dataclass(frozen=True)
class Decision:
    row: str  # "1".."14", "5r", "13", "case13", "wait", "noop"
    reason: str
    add: frozenset[str] = frozenset()
    remove: frozenset[str] = frozenset()
    set_state_id: str | None = None  # row 2 only
    post_prompt: tuple[str, str | None] | None = None  # (kind, type)
    program_comment: str | None = None  # key of mi_issue_forge.prompts.TEXTS
    comment_params: Mapping[str, str] = field(default_factory=dict)
    relation_to: str | None = None  # row 2: the original issue id
    prompt_fix: str | None = None  # BER-973: the fix sentence appended to the posted review prompt


class NeedDuplicateTarget(Exception):
    """Row 2 path: the decision needs the looked-up ``Duplicate of`` target."""

    def __init__(self, identifier: str) -> None:
        super().__init__(identifier)
        self.identifier = identifier


class _Missing:
    pass


MISSING = _Missing()


# --- classification --------------------------------------------------------


def classify_actor(actor_id: str | None, bot_actor_id: str | None, cfg: Config) -> str:
    """"program" | "pixi" | "human". No actor (Linear automation) is human."""
    if actor_id is not None and actor_id in cfg.program_actor_ids:
        return "program"
    if (actor_id is not None and actor_id in cfg.pixi_user_ids) or (
        bot_actor_id is not None and bot_actor_id in cfg.pixi_bot_actor_ids
    ):
        return "pixi"
    return "human"


def prompts_from_comments(
    comments: Iterable[Comment],
    heads: Mapping[tuple[str, str], str],
    cfg: Config,
    now: datetime | None = None,
) -> list[Prompt]:
    """The program's own prompts: top level, authored by the program's app, recognised text.

    With ``now`` (the round's clock) a prompt that still has no agent session
    ``cfg.no_session_error_after_seconds`` after it was written gets the
    ``NO_SESSION_ERROR`` session, so ``session_state`` reads it as an error.
    """
    out: list[Prompt] = []
    for comment in comments:
        if comment.parent_id is not None:
            continue
        if comment.user_id is None or comment.user_id not in cfg.program_actor_ids:
            continue
        kind = prompt_kind(comment.body, heads)
        if kind is not None:
            if now is not None and comment.session is None and no_session_expired(comment, now, cfg):
                comment = replace(comment, session=NO_SESSION_ERROR)
            out.append(Prompt(comment, kind))
    out.sort(key=lambda p: p.created_at)
    return out


def no_session_expired(comment: Comment, now: datetime, cfg: Config) -> bool:
    """A prompt comment without an agent session, old enough to be a technical error."""
    return (now - comment.created_at).total_seconds() >= cfg.no_session_error_after_seconds


def prompts_of(
    snap: IssueSnapshot,
    heads: Mapping[tuple[str, str], str],
    cfg: Config,
    now: datetime | None = None,
) -> list[Prompt]:
    return prompts_from_comments(snap.comments, heads, cfg, now)


def session_state(s: Session | None) -> str:
    """"unfinished" | "question" | "error" | "stopped" | "ok".

    For prompts other than the latest, the terminal activity is unknown, so a
    ``complete`` session counts as ok.
    """
    if s is None:
        return "unfinished"  # prompt written, no session yet: wait
    if s.status in UNFINISHED_STATUSES:
        return "unfinished"
    if s.status == "awaitingInput":
        return "question"
    if s.status == "error":
        return "error"
    if s.status == "complete":
        if (
            s.terminal_kind == "response"
            and s.terminal_body is not None
            and s.terminal_body.strip() == STOPPED_TEXT
        ):
            return "stopped"
        return "ok"
    return "unfinished"  # unknown status: fail safe, wait


def is_run_limit(s: Session | None) -> bool:
    return (
        s is not None
        and s.terminal_kind == "error"
        and _RUN_LIMIT_RE.search(s.terminal_body or "") is not None
    )


def pick_terminal(
    status: str, activities: Iterable[tuple[datetime, str, str | None]]
) -> tuple[str | None, str | None]:
    """The terminal activity (kind, body) of a session.

    ``activities`` are (createdAt, kind, body) with kind response | error |
    elicitation. The order of activities in an API answer is not guaranteed,
    so sort by time. The session status decides which kind is preferred (a
    complete session can hold an earlier error); a tie on time is resolved by
    that preference.
    """
    items = sorted(activities, key=lambda a: a[0])
    if not items:
        return None, None
    preferred = {"complete": "response", "error": "error", "awaitingInput": "elicitation"}.get(status)
    pool = [a for a in items if a[1] == preferred] or items
    _, kind, body = pool[-1]
    return kind, body


def program_answer(
    status: str,
    activities: Iterable[tuple[datetime, str, str | None, str | None, str | None]],
    cfg: Config,
) -> tuple[str, str | None, str | None]:
    """The program's answer in a session: (status, kind, body).

    The program reads Pixi's first answer to its own prompt; a session without a
    human message is read as before (``pick_terminal`` on the raw status).

    ``activities`` are (createdAt, kind, body, user_id, signal) with kind
    response | error | elicitation | prompt | other (Thought and Action are
    other). A human message is a prompt whose signal is not "stop" and whose
    author is neither the program nor Pixi. Once a human wrote into the thread
    and the session is finished again, the raw status describes the human's
    run, so the answer is the closing burst that starts at the earliest terminal
    activity: terminal activities and stop prompts, up to the first Thought,
    Action, other activity or human message. In it a response beats an
    elicitation beats an error, and the last of that kind wins; the status is
    the one the chosen kind implies.
    """
    items = sorted(activities, key=lambda a: a[0])
    terminals = [(a[0], a[1], a[2]) for a in items if a[1] in _KIND_STATUS]

    if status not in FINISHED_STATUSES or not any(is_human_prompt(a, cfg) for a in items):
        return (status, *pick_terminal(status, terminals))
    first = next((i for i, a in enumerate(items) if a[1] in _KIND_STATUS), None)
    if first is None:
        return status, None, None
    burst = []
    for a in items[first:]:
        if a[1] in _KIND_STATUS:
            burst.append(a)
        elif not (a[1] == "prompt" and a[4] == "stop"):
            break
    best = min(_BURST_RANK[a[1]] for a in burst)
    _, kind, body = [a for a in burst if _BURST_RANK[a[1]] == best][-1][:3]
    return _KIND_STATUS[kind], kind, body


def is_human_prompt(a: tuple[datetime, str, str | None, str | None, str | None], cfg: Config) -> bool:
    """A human message among a session's activities: a prompt whose signal is not "stop" and whose author
    is neither the program nor Pixi. ``a`` is (createdAt, kind, body, user_id, signal)."""
    return (
        a[1] == "prompt"
        and a[4] != "stop"
        and a[3] not in cfg.program_actor_ids
        and a[3] not in cfg.pixi_user_ids
    )


def human_in_thread(c: Comment, cfg: Config) -> bool:
    """BER-980 V5: a person (or an author-less reply) wrote in the thread of the prompt comment ``c``. When
    nobody did, Pixi's session holds no human message, and its answer can be read from the newest
    activities alone."""
    return any(
        uid is None or (uid not in cfg.program_actor_ids and uid not in cfg.pixi_user_ids)
        for uid in c.reply_user_ids
    )


def conflicting_team_type_labels(snap: IssueSnapshot, issue_type: str, cfg: Config) -> frozenset[str]:
    """Ids of the issue's own team type labels (Bug, Feature, Improvement) that differ from
    ``issue_type``, matched by name: a workspace and a team label of that name both count."""
    stale = {name for type_, name in cfg.team_type_labels.items() if type_ != issue_type}
    return frozenset(i for i in snap.label_ids if snap.label_names.get(i) in stale)


def label_set_at(snap: IssueSnapshot, label_id: str) -> datetime | None:
    times = [e.at for e in snap.history if label_id in e.added]
    return max(times) if times else None


def takeover_after(snap: IssueSnapshot, t: datetime, labels: Labels, cfg: Config) -> bool:
    """A human changed a flow/skip label or the status after ``t``."""
    watched = labels.flow | {labels.skip}
    for e in snap.history:
        if e.at <= t or classify_actor(e.actor_id, e.bot_actor_id, cfg) != "human":
            continue
        if (e.added | e.removed) & watched or e.to_state_type is not None:
            return True
    return False


def last_human_action_at(snap: IssueSnapshot, cfg: Config) -> datetime | None:
    """The time of the newest action a person took on the issue, or None when there is none.

    DECISION (BER-980 quiet time, user 2026-10-20): the actions are a history entry that changes a label or the
    status and has a person as its actor (``actor_id`` set, neither the program nor Pixi); a top-level comment
    whose author is neither the program nor Pixi, and is known; and the creation of the issue by a person.
    An entry without an actor (the Linear automation, the GitHub integration's ``botActor`` status change) is
    not a person's action: it must not restart the quiet time. This holds here only; ``classify_actor`` still
    counts such an entry as human for the takeover rules. A reply in a comment's thread is never read (D-45,
    D-52)."""
    times: list[datetime] = []
    for e in snap.history:
        if e.actor_id is None or classify_actor(e.actor_id, e.bot_actor_id, cfg) != "human":
            continue
        if e.added or e.removed or e.to_state_type is not None:
            times.append(e.at)
    for c in snap.comments:
        if c.parent_id is None and c.user_id is not None and c.user_id not in cfg.program_actor_ids | cfg.pixi_user_ids:
            times.append(c.created_at)
    if snap.creator_id is not None and classify_actor(snap.creator_id, snap.creator_bot_actor_id, cfg) == "human":
        times.append(snap.created_at)
    return max(times) if times else None


def human_quiet(snap: IssueSnapshot, cfg: Config, now: datetime) -> bool:
    """True when no person has acted on the issue for at least ``cfg.human_quiet_seconds`` (or ever)."""
    last = last_human_action_at(snap, cfg)
    return last is None or (now - last).total_seconds() >= cfg.human_quiet_seconds


def pixi_moved_after(snap: IssueSnapshot, t: datetime, cfg: Config) -> bool:
    """Pixi changed any label or the status after ``t`` (a violation, row 11)."""
    for e in snap.history:
        if e.at <= t or classify_actor(e.actor_id, e.bot_actor_id, cfg) != "pixi":
            continue
        if e.added or e.removed or e.to_state_type is not None:
            return True
    return False


def step_errors(prompts: list[Prompt], p: Prompt) -> int:
    """Error sessions of the current step, ``p`` included.

    A step's earlier runs are the error prompts of the same kind that are
    newer than both the newest prompt of the other kind and the newest
    same-kind prompt that did not end in an error.
    """
    other = [q.created_at for q in prompts if q.kind != p.kind]
    clean = [
        q.created_at
        for q in prompts
        if q.kind == p.kind and session_state(q.session) != "error"
    ]
    floor = max(other + clean, default=_MIN_TIME)
    return sum(
        1
        for q in prompts
        if q.kind == p.kind and session_state(q.session) == "error" and q.created_at > floor
    )


def review_rounds(prompts: list[Prompt], elab_at: datetime | None) -> int:
    """Finished review sessions newer than the last elaborating label.

    A stopped session is not a round, and neither is an error retry. A stopped
    session is only recognisable once its terminal activity is filled in; the
    orchestrator fetches it for these review prompts (``_snapshot``).
    """
    floor = elab_at or _MIN_TIME
    return sum(
        1
        for q in prompts
        if q.kind == "review"
        and q.created_at > floor
        and session_state(q.session) == "ok"
    )


def fix_rounds(prompts: list[Prompt], elab_at: datetime | None) -> int:
    """The program's review prompts since the last elaborating label that carry the fix sentence."""
    floor = elab_at or _MIN_TIME
    return sum(
        1 for q in prompts if q.kind == "review" and q.created_at > floor and has_fix(q.comment.body)
    )


def running_count(
    items: Iterable[tuple[IssueSnapshot, list[Prompt]]], labels: Labels
) -> int:
    """Issues occupying a slot, each once.

    An issue runs when its flow label is elaborating or plan-review, or when
    the program's latest prompt on it is unfinished. Only the scanned issues
    are visible: an unlabelled issue outside the scan with an unfinished
    prompt is not counted.
    """
    count = 0
    for snap, prompts in items:
        flow = snap.label_ids & labels.flow
        if flow & {labels.elaborating, labels.plan_review}:
            count += 1
        elif prompts and session_state(prompts[-1].session) == "unfinished":
            count += 1
    return count


# --- webhook freshness -------------------------------------------------------


def webhook_age_seconds(timestamp_ms: Any, now_s: float) -> float | None:
    """Seconds since a webhook body's ``webhookTimestamp`` (epoch milliseconds), negative when it
    is ahead of ``now_s`` (epoch seconds). None when it is missing or not a finite number."""
    if isinstance(timestamp_ms, bool) or not isinstance(timestamp_ms, (int, float)):
        return None
    try:  # an int beyond the float range raises OverflowError in the conversion
        if not math.isfinite(timestamp_ms):
            return None
        return now_s - timestamp_ms / 1000
    except OverflowError:
        return None


def webhook_stale_reason(timestamp_ms: Any, now_s: float, max_age_s: float) -> str | None:
    """Why a webhook body's ``webhookTimestamp`` (epoch milliseconds) is unusable, or None.

    ``no_webhook_timestamp`` when it is missing or not a finite number;
    ``stale_webhook`` when it is older than ``max_age_s``; ``future_webhook`` when it is more
    than ``WEBHOOK_FUTURE_SKEW_SECONDS`` ahead of ``now_s`` (epoch seconds).
    """
    age = webhook_age_seconds(timestamp_ms, now_s)
    if age is None:
        return "no_webhook_timestamp"
    if age > max_age_s:
        return "stale_webhook"
    if age < -WEBHOOK_FUTURE_SKEW_SECONDS:
        return "future_webhook"
    return None


def webhook_event_time(body: Mapping[str, Any]) -> datetime | None:
    """When the action took place: the top-level ``createdAt``, else ``data.updatedAt``.

    None when that field is missing, not a string, not ISO 8601 or without a UTC offset.
    """
    raw = body.get("createdAt")
    if raw is None:
        data = body.get("data")
        raw = data.get("updatedAt") if isinstance(data, Mapping) else None
    if not isinstance(raw, str):
        return None
    try:
        t = parse_time(raw)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def webhook_event_fields(body: Mapping[str, Any]) -> dict[str, Any]:
    """Structure of a webhook body for the run log: ids, key names and raw timestamps only.

    Never a text value (title, description, names, e-mails, urls). A field whose source is
    absent is left out; the ``*_keys`` lists are always present. Never raises.
    """

    def sub(key: str) -> Mapping[str, Any]:
        value = body.get(key) if isinstance(body, Mapping) else None
        return value if isinstance(value, Mapping) else {}

    actor, data, old = sub("actor"), sub("data"), sub("updatedFrom")

    def keys(m: Mapping[str, Any]) -> list[str]:
        return sorted(str(k) for k in m)

    fields: dict[str, Any] = {
        "actor_keys": keys(actor),
        "body_keys": keys(body) if isinstance(body, Mapping) else [],
        "data_keys": keys(data),
        "updated_from_keys": keys(old),
    }
    issue = data.get("identifier") or data.get("id")
    if issue:
        fields["issue"] = str(issue)
    if isinstance(body, Mapping):
        for name, source, key in (
            ("actor_id", actor, "id"),
            ("actor_type", actor, "type"),
            ("state_id", data, "stateId"),
            ("old_state_id", old, "stateId"),
            ("webhook_timestamp", body, "webhookTimestamp"),
            ("created_at", body, "createdAt"),
        ):
            value = source.get(key)
            # Scalars only: an unexpected nested object could carry text.
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                fields[name] = value
    for name, source in (("label_ids", data), ("old_label_ids", old)):
        value = source.get("labelIds")
        if isinstance(value, list):
            fields[name] = [v for v in value if isinstance(v, str)]
    return fields


# --- decisions ---------------------------------------------------------------


def _noop(reason: str, row: str = "noop") -> Decision:
    return Decision(row=row, reason=reason)


def stage2_would_take(snap: IssueSnapshot, cfg: Config) -> bool:
    """Stage 2 is switched on and the issue is inside its allowlist (``EXECUTE_ONLY_ISSUE_IDS``, None = every issue):
    once the issue is in Todo with ``pixi-execute``, stage 2 would take it."""
    return cfg.execute_enabled and (cfg.execute_only_issue_ids is None or snap.id in cfg.execute_only_issue_ids)


def stage2_swaps_awaiting(snap: IssueSnapshot, labels: Labels, cfg: Config) -> bool:
    """BER-980 K1a / D-2: stage 2's E1 will swap the left-over ``pixi-awaiting-approval`` for
    ``pixi-implementing`` in one label write: execution is on, the issue is in Todo with ``pixi-execute``
    and inside the stage-2 allowlist. In every other case stage 1 removes the label itself."""
    return (
        stage2_would_take(snap, cfg)
        and labels.execute is not None
        and labels.execute in snap.label_ids
        and snap.state_type == "unstarted"
    )


def closed_as_duplicate_by_program(snap: IssueSnapshot, labels: Labels, cfg: Config) -> bool:
    """BER-980 (a): stage 1 itself closed the issue as a duplicate and put ``pixi-needs-human`` on (row 2).

    Recognised from the history stage 1 already reads, no new read and nothing stored: the issue is in a
    ``duplicate`` state; the newest entry that added ``pixi-needs-human`` was written by the program; and the
    newest entry that moved the issue into a ``duplicate`` state is not older than that label write and was
    written by the program or by no one (Linear stamps the move that the duplicate relation makes with the
    relation's author, and an unattributed system move is not a person). A person who moved the issue to
    Duplicate (an identified actor) or who put the label on is therefore not recognised, and K1b applies."""
    if snap.state_type != "duplicate":
        return False
    label_write = next((e for e in reversed(snap.history) if labels.needs_human in e.added), None)
    if label_write is None or classify_actor(label_write.actor_id, label_write.bot_actor_id, cfg) != "program":
        return False
    move = next((e for e in reversed(snap.history) if e.to_state_type == "duplicate"), None)
    if move is None or move.at < label_write.at:
        return False
    unattributed = move.actor_id is None and move.bot_actor_id is None
    return unattributed or classify_actor(move.actor_id, move.bot_actor_id, cfg) == "program"


def _kind_for(label_id: str, labels: Labels) -> str:
    return "elaborate" if label_id == labels.elaborating else "review"


def _to_needs_human(
    row: str,
    reason: str,
    current: str,
    labels: Labels,
    code: str | None,
    **params: str,
) -> Decision:
    return Decision(
        row=row,
        reason=reason,
        add=frozenset({labels.needs_human}),
        remove=frozenset({current}),
        program_comment=code,
        comment_params=dict(params),
    )


def _row11(reason: str, current: str, labels: Labels, **params: str) -> Decision:
    # The reason code doubles as the key of the program comment text.
    return _to_needs_human("11", reason, current, labels, reason, **params)


def without_reply_format(d: Decision, labels: Labels, current: str | None, path: str, detail: str) -> Decision:
    """A decision that would post a stage-1 prompt, when the reply format file that prompt names cannot be used (it cannot be
    read, or its keys differ from what the program's reader of the step knows): nothing is posted, the flow label
    ``current`` (None for a start) comes off, pixi-needs-human goes on with the comment ``R_REPLY_FORMAT_UNREADABLE``, and
    a type label the decision set stays, like the other stops of row 3. The comment names the step, the file (``path``, in
    the prompts repository) and what is wrong with it. A person decides next."""
    assert d.post_prompt is not None
    return Decision(
        row="11",
        reason="R_REPLY_FORMAT_UNREADABLE",
        add=frozenset({labels.needs_human}) | (d.add & labels.type_ids),
        remove=d.remove | (frozenset({current}) if current else frozenset()),
        program_comment="R_REPLY_FORMAT_UNREADABLE",
        comment_params={"step": d.post_prompt[0], "path": path, "detail": detail},
    )


def _post(
    snap: IssueSnapshot,
    labels: Labels,
    current: str,
    row: str,
    reason: str,
    kind: str,
    add: frozenset[str] = frozenset(),
    remove: frozenset[str] = frozenset(),
) -> Decision:
    """A prompt post. A review needs exactly one pixi type label (5.5)."""
    if kind == "elaborate":
        return Decision(row=row, reason=reason, add=add, remove=remove, post_prompt=("elaborate", None))
    present = snap.label_ids & labels.type_ids
    if len(present) != 1:
        return _to_needs_human(
            row, "R_TYPE_LABEL", current, labels, "R_TYPE_LABEL", n=str(len(present))
        )
    type_name = labels.type_name(next(iter(present)))
    assert type_name in ISSUE_TYPES
    return Decision(row=row, reason=reason, add=add, remove=remove, post_prompt=("review", type_name))


def _heading_gate(
    snap: IssueSnapshot,
    labels: Labels,
    current: str,
    prompts: list[Prompt],
    cfg: Config,
    templates: Templates | None,
    type_name: str,
    fix: Decision,
) -> Decision | None:
    """The description heading check (BER-973). None = it passes and the flow goes on.

    A failure is ``fix`` made into a review post that carries the fix sentence, or a stop: the
    existing review round cap first, then the fix round cap. Unreadable templates stop at once
    (``templates`` None), which also keeps a missing check from passing silently.
    """
    if templates is None:
        return _row11("R_TEMPLATES_UNREADABLE", current, labels)
    problem = heading_problem(templates.expected[type_name], snap.description)
    if problem is None:
        return None
    elab_at = label_set_at(snap, labels.elaborating)
    if review_rounds(prompts, elab_at) >= cfg.max_review_rounds:
        return _to_needs_human(
            "8", "R8_ROUNDS", current, labels, "R8_ROUNDS", rounds=str(cfg.max_review_rounds)
        )
    if fix_rounds(prompts, elab_at) >= cfg.max_fix_rounds:
        return _to_needs_human(
            "8",
            "R_HEADINGS",
            current,
            labels,
            "R_HEADINGS",
            type=type_name,
            detail=heading_detail(cfg.language, problem),
        )
    return replace(
        fix,
        post_prompt=("review", type_name),
        prompt_fix=fix_sentence(cfg.language, type_name, problem),
    )


# BER-980 D-61 (user decisions 37-39, TECH-38): an issue that a person took out of Triage without
# ``pixi-execute`` gets a comment with the label removal, in an open state; in a closed one it does not.
OPEN_STATE_TYPES = frozenset({"backlog", "unstarted", "started"})
_DEFAULT_STATE_NAMES = {"triage": "Triage", "backlog": "Backlog", "unstarted": "Todo", "started": "In Progress"}


def state_name_of_type(team: TeamInfo, state_type: str) -> str:
    """The team's first state of this type (the Linear list order), or the type's default name."""
    return next((n for n, t in team.states.values() if t == state_type), _DEFAULT_STATE_NAMES.get(state_type, state_type))


def state_name(team: TeamInfo, snap: IssueSnapshot) -> str:
    """The real name of the issue's state; the default name of its type when the team has no such id."""
    known = team.states.get(snap.state_id)
    return known[0] if known else _DEFAULT_STATE_NAMES.get(snap.state_type, snap.state_type)


def outside_triage_comment(
    snap: IssueSnapshot, labels: Labels, team: TeamInfo, awaiting: bool, cfg: Config
) -> tuple[str, Mapping[str, str]] | None:
    """BER-980 D-61: the comment text code and its parameters for the removal of the awaiting-approval label
    (``awaiting``, R14a) or of ``pixi-needs-human`` (R14b) outside Triage, or None when no comment is due.

    None for a closed state (decision 38 and 39), for a Todo issue that has ``pixi-execute`` but that stage 2
    does not take over (TECH-38 (1)), and where ``pixi-execute`` cannot be told (ambiguous: the text would
    state something the program does not know, D-42), and where stage 2 would not take the issue even in Todo with
    ``pixi-execute`` (switch off or issue not on the trial list)."""
    if snap.state_type not in OPEN_STATE_TYPES or labels.execute_ambiguous:
        return None
    # DECISION (BER-980 away decision 3, Claude, 2026-10-21; TECH-38 (1), D-42): the comments tell the person to add
    # pixi-execute or to move the issue to Todo, which starts nothing unless stage 2 would take the issue. Where it would
    # not (EXECUTE_ENABLED off, or the issue is not on EXECUTE_ONLY_ISSUE_IDS), the label goes without a comment,
    # as before D-61, in every open state.
    if not stage2_would_take(snap, cfg):
        return None
    execute = labels.execute is not None and labels.execute in snap.label_ids
    unstarted = snap.state_type == "unstarted"
    if awaiting:
        if unstarted:
            code = None if execute else "R14A_TODO_NO_EXECUTE"
        else:
            code = "R14A_OTHER_EXECUTE" if execute else "R14A_OTHER_NO_EXECUTE"
    else:
        # R14b is only reached without pixi-execute (with it the label is stage 2's, D-2).
        code = "R14B_TODO" if unstarted else "R14B_OTHER"
    if code is None:
        return None
    state, todo, triage = state_name(team, snap), state_name_of_type(team, "unstarted"), state_name_of_type(team, "triage")
    return code, {
        "state": state,
        "state_to": hu_to(state),
        "todo": todo,
        "todo_to": hu_to(todo),
        "todo_from": hu_from(todo),
        "triage": triage,
        "triage_to": hu_to(triage),
    }


def _own_removal_comment_exists(snap: IssueSnapshot, cfg: Config, label_id: str, text: str) -> bool:
    """BER-980 D-61: the program already wrote exactly this comment since the label was last put on (the
    label removal failed after it): no second one. Recognised from the comments stage 1 already reads."""
    label_set = next((e.at for e in reversed(snap.history) if label_id in e.added), _MIN_TIME)
    return any(
        c.parent_id is None
        and c.body == text
        and c.created_at >= label_set
        and classify_actor(c.user_id, None, cfg) == "program"
        for c in snap.comments
    )


def first_program_comment(
    snap: IssueSnapshot, entry: HistoryEntry, cfg: Config, code_of: Callable[[str], str | None]
) -> Comment | None:
    """The first top-level program comment written at or after the history ``entry`` (its ``created_at``) and not after the
    next history entry that changes a label, whose text ``code_of`` recognises; None when there is none. The program writes
    a stop's label first and its comment right after it, so this reads back which comment a label write went with."""
    later = [e.created_at for e in snap.history if e.created_at > entry.created_at and (e.added | e.removed)]
    until = min(later) if later else None
    for c in sorted(snap.comments, key=lambda c: c.created_at):
        if c.parent_id is not None or c.user_id not in cfg.program_actor_ids or c.created_at < entry.created_at:
            continue
        if until is not None and c.created_at > until:
            break
        if code_of(c.body) is not None:
            return c
    return None


def reply_of_prompt(p: Prompt, body: str | None, cfg: Config) -> Reply:
    """Pixi's reply to the stage-1 prompt ``p``, read by the reader its posted prompt asked for. A prompt that
    asks for one ``json`` block is read by the JSON reader; one posted before the json block by the line reader (which
    ``REPLY_IGNORE_CODE_FENCES`` still governs). Both places that parse a stage-1 reply, C10 and ``_reply_was_needs_human``
    (R14), go through here."""
    if json_reply_prompt(p.comment.body):
        return parse_reply_json(p.kind, body)
    return parse_reply(p.kind, body, cfg.reply_ignore_code_fences)


def _reply_was_needs_human(prompts: Sequence[Prompt], add: HistoryEntry, cfg: Config) -> bool:
    """BER-980 D-61, D-42: the last stage-1 prompt written before the label write (``add.at``) has a finished session whose
    reply is the "Needs human" answer: ``Needs human:`` of the elaboration (row 4) or ``Verdict: Needs human`` (row 9)."""
    before = [p for p in prompts if p.created_at <= add.at]
    if not before or session_state(before[-1].session) != "ok":
        return False
    p = before[-1]
    reply = reply_of_prompt(p, p.session.terminal_body if p.session is not None else None, cfg)
    if reply.status != "ok":
        return False
    return reply.keyword == "Needs human" if p.kind == "elaborate" else reply.value == "Needs human"


def needs_human_is_a_stage_1_question(
    snap: IssueSnapshot, labels: Labels, cfg: Config, prompts: Sequence[Prompt]
) -> bool:
    """BER-980 D-61, D-42: whether the ``pixi-needs-human`` on the issue is Pixi's question, the one decision 39 writes about
    ("Pixi's question is still unanswered; move it back to Triage and the elaboration starts again").

    "Pixi's question" is the stop of row 4 (``Needs human:`` of the elaboration), of row 9 (``Verdict: Needs human``) and
    ``R11_QUESTION`` (the session asked a question). Every other stage-1 stop is no question: only the removal, no comment.
    That includes the ``pixi-needs-human`` of row 2 (a duplicate) on an issue a person later moved out of Duplicate.

    First the label must be the one the program put on while the issue was in Triage. One it put on outside Triage is stage 2's
    (E2, E5, E12 and the other stops, whose question is for the execution step), and one a person put on is no question of
    Pixi's: the text would say what is not true, and moving the issue to Triage would restart the elaboration of an issue that
    already has a pull request. Without an entry in the history the origin is unknown and the label is not taken as the
    question: only the removal, no comment.

    Then the stop is read back: the program comment written with the label (its first line, either language) says which stop
    it was; R4 and R9 write none, so without a stop comment the label counts as a question only when the last prompt before
    the write was answered "Needs human". Nothing found: no comment."""
    add = next((e for e in reversed(snap.history) if labels.needs_human in e.added), None)
    if add is None:
        # DECISION (BER-980 away decision 4, Claude, 2026-10-21; D-61 decision 39, D-42): the entry that put the label
        # on is missing, so nobody knows whose it is; the conservative behaviour is the removal without a comment.
        return False
    if classify_actor(add.actor_id, add.bot_actor_id, cfg) != "program":
        return False
    # The state type when the label was put on: the first state change shows where the issue started from; an issue whose state
    # never changed is where it is now (outside Triage here); a first change with no "from" type leaves it unknown, which
    # counts as Triage (a comment, as decided).
    first = next((e for e in snap.history if e.to_state_type), None)
    state = snap.state_type if first is None else first.from_state_type
    for e in snap.history:
        if e.to_state_type:
            state = e.to_state_type
        if e is add:
            break
    if not (state is None or state == "triage"):
        return False
    # DECISION (BER-980 away decision 5 reversed by the owner, 2026-10-21: "miert nem lehet most javitani ?"; D-61 decision 39,
    # D-42): only Pixi's question gets the "Pixi's question is still unanswered" text: R4 (Needs human), R9 (Verdict: Needs
    # human) and R11_QUESTION. The other stage-1 stops are no question: only the removal. The stop is read back from the
    # program comment written with the label (its first line, en or hu); R4 and R9 write none, so without a stop comment
    # the label counts as a question only on positive evidence: the last prompt before the write was answered "Needs human".
    # A lost R11_QUESTION comment therefore gives no comment (conservative; the session state alone cannot tell
    # R11_QUESTION from R11_PIXI_MOVED or R11_TAKEOVER on a question session).
    stop = first_program_comment(snap, add, cfg, stop_comment_code)
    if stop is not None:
        return stop_comment_code(stop.body) == "R11_QUESTION"
    return _reply_was_needs_human(prompts, add, cfg)


def _row14_removal(
    reason: str, snap: IssueSnapshot, labels: Labels, team: TeamInfo, cfg: Config, label_id: str, awaiting: bool,
    prompts: Sequence[Prompt],
) -> Decision:
    removal = Decision(row="14", reason=reason, remove=frozenset({label_id}))
    comment = (
        outside_triage_comment(snap, labels, team, awaiting, cfg)
        if awaiting or needs_human_is_a_stage_1_question(snap, labels, cfg, prompts)
        else None
    )
    if comment is None:
        return removal
    code, params = comment
    if _own_removal_comment_exists(snap, cfg, label_id, program_text(code, cfg.language, **params)):
        return removal
    return replace(removal, program_comment=code, comment_params=params)



def _waiting_for_quiet(snap: IssueSnapshot, cfg: Config, now: datetime | None) -> bool:
    return now is not None and not human_quiet(snap, cfg, now)


def decide_new(
    snap: IssueSnapshot,
    labels: Labels,
    cfg: Config,
    running: int,
    prompts: list[Prompt],
    now: datetime | None = None,
) -> Decision:
    """Row 1: a Triage issue without a flow label starts.

    ``now`` is the round's clock for the quiet time (D-52); None skips that check (a caller with no clock,
    for example a stage-2 test that only reads the flow-label rule). ``run.py`` always passes it."""
    if snap.state_type != "triage":
        return _noop("R1_NOT_TRIAGE")
    if snap.label_ids & (labels.flow | labels.other_flow):
        return _noop("R1_HAS_FLOW_LABEL")
    if labels.skip in snap.label_ids:
        return _noop("R1_SKIP")
    if classify_actor(snap.creator_id, snap.creator_bot_actor_id, cfg) == "pixi":
        return _noop("R1_PIXI_CREATOR")
    if snap.delegate_id is not None and snap.delegate_id in cfg.pixi_user_ids:
        return _noop("R1_PIXI_DELEGATE")
    if prompts and session_state(prompts[-1].session) == "unfinished":
        return _noop("R1_UNFINISHED_PROMPT")
    if cfg.row1_blocking_sessions == "any" and any(
        c.session is not None and c.session.status in UNFINISHED_STATUSES
        for c in snap.comments
    ):
        return _noop("R1_UNFINISHED_SESSION")
    # DECISION (BER-980 E19 redesign, user 2026-10-20) D-52 (extends D-45): every start that a person's signal
    # causes (a new Triage issue, a re-elaboration "comment + label off", a wrong duplicate taken back to
    # Triage) waits until the last human action is 5 minutes old (K3). The whole of that is row 1: the issue
    # is in Triage with no flow label, so there is no separate row-13 start. Nothing is written and no
    # running slot is held while it waits. The stops (pixi-skip, closing, leaving Triage) are checked above
    # or in row 12 / 14 and stay immediate.
    if now is not None and not human_quiet(snap, cfg, now):
        return _noop("R1_WAIT_QUIET")
    if running >= cfg.max_running:
        return _noop("R1_LIMIT")
    return Decision(
        row="1",
        reason="R1_START",
        add=frozenset({labels.elaborating}),
        post_prompt=("elaborate", None),
    )


def duplicate_target_valid(snap: IssueSnapshot, target: DupTarget | None) -> bool:
    return (
        target is not None
        and target.id != snap.id
        and target.created_at < snap.created_at
        and target.state_type not in DONE_STATE_TYPES
    )


def needs_duplicate_lookup(
    snap: IssueSnapshot,
    labels: Labels,
    states: TeamInfo,
    prompts: list[Prompt],
    cfg: Config,
) -> str | None:
    """The identifier to look up before ``decide_in_progress``, or None."""
    try:
        decide_in_progress(snap, labels, states, prompts, cfg, MISSING)
    except NeedDuplicateTarget as need:
        return need.identifier
    return None


def decide_in_progress(
    snap: IssueSnapshot,
    labels: Labels,
    states: TeamInfo,
    prompts: list[Prompt],
    cfg: Config,
    dup_target: DupTarget | None | _Missing = MISSING,
    templates: Templates | None = None,
    now: datetime | None = None,
) -> Decision:
    """Rows 2-14 and case 13 for an issue that carries a flow label.

    ``templates`` feeds the description heading check (BER-973); None means the template files
    were unreadable, and a check point then stops the issue.
    ``now`` is the round's clock for the quiet time of the two approval-part removals in row 14 (D-52);
    None skips that wait.
    """
    flow = snap.label_ids & labels.flow
    if len(flow) > 1:
        return _noop("multi_flow")  # a person decides (G21)
    if not flow:
        return _noop("no_flow_label")
    (current,) = flow
    active = current in (labels.elaborating, labels.plan_review)

    # A: outside Triage the program removes its running labels, and (BER-980 K1, whatever EXECUTE_ENABLED
    # says) the human-gate labels nobody can act on there.
    if snap.state_type != "triage":
        if active:
            return Decision(row="14", reason="R14_NOT_TRIAGE", remove=frozenset({current}))
        if current == labels.awaiting:
            if stage2_swaps_awaiting(snap, labels, cfg):  # D-2: E1 swaps it in one write
                return _noop("case13_outside_triage", "case13")
            # DECISION (BER-980 K1a, user 2026-10-20): approval is "Todo + pixi-execute"; a label found on
            # an issue outside Triage is the program's to remove, in any state, with no comment.
            # DECISION (BER-980 E19 redesign, user 2026-10-20) D-52 + K3 (Claude): unlike the other row-14
            # stops this one waits for the quiet time. The person put the issue in Todo and
            # ``pixi-execute`` can follow minutes later (BER-1015: 90 seconds); an immediate removal would
            # leave a later ``pixi-execute`` nothing to swap (D-2), and the order would not be free.
            if _waiting_for_quiet(snap, cfg, now):
                return Decision(row="wait", reason="R14_WAIT_QUIET")
            # DECISION (BER-980 E19 redesign, user 2026-10-21) D-61 (decisions 37 and 38, TECH-38): the removal
            # now carries a comment in an open state (overrides K1a "no comment"); a closed state and a
            # Todo issue with pixi-execute that stage 2 does not take over stay without one.
            return _row14_removal("R14_AWAITING_OUTSIDE_TRIAGE", snap, labels, states, cfg, current, True, prompts)
        if current == labels.needs_human:
            if labels.execute_ambiguous or (labels.execute is not None and labels.execute in snap.label_ids):
                return _noop("case13_outside_triage", "case13")  # D-2 / stage 2: a person removes it
            # DECISION (BER-980 K1b exception, user 2026-10-20): the needs-human that row 2 put on when the program
            # closed the issue as a duplicate stays until a person removes it (see closed_as_duplicate_by_program).
            if closed_as_duplicate_by_program(snap, labels, cfg):
                return _noop("case13_duplicate_by_program", "case13")
            # DECISION (BER-980 K1b, user 2026-10-20): without pixi-execute nobody waits for this label.
            # D-52 + K3 (Claude): it waits for the quiet time for the same reason as the awaiting label above.
            if _waiting_for_quiet(snap, cfg, now):
                return Decision(row="wait", reason="R14_WAIT_QUIET")
            # DECISION (BER-980 E19 redesign, user 2026-10-21) D-61 (decision 39, TECH-38 (3)): the same comment
            # rule as above, with the text that tells Pixi's question is still unanswered.
            return _row14_removal("R14_NEEDS_HUMAN_OUTSIDE_TRIAGE", snap, labels, states, cfg, current, False, prompts)
        return _noop("case13_outside_triage", "case13")

    # B: the human gate. Nothing is evaluated, also with pixi-skip (G20).
    if not active:
        return _noop("case13_gate", "case13")

    # C1: pixi-skip first (row 12), even while a session is unfinished.
    if labels.skip in snap.label_ids:
        return Decision(row="12", reason="R12_SKIP", remove=frozenset({current}))

    p = prompts[-1] if prompts else None

    # C2: wait for the latest prompt's session, whatever the labels say. A running session has no
    # timeout; a prompt with no session after NO_SESSION_ERROR_AFTER_SECONDS is already an error here.
    if p is not None and session_state(p.session) == "unfinished":
        return Decision(row="wait", reason="C2_UNFINISHED")

    kind = _kind_for(current, labels)

    # C3: no prompt since the label was set (row 5). A label that Pixi set
    # after the prompt is a violation, not a reason to post (G26).
    t_label = label_set_at(snap, current)
    if p is None or (t_label is not None and t_label > p.created_at):
        if (
            p is not None
            and pixi_moved_after(snap, p.created_at, cfg)
            and not takeover_after(snap, p.created_at, labels, cfg)
        ):
            return _row11("R11_PIXI_MOVED", current, labels)
        return _post(snap, labels, current, "5", "R5_NO_PROMPT_SINCE_LABEL", kind)
    assert p is not None

    # C4: a human changed the issue during the run, the label is unchanged.
    if takeover_after(snap, p.created_at, labels, cfg):
        if cfg.takeover_same_label == "needs_human":  # DECISION Q5: alternative branch
            return _row11("R11_TAKEOVER", current, labels)
        return _post(snap, labels, current, "5r", "R5R_TAKEOVER_REPOST", kind)

    state = session_state(p.session)

    # C5: technical error (rows 10, 11).
    if state == "error":
        if is_run_limit(p.session):
            return _row11("R11_RUN_LIMIT", current, labels)
        if step_errors(prompts, p) >= cfg.max_runs_per_step:
            return _row11("R11_THIRD_ERROR", current, labels, runs=str(cfg.max_runs_per_step))
        return _post(snap, labels, current, "10", "R10_RETRY", p.kind)

    # C6: Pixi changed a label or the status (row 11).
    if pixi_moved_after(snap, p.created_at, cfg):
        return _row11("R11_PIXI_MOVED", current, labels)

    # C7, C8: Pixi stopped with a question, or the run was stopped from the panel.
    if state == "question":
        return _row11("R11_QUESTION", current, labels)
    if state == "stopped":
        return _row11("R11_STOPPED", current, labels)

    # C9: invariant guard, the prompt does not belong to the label.
    if p.kind != kind:
        return _post(snap, labels, current, "5", "R5_KIND_MISMATCH", kind)

    # Read the reply (Pixi's final answer, never the comment). ``terminal_body`` holds the exact text
    # porta stored for the turn, not the Linear activity body (see run.porta_final_answer).
    terminal = p.session.terminal_body if p.session is not None else None
    reply = reply_of_prompt(p, terminal, cfg)
    if reply.status == "wrong_step":
        expected = "Verdict" if p.kind == "review" else "Type, Duplicate of or Needs human"
        return _row11("R11_WRONG_STEP", current, labels, expected=expected)
    if reply.status != "ok":
        return _row11("R11_UNREADABLE", current, labels)

    if p.kind == "elaborate":
        if reply.keyword == "Type":
            assert reply.value is not None
            wanted = labels.types[reply.value]
            others = (snap.label_ids & labels.type_ids) - {wanted}
            # DECISION (audit F4): the team's own type labels that disagree go in the same update.
            team_others = conflicting_team_type_labels(snap, reply.value, cfg)
            base = Decision(
                row="3",
                reason="R3_TYPE",
                add=frozenset({labels.plan_review, wanted}),
                remove=frozenset({labels.elaborating}) | others | team_others,
            )
            # BER-973: the saved description must follow the type's template.
            gate = _heading_gate(
                snap, labels, current, prompts, cfg, templates, reply.value,
                replace(base, reason="R3_HEADINGS_FIX"),
            )
            if gate is None:
                return base
            if gate.post_prompt is None:  # a stop still sets the type label, like row 3
                return replace(gate, add=gate.add | {wanted}, remove=gate.remove | others | team_others)
            return gate
        if reply.keyword == "Needs human":
            return _to_needs_human("4", "R4_NEEDS_HUMAN", current, labels, None)
        assert reply.keyword == "Duplicate of" and reply.value is not None
        if isinstance(dup_target, _Missing):
            raise NeedDuplicateTarget(reply.value)
        if not duplicate_target_valid(snap, dup_target):
            return _row11("R11_BAD_DUPLICATE", current, labels, target=reply.value)
        assert dup_target is not None and states.duplicate_id is not None
        return Decision(
            row="2",
            reason="R2_DUPLICATE",
            add=frozenset({labels.needs_human}),
            remove=frozenset({labels.elaborating}),
            set_state_id=states.duplicate_id,
            relation_to=dup_target.id,
        )

    # review
    if reply.value == "Needs human":
        return _to_needs_human("9", "R9_NEEDS_HUMAN", current, labels, None)
    ready = reply.value == "Ready"
    row = "6" if ready else "7"
    rounds = review_rounds(prompts, label_set_at(snap, labels.elaborating))
    if not ready and rounds >= cfg.max_review_rounds:
        return _to_needs_human(
            "8", "R8_ROUNDS", current, labels, "R8_ROUNDS", rounds=str(cfg.max_review_rounds)
        )
    # BER-973: the check needs the issue's type label.
    present = snap.label_ids & labels.type_ids
    if len(present) != 1:
        return _to_needs_human(row, "R_TYPE_LABEL", current, labels, "R_TYPE_LABEL", n=str(len(present)))
    type_name = labels.type_name(next(iter(present)))
    assert type_name in ISSUE_TYPES
    gate = _heading_gate(
        snap, labels, current, prompts, cfg, templates, type_name,
        Decision(row="7", reason="R6_HEADINGS_FIX" if ready else "R7_HEADINGS_FIX"),
    )
    if gate is not None:
        return gate
    if ready:
        return Decision(
            row="6",
            reason="R6_READY",
            add=frozenset({labels.awaiting}),
            remove=frozenset({labels.plan_review}),
        )
    return _post(snap, labels, current, "7", "R7_FIXED", "review")


def with_session(snap: IssueSnapshot, comment_id: str, session: Session) -> IssueSnapshot:
    """The snapshot with one comment's session replaced (terminal activity filled in)."""
    comments = tuple(
        replace(c, session=session) if c.id == comment_id else c for c in snap.comments
    )
    return replace(snap, comments=comments)


def decision_log_fields(d: Decision) -> dict[str, Any]:
    return {
        "row": d.row,
        "reason": d.reason,
        "add": sorted(d.add),
        "remove": sorted(d.remove),
        "set_state": d.set_state_id is not None,
        "post_prompt": list(d.post_prompt) if d.post_prompt else None,
        "program_comment": d.program_comment,
        "prompt_fix": d.prompt_fix is not None,
    }
