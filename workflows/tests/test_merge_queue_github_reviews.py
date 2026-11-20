"""GitHub review gate regressions through the production queue and transport."""

import asyncio
import json
from pathlib import Path

import pytest

from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b


LIVE = json.loads(
    Path(__file__).with_name("fixtures").joinpath("merge_queue_github_reviews.json").read_text()
)


def tick(ctx, transport, task_id="tick"):
    run = b.Context(ctx.store, task_id)
    return asyncio.run(Queue(run, transport.gh).tick()), run


@pytest.mark.parametrize("number", [947, 945])
def test_live_changes_requested_blocks_green_accepted_head(monkeypatch, number):
    ctx, transport = b.setup(monkeypatch)
    transport.batch(0)
    sample = LIVE[str(number)]
    head = sample["head"]
    transport.pulls = {number: b.pull(number, head)}
    transport.pulls[number]["labels"] = [{"name": "post-merge-review"}]
    transport.member_runs = [b.run(head)]
    transport.reviews[number] = sample["reviews"]
    last_review = sample["reviews"][-1]
    assert (last_review["commit_id"] == head) is (number == 947)
    ctx.store["value"]["holder"] = None

    result, run = tick(ctx, transport)

    assert not result["started"]
    assert result["review_refused"] == [{
        "pr": number,
        "head_sha": head,
        "reason": "github-review",
        "reviewer": "pixi-mimukodik",
        "state": "CHANGES_REQUESTED",
    }]
    assert not run.starts
    assert all(method == "GET" for method, *_ in transport.calls)


@pytest.mark.parametrize(
    ("field", "requested", "reviewer"),
    [
        ("requested_reviewers", {"login": "maintainer"}, "maintainer"),
        ("requested_teams", {"slug": "maintainers"}, "mimukodik/maintainers"),
    ],
)
def test_pending_request_blocks_until_removed(monkeypatch, field, requested, reviewer):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.pulls[1][field] = [requested]

    result, _ = tick(ctx, transport)
    assert not result["started"]
    assert result["review_refused"] == [{
        "pr": 1,
        "head_sha": b.HEAD,
        "reason": "github-review",
        "reviewer": reviewer,
        "state": "REQUESTED",
    }]
    assert all(method == "GET" for method, *_ in transport.calls)

    transport.pulls[1][field] = []
    assert tick(ctx, transport, "request-cleared")[0]["started"]


def review(state, reviewer="maintainer"):
    return {"user": {"login": reviewer}, "state": state, "commit_id": b.HEAD}


@pytest.mark.parametrize("cleared_by", ["APPROVED", "DISMISSED"])
def test_cleared_review_admits(monkeypatch, cleared_by):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.reviews[1] = [
        review("CHANGES_REQUESTED"),
        review(cleared_by),
        review("COMMENTED"),
    ]

    result, run = tick(ctx, transport)

    assert result["started"]
    assert not result["review_refused"]
    assert run.starts[0][0]["members"] == [{"pr": 1, "head_sha": b.HEAD}]


