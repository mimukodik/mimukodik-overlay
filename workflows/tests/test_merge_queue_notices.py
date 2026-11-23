"""The slot owns retry allowances and one review effect per notice."""

import asyncio
from uuid import UUID

import httpx
import pytest

from workflows.merge_queue.domain import notice_key
from workflows.merge_queue import engine
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import normalized, refresh, select
from workflows.tests import test_merge_queue as b

HEAD2 = "f" * 40
REVIEWS = "/pulls/1/reviews"


def unlabeled(head=b.HEAD, label="hold"):
    return {
        "webhook": {
            "headers": {"x-github-event": "pull_request"},
            "body": {
                "action": "unlabeled",
                "label": {"name": label},
                "repository": {"full_name": b.REPO},
                "pull_request": {"number": 1, "head": {"sha": head}},
            },
        }
    }


def tick(ctx, transport, seconds, params=None):
    ctx.now += seconds
    task_id = str(UUID(int=(int(ctx.now * 1000) << 80) | (7 << 76) | (2 << 62)))
    runner = b.Context(ctx.store, task_id)
    result = asyncio.run(Queue(runner, transport.gh).run(params or {}))
    return result, runner


def hold_toggle(ctx, transport):
    transport.pulls[1]["labels"] = [{"name": "hold"}]
    assert not tick(ctx, transport, 1)[0]["started"]
    transport.pulls[1]["labels"] = []
    return tick(ctx, transport, 1, unlabeled())


def red(monkeypatch, job="Plan browser"):
    ctx, transport = b.setup(monkeypatch)
    transport.train_runs[0].update(conclusion="failure", run_attempt=2)
    transport.jobs[1] = [
        {"id": 10, "name": "Older failure", "status": "completed", "conclusion": "failure", "run_attempt": 1},
        {"id": 11, "name": job, "status": "completed", "conclusion": "failure", "run_attempt": 2},
        {"id": 12, "name": "Audit", "status": "completed", "conclusion": "success", "run_attempt": 2},
    ]
    return ctx, transport


def test_red_then_hold_toggle_then_green_lands_with_one_notice(monkeypatch):
    ctx, transport = red(monkeypatch)
    assert b.land(ctx, transport)["tag"] == "red"
    review = transport.reviews[1][0]["body"]
    assert "/actions/runs/1/attempts/2" in review
    assert "Plan browser</code> (job 11)" in review
    assert "Older failure" not in review and "Audit" not in review
    assert "include both job IDs and the failing lines inline" in review
    assert "Then add and remove `hold`" in review
    assert "Merge queue (mimukodik-overlay), automated." in review
    assert not tick(ctx, transport, 1)[0]["started"]

    result, runner = hold_toggle(ctx, transport)
    assert result["started"]
    params = runner.starts[0][0]
    transport.train_runs = [b.run(b.TIP, id=2)]
    land = b.Context(ctx.store, "owner-retry")
    assert asyncio.run(Queue(land, transport.gh).run(params))["tag"] == "landed"
    assert len(transport.writes(REVIEWS)) == 1
    assert "Retry train task: owner-retry" in transport.writes("/merges")[-1][2]["commit_message"]


def test_red_twice_needs_new_head_and_has_no_third_selection(monkeypatch):
    ctx, transport = red(monkeypatch)
    assert b.land(ctx, transport)["tag"] == "red"
    result, runner = hold_toggle(ctx, transport)
    assert result["started"]
    transport.train_runs[0]["id"] = 2
    retry = b.Context(ctx.store, "owner-retry")
    assert asyncio.run(Queue(retry, transport.gh).run(runner.starts[0][0]))["tag"] == "red"
    assert "This head was red twice. A new head is needed." in transport.reviews[1][1]["body"]
    assert not hold_toggle(ctx, transport)[0]["started"]
    assert not select(normalized(ctx.store["value"]), ctx.now)
    assert len(transport.writes(REVIEWS)) == 2

    transport.pulls[1] = b.pull(sha=HEAD2)
    transport.member_runs = [b.run(HEAD2)]
    assert tick(ctx, transport, 1)[0]["started"]


def test_red_in_changed_files_posts_once_and_never_retries_automatically(monkeypatch):
    ctx, transport = red(monkeypatch, job="src/changed_feature_test.py")
    assert b.land(ctx, transport)["tag"] == "red"
    assert b.land(ctx, transport)["tag"] == "red"  # released replay
    assert "Otherwise push a fix." in transport.reviews[1][0]["body"]
    for params in ({}, unlabeled(label="other"), unlabeled(head=HEAD2)):
        assert not tick(ctx, transport, 1, params)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 1
    assert not transport.writes("/actions/runs/1/rerun")

    record = ctx.store["value"]
    red_at = record["notices"][notice_key(1, b.HEAD, "red", 1)]["at"]
    delayed = refresh(record, [b.entry()], ctx.now, (1, b.HEAD, red_at - 1))
    assert not select(delayed, ctx.now)


