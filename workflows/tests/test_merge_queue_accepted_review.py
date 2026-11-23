"""The queue only lands evidence accepted for the current member head."""

import asyncio
import json

import pytest

from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import accepted_review, eligible, normalized
from workflows.tests import test_merge_queue as b
from workflows.tests import test_merge_queue_batch as batch


def block(value):
    return "```json\n" + json.dumps(value) + "\n```"

@pytest.mark.parametrize(
    "body, expected",
    [
        (None, "no-block"),
        ("", "no-block"),
        ("Details", "no-block"),
        ('```python\n{"verdict": "ACCEPT"}\n```', "no-block"),
        ("```json\n{broken}\n```", "malformed"),
        ("```json\n{}", "malformed"),
        (block([]), "malformed"),
        (block(None), "malformed"),
        (block("ACCEPT"), "malformed"),
        (block(42), "malformed"),
        (block({}), "not-accepted"),
        (b.review_body(verdict=None), "not-accepted"),
        (b.review_body(verdict="REJECT"), "not-accepted"),
        (b.review_body(verdict="PENDING"), "not-accepted"),
        (b.review_body(verdict="accept"), "not-accepted"),
        (block({"verdict": "ACCEPT"}), "other-commit"),
        (b.review_body(accepted_commit=None), "other-commit"),
        (b.review_body(accepted_commit=b.HEAD[:12]), "other-commit"),
        (b.review_body(accepted_commit="f" * 40), "other-commit"),
        (b.review_body(), "accepted"),
        (b.review_body().replace("\n", "\r\n"), "accepted"),
        # The first machine block decides; later evidence must not repair it.
        (block([]) + "\n" + b.review_body(), "malformed"),
        (b.review_body(verdict="REJECT") + b.review_body(), "not-accepted"),
    ],
)
def test_rule_and_eligibility(body, expected):
    pull = {**b.pull(), "body": body}
    assert accepted_review(pull) == expected
    assert eligible(pull, [b.run()]) is (expected == "accepted")

@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_json_constants_fail_closed(constant):
    body = b.review_body().replace(
        '"verdict": "ACCEPT"', f'"verdict": "ACCEPT", "invalid": {constant}'
    )
    assert accepted_review({**b.pull(), "body": body}) == "malformed"
    assert not eligible({**b.pull(), "body": body}, [b.run()])

@pytest.mark.parametrize("indent", [" ", "  ", "   "])
@pytest.mark.parametrize(
    "first, expected",
    [
        (b.review_body(verdict="REJECT"), "not-accepted"),
        ("```json\n{broken}\n```", "malformed"),
        (b.review_body(), "accepted"),
    ],
)
def test_first_indented_json_fence_decides(indent, first, expected):
    first = "\n".join(indent + line for line in first.splitlines())
    body = first + "\n" + b.review_body()
    assert accepted_review({**b.pull(), "body": body}) == expected


@pytest.mark.parametrize(
    "opening, closing",
    [("```markdown", "```"), ("````markdown", "````"), ("~~~markdown", "~~~")],
)
@pytest.mark.parametrize("real_review", [False, True])
def test_json_example_inside_another_fence_is_not_a_review(opening, closing, real_review):
    example = block({"verdict": "ACCEPT", "accepted_commit": b.HEAD})
    body = opening + "\n" + example + "\n"
    # The example's bare triple fence already closes a triple-fenced sample.
    if opening != "```markdown":
        body += closing + "\n"
    if real_review:
        body += b.review_body(verdict="REJECT")
    pull = {**b.pull(), "body": body}
    assert accepted_review(pull) == ("not-accepted" if real_review else "no-block")
    assert not eligible(pull, [b.run()])


def test_unclosed_outer_fence_does_not_expose_literal_review():
    body = "````markdown\n" + b.review_body()
    assert accepted_review({**b.pull(), "body": body}) == "no-block"


def test_missing_body_and_non_full_head_fail_closed():
    pull = b.pull()
    del pull["body"]
    assert accepted_review(pull) == "no-block"
    pull = b.pull(sha=b.HEAD[:12])
    assert accepted_review(pull) == "other-commit"

