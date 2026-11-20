import asyncio
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

import pytest

from workflows.merge_queue import engine, logic
from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_fix3 as stopped

SOURCE = Path(__file__).parents[1] / "merge_queue.py"
_spec = importlib.util.spec_from_file_location("merge_queue_workflow", SOURCE)
workflow = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(workflow)


MISSING = object()


def matches(node, headers, body):
    if "any" in node:
        return any(matches(child, headers, body) for child in node["any"])
    if "all" in node:
        return all(matches(child, headers, body) for child in node["all"])
    if node["source"] == "header":
        lowered = {name.lower(): value for name, value in headers.items()}
        actual = lowered.get(node["key"].lower(), MISSING)
    else:
        actual = body
        for part in node["key"].split("."):
            if not isinstance(actual, dict) or part not in actual:
                actual = MISSING
                break
            actual = actual[part]
    if node["op"] == "exists":
        return actual is not MISSING
    if not isinstance(actual, str):
        return False
    if node["op"] == "equals":
        return actual == node["value"]
    if node["op"] == "in":
        return actual in node["values"]
    raise AssertionError(f"op {node['op']} is not used by the merge queue")


def leaves(node):
    if "any" in node or "all" in node:
        children = node.get("any") or node.get("all")
        assert children and len(node) == 1
        for child in children:
            yield from leaves(child)
    else:
        yield node


REPO = {"full_name": "mimukodik/agent-native"}


CI = ".github/workflows/ci.yml"
PLAN_PREVIEW = ".github/workflows/plan-preview.yml"
CHAT_E2E = ".github/workflows/chat-template-e2e.yml"


def finished(conclusion="success", event="pull_request", repo=REPO, path=CI, branch="feature"):
    return {
        "action": "completed",
        "repository": repo,
        "workflow_run": {
            "event": event,
            "conclusion": conclusion,
            "path": path,
            "head_branch": branch,
        },
    }


def on_main(event, path=CI):
    body = finished(event=event, path=path)
    body["workflow_run"]["head_branch"] = "main"
    return body


def unlabeled(name="hold", action="unlabeled"):
    return {"action": action, "repository": REPO, "label": {"name": name}}


ADMITTING = [
    ("workflow_run", finished()),
    ("workflow_run", finished("neutral")),
    ("workflow_run", finished("skipped")),
    ("pull_request", unlabeled()),
    ("pull_request", {"action": "edited", "repository": REPO, "changes": {"base": None}}),
    ("pull_request", {"action": "edited", "repository": REPO, "changes": {"base": {"ref": {"from": "stack"}}}}),
]

IGNORED = [
    ("workflow_run", finished(event="workflow_dispatch")),
    ("workflow_run", on_main("workflow_dispatch")),
    ("pull_request", {"action": "ready_for_review", "repository": REPO}),
    ("workflow_run", finished(path=PLAN_PREVIEW)),
    ("workflow_run", finished("skipped", path=PLAN_PREVIEW)),
    ("workflow_run", finished(path=CHAT_E2E)),
    ("workflow_run", finished(path=".github/workflows/changeset-check.yml")),
    ("workflow_run", on_main("schedule")),
    ("workflow_run", on_main("push", ".github/workflows/deploy-images.yml")),
    ("workflow_run", finished("failure")),
    ("workflow_run", finished("cancelled")),
    ("workflow_run", finished("timed_out")),
    ("workflow_run", finished(None)),
    ("workflow_run", finished(repo={"full_name": "mimukodik/porta"})),
    ("workflow_run", {**finished(), "action": "in_progress"}),
    ("check_run", {**finished(), "check_run": {"conclusion": "success"}}),
    ("pull_request", unlabeled("needs-review")),
    ("pull_request", unlabeled(action="labeled")),
    ("pull_request", {"action": "edited", "repository": REPO, "changes": {"title": {"from": "x"}}}),
    ("pull_request", {"action": "edited", "repository": REPO}),
    ("pull_request", {"action": "synchronize", "repository": REPO}),
    ("ping", {"zen": "Keep it logically awesome.", "repository": REPO}),
]


