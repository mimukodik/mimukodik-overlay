"""Round-two reviewer witnesses: observation order and tick payload."""

import asyncio
import json

import pytest

from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_batch as v2


@pytest.mark.parametrize("change", ["ci_red", "ci_cancelled", "train_head"])
def test_train_revoked_during_live_all_member_check(monkeypatch, change):
    ctx, t, params = v2.setup(monkeypatch, 3)
    reads = 0

    def revoke(method, path, data, query):
        nonlocal reads
        if method == "GET" and path == "/pulls/3":
            reads += 1
            # Initial check, build, outer precheck, live first-squash precheck.
            if reads == 4:
                if change == "train_head":
                    t.pulls[100]["head"]["sha"] = "f" * 40
                else:
                    t.train_runs[-1]["conclusion"] = (
                        "failure" if change == "ci_red" else "cancelled"
                    )

    t.hook = revoke
    result = v2.land(ctx, t, params)
    applied = [n for n in range(1, 4) if t.pulls[n]["merged"]]
    squashes = [c for c in t.calls if c[0] == "PUT" and c[1].endswith("/merge")]
    print(
        "revoked",
        change,
        "reads",
        reads,
        "landed",
        applied,
        "squashes",
        len(squashes),
        "result",
        result,
    )
    assert reads >= 4
    assert not squashes, "live first squash used train evidence older than member reads"
    assert not applied
    assert result["tag"] == ("bisect" if change == "ci_red" else "refused")


def test_tick_run_checkpoint_projection_and_memo_size(monkeypatch):
    ctx, t, params = v2.setup(monkeypatch, 4)
    for n in range(1, 5):
        t.pulls[n]["title"] = "[skip ci] feature"
    v2.land(ctx, t, params)
    tick = b.Context(ctx.store, "deferred-cost")
    before = len(t.calls)
    assert not asyncio.run(Queue(tick, t.gh).tick())["started"]
    gets = t.calls[before:]
    checkpoints = [(k, v) for k, v in tick.memo.items() if k.startswith("mq:tick-runs:")]
    print("GETs", len(gets), "settings", sum(c[1] == "" for c in gets))
    print("memo total", len(json.dumps(tick.memo)))
    print("run checkpoint total", sum(len(json.dumps({k: v})) for k, v in checkpoints))
    assert len(gets) == 10 and sum(c[1] == "" for c in gets) == 1
    assert len(checkpoints) == 4
    for _, result in checkpoints:
        for run in result["value"]:
            assert set(run) == {
                "id",
                "workflow_id",
                "name",
                "display_title",
                "path",
                "event",
                "status",
                "conclusion",
                "created_at",
                "updated_at",
            }


@pytest.mark.parametrize(
    "runs",
    [
        [],
        [b.run()],
        [b.run(conclusion="cancelled")],
        [
            b.run(conclusion="failure"),
            b.run(workflow_id=2, status="in_progress", conclusion=None),
        ],
        [b.run(display_title="CI · light plan")],
        [
            b.run(display_title="CI · light plan"),
            b.run(id=2, created_at="z", display_title="different full"),
        ],
        [b.run(), b.run(id=2, created_at="z", conclusion="skipped")],
        [b.run(conclusion="failure"), b.run(id=2, created_at="z")],
        [b.run(), b.run(id=2, workflow_id=2, conclusion="skipped")],
        [b.run(), b.run(id=2, display_title="new · light plan", created_at="z")],
        [b.run(), b.run(id=2, conclusion="failure")],
    ],
)
def test_tick_projection_preserves_latest_runs_and_admission(runs):
    from workflows.merge_queue.logic import (
        admission_run,
        gate_coverage,
        green_completed,
        latest_runs,
        verdict,
    )

    projected = [admission_run(run) for run in runs]
    assert [r["id"] for r in latest_runs(projected)] == [
        r["id"] for r in latest_runs(runs)
    ]
    assert verdict(projected) == verdict(runs)
    assert gate_coverage(projected) == gate_coverage(runs)
    if runs:
        assert green_completed(projected) == green_completed(runs)


def test_land_run_records_keep_rerun_and_diagnostic_fields(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    build_scope = ("merge-train/q-1-build-0", ((1, b.HEAD),))
    runs = asyncio.run(Queue(ctx, t.gh).runs(1, b.HEAD, build_scope))
    assert runs == t.member_runs
    assert runs[0]["run_attempt"] == 1
    assert runs[0]["html_url"]
    assert runs[0]["head_sha"] == b.HEAD