@pytest.mark.parametrize(
    "body, reason",
    [
        (None, "no-block"),
        ("```json\nnot-json\n```", "malformed"),
        (b.review_body(verdict="REJECT"), "not-accepted"),
        (b.review_body(accepted_commit="f" * 40), "other-commit"),
    ],
)
def test_tick_refuses_green_unreviewed_pr_and_checkpoints_no_body(monkeypatch, body, reason):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    t.pulls[1]["body"] = body
    assert asyncio.run(Queue(ctx, t.gh).tick()) == {
        "started": False,
        "entry_workflow_missed": [],
        "review_refused": [{"pr": 1, "head_sha": b.HEAD, "reason": reason}],
    }
    assert not ctx.starts
    assert [call[1] for call in t.writes()] == (
        ["/pulls/1/reviews"] if reason == "other-commit" else []
    )
    assert not normalized(ctx.store["value"])["fifo"]
    projected = ctx.memo["mq:1:/pulls"]["value"][0]
    assert projected["review"] == reason
    assert "body" not in projected


def test_tick_admits_only_accepted_head_and_reports_only_green_candidates(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.batch(4)
    ctx.store["value"] = None
    t.pulls[2]["body"] = None
    t.pulls[3].update(body=None, labels=[{"name": "hold"}])
    t.pulls[4]["body"] = None
    t.member_runs[-1].update(status="in_progress", conclusion=None)
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert result["started"]
    assert result["review_refused"] == [
        {"pr": 2, "head_sha": t.batch_members[2], "reason": "no-block"}
    ]
    assert ctx.starts[0][0]["members"] == [{"pr": 1, "head_sha": t.batch_members[1]}]
    assert all("body" not in p for p in ctx.memo["mq:1:/pulls"]["value"])
    assert not t.writes()


def test_tick_old_projection_without_review_fails_closed(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    ctx.store["value"] = None
    pull = b.pull()
    del pull["body"]
    ctx.memo["mq:1:/pulls"] = {"value": [pull]}
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert not result["started"]
    assert result["review_refused"][0]["reason"] == "no-block"

@pytest.mark.parametrize("change", ["verdict", "commit", "body"])
def test_precheck_drops_changed_review_before_any_squash(monkeypatch, change):
    ctx, t, params = batch.setup(monkeypatch)
    changed = False

    def edit(method, path, data, query):
        nonlocal changed
        # The member was accepted at the initial check; its train is now built.
        if not changed and path == "/actions/runs" and query.get("head_sha") not in t.batch_members.values():
            changed = True
            sha = t.batch_members[2]
            t.pulls[2]["body"] = (
                b.review_body(sha, verdict="REJECT") if change == "verdict" else
                b.review_body(sha, accepted_commit="f" * 40) if change == "commit" else None
            )
        if method == "PUT":
            assert t.next_pr == 102, "squash happened before rebuilding without rejected member"

    t.hook = edit
    batch.land(ctx, t, params)
    assert changed
    assert t.pulls[1]["merged"] and t.pulls[3]["merged"]
    assert not t.pulls[2]["merged"]
    assert not t.writes("/pulls/2/merge")
    assert len(t.writes("/pulls")) == 2
    outcomes = ctx.store["value"]["terminal"]["members"]
    assert next(m for m in outcomes if m["pr"] == 2)["tag"] == "withdrawn"


def test_body_only_fix_clears_deferral_even_when_squash_omits_body(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    t.settings["squash_merge_commit_message"] = "BLANK"

    def edit(method, path, data, query):
        if path == "/actions/runs" and query.get("head_sha") == b.TIP:
            t.pulls[1]["body"] = b.review_body(verdict="REJECT")

    t.hook = edit
    assert b.land(ctx, t)["tag"] == "withdrawn"
    assert not t.writes("/pulls/1/merge")
    assert "1" in ctx.store["value"]["deferred"]
    t.hook = None
    rejected = b.Context(ctx.store, "rejected-tick")
    assert not asyncio.run(Queue(rejected, t.gh).tick())["started"]
    t.pulls[1]["body"] = b.review_body()
    fixed = b.Context(ctx.store, "fixed-tick")
    assert asyncio.run(Queue(fixed, t.gh).tick())["started"]
