"""Scenario tests for the mi-issue-forge engine against in-memory fakes."""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    DIAGNOSIS,
    GREEN,
    RED,
    STATUS_FIELDS,
    FakeContext,
    FakeTracker,
    TurnError,
    World,
    answer,
    approve_plan,
    approve_review,
    change_answer,
    code_finding,
    default_plan,
    finder,
    ids_of,
    push_all,
    recording,
    repo_entry,
    request_changes,
    resolve_human,
    review_answer,
    review_entry,
    risk_answer,
    scope_of,
    security_finding,
    ui_verification,
)

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.engine import ForgeEngine

CFG = ForgeConfig(
    **STATUS_FIELDS, grace_seconds=600, ci_poll_seconds=60, no_ci_grace_seconds=120
)
AUTO = dataclasses.replace(CFG, auto_merge_enabled=True)
BRANCH = "mi-issue-forge/eng-1-task0001"


def make_engine(
    world: World,
    cfg: ForgeConfig = CFG,
    ctx: FakeContext | None = None,
    triage_key: str = "",
) -> ForgeEngine:
    engine = ForgeEngine(
        ctx or FakeContext(world),
        cfg=cfg,
        tracker=world.tracker,
        github=world.github,
        issue_id=world.tracker.issue.id,
        triage_key=triage_key,
    )
    engine.now_fn = lambda: world.now
    engine.retry_delays = (0.0, 0.0)
    return engine


def run(
    world: World,
    cfg: ForgeConfig = CFG,
    ctx: FakeContext | None = None,
    triage_key: str = "",
) -> dict:
    return asyncio.run(make_engine(world, cfg, ctx, triage_key).run())


def happy_world() -> World:
    world = World()
    world.humans = {"plan": [approve_plan], "review": [approve_review]}
    return world


def bodies(world: World) -> str:
    return "\n".join(world.tracker.bodies())


# ---------------------------------------------------------------- happy paths


def test_review_comment_includes_failure_scenario():
    entry = review_entry("acme/shop", "head", code=[code_finding()])
    assert M.review_summary([entry], []) == (
        "🔍 **Automatic review** (code review, then security review)\n\n"
        "**acme/shop**\n- [fixed] src/button.ts:3 (correctness) missing await\n"
        "Failure scenario: the click resolves before login\n"
        "Security review: no vulnerabilities."
    )


def test_security_review_comment_includes_scenario_and_recommendation():
    entry = review_entry("acme/shop", "head", security=[security_finding()])
    assert M.review_summary([entry], []) == (
        "🔍 **Automatic review** (code review, then security review)\n\n"
        "**acme/shop**\nCode review: no findings.\n"
        "- [security high] src/button.ts:9 (xss) label is rendered as HTML\n"
        "Exploit scenario: a crafted name runs script\nRecommendation: escape the label"
    )


def test_review_scenarios_with_multiple_lines_use_code_blocks():
    entry = review_entry(
        "acme/shop",
        "head",
        code=[code_finding(failure_scenario="first\nsecond")],
        security=[
            security_finding(exploit_scenario="one\ntwo", recommendation="three\nfour")
        ],
    )
    assert M.review_summary([entry], []) == (
        "🔍 **Automatic review** (code review, then security review)\n\n"
        "**acme/shop**\n- [fixed] src/button.ts:3 (correctness) missing await\n"
        "Failure scenario:\n```\nfirst\nsecond\n```\n"
        "- [security high] src/button.ts:9 (xss) label is rendered as HTML\n"
        "Exploit scenario:\n```\none\ntwo\n```\n"
        "Recommendation:\n```\nthree\nfour\n```"
    )


def test_happy_path_in_shadow_mode_goes_through_both_gates_and_merges():
    world = happy_world()
    result = run(world)

    assert result["status"] == "merged"
    assert result["risk"] == "low"
    assert result["auto_merged"] is False
    assert world.tracker.statuses == ["in_progress", "done"]
    assert world.waits == ["plan-1", "review-1"]
    assert world.roles() == ["planner", "plan_check", "implement", "review", "risk"]
    assert world.github.merges == [
        {"repo": "acme/api", "number": 1, "sha": "sha0001", "method": "merge"}
    ]
    assert world.github.deleted == [("acme/api", BRANCH)]
    final = set(world.tracker.label_names)
    assert {labels.PLAN_APPROVED, labels.REVIEW_APPROVED, labels.RISK_LOW} <= final
    assert not final & {
        labels.PLAN_READY,
        labels.REVIEW_READY,
        labels.AUTO_MERGED,
        labels.SAMPLED,
    }
    text = bodies(world)
    assert "`mi-issue-forge-gate:task0001abcd:plan-1`" in text
    assert "auto-merge is in shadow mode" in text
    # Facts about the code come from GitHub.
    assert (
        "head [`sha0001`](https://github.com/acme/api/commit/sha0001) (GitHub)" in text
    )
    assert "🚦 **CI results** (GitHub)" in text and "- test: success" in text


def test_auto_merge_when_enabled_and_low():
    world = World()
    world.humans = {"plan": [approve_plan]}
    result = run(world, AUTO)
    assert result["auto_merged"] is True
    assert labels.AUTO_MERGED in world.tracker.label_names
    assert "Low risk: merging without human review." in bodies(world)
    assert "automatically, without human review (low)" in bodies(world)


def _cancel_during(role: str):
    """The person cancels the issue while the role's agent turn runs."""

    def respond(w: World, t: str, k: dict) -> dict:
        w.tracker.issue = dataclasses.replace(
            w.tracker.issue, status_kind="canceled", status_name="Canceled"
        )
        return DEFAULTS[role](w, t, k)

    return respond


def test_a_canceled_issue_ends_a_working_run_at_its_next_step():
    # Canceled during the review on the auto-merge path: nothing is merged
    # and the status stays canceled instead of becoming Done.
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.responses["review"] = [_cancel_during("review")]
    result = run(world, AUTO)
    assert (result["status"], result.get("reason")) == ("stopped", "finished")
    assert world.github.merges == []
    assert world.tracker.issue.status_kind == "canceled"
    assert not any(M.is_done(b) for b in world.tracker.bodies())
    assert "risk" not in [c["role"] for c in world.agent_calls]
    # Canceled during the implementer turn: no pull request is opened.
    world = happy_world()
    world.responses["implement"] = [_cancel_during("implement")]
    result = run(world)
    assert (result["status"], result.get("reason")) == ("stopped", "finished")
    assert world.github.pulls == {}
    assert world.tracker.issue.status_kind == "canceled"


def test_every_agent_turn_runs_in_a_new_sandbox_with_configured_settings():
    world = happy_world()
    run(world)
    threads = [c["kwargs"]["thread_key"] for c in world.agent_calls]
    assert len(set(threads)) == len(threads)
    by_role = {c["role"]: c["kwargs"] for c in world.agent_calls}
    assert by_role["planner"]["model"] == "gpt-6.1-sol"
    assert by_role["planner"]["harness"] == "codex"
    assert by_role["planner"]["reasoning"] == "high"
    assert by_role["risk"]["reasoning"] == "medium"
    planner = by_role["planner"]
    assert planner["message_id"] == planner["idempotency_key"]
    assert planner["thread_key"].startswith("mi_issue_forge-planner:ENG-1:")


def turn_sandbox_config(cfg: ForgeConfig) -> dict | None:
    kwargs = make_engine(World(), cfg)._agent_kwargs("planner", "plan")
    return kwargs.get("sandbox_config")


def test_agent_turn_sandbox_settings_are_only_set_when_configured():
    assert "sandbox_config" not in make_engine(World(), CFG)._agent_kwargs(
        "planner", "plan"
    )
    assert turn_sandbox_config(dataclasses.replace(CFG, skills_off=("a",))) == {
        "skill_overrides": {"a": "off"},
        "skill_overrides_mode": "merge",
    }
    assert turn_sandbox_config(
        dataclasses.replace(CFG, system_prompt_paths=("/srv/prompt.md",))
    ) == {"system_prompt_paths": ["/srv/prompt.md"]}
    assert turn_sandbox_config(
        dataclasses.replace(
            CFG,
            skills_off=("a", "b"),
            skills_mode="replace",
            system_prompt_paths=("/srv/prompt.md",),
        )
    ) == {
        "skill_overrides": {"a": "off", "b": "off"},
        "skill_overrides_mode": "replace",
        "system_prompt_paths": ["/srv/prompt.md"],
    }


def test_every_agent_turn_gets_the_same_sandbox_settings():
    cfg = dataclasses.replace(
        CFG, skills_off=("a",), skills_mode="replace", system_prompt_paths=("/p.md",)
    )
    world = happy_world()
    run(world, cfg)
    assert world.agent_calls
    for call in world.agent_calls:
        assert call["kwargs"]["sandbox_config"] == {
            "skill_overrides": {"a": "off"},
            "skill_overrides_mode": "replace",
            "system_prompt_paths": ["/p.md"],
        }


def test_one_implementer_turn_covers_every_repository():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("implement") == 1
    assert world.roles().count("review") == 1
    assert {(p["repo"], p["number"]) for p in result["pull_requests"]} == {
        ("acme/api", 1),
        ("acme/web", 2),
    }
    review = world.calls("review")[0]["text"]
    assert "Review target (acme/api, PR #1): `origin/main...HEAD`" in review
    assert (
        "Repository acme/web (PR #2): This diff is about 6 lines. Spawn about 2"
        in review
    )


def test_prompts_carry_no_identity_sentence_and_are_english():
    world = happy_world()
    run(world)
    for call in world.agent_calls:
        assert call["text"].startswith("Your role: ")
        assert "Centaur" not in call["text"]


# ----------------------------------------------------------------- start


def test_skip_label_after_grace_stops_silently():
    world = World()
    world.tracker.human_add(labels.SKIP)
    result = run(world)
    assert result == {
        "status": "skipped",
        "reason": "pixi_skip",
        "issue_id": "issue-uuid-1",
    }
    assert world.tracker.comments == []
    assert world.tracker.label_events == []


def test_issue_that_left_triage_during_grace_is_skipped():
    world = World(tracker=None)
    world.tracker = FakeTracker(
        world.clock, status_kind="unstarted", status_name="Todo"
    )
    assert run(world)["reason"] == "not_in_triage"


def test_newer_triage_entry_takes_over():
    world = World()
    assert run(world, triage_key="2025-12-31T00:00:00.000Z")["reason"] == "superseded"


def test_skip_label_during_the_run_stops_it():
    world = World()
    world.humans = {"plan": [lambda w: w.tracker.human_add(labels.SKIP)]}
    _stopped_by_skip(world)


def test_a_newer_run_marker_stops_this_run():
    world = World()

    def newer(w: World) -> None:
        w.tracker.comments.append(
            dataclasses.replace(
                w.tracker.comments[0],
                id="cx",
                body="x\n\n`mi-issue-forge-run:run-9999`",
            )
        )

    world.humans = {"plan": [newer]}
    assert run(world)["reason"] == "superseded"


def test_earlier_run_prs_are_closed_at_start():
    world = happy_world()
    world.github.pulls[("acme/api", 1)] = __import__("_mi_issue_forge_fakes").FakePull(
        "acme/api", 1, "mi-issue-forge/eng-1-old", "main"
    )
    world.github.pulls[("acme/web", 2)] = __import__("_mi_issue_forge_fakes").FakePull(
        "acme/web", 2, "feature/other", "main"
    )
    world.tracker.comments.append(
        dataclasses.replace(
            world.tracker.comment(None, "x"),
            body="PRs: https://github.com/acme/api/pull/1 https://github.com/acme/web/pull/2 "
            "https://github.com/acme/api/pull/1 https://github.com/acme/gone/pull/5",
        )
    )
    world.tracker.human_comment("see https://github.com/acme/api/pull/77")
    run(world)
    assert world.github.closed == [("acme/api", 1)]
    assert ("acme/api", "mi-issue-forge/eng-1-old") in world.github.deleted
    assert "Closed the open pull requests of an earlier Pixi run" in bodies(world)


@pytest.mark.parametrize("method", ["close_pull", "delete_branch"])
def test_closing_an_earlier_pr_survives_a_failure_after_github_closed_it(method):
    # GitHub closed the pull request, then a call failed: the close itself
    # (a timeout after GitHub acted) or the deletion of its branch. The retry
    # must still delete the branch and list the pull request.
    from _mi_issue_forge_fakes import FakePull

    from workflows.mi_issue_forge.github import GitHubError

    world = happy_world()
    old = "mi-issue-forge/eng-1-old"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, old, "main")
    world.tracker.comments.append(
        dataclasses.replace(
            world.tracker.comment(None, "x"),
            body="PRs: https://github.com/acme/api/pull/1",
        )
    )
    original = getattr(world.github, method)
    failures = {"left": 1}

    def fails_once(*args):
        # The close goes through on GitHub before it fails; the deletion
        # does not.
        result = original(*args) if method == "close_pull" else None
        if failures["left"] and args in (("acme/api", 1), ("acme/api", old)):
            failures["left"] -= 1
            raise GitHubError(504, "timeout")
        return original(*args) if result is None else result

    setattr(world.github, method, fails_once)
    assert run(world)["status"] == "merged"
    assert failures["left"] == 0
    assert ("acme/api", old) in world.github.deleted
    superseded = next(b for b in world.tracker.bodies() if "earlier Pixi run" in b)
    assert "https://github.com/acme/api/pull/1" in superseded
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


def _earlier_implementation_comment(
    world: World, branch: str, repos: list[str]
) -> None:
    """What an earlier run posted after its implementer turn (no PR links yet)."""
    pushes = [
        {"repo": repo, "branch": branch, "head_sha": "", "moved": False, "commits": []}
        for repo in repos
    ]
    body = M.change_summary(M.implement_title(), pushes, {})
    world.tracker.comments.append(
        dataclasses.replace(world.tracker.comment(None, "x"), body=body)
    )


def test_earlier_run_prs_without_a_link_are_found_by_their_branch():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    old = "mi-issue-forge/eng-1-old"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, old, "main")
    world.github.pulls[("acme/web", 2)] = FakePull("acme/web", 2, old, "main")
    _earlier_implementation_comment(world, old, ["acme/api", "acme/web", "acme/gone"])
    # A later change summary of the same run names the same branch again.
    _earlier_implementation_comment(world, old, ["acme/web"])
    # Only one PR link made it into a comment before the earlier run stopped.
    world.tracker.comments.append(
        dataclasses.replace(
            world.tracker.comment(None, "x"),
            body="PRs: https://github.com/acme/api/pull/1",
        )
    )
    assert run(world)["status"] == "merged"
    assert world.github.closed == [("acme/api", 1), ("acme/web", 2)]
    assert ("acme/api", old) in world.github.deleted
    assert ("acme/web", old) in world.github.deleted
    superseded = next(b for b in world.tracker.bodies() if "earlier Pixi run" in b)
    assert "https://github.com/acme/api/pull/1" in superseded
    assert "https://github.com/acme/web/pull/2" in superseded


def test_branch_search_leaves_the_runs_own_branch_open():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, BRANCH, "main")
    _earlier_implementation_comment(world, BRANCH, ["acme/api"])
    assert run(world)["status"] == "merged"
    assert world.github.closed == []


def test_cleanup_leaves_the_branches_of_an_issue_whose_key_extends_this_one():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    other = "mi-issue-forge/eng-12-ab12cd34"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, other, "main")
    world.github.pulls[("acme/web", 2)] = FakePull("acme/web", 2, other, "main")
    _earlier_implementation_comment(world, other, ["acme/api"])
    world.tracker.comments.append(
        dataclasses.replace(
            world.tracker.comment(None, "x"),
            body="PRs: https://github.com/acme/web/pull/2",
        )
    )
    assert run(world)["status"] == "merged"
    assert world.github.closed == []
    assert ("acme/api", other) not in world.github.deleted
    assert ("acme/web", other) not in world.github.deleted


def test_branch_search_reads_only_change_summaries():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    named = "mi-issue-forge/eng-1-ab12cd34"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, named, "main")
    # An agent's question refers to that branch in the push-block form.
    body = M.question(
        [f"Should I keep the change on\n**acme/api** — `{named}`\nor start over?"],
        "task0000old:input-1",
    )
    world.tracker.comments.append(
        dataclasses.replace(world.tracker.comment(None, "x"), body=body)
    )
    assert run(world)["status"] == "merged"
    assert world.github.closed == []
    assert ("acme/api", named) not in world.github.deleted


def test_an_earlier_runs_branch_without_a_pull_request_is_deleted():
    world = happy_world()
    orphan = "mi-issue-forge/eng-1-ab12cd34"
    _earlier_implementation_comment(world, orphan, ["acme/api", "acme/gone"])
    # Never touched: another issue's branch and this run's own branch.
    _earlier_implementation_comment(
        world, "mi-issue-forge/eng-12-ab12cd34", ["acme/api"]
    )
    _earlier_implementation_comment(world, BRANCH, ["acme/web"])
    assert run(world)["status"] == "merged"
    assert ("acme/api", orphan) in world.github.deleted
    # The branch search failed there, so nothing is known about the branch.
    assert ("acme/gone", orphan) not in world.github.deleted
    assert ("acme/api", "mi-issue-forge/eng-12-ab12cd34") not in world.github.deleted
    assert ("acme/web", BRANCH) not in world.github.deleted
    assert world.github.closed == []


def test_an_earlier_branch_with_a_closed_pull_request_is_kept():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    kept = "mi-issue-forge/eng-1-ab12cd34"
    world.github.pulls[("acme/api", 1)] = FakePull(
        "acme/api", 1, kept, "main", closed=True
    )
    _earlier_implementation_comment(world, kept, ["acme/api"])
    assert run(world)["status"] == "merged"
    assert ("acme/api", kept) not in world.github.deleted


def test_an_earlier_branch_with_a_merged_pull_request_is_kept():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    kept = "mi-issue-forge/eng-1-ab12cd34"
    world.github.pulls[("acme/api", 1)] = FakePull(
        "acme/api", 1, kept, "main", merged=True
    )
    _earlier_implementation_comment(world, kept, ["acme/api"])
    assert run(world)["status"] == "merged"
    assert ("acme/api", kept) not in world.github.deleted


def test_a_failed_pull_request_lookup_deletes_no_branch():
    from workflows.mi_issue_forge.github import GitHubError

    world = happy_world()
    orphan = "mi-issue-forge/eng-1-ab12cd34"
    _earlier_implementation_comment(world, orphan, ["acme/api"])

    def failing(repo, branch):
        raise GitHubError(500, "boom")

    world.github.any_pull_exists = failing
    assert run(world)["status"] == "merged"
    assert ("acme/api", orphan) not in world.github.deleted


def test_a_failed_branch_deletion_does_not_stop_the_run():
    from workflows.mi_issue_forge.github import GitHubError

    world = happy_world()
    orphan = "mi-issue-forge/eng-1-ab12cd34"
    _earlier_implementation_comment(world, orphan, ["acme/api"])
    delete = world.github.delete_branch

    def failing_delete(repo, branch):
        if branch == orphan:
            raise GitHubError(500, "boom")
        return delete(repo, branch)

    world.github.delete_branch = failing_delete
    assert run(world)["status"] == "merged"
    assert ("acme/api", orphan) not in world.github.deleted


def test_a_leftover_branch_of_the_old_prefix_is_neither_closed_nor_deleted():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()
    old = "pixi/eng-1-ab12cd34"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, old, "main")
    _earlier_implementation_comment(world, old, ["acme/api"])
    assert run(world)["status"] == "merged"
    assert world.github.closed == []
    assert ("acme/api", old) not in world.github.deleted


# ------------------------------------------------------------------ plan


