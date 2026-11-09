from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from workflows.merge_queue import engine
from workflows.merge_queue.engine import Queue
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
        t.pulls[1]["body"] = "[skip ci]\n" + base.review_body(t.pulls[1]["head"]["sha"])
    else:
        ctx.now = datetime(2026, 11, 6, 22, 59, tzinfo=timezone.utc).timestamp()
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


def test_restart_after_write_lost_lane_does_not_touch_successor(monkeypatch):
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
    assert "lane lost" in base.land(ctx, t)["reason"]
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
                Queue(SerialContext(rpc), None).wake("correlation", 60)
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
            c.now += 3300

    ctx.on_wake = delay
    assert base.land(ctx, t)["reason"] == "CI did not finish"
    assert [e[1] for e in ctx.effects if e[0] == "sleep"] == [180, 120]
    assert not any(e[0] == "event_wait" for e in ctx.effects)


@pytest.mark.parametrize("dispatch,sleeps", [(5, [180, 5]), (15, [180])])
def test_ci_poll_caps_at_the_deadline_after_a_slow_rerun(
    monkeypatch, dispatch, sleeps
):
    ctx, t = base.setup(monkeypatch)
    t.train_runs[0]["status"] = "in_progress"
    calls = 0

    def delay(c):
        nonlocal calls
        calls += 1
        if calls == 1:
            c.now += 3410
            t.train_runs[0].update(status="completed", conclusion="cancelled")

    def slow_rerun(method, path, data, params):
        if path.endswith("/rerun"):
            ctx.now += dispatch
            return httpx.Response(201, json={})
        return None

    ctx.on_wake = delay
    t.hook = slow_rerun
    assert base.land(ctx, t)["reason"] == "rerun uncertain: attempt did not advance"
    assert [e[1] for e in ctx.effects if e[0] == "sleep"] == sleeps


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
                t.pulls[1]["body"] = "[skip ci]\n" + base.review_body(t.pulls[1]["head"]["sha"])

    t.hook = withdraw
    assert not base.land(ctx, t)["success"]
    assert ctx.store["value"]["finished"] == {}
    t.hook = None
    t.pulls[1].update(labels=[], draft=False, body=base.review_body(HEAD))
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


def test_image_wait_preserves_six_merge_writes(monkeypatch):
    ctx, t = base.setup(monkeypatch)
    ctx.now = datetime(2026, 11, 6, 22, 45, tzinfo=timezone.utc).timestamp()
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
        t.pulls[1]["body"] = "[skip ci]\n" + base.review_body(t.pulls[1]["head"]["sha"])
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
