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
# Stage 2 (BER-980) labels. Workspace labels, created at setup; a missing one is an error only when
# EXECUTE_ENABLED. The group is the stage-1 FLOW_GROUP_NAME and pixi-needs-human is the stage-1 label
# (shared). The order of EXEC_FLOW_LABEL_NAMES is the order the program resolves them in.
EXEC_IMPLEMENTING_LABEL_NAME = "pixi-implementing"
EXEC_CODE_REVIEW_LABEL_NAME = "pixi-code-review"
EXEC_FIXING_LABEL_NAME = "pixi-fixing"
EXEC_AWAITING_MERGE_LABEL_NAME = "pixi-awaiting-merge"
EXEC_MANUAL_ONLY_LABEL_NAME = "pixi-manual-only"
EXEC_AUTO_MERGED_LABEL_NAME = "pixi-auto-merged"
EXEC_FLOW_LABEL_NAMES = (
    EXEC_IMPLEMENTING_LABEL_NAME,
    EXEC_CODE_REVIEW_LABEL_NAME,
    EXEC_FIXING_LABEL_NAME,
    EXEC_AWAITING_MERGE_LABEL_NAME,
    EXEC_MANUAL_ONLY_LABEL_NAME,
    EXEC_AUTO_MERGED_LABEL_NAME,
)
EXEC_EXECUTE_LABEL_NAME = "pixi-execute"  # a person puts it on an approved Todo issue
EXEC_POST_REVIEW_LABEL_NAME = "pixi-post-review"  # outside the group; a person removes it
EXEC_WOULD_MERGE_LABEL_NAME = "pixi-would-merge"  # shadow mode; outside the group; optional
DATA_DIR = Path(__file__).resolve().parent / "data"  # prompts, next to this file
# The template files Pixi follows (BER-973), read for the heading check. The workflow host sandbox
# mounts the repo cache at /home/agent/github/public/<org>/<repo>, so the prompts checkout is a
# sibling of the overlay checkout this file is loaded from.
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

    execute_enabled: bool
    execute_only_issue_ids: frozenset[str] | None  # stage-2 allowlist; None = every issue
    auto_merge: bool
    auto_merge_shadow: bool
    execution_concurrency: int
    max_rounds: int
    extra_rounds: int
    auto_merge_max_lines: int
    auto_merge_max_files: int
    merge_method: str
    human_only_repos: frozenset[str]
    guides_repos: tuple[str, ...]  # BER-980 D-96 (temporary): owner/name of the repositories whose prompts point at HOW_TO guides
    forbidden_paths: tuple[str, ...]
    test_paths: tuple[str, ...]  # BER-985 D-75: test files do not count as lines in the size limit
    auto_merge_translation_max_lines: int  # BER-985 D-76: the limits of a confirmed translation-only pull request
    auto_merge_translation_max_files: int
    ci_wait_max_seconds: float
    github_api_url: str
    github_owner: str
    github_token_placeholder: str
    github_transient_max_rounds: int  # BER-980 V12: rounds a transient GitHub error may last before E25
    schedule_interval_seconds: float  # SCHEDULE["interval_seconds"]: the round interval V12 counts in
    human_quiet_seconds: float  # BER-980 D-45, D-52: the quiet time after a person's last change
    max_tries_per_step: int  # BER-980 D-32: the shared tries a step gets before a person is asked
    pixi_github_login: str  # BER-980 D-54: the GitHub login whose mention in a pull request stops the step
    status_state_names: Mapping[str, str]  # the state name of the events start, review and merge: the owner's rule for the status

    data_dir: Path
    templates_dir: Path
    flow_group_name: str = FLOW_GROUP_NAME
    flow_label_names: tuple[str, ...] = FLOW_LABEL_NAMES
    skip_label_name: str = SKIP_LABEL_NAME
    type_label_names: Mapping[str, str] = field(default_factory=lambda: dict(TYPE_LABEL_NAMES))
    exec_flow_label_names: tuple[str, ...] = EXEC_FLOW_LABEL_NAMES
    execute_label_name: str = EXEC_EXECUTE_LABEL_NAME
    post_review_label_name: str = EXEC_POST_REVIEW_LABEL_NAME
    would_merge_label_name: str = EXEC_WOULD_MERGE_LABEL_NAME