def test_stale_verdict_posts_once_per_head_and_again_after_push(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"] = None
    transport.pulls[1]["body"] = b.review_body(accepted_commit=HEAD2)
    result, runner = tick(ctx, transport, 1)
    assert result["review_refused"] == [
        {"pr": 1, "head_sha": b.HEAD, "reason": "other-commit"}
    ]
    assert not result["started"]
    assert f"names `{HEAD2}`, but the head is `{b.HEAD}`" in transport.reviews[1][0]["body"]
    assert not asyncio.run(Queue(runner, transport.gh).tick())["started"]
    assert not tick(ctx, transport, 1)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 1

    transport.pulls[1] = b.pull(sha=HEAD2)
    transport.pulls[1]["body"] = b.review_body(accepted_commit=b.HEAD)
    transport.member_runs = [b.run(HEAD2)]
    assert not tick(ctx, transport, 1)[0]["started"]
    assert f"names `{b.HEAD}`, but the head is `{HEAD2}`" in transport.reviews[1][1]["body"]
    assert len(transport.writes(REVIEWS)) == 2


@pytest.mark.parametrize("applied", [True, False])
def test_review_replay_reconciles_lost_response_without_resending(monkeypatch, applied):
    ctx, transport = red(monkeypatch)

    def lose_response(method, path, data, params):
        if method != "POST" or path != REVIEWS:
            return None
        if applied:
            transport.reviews[1].append(
                {"id": 7, "state": "COMMENTED", "user": {"login": "mimukodik-merge-queue[bot]"}, "body": data["body"]}
            )
        raise httpx.ReadTimeout("response lost")

    transport.hook = lose_response
    assert b.land(ctx, transport)["tag"] == "red"
    assert not tick(ctx, transport, 1)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 1
    record = ctx.store["value"]["notices"][notice_key(1, b.HEAD, "red", 1)]
    assert record["state"] == ("done" if applied else "unresolved")


def test_concurrent_stale_ticks_dispatch_only_one_review(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"] = None
    transport.pulls[1]["body"] = b.review_body(accepted_commit=HEAD2)

    async def concurrently():
        await asyncio.gather(*(
            Queue(b.Context(ctx.store, task), transport.gh).tick()
            for task in ("tick-1", "tick-2")
        ))

    asyncio.run(concurrently())
    assert len(transport.writes(REVIEWS)) == 1


def test_rate_limit_retries_a_confirmed_refusal_after_backoff(monkeypatch):
    ctx, transport = red(monkeypatch)

    def rate_limit(method, path, data, params):
        if method == "POST" and path == REVIEWS:
            transport.hook = None
            return httpx.Response(429, json=b.api_error("rate limited"), headers={"Retry-After": "90"})
        return None

    transport.hook = rate_limit
    assert b.land(ctx, transport)["tag"] == "red"
    assert len(transport.writes(REVIEWS)) == 1
    assert not tick(ctx, transport, 89)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 1
    assert not tick(ctx, transport, 1)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 2 and len(transport.reviews[1]) == 1


def test_prepared_stale_notice_revalidates_before_dispatch(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"] = None
    transport.pulls[1]["body"] = b.review_body(accepted_commit=HEAD2)

    def unavailable(method, path, data, params):
        if method == "GET" and path == REVIEWS:
            return httpx.Response(503, json=b.api_error("unavailable"))
        return None

    transport.hook = unavailable
    assert not tick(ctx, transport, 1)[0]["started"]
    notice = ctx.store["value"]["notices"][notice_key(1, b.HEAD, "stale", 1)]
    assert notice["dispatches"] == 0
    transport.hook = None
    transport.pulls[1]["body"] = b.review_body()
    assert tick(ctx, transport, 1)[0]["started"]
    assert not transport.writes(REVIEWS)


def test_stopped_holder_does_not_block_an_unrelated_stale_notice(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"].update(state="stopped", task_id="dead")
    transport.pulls[2] = b.pull(2, HEAD2)
    transport.pulls[2]["body"] = b.review_body(HEAD2, accepted_commit=b.HEAD)
    transport.member_runs.append(b.run(HEAD2))
    result, runner = tick(ctx, transport, 1)
    assert result["stopped"] == "dead"
    assert not runner.starts
    assert transport.writes("/pulls/2/reviews")[0][2]["commit_id"] == HEAD2


def test_first_legacy_tick_cannot_spend_an_old_hold_removal(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"].update(holder=None, finished={"1": b.HEAD})
    assert not tick(ctx, transport, 1, unlabeled())[0]["started"]
    assert hold_toggle(ctx, transport)[0]["started"]


def test_archive_keeps_stale_deduplication_and_red_retry_history(monkeypatch):
    ctx, transport = red(monkeypatch)
    monkeypatch.setattr(engine, "NOTICE_HISTORY_LIMIT", 1)
    assert b.land(ctx, transport)["tag"] == "red"
    transport.pulls[1]["body"] = b.review_body(accepted_commit=HEAD2)
    assert not tick(ctx, transport, 1)[0]["started"]
    assert not tick(ctx, transport, 1)[0]["started"]
    assert not ctx.store["value"]["notices"]
    assert len(transport.writes(REVIEWS)) == 2

    transport.pulls[1]["body"] = b.review_body()
    assert not tick(ctx, transport, 1)[0]["started"]
    result, runner = hold_toggle(ctx, transport)
    assert result["started"]
    retry = b.Context(ctx.store, "owner-retry")
    assert asyncio.run(Queue(retry, transport.gh).run(runner.starts[0][0]))["tag"] == "red"
    assert "new head is needed" in transport.reviews[1][-1]["body"]
    assert not hold_toggle(ctx, transport)[0]["started"]
    assert len(transport.writes(REVIEWS)) == 3