@pytest.mark.parametrize(("event", "body"), ADMITTING)
def test_entry_events_start_a_tick(event, body):
    assert matches(workflow.ENTRY_EVENTS, {"X-GitHub-Event": event}, body)


@pytest.mark.parametrize(("event", "body"), IGNORED)
def test_other_events_start_nothing(event, body):
    assert not matches(workflow.ENTRY_EVENTS, {"x-github-event": event}, body)


@pytest.mark.parametrize(
    ("event", "body", "passes"),
    [
        pytest.param("workflow_run", finished(), True, id="pr-ci-pull-request"),
        pytest.param("workflow_run", finished(branch="merge-train/q-1-abc-0"), True, id="train-ci-pull-request-limit"),
        pytest.param("pull_request", {"action": "ready_for_review", "repository": REPO}, False, id="ready-for-review"),
        pytest.param("pull_request", unlabeled(), True, id="hold-removed"),
        pytest.param("workflow_run", on_main("workflow_dispatch"), False, id="main-ci-dispatched"),
        pytest.param("workflow_run", finished(event="workflow_dispatch"), False, id="pr-ci-dispatched"),
        pytest.param("pull_request", {"action": "edited", "repository": REPO, "changes": {"base": {"ref": {"from": "stack"}}}}, True, id="base-edited"),
        pytest.param("workflow_run", finished("failure"), False, id="ci-failed"),
        pytest.param("workflow_run", finished(path=PLAN_PREVIEW), False, id="plan-preview"),
    ],
)
def test_events_seen_in_the_2026_11_09_window(event, body, passes):
    assert matches(workflow.ENTRY_EVENTS, {"x-github-event": event}, body) is passes


def test_webhook_spec_matches_what_api_rs_accepts():
    (spec,) = workflow.WEBHOOKS
    assert spec["auth"] == {"type": "github", "secret_ref": "MERGE_QUEUE_WEBHOOK_SECRET"}
    assert spec["trigger_key"] == {"type": "header", "header": "X-GitHub-Delivery"}
    assert spec["filter"] is workflow.ENTRY_EVENTS
    json.dumps(spec)
    for leaf in leaves(spec["filter"]):
        assert leaf["source"] in {"header", "body"} and leaf["key"]
        if leaf["op"] == "exists":
            assert set(leaf) == {"source", "key", "op"}
        elif leaf["op"] == "in":
            assert set(leaf) == {"source", "key", "op", "values"} and leaf["values"]
        else:
            assert leaf["op"] == "equals" and set(leaf) == {"source", "key", "op", "value"}


