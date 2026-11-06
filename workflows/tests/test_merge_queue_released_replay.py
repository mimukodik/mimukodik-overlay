"""Replay the released lane captured from Porta at 2026-11-06 20:58:24Z."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path

import pytest

from workflows.merge_queue.domain import PublicationError
from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b


def test_released_live_task_replay_completes_without_writes(monkeypatch):
    record = json.loads(
        Path(__file__)
        .with_name("fixtures")
        .joinpath("merge_queue_released_lane_2026-11-06.json")
        .read_text()
    )
    ctx = b.Context({"value": deepcopy(record)}, record["terminal"]["task_id"])
    t = b.Transport()

    def github_forbidden(*args, **kwargs):
        raise AssertionError("released replay must not call GitHub")

    async def kv_write_forbidden(*args, **kwargs):
        raise AssertionError("released replay must not write KV")

    monkeypatch.setattr(t.gh, "request", github_forbidden)
    monkeypatch.setattr(ctx, "kv_put", kv_write_forbidden)
    result = asyncio.run(Queue(ctx, t.gh).run({"pr": 486, "head_sha": b.HEAD}))

    assert result == {"tag": "refused", "success": False, "reason": "'tree'"}
    assert ctx.store["value"] == record
    assert not t.calls and not ctx.effects
    assert ctx.logs == [
        ("merge_queue_errors", {"level": "error", "errors": ["execution: 'tree'"]})
    ]


def test_terminal_publication_failure_still_raises(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    put = ctx.kv_put
    attempts = []

    async def unavailable(key, value, **kwargs):
        if value.get("terminal"):
            attempts.append(deepcopy(value["terminal"]))
            raise RuntimeError("terminal store unavailable")
        return await put(key, value, **kwargs)

    monkeypatch.setattr(ctx, "kv_put", unavailable)
    with pytest.raises(PublicationError, match="terminal store unavailable"):
        b.land(ctx, t)
    assert len(attempts) == 3
    assert ctx.store["value"]["terminal"] is None
    assert ctx.store["value"]["holder"]["task_id"] == ctx.task_id
    assert not t.writes("/statuses/" + b.HEAD)
    assert not any(call[0] in {"PATCH", "DELETE"} for call in t.writes())
    assert any(
        name == "merge_queue_stop"
        and fields["reason"] == "STOP: terminal publication unavailable"
        for name, fields in ctx.logs
    )