def test_plan_check_rejection_runs_a_re_planner_in_a_new_sandbox():
    world = happy_world()
    fail = lambda w, t, k: {
        "verdict": "fail",
        "summary": "missing tests",
        "objections": [
            {
                "severity": "major",
                "text": "no test for Safari",
                "evidence": "plan.test_plan",
            },
            {"severity": "minor", "text": "name it better", "evidence": "plan.summary"},
        ],
    }
    world.responses["plan_check"] = [fail, lambda w, t, k: _pass()]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles()[:4] == ["planner", "plan_check", "re_planner", "plan_check"]
    replan = world.calls("re_planner")[0]["text"]
    major = "- O1: [major] no test for Safari (evidence: plan.test_plan)"
    minor = "- O2: [minor] name it better (evidence: plan.summary)"
    assert major in replan
    assert minor in replan
    assert replan.index(major) < replan.index(minor)
    assert "Answer exactly these ids in `responses`, each once: O1, O2." in replan
    assert "What changed since the previous plan" in bodies(world)
    assert "O1 (changed): done" in bodies(world)
    assert "O2 (changed): done" in bodies(world)


def test_replanner_requires_a_minor_response_but_accepts_no_change_needed():
    world = happy_world()
    world.responses["plan_check"] = [
        lambda w, t, k: {
            "verdict": "fail",
            "summary": "missing tests",
            "objections": [
                {"severity": "major", "text": "missing test", "evidence": "plan.test_plan"},
                {"severity": "minor", "text": "name it better", "evidence": "plan.summary"},
            ],
        },
        lambda w, t, k: _pass(),
    ]
    major_response = {"request": "O1", "outcome": "changed", "response": "test added"}
    minor_response = {
        "request": "O2",
        "outcome": "no_change_needed",
        "response": "The current name already describes the behavior.",
    }
    world.responses["re_planner"] = [
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [major_response],
        },
    ]
    world.responses["re_planner.repair"] = [
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [major_response, minor_response],
        },
    ]

    assert run(world)["status"] == "merged"
    calls = world.calls("re_planner")
    assert len(calls) == 2
    replan = calls[0]["text"]
    assert replan.index("O1: [major] missing test") < replan.index(
        "O2: [minor] name it better"
    )
    assert "Answer exactly these ids in `responses`, each once: O1, O2." in replan
    assert calls[1]["step"] == "replan.repair"
    assert "responses: no response for O2" in calls[1]["text"]
    assert "responses: the valid ids are O1, O2" in calls[1]["text"]
    assert (
        "O2 (no_change_needed): The current name already describes the behavior."
        in bodies(world)
    )


def _pass() -> dict:
    return {"verdict": "pass", "summary": "ok", "objections": []}


def test_plan_check_verdict_comes_from_the_objections_not_the_agent():
    world = happy_world()
    passes_with_a_major = lambda w, t, k: {
        "verdict": "pass",
        "summary": "looks fine",
        "objections": [
            {
                "severity": "major",
                "text": "The plan does not handle an empty order list.",
                "evidence": "plan.test_plan",
            }
        ],
    }
    world.responses["plan_check"] = [passes_with_a_major, lambda w, t, k: _pass()]
    assert run(world)["status"] == "merged"
    steps = [c["step"] for c in world.agent_calls if c["role"] == "plan_check"]
    assert "plancheck.repair" not in steps
    assert world.roles()[:4] == ["planner", "plan_check", "re_planner", "plan_check"]
    replan = world.calls("re_planner")[0]["text"]
    assert "- O1: [major] The plan does not handle an empty order list." in replan


def test_plan_check_failing_every_round_marks_the_plan_for_the_human():
    world = happy_world()
    fail = lambda w, t, k: {
        "verdict": "fail",
        "summary": "no",
        "objections": [{"severity": "blocker", "text": "wrong repo", "evidence": "x"}],
    }
    world.responses["plan_check"] = [fail]
    seen: list[list[str]] = []
    world.humans["plan"] = [
        lambda w: (seen.append(list(w.tracker.label_names)), approve_plan(w))
    ]
    result = run(world, dataclasses.replace(CFG, plan_max_rounds=3))
    assert result["status"] == "merged"
    assert world.roles().count("plan_check") == 3
    assert labels.PLAN_CHECK_FAILED in seen[0]
    assert labels.PLAN_CHECK_FAILED not in world.tracker.label_names
    assert "rejected the plan in all 3 rounds" in bodies(world)


def test_plan_check_round_budget_restarts_at_each_gate():
    world = happy_world()
    world.responses["plan_check"] = [lambda w, t, k: {
        "verdict": "fail",
        "summary": "no",
        "objections": [{"severity": "blocker", "text": "wrong repo", "evidence": "x"}],
    }]
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Extend the users table instead."),
        approve_plan,
    ]
    result = run(world, dataclasses.replace(CFG, plan_max_rounds=3))
    assert result["status"] == "merged"
    roles = world.roles()
    assert roles[:12] == [
        "planner", "plan_check", "re_planner", "plan_check", "re_planner",
        "plan_check", "re_planner", "plan_check", "re_planner", "plan_check",
        "re_planner", "plan_check",
    ]
    assert roles.count("plan_check") == 6
    assert roles[6:roles.index("implement")].count("plan_check") == 3
    plans = [body for body in world.tracker.bodies() if body.startswith("📝 **Plan**")]
    assert len(plans) == 2
    assert len([body for body in plans if "rejected the plan in all 3 rounds" in body]) == 2


def test_plan_changes_go_to_a_re_planner_that_must_follow_people():
    world = happy_world()
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Extend the users table instead."),
        approve_plan,
    ]
    refuse = lambda w, t, k: {
        **default_plan(["acme/api"]),
        "responses": [
            {"request": "H1", "outcome": "no_change_needed", "response": "no"}
        ],
    }
    world.responses["re_planner"] = [refuse]
    result = run(world)
    assert result["status"] == "merged"
    replans = [c for c in world.agent_calls if c["role"] == "re_planner"]
    assert "- H1: Ada: Extend the users table instead." in replans[0]["text"]
    # The refusal failed the check and was repaired in the same sandbox.
    assert replans[1]["step"] == "replan.repair"
    assert replans[1]["kwargs"]["thread_key"] == replans[0]["kwargs"]["thread_key"]
    assert "H1 is a request of people" in replans[1]["text"]
    assert world.waits[:2] == ["plan-1", "plan-2"]


def test_replanner_schema_error_repair_lists_round_ids():
    world = happy_world()
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Use the API."), approve_plan
    ]
    world.responses["re_planner"] = [
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [
                {"request": "Reviewer item 1", "outcome": "changed", "response": "done"}
            ],
        }
    ]
    run(world)
    calls = world.calls("re_planner")
    assert "Answer exactly these ids in `responses`, each once: H1." in calls[0]["text"]
    assert '"request": "one of: H1"' in calls[0]["text"]
    assert calls[1]["text"].count("responses: the valid ids are H1") == 1


def test_replanner_unknown_id_repair_lists_round_ids():
    world = happy_world()
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Use the API."), approve_plan
    ]
    world.responses["re_planner"] = [
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [{"request": "H2", "outcome": "changed", "response": "done"}],
        }
    ]
    run(world)
    repair = world.calls("re_planner")[1]["text"]
    assert "responses: unknown ids H2" in repair
    assert repair.count("responses: the valid ids are H1") == 1


def test_replanner_unknown_human_id_after_plan_check():
    world = happy_world()
    world.responses["plan_check"] = [
        lambda w, t, k: {
            "verdict": "fail",
            "summary": "missing tests",
            "objections": [
                {"severity": "major", "text": "missing test", "evidence": "plan.test_plan"}
            ],
        },
        lambda w, t, k: _pass(),
    ]
    world.responses["re_planner"] = [
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [
                {"request": "O1", "outcome": "changed", "response": "done"},
                {"request": "H2", "outcome": "no_change_needed", "response": "no"},
            ],
        }
    ]
    run(world)
    repair = world.calls("re_planner")[1]["text"]
    assert "responses: unknown ids H2" in repair
    assert repair.count("responses: the valid ids are O1") == 1
    assert "H2 is a request of people" not in repair


def test_plan_changes_without_a_comment_wait_for_one():
    world = happy_world()
    world.humans["plan"] = [
        lambda w: w.tracker.human_add(labels.PLAN_CHANGES),
        approve_plan,
    ]
    world.humans["comment"] = [lambda w: w.tracker.human_comment("Use the new API.")]
    run(world)
    assert "comment-1" in world.waits
    assert "Ada: Use the new API." in world.calls("re_planner")[0]["text"]


def test_repeated_plan_change_requests_produce_new_plans():
    world = happy_world()
    requests = [f"Adjust the plan {i}." for i in range(1, 5)]
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, request) for request in requests
    ] + [approve_plan]
    result = run(world)
    assert result["status"] == "merged"
    replans = world.calls("re_planner")
    assert len(replans) == len(requests)
    assert world.roles()[: 2 * len(requests) + 2] == (
        ["planner"] + ["plan_check", "re_planner"] * len(requests) + ["plan_check"]
    )
    assert sum(w.startswith("plan-") for w in world.waits) == len(requests) + 1
    plans = [body for body in world.tracker.bodies() if body.startswith("📝 **Plan**")]
    assert len(plans) == len(requests) + 1
    assert "What changed since the previous plan" not in plans[0]
    assert all("What changed since the previous plan" in plan for plan in plans[1:])
    for request, replan in zip(requests, replans):
        assert request in replan["text"]
    assert ("add", labels.NEEDS_HUMAN) not in world.tracker.label_events
    assert "implement" in world.roles()


def test_planner_question_asks_for_input_and_feeds_the_answer_back():
    world = happy_world()
    question = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which Safari version?"],
    }
    world.responses["planner"] = [question, lambda w, t, k: default_plan(["acme/api"])]
    world.humans["input"] = [answer("Safari 17.")]
    run(world)
    assert world.waits[0] == "input-1"
    assert "Which Safari version?" in bodies(world)
    assert (
        "Answers from people to your earlier questions:\n- Ada: Safari 17."
        in (world.calls("planner")[1]["text"])
    )


def test_a_question_answered_without_a_comment_asks_for_one_and_puts_the_label_back():
    world = happy_world()
    question = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which Safari version?"],
    }
    world.responses["planner"] = [question, lambda w, t, k: default_plan(["acme/api"])]
    label_back: list[bool] = []

    def remove_without_a_comment(w: World) -> None:
        w.tracker.human_remove(labels.NEEDS_INPUT)

    def write_and_remove(w: World) -> None:
        label_back.append(labels.NEEDS_INPUT in w.tracker.label_names)
        w.tracker.human_comment("Safari 17.")
        w.tracker.human_remove(labels.NEEDS_INPUT)

    world.humans["input"] = [remove_without_a_comment, write_and_remove]
    assert run(world)["status"] == "merged"
    assert world.waits[:2] == ["input-1", "input-2"]
    assert label_back == [True]  # the label went back on for the new gate
    assert bodies(world).count(M.answer_request("x").split("\n")[0]) == 1
    assert len(world.calls("planner")) == 2
    assert (
        "Answers from people to your earlier questions:\n- Ada: Safari 17."
        in world.calls("planner")[1]["text"]
    )


def test_a_question_answered_without_a_comment_asks_again_and_again():
    world = happy_world()
    question = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which Safari version?"],
    }
    world.responses["planner"] = [question, lambda w, t, k: default_plan(["acme/api"])]

    def remove_without_a_comment(w: World) -> None:
        w.tracker.human_remove(labels.NEEDS_INPUT)

    def write_and_remove(w: World) -> None:
        w.tracker.human_comment("Safari 17.")
        w.tracker.human_remove(labels.NEEDS_INPUT)

    world.humans["input"] = [
        remove_without_a_comment,
        remove_without_a_comment,
        write_and_remove,
    ]
    assert run(world)["status"] == "merged"
    assert world.waits[:3] == ["input-1", "input-2", "input-3"]
    assert bodies(world).count(M.answer_request("x").split("\n")[0]) == 2


def test_a_closed_issue_gets_no_label_back_and_no_answer_request():
    # The person removes the label and closes the issue at the same moment:
    # the run ends before it puts the label back or asks for a comment on the
    # closed issue.
    world = happy_world()
    question = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which Safari version?"],
    }
    world.responses["planner"] = [question, lambda w, t, k: default_plan(["acme/api"])]
    list_comments = world.tracker.list_comments
    armed = [False]

    def remove_and_arm(w: World) -> None:
        w.tracker.human_remove(labels.NEEDS_INPUT)
        armed[0] = True

    def list_and_close(issue):
        if armed[0]:
            armed[0] = False
            world.tracker.issue = dataclasses.replace(
                world.tracker.issue, status_kind="canceled", status_name="Canceled"
            )
        return list_comments(issue)

    world.humans["input"] = [remove_and_arm]
    world.tracker.list_comments = list_and_close
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert labels.NEEDS_INPUT not in world.tracker.label_names
    assert M.answer_request("x").split("\n")[0] not in bodies(world)


def test_unreachable_repository_is_asked_about():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/missing"]),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["input"] = [answer("Use acme/api.")]
    run(world)
    assert (
        "I cannot reach repository acme/missing from the plan "
        "(GitHub API 404: Not Found). Which repository should I use?"
    ) in bodies(world)


def test_re_planner_question_is_answered_and_asked_again():
    world = happy_world()
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Add a flag."),
        approve_plan,
    ]
    ask = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which flag name?"],
        "responses": [],
    }
    world.responses["re_planner"] = [
        ask,
        lambda w, t, k: {
            **default_plan(["acme/api"]),
            "responses": [
                {"request": "H1", "outcome": "changed", "response": "flag added"}
            ],
        },
    ]
    world.humans["input"] = [answer("safari_fix")]
    assert run(world)["status"] == "merged"
    assert "Ada: safari_fix" in world.calls("re_planner")[1]["text"]


def test_re_planner_may_ask_about_a_request_of_people_before_following_it():
    world = happy_world()
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Extend the users table instead."),
        approve_plan,
    ]
    ask = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Altering users locks the table during the migration. OK?"],
        "responses": [
            {
                "request": "H1",
                "outcome": "no_change_needed",
                "response": "asking first: the migration would lock users",
            }
        ],
    }
    follow = lambda w, t, k: {
        **default_plan(["acme/api"]),
        "responses": [
            {"request": "H1", "outcome": "changed", "response": "users extended"}
        ],
    }
    world.responses["re_planner"] = [ask, follow]
    world.humans["input"] = [answer("Yes, lock it.")]
    assert run(world)["status"] == "merged"
    steps = [c["step"] for c in world.agent_calls if c["role"] == "re_planner"]
    assert steps == ["replan", "replan"]
    assert "Altering users locks the table during the migration. OK?" in bodies(world)
    assert world.waits[:3] == ["plan-1", "input-1", "plan-2"]
    assert "Ada: Yes, lock it." in world.calls("re_planner")[1]["text"]


# ------------------------------------------------------- answers and sandboxes


def test_review_answer_ending_with_an_array_gets_a_precise_repair_message():
    world = happy_world()
    array = (
        "Findings:\n```json\n"
        '[{"file": "api/orders.py", "line": 3, "summary": "missing await"}]\n```'
    )
    world.responses["review"] = [lambda w, t, k: array]
    world.responses["review.repair"] = [
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)])
    ]
    assert run(world)["status"] == "merged"
    repair = next(c for c in world.agent_calls if c["step"] == "review.repair")
    assert (
        "- (root): the final JSON block is an array; reply with one JSON object "
        "that matches the schema" in repair["text"]
    )
    assert "status: Field required" not in repair["text"]


def test_review_answer_ending_with_a_broken_array_gets_the_array_message():
    world = happy_world()
    broken = (
        "Findings:\n```json\n"
        '[{"file": "a.ts", "line": 3, "summary": "missing await"}, {broken}]\n'
    )
    world.responses["review"] = [lambda w, t, k: broken]
    world.responses["review.repair"] = [
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)])
    ]
    assert run(world)["status"] == "merged"
    repair = next(c for c in world.agent_calls if c["step"] == "review.repair")
    assert "- (root): the final JSON block is an array" in repair["text"]
    assert "status: Field required" not in repair["text"]


def test_review_answer_ending_with_an_unfenced_broken_array_gets_the_array_message():
    world = happy_world()
    broken = (
        'Findings:\n[{"file": "a.ts", "line": 3, "summary": "missing await"}, {broken}]'
    )
    world.responses["review"] = [lambda w, t, k: broken]
    world.responses["review.repair"] = [
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)])
    ]
    assert run(world)["status"] == "merged"
    repair = next(c for c in world.agent_calls if c["step"] == "review.repair")
    assert "- (root): the final JSON block is an array" in repair["text"]
    assert "status: Field required" not in repair["text"]


def test_invalid_answer_is_repaired_once_in_the_same_sandbox():
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: {"status": "plan"}]
    world.responses["planner.repair"] = [lambda w, t, k: default_plan(["acme/api"])]
    assert run(world)["status"] == "merged"
    first, repair = world.calls("planner")[:2]
    assert repair["step"] == "plan.repair"
    assert repair["kwargs"]["thread_key"] == first["kwargs"]["thread_key"]
    assert "Your previous answer did not pass the workflow's check:" in repair["text"]
    assert "the valid ids are" not in repair["text"]
    assert "- questions: Field required" in repair["text"]
    # The previous answer travels along: a cleaned-up sandbox has lost it.
    assert '"status": "plan"' in repair["text"]
    assert "-----BEGIN PREVIOUS ANSWER-----" in repair["text"]


def test_a_deeply_nested_answer_gets_a_repair_turn():
    world = happy_world()
    deep = '```json\n{"a": ' + "[" * 10000 + "]" * 10000 + "}\n```"
    world.responses["planner"] = [lambda w, t, k: deep]
    world.responses["planner.repair"] = [lambda w, t, k: default_plan(["acme/api"])]
    assert run(world)["status"] == "merged"
    repair = world.calls("planner")[1]
    assert repair["step"] == "plan.repair"
    assert "the answer has no JSON object" in repair["text"]


def test_answer_without_json_and_failed_repair_ask_a_person_then_start_fresh():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: "no json at all",
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.responses["planner.repair"] = [lambda w, t, k: "still nothing"]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    calls = world.calls("planner")
    assert [c["step"] for c in calls] == ["plan", "plan.repair", "plan"]
    assert calls[2]["kwargs"]["thread_key"] != calls[0]["kwargs"]["thread_key"]
    assert "failed the check twice" in bodies(world)
    assert "the answer has no JSON object" in bodies(world)


def test_a_failed_repair_turn_asks_a_person():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: "nope",
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.responses["planner.repair"] = [lambda w, t, k: RuntimeError("sandbox died")]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "RuntimeError: sandbox died" in bodies(world)


def test_a_failed_turn_is_retried_once_in_a_new_sandbox():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("boom"),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    assert run(world)["status"] == "merged"
    first, retry = world.calls("planner")[:2]
    assert retry["step"] == "plan.retry"
    assert retry["kwargs"]["thread_key"] != first["kwargs"]["thread_key"]


def test_two_failed_turns_ask_a_person():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("boom"),
        lambda w, t, k: RuntimeError("boom again"),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “plan”" in bodies(world)


# ------------------------------------------------------------------ UI changes


def ui_plan(kind: str = "interaction", before: bool = True) -> dict:
    plan = default_plan(["acme/api"])
    plan["ui"] = {
        "touches_ui": True,
        "kind": kind,
        "before_recording": before,
        "reason": "the login form changes" if before else "a new menu item",
    }
    return plan


def ui_world(
    kind: str = "interaction", before: bool = True, verification=None
) -> World:
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: ui_plan(kind, before)]
    moments = ["before", "after"] if before else ["after"]
    video = "video" if kind == "interaction" else "screenshot"
    check = verification or ui_verification([recording(m, video) for m in moments])
    world.responses["implement"] = [
        lambda w, t, k: change_answer(push_all(w, t), ui_verification=check)
    ]
    return world