def test_webhook_delivery_runs_a_tick(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    delivery = {"webhook": {"slug": "merge-queue", "body": finished()}}
    assert asyncio.run(Queue(ctx, t.gh).run(delivery)) == {
        "started": True,
        "entry_workflow_missed": [],
        "review_refused": [],
    }
    assert ctx.starts[0][0]["members"][0]["pr"] == 1


def test_releasing_the_lane_starts_the_next_tick(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    assert b.land(ctx, t)["success"]
    assert ctx.store["value"]["holder"] is None
    assert ctx.ticks == ["merge-queue:after:land-1"]


def test_red_release_starts_the_next_tick(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    assert not b.land(ctx, t)["success"]
    assert ctx.ticks == ["merge-queue:after:land-1"]


def test_released_replay_asks_for_the_same_tick(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    assert b.land(ctx, t)["success"]
    replay = b.Context(ctx.store, "land-1")
    assert b.land(replay, t)["success"]
    assert replay.ticks == ctx.ticks == ["merge-queue:after:land-1"]


def test_a_failed_tick_start_does_not_undo_the_landing(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    start = ctx.start_workflow

    async def refuse_ticks(name, params, *, idempotency_key):
        if params == {}:
            raise RuntimeError("engine unavailable")
        return await start(name, params, idempotency_key=idempotency_key)

    ctx.start_workflow = refuse_ticks
    assert b.land(ctx, t)["success"]
    assert ctx.store["value"]["holder"] is None
    assert (
        "merge_queue_next_tick",
        {"level": "error", "error": "RuntimeError: engine unavailable"},
    ) in ctx.logs


def test_releasing_a_stopped_lane_starts_the_next_tick(monkeypatch):
    ctx, t = stopped.stopped_lane(monkeypatch)
    operator = b.Context(ctx.store, "operator")
    assert asyncio.run(Queue(operator, t.gh).run({"release_stop": "dead"})) == {
        "released": "dead"
    }
    assert operator.ticks == ["merge-queue:after:operator"]


def test_tick_checkpoints_only_candidates(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    t.pulls[2] = {**b.pull(2), "draft": True}
    t.pulls[3] = {**b.pull(3), "labels": [{"name": "hold", "id": 7, "color": "fff"}]}
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert ctx.memo["mq:1:/pulls"] == {
        "value": [
            {
                "number": 1,
                "state": "open",
                "merged": False,
                "draft": False,
                "base": {"ref": "main"},
                "head": {"ref": "feature-1", "sha": b.HEAD},
                "labels": [],
                "review": "accepted",
                "github_reviews": [],
            }
        ]
    }

    assert [path for _, path, *_ in t.calls if path.startswith("/pulls/")] == [
        "/pulls/1/reviews",
        "/pulls/1",
        "/pulls/1/reviews",
    ]


def test_tick_replays_a_full_pulls_checkpoint(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    held = {**b.pull(2), "labels": [{"name": "hold"}]}
    ctx.memo["mq:1:/pulls"] = {"value": [held, b.pull(1)]}
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [1]
    assert not [c for c in t.calls if c[1] == "/pulls"]


def test_withdrawn_release_does_not_restart_its_head(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.pulls[1]["title"] = "[skip ci] Implement feature"
    t.pulls[2] = b.pull(2)
    result = b.land(ctx, t)
    assert result["tag"] == "withdrawn"
    assert ctx.store["value"]["holder"] is None
    assert ctx.ticks == []


@pytest.mark.parametrize(
    ("tag", "ticks"),
    [
        ("landed", ["merge-queue:after:land-1"]),
        ("red", ["merge-queue:after:land-1"]),
        ("merged-outside", ["merge-queue:after:land-1"]),
        ("refused", []),
        ("withdrawn", []),
        ("stop", []),
    ],
)
def test_released_replay_chains_only_a_retired_head(monkeypatch, tag, ticks):
    ctx, t = b.setup(monkeypatch)
    record = ctx.store["value"]
    record["holder"] = None
    record["terminal"] = {"task_id": "land-1", "tag": tag, "text": tag, "target_url": None}
    asyncio.run(Queue(ctx, t.gh).complete([{"pr": 1, "head_sha": b.HEAD}], None, None))
    assert ctx.ticks == ticks


def train_finished(t, number):
    body = finished()
    body["workflow_run"]["head_branch"] = t.pulls[number]["head"]["ref"]
    return body


def test_a_late_train_completion_does_not_restart_a_refused_head(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.pulls[2] = b.pull(2)
    t.merge_mode = 405
    train = t.next_pr
    assert b.land(ctx, t)["tag"] == "refused"
    assert ctx.store["value"]["holder"] is None and ctx.ticks == []
    body = train_finished(t, train)
    assert body["workflow_run"]["head_branch"].startswith("merge-train/")
    assert matches(workflow.ENTRY_EVENTS, {"x-github-event": "workflow_run"}, body)
    tick = b.Context(ctx.store, "webhook-1")
    result = asyncio.run(Queue(tick, t.gh).run({"webhook": {"body": body}}))
    assert result == {"reason": "merge train event"}
    assert tick.starts == [] and t.next_pr == train + 1
    assert ctx.store["value"]["holder"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"action": "ready_for_review", "repository": REPO, "pull_request": {"head": {"ref": "merge-train/q-1-abc-0"}}},
        {"action": "completed", "repository": REPO, "workflow_run": {"head_branch": "merge-train/q-1-abc-0", "conclusion": "success"}},
    ],
)
def test_train_branch_events_start_no_admission(monkeypatch, body):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    assert asyncio.run(Queue(ctx, t.gh).run({"webhook": {"body": body}})) == {"reason": "merge train event"}
    assert ctx.starts == [] and t.calls == []


@pytest.mark.parametrize(
    "body",
    [
        finished(),
        {"action": "completed", "repository": REPO, "workflow_run": {"head_branch": None}},
        {"action": "unlabeled", "repository": REPO},
    ],
)
def test_member_events_still_tick(monkeypatch, body):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    assert asyncio.run(Queue(ctx, t.gh).run({"webhook": {"body": body}})) == {
        "started": True,
        "entry_workflow_missed": [],
        "review_refused": [],
    }


def test_entry_events_are_built_from_entry_workflows():
    assert workflow.entry_events(logic.ENTRY_WORKFLOWS) == workflow.ENTRY_EVENTS
    other = workflow.entry_events((".github/workflows/other.yml",))
    assert other != workflow.ENTRY_EVENTS
    headers = {"x-github-event": "workflow_run"}
    assert matches(other, headers, finished(path=".github/workflows/other.yml"))
    assert not matches(other, headers, finished())


def test_the_entry_workflow_path_is_declared_once():
    root = Path(__file__).parents[1]
    sources = [root / "merge_queue.py", *sorted((root / "merge_queue").glob("*.py"))]
    hits = {
        source.name: source.read_text().count(path)
        for source in sources
        for path in logic.ENTRY_WORKFLOWS
        if path in source.read_text()
    }
    assert hits == {"logic.py": 1}


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def head_runs(ctx, last_path, waited):
    full = b.run(updated_at=iso(ctx.now - 3600))
    side = b.run(
        id=2,
        workflow_id=2,
        name="Chat template E2E",
        display_title="Chat template E2E",
        path=last_path,
        conclusion="skipped",
        updated_at=iso(ctx.now - waited),
    )
    return [full, side]


def admit(monkeypatch, last_path, waited):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    t.member_runs = head_runs(ctx, last_path, waited)
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert result["started"]
    return ctx, result


def test_a_head_greened_by_a_side_workflow_records_a_miss(monkeypatch):
    ctx, result = admit(monkeypatch, CHAT_E2E, 600)
    miss = {"pr": 1, "head_sha": b.HEAD, "path": CHAT_E2E, "run_event": "pull_request", "waited_s": 600}
    assert result["entry_workflow_missed"] == [miss]
    assert ("merge_queue_entry_workflow_missed", miss) in ctx.logs


def test_a_teardown_seconds_before_the_land_is_not_a_miss(monkeypatch):
    ctx, result = admit(monkeypatch, CHAT_E2E, 10)
    assert result["entry_workflow_missed"] == []
    assert not [
        log for log in ctx.logs if log[0] == "merge_queue_entry_workflow_missed"
    ]


def test_a_head_greened_by_ci_is_not_a_miss(monkeypatch):
    ctx, result = admit(monkeypatch, CI, 600)
    assert result["entry_workflow_missed"] == []


def test_the_miss_replays_on_the_tick_clock(monkeypatch):
    ctx, result = admit(monkeypatch, CHAT_E2E, 600)
    ctx.now += 3600
    replay = b.Context(ctx.store, ctx.task_id)
    replay.memo = ctx.memo
    replay.now = ctx.now
    again = asyncio.run(Queue(replay, b.Transport().gh).tick())
    assert again["entry_workflow_missed"] == result["entry_workflow_missed"]


def test_a_tick_that_starts_nothing_reports_no_misses(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    t.pulls[1]["labels"] = [{"name": "hold"}]
    assert asyncio.run(Queue(ctx, t.gh).tick()) == {
        "started": False,
        "entry_workflow_missed": [],
        "review_refused": [],
    }


def test_a_dispatched_green_head_records_a_miss_on_a_later_tick(monkeypatch):
    body = finished(event="workflow_dispatch")
    assert not matches(workflow.ENTRY_EVENTS, {"x-github-event": "workflow_run"}, body)
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    full = b.run(updated_at=iso(ctx.now - 3600))
    fresh = b.run(
        id=2,
        display_title="Fresh full plan",
        event="workflow_dispatch",
        updated_at=iso(ctx.now - 1500),
    )
    t.member_runs = [full, fresh]
    result = asyncio.run(Queue(ctx, t.gh).tick())
    miss = {"pr": 1, "head_sha": b.HEAD, "path": CI, "run_event": "workflow_dispatch", "waited_s": 1500}
    assert result == {"started": True, "entry_workflow_missed": [miss], "review_refused": []}
    assert ("merge_queue_entry_workflow_missed", miss) in ctx.logs
    assert ctx.memo["mq:2:runs"]["value"][-1]["event"] == "workflow_dispatch"
    assert [(method, path) for method, path, *_ in t.calls] == [
        ("GET", "/pulls"),
        ("GET", "/pulls/1/reviews"),
        ("GET", "/pulls/1"),
        ("GET", "/pulls/1/reviews"),
        ("GET", "/actions/runs"),
    ]
    replay = b.Context(ctx.store, ctx.task_id)
    replay.memo = ctx.memo
    replay.now = ctx.now + 3600
    assert asyncio.run(Queue(replay, b.Transport().gh).tick()) == result


@pytest.mark.parametrize("waited", [10, 120])
def test_a_dispatched_ci_completion_within_grace_is_not_a_miss(waited):
    run = b.run(event="workflow_dispatch", updated_at=iso(10000 - waited))
    assert logic.entry_missed({"pr": 1, "head_sha": b.HEAD}, [run], 10000) is None


@pytest.mark.parametrize("missing", [("path",), ("event",), ("path", "event")])
def test_an_old_checkpoint_with_unknown_entry_fields_counts_conservatively(monkeypatch, missing):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    run = b.run(event="workflow_dispatch", updated_at=iso(ctx.now - 600))
    for field in missing:
        del run[field]
    t.member_runs = [run]
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert result == {"started": True, "entry_workflow_missed": [{
        "pr": 1, "head_sha": b.HEAD, "path": run.get("path"),
        "run_event": run.get("event"), "waited_s": 600,
    }], "review_refused": []}


def test_every_train_member_is_checked_for_a_miss(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.batch(2)
    ctx.store["value"] = None
    second = t.batch_members[2]
    t.member_runs.append(
        b.run(
            second,
            id=2,
            workflow_id=2,
            name="Chat template E2E",
            display_title="Chat template E2E",
            path=CHAT_E2E,
            conclusion="skipped",
            updated_at=iso(ctx.now - 600),
        )
    )
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1, 2]
    assert result["entry_workflow_missed"] == [
        {"pr": 2, "head_sha": second, "path": CHAT_E2E, "run_event": "pull_request", "waited_s": 600}
    ]


def test_the_land_starts_before_the_miss_is_measured(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None

    def broken(member, runs, now):
        raise RuntimeError("measurement fault")

    monkeypatch.setattr(engine, "entry_missed", broken)
    with pytest.raises(RuntimeError, match="measurement fault"):
        asyncio.run(Queue(ctx, t.gh).tick())
    assert [m["pr"] for m in ctx.starts[0][0]["members"]] == [1]
