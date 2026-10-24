"""Scenario tests for the mi-issue-forge engine against in-memory fakes."""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    FakeContext,
    FakeTracker,
    World,
    agent_text,
    answer,
    approve_plan,
    approve_review,
    default_plan,
    push_responder,
    request_changes,
    resolve_human,
)

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.engine import ForgeEngine

CFG = ForgeConfig(grace_seconds=600, ci_poll_seconds=60, no_ci_grace_seconds=120)


BRANCH = "pixi/eng-1-task0001"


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


def test_happy_path_in_shadow_mode_goes_through_both_gates_and_merges():
    world = happy_world()
    result = run(world)

    assert result["status"] == "merged"
    assert result["risk"] == "low"
    assert result["auto_merged"] is False
    assert world.tracker.statuses == ["in_progress", "done"]
    assert world.waits == ["plan-1", "review-1"]
    assert world.roles() == [
        "planner",
        "plan_check",
        "implement",
        "review",
        "review",
        "review",
        "review",
        "risk",
    ]
    assert world.github.merges == [
        {"repo": "acme/api", "number": 1, "sha": "sha0001", "method": "merge"}
    ]
    assert world.github.deleted == [("acme/api", BRANCH)]
    final = set(world.tracker.label_names)
    assert labels.PLAN_APPROVED in final
    assert labels.REVIEW_APPROVED in final
    assert labels.RISK_LOW in final
    assert not final & {
        labels.PLAN_READY,
        labels.REVIEW_READY,
        labels.AUTO_MERGED,
        labels.SAMPLED,
    }
    bodies = "\n".join(world.tracker.bodies())
    assert "`mi-issue-forge-gate:task0001abcd:plan-1`" in bodies
    assert "`mi-issue-forge-gate:task0001abcd:review-1`" in bodies
    assert "árnyék" in bodies  # shadow mode is explained


def test_agent_turns_use_configured_model_effort_and_stable_ids():
    world = happy_world()
    run(world)
    by_role = {c["role"]: c["kwargs"] for c in world.agent_calls}
    assert by_role["planner"]["model"] == "gpt-6.1-sol"
    assert by_role["planner"]["harness"] == "codex"
    assert by_role["planner"]["reasoning"] == "high"
    assert by_role["risk"]["reasoning"] == "medium"
    assert by_role["review"]["reasoning"] == "high"
    planner = by_role["planner"]
    assert planner["message_id"] == planner["idempotency_key"]
    assert planner["thread_key"].startswith("mi-issue-forge-plan:ENG-1:")
    assert by_role["implement"]["thread_key"].endswith(":acme/api")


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
    assert world.tracker.statuses == []
    assert world.tracker.ensured == 0
    assert world.sleeps and world.sleeps[0].endswith(":grace")


def test_issue_that_left_triage_during_grace_is_skipped():
    world = World(tracker=None)
    world.tracker = FakeTracker(world.clock, status_kind="unstarted")
    result = run(world)
    assert result["reason"] == "not_in_triage"
    assert world.tracker.statuses == []


def test_plan_check_failing_twice_marks_plan_and_lets_human_decide():
    world = happy_world()
    fail = lambda w, t, k: {
        "verdict": "fail",
        "summary": "missing tests",
        "objections": [{"severity": "major", "text": "no test for Safari"}],
    }
    world.responses["plan_check"] = [fail, fail]
    seen_labels: list[list[str]] = []
    world.humans["plan"] = [
        lambda w: (seen_labels.append(list(w.tracker.label_names)), approve_plan(w))
    ]

    result = run(world)

    assert result["status"] == "merged"
    assert world.roles()[:4] == ["planner", "plan_check", "planner", "plan_check"]
    second_planner = [c for c in world.agent_calls if c["role"] == "planner"][1]
    assert "no test for Safari" in second_planner["text"]
    assert labels.PLAN_CHECK_FAILED in seen_labels[0]
    assert labels.PLAN_READY in seen_labels[0]
    assert labels.PLAN_CHECK_FAILED not in world.tracker.label_names
    assert any("2 körben sem" in b for b in world.tracker.bodies())


def test_plan_check_message_names_the_configured_rounds():
    world = happy_world()
    fail = lambda w, t, k: {"verdict": "fail", "summary": "no", "objections": []}
    world.responses["plan_check"] = [fail]
    result = run(world, dataclasses.replace(CFG, plan_max_rounds=3))
    assert result["status"] == "merged"
    assert world.roles().count("plan_check") == 3
    assert any("3 körben sem" in b for b in world.tracker.bodies())