def recordings_comment(world: World) -> str:
    return next(b for b in world.tracker.bodies() if b.startswith("🎬"))


def test_a_ui_interaction_needs_a_browser_test_and_videos_before_and_after():
    world = ui_world()
    assert run(world)["status"] == "merged"
    prompt = world.calls("implement")[0]["text"]
    assert "A browser test is mandatory" in prompt
    assert "a video" in prompt
    assert "Before you change anything, record the current behaviour" in prompt
    assert (
        "- Upload every recording with `linear upload <path> --json`. It prints JSON; "
        "put its `asset_url` value (https://uploads.linear.app/...) into "
        "`ui_verification.recordings`, never a local path. Uploading recordings this "
        "way is allowed: the rule above forbids comments, reviews, reactions, pull "
        "request actions, labels and status changes, not uploads."
    ) in prompt
    assert (
        '"url": "the asset_url value `linear upload <path> --json` printed"' in prompt
    )
    assert '"ui_verification"' in prompt
    text = recordings_comment(world)
    assert (
        "Before the fix: [video](https://uploads.linear.app/ws-1/before.webm)" in text
    )
    assert "After the fix: [video](https://uploads.linear.app/ws-1/after.webm)" in text
    assert "Browser test: done — clicked the login button" in text
    assert "Missing UI verification" not in bodies(world)


def test_a_ui_interaction_accepts_screenshots_next_to_the_video():
    world = ui_world(
        verification=ui_verification(
            [
                recording("before", "video"),
                recording("after", "video"),
                recording("after", "screenshot"),
            ]
        )
    )
    assert run(world)["status"] == "merged"
    assert len(world.calls("implement")) == 1
    assert (
        "; screenshots may be added next to the video"
        in world.calls("implement")[0]["text"]
    )


def test_a_new_ui_element_needs_no_before_recording_and_screenshots_show_inline():
    world = ui_world(kind="static", before=False)
    assert run(world)["status"] == "merged"
    prompt = world.calls("implement")[0]["text"]
    assert "a screenshot" in prompt
    assert "No before recording is needed: a new menu item." in prompt
    text = recordings_comment(world)
    assert (
        "After the fix:\n![after the fix](https://uploads.linear.app/ws-1/after.png)"
        in text
    )
    assert "Before the fix" not in text


def test_a_video_in_the_description_counts_as_the_before_recording():
    world = ui_world(verification=ui_verification([recording("after")]))
    issue = world.tracker.issue
    world.tracker.issue = dataclasses.replace(
        issue, description=issue.description + "\nSee https://cdn.example/bug.mp4?x=1"
    )
    assert run(world)["status"] == "merged"
    prompt = world.calls("implement")[0]["text"]
    assert "the issue already has a video of the current behaviour" in prompt
    assert "https://cdn.example/bug.mp4?x=1" in prompt
    text = recordings_comment(world)
    assert (
        "Before the fix (from the issue): [video](https://cdn.example/bug.mp4?x=1)"
        in text
    )


def test_a_video_attachment_counts_as_the_before_recording():
    world = ui_world(verification=ui_verification([recording("after")]))
    issue = world.tracker.issue
    world.tracker.issue = dataclasses.replace(
        issue,
        attachments=(
            *issue.attachments,
            {"title": "safari.mov", "url": "https://uploads.linear.app/ws-1/a1"},
        ),
    )
    assert run(world)["status"] == "merged"
    text = recordings_comment(world)
    assert (
        "Before the fix (from the issue): [video](https://uploads.linear.app/ws-1/a1)"
        in text
    )


def test_a_missing_recording_goes_on_and_heads_the_gate_2_comment():
    world = ui_world(
        verification=ui_verification(
            [recording("after")],
            missing=[
                {"what": "before", "reason": "the old page crashed in the browser"}
            ],
        )
    )
    world.humans = {"plan": [approve_plan], "review": [approve_review]}
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    gate = gate_2_comment(world)
    assert gate.splitlines()[0] == (
        "⚠️ Missing UI verification: the before recording (the old page crashed in "
        "the browser)."
    )
    assert "Missing: the before recording (the old page crashed in the browser)" in (
        recordings_comment(world)
    )
    assert "UI verification is missing: the before recording" in bodies(world)


def test_a_browser_test_that_was_not_run_is_named_first_at_gate_2():
    world = ui_world(
        verification=ui_verification(
            [recording("before"), recording("after")],
            missing=[{"what": "browser_test", "reason": "no browser in the sandbox"}],
            browser_test="not_done",
        )
    )
    assert run(world)["status"] == "merged"
    assert gate_2_comment(world).splitlines()[0] == (
        "⚠️ Missing UI verification: the browser test (no browser in the sandbox)."
    )


def test_an_incomplete_ui_verification_gets_a_repair_turn():
    cases = {
        "ui_verification: the plan changes the UI; report the browser test and the recordings": None,
        "ui_verification: no after recording; record it or say in missing why not": ui_verification(
            [recording("before")]
        ),
        "ui_verification: an interaction needs a video, not a screenshot (after)": ui_verification(
            [recording("before"), recording("after", "screenshot")]
        ),
        "ui_verification: the browser test was not done; say in missing why not": ui_verification(
            [recording("before"), recording("after")], browser_test="not_done"
        ),
    }
    for error, check in cases.items():
        world = happy_world()
        world.responses["planner"] = [lambda w, t, k: ui_plan()]
        extra = {} if check is None else {"ui_verification": check}
        world.responses["implement"] = [
            lambda w, t, k, extra=extra: change_answer(push_all(w, t), **extra),
            lambda w, t, k: change_answer(
                push_all(w, t),
                ui_verification=ui_verification(
                    [recording("before"), recording("after")]
                ),
            ),
        ]
        world.responses["implement.repair"] = [
            lambda w, t, k: change_answer(
                [repo_entry(r, b, w.github.branches[(r, b)]) for r, b in scope_of(t)],
                ui_verification=ui_verification(
                    [recording("before"), recording("after")]
                ),
            )
        ]
        assert run(world)["status"] == "merged", error
        repair = world.calls("implement")[1]
        assert repair["step"] == "impl.repair"
        assert error in repair["text"], repair["text"][:600]


def test_a_recording_must_be_a_linear_upload():
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: ui_plan(before=False)]
    local = {**recording("after"), "url": "/home/agent/after.webm"}
    world.responses["implement"] = [
        lambda w, t, k: change_answer(
            push_all(w, t), ui_verification=ui_verification([local])
        )
    ]
    world.responses["implement.repair"] = [
        lambda w, t, k: change_answer(
            [repo_entry(r, b, w.github.branches[(r, b)]) for r, b in scope_of(t)],
            ui_verification=ui_verification([recording("after")]),
        )
    ]
    assert run(world)["status"] == "merged"
    assert "ui_verification.recordings.0.url" in world.calls("implement")[1]["text"]


def test_a_change_without_ui_has_no_ui_block_and_no_recordings_comment():
    world = happy_world()
    assert run(world)["status"] == "merged"
    assert "browser test" not in world.calls("implement")[0]["text"]
    assert not any(b.startswith("🎬") for b in world.tracker.bodies())


def test_the_plan_comment_says_whether_the_ui_changes():
    world = ui_world()
    run(world)
    plan = next(b for b in world.tracker.bodies() if b.startswith("📝"))
    assert (
        "**UI**\nThe change touches the UI (interaction: a video before and after the "
        "fix). the login form changes" in plan
    )
    world = happy_world()
    run(world)
    plan = next(b for b in world.tracker.bodies() if b.startswith("📝"))
    assert "**UI**\nThe change does not touch the UI." in plan


# ------------------------------------------------------------ provider errors

OVERLOADED = TurnError(
    'API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}'
)


def provider_sleeps(world: World) -> list[str]:
    return [name for name in world.sleeps if ":provider." in name]


def test_a_provider_error_waits_and_continues_in_the_same_sandbox():
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: OVERLOADED, DEFAULTS["planner"]]
    before = world.now
    assert run(world)["status"] == "merged"
    first, going_on = world.calls("planner")[:2]
    assert going_on["step"] == "plan.continue1"
    assert going_on["kwargs"]["thread_key"] == first["kwargs"]["thread_key"]
    assert "error at the model provider (the model is at capacity)" in going_on["text"]
    assert "Your role: PLANNER" not in going_on["text"]
    assert provider_sleeps(world) == [world.sleeps[1]]
    assert world.now - before >= 30
    assert "Technical failure" not in bodies(world)


def test_a_provider_error_backs_off_from_30_seconds():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: TurnError(
            "stream disconnected", error_code="responseStreamDisconnected"
        ),
        lambda w, t, k: TurnError("", error_code="internalServerError"),
        DEFAULTS["planner"],
    ]
    durations = []
    world.on_sleep = lambda w, name: durations.append(name)
    ctx = FakeContext(world)
    seconds: list[int] = []
    sleep = ctx.sleep

    async def timed(name: str, secs: int) -> None:
        if ":provider." in name:
            seconds.append(secs)
        await sleep(name, secs)

    ctx.sleep = timed  # type: ignore[method-assign]
    assert run(world, CFG, ctx)["status"] == "merged"
    assert seconds == [30, 60]
    steps = [c["step"] for c in world.calls("planner")]
    assert steps[:3] == ["plan", "plan.continue1", "plan.continue2"]


def test_a_provider_error_waits_until_the_reset_it_gives():
    world = happy_world()
    world.now = 1_780_000_000.0
    world.responses["planner"] = [
        lambda w, t, k: TurnError(f"Claude AI usage limit reached|{int(w.now) + 400}"),
        DEFAULTS["planner"],
    ]
    ctx = FakeContext(world)
    seconds: list[int] = []
    sleep = ctx.sleep

    async def timed(name: str, secs: int) -> None:
        if ":provider." in name:
            seconds.append(secs)
        await sleep(name, secs)

    ctx.sleep = timed  # type: ignore[method-assign]
    assert run(world, CFG, ctx)["status"] == "merged"
    assert len(seconds) == 1 and 395 <= seconds[0] <= 400


def provider_seconds(world: World) -> tuple[FakeContext, list[int]]:
    ctx = FakeContext(world)
    seconds: list[int] = []
    sleep = ctx.sleep

    async def timed(name: str, secs: int) -> None:
        if ":provider." in name:
            seconds.append(secs)
        await sleep(name, secs)

    ctx.sleep = timed  # type: ignore[method-assign]
    return ctx, seconds


def test_the_15_minutes_are_for_the_whole_turn_with_its_retry():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: OVERLOADED,
        lambda w, t, k: RuntimeError("sandbox died"),
        *[lambda w, t, k: OVERLOADED] * 5,
        DEFAULTS["planner"],
    ]
    world.humans["human"] = [resolve_human()]
    ctx, seconds = provider_seconds(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    assert seconds == [30, 60, 120, 240, 450]
    assert sum(seconds) == 900
    assert "The model provider stopped step “plan”" in bodies(world)


def test_a_reset_within_seconds_still_waits_30_seconds():
    world = happy_world()
    world.now = 1_780_000_000.0
    world.responses["planner"] = [
        lambda w, t, k: TurnError(f"Claude AI usage limit reached|{int(w.now) + 1}"),
        DEFAULTS["planner"],
    ]
    ctx, seconds = provider_seconds(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    assert seconds == [30]


def test_a_near_reset_is_waited_for_with_less_than_30_seconds_of_the_budget_left():
    world = happy_world()
    world.now = 1_780_000_000.0
    world.responses["planner"] = [
        lambda w, t, k: TurnError(f"Claude AI usage limit reached|{int(w.now) + 875}"),
        lambda w, t, k: TurnError(f"Claude AI usage limit reached|{int(w.now) + 10}"),
        DEFAULTS["planner"],
    ]
    ctx, seconds = provider_seconds(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    # 25 seconds are left of the 15 minutes: the reset in 10 s is within them.
    assert seconds == [875, 25]
    assert "The model provider stopped" not in bodies(world)


def test_a_reset_already_past_backs_off_instead_of_looping():
    world = happy_world()
    world.now = 1_780_000_000.0
    past = lambda w, t, k: TurnError(f"Claude AI usage limit reached|{int(w.now) - 60}")
    world.responses["planner"] = [past] * 6 + [DEFAULTS["planner"]]
    ctx = FakeContext(world)
    seconds: list[int] = []
    sleep = ctx.sleep

    async def timed(name: str, secs: int) -> None:
        if ":provider." in name:
            seconds.append(secs)
        await sleep(name, secs)

    ctx.sleep = timed  # type: ignore[method-assign]
    world.humans["human"] = [resolve_human()]
    assert run(world, CFG, ctx)["status"] == "merged"
    assert seconds == [30, 60, 120, 240, 450]
    assert "The model provider stopped step “plan”" in bodies(world)
    assert (
        "The usage limit was reached. The reset time the error gave "
        "(2026-05-28 20:50 UTC) has already passed, and Pixi waited 15 minutes in vain."
    ) in bodies(world)
    assert "It resets at" not in bodies(world)


def test_a_reset_beyond_15_minutes_asks_a_person_with_the_reset_time():
    world = happy_world()
    reset = 1_780_000_000  # 2026-05-28 20:26:40 UTC
    world.now = reset - 3 * 3600
    world.responses["planner"] = [
        lambda w, t, k: TurnError(f"Claude AI usage limit reached|{reset}"),
        DEFAULTS["planner"],
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert provider_sleeps(world) == []
    text = bodies(world)
    assert "The model provider stopped step “plan”" in text
    assert "The usage limit was reached. It resets at 2026-05-28 20:26 UTC." in text
    retry = world.calls("planner")[1]
    assert retry["step"] == "plan"
    assert (
        retry["kwargs"]["thread_key"]
        != world.calls("planner")[0]["kwargs"]["thread_key"]
    )


def test_a_provider_error_that_outlasts_15_minutes_asks_a_person():
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: OVERLOADED] * 6 + [
        DEFAULTS["planner"]
    ]
    ctx = FakeContext(world)
    seconds: list[int] = []
    sleep = ctx.sleep

    async def timed(name: str, secs: int) -> None:
        if ":provider." in name:
            seconds.append(secs)
        await sleep(name, secs)

    ctx.sleep = timed  # type: ignore[method-assign]
    world.humans["human"] = [resolve_human()]
    assert run(world, CFG, ctx)["status"] == "merged"
    assert seconds == [30, 60, 120, 240, 450]
    assert sum(seconds) == 900
    assert "The model is at capacity. The error gave no reset time" in bodies(world)


def test_other_failed_turns_still_retry_once_in_a_new_sandbox():
    for error in (
        TurnError("execution reached its 2 h limit", reason="max_duration"),
        TurnError("prompt exceeds the context window of this model"),
        TurnError('{"type":"error","error":{"message":"bad"},"status":400}'),
        RuntimeError("sandbox could not start"),
    ):
        world = happy_world()
        world.responses["planner"] = [lambda w, t, k, e=error: e, DEFAULTS["planner"]]
        assert run(world)["status"] == "merged"
        first, retry = world.calls("planner")[:2]
        assert retry["step"] == "plan.retry"
        assert retry["kwargs"]["thread_key"] != first["kwargs"]["thread_key"]
        assert provider_sleeps(world) == []


def test_a_provider_error_in_the_repair_turn_waits_and_continues():
    world = happy_world()
    world.responses["planner"] = [lambda w, t, k: "no json", DEFAULTS["planner"]]
    world.responses["planner.repair"] = [lambda w, t, k: OVERLOADED]
    seen = []
    agent = world.agent

    def watched(text, kwargs):
        seen.append(kwargs["metadata"]["forge_step"])
        return agent(text, kwargs)

    world.agent = watched  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert seen[:3] == ["plan", "plan.repair", "plan.repair.continue1"]


def test_a_far_reset_in_the_repair_turn_asks_a_person():
    world = happy_world()
    world.now = 1_780_000_000.0
    world.responses["planner"] = [lambda w, t, k: "no json", DEFAULTS["planner"]]
    world.responses["planner.repair"] = [
        lambda w, t, k: TurnError("Rate limit hit. Please try again in 2 hours.")
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "The model provider stopped step “plan”" in bodies(world)
    assert "The usage limit was reached. It resets at 2026-05-28" in bodies(world)


def test_a_turn_failure_checkpointed_before_this_version_still_counts():
    world = happy_world()
    ctx = FakeContext(world)
    step = ctx.step
    old = {"done": False}

    async def replayed(name: str, fn):
        if name.endswith(":agent.plan") and not old["done"]:
            old["done"] = True
            ctx._claim(name)
            return {"ok": False, "error": "RuntimeError: boom"}
        return await step(name, fn)

    ctx.step = replayed  # type: ignore[method-assign]
    assert run(world, CFG, ctx)["status"] == "merged"
    assert world.calls("planner")[0]["step"] == "plan.retry"


# ------------------------------------------------------------ pixi-working


def watch_working(world: World) -> list[tuple[str, bool]]:
    """(step, pixi-working on the issue) at the moment each agent turn starts."""
    seen: list[tuple[str, bool]] = []
    agent = world.agent

    def watched(text: str, kwargs: dict) -> dict:
        on = labels.WORKING in world.tracker.label_names
        seen.append((kwargs["metadata"]["forge_step"], on))
        return agent(text, kwargs)

    world.agent = watched  # type: ignore[method-assign]
    return seen


def working_events(world: World) -> list[str]:
    return [a for a, name in world.tracker.label_events if name == labels.WORKING]


def test_pixi_working_is_on_for_the_whole_run_except_at_the_human_gates():
    # On from the start comment to the end, also while CI runs; off while a
    # human-gate label is out (Gate 1, Gate 2) and on again when the run goes on.
    world = happy_world()
    seen = watch_working(world)
    at_ci: list[bool] = []
    original_ci = world.github.check_runs

    def watch_ci(repo, sha):
        at_ci.append(labels.WORKING in world.tracker.label_names)
        return original_ci(repo, sha)

    world.github.check_runs = watch_ci
    at_gates: list[tuple[bool, bool]] = []

    def gate_check(label: str):
        def check(w: World) -> None:
            at_gates.append(
                (
                    labels.WORKING in w.tracker.label_names,
                    label in w.tracker.label_names,
                )
            )

        return check

    plan, review = world.humans["plan"][0], world.humans["review"][0]
    world.humans["plan"] = [lambda w: (gate_check(labels.PLAN_READY)(w), plan(w))]
    world.humans["review"] = [lambda w: (gate_check(labels.REVIEW_READY)(w), review(w))]
    assert run(world)["status"] == "merged"
    assert [step for step, _ in seen] == ["plan", "plancheck", "impl", "review", "risk"]
    assert all(on for _, on in seen)
    assert at_ci and all(at_ci)
    assert at_gates == [(False, True), (False, True)]
    assert working_events(world) == ["add", "remove"] * 3
    assert labels.WORKING not in world.tracker.label_names


def test_pixi_working_stays_on_between_the_attempts_of_a_turn_and_its_repair():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("boom"),
        lambda w, t, k: "no json",
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.responses["planner.repair"] = [lambda w, t, k: default_plan(["acme/api"])]
    seen = watch_working(world)
    assert run(world)["status"] == "merged"
    assert seen[:3] == [("plan", True), ("plan.retry", True), ("plan.repair", True)]
    assert working_events(world) == ["add", "remove"] * 3


def test_pixi_working_is_off_while_a_person_is_asked_after_failed_turns():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("boom"),
        lambda w, t, k: RuntimeError("boom again"),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    during: list[bool] = []
    world.humans["human"] = [
        resolve_human(lambda w: during.append(labels.WORKING in w.tracker.label_names))
    ]
    assert run(world)["status"] == "merged"
    assert during == [False]
    assert labels.WORKING not in world.tracker.label_names


def test_a_failing_pixi_working_label_asks_a_person_then_tries_again():
    world = happy_world()
    add = world.tracker.add_label
    failures = [3]  # the call and both in-process retries

    def flaky(issue, name):
        if name == labels.WORKING and failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("label service down")
        add(issue, name)

    world.tracker.add_label = flaky  # type: ignore[method-assign]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "label service down" in bodies(world)
    assert "label.add.pixi-working" in bodies(world)
    assert working_events(world) == ["add", "remove"] * 3


def test_pixi_working_comes_off_for_a_question_and_a_nested_help_request():
    # A help request opened while Gate 1 waits keeps the label off until the
    # run goes on after Gate 1.
    world = happy_world()
    states: list[str] = []
    world.responses["planner"] = [
        lambda w, t, k: {
            **default_plan([]),
            "status": "question",
            "questions": ["Date or time?"],
        },
        lambda w, t, k: default_plan(["acme/api"]),
    ]

    def answer(w: World) -> None:
        states.append(f"input:{labels.WORKING in w.tracker.label_names}")
        w.tracker.human_comment("Only the date.")
        w.tracker.human_remove(labels.NEEDS_INPUT)

    world.humans["input"] = [answer]
    world.humans["human"] = [
        resolve_human(
            lambda w: states.append(f"help:{labels.WORKING in w.tracker.label_names}")
        )
    ]
    plan = world.humans["plan"][0]
    calls = [0]
    read = world.tracker.get_issue

    def flaky_read(issue_id):
        # The second read during Gate 1 fails three times: a help request
        # opens inside the gate.
        if labels.PLAN_READY in world.tracker.label_names and calls[0] < 3:
            calls[0] += 1
            raise RuntimeError("Linear down")
        return read(issue_id)

    world.tracker.get_issue = flaky_read  # type: ignore[method-assign]
    world.humans["plan"] = [
        lambda w: (
            states.append(f"plan:{labels.WORKING in w.tracker.label_names}"),
            plan(w),
        )
    ]
    assert run(world)["status"] == "merged"
    assert states == ["input:False", "help:False", "plan:False"]
    assert labels.WORKING not in world.tracker.label_names


def test_pixi_working_comes_off_during_a_comment_request():
    # The comment request waits for a person too (pixi-plan-changes without
    # a comment), so the label comes off, and back on when the run goes on.
    world = happy_world()
    seen: list[bool] = []
    world.humans["plan"] = [lambda w: w.tracker.human_add(labels.PLAN_CHANGES)]
    world.humans["comment"] = [
        lambda w: (
            seen.append(labels.WORKING in w.tracker.label_names),
            w.tracker.human_comment("Show the time too."),
        ),
    ]
    world.humans["plan"].append(approve_plan)
    assert run(world)["status"] == "merged"
    assert seen == [False]
    events = [e for e in world.tracker.label_events if e[1] == labels.WORKING]
    assert events[-1][0] == "remove"


def test_a_pixi_skip_stop_takes_pixi_working_off():
    # A person adds pixi-skip: the run stops after the running step, only
    # pixi-working comes off, the other labels stay; when the label comes
    # off the run goes on with pixi-working back on and ends as the happy
    # path does.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, t: str, k: dict):
        w.tracker.human_add(labels.SKIP)
        return implement(w, t, k)

    world.responses["implement"] = [skip_meanwhile]
    seen = watch_working(world)
    stopped: list[tuple[bool, list[str], list[str], list[str]]] = []

    def go_on(w: World) -> None:
        record = w.kv.get(f"slots:{w.tracker.name}") or {}
        stopped.append(
            (
                labels.WORKING in w.tracker.label_names,
                sorted(n for n in w.tracker.label_names if n != labels.WORKING),
                sorted(record.get("holders") or {}),
                list(w.tracker.statuses),
            )
        )
        w.tracker.human_remove(labels.SKIP)

    world.humans["stop"] = [go_on]
    assert run(world)["status"] == "merged"
    # While stopped: no pixi-working, every other label stays, no slot is
    # held, and the status is the one the run set.
    assert stopped == [
        (False, [labels.PLAN_APPROVED, labels.SKIP], [], ["in_progress"])
    ]
    # pixi-working was on at the implement turn, before the stop.
    assert seen[2] == ("impl", True)
    # The turns after the stop work with pixi-working again.
    assert [step for step, _ in seen] == ["plan", "plancheck", "impl", "review", "risk"]
    assert seen[-2:] == [("review", True), ("risk", True)]
    # The status did not change while the run was stopped.
    assert world.tracker.statuses == ["in_progress", "done"]


def test_a_stop_that_cannot_take_pixi_working_off_logs_it_and_asks_nobody():
    # The removal of pixi-working fails at the stop: it is logged, nobody is
    # asked, and the run goes on when the label comes off.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, t: str, k: dict):
        w.tracker.human_add(labels.SKIP)
        return implement(w, t, k)

    world.responses["implement"] = [skip_meanwhile]
    remove = world.tracker.remove_label

    def broken(issue, name):
        # Broken only once the stop is under way.
        if name == labels.WORKING and labels.SKIP in world.tracker.label_names:
            raise RuntimeError("label service down")
        remove(issue, name)

    world.tracker.remove_label = broken  # type: ignore[method-assign]
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.SKIP)]
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    failed = [e for e in ctx.logs if e["event"] == "mi_issue_forge_label_failed"]
    assert [(e["fields"]["label"], e["fields"]["action"]) for e in failed] == [
        (labels.WORKING, "remove")
    ]
    assert "Technical failure" not in bodies(world)
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


def test_a_new_run_removes_the_pixi_working_label_a_dead_run_left():
    world = happy_world()
    world.tracker.add_label(world.tracker.issue, labels.WORKING)
    world.tracker.label_events.clear()
    seen = watch_working(world)
    assert run(world)["status"] == "merged"
    assert working_events(world)[:2] == ["remove", "add"]
    assert all(on for _, on in seen)
    assert labels.WORKING not in world.tracker.label_names


# ------------------------------------------------------ answers to help requests

HELP = "Set TZ=UTC in the test script; CI runs in UTC."
HELP_TITLE = "Comments by people since the workflow last asked them for help"


def with_help_answer(world: World) -> None:
    world.tracker.human_comment(HELP)


def test_the_answer_to_a_help_request_reaches_the_next_ci_fix_turn():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    stuck = lambda w, t, k: {
        **change_answer(
            [repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS)) for r, b in scope_of(t)]
        ),
        "status": "blocked",
        "questions": ["the date test fails only in CI"],
    }
    world.responses["ci_fix"] = [
        stuck,
        lambda w, t, k: change_answer(push_all(w, t, diagnosis=dict(DIAGNOSIS))),
    ]
    world.humans["human"] = [resolve_human(with_help_answer)]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("ci_fix"))
    assert HELP_TITLE not in first
    assert f"{HELP_TITLE} (oldest first):\n--- Ada at " in second
    assert HELP in second


