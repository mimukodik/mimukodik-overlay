from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from workflows.merge_queue import engine
from workflows.merge_queue.engine import Queue, Outcome, Stop, KEY
from workflows.merge_queue.github import GitHub, ROOT
from workflows.tests import test_merge_queue as base

HEAD, BASE, TIP, LAND, TREE = base.HEAD, base.BASE, base.TIP, base.LAND, base.TREE


def interrupt_merge(monkeypatch):
    ctx, transport = base.setup(monkeypatch)
    original = transport.gh.request
    armed = True

    def request(method, path, **kwargs):
        nonlocal armed
        if armed and method == "PUT":
            armed = False
            raise base.Crash("before squash effect")
        return original(method, path, **kwargs)

    monkeypatch.setattr(transport.gh, "request", request)
    with pytest.raises(base.Crash):
        base.land(ctx, transport)
    assert not transport.writes("/pulls/1/merge")
    return ctx, transport


@pytest.mark.parametrize(
    "change",
    [
        "ownership",
        "main",
        "head",
        "hold",
        "draft",
        "train",
        "ci",
        "coverage",
        "text",
        "image",
    ],
)
def test_restart_refreshes_all_merge_guards(monkeypatch, change):
    ctx, t = interrupt_merge(monkeypatch)
    if change == "ownership":
        ctx.store["value"]["holder"]["task_id"] = "successor"
    elif change == "main":
        t.refs["main"] = "f" * 40
        t.commits[LAND]["parents"] = [{"sha": "f" * 40}]
    elif change == "head":
        t.pulls[1]["head"]["sha"] = "f" * 40
    elif change in {"hold", "draft"}:
        t.pulls[1].update(
            labels=[{"name": "hold"}] if change == "hold" else [],
            draft=change == "draft",
        )
    elif change == "train":
        t.pulls[100]["head"]["sha"] = "f" * 40
    elif change == "ci":
        t.train_runs[0]["conclusion"] = "failure"
    elif change == "coverage":
        t.member_runs.append(base.run(id=2, workflow_id=2, name="new gate"))
    elif change == "text":
        t.pulls[1]["body"] = "[skip ci]"
    else:
        ctx.now = datetime(2026, 11, 6, 12, 59, tzinfo=timezone.utc).timestamp()
    writes_seen = []

    def inspect(method, path, data, params):
        if method == "PUT":
            writes_seen.append((ctx.now, t.next_pr))
            assert change in {"main", "image"}
            if change == "main":
                assert t.next_pr == 102
            if change == "image":
                assert datetime.fromtimestamp(ctx.now, timezone.utc).minute == 5

    t.hook = inspect
    result = base.land(ctx, t)
    if change in {"main", "image"}:
        assert result["success"]
        assert len(writes_seen) == 1
    else:
        assert not result["success"]
        assert not writes_seen


