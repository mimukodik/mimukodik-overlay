import asyncio
from copy import deepcopy

import httpx
import pytest

from workflows.merge_queue.domain import (
    Disposition,
    Tag,
    Stop,
    CompletionError,
    PendingVerification,
)
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.github import ROOT
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_fix1 as f


@pytest.mark.parametrize("committed", [False, True])
def test_red_cas_rpc_failure_does_not_readmit_same_head(monkeypatch, committed):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    original = ctx.kv_put
    armed = True

    async def fail_once(key, value, **kwargs):
        nonlocal armed
        if armed and (value.get("terminal") or {}).get("tag") == "red":
            armed = False
            if committed:
                await original(key, value, **kwargs)
            raise RuntimeError("disposition RPC response lost")
        return await original(key, value, **kwargs)

    ctx.kv_put = fail_once
    with pytest.raises(CompletionError, match="disposition RPC response lost"):
        b.land(ctx, t)
    assert ctx.store["value"]["holder"] is None
    assert ctx.store["value"]["terminal"]["tag"] == "red"
    assert ctx.store["value"]["errors"]
    next_tick = b.Context(ctx.store, "00000000-0000-4000-8000-000000000099")
    assert not asyncio.run(Queue(next_tick, t.gh).tick())["started"]
    assert ctx.store["value"]["finished"]["1"] == {
        "head": b.HEAD, "reds": 1, "red_at": ctx.now, "retry": False, "noticed": 1,
    }
    assert t.statuses[-1]["state"] == "failure"


@pytest.mark.parametrize("state", ["merged", "closed", "held"])
def test_dead_holder_stops_without_resource_writes(monkeypatch, state):
    ctx, t = f.seed_dead(monkeypatch, state)
    original_holder = deepcopy(ctx.store["value"]["holder"])
    original_refs = deepcopy(t.refs)
    original_pulls = deepcopy(t.pulls)
    for n in range(2):
        tick = b.Context(ctx.store, f"tick-{n}")
        assert asyncio.run(Queue(tick, t.gh).tick()) == {
            "started": False,
            "stopped": "dead",
            "entry_workflow_missed": [],
            "review_refused": [],
        }
        assert not tick.starts
        assert any(
            name == "merge_queue_stop"
            and fields["task_id"] == "dead"
            and fields["level"] == "error"
            for name, fields in tick.logs
        )
    holder = ctx.store["value"]["holder"]
    assert holder["state"] == "stopped"
    for field in ["pr", "head_sha", "task_id", "train"]:
        assert holder[field] == original_holder[field]
    assert t.refs == original_refs and t.pulls == original_pulls
    assert len(t.writes()) == 1
    status = t.writes()[0]
    assert status[0:2] == ("POST", "/statuses/" + b.HEAD)
    assert status[2]["state"] == "failure"
    assert status[2]["description"] == "STOP: queue run dead died, needs a human"


def stopped_lane(monkeypatch):
    ctx, t = f.seed_dead(monkeypatch, "held")
    t.pulls[2] = b.pull(2)
    tick = b.Context(ctx.store, "tick")
    asyncio.run(Queue(tick, t.gh).tick())
    return ctx, t


def test_release_wrong_id_refused_right_id_preserves_fifo_finished(monkeypatch):
    ctx, t = stopped_lane(monkeypatch)
    ctx.store["value"]["finished"] = {"9": "f" * 40}
    original = deepcopy(ctx.store["value"])
    refs, pulls, writes = deepcopy(t.refs), deepcopy(t.pulls), deepcopy(t.writes())
    operator = b.Context(ctx.store, "operator")
    with pytest.raises(Stop, match="not the current STOPped holder"):
        asyncio.run(Queue(operator, t.gh).run({"release_stop": "wrong"}))
    assert ctx.store["value"] == original
    assert asyncio.run(
        Queue(b.Context(ctx.store, "operator-right"), t.gh).run(
            {"release_stop": "dead"}
        )
    ) == {"released": "dead"}
    assert ctx.store["value"]["holder"] is None
    for field in ["fifo", "finished", "terminal"]:
        assert ctx.store["value"][field] == original[field]
    assert t.refs == refs and t.pulls == pulls and t.writes() == writes
    assert not operator.starts


def test_release_cas_conflict_keeps_concurrent_fifo(monkeypatch):
    ctx, t = stopped_lane(monkeypatch)
    operator = b.Context(ctx.store, "operator")

    def concurrent(c):
        c.store["value"]["fifo"].append(b.entry(3))

    operator.cas_conflict = concurrent
    assert (
        asyncio.run(Queue(operator, t.gh).run({"release_stop": "dead"}))["released"]
        == "dead"
    )
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2, 3]