def test_review_and_risk_get_the_comments_since_the_last_help_request():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        DEFAULTS["implement"],
    ]
    world.tracker.human_comment("An old remark before any help request.")
    world.humans["human"] = [resolve_human(with_help_answer)]
    assert run(world)["status"] == "merged"
    for role in ("review", "risk"):
        prompt = world.calls(role)[0]["text"]
        assert HELP in prompt
        assert "An old remark" not in prompt


def test_the_conflict_turn_gets_the_answer_to_its_own_help_request():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty"]
    unsure = [{"file": "a.ts", "rationale": "unsure which side"}]
    blocked = lambda w, t, k: {
        **change_answer(
            [repo_entry(r, b, "", resolutions=unsure) for r, b in scope_of(t)]
        ),
        "status": "blocked",
        "questions": ["both sides rename the same function"],
    }

    def resolved(w, t, k):
        w.github.mergeable_states.clear()
        return change_answer(
            push_all(w, t, resolutions=[{"file": "a.ts", "rationale": "kept ours"}])
        )

    world.responses["conflict"] = [blocked, resolved]
    world.humans["human"] = [resolve_human(with_help_answer)]
    world.humans["review"] = [approve_review, approve_review]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("conflict"))
    assert HELP not in first and HELP in second


def test_a_failing_read_of_the_help_answers_asks_a_person_then_reads_again():
    import inspect

    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    stuck = lambda w, t, k: {
        **change_answer(
            [repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS)) for r, b in scope_of(t)]
        ),
        "status": "blocked",
        "questions": ["the date test fails only in CI"],
    }
    world.responses["ci_fix"] = [
        stuck,
        lambda w, t, k: change_answer(push_all(w, t, diagnosis=dict(DIAGNOSIS))),
    ]
    read = world.tracker.list_comments
    failures = [3]

    def flaky(issue):
        in_help = any(f.function == "_read_help_comments" for f in inspect.stack())
        if in_help and failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("Linear is slow")
        return read(issue)

    world.tracker.list_comments = flaky  # type: ignore[method-assign]
    world.humans["human"] = [resolve_human(with_help_answer), resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “help.comments”" in bodies(world)
    assert HELP in world.calls("ci_fix")[1]["text"]


def test_no_help_request_no_comment_block():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.tracker.human_comment("A remark, but nobody asked for help.")
    assert run(world)["status"] == "merged"
    for role in ("ci_fix", "review", "risk"):
        assert HELP_TITLE not in world.calls(role)[0]["text"]


GUIDANCE = "Change src/login.ts, not the router."


def with_guidance(world: World) -> None:
    world.tracker.human_comment(GUIDANCE)


def blocked_change(w: World, t: str, k: dict) -> dict:
    return change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)],
        status="blocked",
        questions=["Which file holds the button?"],
    )


def test_the_guidance_for_a_failed_turn_reaches_the_next_try():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("sandbox died"),
        lambda w, t, k: RuntimeError("sandbox died again"),
        DEFAULTS["planner"],
    ]
    world.humans["human"] = [resolve_human(with_guidance)]
    assert run(world)["status"] == "merged"
    first, retry, again = (c["text"] for c in world.calls("planner")[:3])
    assert GUIDANCE not in first and GUIDANCE not in retry
    assert GUIDANCE in again


def test_the_guidance_after_no_changes_reaches_the_implementer_with_the_new_issue_text():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        DEFAULTS["implement"],
    ]

    def edit_and_guide(w: World) -> None:
        w.tracker.issue = dataclasses.replace(
            w.tracker.issue, description="The login button fails on Safari 17 only."
        )
        with_guidance(w)

    world.humans["human"] = [resolve_human(edit_and_guide)]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("implement"))
    assert GUIDANCE not in first
    assert GUIDANCE in second
    assert "Safari 17 only" in second


def test_the_guidance_for_a_blocked_implementer_reaches_its_next_round():
    world = happy_world()
    world.responses["implement"] = [blocked_change, DEFAULTS["implement"]]
    world.humans["human"] = [resolve_human(with_guidance)]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("implement"))
    assert GUIDANCE not in first and GUIDANCE in second


def test_the_guidance_for_a_blocked_security_fixer_reaches_its_next_round():
    world = happy_world()
    world.responses["review"] = [
        lambda w, t, k: review_answer(
            [review_entry(r, b, security=[security_finding()]) for r, b in scope_of(t)]
        ),
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    world.responses["security_fix"] = [blocked_change, DEFAULTS["security_fix"]]
    world.humans["human"] = [resolve_human(with_guidance)]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("security_fix"))
    assert GUIDANCE not in first and GUIDANCE in second


def test_the_guidance_for_a_blocked_change_request_fixer_reaches_its_next_round():
    world = happy_world()
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Use a shorter label."),
        approve_review,
    ]
    world.responses["fix"] = [blocked_change, DEFAULTS["fix"]]
    world.humans["human"] = [resolve_human(with_guidance)]
    assert run(world)["status"] == "merged"
    first, second = (c["text"] for c in world.calls("fix"))
    assert GUIDANCE not in first and GUIDANCE in second
    assert ids_of(second, "R") == ["R1"]


def test_reading_the_discussion_again_shifts_no_step_name():
    """A run in flight from before the discussion was read again for a
    step's next try replays with the step names it checkpointed."""

    def names(read_again: bool) -> list[str]:
        world = happy_world()
        world.responses["implement"] = [blocked_change, DEFAULTS["implement"]]
        world.humans["human"] = [resolve_human(with_guidance)]
        ctx = FakeContext(world)
        engine = make_engine(world, CFG, ctx)
        if not read_again:
            read = engine._read_comments

            async def no_reread(label: str) -> list:
                return [] if label == "help.discussion" else await read(label)

            engine._read_comments = no_reread  # type: ignore[method-assign]
        assert asyncio.run(engine.run())["status"] == "merged"
        assert any(n.startswith("help.discussion.") for n in ctx.step_names) == (
            read_again
        )
        return [
            n
            for n in ctx.step_names
            if not n.startswith(("state.", "working.", "help."))
        ]

    assert names(True) == names(False)


# ------------------------------------------------------- notes for the reviewer


MINOR = {"severity": "minor", "text": "name the helper", "evidence": "src/press.ts:3"}


def noted_world() -> World:
    world = happy_world()
    world.responses["plan_check"] = [
        lambda w, t, k: {"verdict": "pass", "summary": "Fine.", "objections": [MINOR]}
    ]
    world.responses["implement"] = [
        lambda w, t, k: change_answer(
            push_all(w, t), deviations=["kept the old helper for the signup form"]
        )
    ]
    return world


def gate_2_comment(world: World) -> str:
    return next(b for b in world.tracker.bodies() if "Human code review needed" in b)


def test_plan_check_notes_and_deviations_reach_the_pr_and_gate_2():
    world = noted_world()
    assert run(world)["status"] == "merged"
    body = world.github.pr_bodies[("acme/api", 1)]
    notes = (
        "- From the plan check (minor): name the helper (evidence: src/press.ts:3)\n"
        "- Deviation from the plan: kept the old helper for the signup form"
    )
    assert f"## Notes for the reviewer\n\n{notes}" in body
    assert body.index("Notes for the reviewer") < body.index("Refs ENG-1")
    assert f"**Notes for the reviewer**\n{notes}" in gate_2_comment(world)


def test_gate_2_notes_show_what_later_rounds_changed_after_the_deviation():
    # The implementer reported the profile file as left alone; the review
    # then fixed it. Gate 2 must not show only the stale deviation.
    world = noted_world()
    pushed = [False]

    def review_fixes(w: World, text: str, kwargs: dict) -> dict:
        entries = []
        for repo, branch in scope_of(text):
            if pushed[0]:
                entries.append(review_entry(repo, branch))
                continue
            pushed[0] = True
            entries.append(
                review_entry(
                    repo,
                    branch,
                    w.github.push(repo, branch),
                    code=[code_finding(file="src/app-profile.ts", line=12)],
                )
            )
        return review_answer(entries)

    world.responses["review"] = [review_fixes]
    assert run(world)["status"] == "merged"
    comment = gate_2_comment(world)
    assert (
        "- Deviation from the plan: kept the old helper for the signup form" in comment
    )
    assert (
        "- Changed later by Review in acme/api: reviewed (fixed: "
        "src/app-profile.ts:12 missing await)" in comment
    )
    # The description, written when the pull request opened, keeps its notes.
    assert "Changed later" not in world.github.pr_bodies[("acme/api", 1)]


def test_no_notes_section_when_there_is_nothing_to_note():
    world = happy_world()
    assert run(world)["status"] == "merged"
    assert "Notes for the reviewer" not in world.github.pr_bodies[("acme/api", 1)]
    assert "Notes for the reviewer" not in gate_2_comment(world)


def test_objections_of_a_rejected_plan_a_person_approved_are_not_notes():
    world = happy_world()
    world.responses["plan_check"] = [
        lambda w, t, k: {
            "verdict": "fail",
            "summary": "No.",
            "objections": [{**MINOR, "severity": "major"}, MINOR],
        }
    ]
    assert run(world)["status"] == "merged"
    assert "Notes for the reviewer" not in world.github.pr_bodies[("acme/api", 1)]


def test_deviations_of_an_implementation_that_changed_nothing_are_kept():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer(
            [repo_entry(r, b, "") for r, b in scope_of(t)],
            deviations=["the handler already existed upstream"],
        ),
        lambda w, t, k: change_answer(push_all(w, t), deviations=["renamed the hook"]),
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    body = world.github.pr_bodies[("acme/api", 1)]
    assert "Deviation from the plan: the handler already existed upstream" in body
    assert "Deviation from the plan: renamed the hook" in body
    assert "Deviation from the plan: the handler already existed upstream" in (
        gate_2_comment(world)
    )


def test_deviations_of_every_implementer_round_are_noted_once():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer(
            [repo_entry(r, b, "") for r, b in scope_of(t)],
            status="question",
            questions=["Which form?"],
            deviations=["skipped the old test"],
        ),
        lambda w, t, k: change_answer(
            push_all(w, t), deviations=["skipped the old test", "renamed the hook"]
        ),
    ]
    world.humans["input"] = [answer("The login form.")]
    assert run(world)["status"] == "merged"
    body = world.github.pr_bodies[("acme/api", 1)]
    assert body.count("Deviation from the plan: skipped the old test") == 1
    assert "Deviation from the plan: renamed the hook" in body


# ------------------------------------------------------------------ finders


