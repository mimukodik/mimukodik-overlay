"""CI evaluation for a single commit, from check runs and commit statuses.

Mirrors githubbot's semantics: a commit is settled only when every check and
status has finished; checks whose name contains `centaur-skip` are ignored.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

SKIP_MARKER = "centaur-skip"
FAILED_CONCLUSIONS = frozenset(
    {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale"}
)
FAILED_STATUS_STATES = frozenset({"failure", "error"})

CiState = Literal["pending", "success", "failure", "none"]


@dataclass(frozen=True)
class CiResult:
    state: CiState
    failing: tuple[str, ...] = field(default_factory=tuple)
    pending: tuple[str, ...] = field(default_factory=tuple)
    total: int = 0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["failing"] = list(self.failing)
        data["pending"] = list(self.pending)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CiResult:
        return cls(
            state=data.get("state", "pending"),  # type: ignore[arg-type]
            failing=tuple(data.get("failing") or ()),
            pending=tuple(data.get("pending") or ()),
            total=int(data.get("total") or 0),
        )


def evaluate_ci(
    check_runs: Iterable[Mapping[str, Any]],
    statuses: Iterable[Mapping[str, Any]],
    *,
    skip_marker: str = SKIP_MARKER,
) -> CiResult:
    failing: list[str] = []
    pending: list[str] = []
    total = 0
    marker = skip_marker.lower()

    for run in check_runs:
        name = str(run.get("name") or "")
        if marker and marker in name.lower():
            continue
        total += 1
        if str(run.get("status") or "") != "completed":
            pending.append(name)
        elif str(run.get("conclusion") or "").lower() in FAILED_CONCLUSIONS:
            failing.append(name)

    for status in statuses:
        context = str(status.get("context") or "")
        if marker and marker in context.lower():
            continue
        total += 1
        state = str(status.get("state") or "").lower()
        if state == "pending":
            pending.append(context)
        elif state in FAILED_STATUS_STATES:
            failing.append(context)

    if total == 0:
        return CiResult(state="none")
    if pending:
        return CiResult(
            state="pending", failing=tuple(failing), pending=tuple(pending), total=total
        )
    if failing:
        return CiResult(state="failure", failing=tuple(failing), total=total)
    return CiResult(state="success", total=total)
