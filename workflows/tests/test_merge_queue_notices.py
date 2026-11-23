"""Exercise the live tick and release transitions over fake GitHub and slot IO."""

import asyncio
from uuid import UUID

import httpx
import pytest

from workflows.merge_queue.engine import Queue
from workflows.merge_queue.notices import BOT
from workflows.tests import test_merge_queue as b

HEAD2 = "f" * 40
REVIEWS = "/pulls/1/reviews"


def unlabeled():
    return {"webhook": {
        "headers": {"x-github-event": "pull_request"},
        "body": {
            "action": "unlabeled", "label": {"name": "hold"},
            "repository": {"full_name": b.REPO},
            "pull_request": {"number": 1, "head": {"sha": b.HEAD}},
        },
    }}


def tick_context(ctx):
    ctx.now += 1
    task = UUID(int=(int(ctx.now * 1000) << 80) | (7 << 76) | (2 << 62))
    return b.Context(ctx.store, str(task))


def tick(ctx, github):
    return asyncio.run(Queue(tick_context(ctx), github.gh).tick())


def red(monkeypatch, job="Plan browser"):
    ctx, github = b.setup(monkeypatch)
    github.train_runs[0].update(conclusion="failure", run_attempt=2)
    github.jobs[1] = [
        {"id": 10, "name": "Older failure", "status": "completed", "conclusion": "failure", "run_attempt": 1},
        {"id": 11, "name": job, "status": "completed", "conclusion": "failure", "run_attempt": 2},
    ]
    assert b.land(ctx, github)["tag"] == "red"
    return ctx, github


def toggle_and_run(ctx, github, conclusion):
    github.pulls[1]["labels"] = [{"name": "hold"}]
    assert not tick(ctx, github)["started"]
    github.pulls[1]["labels"] = []
    runner = tick_context(ctx)
    assert asyncio.run(Queue(runner, github.gh).run(unlabeled()))["started"]
    github.train_runs = [b.run(b.TIP, id=2, conclusion=conclusion)]
    retry = b.Context(ctx.store, "owner-retry")
    return asyncio.run(Queue(retry, github.gh).run(runner.starts[0][0]))


def test_red_then_hold_toggle_then_green_lands_with_one_notice(monkeypatch):
    ctx, github = red(monkeypatch)
    assert not tick(ctx, github)["started"]
    body = github.reviews[1][0]["body"]
    assert "/actions/runs/1/attempts/2" in body
    assert "Plan browser</code> (job 11)" in body and "Older failure" not in body
    assert "include both job IDs and the failing lines inline" in body
    assert "Then add and remove `hold`" in body
    assert "Merge queue (mimukodik-overlay), automated." in body
    assert toggle_and_run(ctx, github, "success")["tag"] == "landed"
    assert len(github.writes(REVIEWS)) == 1
    assert "Retry train task: owner-retry" in github.writes("/merges")[-1][2]["commit_message"]


def test_red_twice_needs_new_head_and_has_no_third_selection(monkeypatch):
    ctx, github = red(monkeypatch)
    assert toggle_and_run(ctx, github, "failure")["tag"] == "red"
    runner = tick_context(ctx)
    assert not asyncio.run(Queue(runner, github.gh).run(unlabeled()))["started"]
    assert "This head was red twice. A new head is needed." in github.reviews[1][1]["body"]
    assert len(github.writes(REVIEWS)) == 2
    github.pulls[1], github.member_runs = b.pull(sha=HEAD2), [b.run(HEAD2)]
    assert tick(ctx, github)["started"]


def test_red_in_changed_files_posts_once_and_never_retries_automatically(monkeypatch):
    ctx, github = red(monkeypatch, job="src/changed_feature_test.py")
    assert b.land(ctx, github)["tag"] == "red"
    assert not tick(ctx, github)["started"] and not tick(ctx, github)["started"]
    assert "Otherwise push a fix." in github.reviews[1][0]["body"]
    assert len(github.writes(REVIEWS)) == 1
    assert not github.writes("/actions/runs/1/rerun")


def stale(monkeypatch):
    ctx, github = b.setup(monkeypatch)
    ctx.store["value"] = None
    github.pulls[1]["body"] = b.review_body(accepted_commit=HEAD2)
    return ctx, github