def test_release_rejects_live_or_unstopped_holder(monkeypatch):
    ctx, t = stopped_lane(monkeypatch)
    operator = b.Context(ctx.store, "operator")
    operator.active = True
    with pytest.raises(Stop, match="still active"):
        asyncio.run(Queue(operator, t.gh).run({"release_stop": "dead"}))
    ctx.store["value"]["holder"]["state"] = "running"
    with pytest.raises(Stop, match="STOPped"):
        asyncio.run(
            Queue(b.Context(ctx.store, "operator2"), t.gh).run({"release_stop": "dead"})
        )


def test_failed_train_merge_cleanup_then_death_now_stops(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.hook = lambda m, p, d, q: (
        httpx.Response(409, json={"message": "merge conflict"})
        if (m, p) == ("POST", "/merges")
        else None
    )
    original = t.gh.request
    armed = True

    def die(m, p, **kwargs):
        nonlocal armed
        value = original(m, p, **kwargs)
        if armed and m == "DELETE":
            armed = False
            raise b.Crash("ref deleted, release not yet stored")
        return value

    t.gh.request = die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert list(t.refs) == ["main"]
    assert ctx.store["value"]["terminal"]["tag"] == "refused"
    writes = deepcopy(t.writes())
    for n in range(2):
        assert not asyncio.run(Queue(b.Context(ctx.store, f"tick-{n}"), t.gh).tick())[
            "started"
        ]
    assert ctx.store["value"]["holder"]["state"] == "stopped"
    assert all(
        c[0] == "POST" and c[1].startswith("/statuses/")
        for c in t.writes()[len(writes) :]
    )
    assert len(t.writes("/merges")) == 1


def test_external_merge_before_train_exists_same_task_finishes(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    original = t.gh.request
    armed = True

    def die(m, p, **kwargs):
        nonlocal armed
        if armed and (m, p) == ("POST", ROOT + "/git/refs"):
            armed = False
            raise b.Crash("before first build write")
        return original(m, p, **kwargs)

    t.gh.request = die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert not t.writes("/pulls/1/merge")
    t.pulls[1].update(merged=True, merge_commit_sha=b.LAND, state="closed")
    t.refs["main"] = b.LAND
    result = b.land(ctx, t)
    assert result["tag"] == "merged-outside" and not result["success"]
    assert "queue did not verify" in result["reason"]
    assert ctx.store["value"]["holder"] is None
    assert not t.writes("/git/refs") and not t.writes("/merges")
    assert not any(c[1] == "/git/commits/" + b.LAND for c in t.calls)


def test_external_merge_with_own_train_cleans_it_without_verifying(monkeypatch):
    ctx, t = b.setup(monkeypatch)

    def merged(m, p, d, q):
        if p == "/actions/runs" and q.get("head_sha") == b.TIP:
            t.pulls[1].update(merged=True, merge_commit_sha=b.LAND, state="closed")
            t.refs["main"] = b.LAND

    t.hook = merged
    result = b.land(ctx, t)
    assert result["tag"] == "merged-outside" and not result["success"]
    assert t.pulls[100]["state"] == "closed" and list(t.refs) == ["main"]
    assert ctx.store["value"]["holder"] is None
    assert not t.writes("/pulls/1/merge")
    assert "queue did not verify" in t.statuses[-1]["description"]


@pytest.mark.parametrize("wrong", [False, True])
def test_same_task_uncertain_squash_retains_then_verifies(monkeypatch, wrong):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode, t.merge_uncertain_landed = 503, True
    if wrong:
        t.commits[b.LAND]["tree"]["sha"] = "f" * 40

    def unavailable(m, p, d, q):
        if p == "/pulls/1" and t.pulls[1].get("merged"):
            return httpx.Response(503, json={"message": "read unavailable"})

    t.hook = unavailable
    with pytest.raises(PendingVerification):
        b.land(ctx, t)
    assert ctx.store["value"]["terminal"]["tag"] == "uncertain"
    assert ctx.store["value"]["holder"]["train"]["tree"] == b.TREE
    assert not any(c[0] in {"PATCH", "DELETE"} for c in t.writes())
    t.hook = None
    result = b.land(ctx, t)
    assert result["tag"] == ("stop" if wrong else "landed")
    assert ctx.store["value"]["holder"] is None
    assert len(t.writes("/pulls/1/merge")) == 1


@pytest.mark.parametrize("tag", list(Tag))
def test_each_disposition_derives_reporting(tag):
    terminal = Disposition(tag, "one\nline")
    assert terminal.status()["description"] == "one line"
    assert terminal.status()["state"] == (
        "pending"
        if tag in {Tag.RETRY, Tag.BISECT}
        else "success"
        if tag is Tag.LANDED
        else "failure"
    )
    assert terminal.response()["success"] is (tag is Tag.LANDED)
    assert set(terminal.record()) == {"tag", "text", "target_url"}


@pytest.mark.parametrize(
    "case,tag",
    [
        ("happy", "landed"),
        ("red", "red"),
        ("refused", "refused"),
        ("held", "withdrawn"),
        ("wrong-tree", "stop"),
    ],
)
def test_workflow_terminal_has_one_authoritative_tag(monkeypatch, case, tag):
    ctx, t = b.setup(monkeypatch)
    if case == "red":
        t.train_runs[0]["conclusion"] = "failure"
    if case == "refused":
        t.merge_mode = 409
    if case == "held":
        t.pulls[1]["labels"] = [{"name": "hold"}]
    if case == "wrong-tree":
        t.commits[b.LAND]["tree"]["sha"] = "f" * 40
    assert b.land(ctx, t)["tag"] == tag
    record = ctx.store["value"]
    assert record["terminal"]["tag"] == tag
    assert set(record) == {
        "holder",
        "fifo",
        "finished",
        "terminal",
        "errors",
        "bisect",
        "deferred",
    }
    assert "success" not in record["terminal"] and "outcome" not in record["terminal"]


def test_dead_stop_never_downgrades_known_red(monkeypatch):
    ctx, t = f.seed_dead(monkeypatch, "held")
    ctx.store["value"]["terminal"] = {
        "task_id": "dead",
        **Disposition(Tag.RED, "train red: 1").record(),
    }
    asyncio.run(Queue(b.Context(ctx.store, "tick"), t.gh).tick())
    assert ctx.store["value"]["terminal"]["tag"] == "red"
    assert ctx.store["value"]["holder"]["state"] == "stopped"
    assert t.statuses[-1]["description"] == "STOP: queue run dead died, needs a human"


def test_known_terminal_is_not_replaced_by_reporting_error(monkeypatch):
    from workflows.merge_queue.effects import Journal

    ctx, t = b.setup(monkeypatch)
    ctx.store["value"]["holder"].update(task_id=ctx.task_id, state="running")
    journal = Journal(ctx, t.gh)
    known = Disposition(Tag.RED, "train red: 1")
    asyncio.run(journal.finish(known))
    kept = asyncio.run(
        journal.finish(
            Disposition(Tag.REFUSED, "reporting failure"), errors=["reporting failed"]
        )
    )
    assert kept == known
    assert ctx.store["value"]["terminal"]["tag"] == "red"
    assert ctx.store["value"]["errors"] == ["reporting failed"]


def test_terminal_read_failure_preserves_observed_red(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    original = ctx.kv_get
    armed = False
    failed = False

    def arm(m, p, d, q):
        nonlocal armed
        if p == "/actions/runs" and q.get("head_sha") == b.TIP:
            armed = True

    async def read(key):
        nonlocal failed
        if armed and not failed:
            failed = True
            raise RuntimeError("terminal read failed")
        return await original(key)

    t.hook, ctx.kv_get = arm, read
    with pytest.raises(CompletionError, match="terminal read failed"):
        b.land(ctx, t)
    assert ctx.store["value"]["terminal"]["tag"] == "red"
    assert ctx.store["value"]["finished"]["1"] == {
        "head": b.HEAD, "reds": 1, "red_at": ctx.now, "retry": False,
    }


def test_same_task_failed_merge_cleanup_replay_finishes(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.hook = lambda m, p, d, q: (
        httpx.Response(409, json={"message": "merge conflict"})
        if (m, p) == ("POST", "/merges")
        else None
    )
    original = t.gh.request
    armed = True

    def die(m, p, **kwargs):
        nonlocal armed
        value = original(m, p, **kwargs)
        if armed and m == "DELETE":
            armed = False
            raise b.Crash("after cleanup delete")
        return value

    t.gh.request = die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert b.land(ctx, t)["tag"] == "refused"
    assert ctx.store["value"]["holder"] is None
    assert len(t.writes("/merges")) == 1
    assert len([c for c in t.writes() if c[0] == "DELETE"]) == 1


def test_stopped_journal_cannot_mutate_resources(monkeypatch):
    from workflows.merge_queue.effects import Journal, plan_for

    ctx, t = stopped_lane(monkeypatch)
    original = deepcopy(t.writes())
    plan = plan_for("DELETE", "/git/refs/heads/" + b.branch(1, b.HEAD, 0), {})
    with pytest.raises(ValueError, match="only failure status"):
        asyncio.run(
            Journal(b.Context(ctx.store, "tick2"), t.gh, stopped_task="dead").execute(
                plan
            )
        )
    assert t.writes() == original


def test_same_task_uncertainty_resolving_absent_releases(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 503

    def fail_read(m, p, d, q):
        if p == "/pulls/1" and t.writes("/pulls/1/merge"):
            return httpx.Response(503, json={"message": "read down"})

    t.hook = fail_read
    with pytest.raises(PendingVerification):
        b.land(ctx, t)
    assert ctx.store["value"]["terminal"]["tag"] == "uncertain"
    t.hook = None
    result = b.land(ctx, t)
    assert result["tag"] == "refused"
    assert "not merged" in result["reason"]
    assert ctx.store["value"]["holder"] is None
    assert len(t.writes("/pulls/1/merge")) == 1
