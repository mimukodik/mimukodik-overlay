"""Regression witnesses ported from the independent 4bef578 review."""

import asyncio
from copy import deepcopy
import json

import pytest

from workflows.merge_queue.domain import Stop, Tag
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import input_digest, select
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_batch as v2


def test_real_bisect_skip_progresses_across_two_expiries(monkeypatch):
    ctx, t, params = v2.setup(monkeypatch, 2)
    t.culprit = 1
    assert v2.land(ctx, t, params)["tag"] == "bisect"
    t.pulls[1]["title"] = "[skip ci] Implement feature"

    def next_land(number):
        tick = b.Context(ctx.store, f"tick-{number}")
        monkeypatch.setattr(b.engine, "clock", lambda: ctx.now)
        result = asyncio.run(Queue(tick, t.gh).tick())
        if not result["started"]:
            return result, tick
        worker = b.Context(ctx.store, f"land-{number}")
        worker.now = ctx.now
        monkeypatch.setattr(b.engine, "clock", lambda: worker.now)
        return v2.land(worker, t, tick.starts[0][0]), worker

    result, withdrawn = next_land(2)
    assert result["tag"] == "withdrawn"
    released = deepcopy(ctx.store["value"])
    result, _ = next_land(3)
    assert result["success"] and t.pulls[2]["merged"]
    t.batch_members[3] = f"{3:040x}"
    t.pulls[3] = b.pull(3, t.batch_members[3])
    t.member_runs.append(b.run(t.batch_members[3]))
    next_land(4)
    for n in range(2):
        ctx.now += 6 * 3600 + 1
        result, _ = next_land(5 + n * 2)
        assert result["tag"] == "withdrawn"
        next_land(6 + n * 2)
    assert t.pulls[3]["merged"], (
        "withdrawn bisect member fenced out a green arrival for 12 hours"
    )
    assert ctx.store["value"]["bisect"] is None
    assert released["terminal"]["wake"] == "bisect-changed"
    assert [m["pr"] for m in released["bisect"]["members"]] == [2]
    replay = b.Context({"value": released}, withdrawn.task_id)
    v2.land(replay, t, {"members": params["members"][:1], "reservation": withdrawn.now})
    assert replay.ticks == withdrawn.ticks


def test_refused_bisect_remainder_does_not_fence_new_arrival(monkeypatch):
    ctx, t, params = v2.setup(monkeypatch, 2)
    t.culprit = 1
    assert v2.land(ctx, t, params)["tag"] == "bisect"
    t.culprit, t.train_runs, t.merge_mode = None, [], 405
    for n in [1, 2]:
        tick = b.Context(ctx.store, f"tick-refused-{n}")
        assert asyncio.run(Queue(tick, t.gh).tick())["started"]
        worker = b.Context(ctx.store, f"land-refused-{n}")
        assert v2.land(worker, t, tick.starts[0][0])["tag"] == "refused"
    t.batch_members[3] = f"{3:040x}"
    t.pulls[3] = b.pull(3, t.batch_members[3])
    t.member_runs.append(b.run(t.batch_members[3]))
    tick = b.Context(ctx.store, "new-arrival")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"], (
        "all-deferred bisect remainder blocked PR3"
    )
    assert [m["pr"] for m in tick.starts[0][0]["members"]] == [3]
    assert ctx.store["value"]["bisect"] is None
    assert set(ctx.store["value"]["deferred"]) == {"1", "2"}
    assert {m["pr"] for m in ctx.store["value"]["fifo"]} == {1, 2, 3}


def test_legacy_all_deferred_bisect_is_resolved_in_selection_and_tick(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 405
    assert b.land(ctx, t)["tag"] == "refused"
    record = ctx.store["value"]
    digest = input_digest(t.pulls[1], t.settings, t.member_runs)
    record["fifo"][0]["digest"] = digest
    record["bisect"] = {"members": [{"pr": 1, "head_sha": b.HEAD}], "size": 1}
    record["fifo"].append(b.entry(2))
    assert [m["pr"] for m in select(record, ctx.now)] == [2]
    t.pulls[2] = b.pull(2)
    tick = b.Context(ctx.store, "legacy-state")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
    assert ctx.store["value"]["bisect"] is None


def test_deferral_uses_settings_actually_read_by_refusing_check(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.pulls[1]["body"] = "[skip ci]\n" + b.review_body(t.pulls[1]["head"]["sha"])
    t.settings["squash_merge_commit_message"] = "BLANK"
    request, reads = t.gh.request, 0

    def switch(method, path, **kwargs):
        nonlocal reads
        value = request(method, path, **kwargs)
        if (method, path) == ("GET", b.ROOT):
            reads += 1
            if reads == 1:
                t.settings["squash_merge_commit_message"] = "PR_BODY"
        return value

    monkeypatch.setattr(t.gh, "request", switch)
    assert b.land(ctx, t)["tag"] == "withdrawn"
    t.settings["squash_merge_commit_message"] = "BLANK"
    tick = b.Context(ctx.store, "safe-settings")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"], (
        "stored digest was not the refusing settings snapshot"
    )


def test_deferral_uses_ci_actually_read_by_refusing_check(monkeypatch):
    ctx, t, params = v2.setup(monkeypatch, 1)
    saved = deepcopy(t.member_runs)
    runs, armed = t.gh.runs, True

    def change(sha, train=False):
        nonlocal armed
        value = runs(sha, train)
        if armed and sha == t.batch_members[1] and not train:
            armed = False
            t.member_runs.append(b.run(sha, workflow_id=2, id=2, name="new gate"))
        return value

    async def refuse():
        q = Queue(ctx, t.gh)
        assert (await q.claim(params["members"], params["reservation"]))[
            "kind"
        ] == "owned"
        train = await q.build(params["members"], params["members"][0], 0)
        await q.journal.change(lambda holder: holder.update(train=train))
        monkeypatch.setattr(t.gh, "runs", change)
        for _ in range(2):
            try:
                await q.precheck(params["members"], train)
            except Stop as exc:
                return await q.complete(params["members"], exc.terminal, train)
        raise AssertionError("changed gate never evaluated")

    assert asyncio.run(refuse())["tag"] == "refused"
    t.member_runs = saved
    tick = b.Context(ctx.store, "safe-ci")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"], (
        "stored digest was not the refusing CI snapshot"
    )


