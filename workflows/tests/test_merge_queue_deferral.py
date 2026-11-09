import asyncio

import pytest

from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b


@pytest.mark.parametrize("cause", ["withdrawn", "refused"])
def test_unchanged_deferred_head_admits_next_pr(monkeypatch, cause):
    ctx, t = b.setup(monkeypatch)
    if cause == "withdrawn":
        t.pulls[1]["title"] = "[skip ci] Implement feature"
    else:
        t.merge_mode = 405
    assert b.land(ctx, t)["tag"] == cause
    t.pulls[2] = b.pull(2)
    tick = b.Context(ctx.store, "next-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
    assert ctx.store["value"]["holder"]["members"][0]["pr"] == 2


@pytest.mark.parametrize(
    "change", ["head", "title", "body", "labels", "base", "settings", "ci", "interval"]
)
def test_deferred_inputs_and_expiry_allow_retry(monkeypatch, change):
    ctx, t = b.setup(monkeypatch)
    t.merge_mode = 405
    assert b.land(ctx, t)["tag"] == "refused"
    if change == "head":
        t.pulls[1]["head"]["sha"] = "f" * 40
        t.pulls[1]["body"] = b.review_body("f" * 40)
        t.train_runs = [b.run("f" * 40)]
    elif change in {"title", "body"}:
        t.pulls[1][change] += " changed"
    elif change == "labels":
        t.pulls[1]["labels"] = [{"name": "new-label"}]
    elif change == "base":
        t.pulls[1]["base"]["sha"] = "f" * 40
    elif change == "ci":
        t.member_runs.append(b.run(id=2, workflow_id=2, name="new gate"))
    elif change == "settings":
        t.settings["squash_merge_commit_message"] = "BLANK"
    else:
        ctx.now += 6 * 3600
    tick = b.Context(ctx.store, "next-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