def test_a_review_with_a_finder_that_did_not_report_gets_a_repair_turn():
    world = happy_world()
    silent = lambda w, t, k: review_answer(
        [
            review_entry(r, b, finders=[finder("correctness", "not_reported")])
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [silent, DEFAULTS["review"]]
    world.responses["review.repair"] = [DEFAULTS["review"]]
    assert run(world)["status"] == "merged"
    assert [c["step"] for c in world.calls("review")] == ["review", "review.repair"]
    repair = world.calls("review")[1]["text"]
    assert "finder correctness did not report" in repair
    assert (
        world.calls("review")[1]["kwargs"]["thread_key"]
        == (world.calls("review")[0]["kwargs"]["thread_key"])
    )


def test_the_review_prompt_asks_for_every_finder_result():
    world = happy_world()
    run(world)
    prompt = world.calls("review")[0]["text"]
    assert "code_review.finders" in prompt
    assert "`not_reported`" in prompt
    assert "also when it runs in the background" in prompt


# --------------------------------------------------------------- implement


def test_implementer_checks_survive_snapshot_restore():
    world = happy_world()
    engine = make_engine(world)
    assert asyncio.run(engine.run())["status"] == "merged"
    saved = engine._snapshot()
    expected = {"acme/api": [{"command": "npm test", "result": "pass"}]}
    assert saved["implementer_checks"] == expected
    restored = make_engine(world)
    restored._restore(saved)
    assert restored.implementer_checks == expected
    assert restored._snapshot()["implementer_checks"] == expected


def test_implementer_checks_use_the_last_round_and_replace_only_reported_repositories():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    world.responses["implement"] = [
        lambda w, t, k: change_answer(
            [
                repo_entry(r, b, "", checks=[{"command": "old test", "result": "fail"}])
                for r, b in scope_of(t)
            ],
            status="question",
            questions=["Which form?"],
        ),
        lambda w, t, k: change_answer(
            [
                repo_entry(
                    r,
                    b,
                    w.github.push(r, b),
                    checks=[{"command": f"test {r}", "result": "pass"}],
                )
                for r, b in scope_of(t)
            ]
        ),
    ]
    world.humans["input"] = [answer("The login form.")]
    engine = make_engine(world)
    world.tracker.set_status(world.tracker.issue, "In Progress")
    engine.issue = world.tracker.get_issue(engine.issue_id)
    engine.plan = default_plan(world.plan_repos)
    asyncio.run(engine.implement_phase())
    assert engine.implementer_checks == {
        repo: [{"command": f"test {repo}", "result": "pass"}]
        for repo in world.plan_repos
    }
    engine.plan = default_plan(["acme/api"])
    world.responses["implement"] = [
        lambda w, t, k: change_answer(push_all(w, t, checks=[]))
    ]
    asyncio.run(engine.implement_phase())
    assert engine.implementer_checks == {
        "acme/api": [],
        "acme/web": [{"command": "test acme/web", "result": "pass"}],
    }


@pytest.mark.parametrize("role", ["ci_fix", "security_fix", "fix"])
def test_non_implement_checks_do_not_replace_implementer_checks(role):
    world = happy_world()
    if role == "ci_fix":
        world.github.ci_by_repo = {"acme/api": [RED]}
    elif role == "security_fix":
        world.responses["review"] = [
            lambda w, t, k: review_answer(
                [
                    review_entry(r, b, security=[security_finding()])
                    for r, b in scope_of(t)
                ]
            ),
            DEFAULTS["review"],
        ]
    else:
        world.humans["review"] = [
            request_changes(labels.REVIEW_CHANGES, "Rename the handler."),
            approve_review,
        ]

    def fix(w, text, kwargs):
        data = DEFAULTS[role](w, text, kwargs)
        for repo in data["repositories"]:
            repo["checks"] = [{"command": "fixer test", "result": "fail"}]
        return data

    world.responses[role] = [fix]
    engine = make_engine(world)
    assert asyncio.run(engine.run())["status"] == "merged"
    assert len(world.calls(role)) == 1
    expected = {"acme/api": [{"command": "npm test", "result": "pass"}]}
    assert engine.implementer_checks == expected
    assert engine._snapshot()["implementer_checks"] == expected
    reviews = world.calls("review")
    assert len(reviews) == (1 if role == "ci_fix" else 2)
    for call in reviews:
        assert (
            "Checks the implementer reported:\n- acme/api: npm test: pass\n"
        ) in call["text"]
        assert "fixer test" not in call["text"]


def test_every_review_reads_fresh_ci_for_each_current_pr_head():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    reads = []
    reads_per_head = {}
    review_reads = []

    def check_runs(repo, sha):
        head = (repo, sha)
        reads_per_head[head] = reads_per_head.get(head, 0) + 1
        name = f"test-{len(reads)}"
        reads.append((repo, sha, name))
        return [{"name": name, "status": "completed", "conclusion": "success"}]

    def statuses(repo, sha):
        return [{"context": f"status-{sha}", "state": "success"}]

    world.github.check_runs = check_runs
    world.github.statuses = statuses
    reviewed = []

    def review(w, text, kwargs):
        targets = scope_of(text)
        current_reads = reads[-len(targets):]
        assert [(r, sha) for r, sha, name in current_reads] == [
            (r, w.github.branches[(r, b)]) for r, b in targets
        ]
        review_reads.append(dict(reads_per_head))
        for repo, sha, name in current_reads:
            assert (
                f"Latest CI results on the pull request head {sha}:\n"
                f"- {name}: success\n- status-{sha}: success"
            ) in text
        reviewed.append(current_reads)
        if len(reviewed) == 1:
            w.github.push(*targets[0])
        return review_answer([review_entry(r, b) for r, b in targets])

    world.responses["review"] = [review]
    assert run(world)["status"] == "merged"
    assert len(reviewed) == 2
    expected_reads = {}
    for current_reads, counts in zip(reviewed, review_reads):
        for repo, sha, name in current_reads:
            head = (repo, sha)
            expected_reads[head] = expected_reads.get(head, 0) + 2
            assert counts[head] == expected_reads[head]
    assert reviewed[0][0][1] != reviewed[1][0][1]
    assert reviewed[0][1][1] == reviewed[1][1][1]
    assert reviewed[0][1][2] != reviewed[1][1][2]


def test_push_claimed_but_not_on_github_goes_to_a_person():
    world = happy_world()
    lie = lambda w, t, k: change_answer(
        [repo_entry(r, b, "deadbeef") for r, b in scope_of(t)]
    )
    world.responses["implement"] = [lie, lambda w, t, k: change_answer(push_all(w, t))]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "reported a push to acme/api" in bodies(world)


def test_no_changes_anywhere_asks_a_person():
    world = happy_world()
    nothing = lambda w, t, k: change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)]
    )
    world.responses["implement"] = [
        nothing,
        lambda w, t, k: change_answer(push_all(w, t)),
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Implementation found nothing to change" in bodies(world)
    assert "nothing to change in acme/api" in bodies(world)


def test_implementer_question_and_block():
    world = happy_world()
    ask = lambda w, t, k: {
        **change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        "status": "question",
        "questions": ["Keep IE?"],
    }
    stuck = lambda w, t, k: {
        **change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        "status": "blocked",
        "questions": ["npm is down"],
    }
    world.responses["implement"] = [
        ask,
        stuck,
        lambda w, t, k: change_answer(push_all(w, t), deviations=["renamed a helper"]),
    ]
    world.humans["input"] = [answer("No.")]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    implements = world.calls("implement")
    assert "Ada: No." in implements[1]["text"]
    assert "npm is down" in bodies(world)
    assert "renamed a helper" in bodies(world)


def test_implementer_must_report_exactly_the_planned_repositories():
    world = happy_world()
    wrong = lambda w, t, k: change_answer([repo_entry("acme/web", BRANCH, "")])
    world.responses["implement"] = [
        wrong,
        lambda w, t, k: change_answer(push_all(w, t)),
    ]
    world.responses["implement.repair"] = [
        lambda w, t, k: change_answer(push_all(w, t))
    ]
    assert run(world)["status"] == "merged"
    repair = next(c for c in world.agent_calls if c["step"] == "impl.repair")
    assert "repositories: missing acme/api" in repair["text"]
    assert "repositories: not part of this step: acme/web" in repair["text"]


# ---------------------------------------------------------------------- CI


def test_red_ci_gets_one_fixer_turn_for_every_red_repository():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    world.github.ci_by_repo = {"acme/api": [RED], "acme/web": [RED]}
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    fixer = world.calls("ci_fix")[0]["text"]
    assert "- acme/api #1: branch" in fixer and "- acme/web #2: branch" in fixer
    assert "failing checks: test" in fixer
    assert "https://github.com/acme/api/actions/runs/7" in fixer
    assert "acme/api: test — the handler ignored touch events" in bodies(world)


def test_ci_stays_red_until_a_person_helps():
    world = happy_world()
    world.github.ci_default = RED
    world.humans["human"] = [
        resolve_human(lambda w: setattr(w.github, "ci_default", GREEN))
    ]
    result = run(world, dataclasses.replace(CFG, ci_fix_max_attempts=2))
    assert result["status"] == "merged"
    assert world.roles().count("ci_fix") == 2
    assert "CI is still red after 2 fix attempts." in bodies(world)


def test_flaky_ci_is_re_run_once_and_stays_visible():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.github.ci_by_repo = {"acme/api": [RED]}
    flaky = lambda w, t, k: change_answer(
        [
            repo_entry(
                r, b, "", diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"}
            )
            for r, b in scope_of(t)
        ]
    )
    world.responses["ci_fix"] = [flaky]
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert world.github.reruns == [("acme/api", "sha0001")]
    text = bodies(world)
    assert "re-ran the failed jobs once: acme/api: test" in text
    assert "CI passed only after re-running: test" in text
    risk = world.calls("risk")[0]["text"]
    assert "CI on acme/api passed only after re-running: test" in risk


def test_flaky_twice_on_the_same_head_goes_to_a_person():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    flaky = lambda w, t, k: {
        **change_answer(
            [
                repo_entry(
                    r, b, "", diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"}
                )
                for r, b in scope_of(t)
            ]
        ),
        "status": "blocked",
        "questions": ["CI runner keeps crashing"],
    }
    world.responses["ci_fix"] = [flaky]
    original = world.github.rerun_failed_jobs

    def rerun_stays_red(repo, sha):
        names = original(repo, sha)
        world.github.ci[sha] = [list(RED)]
        return names

    world.github.rerun_failed_jobs = rerun_stays_red
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
    ]
    assert run(world)["status"] == "merged"
    assert len(world.github.reruns) == 1
    assert "CI runner keeps crashing" in bodies(world)


