import asyncio
import httpx
import pytest
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_fix1 as f
from workflows.merge_queue.engine import Queue, GitHubError


def test_recovery_status_failure_still_cleans_and_releases(monkeypatch):
    ctx, t = f.seed_dead(monkeypatch, "closed")
    t.fail_status = True
    tick = b.Context(ctx.store, "11111111-1111-4111-8111-111111111111")
    with pytest.raises(GitHubError):
        asyncio.run(Queue(tick, t.gh).tick())
    assert ctx.store["value"]["holder"] is None
    assert not any(p["state"] == "open" for n, p in t.pulls.items() if n >= 100)
    assert list(t.refs) == ["main"]


def test_dead_after_red_does_not_readmit_same_head(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    put = ctx.kv_put

    async def stop_before_outcome(key, value, **kwargs):
        if (value.get("holder") or {}).get("result"):
            raise b.Crash("before outcome save")
        return await put(key, value, **kwargs)

    ctx.kv_put = stop_before_outcome
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    tick = b.Context(ctx.store, "11111111-1111-4111-8111-111111111111")
    asyncio.run(Queue(tick, t.gh).tick())
    nxt = b.Context(ctx.store, "22222222-2222-4222-8222-222222222222")
    assert not asyncio.run(Queue(nxt, t.gh).tick())["started"]


def test_restart_keeps_six_merge_write_limit(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 503
    request = t.gh.request
    armed = True

    def lost(method, path, **kwargs):
        nonlocal armed
        try:
            return request(method, path, **kwargs)
        except GitHubError:
            if armed and method == "PUT":
                armed = False
                raise b.Crash("after attempt before checkpoint")
            raise

    t.gh.request = lost
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert "retries exhausted" in b.land(ctx, t)["reason"]
    assert len(t.writes("/pulls/1/merge")) <= 6


def test_failed_merge_reread_does_not_discard_verification(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 503
    t.merge_uncertain_landed = True
    t.commits[b.LAND]["tree"]["sha"] = "f" * 40
    once = True

    def outage(m, p, d, q):
        nonlocal once
        if once and p == "/pulls/1" and t.pulls[1].get("merged"):
            once = False
            return httpx.Response(503, json={"message": "temporary reread outage"})

    t.hook = outage
    b.land(ctx, t)
    tick = b.Context(ctx.store, "11111111-1111-4111-8111-111111111111")
    asyncio.run(Queue(tick, t.gh).tick())
    assert any(c[1] == "/git/commits/" + b.LAND for c in t.calls)
    assert any(name == "merge_queue_stop" for name, _ in ctx.logs + tick.logs)


from workflows.merge_queue.domain import (
    Effect,
    PendingVerification,
    CompletionError,
    Stop,
)
from workflows.merge_queue.github import ROOT
from workflows.merge_queue.logic import branch


WRITES = [
    (Effect.REF, "POST", "/git/refs"),
    (Effect.TRAIN_MERGE, "POST", "/merges"),
    (Effect.TRAIN_PR, "POST", "/pulls"),
    (Effect.RERUN, "POST", "/actions/runs/1/rerun"),
    (Effect.SQUASH, "PUT", "/pulls/1/merge"),
    (Effect.STATUS, "POST", "/statuses/" + b.HEAD),
    (Effect.CLOSE, "PATCH", "/pulls/100"),
    (Effect.DELETE, "DELETE", "/git/refs/heads/" + branch(1, b.HEAD, 0)),
]


@pytest.mark.parametrize(
    "effect,method,path", WRITES, ids=[e.value for e, _, _ in WRITES]
)
@pytest.mark.parametrize("boundary", ["before", "after"])
def test_every_write_has_replayable_intent(monkeypatch, effect, method, path, boundary):
    ctx, t = b.setup(monkeypatch)
    if effect is Effect.RERUN:
        t.train_runs[0]["conclusion"] = "cancelled"
        ctx.on_wake = lambda _: (
            t.train_runs[0].update(conclusion="success")
            if t.train_runs[0]["run_attempt"] > 1
            else None
        )
    original = t.gh.request
    armed = True
    saved_intents = []

    def interrupt(m, p, **kwargs):
        nonlocal armed
        match = armed and (m, p) == (method, ROOT + path)
        if match:
            intents = ctx.store["value"]["holder"].get("intents", {})
            found = [
                i
                for i in intents.values()
                if i["kind"] == effect.value
                and i["method"] == method
                and i["path"] == path
            ]
            assert (
                found
                and found[-1]["state"] == "unresolved"
                and found[-1]["dispatches"] >= 1
            )
            saved_intents.extend(found)
            armed = False
            if boundary == "before":
                raise b.Crash("intent durable, dispatch not observed")
        answer = original(m, p, **kwargs)
        if match and boundary == "after":
            raise b.Crash("effect observed, result not durable")
        return answer

    t.gh.request = interrupt
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert saved_intents
    result = b.land(ctx, t)
    if effect is Effect.RERUN and boundary == "before":
        assert "rerun uncertain" in result["reason"]
        assert not t.writes(path)
    else:
        assert result["success"]
        assert len(t.writes(path)) == 1
    receipt = ctx.store["value"]["last_completion"]
    intents = receipt["holder"]["intents"]
    assert any(i["kind"] == effect.value for i in intents.values())
    if effect is Effect.SQUASH:
        assert sum(i["kind"] == "squash" for i in intents.values()) <= 6


@pytest.mark.parametrize("failure", ["status", "close", "delete"])
def test_recovery_collects_errors_and_attempts_all_cleanup(monkeypatch, failure):
    ctx, t = f.seed_dead(monkeypatch, "closed")
    first_ref = "/git/refs/heads/" + branch(1, b.HEAD, 0)

    def fail(m, p, d, q):
        if (
            (failure == "status" and m == "POST" and p.startswith("/statuses/"))
            or (failure == "close" and m == "PATCH" and p == "/pulls/100")
            or (failure == "delete" and m == "DELETE" and p == first_ref)
        ):
            return httpx.Response(500, json={"message": failure + " broke"})

    t.hook = fail
    tick = b.Context(ctx.store, "11111111-1111-4111-8111-111111111111")
    with pytest.raises(CompletionError, match=failure):
        asyncio.run(Queue(tick, t.gh).tick())
    assert ctx.store["value"]["holder"] is None
    assert len([c for c in t.writes() if c[0] == "PATCH"]) == 6
    assert len([c for c in t.writes() if c[0] == "DELETE"]) == 3
    assert ctx.store["value"]["last_recovery"]["errors"]
    assert any(name == "merge_queue_errors" for name, _ in tick.logs)


def test_multiple_completion_errors_are_aggregated(monkeypatch):
    ctx, t = f.seed_dead(monkeypatch, "closed")

    def fail(m, p, d, q):
        if m in {"POST", "PATCH", "DELETE"}:
            return httpx.Response(500, json={"message": "failed " + m + " " + p})

    t.hook = fail
    tick = b.Context(ctx.store, "tick")
    with pytest.raises(CompletionError) as error:
        asyncio.run(Queue(tick, t.gh).tick())
    assert (
        "status" in str(error.value)
        and "close" in str(error.value)
        and "delete" in str(error.value)
    )
    assert len(t.writes()) == 10
    assert ctx.store["value"]["holder"] is None


@pytest.mark.parametrize("wrong", [False, True])
def test_unavailable_squash_reads_keep_verification_for_recovery(monkeypatch, wrong):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 503
    t.merge_uncertain_landed = True
    if wrong:
        t.commits[b.LAND]["tree"]["sha"] = "f" * 40

    def unavailable(m, p, d, q):
        if p == "/pulls/1" and t.pulls[1].get("merged"):
            return httpx.Response(503, json={"message": "rereads unavailable"})

    t.hook = unavailable
    with pytest.raises(PendingVerification, match="verification pending"):
        b.land(ctx, t)
    holder = ctx.store["value"]["holder"]
    pending = [i for i in holder["intents"].values() if i["kind"] == "squash"]
    assert len(pending) == 1 and pending[0]["state"] == "unresolved"
    assert pending[0]["pins"] == {
        "pr": 1,
        "base": b.BASE,
        "head": b.HEAD,
        "tree": b.TREE,
    }
    assert not any(c[0] in {"PATCH", "DELETE"} for c in t.writes())
    assert any(name == "merge_queue_stop" for name, _ in ctx.logs)
    t.hook = None
    tick = b.Context(ctx.store, "recovery")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["holder"] is None
    assert any(c[1] == "/git/commits/" + b.LAND for c in t.calls)
    assert t.statuses[-1]["state"] == ("failure" if wrong else "success")
    if wrong:
        assert any(name == "merge_queue_stop" for name, _ in tick.logs)
    assert len(t.writes("/pulls/1/merge")) == 1


def test_recovery_red_without_any_disposition_publication(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    original = ctx.kv_put

    async def die(key, value, **kwargs):
        if (value.get("holder") or {}).get("disposition"):
            raise b.Crash("before observed disposition persisted")
        return await original(key, value, **kwargs)

    ctx.kv_put = die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert not ctx.store["value"]["holder"].get("disposition")
    tick = b.Context(ctx.store, "recovery")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["finished"] == {"1": b.HEAD}
    assert not asyncio.run(Queue(b.Context(ctx.store, "next"), t.gh).tick())["started"]


@pytest.mark.parametrize(
    "effect,method,path", WRITES[:5], ids=[e.value for e, _, _ in WRITES[:5]]
)
@pytest.mark.parametrize("boundary", ["before", "after"])
def test_dead_writer_recovery_uses_intents(monkeypatch, effect, method, path, boundary):
    ctx, t = b.setup(monkeypatch)
    original = t.gh.request
    armed = True
    if effect is Effect.RERUN:
        t.train_runs[0]["conclusion"] = "cancelled"

    def die(m, p, **kwargs):
        nonlocal armed
        match = armed and (m, p) == (method, ROOT + path)
        if match:
            armed = False
            if boundary == "before":
                raise b.Crash("dead before dispatch")
        value = original(m, p, **kwargs)
        if match:
            raise b.Crash("dead after dispatch")
        return value

    t.gh.request = die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    tick = b.Context(ctx.store, "recovery")
    assert asyncio.run(Queue(tick, t.gh).tick())["recovered"]
    assert ctx.store["value"]["holder"] is None
    assert not any(p["state"] == "open" for n, p in t.pulls.items() if n >= 100)
    assert list(t.refs) == ["main"]
    assert len(t.writes(path)) == (1 if boundary == "after" else 0)
    if effect is Effect.SQUASH and boundary == "after":
        assert t.statuses[-1]["state"] == "success"


def test_known_landing_commit_read_pending_is_recovered(monkeypatch):
    ctx, t = b.setup(monkeypatch)

    def fail(m, p, d, q):
        if p == "/git/commits/" + b.LAND:
            return httpx.Response(503, json={"message": "commit unavailable"})

    t.hook = fail
    with pytest.raises(PendingVerification):
        b.land(ctx, t)
    intent = next(
        i
        for i in ctx.store["value"]["holder"]["intents"].values()
        if i["kind"] == "squash"
    )
    assert intent["state"] == "unresolved" and intent["landed_sha"] == b.LAND
    t.hook = None
    assert asyncio.run(Queue(b.Context(ctx.store, "recovery"), t.gh).tick())[
        "recovered"
    ]
    assert t.statuses[-1]["state"] == "success"
    assert len(t.writes("/pulls/1/merge")) == 1


def test_created_then_closed_train_is_not_opened_again(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    original = t.gh.request
    armed = True

    def close_and_die(m, p, **kwargs):
        nonlocal armed
        value = original(m, p, **kwargs)
        if armed and (m, p) == ("POST", ROOT + "/pulls"):
            armed = False
            t.pulls[100]["state"] = "closed"
            raise b.Crash("created, closed before result persisted")
        return value

    t.gh.request = close_and_die
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    assert b.land(ctx, t)["success"]
    assert len(t.writes("/pulls")) == 1


def test_positive_absence_resend_bound(monkeypatch):
    from workflows.merge_queue.effects import Journal, plan_for, DISPATCH_LIMIT

    ctx, t = b.setup(monkeypatch)
    ctx.store["value"]["holder"].update(task_id=ctx.task_id, state="running")

    def fail(m, p, d, q):
        if m == "POST" and p == "/git/refs":
            return httpx.Response(503, json={"message": "not applied"})

    t.hook = fail
    plan = plan_for("POST", "/git/refs", {"ref": "refs/heads/test", "sha": b.BASE})
    journal = Journal(ctx, t.gh)
    for _ in range(DISPATCH_LIMIT):
        with pytest.raises(GitHubError):
            asyncio.run(journal.execute(plan))
    with pytest.raises(Stop, match="dispatch limit"):
        asyncio.run(journal.execute(plan))
    assert len(t.writes("/git/refs")) == DISPATCH_LIMIT


@pytest.mark.parametrize("red", [False, True])
def test_disposition_is_durable_before_cleanup(monkeypatch, red):
    ctx, t = b.setup(monkeypatch)
    if red:
        t.train_runs[0]["conclusion"] = "failure"
    original = ctx.kv_put

    async def die_before_result(key, value, **kwargs):
        if (value.get("holder") or {}).get("result"):
            raise b.Crash("before terminal result publication")
        return await original(key, value, **kwargs)

    ctx.kv_put = die_before_result
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    disposition = ctx.store["value"]["holder"]["disposition"]
    assert disposition["outcome"] == ("red" if red else "landed")
    assert not any(c[0] in {"PATCH", "DELETE"} for c in t.writes())


def test_completion_reconciles_unresolved_squash_after_result_store_error(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.commits[b.LAND]["tree"]["sha"] = "f" * 40
    original = ctx.kv_put
    armed = True

    async def failed_store(key, value, **kwargs):
        nonlocal armed
        intents = (value.get("holder") or {}).get("intents", {})
        if armed and any(i.get("landed_sha") for i in intents.values()):
            armed = False
            raise RuntimeError("result store temporarily unavailable")
        return await original(key, value, **kwargs)

    ctx.kv_put = failed_store
    with pytest.raises(CompletionError, match="result store"):
        b.land(ctx, t)
    result = ctx.store["value"]["last_completion"]["result"]
    assert not result["success"] and "STOP: main" in result["reason"]
    assert any(c[1] == "/git/commits/" + b.LAND for c in t.calls)
    assert any(name == "merge_queue_stop" for name, _ in ctx.logs)
    assert len(t.writes("/pulls/1/merge")) == 1
