"""Smoke tests: the whole mi-issue-forge workflow end to end through its real
entry point (`handler`), loaded the way the workflow host loads it, with fake
Linear, GitHub and sandboxes."""

from __future__ import annotations

import asyncio
import importlib

import pytest
from _mi_issue_forge_fakes import (
    STATUS_ENV,
    FakeContext,
    World,
    approve_plan,
    approve_review,
    request_changes,
    review_answer,
    review_entry,
    scope_of,
    security_finding,
)

from workflows.mi_issue_forge import labels

FAST = {
    **STATUS_ENV,
    "MI_ISSUE_FORGE_GRACE_SECONDS": "0",
    "MI_ISSUE_FORGE_CI_POLL_SECONDS": "5",
}


def start(
    monkeypatch, world: World, env: dict[str, str], extra: dict | None = None
) -> dict:
    for name, value in {**FAST, **env}.items():
        monkeypatch.setenv(name, value)
    workflow = importlib.import_module("workflows.mi_issue_forge.workflow")
    linear = importlib.import_module("workflows.mi_issue_forge.linear_tracker")
    monkeypatch.setattr(linear, "LinearTracker", lambda: world.tracker)
    monkeypatch.setattr(workflow, "GitHubClient", lambda: world.github)
    params = {
        "tracker": "linear",
        "issue_id": world.tracker.issue.id,
        "issue_key": world.tracker.issue.key,
        "trigger": "triage-create",
        "triage_key": world.tracker.issue.triage_entered_at,
        **(extra or {}),
    }
    return asyncio.run(workflow.handler(params, FakeContext(world)))


def test_one_repository_low_risk_auto_merges(monkeypatch):
    world = World()
    world.humans = {"plan": [approve_plan]}
    result = start(monkeypatch, world, {"MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "true"})
    assert result["status"] == "merged" and result["auto_merged"] is True
    assert world.roles() == ["planner", "plan_check", "implement", "review", "risk"]
    assert world.tracker.statuses == ["in_progress", "done"]
    assert len(world.github.merges) == 1


def test_plan_change_requests_continue_to_approval(monkeypatch):
    world = World()
    world.humans = {
        "plan": [
            request_changes(labels.PLAN_CHANGES, f"Adjust the plan {i}.")
            for i in range(1, 4)
        ] + [approve_plan]
    }
    result = start(monkeypatch, world, {"MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "true"})
    assert result["status"] == "merged"
    assert world.roles()[:9] == [
        "planner", "plan_check", "re_planner", "plan_check", "re_planner",
        "plan_check", "re_planner", "plan_check", "implement",
    ]
    assert ("add", labels.NEEDS_HUMAN) not in world.tracker.label_events
    assert world.tracker.statuses == ["in_progress", "done"]


def test_a_resumed_run_leaves_the_slot_of_a_listed_stopped_run_alone(monkeypatch):
    from test_mi_issue_forge_concurrency import other_issue

    world = World()
    world.tracker.other_issues["a"] = other_issue("a")
    world.humans = {"plan": [approve_plan]}
    world.tracker.set_status(world.tracker.issue, "In Progress")
    world.kv["slots:linear"] = {
        "holders": {
            issue: {"kind": "regular", "owner": f"task-{issue}", "since": 0}
            for issue in ("a", "b")
        },
        "queue": [],
    }
    world.run_states = {"task-a": "cancelled", "task-b": "cancelled"}
    extra = {"trigger": "mode-resume", "resume_stopped": ["task-a"]}
    env = {"MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "true"}
    result = start(monkeypatch, world, env, extra)
    assert result["status"] == "merged"
    assert set(world.kv["slots:linear"]["holders"]) == {"a"}


def test_two_repositories_with_a_security_finding_go_to_human_review(monkeypatch):
    world = World()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans = {"plan": [approve_plan], "review": [approve_review]}
    found = lambda w, t, k: review_answer(
        [
            review_entry(r, b, security=[security_finding()] if r == "acme/web" else [])
            for r, b in scope_of(t)
        ]
    )
    clean = lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)])
    world.responses["review"] = [found, clean]
    result = start(monkeypatch, world, {"MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "false"})
    assert result["status"] == "merged" and result["auto_merged"] is False
    assert world.roles() == [
        "planner",
        "plan_check",
        "implement",
        "review",
        "security_fix",
        "review",
        "risk",
    ]
    assert scope_of(world.calls("security_fix")[0]["text"]) == [
        ("acme/web", "mi-issue-forge/eng-1-task0001")
    ]
    assert world.waits == ["plan-1", "review-1"]
    assert sorted(m["repo"] for m in world.github.merges) == ["acme/api", "acme/web"]


def test_an_invalid_setting_is_logged_at_error_level(monkeypatch):
    world = World()
    for name, value in {**FAST, "MI_ISSUE_FORGE_PLAN_MAX_ROUNDS": "két"}.items():
        monkeypatch.setenv(name, value)
    workflow = importlib.import_module("workflows.mi_issue_forge.workflow")
    ctx = FakeContext(world)
    params = {"tracker": "linear", "issue_id": world.tracker.issue.id}
    with pytest.raises(ValueError, match="MI_ISSUE_FORGE_PLAN_MAX_ROUNDS"):
        asyncio.run(workflow.handler(params, ctx))
    assert ctx.logs == [
        {
            "event": "mi_issue_forge_config_invalid",
            "level": "error",
            "fields": {
                "setting": "MI_ISSUE_FORGE_PLAN_MAX_ROUNDS",
                "value": "két",
                "error": "invalid MI_ISSUE_FORGE_PLAN_MAX_ROUNDS: 'két' is not an integer",
            },
        }
    ]
