"""Tracker-neutral issue contract used by the mi-issue-forge engine.

The engine only talks to an `IssueTracker`. Linear is the first adapter
(`linear_tracker.py`); another tracker only needs a new adapter, plus an
ingress that starts runs and emits gate signals (see `events.py`).

All values that cross a durable step boundary are plain dicts, so trackers
return dataclasses that serialize with `to_dict()` / `from_dict()`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol, cast, get_args

# Neutral status categories. Adapters map their own states onto these.
StatusKind = Literal[
    "triage", "backlog", "unstarted", "started", "completed", "canceled", "unknown"
]
STATUS_KINDS: tuple[str, ...] = get_args(StatusKind)


def as_status_kind(value: Any) -> StatusKind:
    """`value` as a StatusKind; anything else is "unknown"."""
    text = str(value or "")
    return cast(StatusKind, text) if text in STATUS_KINDS else "unknown"


class MissingLabelError(Exception):
    def __init__(self, team: str, label: str) -> None:
        self.team = team
        self.label = label
        super().__init__(
            f"Linear label {label!r} does not exist in team {team}: "
            "there is no team label and no workspace label of that name"
        )


@dataclass(frozen=True)
class TrackerIssue:
    id: str
    key: str
    title: str
    description: str
    url: str
    team_id: str
    team_key: str
    status_kind: StatusKind
    status_name: str
    labels: tuple[str, ...] = field(default_factory=tuple)
    #: When the issue last entered Triage (ISO 8601), "" when unknown.
    triage_entered_at: str = ""
    #: The issue's attachments (links and uploaded files): {"title", "url"}.
    attachments: tuple[dict[str, str], ...] = field(default_factory=tuple)

    def has(self, label: str) -> bool:
        return label in self.labels

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["labels"] = list(self.labels)
        data["attachments"] = [dict(a) for a in self.attachments]
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TrackerIssue:
        return cls(
            id=str(data.get("id") or ""),
            key=str(data.get("key") or ""),
            title=str(data.get("title") or ""),
            description=str(data.get("description") or ""),
            url=str(data.get("url") or ""),
            team_id=str(data.get("team_id") or ""),
            team_key=str(data.get("team_key") or ""),
            status_kind=as_status_kind(data.get("status_kind")),
            status_name=str(data.get("status_name") or ""),
            labels=tuple(str(label) for label in data.get("labels") or ()),
            triage_entered_at=str(data.get("triage_entered_at") or ""),
            attachments=tuple(
                {"title": str(a.get("title") or ""), "url": str(a.get("url") or "")}
                for a in data.get("attachments") or ()
                if isinstance(a, Mapping) and a.get("url")
            ),
        )


@dataclass(frozen=True)
class TrackerComment:
    id: str
    body: str
    author: str
    from_workflow: bool
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TrackerComment:
        return cls(
            id=str(data.get("id") or ""),
            body=str(data.get("body") or ""),
            author=str(data.get("author") or ""),
            from_workflow=bool(data.get("from_workflow")),
            created_at=str(data.get("created_at") or ""),
        )


@dataclass(frozen=True)
class LabelActor:
    """Who most recently added (or removed) a label, as recorded by the tracker.

    `added` is True when the tracker has a matching change at all.
    """

    added: bool
    by_human: bool
    actor_name: str = ""
    #: When that change happened (the tracker's ISO time), "" if unknown.
    added_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LabelActor:
        return cls(
            added=bool(data.get("added")),
            by_human=bool(data.get("by_human")),
            actor_name=str(data.get("actor_name") or ""),
            added_at=str(data.get("added_at") or ""),
        )


class IssueTracker(Protocol):
    """Everything the engine needs from an issue tracker."""

    #: Short, stable identifier used in event correlation ids (e.g. "linear").
    name: str

    def get_issue(self, issue_id: str) -> TrackerIssue: ...

    def add_label(self, issue: TrackerIssue, name: str) -> None: ...

    def remove_label(self, issue: TrackerIssue, name: str) -> None: ...

    def comment(self, issue: TrackerIssue, body: str) -> TrackerComment: ...

    def list_comments(self, issue: TrackerIssue) -> list[TrackerComment]:
        """All comments, oldest first."""
        ...

    def set_status(self, issue: TrackerIssue, name: str) -> str:
        """Move the issue to the team's status with exactly this name; return it."""
        ...

    def status_history(self, issue: TrackerIssue) -> list[dict[str, str]]:
        """Every status change of the issue, oldest first: {"from": name, "to": name, "at": ISO time}; a name the tracker cannot resolve is ""."""
        ...

    def label_actor(
        self, issue: TrackerIssue, name: str, *, removed: bool = False
    ) -> LabelActor:
        """Who most recently added `name` to the issue, or removed it from the
        issue when `removed` is True (human vs. integration)."""
        ...

    def last_human_activity(self, issue: TrackerIssue) -> str:
        """When a person last commented on the issue or changed its labels or
        status (an ISO timestamp, as the tracker reports it), or ""."""
        ...
