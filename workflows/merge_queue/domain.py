"""Queue outcomes and typed GitHub effect plans."""

from dataclasses import dataclass, field
from enum import Enum

from workflows.merge_queue.github import GitHubError


class Tag(Enum):
    LANDED = "landed"
    BISECT = "bisect"
    RETRY = "retry"
    RED = "red"
    REFUSED = "refused"
    WITHDRAWN = "withdrawn"
    MERGED_OUTSIDE = "merged-outside"
    UNCERTAIN = "uncertain"
    STOP = "stop"


def head_retired(tag):
    return tag is not None and Tag(tag) in {Tag.LANDED, Tag.RED, Tag.MERGED_OUTSIDE}


class MemberStage(Enum):
    INITIAL = "initial"
    PRECHECK = "precheck"
    LAND = "land"


@dataclass(frozen=True)
class MemberInputs:
    pull: dict
    settings: dict
    runs: list
    commits: list


@dataclass(frozen=True)
class Disposition:
    tag: Tag
    text: str
    target_url: str | None = None
    failed_runs: tuple[dict, ...] = ()

    def record(self):
        return {
            "tag": self.tag.value,
            "text": self.text,
            "target_url": self.target_url,
            **({"failed_runs": list(self.failed_runs)} if self.failed_runs else {}),
        }

    @classmethod
    def load(cls, value):
        return cls(
            Tag(value["tag"]),
            value["text"],
            value.get("target_url"),
            tuple(value.get("failed_runs", ())),
        )

    def response(self):
        return {
            "tag": self.tag.value,
            "success": self.tag is Tag.LANDED,
            "reason": self.text,
        }

    def status(self, train_url=None):
        value = {
            "context": "merge-queue",
            "state": (
                "pending"
                if self.tag in {Tag.BISECT, Tag.RETRY}
                else "success"
                if self.tag is Tag.LANDED
                else "failure"
            ),
            "description": " ".join(self.text.split())[:140],
        }
        if train_url or self.target_url:
            value["target_url"] = train_url or self.target_url
        return value


class Stop(RuntimeError):
    def __init__(self, message, tag=Tag.REFUSED, target_url=None, failed_runs=()):
        RuntimeError.__init__(self, message)
        self.terminal = Disposition(tag, message, target_url, failed_runs)


class PendingVerification(Stop):
    def __init__(self, message):
        super().__init__(message, Tag.UNCERTAIN)


class CompletionError(GitHubError):
    def __init__(self, errors):
        super().__init__(0, "; ".join(errors))
        self.errors = errors


class PublicationError(CompletionError):
    pass


class Effect(Enum):
    REF = "ref"
    TRAIN_MERGE = "train_merge"
    TRAIN_PR = "train_pr"
    RERUN = "rerun"
    SQUASH = "squash"
    STATUS = "status"
    NOTICE = "notice"
    CLOSE = "close"
    DELETE = "delete"


METHODS = {
    Effect.REF: "POST",
    Effect.TRAIN_MERGE: "POST",
    Effect.TRAIN_PR: "POST",
    Effect.RERUN: "POST",
    Effect.SQUASH: "PUT",
    Effect.STATUS: "POST",
    Effect.NOTICE: "POST",
    Effect.CLOSE: "PATCH",
    Effect.DELETE: "DELETE",
}


def notice_key(pr, head, kind, attempt):
    return f"notice:{pr}:{head}:{kind}:{attempt}"


@dataclass(frozen=True)
class Plan:
    effect: Effect
    key: str
    path: str
    payload: dict = field(default_factory=dict)
    pins: dict = field(default_factory=dict)

    def record(self):
        return {
            "kind": self.effect.value,
            "key": self.key,
            "method": METHODS[self.effect],
            "path": self.path,
            "payload": self.payload,
            "pins": self.pins,
        }


def summary(outcomes):
    values = [Disposition.load(m) for m in outcomes]
    return next((v for v in values if v.tag is not Tag.LANDED), values[-1])
