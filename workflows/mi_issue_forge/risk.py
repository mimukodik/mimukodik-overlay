"""Risk tiering: deterministic hard rules first, the LLM classifier may only
raise the level, never lower it. Low risk may merge without a human only when
auto-merge is enabled (shadow mode otherwise), CI actually ran, and nobody set
`pixi-human-review`.
"""

from __future__ import annotations

import fnmatch
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Level = Literal["low", "medium", "high"]
LEVELS: tuple[Level, ...] = ("low", "medium", "high")
Route = Literal["auto", "human"]


def normalize_level(value: Any, *, default: Level = "high") -> Level:
    text = str(value or "").strip().lower()
    return text if text in LEVELS else default  # type: ignore[return-value]


def max_level(*levels: Level) -> Level:
    return max(levels, key=LEVELS.index) if levels else "low"


def matches_pattern(path: str, patterns: Iterable[str]) -> str:
    lowered = path.strip().lower()
    for pattern in patterns:
        if fnmatch.fnmatchcase(lowered, pattern.lower()):
            return pattern
    return ""


def hard_rule_reasons(
    files: Iterable[Mapping[str, Any]],
    *,
    patterns: Iterable[str],
    max_changed_lines: int,
    max_changed_files: int,
) -> list[str]:
    """Reasons that force `high`. `files` rows carry repo, filename, additions, deletions."""
    reasons: list[str] = []
    patterns = tuple(patterns)
    total_lines = 0
    total_files = 0
    for row in files:
        total_files += 1
        total_lines += int(row.get("additions") or 0) + int(row.get("deletions") or 0)
        for key in ("filename", "previous_filename"):
            path = str(row.get(key) or "")
            if not path:
                continue
            pattern = matches_pattern(path, patterns)
            if pattern:
                repo = str(row.get("repo") or "")
                where = f"{repo}:{path}" if repo else path
                reasons.append(f"sensitive path {where} (rule {pattern})")
                break
    if total_lines > max_changed_lines:
        reasons.append(f"{total_lines} changed lines (limit {max_changed_lines})")
    if total_files > max_changed_files:
        reasons.append(f"{total_files} changed files (limit {max_changed_files})")
    return reasons


@dataclass(frozen=True)
class RiskDecision:
    level: Level
    route: Route
    shadow: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["reasons"] = list(self.reasons)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RiskDecision:
        return cls(
            level=normalize_level(data.get("level")),
            route="auto" if data.get("route") == "auto" else "human",
            shadow=bool(data.get("shadow")),
            reasons=tuple(str(r) for r in data.get("reasons") or ()),
        )


def decide(
    *,
    hard_reasons: Iterable[str],
    classifier_level: Level | None,
    classifier_reasons: Iterable[str] = (),
    no_ci: bool,
    human_review_requested: bool,
    auto_merge_enabled: bool,
) -> RiskDecision:
    hard_reasons = tuple(hard_reasons)
    reasons: list[str] = list(hard_reasons)
    levels: list[Level] = []
    if hard_reasons:
        levels.append("high")
    if classifier_level is None:
        levels.append("high")
        reasons.append("risk classifier gave no usable answer")
    else:
        levels.append(classifier_level)
        reasons.extend(str(r) for r in classifier_reasons)
    if no_ci:
        levels.append("medium")
        reasons.append("no CI checks ran on this change")
    level = max_level(*levels)

    eligible = level == "low" and not human_review_requested
    route: Route = "auto" if eligible and auto_merge_enabled else "human"
    shadow = eligible and not auto_merge_enabled
    if human_review_requested:
        reasons.append("human review requested with pixi-human-review")
    return RiskDecision(level=level, route=route, shadow=shadow, reasons=tuple(reasons))


def is_sampled(issue_id: str, rate: float) -> bool:
    """Deterministic sampling so a replayed run makes the same choice."""
    if rate <= 0:
        return False
    if rate >= 1:
        return True
    digest = hashlib.sha256(f"mi-issue-forge-sample:{issue_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") / float(1 << 64)
    return bucket < rate