def test_review_change_readmits_deferred_head_without_pr_edit(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    transport.reviews[1] = [review("CHANGES_REQUESTED")]

    assert b.land(ctx, transport)["tag"] == "refused"
    assert not transport.writes("/pulls/1/merge")
    assert "maintainer" in transport.statuses[-1]["description"]
    assert "CHANGES_REQUESTED" in transport.statuses[-1]["description"]
    assert ctx.store["value"]["deferred"]["1"]["head_sha"] == b.HEAD
    assert not tick(ctx, transport)[0]["started"]

    transport.reviews[1].append(review("APPROVED"))
    result, run = tick(ctx, transport, "approved-tick")

    assert result["started"]
    assert run.starts[0][0]["members"] == [{"pr": 1, "head_sha": b.HEAD}]


def test_latest_decisions_are_independent_of_comments_and_other_reviewers():
    from workflows.merge_queue.logic import latest_review_states

    reviews = [
        review("CHANGES_REQUESTED", "alice"),
        review("COMMENTED", "alice"),
        review("APPROVED", "bob"),
        review("PENDING", "alice"),
        review("CHANGES_REQUESTED", "charlie"),
        review("DISMISSED", "charlie"),
    ]

    assert latest_review_states(reviews) == {
        "alice": "CHANGES_REQUESTED",
        "bob": "APPROVED",
        "charlie": "DISMISSED",
    }


def test_tick_reads_second_page_of_reviews(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.reviews[1] = [review("COMMENTED")] * 100 + [review("CHANGES_REQUESTED")]

    result, _ = tick(ctx, transport)

    assert not result["started"]
    assert result["review_refused"][0]["state"] == "CHANGES_REQUESTED"
    assert [
        query["page"] for _, path, _, query in transport.calls if path == "/pulls/1/reviews"
    ] == ["1", "2"]


@pytest.mark.parametrize("replay", [False, True])
def test_review_change_after_train_starts_blocks_squash(monkeypatch, replay):
    ctx, transport = b.setup(monkeypatch)
    transport.reviews[1] = [review("APPROVED")]
    transport.train_runs[0]["status"] = "in_progress"

    def review_during_ci(_):
        transport.reviews[1].append(review("CHANGES_REQUESTED"))
        transport.train_runs[0]["status"] = "completed"

    ctx.on_wake = review_during_ci
    if replay:
        ctx.crash = lambda name: name.endswith(":precheck")
        with pytest.raises(b.Crash):
            b.land(ctx, transport)
        rejecting_inputs = ctx.store["value"]["holder"]["inputs"]["1"]
        ctx.crash = None

    result = b.land(ctx, transport)

    assert result["tag"] == "refused"
    assert not transport.writes("/pulls/1/merge")
    assert "maintainer CHANGES_REQUESTED" in transport.statuses[-1]["description"]
    if replay:
        assert ctx.store["value"]["deferred"]["1"] == rejecting_inputs

    transport.reviews[1].append(review("APPROVED"))
    assert tick(ctx, transport, "after-train-approval")[0]["started"]


def test_post_merge_review_label_does_not_change_deferral(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    transport.pulls[1]["title"] = "[skip ci] Implement feature"
    assert b.land(ctx, transport)["tag"] == "withdrawn"

    transport.pulls[1]["labels"] = [{"name": "post-merge-review"}]

    assert not tick(ctx, transport)[0]["started"]


def test_rollout_replay_rebuilds_for_member_that_clears_review_gate(monkeypatch):
    from workflows.tests import test_merge_queue_batch as batch

    ctx, transport, params = batch.setup(monkeypatch, 2)
    ctx.crash = lambda name: name.endswith(":precheck")
    with monkeypatch.context() as legacy:
        legacy.setattr(Queue, "reviewed_pull", lambda self, pr: self.gh.pull(pr))
        with pytest.raises(b.Crash):
            batch.land(ctx, transport, params)

    # The released workflow kept the raw initial pulls and had no initial-check step.
    ctx.memo = {key: value for key, value in ctx.memo.items() if not key.endswith(":initial-check")}
    assert {key.split(":")[-1] for key in ctx.memo if ":GET:/pulls/" in key} >= {
        "/pulls/1", "/pulls/2",
    }
    assert len(transport.writes("/merges")) == 2
    ctx.crash = None
    transport.reviews[1] = [review("CHANGES_REQUESTED")]

    batch.land(ctx, transport, params)

    outcomes = ctx.store["value"]["terminal"]["members"]
    assert [(m["pr"], m["tag"]) for m in outcomes] == [(1, "refused"), (2, "landed")]
    assert not transport.writes("/pulls/1/merge")
    assert len(transport.writes("/pulls/2/merge")) == 1
    merges = transport.writes("/merges")
    assert [c[2]["head"] for c in merges] == [
        transport.batch_members[n] for n in (1, 2, 2)
    ]
    assert merges[-1][2]["base"] != merges[0][2]["base"]
    assert set(ctx.store["value"]["deferred"]) == {"1"}
