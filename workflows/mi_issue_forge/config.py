"""Runtime configuration for the mi-issue-forge workflow.

Every value has a default and can be overridden with a `MI_ISSUE_FORGE_*` environment
variable. The workflow host runs in a sandbox, so variables read at run time
must be forwarded with `SESSION_SANDBOX_PASSTHROUGH_ENV` (see README.md).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

ROLES = (
    "planner",
    "plan_check",
    "implement",
    "fix",
    "review",
    "ci_fix",
    "conflict",
    "risk",
)

# High effort for the judgment-heavy roles; medium for mechanical repair and
# classification. `fix` (security findings and human change requests) is
# implementation work, so it runs at the implementer's effort.
DEFAULT_ROLE_EFFORT: dict[str, str] = {
    "planner": "high",
    "plan_check": "high",
    "implement": "high",
    "fix": "high",
    "review": "high",
    "ci_fix": "medium",
    "conflict": "medium",
    "risk": "medium",
}

DEFAULT_HIGH_RISK_PATTERNS: tuple[str, ...] = (
    # Authentication, authorization, sessions, secrets.
    "*auth*",
    "*permission*",
    "*rbac*",
    "*acl*",
    "*login*",
    "*oauth*",
    "*password*",
    "*session*",
    "*secret*",
    "*credential*",
    "*.env",
    "*.env.*",
    # Payments and billing.
    "*payment*",
    "*billing*",
    "*invoice*",
    "*checkout*",
    "*subscription*",
    # Database migrations and schema.
    "*migration*",
    "*.sql",
    "*schema.prisma",
    # Infrastructure.
    "*.tf",
    "*.tfvars",
    "*terraform*",
    "*k8s*",
    "*kubernetes*",
    "*helm*",
    "*chart*/templates/*",
    "*dockerfile*",
    "*docker-compose*",
    # CI configuration.
    ".github/workflows/*",
    ".gitlab-ci.yml",
    ".circleci/*",
    "*jenkinsfile*",
    # Dependency manifests and lockfiles.
    "package.json",
    "*/package.json",
    "*package-lock.json",
    "*yarn.lock",
    "*pnpm-lock.yaml",
    "*bun.lock",
    "*bun.lockb",
    "*pyproject.toml",
    "*requirements*.txt",
    "*poetry.lock",
    "*uv.lock",
    "*pipfile",
    "*pipfile.lock",
    "*cargo.toml",
    "*cargo.lock",
    "*go.mod",
    "*go.sum",
    "*gemfile",
    "*gemfile.lock",
    "*composer.json",
    "*composer.lock",
)

# Agent roles that share another role's effort setting.
ROLE_EFFORT_ALIASES: dict[str, str] = {
    "re_planner": "planner",
    "security_fix": "fix",
}


@dataclass(frozen=True)
class ForgeConfig:
    status_triage: str = "Triage"
    status_in_progress: str = "In Progress"
    status_done: str = "Done"
    status_canceled: str = "Canceled"
    harness: str = "codex"
    model: str = "gpt-6.1-sol"
    role_effort: Mapping[str, str] = field(
        default_factory=lambda: dict(DEFAULT_ROLE_EFFORT)
    )
    agent_principal: str = ""
    grace_seconds: int = 600
    plan_max_rounds: int = 2
    ci_fix_max_attempts: int = 3
    security_fix_max_rounds: int = 2
    ci_poll_seconds: int = 60
    ci_fallback_poll_seconds: int = 300
    ci_settle_seconds: int = 180
    no_ci_grace_seconds: int = 600
    conflict_max_attempts: int = 3
    gate_recheck_seconds: int = 1800
    failure_retry_seconds: int = 300
    mergeable_poll_seconds: int = 15
    mergeable_max_polls: int = 40
    auto_merge_enabled: bool = False
    sample_rate: float = 0.10
    max_changed_lines: int = 400
    max_changed_files: int = 15
    high_risk_patterns: tuple[str, ...] = DEFAULT_HIGH_RISK_PATTERNS
    merge_method: str = "merge"
    #: Committer e-mail of the agents' commits (the sandbox's GIT_COMMITTER_EMAIL):
    #: tells the reviewer's own pushes from anybody else's.
    agent_committer_email: str = "pixi@mimukodik.hu"
    branch_prefix: str = "pixi/"
    #: Issues worked on at the same time (slots.py): regular slots, extra
    #: slots only for returning issues, and how often a waiting run looks again.
    regular_slots: int = 2
    extra_slots: int = 1
    slot_poll_seconds: int = 300
    #: Skills the agent turns run without (the platform switches them off with
    #: every harness: Claude Code through its skill overrides, the others by
    #: leaving the skill folders out of the sandbox).
    skills_off: tuple[str, ...] = ()
    #: `merge` adds these to the deployment's skill overrides, `replace` drops
    #: the deployment's overrides and keeps only these.
    skills_mode: str = "merge"
    #: System prompt files that replace the sandbox's base prompt and home
    #: overlay in the agent turns.
    system_prompt_paths: tuple[str, ...] = ()

    def effort(self, role: str) -> str:
        role = ROLE_EFFORT_ALIASES.get(role, role)
        return str(
            self.role_effort.get(role) or DEFAULT_ROLE_EFFORT.get(role) or "medium"
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["role_effort"] = dict(self.role_effort)
        data["high_risk_patterns"] = list(self.high_risk_patterns)
        data["skills_off"] = list(self.skills_off)
        data["system_prompt_paths"] = list(self.system_prompt_paths)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ForgeConfig:
        known = {f for f in cls.__dataclass_fields__}
        values = {k: v for k, v in data.items() if k in known}
        if "role_effort" in values:
            values["role_effort"] = dict(values["role_effort"])
        if "high_risk_patterns" in values:
            values["high_risk_patterns"] = tuple(values["high_risk_patterns"])
        if "skills_off" in values:
            values["skills_off"] = tuple(values["skills_off"])
        if "system_prompt_paths" in values:
            values["system_prompt_paths"] = tuple(values["system_prompt_paths"])
        return cls(**values)


class ConfigError(ValueError):
    """An invalid MI_ISSUE_FORGE_* value: the setting, the value and why."""

    def __init__(self, setting: str, value: str, reason: str) -> None:
        super().__init__(f"invalid {setting}: {value!r} {reason}")
        self.setting = setting
        self.value = value


def _int(env: Mapping[str, str], name: str, default: int, *, minimum: int = 0) -> int:
    raw = str(env.get(name, "") or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(name, raw, "is not an integer") from exc
    if value < minimum:
        raise ConfigError(name, raw, f"is less than {minimum}")
    return value


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = str(env.get(name, "") or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(name, raw, "is not a number") from exc
    if not 0.0 <= value <= 1.0:
        raise ConfigError(name, raw, "is not between 0 and 1")
    return value


def _bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = str(env.get(name, "") or "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(name, raw, "is not a boolean")


def _str(env: Mapping[str, str], name: str, default: str) -> str:
    raw = str(env.get(name, "") or "").strip()
    return raw or default


def _status_name(env: Mapping[str, str], name: str, default: str) -> str:
    if name not in env:
        return default
    raw = env[name]
    if not raw.strip():
        raise ConfigError(name, raw, "must not be empty")
    return raw


def _patterns(env: Mapping[str, str]) -> tuple[str, ...]:
    base = DEFAULT_HIGH_RISK_PATTERNS
    replace = str(env.get("MI_ISSUE_FORGE_HIGH_RISK_PATTERNS", "") or "").strip()
    if replace:
        base = tuple(p.strip().lower() for p in replace.split(",") if p.strip())
    extra = str(env.get("MI_ISSUE_FORGE_EXTRA_HIGH_RISK_PATTERNS", "") or "").strip()
    if extra:
        base = base + tuple(p.strip().lower() for p in extra.split(",") if p.strip())
    return tuple(dict.fromkeys(p.lower() for p in base))


# The platform's sandbox limits. The configuration step checks them at the
# run's start, so a setting over one stops the run before its first agent turn.
MAX_DISABLED_SKILLS = 256
MAX_SKILL_NAME_BYTES = 128
MAX_SYSTEM_PROMPT_PATHS = 32
MAX_SYSTEM_PROMPT_PATH_BYTES = 1024


def _skills_off(env: Mapping[str, str]) -> tuple[str, ...]:
    raw = str(env.get("MI_ISSUE_FORGE_SKILLS_OFF", "") or "").strip()
    names = tuple(name for name in (part.strip() for part in raw.split(",")) if name)
    distinct = len(set(names))
    if distinct > MAX_DISABLED_SKILLS:
        # No agent turn could start over the platform's limit, so the
        # configuration step fails instead. The engine sends the skills as a
        # map by name, so a name listed twice counts once.
        raise ConfigError(
            "MI_ISSUE_FORGE_SKILLS_OFF",
            str(distinct),
            f"is more than the platform's {MAX_DISABLED_SKILLS} skills",
        )
    for name in names:
        if len(name.encode()) > MAX_SKILL_NAME_BYTES:
            raise ConfigError(
                "MI_ISSUE_FORGE_SKILLS_OFF",
                name,
                (f"has a name longer than the platform's {MAX_SKILL_NAME_BYTES} bytes"),
            )
    return names


def _system_prompt_paths(env: Mapping[str, str]) -> tuple[str, ...]:
    raw = str(env.get("MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS", "") or "").strip()
    paths: list[str] = []
    for part in raw.split(","):
        path = part.strip()
        if not path:
            continue
        if not os.path.isabs(path):
            raise ConfigError(
                "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
                path,
                "is not an absolute path",
            )
        if ".." in path or ":" in path:
            # The platform rejects such an entry (":" separates the paths it
            # hands to the sandbox), so every agent turn would fail.
            raise ConfigError(
                "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
                path,
                'contains ".." or ":"',
            )
        if len(path.encode()) > MAX_SYSTEM_PROMPT_PATH_BYTES:
            raise ConfigError(
                "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
                path,
                (
                    "has a path longer than the platform's "
                    f"{MAX_SYSTEM_PROMPT_PATH_BYTES} bytes"
                ),
            )
        paths.append(path)
    if len(paths) > MAX_SYSTEM_PROMPT_PATHS:
        raise ConfigError(
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
            str(len(paths)),
            f"is more than the platform's {MAX_SYSTEM_PROMPT_PATHS} paths",
        )
    return tuple(paths)


def load_config(env: Mapping[str, str] | None = None) -> ForgeConfig:
    env = os.environ if env is None else env
    role_effort = dict(DEFAULT_ROLE_EFFORT)
    for role in ROLES:
        override = str(
            env.get(f"MI_ISSUE_FORGE_EFFORT_{role.upper()}", "") or ""
        ).strip()
        if override:
            role_effort[role] = override
    merge_method = _str(env, "MI_ISSUE_FORGE_MERGE_METHOD", "merge")
    if merge_method not in {"merge", "squash", "rebase"}:
        raise ConfigError(
            "MI_ISSUE_FORGE_MERGE_METHOD",
            merge_method,
            "is not merge, squash or rebase",
        )
    skills_mode = _str(env, "MI_ISSUE_FORGE_SKILLS_MODE", "merge")
    if skills_mode not in {"merge", "replace"}:
        raise ConfigError(
            "MI_ISSUE_FORGE_SKILLS_MODE",
            skills_mode,
            "is not merge or replace",
        )
    return ForgeConfig(
        status_triage=_status_name(env, "MI_ISSUE_FORGE_STATUS_TRIAGE", "Triage"),
        status_in_progress=_status_name(
            env, "MI_ISSUE_FORGE_STATUS_IN_PROGRESS", "In Progress"
        ),
        status_done=_status_name(env, "MI_ISSUE_FORGE_STATUS_DONE", "Done"),
        status_canceled=_status_name(env, "MI_ISSUE_FORGE_STATUS_CANCELED", "Canceled"),
        harness=_str(env, "MI_ISSUE_FORGE_HARNESS", "codex"),
        model=_str(env, "MI_ISSUE_FORGE_MODEL", "gpt-6.1-sol"),
        role_effort=role_effort,
        agent_principal=_str(env, "MI_ISSUE_FORGE_AGENT_PRINCIPAL", ""),
        grace_seconds=_int(env, "MI_ISSUE_FORGE_GRACE_SECONDS", 600),
        plan_max_rounds=_int(env, "MI_ISSUE_FORGE_PLAN_MAX_ROUNDS", 2, minimum=1),
        ci_fix_max_attempts=_int(env, "MI_ISSUE_FORGE_CI_FIX_MAX_ATTEMPTS", 3),
        security_fix_max_rounds=_int(env, "MI_ISSUE_FORGE_SECURITY_FIX_MAX_ROUNDS", 2),
        ci_poll_seconds=_int(env, "MI_ISSUE_FORGE_CI_POLL_SECONDS", 60, minimum=5),
        ci_fallback_poll_seconds=_int(
            env, "MI_ISSUE_FORGE_CI_FALLBACK_POLL_SECONDS", 300, minimum=30
        ),
        ci_settle_seconds=_int(env, "MI_ISSUE_FORGE_CI_SETTLE_SECONDS", 180),
        no_ci_grace_seconds=_int(env, "MI_ISSUE_FORGE_NO_CI_GRACE_SECONDS", 600),
        conflict_max_attempts=_int(
            env, "MI_ISSUE_FORGE_CONFLICT_MAX_ATTEMPTS", 3, minimum=1
        ),
        gate_recheck_seconds=_int(
            env, "MI_ISSUE_FORGE_GATE_RECHECK_SECONDS", 1800, minimum=60
        ),
        failure_retry_seconds=_int(
            env, "MI_ISSUE_FORGE_FAILURE_RETRY_SECONDS", 300, minimum=30
        ),
        mergeable_poll_seconds=_int(
            env, "MI_ISSUE_FORGE_MERGEABLE_POLL_SECONDS", 15, minimum=1
        ),
        mergeable_max_polls=_int(
            env, "MI_ISSUE_FORGE_MERGEABLE_MAX_POLLS", 40, minimum=1
        ),
        auto_merge_enabled=_bool(env, "MI_ISSUE_FORGE_AUTO_MERGE_ENABLED", False),
        sample_rate=_float(env, "MI_ISSUE_FORGE_SAMPLE_RATE", 0.10),
        max_changed_lines=_int(env, "MI_ISSUE_FORGE_MAX_CHANGED_LINES", 400, minimum=1),
        max_changed_files=_int(env, "MI_ISSUE_FORGE_MAX_CHANGED_FILES", 15, minimum=1),
        high_risk_patterns=_patterns(env),
        merge_method=merge_method,
        agent_committer_email=_str(
            env, "MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL", "pixi@mimukodik.hu"
        ).lower(),
        branch_prefix=_str(env, "MI_ISSUE_FORGE_BRANCH_PREFIX", "pixi/"),
        regular_slots=_int(env, "MI_ISSUE_FORGE_REGULAR_SLOTS", 2, minimum=1),
        extra_slots=_int(env, "MI_ISSUE_FORGE_EXTRA_SLOTS", 1),
        slot_poll_seconds=_int(
            env, "MI_ISSUE_FORGE_SLOT_POLL_SECONDS", 300, minimum=30
        ),
        skills_off=_skills_off(env),
        skills_mode=skills_mode,
        system_prompt_paths=_system_prompt_paths(env),
    )
