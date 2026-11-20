"""Published REST examples guard against confusing REST and git commits."""

import httpx
import pytest

from workflows.merge_queue.github import ROOT, GitHubError
from workflows.tests import test_merge_queue as b


@pytest.mark.parametrize(
    "interrupted", [False, True], ids=["merge-response", "reconciled-git-commit"]
)
def test_train_tree_uses_documented_commit_shape(monkeypatch, interrupted):
    ctx, t = b.setup(monkeypatch)
    request = t.gh.request
    armed = interrupted

    def crash_after_merge(method, path, **kwargs):
        nonlocal armed
        answer = request(method, path, **kwargs)
        if armed and (method, path) == ("POST", ROOT + "/merges"):
            armed = False
            raise b.Crash("merge applied before checkpoint")
        return answer

    monkeypatch.setattr(t.gh, "request", crash_after_merge)
    if interrupted:
        with pytest.raises(b.Crash):
            b.land(ctx, t)
    assert b.land(ctx, t)["success"]
    assert ctx.store["value"]["terminal"]["tag"] == "landed"
    merge = next(v["value"] for k, v in ctx.memo.items() if k.startswith("mq:POST:/merges:"))
    assert merge["sha"] == b.TIP
    assert merge["commit"]["tree"]["sha"] == b.TREE
    assert "tree" not in merge
    assert len(t.writes("/merges")) == 1
    assert t.pulls[100]["body"].find("prefix tree " + b.TREE) >= 0
    assert t.statuses[-1]["state"] == "success"


def test_fake_distinguishes_rest_git_and_merge_result():
    t = b.Transport()
    rest = t.gh.request(
        "POST", ROOT + "/merges", json={"base": "train", "head": b.HEAD}
    )
    assert "tree" not in rest and rest["commit"]["tree"]["sha"] == b.TREE
    assert t.gh.request("GET", ROOT + "/commits/" + b.TIP) == rest
    git = t.gh.request("GET", ROOT + "/git/commits/" + b.TIP)
    assert "commit" not in git and git["tree"]["sha"] == b.TREE
    assert git["parents"] == rest["parents"]
    merged = t.gh.request(
        "PUT", ROOT + "/pulls/1/merge", json={"sha": b.HEAD, "merge_method": "squash"}
    )
    assert set(merged) == {"sha", "merged", "message"}


@pytest.mark.parametrize("status", [204, 404, 409])
def test_documented_train_merge_empty_and_error_responses(monkeypatch, status):
    ctx, t = b.setup(monkeypatch)
    # These statuses have no published body schema/example on this endpoint.
    documented = b.RESPONSES["endpoints"]["POST /merges"]["responses"][str(status)]
    assert "example" not in documented and "schema" not in documented
    t.hook = lambda m, p, d, q: (
        httpx.Response(status) if (m, p) == ("POST", "/merges") else None
    )
    result = b.land(ctx, t)
    assert not result["success"]
    if status == 204:
        assert result["reason"] == "train merge produced no commit"
    assert not t.writes("/pulls/1/merge")
    assert t.statuses[-1]["state"] == "failure"
    assert list(t.refs) == ["main"]
    assert ctx.store["value"]["holder"] is None


def test_fake_ref_status_and_actions_envelopes():
    t = b.Transport()
    ref = t.gh.request(
        "POST", ROOT + "/git/refs", json={"ref": "refs/heads/train", "sha": b.BASE}
    )
    assert set(ref) == set(b.recorded("POST", "/git/refs", 201))
    assert ref["object"]["sha"] == b.BASE
    assert t.gh.request("DELETE", ROOT + "/git/refs/heads/train") is None
    with pytest.raises(GitHubError) as error:
        t.gh.request("GET", ROOT + "/git/ref/heads/train")
    assert error.value.status == 404 and "Not Found" in str(error.value)
    runs = t.gh.request("GET", ROOT + "/actions/runs", params={"head_sha": b.HEAD})
    assert runs["total_count"] == len(runs["workflow_runs"]) == 1
    status = t.gh.request(
        "POST",
        ROOT + "/statuses/" + b.HEAD,
        json={
            "state": "pending",
            "context": "merge-queue",
            "description": "waiting",
            "target_url": None,
        },
    )
    assert set(status) == set(b.recorded("POST", "/statuses/{sha}", 201))
    assert t.gh.request("GET", ROOT + "/commits/" + b.HEAD + "/statuses") == [status]


