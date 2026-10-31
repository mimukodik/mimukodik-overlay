"""Workflow: deliver a tracker issue end to end (plan → PR → review → merge).

Started by the forge receiver's Linear webhook when an issue enters
Triage without the `pixi-skip` label. Input:

    {"tracker": "linear", "issue_id": "<tracker issue id>", "issue_key": "<issue key>",
     "trigger": "triage-create", "triage_key": "<when the issue entered Triage>"}

A mode switch starts runs with `"trigger": "mode-resume"`, `"resume_task"` (the
task id of the run the switch stopped) and `"resume_owners"` (a JSON array of the
task ids whose saved state the run may take over: the stopped run's task id
first, then, when the stopped run was a `mode-resume` run itself, that run's own
`resume_owners`). A mode-switch run also gets `"resume_stopped"`, a JSON array
of the task ids of every run the switch stopped that gets a continuation (a
missing or malformed value means none); see the Mode switch section of
`README.md`.

`triage_key` lets a run notice that the issue left Triage and came back during
the grace period; the run started for the newer Triage entry takes over.

The engine lives next to this file; see `README.md` in this folder for the
setup (principal grants, environment, receiver and api-rs configuration).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from workflows.mi_issue_forge.config import ConfigError, ForgeConfig, load_config
from workflows.mi_issue_forge.engine import ForgeEngine
from workflows.mi_issue_forge.github import GitHubClient
from workflows.mi_issue_forge.tracker import IssueTracker

WORKFLOW_NAME = "mi_issue_forge"

# Run the workflow host under its own principal (`workflow-mi-issue-forge`).
# Grant it the Linear app's OAuth credential and the GitHub App token secret;
# see README.md.
WORKFLOW_PRINCIPAL = True

# Who may start runs through the API. In porta, api-rs limits the forge
# receiver's ingress key (`mi-issue-forge-ingress`) to this workflow by name
# (its ingress spec); hosts that support WORKFLOW_STARTERS also read this set.
WORKFLOW_STARTERS = {"ingress", "console", "admin"}


def _linear_tracker() -> IssueTracker:
    from workflows.mi_issue_forge.linear_tracker import LinearTracker

    return LinearTracker()


TRACKERS: dict[str, Callable[[], IssueTracker]] = {
    "linear": _linear_tracker,
}


def _task_ids(value: Any) -> list[str]:
    """A list of non-empty strings; anything else is an empty list."""
    if not isinstance(value, list):
        return []
    ids = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return []
        ids.append(item.strip())
    return ids


def parse_input(params: Any) -> dict[str, Any]:
    if not isinstance(params, dict):
        raise TypeError("mi_issue_forge input must be an object")
    tracker = str(params.get("tracker") or "linear").strip().lower()
    issue_id = str(params.get("issue_id") or "").strip()
    if not issue_id:
        raise ValueError("mi_issue_forge input requires issue_id")
    if tracker not in TRACKERS:
        raise ValueError(
            f"unsupported tracker {tracker!r}; known: {', '.join(sorted(TRACKERS))}"
        )
    return {
        "tracker": tracker,
        "issue_id": issue_id,
        "issue_key": str(params.get("issue_key") or "").strip(),
        "trigger": str(params.get("trigger") or "").strip(),
        "triage_key": str(params.get("triage_key") or "").strip(),
        "resume_task": str(params.get("resume_task") or "").strip(),
        "resume_owners": _task_ids(params.get("resume_owners")),
        "resume_stopped": _task_ids(params.get("resume_stopped")),
    }


async def handler(params: Any, ctx: Any) -> dict[str, Any]:
    inp = parse_input(params)
    # Snapshot the configuration once per run: a changed MI_ISSUE_FORGE_* variable must
    # not change the path a replay takes.
    try:
        snapshot = await ctx.step("config", lambda: load_config().to_dict())
    except ConfigError as exc:
        # The run fails with this error anyway; the log line is what alerting sees.
        ctx.log(
            "mi_issue_forge_config_invalid",
            level="error",
            setting=exc.setting,
            value=exc.value,
            error=str(exc),
        )
        raise
    cfg = ForgeConfig.from_dict(snapshot)
    engine = ForgeEngine(
        ctx,
        cfg=cfg,
        tracker=TRACKERS[inp["tracker"]](),
        github=GitHubClient(),
        issue_id=inp["issue_id"],
        trigger=inp["trigger"],
        triage_key=inp["triage_key"],
        resume_task=inp["resume_task"],
        resume_owners=inp["resume_owners"],
        resume_stopped=inp["resume_stopped"],
    )
    return await engine.run()