def test_plan_changes_replan_with_the_human_comment():
    world = happy_world()
    seen: list[list[str]] = []
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Extend the users table instead."),
        lambda w: (seen.append(list(w.tracker.label_names)), approve_plan(w)),
    ]
    result = run(world)
    assert result["status"] == "merged"
    planners = [c for c in world.agent_calls if c["role"] == "planner"]
    assert len(planners) == 2
    assert "Extend the users table instead." in planners[1]["text"]
    # pixi-plan-changes is removed when the new plan is published.
    assert labels.PLAN_CHANGES not in seen[0]
    assert world.waits[:2] == ["plan-1", "plan-2"]


def test_planner_question_asks_for_input_and_feeds_the_answer_back():
    world = happy_world()
    question = lambda w, t, k: {
        "status": "question",
        "questions": ["Which Safari version?"],
    }
    world.responses["planner"] = [question, lambda w, t, k: default_plan(["acme/api"])]
    world.humans["input"] = [answer("Safari 18 on macOS.")]
    result = run(world)
    assert result["status"] == "merged"
    assert world.waits[0] == "input-1"
    planners = [c for c in world.agent_calls if c["role"] == "planner"]
    assert "Safari 18 on macOS." in planners[1]["text"]
    assert "Which Safari version?" in "\n".join(world.tracker.bodies())


def test_unreachable_repository_is_asked_about():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/secret"]),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["input"] = [answer("Use acme/api.")]
    result = run(world)
    assert result["status"] == "merged"
    assert "acme/secret" in "\n".join(world.tracker.bodies())


def test_ci_failure_escalates_after_three_fix_attempts():
    world = happy_world()
    world.github.ci_fail_all = True

    def human_fixes_ci(w: World) -> None:
        w.github.ci_fail_all = False

    world.humans["human"] = [resolve_human(human_fixes_ci)]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("ci_fix") == 3
    assert "human-1" in world.waits
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


def test_pending_ci_is_polled_until_it_settles():
    world = happy_world()
    world.github.ci["sha0001"] = [
        [{"name": "test", "status": "in_progress", "conclusion": ""}],
        [{"name": "test", "status": "in_progress", "conclusion": ""}],
        [{"name": "test", "status": "completed", "conclusion": "success"}],
    ]
    result = run(world)
    assert result["status"] == "merged"
    # githubbot's event wakes the run once; after it the run polls.
    assert world.ci_waits == ["acme/api:sha0001"]
    assert sum(1 for s in world.sleeps if ":ci.wait." in s) == 1


def test_no_ci_is_green_but_never_auto_merges():
    world = happy_world()
    world.github.ci_default = []
    cfg = dataclasses.replace(CFG, auto_merge_enabled=True)
    result = run(world, cfg)
    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert result["risk"] == "medium"
    assert "review-1" in world.waits


def test_auto_merge_for_low_risk_skips_the_review_gate_and_samples():
    world = World()
    world.humans = {"plan": [approve_plan]}
    cfg = dataclasses.replace(CFG, auto_merge_enabled=True, sample_rate=1.0)
    result = run(world, cfg)
    assert result["auto_merged"] is True
    assert result["sampled"] is True
    assert world.waits == ["plan-1"]
    assert {labels.AUTO_MERGED, labels.SAMPLED} <= set(world.tracker.label_names)


def test_hard_rule_forces_high_risk_even_when_classifier_says_low():
    world = happy_world()
    world.github.files["acme/api"] = [
        {
            "filename": ".github/workflows/ci.yml",
            "status": "modified",
            "additions": 2,
            "deletions": 0,
        }
    ]
    cfg = dataclasses.replace(CFG, auto_merge_enabled=True)
    result = run(world, cfg)
    assert result["risk"] == "high"
    assert result["auto_merged"] is False
    assert labels.RISK_HIGH in world.tracker.label_names
    assert "review-1" in world.waits


def test_human_review_label_forces_the_review_gate():
    world = happy_world()
    world.tracker.human_add(labels.HUMAN_REVIEW)
    cfg = dataclasses.replace(CFG, auto_merge_enabled=True)
    result = run(world, cfg)
    assert result["auto_merged"] is False
    assert "review-1" in world.waits


