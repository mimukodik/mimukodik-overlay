"""Queue outcomes and typed GitHub effect plans."""

from dataclasses import dataclass, field
from enum import Enum

from workflows.merge_queue.github import GitHubError


class Outcome(Enum):
    RETRYABLE = "retryable"
    RED = "red"
    LANDED = "landed"


class Stop(RuntimeError):
    def __init__(self, message, outcome=Outcome.RETRYABLE, target_url=None):
        RuntimeError.__init__(self, message)
        self.outcome = outcome
        self.target_url = target_url


class PendingVerification(Stop):
    pass


class CompletionError(Stop, GitHubError):
    def __init__(self, errors):
        Stop.__init__(self, "; ".join(errors))
        self.status = 0
        self.errors = errors


class Effect(Enum):
    REF = "ref"
    TRAIN_MERGE = "train_merge"
    TRAIN_PR = "train_pr"
    RERUN = "rerun"
    SQUASH = "squash"
    STATUS = "status"
    CLOSE = "close"
    DELETE = "delete"


METHODS = {
    Effect.REF: "POST",
    Effect.TRAIN_MERGE: "POST",
    Effect.TRAIN_PR: "POST",
    Effect.RERUN: "POST",
    Effect.SQUASH: "PUT",
    Effect.STATUS: "POST",
    Effect.CLOSE: "PATCH",
    Effect.DELETE: "DELETE",
}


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