def test_ci_fixer_blocked_on_a_real_failure_asks_a_person():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    stuck = lambda w, t, k: {
        **change_answer(
            [repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS)) for r, b in scope_of(t)]
        ),
        "status": "blocked",
        "questions": ["needs a migration"],
    }
    world.responses["ci_fix"] = [
        stuck,
        lambda w, t, k: change_answer(push_all(w, t, diagnosis=dict(DIAGNOSIS))),
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "needs a migration" in bodies(world)


def test_repository_without_ci_says_so_and_does_not_change_the_risk():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.github.ci_default = []
    world.ci_events = False
    result = run(world, AUTO)
    assert result["auto_merged"] is True
    assert "this repo has no CI." in bodies(world)


def test_ci_without_events_falls_back_to_polling():
    world = happy_world()
    world.ci_events = False
    start = world.now
    original = world.github.check_runs

    def check_runs(repo, sha):
        if world.now < start + 1200:
            return [{"name": "test", "status": "in_progress", "conclusion": ""}]
        return original(repo, sha)

    world.github.check_runs = check_runs
    assert run(world)["status"] == "merged"
    assert world.ci_waits
    assert any(":ci.wait." in s for s in world.sleeps)


def test_ci_event_then_polling_until_green():
    world = happy_world()
    reads = {"n": 0}
    original = world.github.check_runs

    def check_runs(repo, sha):
        reads["n"] += 1
        if reads["n"] <= 2:
            return [{"name": "test", "status": "queued", "conclusion": ""}]
        return original(repo, sha)

    world.github.check_runs = check_runs
    assert run(world)["status"] == "merged"
    assert len(world.ci_waits) == 2


# ------------------------------------------------------------------ review


def test_review_fixes_are_pushed_and_ci_runs_again():
    world = happy_world()
    fixed = lambda w, t, k: review_answer(
        [
            review_entry(r, b, w.github.push(r, b), code=[code_finding()])
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [fixed]
    assert run(world)["status"] == "merged"
    text = bodies(world)
    assert "[fixed] src/button.ts:3 (correctness) missing await" in text
    assert "**Review fixes pushed**" in text
    assert text.count("🚦 **CI results**") == 2
    assert world.github.merges[0]["sha"] == "sha0002"


def test_security_findings_go_to_a_security_fixer_then_a_fresh_review():
    world = happy_world()
    found = lambda w, t, k: review_answer(
        [
            review_entry(
                r,
                b,
                security=[
                    security_finding(),
                    security_finding(confidence=6, file="low.ts"),
                ],
            )
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [
        found,
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    assert run(world)["status"] == "merged"
    assert world.roles() == [
        "planner",
        "plan_check",
        "implement",
        "review",
        "security_fix",
        "review",
        "risk",
    ]
    fixer = world.calls("security_fix")[0]["text"]
    assert "- S1: acme/api:src/button.ts:9 [high, xss, confidence 9]" in fixer
    assert "low.ts" not in fixer
    assert "S1 — fixed — escaped — test_xss" in bodies(world)


def test_security_fixer_must_answer_every_finding():
    world = happy_world()
    found = lambda w, t, k: review_answer(
        [review_entry(r, b, security=[security_finding()]) for r, b in scope_of(t)]
    )
    world.responses["review"] = [
        found,
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    silent = lambda w, t, k: change_answer(push_all(w, t))
    world.responses["security_fix"] = [silent]
    world.responses["security_fix.repair"] = [
        lambda w, t, k: change_answer(
            [repo_entry(r, b, w.github.branches[(r, b)]) for r, b in scope_of(t)],
            responses=[
                {
                    "finding": "S1",
                    "outcome": "no_change_needed",
                    "response": "escaped upstream",
                    "test": "",
                },
                {"finding": "S1", "outcome": "fixed", "response": "dup", "test": ""},
                {"finding": "S2", "outcome": "fixed", "response": "?", "test": ""},
            ],
        )
    ]
    world.humans["human"] = [resolve_human()]
    world.responses["security_fix"] = [
        silent,
        lambda w, t, k: change_answer(
            push_all(w, t),
            responses=[
                {"finding": "S1", "outcome": "fixed", "response": "escaped", "test": ""}
            ],
        ),
    ]
    assert run(world)["status"] == "merged"
    repair = next(c for c in world.agent_calls if c["step"] == "secfix.repair")
    assert "responses: no response for S1" in repair["text"]
    text = bodies(world)
    assert "more than one response for S1" in text and "unknown ids S2" in text


@pytest.mark.parametrize("line, location", [(9, ":9"), (0, ":0"), (None, "")])
def test_security_findings_that_persist_go_to_a_person(line, location):
    world = happy_world()
    found = lambda w, t, k: review_answer(
        [
            review_entry(r, b, security=[security_finding(line=line)])
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [
        found,
        found,
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    world.humans["human"] = [resolve_human()]
    result = run(world, dataclasses.replace(CFG, security_fix_max_rounds=1))
    assert result["status"] == "merged"
    assert "still finds vulnerabilities after 1 fix rounds" in bodies(world)
    help_body = next(
        b for b in world.tracker.bodies() if "still finds vulnerabilities" in b
    )
    assert help_body == M.needs_human(
        M.security_stuck_title(1),
        [
            (
                f"acme/api:src/button.ts{location} [high] label is rendered as HTML\n"
                "Exploit scenario: a crafted name runs script\nRecommendation: escape the label"
            )
        ],
        "task0001abcd:human-1",
    )


def test_blocked_review_asks_a_person():
    world = happy_world()
    blocked = lambda w, t, k: {
        **review_answer([review_entry(r, b) for r, b in scope_of(t)]),
        "status": "blocked",
        "blockers": ["cannot clone"],
    }
    world.responses["review"] = [
        blocked,
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "cannot clone" in bodies(world)


def test_skipped_correctness_finding_needs_a_person_but_cleanup_does_not():
    world = happy_world()
    skipped = lambda w, t, k: review_answer(
        [
            review_entry(
                r,
                b,
                code=[
                    code_finding(outcome="skipped", skip_reason="changes behavior"),
                    code_finding(
                        category="simplification",
                        outcome="skipped",
                        skip_reason="out of diff",
                        line=None,
                    ),
                    code_finding(category="reuse", outcome="no_change_needed"),
                ],
            )
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [skipped]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    text = bodies(world)
    assert (
        "a correctness finding was skipped: acme/api:src/button.ts missing await (changes behavior)"
        in text
    )
    assert "out of diff" in text
    assert "[skipped] src/button.ts (simplification)" in text


def _skipped_cache_finding() -> dict:
    return code_finding(
        file="src/cache.ts",
        summary="cache key misses the tenant id",
        outcome="skipped",
        skip_reason="needs a design decision",
    )


def test_skipped_correctness_finding_counts_for_the_whole_run():
    world = happy_world()
    first = lambda w, t, k: review_answer(
        [
            review_entry(
                r, b, code=[_skipped_cache_finding()], security=[security_finding()]
            )
            for r, b in scope_of(t)
        ]
    )
    world.responses["review"] = [first, _earlier("still_present")]
    result = run(world, AUTO)
    assert world.roles().count("review") == 2
    assert result["auto_merged"] is False
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert (
        "a correctness finding was skipped: acme/api:src/cache.ts cache key misses "
        "the tenant id (needs a design decision)" in risk
    )


def test_skipped_correctness_finding_reported_twice_is_listed_once():
    world = happy_world()
    again = lambda w, t, k: review_answer(
        [
            review_entry(
                r, b, code=[_skipped_cache_finding()], security=[security_finding()]
            )
            for r, b in scope_of(t)
        ]
    )

    def once(w: World, t: str, k: dict) -> dict:
        answer = review_answer(
            [
                review_entry(r, b, code=[_skipped_cache_finding()])
                for r, b in scope_of(t)
            ]
        )
        answer["earlier_skipped"] = [
            {"finding": "K1", "status": "still_present", "evidence": "src/cache.ts:3"}
        ]
        return answer

    world.responses["review"] = [again, once]
    run(world, AUTO)
    assert world.roles().count("review") == 2
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert risk.count("cache key misses the tenant id") == 1


# -------------------------------------------------------------------- risk


def test_classifier_low_without_confidence_becomes_medium():
    world = happy_world()
    world.responses["risk"] = [lambda w, t, k: risk_answer(t, confidence=6)]
    result = run(world, AUTO)
    assert result["risk"] == "medium"
    assert "classifier confidence 6/10 is below 8 for low" in bodies(world)


def test_an_unusable_classifier_answer_after_the_repair_means_high_and_gate_2():
    world = happy_world()
    world.responses["risk"] = [
        lambda w, t, k: 'Risk: low because the change is tiny ```json\n{"level": "lo'
    ]
    world.responses["risk.repair"] = [lambda w, t, k: "no json"]
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["risk"] == "high"
    assert [c["step"] for c in world.calls("risk")] == ["risk", "risk.repair"]
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    assert "failed the check twice" not in bodies(world)
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert risk == (
        "⚖️ **Risk: high**\n\n- risk classifier gave no usable answer\n"
        "- Validation error: the answer has no JSON object (a fenced ```json block)"
        "\n\nHuman review required."
    )
    assert [w for w in world.waits if w.startswith("review-")] == ["review-1"]


def test_schema_invalid_classifier_repair_means_high_and_reports_validation_error():
    world = happy_world()
    world.responses["risk"] = [lambda w, t, k: "no json"]
    world.responses["risk.repair"] = [lambda w, t, k: risk_answer(t, confidence=12)]
    result = run(world, AUTO)
    assert result["risk"] == "high"
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert risk == (
        "⚖️ **Risk: high**\n\n- risk classifier gave no usable answer\n"
        "- Validation error: confidence: Input should be less than or equal to 10"
        "\n\nHuman review required."
    )


def test_a_technical_failure_of_the_classifier_repair_asks_a_person():
    """Only an answer that failed the check twice makes the level high; a
    repair turn that failed technically is a technical failure."""
    world = happy_world()
    world.responses["risk"] = [lambda w, t, k: "no json", _risk_low_answer]
    world.responses["risk.repair"] = [lambda w, t, k: RuntimeError("sandbox died")]
    world.humans["human"] = [resolve_human()]
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["risk"] == "low"
    assert [c["step"] for c in world.calls("risk")] == ["risk", "risk.repair", "risk"]
    text = bodies(world)
    assert "Technical failure in step “risk”" in text
    assert "RuntimeError: sandbox died" in text
    assert "failed the check twice" not in text


def test_a_technical_failure_of_the_classifier_still_asks_a_person():
    world = happy_world()
    world.responses["risk"] = [
        lambda w, t, k: RuntimeError("sandbox died"),
        lambda w, t, k: RuntimeError("sandbox died again"),
        _risk_low_answer,
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world, AUTO)["status"] == "merged"
    assert [c["step"] for c in world.calls("risk")] == ["risk", "risk.retry", "risk"]
    assert "RuntimeError: sandbox died again" in bodies(world)


def test_sensitive_paths_force_high_risk():
    world = happy_world()
    world.github.files["acme/api"] = [
        {
            "filename": "src/auth/session.ts",
            "status": "modified",
            "additions": 1,
            "deletions": 1,
        }
    ]
    assert run(world, AUTO)["risk"] == "high"


def test_change_request_answered_without_a_push_goes_straight_to_a_new_review_gate():
    world = happy_world()
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Do not log the e-mail address."),
        approve_review,
    ]
    answered = lambda w, t, k: change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)],
        responses=[
            {
                "request": "R1",
                "outcome": "question",
                "response": "The message already leaves the address out.",
            }
        ],
    )
    world.responses["fix"] = [answered]
    assert run(world)["status"] == "merged"
    roles = world.roles()
    assert roles.count("fix") == 1
    assert roles.count("review") == 1
    assert roles.count("risk") == 1
    assert [w for w in world.waits if w.startswith("review-")] == [
        "review-1",
        "review-2",
    ]
    assert labels.REVIEW_CHANGES not in world.tracker.label_names
    assert "The message already leaves the address out." in bodies(world)


def test_risk_level_does_not_go_down_after_changes():
    world = happy_world()
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Rename the handler."),
        approve_review,
    ]
    world.responses["risk"] = [
        lambda w, t, k: risk_answer(t, level="medium"),
        lambda w, t, k: risk_answer(t),
    ]
    result = run(world, AUTO)
    assert result["risk"] == "medium"
    assert (
        "the risk level cannot go down during a run (it was medium before)"
        in bodies(world)
    )
    fixer = world.calls("fix")[0]["text"]
    assert "- R1: Ada: Rename the handler." in fixer
    assert "R1 — changed — done" in bodies(world)


def test_sampled_auto_merge_is_labelled():
    world = World()
    world.humans = {"plan": [approve_plan]}
    result = run(world, dataclasses.replace(AUTO, sample_rate=1.0))
    assert result["sampled"] is True
    assert labels.SAMPLED in world.tracker.label_names


def test_human_review_label_forces_the_review_gate():
    world = happy_world()
    world.tracker.human_add(labels.HUMAN_REVIEW)
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert "human review requested with pixi-human-review" in bodies(world)
    # Set before the risk decision: the risk comment already asks for a person.
    assert "Switched to human review" not in bodies(world)


# ------------------------------------------------------------------- merge


def test_behind_branch_is_updated_without_a_sandbox():
    world = happy_world()
    world.humans["review"] = [approve_review, approve_review]
    world.github.mergeable_states["acme/api"] = ["behind"]

    def advance(w: World) -> None:
        w.github.advance_mergeable("acme/api")

    original = world.github.update_branch

    def update(repo, number, sha):
        advance(world)
        return original(repo, number, sha)

    world.github.update_branch = update
    assert run(world)["status"] == "merged"
    assert world.github.updated == [("acme/api", 1)]
    assert "conflict" not in world.roles()


def test_done_during_the_merge_does_not_stop_the_other_pull_requests():
    # A person sets Done while the first pull request goes in: the run
    # merges every pull request and ends as usual, instead of stopping.
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.plan_repos = ["acme/api", "acme/web"]
    merge = world.github.merge_pull

    def merge_and_set_done(full_name, number, **kwargs):
        result = merge(full_name, number, **kwargs)
        if full_name == "acme/api":
            world.tracker.human_status("Done")
        return result

    world.github.merge_pull = merge_and_set_done
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    assert (
        world.tracker.bodies().count(
            M.still_merging(
                [
                    {
                        "repo": "acme/web",
                        "number": 2,
                        "url": "https://github.com/acme/web/pull/2",
                    }
                ],
                "Done",
                "In Progress",
                "Canceled",
            )
        )
        == 1
    )


def test_done_during_the_merge_survives_another_round_of_the_merge():
    # The second pull request is behind, so the merge starts another round
    # (CI, review, risk, merge again). A Done set while the first went in
    # does not end the run in that round either.
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.plan_repos = ["acme/api", "acme/web"]
    world.github.mergeable_states["acme/web"] = ["behind"]
    update = world.github.update_branch

    def update_and_advance(full_name, number, sha):
        world.github.advance_mergeable(full_name)
        return update(full_name, number, sha)

    world.github.update_branch = update_and_advance
    merge = world.github.merge_pull

    def merge_and_set_done(full_name, number, **kwargs):
        result = merge(full_name, number, **kwargs)
        if full_name == "acme/api":
            world.tracker.human_status("Done")
        return result

    world.github.merge_pull = merge_and_set_done
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert world.github.updated == [("acme/web", 2)]
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    assert sum("Still merging" in body for body in world.tracker.bodies()) == 1


def test_done_stops_the_run_again_after_the_merge_hands_over_to_the_review_gate():
    # The second pull request is behind, so the merge starts another round,
    # and a person asked for a review in it: the run hands over to the review
    # gate and the merge is over. A Done set while the fixer works is
    # restored with the ordinary status comment before the run goes on.
    world = World()
    world.humans = {
        "plan": [approve_plan],
        "review": [request_changes(labels.REVIEW_CHANGES, "Use a shorter label.")],
    }
    world.plan_repos = ["acme/api", "acme/web"]
    world.github.mergeable_states["acme/web"] = ["behind"]
    update = world.github.update_branch

    def update_and_ask_for_a_review(full_name, number, sha):
        world.github.advance_mergeable(full_name)
        world.tracker.human_add(labels.HUMAN_REVIEW)
        return update(full_name, number, sha)

    world.github.update_branch = update_and_ask_for_a_review

    def fix_and_set_done(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.issue = dataclasses.replace(
            w.tracker.issue, status_kind="completed", status_name="Done"
        )
        return DEFAULTS["fix"](w, text, kwargs)

    world.responses["fix"] = [fix_and_set_done]
    world.humans["review"].append(approve_review)
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert world.github.updated == [("acme/web", 2)]
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    assert (
        M.status_restored("Done", "In Progress", "Canceled") in world.tracker.bodies()
    )


def test_canceled_during_the_merge_still_stops_the_run():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.plan_repos = ["acme/api", "acme/web"]
    merge = world.github.merge_pull

    def merge_and_cancel(full_name, number, **kwargs):
        result = merge(full_name, number, **kwargs)
        world.tracker.issue = dataclasses.replace(
            world.tracker.issue, status_kind="canceled", status_name="Canceled"
        )
        return result

    world.github.merge_pull = merge_and_cancel
    result = run(world, AUTO)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert [m["repo"] for m in world.github.merges] == ["acme/api"]


def test_conflicts_go_to_one_conflict_turn_and_need_a_person():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans["review"] = [approve_review, approve_review]
    world.github.update_branch_ok = False
    world.github.mergeable_states = {"acme/api": ["behind"], "acme/web": ["dirty"]}

    def conflict(w, t, k):
        w.github.mergeable_states = {}
        return change_answer(
            push_all(
                w,
                t,
                resolutions=[
                    {"file": "src/button.ts", "rationale": "kept both handlers"}
                ],
            )
        )

    world.responses["conflict"] = [conflict]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert world.roles().count("conflict") == 1
    prompt = world.calls("conflict")[0]["text"]
    assert "- acme/api #1" in prompt and "- acme/web #2" in prompt
    text = bodies(world)
    assert "acme/web:src/button.ts — resolved: kept both handlers" in text
    assert (
        "an agent resolved merge conflicts; a person must check the resolution" in text
    )


def test_conflicts_that_stay_go_to_a_person():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty"]
    nothing = lambda w, t, k: change_answer(
        [repo_entry(r, b, "", resolutions=[]) for r, b in scope_of(t)]
    )
    world.responses["conflict"] = [nothing]
    world.humans["human"] = [resolve_human(lambda w: w.github.mergeable_states.clear())]
    result = run(world, dataclasses.replace(CFG, conflict_max_attempts=2))
    assert result["status"] == "merged"
    assert world.roles().count("conflict") == 2
    assert (
        "Could not resolve the merge conflicts of acme/api#1 after 2 attempts."
        in bodies(world)
    )


def test_blocked_pull_request_asks_a_person():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["blocked"]
    world.humans["human"] = [resolve_human(lambda w: w.github.mergeable_states.clear())]
    assert run(world)["status"] == "merged"
    assert "Cannot merge acme/api#1 (state: blocked)" in bodies(world)


def test_merge_conflict_answer_and_refusal():
    world = happy_world()
    world.humans["review"] = [approve_review, approve_review]
    world.github.merge_results = [
        {"merged": False, "status": 409, "message": "head moved"},
        {"merged": False, "status": 405, "message": "not mergeable"},
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "not mergeable" in bodies(world)


def test_red_ci_on_the_merge_sha_runs_ci_again():
    world = happy_world()

    def approve_then_ci_breaks(w: World) -> None:
        approve_review(w)
        w.github.ci["sha0001"] = [list(RED)]

    world.humans["review"] = [approve_then_ci_breaks, approve_review]
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert world.github.merges[0]["sha"] == "sha0002"


def test_red_ci_on_the_merge_sha_that_a_person_fixes_without_a_push():
    world = happy_world()

    def approve_then_ci_breaks(w: World) -> None:
        approve_review(w)
        w.github.ci["sha0001"] = [list(RED)]

    world.humans["review"] = [approve_then_ci_breaks]
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
    ]
    result = run(world, dataclasses.replace(CFG, ci_fix_max_attempts=0))
    assert result["status"] == "merged"
    assert world.github.merges[0]["sha"] == "sha0001"


def test_head_that_moved_before_the_merge_restarts_the_loop():
    world = happy_world()
    world.humans["review"] = [approve_review, approve_review]

    def approve_and_push(w: World) -> None:
        approve_review(w)
        w.github.push("acme/api", BRANCH)

    world.humans["review"] = [approve_and_push, approve_review]
    assert run(world)["status"] == "merged"
    assert world.waits.count("review-1") == 1 and "review-2" in world.waits


def test_pr_merged_elsewhere_is_accepted():
    world = happy_world()

    def merge_elsewhere(w: World) -> None:
        approve_review(w)
        w.github.pulls[("acme/api", 1)].merged = True

    world.humans["review"] = [merge_elsewhere]
    assert run(world)["status"] == "merged"
    assert world.github.merges == []


# ------------------------------------------------------------------- gates


def test_label_added_by_a_bot_is_not_accepted():
    world = happy_world()
    world.humans["plan"] = [
        lambda w: w.tracker.add_label(None, labels.PLAN_APPROVED),
        approve_plan,
    ]
    assert run(world)["status"] == "merged"
    assert "was not added by a person" in bodies(world)


def test_needs_human_removed_by_a_bot_is_put_back():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("x"),
        lambda w, t, k: RuntimeError("y"),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["human"] = [
        lambda w: w.tracker.bot_remove(labels.NEEDS_HUMAN),
        resolve_human(),
    ]
    assert run(world)["status"] == "merged"
    assert "was not removed by a person" in bodies(world)


def test_wake_without_a_decision_waits_on_a_fresh_bell():
    world = happy_world()
    bell_ids = []
    world.before_wait = lambda w, name, correlation: (
        bell_ids.append(correlation) if correlation.endswith(":plan-1") else None
    )
    world.humans["plan"] = [lambda w: None, approve_plan]
    world.gate_timeouts = 1
    assert run(world)["status"] == "merged"
    assert "Still waiting for your decision" not in bodies(world)
    assert world.waits[:2] == ["plan-1", "plan-1"]
    assert len(bell_ids) >= 2 and bell_ids[-2] != bell_ids[-1]


def test_tracker_failure_is_retried_and_reported():
    world = happy_world()
    world.github.fail_repo_reads = 3
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “github.repo.acme/api”" in bodies(world)


def test_failure_while_reporting_a_failure_waits_quietly():
    world = happy_world()
    world.tracker.fail_comments = 6

    def heal(w: World, name: str) -> None:
        if ":retry." in name:
            w.tracker.fail_comments = 0

    world.on_sleep = heal
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert any(":retry." in s for s in world.sleeps)


# ------------------------------------------------------------------ replay


def test_replay_reuses_every_checkpoint():
    world = happy_world()
    ctx = FakeContext(world)
    first = run(world, ctx=ctx)
    calls = len(world.agent_calls)
    replay_ctx = FakeContext(world, memo=dict(ctx.memo))
    second = run(world, ctx=replay_ctx)
    assert first == second
    assert len(world.agent_calls) == calls
    outer = lambda names: [n for n in names if not n.endswith(":wait")]
    assert replay_ctx.step_names == outer(ctx.step_names)


def test_require_issue_before_loading():
    engine = make_engine(World())
    with pytest.raises(RuntimeError):
        engine._require_issue()
    assert engine.key == "issue-uuid-1"


def test_a_failed_wait_is_retried_in_process_under_a_new_name():
    world = World()
    ctx = FakeContext(world)
    calls: list[str] = []

    async def flaky(name, event_type, correlation_id, *, timeout=None):
        calls.append(name)
        if len(calls) == 1:
            raise RuntimeError("socket closed")
        return {"ok": True}

    ctx.wait_for_event = flaky  # type: ignore[method-assign]
    engine = make_engine(world, ctx=ctx)
    engine.retry_delays = (0.001,)
    assert asyncio.run(engine._wait("x", "e", "c", 5)) is True
    assert calls == ["0001:x:wait", "0001:x:wait.1"]


# ----------------------------------------------------------- remaining paths


def test_in_process_retries_pause_between_attempts():
    world = happy_world()
    world.github.fail_repo_reads = 1
    engine = make_engine(world)
    engine.retry_delays = (0.001,)
    assert asyncio.run(engine.run())["status"] == "merged"


def test_agent_principal_is_passed_when_configured():
    world = happy_world()
    run(world, dataclasses.replace(CFG, agent_principal="pixi-agent"))
    assert all(c["kwargs"]["principal"] == "pixi-agent" for c in world.agent_calls)


def test_human_gate_doorbell_without_removal_keeps_waiting():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError("x"),
        lambda w, t, k: RuntimeError("y"),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    bell_ids = []
    world.before_wait = lambda w, name, correlation: (
        bell_ids.append(correlation) if correlation.endswith(":human-1") else None
    )
    world.humans["human"] = [lambda w: None, resolve_human()]
    assert run(world)["status"] == "merged"
    assert world.waits[:2] == ["human-1", "human-1"]
    assert len(bell_ids) >= 2 and bell_ids[-2] != bell_ids[-1]
    assert "Still waiting for your decision" not in bodies(world)


def test_blocked_conflict_turn_shows_its_resolutions_to_a_person():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty"]
    blocked = lambda w, t, k: {
        **change_answer(
            [
                repo_entry(
                    r,
                    b,
                    "",
                    resolutions=[{"file": "a.ts", "rationale": "unsure which side"}],
                )
                for r, b in scope_of(t)
            ]
        ),
        "status": "blocked",
        "questions": ["both sides rename the same function"],
    }

    def resolved(w, t, k):
        w.github.mergeable_states.clear()
        return change_answer(
            push_all(w, t, resolutions=[{"file": "a.ts", "rationale": "kept ours"}])
        )

    world.responses["conflict"] = [blocked, resolved]
    world.humans["human"] = [resolve_human()]
    world.humans["review"] = [approve_review, approve_review]
    assert run(world)["status"] == "merged"
    assert "acme/api:a.ts — resolved: unsure which side" in bodies(world)


def test_security_fixer_without_a_push_goes_back_to_review():
    world = happy_world()
    found = lambda w, t, k: review_answer(
        [review_entry(r, b, security=[security_finding()]) for r, b in scope_of(t)]
    )
    world.responses["review"] = [
        found,
        lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)]),
    ]
    world.responses["security_fix"] = [
        lambda w, t, k: change_answer(
            [repo_entry(r, b, "") for r, b in scope_of(t)],
            responses=[
                {
                    "finding": "S1",
                    "outcome": "no_change_needed",
                    "response": "already escaped",
                    "test": "",
                }
            ],
        )
    ]
    assert run(world)["status"] == "merged"
    assert world.roles().count("review") == 2


def test_only_the_conflicting_pull_requests_go_to_the_conflict_turn():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans["review"] = [approve_review, approve_review]
    world.github.mergeable_states = {"acme/api": ["dirty"]}

    def conflict(w, t, k):
        w.github.mergeable_states = {}
        return change_answer(
            push_all(w, t, resolutions=[{"file": "x.ts", "rationale": "both"}])
        )

    world.responses["conflict"] = [conflict]
    assert run(world)["status"] == "merged"
    prompt = world.calls("conflict")[0]["text"]
    assert "- acme/api #1" in prompt and "- acme/web #2" not in prompt


def test_merged_pull_requests_are_skipped_after_a_restart():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans["review"] = [approve_review, approve_review]
    original = world.github.merge_pull

    def merge(repo, number, **kwargs):
        result = original(repo, number, **kwargs)
        if repo == "acme/api":
            world.github.push("acme/web", BRANCH)
        return result

    world.github.merge_pull = merge
    result = run(world)
    assert result["status"] == "merged"
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]


# ------------------------------------------- pushes from earlier rounds of a turn


def test_implementer_push_before_a_question_still_opens_the_pull_request():
    world = happy_world()
    ask = lambda w, t, k: {
        **change_answer(push_all(w, t)),
        "status": "question",
        "questions": ["Keep IE?"],
    }
    nothing_left = lambda w, t, k: change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)]
    )
    world.responses["implement"] = [ask, nothing_left]
    world.humans["input"] = [answer("No.")]
    assert run(world)["status"] == "merged"
    assert world.roles().count("implement") == 2
    assert world.github.merges[0]["sha"] == "sha0001"
    assert "found nothing to change" not in bodies(world)


def test_conflict_push_before_a_question_still_counts_as_resolved():
    world = happy_world()
    world.humans["review"] = [approve_review, approve_review]
    world.github.mergeable_states["acme/api"] = ["dirty"]

    def ask(w, t, k):
        w.github.mergeable_states = {}
        return {
            **change_answer(
                push_all(
                    w,
                    t,
                    resolutions=[
                        {"file": "src/button.ts", "rationale": "kept both handlers"}
                    ],
                )
            ),
            "status": "question",
            "questions": ["Keep the old handler too?"],
        }

    nothing_left = lambda w, t, k: change_answer(
        [repo_entry(r, b, "", resolutions=[]) for r, b in scope_of(t)]
    )
    world.responses["conflict"] = [ask, nothing_left]
    world.humans["input"] = [answer("Yes.")]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert world.roles().count("conflict") == 2
    assert (
        "an agent resolved merge conflicts; a person must check the resolution"
        in bodies(world)
    )


def test_review_push_before_a_block_runs_ci_before_the_risk_step():
    world = happy_world()
    stuck = lambda w, t, k: {
        **review_answer(
            [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(t)]
        ),
        "status": "blocked",
        "blockers": ["cannot run the e2e suite"],
    }
    clean = lambda w, t, k: review_answer([review_entry(r, b) for r, b in scope_of(t)])
    world.responses["review"] = [stuck, clean]
    world.github.ci["sha0002"] = [list(RED)]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    roles = world.roles()
    assert roles.index("ci_fix") < roles.index("risk")


def test_ci_fix_push_before_a_question_waits_for_ci_again():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    ask = lambda w, t, k: {
        **change_answer(push_all(w, t, diagnosis=dict(DIAGNOSIS))),
        "status": "question",
        "questions": ["Is the new timeout acceptable?"],
    }
    nothing_left = lambda w, t, k: change_answer(
        [repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS)) for r, b in scope_of(t)]
    )
    world.responses["ci_fix"] = [ask, nothing_left]
    world.humans["input"] = [answer("Yes.")]
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 2
    assert world.github.merges[0]["sha"] == "sha0002"


def test_false_push_claim_after_an_earlier_real_push_still_goes_to_a_person():
    world = happy_world()
    ask = lambda w, t, k: {
        **change_answer(push_all(w, t)),
        "status": "question",
        "questions": ["Keep IE?"],
    }
    claims_push = lambda w, t, k: change_answer(
        [repo_entry(r, b, "sha9999") for r, b in scope_of(t)]
    )
    nothing_left = lambda w, t, k: change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)]
    )
    world.responses["implement"] = [ask, claims_push, nothing_left]
    world.humans["input"] = [answer("No.")]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "The agent reported a push to acme/api" in bodies(world)
    assert world.github.merges[0]["sha"] == "sha0001"


