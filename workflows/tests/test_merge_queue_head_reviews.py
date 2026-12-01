import asyncio

import httpx
import pytest

from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as fixtures
from workflows.tests import test_merge_queue_batch as batch
from workflows.tests import test_merge_queue_stacks as stacks


PR = 1227
HEAD = "579baf19326742a162c6f431b18706cd91bae93e"
REVIEWER = {"id": 324232060, "login": "pixi-mimukodik"}
REFUSAL = "CHANGES_REQUESTED on this head by pixi-mimukodik"


def review(state="CHANGES_REQUESTED", sha=HEAD, user=REVIEWER):
    return {"state": state, "commit_id": sha, "user": user}


def tick(ctx, transport):
    return asyncio.run(Queue(ctx, transport.gh).tick())


def test_1227_refusal_then_approval_on_the_same_head(monkeypatch):
    _, transport = fixtures.setup(monkeypatch)
    transport.batch(1)
    transport.pulls = {PR: fixtures.pull(PR, HEAD)}
    transport.member_runs = [fixtures.run(HEAD)]
    # GitHub's review history for agent-native #1227 in API order.
    transport.reviews[PR] = [
        {"id": 6132689109, **review("COMMENTED")},
        {"id": 6132691336, **review("COMMENTED")},
        {"id": 6132694681, **review()},
    ]
    refusal_run = fixtures.Context({"value": None}, "refusal-tick")
    refused = tick(refusal_run, transport)
    print(refusal_run.task_id, refused)
    assert not refused["started"]
    assert not refusal_run.starts
    assert refused["review_refused"] == [{"pr": PR, "head_sha": HEAD, "reason": REFUSAL}]

    transport.reviews[PR].append(review("APPROVED"))
    approval_run = fixtures.Context(refusal_run.store, "approval-tick")
    admitted = tick(approval_run, transport)
    assert admitted["started"]
    assert not admitted["review_refused"]
    members = approval_run.starts[0][0]["members"]
    print(approval_run.task_id, admitted, "members", members)
    assert members == [{"pr": PR, "head_sha": HEAD}]
    assert not transport.writes()


@pytest.mark.parametrize(
    "reviews,blocked",
    [
        ([review(sha=fixtures.BASE)], False),
        ([review("DISMISSED")], False),
        ([review(), review("COMMENTED"), review("PENDING")], True),
        ([review(), review("APPROVED", sha=fixtures.BASE)], True),
        ([review(), review("APPROVED", user={"id": 9, "login": "other"})], True),
        ([review("APPROVED"), review()], True),
        ([review(), review("APPROVED", user={**REVIEWER, "login": "renamed"})], False),
        ([review("COMMENTED")] * 100 + [review()], True),
    ],
)
def test_tick_uses_the_current_head_and_same_reviewer(monkeypatch, reviews, blocked):
    _, transport = fixtures.setup(monkeypatch)
    transport.batch(1)
    transport.pulls = {PR: fixtures.pull(PR, HEAD)}
    transport.member_runs = [fixtures.run(HEAD)]
    transport.reviews[PR] = reviews
    ctx = fixtures.Context({"value": None}, "review-tick")
    result = tick(ctx, transport)
    assert result["started"] == (not blocked)
    assert bool(result["review_refused"]) is blocked


def test_tick_refuses_unreadable_reviews_and_admits_the_next_pr(monkeypatch):
    _, transport, _ = batch.setup(monkeypatch, 2)

    def unavailable(method, path, data, params):
        if path == "/pulls/1/reviews":
            return httpx.Response(503, json={"message": "unavailable"})

    transport.hook = unavailable
    ctx = fixtures.Context({"value": None}, "review-tick")
    assert tick(ctx, transport)["review_refused"] == [
        {
            "pr": 1,
            "head_sha": transport.batch_members[1],
            "reason": "GitHub review check unavailable (HTTP 503)",
        }
    ]
    assert [member["pr"] for member in ctx.starts[0][0]["members"]] == [2]


@pytest.mark.parametrize("interrupt", [False, True])
def test_review_during_train_ci_drops_member_and_approval_readmits_it(monkeypatch, interrupt):
    land_run, transport, params = batch.setup(monkeypatch, 2)
    head = transport.batch_members[2]
    planted = False

    def request_changes(method, path, data, query):
        nonlocal planted
        if not planted and path == "/actions/runs" and query.get("event") == "pull_request":
            planted = True
            transport.reviews[2] = [review(sha=head)]
        if method == "PUT":
            assert transport.next_pr == 102, "squash before the train rebuilt"

    transport.hook = request_changes
    if interrupt:
        land_run.crash = lambda name: name.endswith(":precheck")
        with pytest.raises(fixtures.Crash):
            batch.land(land_run, transport, params)
        land_run.crash = None
        transport.reviews[2].append(review("APPROVED", sha=head))
    batch.land(land_run, transport, params)
    assert transport.pulls[1]["merged"]
    assert not transport.pulls[2]["merged"]
    assert not transport.writes("/pulls/2/merge")
    assert transport.statuses_by_sha[head][-1]["description"] == REFUSAL
    assert "2" not in land_run.store["value"]["deferred"]

    if not interrupt:
        transport.reviews[2].append(review("APPROVED", sha=head))
    approval_run = fixtures.Context(land_run.store, "approval-tick")
    assert tick(approval_run, transport)["started"]
    assert approval_run.starts[0][0]["members"] == [{"pr": 2, "head_sha": head}]


def test_review_after_precheck_stops_synchronous_dispatch(monkeypatch):
    ctx, transport = fixtures.setup(monkeypatch)

    def request_changes(method, path, data, query):
        if path == "/git/ref/heads/main" and transport.writes("/pulls"):
            transport.reviews[1] = [review(sha=fixtures.HEAD)]

    transport.hook = request_changes
    assert fixtures.land(ctx, transport)["reason"] == REFUSAL
    assert not transport.writes("/pulls/1/merge")


def test_train_drops_multiple_blocked_members_and_lands_clear_member(monkeypatch):
    ctx, transport, params = batch.setup(monkeypatch, 4)

    def request_changes(method, path, data, query):
        if path == "/actions/runs" and query.get("event") == "pull_request":
            for pr in (1, 2, 3):
                transport.reviews[pr] = [review(sha=transport.batch_members[pr])]

    transport.hook = request_changes
    batch.land(ctx, transport, params)
    assert transport.pulls[4]["merged"], ctx.store["value"]["terminal"]
    assert len(transport.writes("/pulls")) == 2
    assert ctx.store["value"]["deferred"] == {}
    for pr in (1, 2, 3):
        assert not transport.writes(f"/pulls/{pr}/merge")
        status = transport.statuses_by_sha[transport.batch_members[pr]][-1]
        assert status["description"] == REFUSAL


def test_review_after_stack_endpoint_refusal_stops_asynchronous_dispatch(monkeypatch):
    ctx, transport, _ = stacks.stacked(monkeypatch)
    stack_hook = transport.hook

    def request_changes(method, path, data, query):
        if method == "PUT" and path == "/pulls/1/merge":
            transport.reviews[1] = [review(sha=fixtures.HEAD)]
        return stack_hook(method, path, data, query)

    transport.hook = request_changes
    assert fixtures.land(ctx, transport)["reason"] == REFUSAL
    assert not transport.writes("/pulls/1/merge-async")
    assert "1" not in ctx.store["value"]["deferred"]
