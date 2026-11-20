"""Restart witnesses for pre-version admission checkpoints and current reservations."""

import asyncio
from copy import deepcopy

import pytest

from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import admission_run
from workflows.merge_queue.version import QUEUE_VERSION
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_batch as batch


def test_legacy_tick_never_borrows_another_prs_green_ci(monkeypatch):
    ctx, transport, _ = batch.setup(monkeypatch, 3)
    ctx.store["value"] = None
    transport.member_runs[1]["conclusion"] = "failure"
    # The released tick had one runs step per PR. The first review gate
    # inserted another step after PR 1, making PR 2's index collide with PR 3.
    for index, run in enumerate(transport.member_runs, start=2):
        ctx.memo[f"mq:{index}:runs"] = {"value": [admission_run(run)]}

    result = asyncio.run(Queue(ctx, transport.gh).tick())

    assert result["started"]
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1, 3]
    assert len([call for call in transport.calls if call[1] == "/actions/runs"]) == 3


def test_legacy_reservation_without_child_is_replaced(monkeypatch):
    ctx, transport, _ = batch.setup(monkeypatch, 3)
    holder = ctx.store["value"]["holder"]
    holder.pop("version", None)
    holder["since"] = ctx.now - 1
    ctx.memo["mq:6:tick"] = {"value": deepcopy(holder)}

    result = asyncio.run(Queue(ctx, transport.gh).tick())

    assert result["started"]
    assert result["version_release"] == {"previous": None, "current": QUEUE_VERSION}
    assert ctx.starts[0][0]["reservation"] == ctx.now
    assert ctx.starts[0][0]["version"] == QUEUE_VERSION
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1, 2, 3]


def test_same_version_replays_admission_reads_and_reservation(monkeypatch):
    ctx, transport, _ = batch.setup(monkeypatch, 2)
    ctx.store["value"] = None
    ctx.crash = lambda name: name.endswith(":tick")
    with pytest.raises(b.Crash):
        asyncio.run(Queue(ctx, transport.gh).tick())
    before = list(transport.calls)
    reserved = deepcopy(ctx.store["value"]["holder"])
    ctx.crash = None

    result = asyncio.run(Queue(ctx, transport.gh).tick())

    assert result["started"]
    assert transport.calls == before
    assert ctx.store["value"]["holder"] == reserved
    assert len(ctx.starts) == 1


def test_tick_replays_after_recovering_an_inactive_foreign_owner(monkeypatch):
    ctx, transport, _ = batch.setup(monkeypatch, 2)
    ctx.store["value"]["holder"].update(
        task_id="retired-land", state="running", version="previous-digest",
    )
    ctx.crash = lambda name: name.endswith(":tick")
    with pytest.raises(b.Crash):
        asyncio.run(Queue(ctx, transport.gh).tick())
    before = list(transport.calls)
    assert ctx.store["value"]["holder"]["version"] == QUEUE_VERSION
    ctx.crash = None

    result = asyncio.run(Queue(ctx, transport.gh).tick())

    assert result["version_release"] == {"previous": "previous-digest", "current": QUEUE_VERSION}
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1, 2]
    assert transport.calls == before


def test_foreign_pending_squash_keeps_journal_until_github_resolves(monkeypatch):
    from workflows.merge_queue.domain import PendingVerification
    from workflows.tests.test_merge_queue_stacks import stacked

    ctx, transport, remote = stacked(monkeypatch, result="pending")
    with pytest.raises(PendingVerification):
        b.land(ctx, transport)
    ctx.store["value"]["holder"]["version"] = "previous-digest"
    tick = b.Context(ctx.store, "first-tick")
    assert not asyncio.run(Queue(tick, transport.gh).tick())["started"]
    holder = ctx.store["value"]["holder"]
    assert holder["version"] == "previous-digest"
    assert any(intent.get("async_uuid") for intent in holder["intents"].values())
    assert len(transport.writes("/pulls/1/merge-async")) == 1

    remote["result"] = "failed"
    tick = b.Context(ctx.store, "second-tick")
    result = asyncio.run(Queue(tick, transport.gh).tick())

    assert result["started"]
    assert result["version_release"]["previous"] == "previous-digest"
    assert ctx.store["value"]["holder"]["version"] == QUEUE_VERSION
    assert len(transport.writes("/pulls/1/merge-async")) == 1