def test_skip_before_a_change_turn_stops_before_any_github_read():
    world = World()
    approved = []

    def approve(w: World) -> None:
        approve_plan(w)
        approved.append(True)

    world.humans = {"plan": [approve], "human": [resolve_human()]}
    original = world.tracker.list_comments

    def list_comments(issue):
        # The person adds pixi-skip right after the plan gate.
        if (
            approved
            and world.tracker.issue.status_name != "Canceled"
            and labels.SKIP not in world.tracker.label_names
        ):
            world.tracker.human_add(labels.SKIP)
        return original(issue)

    def github_down(repo, branch):
        raise RuntimeError("GitHub 500")

    world.tracker.list_comments = list_comments
    world.github.branch_head = github_down
    _stopped_by_skip(world)
    assert "Technical failure" not in bodies(world)
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


# ------------------------------------------- pixi-skip set during a long step


def _skip_during(role: str):
    from _mi_issue_forge_fakes import DEFAULTS

    def respond(w: World, t: str, k: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return DEFAULTS[role](w, t, k)

    return respond


def _close_when_stopped(world: World) -> None:
    """The person cancels the issue and removes the stop label."""

    def close(w: World) -> None:
        w.tracker.human_status("Canceled")
        w.tracker.human_remove(labels.SKIP)
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [close]


def _stopped_by_skip(world: World) -> None:
    _close_when_stopped(world)
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert "Stopped because of the `pixi-skip` label." in bodies(world)


def test_skip_during_the_implementer_turn_opens_no_pull_request():
    world = happy_world()
    world.responses["implement"] = [_skip_during("implement")]
    _stopped_by_skip(world)
    assert world.github.pulls == {}
    assert "Pull requests opened" not in bodies(world)


def test_skip_during_the_review_turn_runs_no_risk_turn():
    world = happy_world()
    world.responses["review"] = [_skip_during("review")]
    _stopped_by_skip(world)
    assert "risk" not in world.roles()


def test_skip_during_the_planner_turn_runs_no_plan_check():
    world = happy_world()
    world.responses["planner"] = [_skip_during("planner")]
    _stopped_by_skip(world)
    assert "plan_check" not in world.roles()


def test_skip_during_a_flaky_ci_fix_turn_re_runs_nothing():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}

    def flaky(w: World, t: str, k: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return change_answer(
            [
                repo_entry(
                    r, b, "", diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"}
                )
                for r, b in scope_of(t)
            ]
        )

    world.responses["ci_fix"] = [flaky]
    _stopped_by_skip(world)
    assert world.github.reruns == []


def test_skip_during_the_plan_check_turn_posts_no_plan_gate():
    world = happy_world()
    world.responses["plan_check"] = [_skip_during("plan_check")]
    _stopped_by_skip(world)
    assert labels.PLAN_READY not in world.tracker.label_names
    assert "mi-issue-forge-gate:task0001abcd:plan-1" not in bodies(world)


def test_skip_during_the_risk_turn_posts_no_review_gate():
    world = happy_world()
    world.responses["risk"] = [_skip_during("risk")]
    _stopped_by_skip(world)
    assert labels.REVIEW_READY not in world.tracker.label_names
    assert "Human code review needed" not in bodies(world)


def test_tracker_failure_inside_a_help_request_waits_quietly():
    world = happy_world()
    down = {"reads": 0}
    original_repo = world.github.repo
    original_get = world.tracker.get_issue

    def repo(full_name):
        if world.github.fail_repo_reads == 1:
            # The GitHub step fails for good; the tracker goes down with it.
            down["reads"] = 3
        return original_repo(full_name)

    def get_issue(issue_id):
        if down["reads"] > 0:
            down["reads"] -= 1
            raise RuntimeError("tracker down")
        return original_get(issue_id)

    world.github.fail_repo_reads = 3
    world.github.repo = repo
    world.tracker.get_issue = get_issue
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    text = bodies(world)
    assert text.count("Technical failure") == 1
    assert "Technical failure in step “github.repo.acme/api”" in text
    assert any(":retry.issue.read" in s for s in world.sleeps)


# ------------------------------------- pixi-human-review set right before merge


def _label_while_waiting_for_mergeability(world: World) -> None:
    world.github.mergeable_states["acme/api"] = ["unknown"]
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": "pending"}
    ]

    def on_sleep(w: World, name: str) -> None:
        if ":merge.retry." in name:
            w.tracker.human_add(labels.HUMAN_REVIEW)
            w.github.advance_mergeable("acme/api")

    world.on_sleep = on_sleep


def test_human_review_label_set_while_waiting_to_merge_goes_to_the_review_gate():
    world = happy_world()
    _label_while_waiting_for_mergeability(world)
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert result["sampled"] is False
    assert "review-1" in world.waits
    assert labels.AUTO_MERGED not in world.tracker.label_names
    assert labels.SAMPLED not in world.tracker.label_names
    assert "Approved: Ada" in bodies(world)


def test_human_review_label_after_the_first_merge_gates_the_remaining_pull_requests():
    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    original = world.github.merge_pull

    def merge_pull(repo, number, **kwargs):
        result = original(repo, number, **kwargs)
        if repo == "acme/api":
            world.tracker.human_add(labels.HUMAN_REVIEW)
        return result

    world.github.merge_pull = merge_pull
    result = run(world, AUTO)
    # acme/api went in without human review.
    assert result["auto_merged"] is True
    assert labels.AUTO_MERGED in world.tracker.label_names
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    gate = next(b for b in world.tracker.bodies() if "Human code review needed" in b)
    review_list, merged_block = gate.split("\n\nAlready merged", 1)
    assert "acme/web/pull/2" in review_list
    assert "acme/api/pull/1" not in review_list
    assert merged_block.startswith(
        ", not part of this review (reverting is up to a person):\n"
        "- [acme/api#1](https://github.com/acme/api/pull/1)\n\n"
    )
    done = world.tracker.bodies()[-1]
    assert (
        "- [acme/api#1](https://github.com/acme/api/pull/1) — approved: "
        "automatically, without human review (low)\n"
        "- [acme/web#2](https://github.com/acme/web/pull/2) — approved: Ada\n\n"
        "Risk: low. Approved: per pull request, see above."
    ) in done


def test_human_review_label_left_on_after_approval_asks_only_once():
    world = happy_world()
    _label_while_waiting_for_mergeability(world)
    assert run(world, AUTO)["status"] == "merged"
    assert [w for w in world.waits if w.startswith("review-")] == ["review-1"]
    assert len(world.github.merges) == 1


SWITCH_COMMENT = (
    "⚖️ **Switched to human review**\n\n"
    "`pixi-human-review` was added after the risk decision. The earlier "
    "low-risk decision no longer applies: the pull requests not merged yet "
    "wait for human review."
)


def test_switch_to_human_review_is_explained_in_a_comment():
    world = happy_world()
    _label_while_waiting_for_mergeability(world)
    assert run(world, AUTO)["status"] == "merged"
    texts = world.tracker.bodies()
    assert texts.count(SWITCH_COMMENT) == 1
    risk = next(
        i for i, b in enumerate(texts) if "Low risk: merging without human review." in b
    )
    gate = next(i for i, b in enumerate(texts) if "Human code review needed" in b)
    assert risk < texts.index(SWITCH_COMMENT) < gate


def _medium_risk(world: World) -> None:
    world.responses["risk"] = [lambda w, text, kwargs: risk_answer(text, "medium")]


def test_review_gate_on_the_human_path_lists_pull_requests_already_merged():
    world = World()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans = {"plan": [approve_plan], "review": [approve_review, approve_review]}
    _medium_risk(world)
    original = world.github.merge_pull
    moved = []

    def merge_pull(repo, number, **kwargs):
        result = original(repo, number, **kwargs)
        if repo == "acme/api" and not moved:
            # The other branch moves before it is merged: the loop runs again.
            moved.append(world.github.push("acme/web", BRANCH))
        return result

    world.github.merge_pull = merge_pull
    assert run(world, AUTO)["status"] == "merged"
    gates = [b for b in world.tracker.bodies() if "Human code review needed" in b]
    assert len(gates) == 2
    assert "Already merged" not in gates[0]
    assert (
        "Already merged, not part of this review (reverting is up to a person):\n"
        "- [acme/api#1](https://github.com/acme/api/pull/1)"
    ) in gates[1]


def _merge_by_hand(repo: str, number: int, login: str):
    def act(world: World) -> None:
        pull = world.github.pulls[(repo, number)]
        pull.merged = True
        pull.merged_by = login

    return act


def test_done_names_a_pull_request_merged_by_hand_next_to_an_approved_one():
    world = World()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans = {
        "plan": [approve_plan],
        "review": [
            lambda w: (_merge_by_hand("acme/api", 1, "grace")(w), approve_review(w))
        ],
    }
    _medium_risk(world)
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert [m["repo"] for m in world.github.merges] == ["acme/web"]
    assert labels.AUTO_MERGED not in world.tracker.label_names
    done = world.tracker.bodies()[-1]
    assert (
        "- [acme/api#1](https://github.com/acme/api/pull/1) — merged outside the "
        "workflow by @grace\n"
        "- [acme/web#2](https://github.com/acme/web/pull/2) — approved: Ada\n\n"
        "Risk: medium. Approved: per pull request, see above."
    ) in done


def test_done_names_a_hand_merge_next_to_an_auto_merge_and_samples_the_run():
    world = World()
    world.plan_repos = ["acme/api", "acme/web"]
    world.humans = {"plan": [approve_plan]}
    world.github.mergeable_states["acme/api"] = ["unknown"]
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": "pending"}
    ]

    def on_sleep(w: World, name: str) -> None:
        if ":merge.retry.acme/api" in name:
            _merge_by_hand("acme/api", 1, "grace")(w)
            w.github.advance_mergeable("acme/api")

    world.on_sleep = on_sleep
    result = run(world, dataclasses.replace(AUTO, sample_rate=1.0))
    assert result["auto_merged"] is True
    assert result["sampled"] is True
    assert {labels.AUTO_MERGED, labels.SAMPLED} <= set(world.tracker.label_names)
    done = world.tracker.bodies()[-1]
    assert (
        "- [acme/api#1](https://github.com/acme/api/pull/1) — merged outside the "
        "workflow by @grace\n"
        "- [acme/web#2](https://github.com/acme/web/pull/2) — approved: "
        "automatically, without human review (low)\n\n"
        "Risk: low. Approved: per pull request, see above.\n\n"
        "🔎 Selected for after-the-fact human review"
    ) in done


def test_done_names_auto_approved_and_hand_merged_pull_requests_in_one_run():
    world = World()
    world.github.repos["acme/docs"] = {"default_branch": "main"}
    world.plan_repos = ["acme/api", "acme/web", "acme/docs"]
    world.humans = {
        "plan": [approve_plan],
        "review": [
            lambda w: (_merge_by_hand("acme/docs", 3, "lin")(w), approve_review(w))
        ],
    }
    original = world.github.merge_pull

    def merge_pull(repo, number, **kwargs):
        result = original(repo, number, **kwargs)
        if repo == "acme/api":
            world.tracker.human_add(labels.HUMAN_REVIEW)
        return result

    world.github.merge_pull = merge_pull
    result = run(world, AUTO)
    assert result["auto_merged"] is True
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    done = world.tracker.bodies()[-1]
    assert (
        "- [acme/api#1](https://github.com/acme/api/pull/1) — approved: "
        "automatically, without human review (low)\n"
        "- [acme/web#2](https://github.com/acme/web/pull/2) — approved: Ada\n"
        "- [acme/docs#3](https://github.com/acme/docs/pull/3) — merged outside the "
        "workflow by @lin\n\n"
        "Risk: low. Approved: per pull request, see above."
    ) in done


def test_done_without_approvals_when_every_pull_request_was_merged_by_hand():
    world = World()
    world.humans = {
        "plan": [approve_plan],
        "review": [
            lambda w: (_merge_by_hand("acme/api", 1, "grace")(w), approve_review(w))
        ],
    }
    _medium_risk(world)
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert world.github.merges == []
    # Noticed in the merge phase: the comment comes there as well.
    assert world.tracker.bodies()[-2] == _outside_comment("acme/api", 1, "grace")
    done = world.tracker.bodies()[-1]
    assert done.endswith(
        "- [acme/api#1](https://github.com/acme/api/pull/1) — merged outside the "
        "workflow by @grace\n\n"
        "Risk: medium."
    )


def test_a_hand_merge_on_the_auto_route_is_not_an_auto_merge():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.github.mergeable_states["acme/api"] = ["unknown"]
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": "pending"}
    ]

    def on_sleep(w: World, name: str) -> None:
        if ":merge.retry.acme/api" in name:
            _merge_by_hand("acme/api", 1, "grace")(w)

    world.on_sleep = on_sleep
    result = run(world, dataclasses.replace(AUTO, sample_rate=1.0))
    assert result["auto_merged"] is False
    assert result["sampled"] is False
    assert not {labels.AUTO_MERGED, labels.SAMPLED} & set(world.tracker.label_names)
    assert world.tracker.bodies()[-1].endswith("workflow by @grace\n\nRisk: low.")


def test_a_pull_request_the_workflow_merged_stays_merged_by_the_workflow():
    world = World()
    world.github.create_pull("acme/api", head=BRANCH, base="main", title="t", body="b")
    world.github.pulls[("acme/api", 1)].merged = True
    engine = make_engine(world)
    pr = {
        "repo": "acme/api",
        "number": 1,
        "head_sha": "s",
        "merged": True,
        "merged_by": "auto",
    }
    asyncio.run(engine._refresh_pr(pr))
    assert pr["merged_by"] == "auto"


# ------------------------------- pull requests merged by hand while the run works


def _outside_comment(repo: str, number: int, login: str) -> str:
    return (
        f"ℹ️ [{repo}#{number}](https://github.com/{repo}/pull/{number}) was merged "
        f"outside the workflow by @{login}. The workflow no longer changes it; "
        "reverting it, if needed, is up to a person."
    )


def _two_repos(world: World) -> World:
    world.plan_repos = ["acme/api", "acme/web"]
    return world


def _on_ci_merge(world: World, *pulls: tuple[str, int]) -> None:
    original = world.github.check_runs
    first = True

    def check_runs(repo, sha):
        nonlocal first
        if repo == "acme/web" and first:
            first = False
            return [{"name": "test", "status": "queued"}]
        return original(repo, sha)

    def on_ci_wait(w: World, correlation: str) -> None:
        for repo, number in pulls:
            _merge_by_hand(repo, number, "grace")(w)

    world.github.check_runs = check_runs
    world.on_ci_wait = on_ci_wait


def test_every_pull_request_merged_by_hand_during_ci_ends_the_run():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}
    world.github.ci_by_repo["acme/api"] = [RED]
    _on_ci_merge(world, ("acme/api", 1), ("acme/web", 2))
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["risk"] is None
    assert world.roles() == ["planner", "plan_check", "implement"]
    assert world.waits == ["plan-1"]
    texts = world.tracker.bodies()
    assert _outside_comment("acme/api", 1, "grace") in texts
    assert _outside_comment("acme/web", 2, "grace") in texts
    assert not any("CI results" in b for b in texts)
    # No risk decision yet: the final comment has no footer.
    assert texts[-1].endswith(
        "- [acme/api#1](https://github.com/acme/api/pull/1) — merged outside the "
        "workflow by @grace\n"
        "- [acme/web#2](https://github.com/acme/web/pull/2) — merged outside the "
        "workflow by @grace"
    )
    assert world.tracker.statuses[-1] == "done"
    assert not set(labels.RISK_LABELS.values()) & set(world.tracker.label_names)


def test_red_ci_on_a_pull_request_merged_by_hand_is_not_fixed():
    world = _two_repos(happy_world())
    world.github.ci_by_repo["acme/api"] = [RED]
    _on_ci_merge(world, ("acme/api", 1))
    assert run(world)["status"] == "merged"
    assert "ci_fix" not in world.roles()
    ci = next(b for b in world.tracker.bodies() if "CI results" in b)
    assert "acme/web#2" in ci and "acme/api#1" not in ci
    assert [m["repo"] for m in world.github.merges] == ["acme/web"]


def test_a_pull_request_merged_by_hand_during_ci_leaves_the_review_scope():
    world = _two_repos(happy_world())
    _on_ci_merge(world, ("acme/api", 1))
    assert run(world)["status"] == "merged"
    assert scope_of(world.calls("review")[0]["text"]) == [("acme/web", BRANCH)]
    assert "acme/api #1" not in world.calls("risk")[0]["text"]
    assert world.tracker.bodies().count(_outside_comment("acme/api", 1, "grace")) == 1
    gate = next(b for b in world.tracker.bodies() if "Human code review needed" in b)
    assert "Already merged, not part of this review" in gate and "acme/api#1" in gate


def test_merges_by_hand_during_the_review_turn_end_the_run():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}

    def review(w: World, text: str, kwargs: dict) -> dict:
        entries = [
            review_entry(r, b, w.github.push(r, b), security=[security_finding()])
            for r, b in scope_of(text)
        ]
        _merge_by_hand("acme/api", 1, "grace")(w)
        _merge_by_hand("acme/web", 2, "grace")(w)
        return review_answer(entries)

    world.responses["review"] = [review]
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert world.roles() == ["planner", "plan_check", "implement", "review"]
    assert world.tracker.bodies()[-1].endswith("merged outside the workflow by @grace")


def test_a_security_fix_skips_a_pull_request_merged_by_hand_during_the_review():
    world = _two_repos(happy_world())

    def review(w: World, text: str, kwargs: dict) -> dict:
        entries = [
            review_entry(r, b, security=[security_finding()]) for r, b in scope_of(text)
        ]
        _merge_by_hand("acme/api", 1, "grace")(w)
        return review_answer(entries)

    world.responses["review"] = [review, _review_clean]
    assert run(world)["status"] == "merged"
    fix = world.calls("security_fix")[0]["text"]
    assert scope_of(fix) == [("acme/web", BRANCH)]
    assert ids_of(fix, "S") == ["S1"]


def _review_clean(w: World, text: str, kwargs: dict) -> dict:
    return review_answer([review_entry(r, b) for r, b in scope_of(text)])


def test_merges_by_hand_during_the_risk_turn_skip_gate_2():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}

    def risk(w: World, text: str, kwargs: dict) -> dict:
        _merge_by_hand("acme/api", 1, "grace")(w)
        _merge_by_hand("acme/web", 2, "grace")(w)
        return risk_answer(text, "medium")

    world.responses["risk"] = [risk]
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert result["risk"] == "medium"
    assert "review-1" not in world.waits
    assert not any("Human code review needed" in b for b in world.tracker.bodies())
    assert world.tracker.bodies()[-1].endswith(
        "merged outside the workflow by @grace\n\nRisk: medium."
    )


def test_the_risk_turn_after_a_partial_merge_looks_only_at_open_pull_requests():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}
    original = world.github.merge_pull
    moved = []

    def merge_pull(repo, number, **kwargs):
        result = original(repo, number, **kwargs)
        if repo == "acme/api" and not moved:
            moved.append(world.github.push("acme/web", BRANCH))
        return result

    world.github.merge_pull = merge_pull
    assert run(world, AUTO)["status"] == "merged"
    risks = world.calls("risk")
    assert len(risks) == 2
    assert "acme/api #1" in risks[0]["text"]
    assert "acme/api #1" not in risks[1]["text"]
    assert "acme/web #2" in risks[1]["text"]


def test_change_requests_skip_a_pull_request_merged_by_hand_at_gate_2():
    world = _two_repos(World())
    _medium_risk(world)

    def merge_and_request(w: World) -> None:
        _merge_by_hand("acme/api", 1, "grace")(w)
        request_changes(labels.REVIEW_CHANGES, "Rename the button.")(w)

    world.humans = {
        "plan": [approve_plan],
        "review": [merge_and_request, approve_review],
    }
    api_head = None

    def fix(w: World, text: str, kwargs: dict) -> dict:
        nonlocal api_head
        api_head = w.github.branches[("acme/api", BRANCH)]
        return DEFAULTS["fix"](w, text, kwargs)

    world.responses["fix"] = [fix]
    assert run(world, AUTO)["status"] == "merged"
    assert scope_of(world.calls("fix")[0]["text"]) == [("acme/web", BRANCH)]
    assert world.github.branches[("acme/api", BRANCH)] == api_head
    assert world.tracker.bodies().count(_outside_comment("acme/api", 1, "grace")) == 1
    gates = [b for b in world.tracker.bodies() if "Human code review needed" in b]
    assert "Already merged" in gates[-1] and "acme/api#1" in gates[-1]


