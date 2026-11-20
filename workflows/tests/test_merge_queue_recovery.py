import asyncio

import httpx
import pytest

from test_merge_queue import HEAD, Context, api_error, land, setup
from workflows.merge_queue.domain import CompletionError
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import branch


def test_train_ref_404_after_create_retries_before_landing(monkeypatch):
    ctx, transport = setup(monkeypatch)
    name = branch(1, HEAD, 0)
    ref_path = "/git/ref/heads/" + name
    missed = False

    def hook(method, path, data, params):
        nonlocal missed
        if method == "GET" and path == ref_path and name in transport.refs and not missed:
            missed = True
            return httpx.Response(404, json=api_error("Not Found"))

    transport.hook = hook
    assert land(ctx, transport)["tag"] == "landed"

    assert missed
    calls = [(method, path) for method, path, _, _ in transport.calls]
    created = calls.index(("POST", "/git/refs"))
    assert calls[created + 1 : created + 4] == [
        ("GET", ref_path),
        ("GET", ref_path),
        ("POST", "/merges"),
    ]
    assert len(transport.writes("/merges")) == 1
    assert transport.pulls[1]["merged"]
    record = ctx.store["value"]
    assert [member["tag"] for member in record["terminal"]["members"]] == ["landed"]
    assert record["deferred"] == {}


def test_unexpected_engine_step_is_visible_and_same_head_can_reenter(monkeypatch):
    ctx, transport = setup(monkeypatch)
    reason = "TypeError: broken train merge step"

    def hook(method, path, data, params):
        if method == "POST" and path == "/merges":
            raise TypeError("broken train merge step")

    transport.hook = hook
    with pytest.raises(CompletionError, match=reason):
        land(ctx, transport)

    replay = land(ctx, transport)
    record = ctx.store["value"]
    assert record["deferred"] == {}
    assert replay["tag"] == "stop"
    assert [member["tag"] for member in record["terminal"]["members"]] == ["stop"]
    assert record["holder"] is None
    assert len(transport.writes("/merges")) == 1
    status = transport.statuses_by_sha[HEAD][-1]
    assert status["state"] == "failure"
    assert status["description"] == f"STOP: queue engine error: {reason}"

    ctx.now += 1
    tick = Context(store=ctx.store, task="next-tick")
    assert asyncio.run(Queue(tick, transport.gh).run({}))["started"]
    assert tick.starts[0][0]["members"] == [{"pr": 1, "head_sha": HEAD}]