def test_restart_reconciles_landing_before_lost_guards(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    original = t.gh.request
    armed = True

    def interrupt(method, path, **kwargs):
        nonlocal armed
        value = original(method, path, **kwargs)
        if armed and method == "PUT":
            armed = False
            raise base.Crash("after squash")
        return value

    monkeypatch.setattr(t.gh, "request", interrupt)
    with pytest.raises(base.Crash):
        base.land(ctx, t)
    ctx.store["value"]["holder"]["task_id"] = "successor"
    t.pulls[1]["draft"] = True
    assert base.land(ctx, t)["success"]
    assert len(t.writes("/pulls/1/merge")) == 1


class SerialRPC:
    def __init__(self, state):
        self.state = state
        self.queue = asyncio.Queue()
        self.suspended = asyncio.Event()

    async def request(self, payload):
        future = asyncio.get_running_loop().create_future()
        await self.queue.put((payload, future))
        return await future

    async def serve(self):
        s = self.state
        while True:
            p, future = await self.queue.get()
            kind = p["type"]
            s["trace"].append(kind)
            if kind == "ctx.step.get":
                name = p["name"]
                answer = {"done": name in s["memo"], "value": s["memo"].get(name)}
            elif kind == "ctx.step.put":
                s["memo"][p["name"]] = p["value"]
                answer = p["value"]
            elif kind == "ctx.event.wait":
                deadline = s.setdefault("deadline", s["now"] + p["timeout"])
                if not s.get("resumed"):
                    s["now"] += 20 if s["bell"] else p["timeout"]
                    s["resumed"] = True
                    self.suspended.set()
                    return
                if s["bell"]:
                    answer = {"bell": True}
                else:
                    assert s["now"] == deadline
                    future.set_exception(RuntimeError("timed out waiting for event"))
                    continue
            else:
                future.set_exception(
                    AssertionError(f"unexpected serial request: {kind}")
                )
                continue
            future.set_result(answer)


class SerialContext:
    task_id = "serial-task"

    def __init__(self, rpc):
        self.rpc = rpc

    async def step(self, name, fn):
        found = await self.rpc.request({"type": "ctx.step.get", "name": name})
        if found["done"]:
            return found["value"]
        value = await fn()
        await self.rpc.request({"type": "ctx.step.put", "name": name, "value": value})
        return value

    async def wait_for_event(self, name, event, correlation, *, timeout):
        return await self.rpc.request({"type": "ctx.event.wait", "timeout": timeout})

    async def sleep(self, name, duration):
        return await self.rpc.request({"type": "ctx.sleep", "duration": duration})

    def log(self, event, **fields):
        self.rpc.state["logs"].append((event, fields))


@pytest.mark.parametrize("bell", [False, True])
def test_serial_suspend_replay_wake(bell):
    async def drive():
        state = {"now": 0, "memo": {}, "trace": [], "logs": [], "bell": bell}
        for attempt in range(1, 4):
            rpc = SerialRPC(state)
            server = asyncio.create_task(rpc.serve())
            operation = asyncio.create_task(
                Queue(SerialContext(rpc), None).wake("correlation")
            )
            suspension = asyncio.create_task(rpc.suspended.wait())
            done, _ = await asyncio.wait(
                {operation, suspension}, timeout=1, return_when=asyncio.FIRST_COMPLETED
            )
            try:
                assert done, "protocol did not complete or suspend"
                if operation in done:
                    reason = operation.result()
                    assert reason == ("bell" if bell else "timeout")
                    assert state["now"] == (20 if bell else 60)
                    assert attempt == 2
                    assert "ctx.sleep" not in state["trace"]
                    assert state["logs"][-1][1]["reason"] == reason
                    assert list(state["memo"].values()) == [{"value": reason}]
                    return
            finally:
                for task in (server, operation, suspension):
                    task.cancel()
                await asyncio.gather(
                    server, operation, suspension, return_exceptions=True
                )
        raise AssertionError("did not complete")

    asyncio.run(drive())


def test_late_green_does_not_pass_deadline(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["status"] = "in_progress"

    def delayed(c):
        c.now += 3601
        t.train_runs[0]["status"] = "completed"

    ctx.on_wake = delayed
    result = base.land(ctx, t)
    assert result["reason"] == "CI did not finish"
    assert not t.writes("/pulls/1/merge")


def test_ci_wait_caps_remaining_time(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["status"] = "in_progress"
    calls = 0

    def delay(c):
        nonlocal calls
        calls += 1
        if calls == 1:
            c.now += 3523

    ctx.on_wake = delay
    assert base.land(ctx, t)["reason"] == "CI did not finish"
    assert [e[1] for e in ctx.effects if e[0] == "event_wait"] == [60, 17]


@pytest.mark.parametrize(
    "family", ["/pulls", "/git", "/actions/runs", "/commits", "/statuses", "/compare"]
)
@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "PUT", "DELETE"])
def test_grant_family_boundary(family, method):
    calls = []

    def send(request):
        calls.append(request)
        return httpx.Response(200, json={})

    gh = GitHub(
        httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(send)
        )
    )
    gh.request(method, ROOT + family)
    gh.request(method, ROOT + family + "/one/two")
    assert len(calls) == 2
    for suffix in [family + "x", family.rsplit("/", 1)[0] + "/sibling"]:
        calls.clear()
        with pytest.raises(ValueError):
            gh.request(method, ROOT + suffix)
        assert not calls


