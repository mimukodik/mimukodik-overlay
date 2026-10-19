"""Frozen configuration for mi-issue-forge, read from the entry module's globals.

``config_from_module`` reads the values at call time, so a test changes the
behaviour with ``monkeypatch.setattr(workflow, "ENABLED", True)`` on
``mi_issue_forge.workflow``. This module has no ``WORKFLOW_NAME``, so workflow
discovery ignores it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FLOW_GROUP_NAME = "pixi-flow"
FLOW_LABEL_NAMES = (
    "pixi-elaborating",
    "pixi-plan-review",
    "pixi-needs-human",
    "pixi-awaiting-approval",
)
SKIP_LABEL_NAME = "pixi-skip"
TYPE_LABEL_NAMES = {
    "Bug": "pixi-bug",
    "Feature": "pixi-feature",
    "Improvement": "pixi-improvement",
    "Research": "pixi-research",
}
DATA_DIR = Path(__file__).resolve().parent / "data"  # prompts, next to this file
# The template files Pixi follows (BER-973), read for the heading check. The workflow host sandbox
# mounts the repo cache at /home/agent/github/public/<org>/<repo>, so the prompts checkout is a
# sibling of the mimukodik-overlay checkout this file is loaded from.
TEMPLATES_DIR = Path(__file__).resolve().parents[3] / "mi-issue-forge-prompts"


@dataclass(frozen=True)
class Config:
    enabled: bool
    dry_run: bool
    teams: tuple[str, ...]
    team_ids: Mapping[str, str]
    only_issue_ids: frozenset[str] | None  # probe allowlist of Linear issue ids; None = every issue
    language: str
    workspace_url_key: str

    max_running: int
    max_review_rounds: int
    max_fix_rounds: int
    max_runs_per_step: int
    max_comments_per_round: int
    round_budget_seconds: float
    http_timeout_seconds: float

    program_actor_ids: frozenset[str]
    pixi_user_ids: frozenset[str]
    pixi_bot_actor_ids: frozenset[str]

    linear_api_url: str
    linear_app_auth: str
    linear_app_token_placeholder: str
    porta_api_base_url: str | None
    porta_key_placeholder: str

    interrupt_enabled: bool
    interrupt_reason: str
    interrupt_fence: str
    webhook_max_age_seconds: float
    no_session_error_after_seconds: float
    team_type_labels: Mapping[str, str]

    takeover_same_label: str
    row1_blocking_sessions: str
    chain_after_label_only: bool
    reply_ignore_code_fences: bool

    data_dir: Path
    templates_dir: Path
    flow_group_name: str = FLOW_GROUP_NAME
    flow_label_names: tuple[str, ...] = FLOW_LABEL_NAMES
    skip_label_name: str = SKIP_LABEL_NAME
    type_label_names: Mapping[str, str] = field(default_factory=lambda: dict(TYPE_LABEL_NAMES))


def _only_issue_ids(value: Any) -> frozenset[str] | None:
    """None stays None (no limit); anything else is a frozenset of str, empty meaning no issue at all."""
    if value is None:
        return None
    if isinstance(value, str):
        raise TypeError("ONLY_ISSUE_IDS must be None or a collection of issue ids, not one string")
    return frozenset(str(v) for v in value)


def config_from_module(mod: Any) -> Config:
    """Build a ``Config`` from a module or from a mapping such as ``globals()``."""

    def get(name: str) -> Any:
        if isinstance(mod, Mapping):
            return mod[name]
        return getattr(mod, name)

    return Config(
        enabled=bool(get("ENABLED")),
        dry_run=bool(get("DRY_RUN")),
        teams=tuple(get("TEAMS")),
        team_ids=dict(get("TEAM_IDS")),
        only_issue_ids=_only_issue_ids(get("ONLY_ISSUE_IDS")),
        language=get("LANGUAGE"),
        workspace_url_key=get("WORKSPACE_URL_KEY"),
        max_running=int(get("MAX_RUNNING")),
        max_review_rounds=int(get("MAX_REVIEW_ROUNDS")),
        max_fix_rounds=int(get("MAX_FIX_ROUNDS")),
        max_runs_per_step=int(get("MAX_RUNS_PER_STEP")),
        max_comments_per_round=int(get("MAX_COMMENTS_PER_ROUND")),
        round_budget_seconds=float(get("ROUND_BUDGET_SECONDS")),
        http_timeout_seconds=float(get("HTTP_TIMEOUT_SECONDS")),
        program_actor_ids=frozenset(get("PROGRAM_ACTOR_IDS")),
        pixi_user_ids=frozenset(get("PIXI_USER_IDS")),
        pixi_bot_actor_ids=frozenset(get("PIXI_BOT_ACTOR_IDS")),
        linear_api_url=get("LINEAR_API_URL"),
        linear_app_auth=get("LINEAR_APP_AUTH"),
        linear_app_token_placeholder=get("LINEAR_APP_TOKEN_PLACEHOLDER"),
        porta_api_base_url=get("PORTA_API_BASE_URL"),
        porta_key_placeholder=get("PORTA_KEY_PLACEHOLDER"),
        interrupt_enabled=bool(get("INTERRUPT_ENABLED")),
        interrupt_reason=get("INTERRUPT_REASON"),
        interrupt_fence=get("INTERRUPT_FENCE"),
        webhook_max_age_seconds=float(get("WEBHOOK_MAX_AGE_SECONDS")),
        no_session_error_after_seconds=float(get("NO_SESSION_ERROR_AFTER_SECONDS")),
        team_type_labels=dict(get("TEAM_TYPE_LABELS")),
        takeover_same_label=get("TAKEOVER_SAME_LABEL"),
        row1_blocking_sessions=get("ROW1_BLOCKING_SESSIONS"),
        chain_after_label_only=bool(get("CHAIN_AFTER_LABEL_ONLY")),
        reply_ignore_code_fences=bool(get("REPLY_IGNORE_CODE_FENCES")),
        data_dir=DATA_DIR,
        templates_dir=TEMPLATES_DIR,
    )
