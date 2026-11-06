import asyncio
import httpx
import pytest
from workflows.tests import test_merge_queue as b
from workflows.merge_queue.engine import Queue, GitHubError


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
    receipt = ctx.store["value"]
    assert receipt["terminal"]["task_id"] == ctx.task_id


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
    result = engine_terminal(ctx.store["value"])
    assert not result["success"] and "STOP: main" in result["reason"]
    assert any(c[1] == "/git/commits/" + b.LAND for c in t.calls)
    assert any(name == "merge_queue_stop" for name, _ in ctx.logs)
    assert len(t.writes("/pulls/1/merge")) == 1


def engine_terminal(record):
    from workflows.merge_queue.domain import Disposition

    return Disposition.load(record["terminal"]).response()