def test_review_blockers_are_fixed_and_rereviewed():
    world = happy_world()
    world.reviews = [
        [
            {
                "severity": "blocker",
                "repo": "acme/api",
                "file": "src/button.ts",
                "line": 3,
                "title": "null deref",
                "detail": "handler is undefined on Safari",
            }
        ],
        [],
    ]
    result = run(world)
    assert result["status"] == "merged"
    assert world.review_calls == 2
    fix = [c for c in world.agent_calls if c["role"] == "fix"]
    assert len(fix) == 1 and "null deref" in fix[0]["text"]
    assert world.github.merges[0]["sha"] == "sha0002"
    assert "https://github.com/acme/api/blob/sha0001/src/button.ts#L3" in "\n".join(
        world.tracker.bodies()
    )


def test_review_change_request_is_applied_then_approved():
    world = happy_world()
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Do not log the e-mail address."),
        approve_review,
    ]
    result = run(world)
    assert result["status"] == "merged"
    fix = [c for c in world.agent_calls if c["role"] == "fix"]
    assert "Do not log the e-mail address." in fix[0]["text"]
    assert world.waits.count("review-1") == 1 and "review-2" in world.waits
    assert labels.REVIEW_CHANGES not in world.tracker.label_names
    assert world.github.merges[0]["sha"] == "sha0002"


def test_merge_conflict_runs_the_conflict_agent_and_loops():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty", "clean"]
    world.humans["review"] = [approve_review, approve_review]

    original = push_responder

    def conflict(w, t, k):
        w.github.advance_mergeable("acme/api")
        return original(w, t, k)

    world.responses["conflict"] = [conflict]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("conflict") == 1
    assert world.github.merges[0]["sha"] == "sha0002"
    # The approval of the old head is dropped, so the reviewer approves again.
    assert world.waits.count("review-1") == 1 and "review-2" in world.waits


def test_multi_repo_plan_opens_and_merges_a_pull_request_per_repo():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/api", "acme/web"])
    ]
    result = run(world)
    assert result["status"] == "merged"
    assert [p["repo"] for p in result["pull_requests"]] == ["acme/api", "acme/web"]
    assert [m["repo"] for m in world.github.merges] == ["acme/api", "acme/web"]
    assert world.roles().count("implement") == 2


def test_repository_without_changes_gets_no_pull_request():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/api", "acme/web"])
    ]

    def implement(w, t, k):
        if k["thread_key"].endswith(":acme/web"):
            return {"status": "no_changes", "summary": "nothing to do"}
        return push_responder(w, t, k)

    world.responses["implement"] = [implement]
    result = run(world)
    assert [p["repo"] for p in result["pull_requests"]] == ["acme/api"]


def test_label_added_by_a_bot_is_not_accepted_as_approval():
    world = happy_world()

    def bot_approves(w: World) -> None:
        w.tracker.add_label(None, labels.PLAN_APPROVED)

    world.humans["plan"] = [bot_approves, approve_plan]
    result = run(world)
    assert result["status"] == "merged"
    assert world.waits[:2] == ["plan-1", "plan-2"]
    assert any("nem ember tette fel" in b for b in world.tracker.bodies())


def test_label_removed_by_a_bot_does_not_answer_a_question():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: {"status": "question", "questions": ["Which browser?"]},
        lambda w, t, k: default_plan(["acme/api"]),
    ]

    def bot_removes(w: World) -> None:
        w.tracker.bot_remove(labels.NEEDS_INPUT)

    world.humans["input"] = [bot_removes, answer("Safari 18.")]
    result = run(world)
    assert result["status"] == "merged"
    assert world.waits[:2] == ["input-1", "input-2"]
    assert any("nem ember vette le" in b for b in world.tracker.bodies())
    replan = [c for c in world.agent_calls if c["role"] == "planner"][1]
    assert "Safari 18." in replan["text"]


def test_label_removed_by_a_bot_does_not_resolve_needs_human():
    world = happy_world()
    boom = lambda w, t, k: RuntimeError("sandbox crashed")
    world.responses["implement"] = [boom, boom, push_responder]

    def bot_removes(w: World) -> None:
        w.tracker.bot_remove(labels.NEEDS_HUMAN)

    world.humans["human"] = [bot_removes, resolve_human()]
    result = run(world)
    assert result["status"] == "merged"
    assert world.waits.count("human-1") == 1 and "human-2" in world.waits


