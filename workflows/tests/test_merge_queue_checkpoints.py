import asyncio

import pytest

from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import release
from workflows.tests.test_merge_queue import Context, Crash
from workflows.tests.test_merge_queue_batch import setup


def test_restarted_tick_keeps_ci_with_its_pr(monkeypatch):
    ctx, gh, params = setup(monkeypatch, 4)
    first = params["members"][0]
    lane = ctx.store["value"]
    lane["holder"].update(
        state="running", task_id="land", inputs={"1": {"digest": "old", "at": ctx.now}}
    )
    gh.member_runs[1]["conclusion"] = "failure"  # PR 2
    last_head = params["members"][3]["head_sha"]

    def tick():
        return asyncio.run(Queue(ctx, gh.gh).tick())

    # Interrupt immediately after the green CI read for PR 4 was checkpointed.
    ctx.crash = lambda _: (
        gh.calls[-1][1] == "/actions/runs"
        and gh.calls[-1][3].get("head_sha") == last_head
    )
    with pytest.raises(Crash):
        tick()
    ctx.store["value"] = release(
        lane, [{**first, "tag": "refused"}], params["members"], ctx.now
    )
    ctx.crash = None
    assert tick()["started"]
    assert 2 not in [m["pr"] for m in ctx.starts[0][0]["members"]]


def test_restarted_tick_reuses_completed_github_reads(monkeypatch):
    ctx, gh, params = setup(monkeypatch, 2)
    ctx.store["value"] = None
    first, second = [m["head_sha"] for m in params["members"]]
    ctx.crash = lambda name: name.startswith("mq:tick-runs:")
    with pytest.raises(Crash):
        asyncio.run(Queue(ctx, gh.gh).tick())
    assert [(path, query.get("head_sha")) for _, path, _, query in gh.calls] == [
        ("/pulls", None),
        ("/actions/runs", first),
    ]

    ctx.crash = None
    assert asyncio.run(Queue(ctx, gh.gh).tick())["started"]
    assert [(path, query.get("head_sha")) for _, path, _, query in gh.calls] == [
        ("/pulls", None),
        ("/actions/runs", first),
        ("/actions/runs", second),
    ]


def test_rollout_tick_rereads_pulls_and_ci(monkeypatch):
    ctx, gh, params = setup(monkeypatch, 2)
    ctx.store["value"] = None
    first, second = [m["head_sha"] for m in params["members"]]
    ctx.memo.update(
        {
            "mq:1:/pulls": {"value": [gh.pulls[1]]},
            "mq:2:runs": {"value": [gh.member_runs[1]]},  # Green CI for PR 2.
        }
    )
    gh.member_runs[0]["conclusion"] = "failure"

    assert asyncio.run(Queue(ctx, gh.gh).tick())["started"]
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [2]
    assert [(path, query.get("head_sha")) for _, path, _, query in gh.calls] == [
        ("/pulls", None),
        ("/actions/runs", first),
        ("/actions/runs", second),
    ]


def test_rollout_releases_partial_train_and_tick_rebuilds_from_main(monkeypatch):
    ctx, gh, params = setup(monkeypatch, 3)
    original_step = ctx.step
    position = 0

    async def positional_step(name, fn):
        nonlocal position
        position += 1
        label = name.removeprefix("mq:").partition(":[")[0]
        return await original_step(f"mq:{position}:{label}", fn)

    # The first run writes only positional checkpoints, including the first squash.
    ctx.step = positional_step
    ctx.crash = lambda name: name.endswith(":merge-attempt")
    with pytest.raises(Crash):
        asyncio.run(Queue(ctx, gh.gh).run(params))
    advanced_base = gh.refs["main"]
    assert gh.pulls[1]["merged"]
    assert not gh.pulls[2]["merged"] and not gh.pulls[3]["merged"]

    ctx.step = original_step
    ctx.crash = None
    result = asyncio.run(Queue(ctx, gh.gh).run(params))
    released = ctx.store["value"]
    assert result["reason"] == "unexpected existing train merge"
    assert released["holder"] is None
    assert [(m["pr"], m["tag"]) for m in released["terminal"]["members"]] == [
        (1, "landed"),
        (2, "retry"),
        (3, "retry"),
    ]
    assert ctx.ticks == [f"merge-queue:after:{ctx.task_id}"]

    tick = Context(ctx.store, "rollout-tick")
    result = asyncio.run(Queue(tick, gh.gh).run({}))
    assert result["started"]
    assert result["release_reason"] == "unexpected existing train merge"
    new_params, _ = tick.starts[0]
    assert new_params["members"] == params["members"][1:]

    fresh_land = Context(ctx.store, "rollout-land")
    assert asyncio.run(Queue(fresh_land, gh.gh).run(new_params))["success"]
    ref_writes = gh.writes("/git/refs")
    assert len(ref_writes) == 2
    assert ref_writes[-1][2]["sha"] == advanced_base
    assert [len(gh.writes(f"/pulls/{pr}/merge")) for pr in (1, 2, 3)] == [1, 1, 1]
    assert ctx.store["value"]["holder"] is None
    assert ctx.store["value"]["fifo"] == []
