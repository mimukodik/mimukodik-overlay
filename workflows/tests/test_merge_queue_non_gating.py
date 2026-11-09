import asyncio
from pathlib import Path

from workflows.merge_queue import logic
from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b

PLAN_PREVIEW = ".github/workflows/plan-preview.yml"


def ci(**changes):
    return b.run(**changes)


def teardown(**changes):
    return b.run(
        **{
            "id": 2,
            "workflow_id": 2,
            "name": "plan-preview",
            "display_title": "plan-preview teardown #1",
            "path": PLAN_PREVIEW,
            "status": "in_progress",
            "conclusion": None,
            **changes,
        }
    )


def test_an_in_flight_plan_preview_teardown_does_not_hold_back_a_green_head():
    assert logic.verdict([ci(), teardown()]) == "green"


def test_a_red_plan_preview_does_not_refuse_a_green_head():
    assert (
        logic.verdict([ci(), teardown(status="completed", conclusion="failure")])
        == "green"
    )


def test_ci_in_flight_still_holds_a_head_back_when_plan_preview_is_done():
    runs = [
        ci(status="in_progress", conclusion=None),
        teardown(status="completed", conclusion="success"),
    ]
    assert logic.verdict(runs) == "pending"


def test_a_head_with_only_a_plan_preview_run_is_not_green():
    assert logic.verdict([teardown(status="completed", conclusion="success")]) == (
        "none"
    )


def test_a_plan_preview_run_is_not_a_gate_a_train_must_cover():
    member = [ci(), teardown(status="completed", conclusion="success")]
    train = [ci(id=3, head_sha=b.TIP)]
    assert logic.uncovered_gates(member, train) == []


def test_green_at_comes_from_the_last_gating_run():
    runs = [
        ci(updated_at="2026-11-06T01:10:00Z"),
        teardown(
            status="completed",
            conclusion="skipped",
            updated_at="2026-11-06T01:20:00Z",
        ),
    ]
    assert logic.green_completed(runs) == "2026-11-06T01:10:00Z"


def test_the_non_gating_workflows_are_declared_once():
    assert logic.NON_GATING_WORKFLOWS == (PLAN_PREVIEW,)
    assert not set(logic.NON_GATING_WORKFLOWS) & set(logic.ENTRY_WORKFLOWS)
    root = Path(__file__).parents[1]
    sources = [root / "merge_queue.py", *sorted((root / "merge_queue").glob("*.py"))]
    hits = {
        source.name: source.read_text().count(path)
        for source in sources
        for path in logic.NON_GATING_WORKFLOWS
        if path in source.read_text()
    }
    assert hits == {"logic.py": 1}


def test_a_tick_admits_a_head_whose_hold_removal_teardown_is_still_running(
    monkeypatch,
):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    t.member_runs = [ci(), teardown()]
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert result == {"started": True, "entry_workflow_missed": [], "review_refused": []}
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1]
