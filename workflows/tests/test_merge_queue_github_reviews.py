"""GitHub review gate regressions through the production queue and transport."""

import asyncio
from copy import deepcopy
import json
from pathlib import Path

import httpx
import pytest

from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_batch as batch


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
    return {
        "id": 1,
        "user": {"login": reviewer},
        "state": state,
        "commit_id": b.HEAD,
        "submitted_at": "2026-11-20T22:00:00Z",
    }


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

    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert not transport.writes("/pulls/1/merge")
    assert "maintainer" in transport.statuses[-1]["description"]
    assert "CHANGES_REQUESTED" in transport.statuses[-1]["description"]
    assert ctx.store["value"]["deferred"]["1"]["head_sha"] == b.HEAD
    assert not tick(ctx, transport)[0]["started"]
    assert "1" in ctx.store["value"]["deferred"]

    transport.reviews[1].append(review("APPROVED"))
    result, run = tick(ctx, transport, "approved-tick")

    assert result["started"]
    assert run.starts[0][0]["members"] == [{"pr": 1, "head_sha": b.HEAD}]


def test_admission_uses_review_observed_by_deferred_digest(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    ctx.store["value"]["deferred"] = {
        "1": {"head_sha": b.HEAD, "digest": "earlier refusal", "at": ctx.now}
    }

    def request_changes(method, path, *_):
        reads = sum(call[1] == "/pulls/1/reviews" for call in transport.calls)
        if (method, path, reads) == ("GET", "/pulls/1/reviews", 3):
            transport.reviews[1] = [review("CHANGES_REQUESTED")]

    transport.hook = request_changes
    result, run = tick(ctx, transport)

    assert not result["started"]
    assert not run.starts
    assert result["review_refused"] == [{
        "pr": 1,
        "head_sha": b.HEAD,
        "reason": "github-review",
        "reviewer": "maintainer",
        "state": "CHANGES_REQUESTED",
    }]


def test_latest_decisions_are_independent_of_comments_and_other_reviewers():
    from workflows.merge_queue.logic import github_review_gate

    reviews = [
        review("CHANGES_REQUESTED", "alice"),
        review("COMMENTED", "alice"),
        review("APPROVED", "bob"),
        review("PENDING", "alice"),
        review("CHANGES_REQUESTED", "charlie"),
        review("DISMISSED", "charlie"),
    ]

    assert github_review_gate({}, reviews) == [["alice", "CHANGES_REQUESTED"]]


def test_tick_reads_second_page_of_reviews(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.reviews[1] = [review("COMMENTED")] * 100 + [review("CHANGES_REQUESTED")]

    result, _ = tick(ctx, transport)

    assert not result["started"]
    assert result["review_refused"][0]["state"] == "CHANGES_REQUESTED"
    assert [
        query["page"] for _, path, _, query in transport.calls if path == "/pulls/1/reviews"
    ] == ["1", "2", "1", "2"]


def test_review_during_train_ci_refuses_before_squash(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    transport.train_runs[0]["status"] = "in_progress"

    def request_changes(_):
        transport.reviews[1] = [review("CHANGES_REQUESTED")]
        transport.train_runs[0]["status"] = "completed"

    ctx.on_wake = request_changes

    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert not transport.writes("/pulls/1/merge")
    assert "CHANGES_REQUESTED" in transport.statuses[-1]["description"]


def test_review_between_precheck_and_squash_refuses(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    precheck = Queue.precheck

    async def request_review(queue, chosen, train):
        wake = await precheck(queue, chosen, train)
        transport.pulls[1]["requested_reviewers"] = [{"login": "maintainer"}]
        return wake

    monkeypatch.setattr(Queue, "precheck", request_review)

    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert not transport.writes("/pulls/1/merge")
    assert "REQUESTED" in transport.statuses[-1]["description"]


def test_follow_up_label_is_not_an_input_to_deferral(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    transport.pulls[1]["title"] = "[skip ci] title"
    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert not tick(ctx, transport)[0]["started"]

    transport.pulls[1]["labels"] = [{"name": "post-merge-review"}]

    assert not tick(ctx, transport, "follow-up-label-added")[0]["started"]


BASE = json.loads(
    Path(__file__).with_name("fixtures").joinpath("merge_queue_base_checkpoints.json").read_text()
)


def four_prs(monkeypatch):
    landing, transport, _ = batch.setup(monkeypatch, 4)
    lane = landing.store["value"]
    lane["holder"] = None
    lane["deferred"]["1"] = {
        "head_sha": transport.batch_members[1],
        "digest": "earlier refusal",
        "at": landing.now,
    }
    return landing, transport


def test_four_pr_tick_and_land_keep_base_checkpoint_names(monkeypatch):
    landing, transport = four_prs(monkeypatch)
    transport.reviews[1] = [review("APPROVED")]

    result, run = tick(landing, transport, "rollout-tick")

    assert result["started"]
    selected = run.starts[0][0]
    assert selected["members"] == BASE["selection"]
    assert list(run.memo) == list(BASE["tick_memo"])
    assert batch.land(landing, transport, selected)["success"]
    assert list(landing.memo) == BASE["land_names"]


@pytest.mark.parametrize("stop_after", ["mq:3:deferred-settings", "mq:8:clock"])
def test_legacy_tick_values_keep_base_selection(monkeypatch, stop_after):
    landing, transport = four_prs(monkeypatch)
    runtime = b.Context(landing.store, "rollout-tick")
    for name, saved in BASE["tick_memo"].items():
        runtime.memo[name] = deepcopy(saved)
        if name == stop_after:
            break
    transport.reviews[1] = [review("CHANGES_REQUESTED")]
    transport.pulls[3]["requested_reviewers"] = [{"login": "maintainer"}]

    assert asyncio.run(Queue(runtime, transport.gh).tick())["started"]
    assert runtime.starts[0][0]["members"] == BASE["selection"]
    assert runtime.memo == BASE["tick_memo"]
    assert not any(path.endswith("/reviews") for _, path, *_ in transport.calls)


def test_legacy_initial_pull_passes_until_fresh_precheck(monkeypatch):
    ctx, transport = b.setup(monkeypatch)
    # The original pull checkpoint had no gate result.
    ctx.memo["mq:3:GET:/pulls/1"] = {"value": deepcopy(transport.pulls[1])}
    transport.reviews[1] = [review("CHANGES_REQUESTED")]

    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert transport.writes("/pulls")  # Passed the initial check and built a train.
    assert not transport.writes("/pulls/1/merge")


@pytest.mark.parametrize("stacked_fallback", [False, True])
def test_last_review_check_fences_squash_dispatch(monkeypatch, stacked_fallback):
    from workflows.tests.test_merge_queue_stacks import stacked

    if stacked_fallback:
        ctx, transport, _ = stacked(monkeypatch)
    else:
        ctx, transport = b.setup(monkeypatch)
    original = transport.hook

    def request_review(method, path, data, params):
        if stacked_fallback and (method, path) == ("PUT", "/pulls/1/merge"):
            transport.reviews[1] = [review("CHANGES_REQUESTED")]
        elif (
            not stacked_fallback
            and (method, path) == ("GET", "/git/ref/heads/main")
            and sum(call[1] == "/pulls/1/reviews" for call in transport.calls) >= 3
        ):
            transport.pulls[1]["requested_reviewers"] = [{"login": "maintainer"}]
        if original:
            return original(method, path, data, params)

    transport.hook = request_review
    assert b.land(ctx, transport)["tag"] == "withdrawn"
    assert len(transport.writes("/pulls/1/merge")) == int(stacked_fallback)
    assert not transport.writes("/pulls/1/merge-async")
    state = "CHANGES_REQUESTED" if stacked_fallback else "REQUESTED"
    assert state in transport.statuses[-1]["description"]

    transport.pulls[1]["requested_reviewers"] = []
    transport.reviews[1] = [review("APPROVED")]
    assert tick(ctx, transport, "after-dispatch-objection-cleared")[0]["started"]


@pytest.mark.parametrize("stacked_fallback", [False, True])
def test_dispatch_refuses_when_pending_request_replaces_objection(monkeypatch, stacked_fallback):
    from workflows.tests.test_merge_queue_stacks import stacked

    if stacked_fallback:
        ctx, transport, _ = stacked(monkeypatch)
    else:
        ctx, transport = b.setup(monkeypatch)
    original = transport.hook
    details_until_handoff = 0
    handoffs = 0

    def hand_off_objection(method, path, data, params):
        nonlocal details_until_handoff, handoffs
        if stacked_fallback and (method, path) == ("PUT", "/pulls/1/merge"):
            transport.reviews[1] = [review("CHANGES_REQUESTED")]
            details_until_handoff = 2  # Reconciliation reads before the fallback gate.
        elif (
            not stacked_fallback
            and (method, path) == ("GET", "/git/ref/heads/main")
            and sum(call[1] == "/pulls/1/reviews" for call in transport.calls) >= 3
        ):
            transport.reviews[1] = [review("CHANGES_REQUESTED")]
            details_until_handoff = 1
        if details_until_handoff and (method, path) == ("GET", "/pulls/1"):
            details_until_handoff -= 1
            if not details_until_handoff:
                details = httpx.Response(200, json=transport.pulls[1])
                transport.pulls[1]["requested_reviewers"] = [{"login": "replacement"}]
                transport.reviews[1][0]["state"] = "DISMISSED"
                handoffs += 1
                return details
        if original:
            return original(method, path, data, params)

    transport.hook = hand_off_objection
    result = b.land(ctx, transport)

    assert handoffs == 1
    assert result["tag"] == "withdrawn"
    assert "reviews changed during the gate read" in result["reason"]
    assert len(transport.writes("/pulls/1/merge")) == int(stacked_fallback)
    assert not transport.writes("/pulls/1/merge-async")


@pytest.mark.parametrize(
    "change",
    [
        {"id": 2},
        {"state": "DISMISSED"},
        {"commit_id": "f" * 40},
        {"user": {"login": "other"}},
        {"submitted_at": "2026-11-20T22:01:00Z"},
    ],
)
def test_every_deciding_field_must_match_before_the_tick_can_admit(monkeypatch, change):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.reviews[1] = [review("APPROVED")]

    def change_review(method, path, *_):
        if (method, path) == ("GET", "/pulls/1"):
            transport.reviews[1][0].update(change)

    transport.hook = change_review
    result, run = tick(ctx, transport)

    assert not run.starts
    assert result["review_refused"] == [{
        "pr": 1,
        "head_sha": b.HEAD,
        "reason": "reviews changed during the gate read",
    }]
    assert sum(path == "/pulls/1/reviews" for _, path, *_ in transport.calls) == 2
    transport.hook = None
    assert tick(ctx, transport, "stable-tick")[0]["started"]


@pytest.mark.parametrize("existing_comments", [0, 99])
def test_review_published_during_details_read_refuses_tick(monkeypatch, existing_comments):
    ctx, transport = b.setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    transport.pulls[1]["requested_reviewers"] = [{"login": "maintainer"}]
    transport.reviews[1] = [
        dict(review("COMMENTED"), id=i + 2) for i in range(existing_comments)
    ]

    def submit_review(method, path, *_):
        if (method, path) == ("GET", "/pulls/1"):
            transport.reviews[1].append(review("CHANGES_REQUESTED"))
            transport.pulls[1]["requested_reviewers"] = []

    transport.hook = submit_review
    result, run = tick(ctx, transport)

    assert not run.starts
    assert result["review_refused"] == [{
        "pr": 1,
        "head_sha": b.HEAD,
        "reason": "reviews changed during the gate read",
    }]
    assert [
        query["page"] for _, path, _, query in transport.calls if path == "/pulls/1/reviews"
    ] == (["1", "1", "2"] if existing_comments else ["1", "1"])
