"""Native stack merges retain the tested-tree proof and the lane on uncertainty."""

import asyncio
from copy import deepcopy

import httpx
import pytest

from workflows.merge_queue.domain import PendingVerification
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.github import REPO
from workflows.tests.test_merge_queue import (
    BASE, HEAD, LAND, TREE, Crash, Context, land, pull, run, setup,
)

STACK_REFUSAL = "Merging stacked PRs via this endpoint is not supported. Use the asynchronous merge endpoint instead."

UUID = "630b9d5e-3f2a-4f7e-8b0c-2d5f9a8c1e42"


def stacked(monkeypatch, *, result="merged", conflict=False, lost=False):
    ctx, t = setup(monkeypatch)
    t.pulls[1]["stack"] = {"number": 3, "position": 1, "size": 2, "base": {"ref": "main"}}
    t.pulls[2] = pull(2, "f" * 40)
    t.pulls[2]["base"]["ref"] = "feature-1"
    t.pulls[2]["stack"] = {**t.pulls[1]["stack"], "position": 2}
    state = {"result": result, "polls": 0}

    def hook(method, path, data, params):
        if method == "PUT" and path == "/pulls/1/merge":
            return httpx.Response(405, json={"message": STACK_REFUSAL})
        if method == "PUT" and path == "/pulls/1/merge-async":
            assert data == {"sha": HEAD, "merge_method": "squash", "merge_action": "direct_merge", "bypass_rules": False}
            intent = next(i for i in ctx.store["value"]["holder"]["intents"].values() if i["kind"] == "squash")
            assert intent["async_requested"]
            if lost:
                raise httpx.ReadTimeout("response lost")
            return httpx.Response(409 if conflict else 202, json={
                "status": "pending", "details": {
                    "uuid": UUID, "expected_head_sha": HEAD, "merge_method": "squash",
                    "merge_action": "direct_merge", "bypass_rules": False,
                },
            })
        if method == "GET" and path == f"/pulls/1/merge-async/{UUID}":
            state["polls"] += 1
            if state["polls"] == 1 or state["result"] == "pending":
                return httpx.Response(200, json={"status": "pending", "details": {"uuid": UUID}})
            if state["result"] == "merged":
                t.pulls[1].update(merged=True, state="closed", merge_commit_sha=LAND)
                t.refs["main"] = LAND
                # GitHub moves the next layer's base; its stack position stays 2.
                t.pulls[2]["base"]["ref"] = "main"
                return httpx.Response(200, json={"status": "merged", "details": {"sha": LAND}})
            return httpx.Response(200, json={"status": state["result"], "details": {"message": "blocked by rules"}})
        return None

    t.hook = hook
    return ctx, t, state


@pytest.mark.parametrize("conflict", [False, True])
def test_stack_refusal_uses_async_and_verifies_tested_tree(monkeypatch, conflict):
    ctx, t, _ = stacked(monkeypatch, conflict=conflict)
    assert land(ctx, t)["success"]
    assert len(t.writes("/pulls/1/merge")) == 1
    assert len(t.writes("/pulls/1/merge-async")) == 1
    assert not t.writes("/pulls/2/merge")
    assert t.commits[LAND]["tree"]["sha"] == TREE
    assert [p["sha"] for p in t.commits[LAND]["parents"]] == [BASE]
    assert ctx.store["value"]["holder"] is None
    assert t.pulls[2]["base"]["ref"] == "main"
    calls = deepcopy(t.writes())
    assert land(ctx, t)["success"]
    assert t.writes() == calls


@pytest.mark.parametrize("field", ["parents", "tree"])
def test_async_wrong_parent_or_tree_stops(monkeypatch, field):
    ctx, t, _ = stacked(monkeypatch)
    t.commits[LAND][field] = [{"sha": "f" * 40}] if field == "parents" else {"sha": "f" * 40}
    answer = land(ctx, t)
    assert not answer["success"]
    assert "untested" in answer["reason"]
    assert t.statuses[-1]["state"] == "failure"


@pytest.mark.parametrize("result", ["pending", "enqueued"])
def test_pending_or_unexpected_async_result_holds_lane(monkeypatch, result):
    ctx, t, _ = stacked(monkeypatch, result=result)
    with pytest.raises(PendingVerification):
        land(ctx, t)
    assert ctx.store["value"]["holder"] is not None
    assert not t.writes("/git/refs/heads/merge-train/q-1-aaaaaaaaaaaa-0")
    assert len(t.writes("/pulls/1/merge-async")) == 1
    with pytest.raises(PendingVerification):
        land(ctx, t)
    assert len(t.writes("/pulls/1/merge-async")) == 1


def test_async_failed_is_known_refusal(monkeypatch):
    ctx, t, _ = stacked(monkeypatch, result="failed")
    answer = land(ctx, t)
    assert not answer["success"]
    assert "blocked by rules" in answer["reason"]
    assert ctx.store["value"]["holder"] is None