def test_stale_verdict_posts_once_per_head_and_again_after_push(monkeypatch):
    ctx, github = stale(monkeypatch)
    assert not tick(ctx, github)["started"] and not tick(ctx, github)["started"]
    assert f"names `{HEAD2}`, but the head is `{b.HEAD}`" in github.reviews[1][0]["body"]
    assert len(github.writes(REVIEWS)) == 1
    github.pulls[1], github.member_runs = b.pull(sha=HEAD2), [b.run(HEAD2)]
    github.pulls[1]["body"] = b.review_body(accepted_commit=b.HEAD)
    assert not tick(ctx, github)["started"]
    assert f"names `{b.HEAD}`, but the head is `{HEAD2}`" in github.reviews[1][1]["body"]
    assert len(github.writes(REVIEWS)) == 2


def test_notice_post_failure_is_reconciled_on_the_next_tick(monkeypatch):
    ctx, github = stale(monkeypatch)
    github.hook = lambda method, path, *_: (
        httpx.Response(503, json=b.api_error("unavailable")) if (method, path) == ("POST", REVIEWS) else None
    )
    tick(ctx, github)
    assert not github.reviews[1] and ctx.store["value"]["errors"][0].startswith("notice: ")
    github.hook = None
    tick(ctx, github)
    tick(ctx, github)
    assert len(github.reviews[1]) == 1 and not ctx.store["value"]["errors"]


def test_replayed_tick_after_new_push_posts_no_warning_for_old_head(monkeypatch):
    ctx, github = stale(monkeypatch)
    runner = tick_context(ctx)
    runner.crash = lambda step: step.endswith(":tick")
    with pytest.raises(b.Crash):
        asyncio.run(Queue(runner, github.gh).tick())
    github.pulls[1] = b.pull(sha=HEAD2)
    asyncio.run(Queue(runner, github.gh).tick())
    assert not github.writes(REVIEWS)


@pytest.mark.parametrize("legacy", [False, True])
def test_hold_removal_older_than_red_or_legacy_upgrade_spends_nothing(monkeypatch, legacy):
    ctx, github = red(monkeypatch)
    if legacy:
        ctx.store["value"]["finished"]["1"] = b.HEAD
    runner = tick_context(ctx)
    ctx.now += 1
    if not legacy:
        ctx.store["value"]["finished"]["1"]["red_at"] = ctx.now
    assert not asyncio.run(Queue(runner, github.gh).run(unlabeled()))["started"]
    assert ctx.store["value"]["finished"]["1"]["retry"] is False
    fresh = tick_context(ctx)
    assert asyncio.run(Queue(fresh, github.gh).run(unlabeled()))["started"]


def test_retry_survives_a_slot_cas_conflict(monkeypatch):
    ctx, github = red(monkeypatch)
    runner = tick_context(ctx)

    def conflict(c):
        assert c.store["value"]["finished"]["1"]["retry"] is False
        c.store["value"]["errors"] = ["concurrent diagnostic"]

    runner.cas_conflict = conflict
    assert asyncio.run(Queue(runner, github.gh).run(unlabeled()))["started"]
    assert ctx.store["value"]["finished"]["1"]["retry"] is True


def test_matching_marker_from_another_author_does_not_count(monkeypatch):
    ctx, github = stale(monkeypatch)
    marker = f"<!-- mimukodik-merge-queue-notice v1 pr=1 head={b.HEAD} kind=stale attempt=1 -->"
    github.reviews[1] = [{"user": {"login": "human"}, "state": "COMMENTED", "body": marker}]
    tick(ctx, github)
    assert github.reviews[1][-1]["user"]["login"] == BOT


def test_review_reads_only_cover_finished_current_heads(monkeypatch):
    ctx, github = stale(monkeypatch)
    github.pulls.update({2: b.pull(2), 3: b.pull(3, HEAD2)})
    ctx.store["value"] = {"fifo": [], "holder": None, "finished": {"3": b.HEAD}, "errors": []}
    tick(ctx, github)
    assert [path for method, path, *_ in github.calls if method == "GET" and path.endswith("/reviews")] == [REVIEWS]
