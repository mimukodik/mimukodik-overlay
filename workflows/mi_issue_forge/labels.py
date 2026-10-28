"""Pixi label vocabulary.

Labels carry the whole visible state of a delivery. Humans set the gate
labels; the workflow sets the signal labels. Names are tracker-neutral: every
tracker adapter maps them onto its own label objects.
"""

from __future__ import annotations

from dataclasses import dataclass

# Set by humans.
SKIP = "pixi-skip"
PLAN_APPROVED = "pixi-plan-approved"
PLAN_CHANGES = "pixi-plan-changes"
REVIEW_APPROVED = "pixi-review-approved"
REVIEW_CHANGES = "pixi-review-changes"
HUMAN_REVIEW = "pixi-human-review"

# Set by the workflow.
NEEDS_INPUT = "pixi-needs-input"
PLAN_READY = "pixi-plan-ready"
PLAN_CHECK_FAILED = "pixi-plan-check-failed"
NEEDS_HUMAN = "pixi-needs-human"
REVIEW_READY = "pixi-review-ready"
RISK_LOW = "pixi-risk-low"
RISK_MEDIUM = "pixi-risk-medium"
RISK_HIGH = "pixi-risk-high"
AUTO_MERGED = "pixi-auto-merged"
SAMPLED = "pixi-sampled"
WORKING = "pixi-working"
PRIORITY = "pixi-priority"
STOP = "pixi-stop"

RISK_LABELS: dict[str, str] = {
    "low": RISK_LOW,
    "medium": RISK_MEDIUM,
    "high": RISK_HIGH,
}

HUMAN_LABELS = frozenset(
    {
        SKIP,
        PLAN_APPROVED,
        PLAN_CHANGES,
        REVIEW_APPROVED,
        REVIEW_CHANGES,
        HUMAN_REVIEW,
        PRIORITY,
        STOP,
    }
)
BOT_LABELS = frozenset(
    {
        NEEDS_INPUT,
        PLAN_READY,
        PLAN_CHECK_FAILED,
        NEEDS_HUMAN,
        REVIEW_READY,
        RISK_LOW,
        RISK_MEDIUM,
        RISK_HIGH,
        AUTO_MERGED,
        SAMPLED,
        WORKING,
    }
)


@dataclass(frozen=True)
class LabelSpec:
    name: str
    color: str
    description: str


_HUMAN_COLOR = "#E2A03F"
_BOT_COLOR = "#8A93A6"

LABEL_SPECS: dict[str, LabelSpec] = {
    SKIP: LabelSpec(
        SKIP,
        _HUMAN_COLOR,
        "Pixi: do not start, or stop before the next step; remove to continue.",
    ),
    STOP: LabelSpec(
        STOP,
        _HUMAN_COLOR,
        "Pixi: stop at once, also a running agent; remove to continue.",
    ),
    PLAN_APPROVED: LabelSpec(
        PLAN_APPROVED, _HUMAN_COLOR, "Pixi gate 1: the plan is approved."
    ),
    PLAN_CHANGES: LabelSpec(
        PLAN_CHANGES, _HUMAN_COLOR, "Pixi gate 1: change the plan (see comment)."
    ),
    REVIEW_APPROVED: LabelSpec(
        REVIEW_APPROVED, _HUMAN_COLOR, "Pixi gate 2: the code is approved for merge."
    ),
    REVIEW_CHANGES: LabelSpec(
        REVIEW_CHANGES, _HUMAN_COLOR, "Pixi gate 2: change the code (see comment)."
    ),
    HUMAN_REVIEW: LabelSpec(
        HUMAN_REVIEW, _HUMAN_COLOR, "Pixi: always require human code review."
    ),
    PRIORITY: LabelSpec(
        PRIORITY,
        _HUMAN_COLOR,
        "Pixi: start at once and take a slot before other issues.",
    ),
    NEEDS_INPUT: LabelSpec(
        NEEDS_INPUT, _BOT_COLOR, "Pixi asked a question; remove after answering."
    ),
    PLAN_READY: LabelSpec(PLAN_READY, _BOT_COLOR, "Pixi: plan waits for approval."),
    PLAN_CHECK_FAILED: LabelSpec(
        PLAN_CHECK_FAILED,
        _BOT_COLOR,
        "Pixi: the automatic plan check failed in every round; a person decides.",
    ),
    NEEDS_HUMAN: LabelSpec(
        NEEDS_HUMAN, _BOT_COLOR, "Pixi is stuck; remove after helping."
    ),
    REVIEW_READY: LabelSpec(
        REVIEW_READY, _BOT_COLOR, "Pixi: pull requests wait for human review."
    ),
    RISK_LOW: LabelSpec(RISK_LOW, _BOT_COLOR, "Pixi risk level: low."),
    RISK_MEDIUM: LabelSpec(RISK_MEDIUM, _BOT_COLOR, "Pixi risk level: medium."),
    RISK_HIGH: LabelSpec(RISK_HIGH, _BOT_COLOR, "Pixi risk level: high."),
    AUTO_MERGED: LabelSpec(
        AUTO_MERGED, _BOT_COLOR, "Pixi merged without human code review."
    ),
    SAMPLED: LabelSpec(
        SAMPLED, _BOT_COLOR, "Pixi: selected for after-the-fact human review."
    ),
    WORKING: LabelSpec(
        WORKING, _BOT_COLOR, "Pixi: an agent is working on this issue right now."
    ),
}