def test_skip_added_while_waiting_stops_the_run():
    world = World()
    world.humans = {"plan": [lambda w: w.tracker.human_add(labels.SKIP)]}
    result = run(world)
    assert result == {
        "status": "stopped",
        "reason": "pixi_skip",
        "issue_id": "issue-uuid-1",
    }
    assert "pixi-skip" in world.tracker.bodies()[-1]
    assert world.tracker.statuses == ["in_progress"]
    assert world.github.pulls == {}


def test_failed_agent_turn_is_retried_then_escalated():
    world = happy_world()
    boom = lambda w, t, k: RuntimeError("sandbox crashed")
    world.responses["implement"] = [boom, boom, push_responder]
    world.humans["human"] = [resolve_human()]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("implement") == 3
    assert "human-1" in world.waits
    assert any("sandbox crashed" in b for b in world.tracker.bodies())


def test_answer_without_json_gets_one_repair_turn():
    world = happy_world()
    world.responses["risk"] = [lambda w, t, k: "I think it is low risk."]
    world.responses["risk.repair"] = [
        lambda w, t, k: {"level": "low", "reasons": ["small"]}
    ]
    result = run(world)
    assert result["risk"] == "low"
    assert [c["step"] for c in world.agent_calls if c["role"] == "risk"] == [
        "risk",
        "risk.repair",
    ]


def test_replay_reuses_every_checkpoint():
    world = happy_world()
    ctx = FakeContext(world)
    first = run(world, ctx=ctx)
    calls, mutations = len(world.agent_calls), world.tracker.mutations
    replay_ctx = FakeContext(world, memo=ctx.memo)
    second = run(world, ctx=replay_ctx)
    assert second == first
    assert len(world.agent_calls) == calls
    assert world.tracker.mutations == mutations
    # Waits nested in a checkpointed step are not re-entered on replay.
    assert replay_ctx.step_names == [
        n for n in ctx.step_names if not n.endswith(":wait")
    ]


def test_step_results_are_json_and_names_unique():
    world = happy_world()
    ctx = FakeContext(world)
    run(world, ctx=ctx)
    assert len(ctx.step_names) == len(set(ctx.step_names))
    assert all(name[:4].isdigit() for name in ctx.step_names)


@pytest.mark.parametrize(
    "language,needle", [("hu", "Kész, merge-ölve"), ("en", "Done, merged")]
)
def test_comments_follow_the_configured_language(language, needle):
    world = happy_world()
    run(world, dataclasses.replace(CFG, language=language))
    assert needle in world.tracker.bodies()[-1]


def test_agent_text_helper_round_trips():
    assert agent_text({"a": 1}).endswith("```")


# -- durability, superseding, CI settling, comment waits ------------------------


def test_replay_after_a_failed_turn_follows_the_same_path():
    """A failed turn is checkpointed as a failure, so a replay where the same
    turn would now succeed still takes the original path (no duplicates)."""
    world = happy_world()
    flaky = {"fail": True}

    def implement(w, t, k):
        if flaky["fail"]:
            flaky["fail"] = False
            return RuntimeError("transient sandbox error")
        return push_responder(w, t, k)

    world.responses["implement"] = [implement]
    ctx = FakeContext(world)
    first = run(world, ctx=ctx)
    calls, mutations = len(world.agent_calls), world.tracker.mutations
    merges = list(world.github.merges)

    flaky["fail"] = False  # on replay the same turn would succeed
    second = run(world, ctx=FakeContext(world, memo=ctx.memo))
    assert second == first
    assert len(world.agent_calls) == calls
    assert world.tracker.mutations == mutations
    assert world.github.merges == merges


def test_replay_in_the_middle_of_a_run_continues_without_duplicates():
    world = happy_world()
    ctx = FakeContext(world)
    world.humans["review"] = []  # stop at gate 2 the first time
    with pytest.raises(AssertionError, match="no human action"):
        run(world, ctx=ctx)
    calls, mutations = len(world.agent_calls), world.tracker.mutations
    world.humans["review"] = [approve_review]
    result = run(world, ctx=FakeContext(world, memo=ctx.memo))
    assert result["status"] == "merged"
    # Only the merge and the done comment/labels are new.
    assert len(world.agent_calls) == calls
    assert world.tracker.mutations > mutations
    assert len(world.github.merges) == 1