@pytest.mark.parametrize("change", ["repo_metadata", "green_rerun", "superseded_run"])
def test_unchanged_refusal_ignores_irrelevant_input(monkeypatch, change):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 405
    assert b.land(ctx, t)["tag"] == "refused"
    if change == "repo_metadata":
        t.pulls[1]["base"]["repo"]["stargazers_count"] += 1
        t.pulls[1]["base"]["repo"]["updated_at"] = "irrelevant"
    elif change == "green_rerun":
        t.member_runs[0].update(id=5, run_attempt=2, updated_at="2026-11-06T02:10:00Z")
    else:
        t.member_runs.append(
            b.run(id=2, created_at="2026-11-05T01:00:00Z", conclusion="failure")
        )
    t.pulls[2] = b.pull(2)
    tick = b.Context(ctx.store, "unchanged-input")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
    assert [m["pr"] for m in tick.starts[0][0]["members"]] == [2]


def test_tick_deferred_request_cost_and_checkpoint_projection(monkeypatch):
    ctx, t, params = v2.setup(monkeypatch, 4)
    for pull in t.pulls.values():
        pull["title"] = "[skip ci] feature"
    v2.land(ctx, t, params)
    before = len(t.calls)
    tick = b.Context(ctx.store, "deferred-cost")
    assert not asyncio.run(Queue(tick, t.gh).tick())["started"]
    gets = [c for c in t.calls[before:] if c[0] == "GET"]
    settings = [c for c in gets if c[1] == ""]
    print(
        "GETs:",
        len(gets),
        "settings:",
        len(settings),
        "memo bytes:",
        len(json.dumps(tick.memo)),
    )
    review_reads = [c for c in gets if c[1].endswith("/reviews")]
    assert len(review_reads) == 4
    assert len(gets) - len(review_reads) == 1 + 4 + 4 + 1
    assert len(settings) == 1
    for result in tick.memo.values():
        value = result.get("value")
        assert not (isinstance(value, dict) and "stargazers_count" in json.dumps(value))
    assert not any(
        k.endswith("GET:/pulls/" + str(n)) for k in tick.memo for n in range(1, 5)
    )


def test_all_stages_evaluate_and_store_the_same_snapshot_without_refetch(monkeypatch):
    from workflows.merge_queue import engine
    from workflows.merge_queue.domain import MemberStage

    ctx, t, params = v2.setup(monkeypatch, 3)
    q = Queue(ctx, t.gh)
    decision, writer = engine.member_check, q.remember_inputs
    evaluated, stored = [], []

    def observe(inputs, sha, stage, train_runs=None):
        evaluated.append((inputs, stage))
        return decision(inputs, sha, stage, train_runs)

    async def remember(inputs):
        before = len(t.calls)
        await writer(inputs)
        assert len(t.calls) == before, "snapshot writer refetched inputs"
        value = ctx.store["value"]["holder"]["inputs"][str(inputs.pull["number"])]
        assert value["digest"] == input_digest(
            inputs.pull, inputs.settings, inputs.runs
        )
        stored.append(inputs)

    monkeypatch.setattr(engine, "member_check", observe)
    monkeypatch.setattr(q, "remember_inputs", remember)
    assert asyncio.run(q.run(params))["success"]
    assert {stage for _, stage in evaluated} == set(MemberStage)
    assert len(stored) == len(evaluated)
    assert all(a is b for (a, _), b in zip(evaluated, stored, strict=True))


def test_expired_deferral_can_join_a_new_red_bisect():
    from workflows.merge_queue.logic import DEFER_SECONDS, members, refresh, release

    entries = [{**b.entry(n), "digest": "same"} for n in [1, 2]]
    record = refresh(None, entries, 0)
    record["deferred"]["1"] = {"head_sha": b.HEAD, "digest": "same", "at": 0}
    outcomes = [{**e, "tag": "bisect"} for e in entries]
    record = release(record, outcomes, entries, DEFER_SECONDS + 1)
    assert record["bisect"]["members"] == members({"members": entries})