def _only_issue_ids(value: Any, name: str = "ONLY_ISSUE_IDS") -> frozenset[str] | None:
    """None stays None (no limit); anything else is a frozenset of str, empty meaning no issue at all."""
    if value is None:
        return None
    if isinstance(value, str):
        raise TypeError(f"{name} must be None or a collection of issue ids, not one string")
    return frozenset(str(v) for v in value)


def _str_collection(value: Any, name: str) -> list[str]:
    """A list of str; one bare string would iterate into characters, so it is refused."""
    if isinstance(value, str):
        raise TypeError(f"{name} must be a collection of strings, not one string")
    return [str(v) for v in value]


def _full_repo_names(value: Any, name: str) -> tuple[str, ...]:
    """A collection of ``owner/name``; a bare string would iterate into characters, so it is refused, and so is a name
    without an owner or with a part that is not a repository name (``github.safe_repo_name``)."""
    from mi_issue_forge.github import safe_repo_name  # github imports this module: import it when it is needed

    out: list[str] = []
    for item in _str_collection(value, name):
        owner, sep, repo = item.partition("/")
        if not sep or not safe_repo_name(owner) or not safe_repo_name(repo):
            raise ValueError(f"{name} entries must be owner/name, got {item!r}")
        out.append(item)
    return tuple(out)


def _status_state_names(value: Any) -> dict[str, str]:
    """The state name of each of the three status events; a missing event or an empty name fails the configuration."""
    names = {str(k): str(v) for k, v in dict(value).items()}
    if set(names) != {"start", "review", "merge"} or not all(names.values()):
        raise ValueError("STATUS_STATE_NAMES must name a state for each of start, review and merge")
    return names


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
        execute_enabled=bool(get("EXECUTE_ENABLED")),
        execute_only_issue_ids=_only_issue_ids(get("EXECUTE_ONLY_ISSUE_IDS"), "EXECUTE_ONLY_ISSUE_IDS"),
        auto_merge=bool(get("AUTO_MERGE")),
        auto_merge_shadow=bool(get("AUTO_MERGE_SHADOW")),
        execution_concurrency=int(get("EXECUTION_CONCURRENCY")),
        max_rounds=int(get("MAX_ROUNDS")),
        extra_rounds=int(get("EXTRA_ROUNDS")),
        auto_merge_max_lines=int(get("AUTO_MERGE_MAX_LINES")),
        auto_merge_max_files=int(get("AUTO_MERGE_MAX_FILES")),
        merge_method=get("MERGE_METHOD"),
        human_only_repos=frozenset(_str_collection(get("HUMAN_ONLY_REPOS"), "HUMAN_ONLY_REPOS")),
        guides_repos=_full_repo_names(get("GUIDES_REPOS"), "GUIDES_REPOS"),
        forbidden_paths=tuple(_str_collection(get("FORBIDDEN_PATHS"), "FORBIDDEN_PATHS")),
        test_paths=tuple(_str_collection(get("TEST_PATHS"), "TEST_PATHS")),
        auto_merge_translation_max_lines=int(get("AUTO_MERGE_TRANSLATION_MAX_LINES")),
        auto_merge_translation_max_files=int(get("AUTO_MERGE_TRANSLATION_MAX_FILES")),
        ci_wait_max_seconds=float(get("CI_WAIT_MAX_SECONDS")),
        github_api_url=get("GITHUB_API_URL"),
        github_owner=get("GITHUB_OWNER"),
        github_token_placeholder=get("GITHUB_TOKEN_PLACEHOLDER"),
        github_transient_max_rounds=int(get("GITHUB_TRANSIENT_MAX_ROUNDS")),
        schedule_interval_seconds=float(get("SCHEDULE")["interval_seconds"]),
        human_quiet_seconds=float(get("HUMAN_QUIET_SECONDS")),
        max_tries_per_step=int(get("MAX_TRIES_PER_STEP")),
        pixi_github_login=get("PIXI_GITHUB_LOGIN"),
        status_state_names=_status_state_names(get("STATUS_STATE_NAMES")),
        data_dir=DATA_DIR,
        templates_dir=TEMPLATES_DIR,
    )