def test_lost_async_response_is_not_absence_or_a_retry(monkeypatch):
    ctx, t, _ = stacked(monkeypatch, lost=True)
    with pytest.raises(PendingVerification):
        land(ctx, t)
    with pytest.raises(PendingVerification):
        land(ctx, t)
    assert len(t.writes("/pulls/1/merge-async")) == 1
    assert ctx.store["value"]["holder"] is not None
    # A subsequent observed landing can resolve even a lost UUID.
    t.pulls[1].update(merged=True, merge_commit_sha=LAND, state="closed")
    t.refs["main"] = LAND
    assert land(ctx, t)["success"]
    assert ctx.store["value"]["holder"] is None


def test_higher_layer_enters_only_after_base_moves(monkeypatch):
    ctx, t, _ = stacked(monkeypatch)
    t.train_runs.append(run("f" * 40))
    ctx.store["value"] = None
    ctx.task_id = "tick"
    asyncio.run(Queue(ctx, t.gh).run({}))
    assert [m["pr"] for m in ctx.store["value"]["fifo"]] == [1]
    t.pulls[1].update(merged=True, state="closed")
    t.pulls[2]["base"]["ref"] = "main"
    ctx.memo.clear()
    ctx.store["value"] = None
    asyncio.run(Queue(ctx, t.gh).run({}))
    assert [m["pr"] for m in ctx.store["value"]["fifo"]] == [2]


def test_stopped_holder_cannot_release_pending_async(monkeypatch):
    ctx, t, state = stacked(monkeypatch, result="pending")
    with pytest.raises(PendingVerification):
        land(ctx, t)
    ctx.store["value"]["holder"]["state"] = "stopped"
    recovery = Context(ctx.store, task="recovery")
    with pytest.raises(Exception, match="release refused: asynchronous merge pending"):
        asyncio.run(Queue(recovery, t.gh).run({"release_stop": ctx.task_id}))
    assert ctx.store["value"]["holder"]
    state["result"] = "failed"
    recovery.memo.clear()
    assert asyncio.run(Queue(recovery, t.gh).run({"release_stop": ctx.task_id}))["released"] == ctx.task_id


def test_crash_after_async_acceptance_reconciles_without_resend(monkeypatch):
    ctx, t, _ = stacked(monkeypatch)
    crashed = False
    def wake(context):
        nonlocal crashed
        if not crashed:
            crashed = True
            raise Crash("worker interrupted after UUID saved")
    ctx.on_wake = wake
    with pytest.raises(Crash):
        land(ctx, t)
    assert ctx.store["value"]["holder"]
    assert land(ctx, t)["success"]
    assert len(t.writes("/pulls/1/merge-async")) == 1


@pytest.mark.parametrize("mode", ["404", "503", "malformed", "wrong-options", "lost-before-uuid"])
def test_uncertain_async_boundaries_never_release_or_resend(monkeypatch, mode):
    ctx, t, _ = stacked(monkeypatch)
    original = t.hook
    def hook(method, path, data, params):
        if path.endswith("/merge-async") and method == "PUT":
            if mode == "lost-before-uuid":
                raise Crash("accepted but not recorded")
            if mode == "malformed":
                return httpx.Response(202, json={"status": "pending", "details": {"uuid": "bad"}})
            if mode == "wrong-options":
                return httpx.Response(409, json={"status": "pending", "details": {
                    "uuid": UUID, "expected_head_sha": "f" * 40,
                    "merge_method": "merge", "merge_action": "default", "bypass_rules": True,
                }})
        if "/merge-async/" in path and mode in {"404", "503"}:
            return httpx.Response(int(mode), json={"message": "result unreadable"})
        if "/merge-async/" in path and mode == "wrong-options":
            return httpx.Response(200, json={"status": "pending", "details": {"uuid": UUID}})
        return original(method, path, data, params)
    t.hook = hook
    with pytest.raises(Crash if mode == "lost-before-uuid" else PendingVerification):
        land(ctx, t)
    with pytest.raises(PendingVerification):
        land(ctx, t)
    assert ctx.store["value"]["holder"]
    assert len(t.writes("/pulls/1/merge-async")) == 1


@pytest.mark.parametrize("change", ["head", "base", "stack-base"])
def test_async_rechecks_pinned_head_and_bottom_layer(monkeypatch, change):
    ctx, t, _ = stacked(monkeypatch)
    original = t.hook
    def hook(method, path, data, params):
        answer = original(method, path, data, params)
        if method == "PUT" and path == "/pulls/1/merge":
            if change == "head":
                t.pulls[1]["head"]["sha"] = "f" * 40
            elif change == "base":
                t.pulls[1]["base"]["ref"] = "other-feature"
            else:
                t.pulls[1]["stack"]["base"]["ref"] = "release"
        return answer
    t.hook = hook
    assert not land(ctx, t)["success"]
    assert not t.writes("/pulls/1/merge-async")


def test_remaining_layer_can_merge_at_original_position_two(monkeypatch):
    ctx, t, _ = stacked(monkeypatch)
    t.pulls[1]["stack"]["position"] = 2
    assert land(ctx, t)["success"]
    assert len(t.writes("/pulls/1/merge-async")) == 1