def test_leftover_decision_labels_from_an_earlier_run_are_cleared():
    world = happy_world()
    for name in (labels.PLAN_APPROVED, labels.REVIEW_APPROVED, labels.RISK_HIGH):
        world.tracker.human_add(name)
    world.tracker.human_add(labels.HUMAN_REVIEW)
    result = run(world)
    assert result["status"] == "merged"
    # The old approvals did not open the gates: both gates waited for a person.
    assert world.waits == ["plan-1", "review-1"]
    assert labels.RISK_HIGH not in world.tracker.label_names
    assert labels.HUMAN_REVIEW in world.tracker.label_names


def test_approval_added_before_the_plan_is_posted_does_not_count():
    world = happy_world()
    original = world.responses.get("planner")

    def planner(w, t, k):
        w.tracker.human_add(labels.PLAN_APPROVED)  # someone is too quick
        return default_plan(["acme/api"])

    world.responses["planner"] = [planner]
    result = run(world)
    assert original is None
    assert result["status"] == "merged"
    assert world.waits[0] == "plan-1"


def test_run_superseded_during_grace_stops_silently():
    world = happy_world()
    result = run(world, triage_key="2025-12-31T00:00:00.000Z")
    assert result == {
        "status": "skipped",
        "reason": "superseded",
        "issue_id": "issue-uuid-1",
    }
    assert world.tracker.comments == []
    assert world.tracker.statuses == []


def test_matching_triage_key_proceeds():
    world = happy_world()
    result = run(world, triage_key="2026-01-01T00:00:00.000Z")
    assert result["status"] == "merged"


def test_newer_run_on_the_issue_stops_this_run_silently():
    world = happy_world()

    def newer_run_took_over(w):
        w.tracker.comment(w.tracker.issue, "started\n\n`mi-issue-forge-run:run-0002`")

    world.humans["plan"] = [newer_run_took_over]
    result = run(world)
    assert result == {
        "status": "stopped",
        "reason": "superseded",
        "issue_id": "issue-uuid-1",
    }
    assert "pixi-skip" not in world.tracker.bodies()[-1]
    assert world.github.pulls == {}


def test_open_pull_requests_of_an_earlier_run_are_closed():
    world = happy_world()
    world.github.pulls[("acme/api", 1)] = __import__(
        "_mi_issue_forge_fakes", fromlist=["FakePull"]
    ).FakePull("acme/api", 1, "pixi/eng-1-oldrun00", "main")
    world.tracker.comment(
        world.tracker.issue,
        "PRs: [acme/api#1](https://github.com/acme/api/pull/1)",
    )
    world.tracker.comment(
        world.tracker.issue, "started\n\n`mi-issue-forge-run:run-0000`"
    )
    result = run(world)
    assert result["status"] == "merged"
    assert world.github.closed == [("acme/api", 1)]
    assert ("acme/api", "pixi/eng-1-oldrun00") in world.github.deleted
    assert any("acme/api/pull/1" in b and "♻️" in b for b in world.tracker.bodies())
    assert world.github.merges[0]["number"] == 2


def test_change_request_without_comment_waits_for_the_comment():
    world = happy_world()
    world.humans["plan"] = [
        lambda w: w.tracker.human_add(labels.PLAN_CHANGES),
        approve_plan,
    ]
    world.humans["comment"] = [
        lambda w: w.tracker.human_comment("Use the existing auth helper.")
    ]
    result = run(world)
    assert result["status"] == "merged"
    assert world.waits[:3] == ["plan-1", "comment-1", "plan-2"]
    replans = [c for c in world.agent_calls if c["role"] == "planner"]
    assert "Use the existing auth helper." in replans[1]["text"]
    assert any("✍️" in b for b in world.tracker.bodies())


def test_review_change_request_without_comment_waits_for_the_comment():
    world = happy_world()
    world.humans["review"] = [
        lambda w: w.tracker.human_add(labels.REVIEW_CHANGES),
        approve_review,
    ]
    world.humans["comment"] = [lambda w: w.tracker.human_comment("Rename the flag.")]
    result = run(world)
    assert result["status"] == "merged"
    fix = [c for c in world.agent_calls if c["role"] == "fix"]
    assert "Rename the flag." in fix[0]["text"]