def test_change_requests_after_every_pull_request_was_merged_by_hand_end_the_run():
    world = _two_repos(World())
    _medium_risk(world)

    def merge_and_request(w: World) -> None:
        _merge_by_hand("acme/api", 1, "grace")(w)
        _merge_by_hand("acme/web", 2, "grace")(w)
        request_changes(labels.REVIEW_CHANGES, "Rename the button.")(w)

    world.humans = {"plan": [approve_plan], "review": [merge_and_request]}
    result = run(world, AUTO)
    assert result["status"] == "merged"
    assert "fix" not in world.roles()
    texts = world.tracker.bodies()
    assert (
        "⚠️ The requested changes were not made: every pull request was merged "
        "outside the workflow while Gate 2 was waiting. Open a new issue for them."
    ) in texts
    assert labels.REVIEW_CHANGES not in world.tracker.label_names
    assert texts[-1].endswith("merged outside the workflow by @grace\n\nRisk: medium.")


# ---------------------------------- only the head the review accepted is merged


def _risk_low_answer(w: World, text: str, kwargs: dict) -> dict:
    return risk_answer(text)


def test_a_push_during_the_risk_turn_runs_the_whole_loop_again():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}
    pushed = []

    def risk(w: World, text: str, kwargs: dict) -> dict:
        pushed.append(w.github.push("acme/api", BRANCH))
        return risk_answer(text)

    world.responses["risk"] = [risk, _risk_low_answer]
    assert run(world, AUTO)["status"] == "merged"
    assert len(world.calls("review")) == 2
    assert len(world.calls("risk")) == 2
    api = next(m for m in world.github.merges if m["repo"] == "acme/api")
    assert api["sha"] == pushed[0]


def test_a_push_while_gate_2_waits_runs_the_whole_loop_again_after_an_answer():
    world = _two_repos(World())
    _medium_risk(world)

    def push_and_request(w: World) -> None:
        w.github.push("acme/api", BRANCH)
        request_changes(labels.REVIEW_CHANGES, "Keep the old label.")(w)

    def answer_only(w: World, text: str, kwargs: dict) -> dict:
        return change_answer(
            [repo_entry(r, b, "") for r, b in scope_of(text)],
            responses=[
                {"request": i, "outcome": "changed", "response": "kept as it is"}
                for i in ids_of(text, "R")
            ],
        )

    world.humans = {
        "plan": [approve_plan],
        "review": [push_and_request, approve_review, approve_review],
    }
    world.responses["fix"] = [answer_only]
    assert run(world, AUTO)["status"] == "merged"
    assert len(world.calls("review")) == 2
    assert [w for w in world.waits if w.startswith("review-")] == [
        "review-1",
        "review-2",
        "review-3",
    ]


def _foreign_comment(repo: str, number: int) -> str:
    return (
        f"🔁 New commits on [{repo}#{number}](https://github.com/{repo}/pull/{number}) "
        "did not come from the reviewer: the review runs again on the new state."
    )


def test_a_foreign_push_during_the_review_turn_gets_a_new_review():
    world = happy_world()
    pushed = []

    def review(w: World, text: str, kwargs: dict) -> dict:
        pushed.append(w.github.push("acme/api", BRANCH))
        return _review_clean(w, text, kwargs)

    world.responses["review"] = [review, _review_clean]
    assert run(world)["status"] == "merged"
    reviews = world.calls("review")
    assert len(reviews) == 2
    assert f"check that `git rev-parse HEAD` is `{pushed[0]}`" in reviews[1]["text"]
    assert _foreign_comment("acme/api", 1) in world.tracker.bodies()
    assert world.github.merges[0]["sha"] == pushed[0]


def test_a_push_on_top_of_the_reviewers_push_gets_a_new_review():
    world = happy_world()

    def review(w: World, text: str, kwargs: dict) -> dict:
        entries = [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(text)]
        w.github.push("acme/api", BRANCH)
        return review_answer(entries)

    world.responses["review"] = [review, _review_clean]
    assert run(world)["status"] == "merged"
    assert len(world.calls("review")) == 2
    assert _foreign_comment("acme/api", 1) in world.tracker.bodies()


def test_a_commit_another_committer_made_counts_as_foreign():
    world = happy_world()

    def review(w: World, text: str, kwargs: dict) -> dict:
        entries = []
        for r, b in scope_of(text):
            sha = w.github.push(r, b)
            w.github.commit_committers[sha] = "ada@example.com"
            entries.append(review_entry(r, b, sha))
        return review_answer(entries)

    world.responses["review"] = [review, _review_clean]
    assert run(world)["status"] == "merged"
    assert len(world.calls("review")) == 2


def test_the_reviewers_own_push_needs_no_new_review():
    world = happy_world()

    def review(w: World, text: str, kwargs: dict) -> dict:
        return review_answer(
            [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(text)]
        )

    world.responses["review"] = [review]
    assert run(world)["status"] == "merged"
    assert len(world.calls("review")) == 1
    assert not any(b.startswith("🔁") for b in world.tracker.bodies())


def test_a_ci_fix_after_the_reviewers_push_gets_a_new_review():
    world = happy_world()
    # implement head green, review head red, CI-fix head green
    world.github.ci_by_repo = {"acme/api": [GREEN, RED]}

    def review(w: World, text: str, kwargs: dict) -> dict:
        return review_answer(
            [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(text)]
        )

    world.responses["review"] = [review, _review_clean]
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert len(world.calls("review")) == 2
    # The CI fixer's push is the agent's own: no foreign-push comment.
    assert not any(b.startswith("🔁") for b in world.tracker.bodies())


def test_risk_notes_leave_out_a_pull_request_merged_by_hand():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.responses["ci_fix"] = [
        lambda w, t, k: change_answer(
            [
                repo_entry(
                    r, b, "", diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"}
                )
                for r, b in scope_of(t)
            ]
        )
    ]

    def review(w: World, text: str, kwargs: dict) -> dict:
        _merge_by_hand("acme/api", 1, "grace")(w)
        return _review_clean(w, text, kwargs)

    world.responses["review"] = [review]
    assert run(world, AUTO)["status"] == "merged"
    assert world.github.reruns == [("acme/api", "sha0001")]
    risk = world.calls("risk")[0]["text"]
    assert "acme/web #2" in risk
    assert "passed only after re-running" not in risk


# --------------------------------- review turns: hand merges, rounds, skips


def test_no_new_review_comment_for_a_pull_request_merged_by_hand_in_the_review():
    world = _two_repos(World())
    world.humans = {"plan": [approve_plan]}

    def review(w: World, text: str, kwargs: dict) -> dict:
        w.github.push("acme/api", BRANCH)
        _merge_by_hand("acme/api", 1, "grace")(w)
        return _review_clean(w, text, kwargs)

    world.responses["review"] = [review]
    assert run(world, AUTO)["status"] == "merged"
    texts = world.tracker.bodies()
    assert not any(b.startswith("🔁") for b in texts)
    assert _outside_comment("acme/api", 1, "grace") in texts
    assert len(world.calls("review")) == 1


def _blocked_review(entries: list[dict]) -> dict:
    return {"status": "blocked", "repositories": entries, "blockers": ["npm is down"]}


def test_a_skipped_finding_of_a_blocked_review_round_still_counts():
    world = World()
    world.humans = {
        "plan": [approve_plan],
        "human": [resolve_human()],
        "review": [approve_review],
    }

    def blocked(w: World, text: str, kwargs: dict) -> dict:
        return _blocked_review(
            [
                review_entry(r, b, code=[_skipped_cache_finding()])
                for r, b in scope_of(text)
            ]
        )

    world.responses["review"] = [blocked, _review_clean]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert "a correctness finding was skipped: acme/api:src/cache.ts" in risk


def test_the_push_of_a_blocked_review_round_is_the_reviewers_own():
    world = World()
    world.humans = {"plan": [approve_plan], "human": [resolve_human()]}

    def blocked(w: World, text: str, kwargs: dict) -> dict:
        return _blocked_review(
            [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(text)]
        )

    world.responses["review"] = [blocked, _review_clean]
    assert run(world, AUTO)["status"] == "merged"
    assert not any(b.startswith("🔁") for b in world.tracker.bodies())
    assert len(world.calls("review")) == 2


def test_a_finding_repeated_after_a_blocked_review_round_is_listed_once():
    world = happy_world()
    world.humans["human"] = [resolve_human()]

    def blocked(w: World, text: str, kwargs: dict) -> dict:
        return _blocked_review(
            [
                review_entry(r, b, code=[_skipped_cache_finding()])
                for r, b in scope_of(text)
            ]
        )

    def again(w: World, text: str, kwargs: dict) -> dict:
        return review_answer(
            [
                review_entry(r, b, code=[_skipped_cache_finding()])
                for r, b in scope_of(text)
            ]
        )

    world.responses["review"] = [blocked, again]
    assert run(world, AUTO)["status"] == "merged"
    assert world.calls("risk")[0]["text"].count("cache key misses the tenant id") == 1


def _earlier(status: str):
    def review(w: World, text: str, kwargs: dict) -> dict:
        answer = _review_clean(w, text, kwargs)
        answer["earlier_skipped"] = [
            {"finding": i, "status": status, "evidence": "src/cache.ts:3 checked"}
            for i in ids_of(text, "K")
        ]
        return answer

    return review


def _skip_then_security(w: World, text: str, kwargs: dict) -> dict:
    return review_answer(
        [
            review_entry(
                r, b, code=[_skipped_cache_finding()], security=[security_finding()]
            )
            for r, b in scope_of(text)
        ]
    )


def test_a_later_review_round_can_close_an_earlier_skipped_finding():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.responses["review"] = [_skip_then_security, _earlier("fixed")]
    result = run(world, AUTO)
    assert result["auto_merged"] is True
    second = world.calls("review")[1]["text"]
    assert "# Earlier skipped findings" in second
    assert ids_of(second, "K") == ["K1"]
    assert "cache key misses the tenant id" in second


def test_an_earlier_skipped_finding_still_present_keeps_blocking_auto_merge():
    world = happy_world()
    world.responses["review"] = [_skip_then_security, _earlier("still_present")]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    assert len(world.calls("review")) == 2


def test_the_review_schema_shows_earlier_skipped_with_valid_values():
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.responses["review"] = [_skip_then_security, _earlier("fixed")]
    run(world, AUTO)
    for call in world.calls("review"):
        assert '"earlier_skipped": [' in call["text"]
        assert '"status": "fixed | still_present"' in call["text"]
    assert "fixed or still_present" not in world.calls("review")[1]["text"]


def test_an_earlier_skipped_entry_without_earlier_findings_needs_no_repair():
    world = World()
    world.humans = {"plan": [approve_plan]}

    def stray(w: World, text: str, kwargs: dict) -> dict:
        answer = _review_clean(w, text, kwargs)
        answer["earlier_skipped"] = [
            {"finding": "K1", "status": "fixed", "evidence": "src/a.ts:1"}
        ]
        return answer

    world.responses["review"] = [stray]
    assert run(world, AUTO)["status"] == "merged"
    assert [c["step"] for c in world.calls("review")] == [
        c["step"] for c in world.calls("review") if not c["step"].endswith(".repair")
    ]
    assert len(world.calls("review")) == 1


def test_a_made_up_earlier_id_closes_nothing():
    world = happy_world()
    world.humans["human"] = [resolve_human()]

    def blocked_made_up(w: World, text: str, kwargs: dict) -> dict:
        answer = _blocked_review([review_entry(r, b) for r, b in scope_of(text)])
        answer["earlier_skipped"] = [
            {"finding": "K7", "status": "fixed", "evidence": "src/cache.ts:3"}
        ]
        return answer

    world.responses["review"] = [
        _skip_then_security,
        blocked_made_up,
        _earlier("still_present"),
    ]
    result = run(world, AUTO)
    assert result["auto_merged"] is False
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert "cache key misses the tenant id" in risk


def test_an_earlier_skipped_finding_of_a_pull_request_out_of_scope_stays():
    world = _two_repos(happy_world())

    def first(w: World, text: str, kwargs: dict) -> dict:
        entries = [
            review_entry(
                r,
                b,
                code=[_skipped_cache_finding()],
                security=[security_finding()] if r == "acme/web" else [],
            )
            for r, b in scope_of(text)
        ]
        _merge_by_hand("acme/api", 1, "grace")(w)
        return review_answer(entries)

    world.responses["review"] = [first, _earlier("fixed")]
    run(world, AUTO)
    second = world.calls("review")[1]["text"]
    assert ids_of(second, "K") == ["K1"]
    assert "- K1: acme/web src/cache.ts:3" in second
    assert "acme/api src/cache.ts" not in second
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert "a correctness finding was skipped: acme/api:src/cache.ts" in risk
    assert "acme/web:src/cache.ts" not in risk


def test_an_invalid_earlier_skipped_entry_without_earlier_findings_needs_no_repair():
    world = World()
    world.humans = {"plan": [approve_plan]}

    def invalid(w: World, text: str, kwargs: dict) -> dict:
        answer = _review_clean(w, text, kwargs)
        answer["earlier_skipped"] = [
            {"finding": "K1", "status": "still present", "evidence": "src/a.ts:1"}
        ]
        return answer

    world.responses["review"] = [invalid]
    assert run(world, AUTO)["status"] == "merged"
    assert [c["step"].rsplit(".", 1)[-1] for c in world.calls("review")] == ["review"]
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


def test_a_failed_wait_that_is_not_a_timeout_asks_a_person_and_is_logged():
    world = happy_world()
    world.humans["human"] = [resolve_human()]

    broken = {"left": 3}

    class BrokenWaitContext(FakeContext):
        async def wait_for_event(
            self, name, event_type, correlation_id, *, timeout=None
        ):
            if correlation_id.endswith(":plan-1") and broken["left"]:
                broken["left"] -= 1
                raise RuntimeError("context RPC failed: database unavailable")
            return await super().wait_for_event(
                name, event_type, correlation_id, timeout=timeout
            )

    ctx = BrokenWaitContext(world)
    # Checkpointed and asked to a person like any other external call; the
    # gate then looks again and waits for its decision.
    assert run(world, CFG, ctx)["status"] == "merged"
    text = bodies(world)
    assert "Technical failure in step “wait.gate.task0001abcd:plan-1”" in text
    assert "database unavailable" in text
    assert world.waits == ["human-1", "plan-1", "review-1"]
    failed = [
        entry for entry in ctx.logs if entry["event"] == "mi_issue_forge_wait_failed"
    ]
    # The first try and the two in-process retries.
    assert len(failed) == 3
    assert {entry["level"] for entry in failed} == {"error"}
    fields = failed[0]["fields"]
    assert fields["error"] == "context RPC failed: database unavailable"
    assert fields["event_type"] == "mi-issue-forge-bell"
    assert "plan-1" in fields["correlation_id"]
    assert fields["wait"].endswith(":wait")
    assert failed[-1]["fields"]["wait"].endswith(":wait.2")


def test_a_timed_out_wait_is_not_logged():
    world = happy_world()
    world.gate_timeouts = 1
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    assert not [
        entry for entry in ctx.logs if entry["event"] == "mi_issue_forge_wait_failed"
    ]


# --------------------------------------------------- error texts stay whole


def test_a_failed_step_records_its_error_in_full():
    runner = make_engine(happy_world())
    text = f"checkpointed call died: {'q' * 1000}"

    def died():
        raise RuntimeError(text)

    data = asyncio.run(runner._attempt("errors.whole", died, retries=0))
    assert data == {"ok": False, "error": f"RuntimeError: {text}"}


def test_a_failed_event_wait_records_its_error_for_help_in_full():
    runner = make_engine(happy_world())
    text = f"event store unreachable: {'r' * 1000}"

    async def failing_wait(name, event_type, correlation_id, *, timeout=None):
        raise LookupError(text)

    runner.ctx.wait_for_event = failing_wait  # type: ignore[method-assign]
    seen: dict[str, object] = {}

    async def note(title, details):
        seen["title"] = title
        seen["details"] = tuple(details)

    runner.needs_human = note  # type: ignore[method-assign]
    outcome = asyncio.run(
        runner._wait_named(
            "errors.waitFull", "mi-issue-forge-signal", "gate.task0001abcd:human-1", 5
        )
    )
    assert outcome is False
    assert str(seen["title"]).startswith("Technical failure in step ")
    details = tuple(seen.get("details") or ())
    assert len(details) == 1 and details[0].endswith(text)


def test_a_technical_failure_comment_gives_the_error_in_full():
    world = happy_world()
    text = f"sandbox could not start up: the image fetch failed: {'k' * 1100}"
    world.responses["planner"] = [
        lambda w, t, k: RuntimeError(text),
        lambda w, t, k: RuntimeError(text),
        DEFAULTS["planner"],
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    body = bodies(world)
    assert "Technical failure in step “plan”" in body
    assert text in body


def test_a_provider_failure_comment_gives_the_error_in_full():
    world = happy_world()
    text = f"provider crash report: {'m' * 1100}"
    world.responses["planner"] = [
        lambda w, t, k: TurnError(text, error_code="internalServerError")
    ] * 6 + [DEFAULTS["planner"]]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    body = bodies(world)
    assert "The model provider stopped step" in body
    assert text in body


def test_technical_failure_comment_formats_multiline_error():
    runner = make_engine(happy_world())
    seen = []

    async def note(title, details):
        seen.append(M.needs_human(title, details, "task0001abcd:human-1"))

    runner.needs_human = note
    asyncio.run(runner._on_failure("plan", 'request failed\n{"detail":"complete"}'))
    assert seen == [
        (
            "🛑 **Technical failure in step “plan”, also after retrying.**\n\n"
            '- ```\n  request failed\n  {"detail":"complete"}\n  ```\n\n'
            "Please help (a fix or guidance in a comment), then remove the "
            "`pixi-needs-human` label and I will continue.\n\n"
            "`mi-issue-forge-gate:task0001abcd:human-1`"
        )
    ]


def test_technical_failure_comment_contains_embedded_fence():
    runner = make_engine(happy_world())
    seen = []

    async def note(title, details):
        seen.append(M.needs_human(title, details, "task0001abcd:human-1"))

    runner.needs_human = note
    asyncio.run(runner._on_failure("plan", "request failed\n```\n## detail\ncomplete"))
    assert seen == [
        (
            "🛑 **Technical failure in step “plan”, also after retrying.**\n\n"
            "- ````\n  request failed\n  ```\n  ## detail\n  complete\n  ````\n\n"
            "Please help (a fix or guidance in a comment), then remove the "
            "`pixi-needs-human` label and I will continue.\n\n"
            "`mi-issue-forge-gate:task0001abcd:human-1`"
        )
    ]


def test_technical_failure_comment_formats_single_line_error():
    runner = make_engine(happy_world())
    seen = []

    async def note(title, details):
        seen.append(M.needs_human(title, details, "task0001abcd:human-1"))

    runner.needs_human = note
    asyncio.run(runner._on_failure("plan", "request failed"))
    assert seen == [
        (
            "🛑 **Technical failure in step “plan”, also after retrying.**\n\n"
            "- request failed\n\n"
            "Please help (a fix or guidance in a comment), then remove the "
            "`pixi-needs-human` label and I will continue.\n\n"
            "`mi-issue-forge-gate:task0001abcd:human-1`"
        )
    ]