def test_every_fake_success_response_keeps_published_example_fields():
    t = b.Transport()
    initial_status = t.gh.request(
        "POST", ROOT + "/statuses/" + b.HEAD, json={"state": "pending"}
    )
    assert initial_status["target_url"] is None
    assert initial_status["description"] is None
    assert initial_status["context"] == "default"
    cases = [
        ("GET", "/", "", 200, {}),
        ("GET", "/pulls", "/pulls", 200, {"params": {"state": "open"}}),
        ("GET", "/pulls/{pull_number}", "/pulls/1", 200, {}),
        (
            "POST",
            "/pulls",
            "/pulls",
            201,
            {
                "json": {
                    "head": "train",
                    "draft": True,
                    "title": "Train",
                    "body": "Train",
                }
            },
        ),
        (
            "PATCH",
            "/pulls/{pull_number}",
            "/pulls/100",
            200,
            {"json": {"state": "closed"}},
        ),
        ("GET", "/pulls/{pull_number}/commits", "/pulls/1/commits", 200, {}),
        (
            "PUT",
            "/pulls/{pull_number}/merge",
            "/pulls/1/merge",
            200,
            {"json": {"sha": b.HEAD, "merge_method": "squash"}},
        ),
        (
            "GET",
            "/actions/runs",
            "/actions/runs",
            200,
            {"params": {"head_sha": b.HEAD}},
        ),
        ("GET", "/actions/runs/{run_id}", "/actions/runs/1", 200, {}),
        ("POST", "/actions/runs/{run_id}/rerun", "/actions/runs/1/rerun", 201, {}),
        ("GET", "/git/ref/{ref}", "/git/ref/heads/main", 200, {}),
        (
            "POST",
            "/git/refs",
            "/git/refs",
            201,
            {"json": {"ref": "refs/heads/train", "sha": b.BASE}},
        ),
        ("DELETE", "/git/refs/{ref}", "/git/refs/heads/train", 204, {}),
        ("GET", "/git/commits/{commit_sha}", "/git/commits/" + b.TIP, 200, {}),
        (
            "POST",
            "/merges",
            "/merges",
            201,
            {"json": {"base": "train", "head": b.HEAD}},
        ),
        ("GET", "/commits/{ref}", "/commits/" + b.TIP, 200, {}),
        ("GET", "/commits/{ref}/statuses", "/commits/" + b.HEAD + "/statuses", 200, {}),
        (
            "POST",
            "/statuses/{sha}",
            "/statuses/" + b.HEAD,
            201,
            {"json": {"state": "success"}},
        ),
    ]
    assert {f"{method} {doc}" for method, doc, *_ in cases} == set(
        b.RESPONSES["endpoints"]
    )

    def fields(expected, actual, path):
        if isinstance(expected, dict):
            assert isinstance(actual, dict), path
            assert expected.keys() <= actual.keys(), (
                path,
                expected.keys() - actual.keys(),
            )
            for key in expected:
                fields(expected[key], actual[key], path + "." + key)
        elif isinstance(expected, list):
            assert isinstance(actual, list), path
            if expected:
                for index, item in enumerate(actual):
                    fields(expected[min(index, len(expected) - 1)], item, path + "[]")

    for method, doc, path, status, kwargs in cases:
        actual = t.gh.request(method, ROOT + path, **kwargs)
        if status == 204:
            assert actual is None
        else:
            fields(b.recorded(method, doc, status), actual, f"{method} {doc}")