@pytest.mark.parametrize(
    "method", ["GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS", "TRACE"]
)
def test_grant_exact_routes_and_other_families(method):
    calls = []

    def send(request):
        calls.append(request)
        return httpx.Response(200, json={})

    gh = GitHub(
        httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(send)
        )
    )
    for suffix in [
        "",
        "/merges",
        "/merges/extra",
        "/pullsx",
        "/issues/1/comments",
        "/actions/caches",
        "/contents/file",
        "/pulls",
    ]:
        calls.clear()
        allowed = (suffix == "" and method == "GET") or (
            suffix in {"/merges", "/pulls"}
            and method in {"GET", "POST", "PATCH", "PUT", "DELETE"}
        )
        if allowed:
            gh.request(method, ROOT + suffix)
            assert len(calls) == 1
        else:
            with pytest.raises(ValueError):
                gh.request(method, ROOT + suffix)
            assert not calls


def test_interrupted_rerun_delayed_visibility(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "cancelled"
    t.hook = lambda m, p, d, q: (
        httpx.Response(201, json={}) if p.endswith("/rerun") else None
    )
    original = t.gh.request
    armed = True

    def interrupted(method, path, **kwargs):
        nonlocal armed
        answer = original(method, path, **kwargs)
        if armed and method == "POST" and path.endswith("/rerun"):
            armed = False
            raise base.Crash("accepted, counter not visible")
        return answer

    monkeypatch.setattr(t.gh, "request", interrupted)
    with pytest.raises(base.Crash):
        base.land(ctx, t)
    wakes = []

    def advance(c):
        wakes.append(c.now)
        assert len(t.writes("/actions/runs/1/rerun")) == 1
        if len(wakes) == 2:
            t.train_runs[0].update(run_attempt=2, conclusion="success")

    ctx.on_wake = advance
    assert base.land(ctx, t)["success"]
    assert len(wakes) == 2
    assert len(t.writes("/actions/runs/1/rerun")) == 1


def test_rerun_unresolved_is_explicit(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "cancelled"
    t.hook = lambda m, p, d, q: (
        httpx.Response(503, json={}) if p.endswith("/rerun") else None
    )
    assert base.land(ctx, t)["reason"] == "rerun uncertain: attempt did not advance"
    assert len(t.writes("/actions/runs/1/rerun")) == 1


@pytest.mark.parametrize("withdrawal", ["hold", "draft", "text"])
def test_temporary_withdrawal_same_head_reenters(monkeypatch, withdrawal):
    ctx, t = base.setup(monkeypatch)

    def withdraw(m, p, d, q):
        if p == "/actions/runs" and q["head_sha"] == TIP:
            if withdrawal == "hold":
                t.pulls[1]["labels"] = [{"name": "hold"}]
            elif withdrawal == "draft":
                t.pulls[1]["draft"] = True
            else:
                t.pulls[1]["body"] = "[skip ci]"

    t.hook = withdraw
    assert not base.land(ctx, t)["success"]
    assert ctx.store["value"]["finished"] == {}
    t.hook = None
    t.pulls[1].update(labels=[], draft=False, body="clean")
    tick = base.Context(ctx.store, "new-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
    assert ctx.store["value"]["fifo"][0]["head_sha"] == HEAD


def seed_dead(monkeypatch, state):
    ctx, t = base.setup(monkeypatch)
    holder = ctx.store["value"]["holder"]
    holder.update(
        task_id="dead", state="running", train={"base": BASE, "tip": TIP, "tree": TREE}
    )
    if state == "merged":
        t.pulls[1].update(merged=True, state="closed", merge_commit_sha=LAND)
        t.refs["main"] = LAND
    elif state == "closed":
        t.pulls[1]["state"] = "closed"
    elif state == "held":
        t.pulls[1]["labels"] = [{"name": "hold"}]
    for attempt in range(3):
        name = base.branch(1, HEAD, attempt)
        t.refs[name] = TIP
        for n in [100 + attempt, 200 + attempt]:
            t.pulls[n] = {
                **base.pull(n),
                "draft": True,
                "head": {"sha": TIP, "ref": name},
            }
    return ctx, t


@pytest.mark.parametrize("state", ["merged", "closed", "held"])
def test_dead_holder_empty_fifo_recovery(monkeypatch, state):
    ctx, t = seed_dead(monkeypatch, state)
    tick = base.Context(ctx.store, "recovery-tick")
    assert asyncio.run(Queue(tick, t.gh).tick()) == {
        "started": False,
        "recovered": True,
    }
    assert ctx.store["value"]["holder"] is None
    assert ctx.store["value"]["fifo"] == []
    assert not tick.starts
    assert all(p["state"] == "closed" for n, p in t.pulls.items() if n >= 100)
    assert list(t.refs) == ["main"]
    assert not t.writes("/merges") and not t.writes("/pulls/1/merge")
    status = t.writes("/statuses/" + HEAD)[-1][2]
    assert status["state"] == ("success" if state == "merged" else "failure")
    assert not any(c[0] == "POST" and c[1] in {"/git/refs", "/pulls"} for c in t.calls)


def test_recovery_fence_prevents_cleanup_after_takeover(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "closed")
    tick = base.Context(ctx.store, "recovery-tick")

    def steal(m, p, d, q):
        if p.endswith("/statuses"):
            ctx.store["value"]["holder"]["task_id"] = "successor"

    t.hook = steal
    with pytest.raises(Stop, match="recovery fence lost"):
        asyncio.run(Queue(tick, t.gh).tick())
    assert not t.writes()
    assert ctx.store["value"]["holder"]["task_id"] == "successor"


def test_rerun_crash_before_effect_stays_uncertain(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "cancelled"
    original = t.gh.request
    armed = True

    def before_effect(method, path, **kwargs):
        nonlocal armed
        if armed and method == "POST" and path.endswith("/rerun"):
            armed = False
            raise base.Crash("intent persisted, no answer")
        return original(method, path, **kwargs)

    monkeypatch.setattr(t.gh, "request", before_effect)
    with pytest.raises(base.Crash):
        base.land(ctx, t)
    assert "rerun uncertain" in base.land(ctx, t)["reason"]
    assert not t.writes("/actions/runs/1/rerun")


@pytest.mark.parametrize("effect", ["status", "close", "delete", "release"])
def test_recovery_interrupted_effect_replay(monkeypatch, effect):
    ctx, t = seed_dead(monkeypatch, "merged")
    tick = base.Context(ctx.store, "recovery-tick")
    original = t.gh.request
    put = tick.kv_put
    armed = True

    def interrupt(method, path, **kwargs):
        nonlocal armed
        value = original(method, path, **kwargs)
        if armed and (
            (effect == "status" and method == "POST" and "/statuses/" in path)
            or (effect == "close" and method == "PATCH")
            or (effect == "delete" and method == "DELETE")
        ):
            armed = False
            raise base.Crash(effect)
        return value

    async def release(key, value, **kwargs):
        nonlocal armed
        stored = await put(key, value, **kwargs)
        if armed and effect == "release" and stored and value["holder"] is None:
            armed = False
            raise base.Crash(effect)
        return stored

    monkeypatch.setattr(t.gh, "request", interrupt)
    tick.kv_put = release
    with pytest.raises(base.Crash):
        asyncio.run(Queue(tick, t.gh).tick())
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["holder"] is None
    assert len(t.writes("/statuses/" + HEAD)) == 1
    assert len([c for c in t.writes() if c[0] == "PATCH"]) == 6
    assert len([c for c in t.writes() if c[0] == "DELETE"]) == 3


def test_recovery_preserves_concurrent_fifo(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "closed")
    tick = base.Context(ctx.store, "recovery-tick")

    def append(m, p, d, q):
        if p.endswith("/statuses"):
            ctx.store["value"]["fifo"].append(base.entry(2, "f" * 40))

    t.hook = append
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["fifo"] == [base.entry(2, "f" * 40)]


def test_overlapping_recovery_ticks_one_owner(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "closed")
    ticks = [base.Context(ctx.store, f"recovery-{n}") for n in range(2)]

    async def status(task):
        return {"active": task != "dead"}

    for tick in ticks:
        tick.run_status = status

    async def overlap():
        return await asyncio.gather(*(Queue(tick, t.gh).tick() for tick in ticks))

    results = asyncio.run(overlap())
    assert sum(r.get("recovered", False) for r in results) == 1
    assert len(t.writes("/statuses/" + HEAD)) == 1
    assert not any(tick.starts for tick in ticks)


def test_recovery_wrong_landed_tree_stops(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "merged")
    t.commits[LAND]["tree"]["sha"] = "f" * 40
    tick = base.Context(ctx.store, "recovery-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert t.writes("/statuses/" + HEAD)[-1][2]["state"] == "failure"
    assert any(e == "merge_queue_stop" for e, _ in tick.logs)
    assert ctx.store["value"]["holder"] is None
    assert not t.writes("/pulls/1/merge")


def test_recovery_red_outcome_preserves_suppression(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "held")
    ctx.store["value"]["holder"]["result"] = {
        "outcome": Outcome.RED.value,
        "reason": "train red: 1",
    }
    tick = base.Context(ctx.store, "recovery-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["finished"] == {"1": HEAD}
    t.pulls[1]["labels"] = []
    assert not asyncio.run(Queue(base.Context(ctx.store, "new-tick"), t.gh).tick())[
        "started"
    ]


def test_image_wait_preserves_six_merge_writes(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    ctx.now += 30 * 60
    ctx.store["value"]["holder"]["since"] = ctx.now
    t.merge_mode = 503
    assert "retries exhausted" in base.land(ctx, t)["reason"]
    assert len(t.writes("/pulls/1/merge")) == 6
    assert any(e[0] == "sleep_until" for e in ctx.effects)


@pytest.mark.parametrize("red", [False, True])
def test_status_targets_train_and_body_has_full_task_id(monkeypatch, red):
    ctx, t = base.setup(monkeypatch)
    ctx.task_id = "3707c61b-daa0-4795-a926-987f289b1407"
    if red:
        t.train_runs[0]["conclusion"] = "failure"
    assert base.land(ctx, t)["success"] is not red
    status = t.writes("/statuses/" + HEAD)[-1][2]
    assert status["target_url"] == t.pulls[100]["html_url"]
    assert status["target_url"] != t.train_runs[0]["html_url"]
    assert ctx.task_id in t.writes("/pulls")[0][2]["body"]
    assert "\n" not in status["description"]


@pytest.mark.parametrize("withdrawal", ["hold", "draft", "text"])
def test_status_omits_target_without_train_or_named_run(monkeypatch, withdrawal):
    ctx, t = base.setup(monkeypatch)
    if withdrawal == "hold":
        t.pulls[1]["labels"] = [{"name": "hold"}]
    elif withdrawal == "draft":
        t.pulls[1]["draft"] = True
    else:
        t.pulls[1]["body"] = "[skip ci]"
    assert not base.land(ctx, t)["success"]
    status = t.writes("/statuses/" + HEAD)[-1][2]
    assert "target_url" not in status
    assert not t.writes("/pulls")
    assert "\n" not in status["description"]


def test_status_targets_named_failing_actions_run_without_train(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    t.member_runs[0]["conclusion"] = "failure"
    t.member_runs[0]["html_url"] = (
        "https://github.com/mimukodik/agent-native/actions/runs/97531"
    )
    assert base.land(ctx, t)["reason"] == "member red: 1"
    status = t.writes("/statuses/" + HEAD)[-1][2]
    assert status["target_url"] == t.member_runs[0]["html_url"]
    assert not t.writes("/pulls")


def test_recovery_status_targets_train(monkeypatch):
    ctx, t = seed_dead(monkeypatch, "merged")
    tick = base.Context(ctx.store, "recovery")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    status = t.writes("/statuses/" + HEAD)[-1][2]
    assert status["target_url"] in [
        p["html_url"] for n, p in t.pulls.items() if n >= 100
    ]
    assert "\n" not in status["description"]


def test_unknown_train_open_reconciles_link(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    original = t.gh.request
    armed = True

    def lost_response(method, path, **kwargs):
        nonlocal armed
        answer = original(method, path, **kwargs)
        if armed and method == "POST" and path == ROOT + "/pulls":
            armed = False
            raise engine.GitHubError(503, "answer lost")
        return answer

    monkeypatch.setattr(t.gh, "request", lost_response)
    assert base.land(ctx, t)["success"]
    assert len(t.writes("/pulls")) == 1
    assert (
        t.writes("/statuses/" + HEAD)[-1][2]["target_url"] == t.pulls[100]["html_url"]
    )
