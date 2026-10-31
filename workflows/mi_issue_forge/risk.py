"""Risk tiering: deterministic hard rules first, the LLM classifier may only
raise the level, never lower it. Low risk may merge without a human only when
auto-merge is enabled (shadow mode otherwise), nobody set `pixi-human-review`,
no correctness finding was skipped, no agent resolved a merge conflict and
nothing of a UI change's verification (browser test, recordings) is missing. A
repository without CI is the repository's own responsibility and does not
change the level.
"""

from __future__ import annotations

import fnmatch
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from workflows.mi_issue_forge.messages import _value_line
from workflows.mi_issue_forge.schemas import SAFE_CATEGORIES

Level = Literal["low", "medium", "high"]
LEVELS: tuple[Level, ...] = ("low", "medium", "high")
Route = Literal["auto", "human"]
MIN_LOW_CONFIDENCE = 8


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


def decide(
    *,
    hard_reasons: Iterable[str],
    classifier: Mapping[str, Any] | None,
    changed_files: Iterable[tuple[str, str]],
    previous_level: Level | None,
    skipped_correctness: Iterable[str],
    conflict_resolved: bool,
    human_review_requested: bool,
    auto_merge_enabled: bool,
    missing_ui: Iterable[str] = (),
    validation_errors: Iterable[str] = (),
) -> RiskDecision:
    """Combine the hard rules, the classifier and the run's history.

    - Hard rules force `high`.
    - The classifier's `low` counts only when every changed file has a safe
      category and its confidence is at least 8 (Meta RADAR); otherwise it
      becomes `medium`.
    - The level never goes below an earlier level of the same run (Qodo).
    - A skipped correctness finding, an agent-resolved merge conflict or a
      UI change whose browser test or recording is missing rules out merging
      without a person, whatever the level.
    """
    hard_reasons = tuple(hard_reasons)
    reasons: list[str] = list(hard_reasons)
    levels: list[Level] = []
    if hard_reasons:
        levels.append("high")
    if classifier is None:
        levels.append("high")
        reasons.append("risk classifier gave no usable answer")
        reasons.extend(
            _value_line("Validation error:", error) for error in validation_errors
        )
    else:
        level = normalize_level(classifier.get("level"))
        reasons.extend(str(r) for r in classifier.get("reasons") or ())
        reasons.extend(
            f"risk signal: {s}" for s in classifier.get("risk_signals") or ()
        )
        if level == "low":
            problems = low_problems(classifier, changed_files)
            if problems:
                level = "medium"
                reasons.extend(problems)
        levels.append(level)
    level = max_level(*levels)
    if previous_level and LEVELS.index(previous_level) > LEVELS.index(level):
        reasons.append(
            f"the risk level cannot go down during a run (it was {previous_level} before)"
        )
        level = previous_level

    blocks = [f"a correctness finding was skipped: {s}" for s in skipped_correctness]
    if conflict_resolved:
        blocks.append(
            "an agent resolved merge conflicts; a person must check the resolution"
        )
    blocks += [f"UI verification is missing: {m}" for m in missing_ui]
    reasons.extend(blocks)
    eligible = level == "low" and not human_review_requested and not blocks
    route: Route = "auto" if eligible and auto_merge_enabled else "human"
    shadow = eligible and not auto_merge_enabled
    if human_review_requested:
        reasons.append("human review requested with pixi-human-review")
    return RiskDecision(level=level, route=route, shadow=shadow, reasons=tuple(reasons))


def low_problems(
    classifier: Mapping[str, Any], changed_files: Iterable[tuple[str, str]]
) -> list[str]:
    """Why a classifier `low` does not hold (empty when it holds)."""
    problems: list[str] = []
    confidence = int(classifier.get("confidence") or 0)
    if confidence < MIN_LOW_CONFIDENCE:
        problems.append(
            f"classifier confidence {confidence}/10 is below {MIN_LOW_CONFIDENCE} for low"
        )
    categorized: dict[tuple[str, str], str] = {
        (str(c.get("repo")), str(c.get("file"))): str(c.get("category"))
        for c in classifier.get("changes") or ()
    }
    for repo, path in changed_files:
        category = categorized.get((repo, path))
        if category is None:
            problems.append(f"{repo}:{path} has no category")
        elif category not in SAFE_CATEGORIES:
            problems.append(f"{repo}:{path} is not in a safe category ({category})")
    return problems


def is_sampled(issue_id: str, rate: float) -> bool:
    """Deterministic sampling so a replayed run makes the same choice."""
    if rate <= 0:
        return False
    if rate >= 1:
        return True
    digest = hashlib.sha256(f"mi-issue-forge-sample:{issue_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") / float(1 << 64)
    return bucket < rate