def test_branch_update_rejected_escalates_conflicts_after_the_limit():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["behind"]
    world.github.update_branch_ok = False
    world.responses["conflict"] = [
        lambda w, t, k: {"status": "no_changes", "summary": "nothing to merge"}
    ]

    def fixed_by_hand(w):
        w.github.mergeable_states["acme/api"] = ["clean"]

    world.humans["human"] = [resolve_human(fixed_by_hand)]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("conflict") == CFG.conflict_max_attempts
    assert "human-1" in world.waits


def test_fast_green_check_does_not_skip_the_settle_time():
    world = happy_world()
    quick = {"name": "lint-bot", "status": "completed", "conclusion": "success"}
    slow_pending = {"name": "test", "status": "queued", "conclusion": ""}
    slow_done = {"name": "test", "status": "completed", "conclusion": "success"}
    world.github.ci["sha0001"] = [[quick], [quick, slow_pending], [quick, slow_done]]
    result = run(world)
    assert result["status"] == "merged"
    settle = [s for s in world.sleeps if ":ci.settle." in s]
    assert len(settle) >= 2


def test_ci_failure_after_a_quick_green_read_is_fixed():
    world = happy_world()
    quick = {"name": "lint-bot", "status": "completed", "conclusion": "success"}
    failed = {"name": "test", "status": "completed", "conclusion": "failure"}
    world.github.ci["sha0001"] = [[quick], [quick, failed]]
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert world.github.merges[0]["sha"] == "sha0002"


def test_ci_without_githubbot_events_falls_back_to_polling():
    world = happy_world()
    world.ci_events = False
    world.github.ci["sha0001"] = [
        [{"name": "test", "status": "in_progress", "conclusion": ""}],
        [{"name": "test", "status": "completed", "conclusion": "success"}],
    ]
    result = run(world)
    assert result["status"] == "merged"
    assert world.ci_waits[0] == "acme/api:sha0001"


def test_lost_gate_webhook_is_caught_by_the_periodic_recheck():
    world = happy_world()
    world.gate_timeouts = 1
    before = len(world.tracker.comments)
    result = run(world)
    assert result["status"] == "merged"
    assert before == 0
    assert not any("⏳" in b for b in world.tracker.bodies())


def test_github_failure_is_retried_then_asks_a_person():
    world = happy_world()
    calls = {"n": 0}
    real = world.github.create_pull

    def flaky_create(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise RuntimeError("GitHub API 502: bad gateway")
        return real(*args, **kwargs)

    world.github.create_pull = flaky_create
    world.humans["human"] = [resolve_human()]
    result = run(world)
    assert result["status"] == "merged"
    assert calls["n"] == 4
    assert any("bad gateway" in b for b in world.tracker.bodies())


def test_transient_failure_is_retried_in_process_without_a_person():
    world = happy_world()
    calls = {"n": 0}
    real = world.github.create_pull

    def flaky_create(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("GitHub API 502: bad gateway")
        return real(*args, **kwargs)

    world.github.create_pull = flaky_create
    result = run(world)
    assert result["status"] == "merged"
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    assert "human-1" not in world.waits


def test_merge_rechecks_ci_on_the_exact_sha():
    world = happy_world()
    green = [{"name": "test", "status": "completed", "conclusion": "success"}]
    red = [{"name": "test", "status": "completed", "conclusion": "failure"}]
    # Green while waiting, red when re-checked right before the merge.
    world.github.ci["sha0001"] = [green, green, green, green, red]
    world.humans["review"] = [approve_review, approve_review]  # new head, new approval
    result = run(world)
    assert result["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert world.github.merges[0]["sha"] != "sha0001"


def test_planner_and_implementer_get_the_issue_context_and_attachments():
    world = happy_world()
    world.tracker.human_comment("It must also work on Safari 17.")
    result = run(world)
    assert result["status"] == "merged"
    by_role = {c["role"]: c["text"] for c in world.agent_calls}
    for role in ("planner", "implement"):
        text = by_role[role]
        assert "The login button does nothing on Safari." in text
        assert "It must also work on Safari 17." in text
        assert "Figma: login screen: https://figma.example/login" in text
    # The plan checker and the reviewers do not get the attachment list.
    assert "figma.example" not in by_role["plan_check"]
    assert "figma.example" not in by_role["review"]
    implement = by_role["implement"]
    assert implement.index("Approved plan") < implement.index(
        "The issue and its discussion"
    )
