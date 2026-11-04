import asyncio
import json

import httpx
import pytest

from workflows.mi_issue_forge.linear_tracker import (
    COMMENT_LIMIT,
    COMMENT_SAFETY_MARGIN,
    LinearHttpClient,
    LinearTracker,
    LinearTrackerError,
)
from workflows.mi_issue_forge.tracker import TrackerIssue


ISSUE = TrackerIssue("id", "ENG-1", "title", "", "", "team", "ENG", "started", "In Progress")
ASSET = "https://uploads.linear.app/workspace/file"
UPLOAD = "https://storage.example/upload"
LIMIT = COMMENT_LIMIT - COMMENT_SAFETY_MARGIN


def make_tracker(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.linear.app/graphql", headers={"Authorization": "Bearer test"})
    return LinearTracker(LinearHttpClient("Bearer test", http_client=client))


@pytest.mark.parametrize("body,uploads", [("hello", False), ("a" * LIMIT, False), ("a" * (LIMIT + 1), True), ("😀" * (LIMIT // 2), False), ("😀" * (LIMIT // 2) + "a", True)])
def test_comment_size_and_readback(body, uploads):
    calls = []
    posted = []

    def handler(request):
        calls.append(request)
        if request.method == "PUT":
            assert request.content == body.encode("utf-8")
            assert request.headers["x-upload"] == "yes"
            assert "authorization" not in request.headers
            return httpx.Response(200)
        if request.method == "GET":
            assert request.headers["authorization"] == "Bearer test"
            return httpx.Response(200, content=body.encode("utf-8"))
        data = json.loads(request.content)
        if "ForgeFileUpload" in data["query"]:
            assert data["variables"]["size"] == len(body.encode("utf-8"))
            return httpx.Response(200, json={"data": {"fileUpload": {"success": True, "uploadFile": {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": [{"key": "x-upload", "value": "yes"}]}}}})
        if "ForgeComment" in data["query"] and "ForgeComments" not in data["query"]:
            posted.append(data["variables"]["input"]["body"])
            return httpx.Response(200, json={"data": {"commentCreate": {"success": True, "comment": {"id": "c", "body": posted[-1], "createdAt": "now"}}}})
        return httpx.Response(200, json={"data": {"viewer": {"id": "me"}, "issue": {"comments": {"nodes": [{"id": "c", "body": posted[-1], "user": {"id": "me"}}], "pageInfo": {}}}}})

    tracker = make_tracker(handler)
    assert tracker.comment(ISSUE, body).body == body
    if uploads:
        assert posted == [f"**Forge comment**\n\nThe text is too large and is attached as a file: [Open file]({ASSET})\n\n`mi-issue-forge-file:attached`"]
    else:
        assert posted == [body]
    assert tracker.list_comments(ISSUE)[0].body == body
    assert (sum(request.method == "PUT" for request in calls) == 1) == uploads


@pytest.mark.parametrize("failure", ["graphql", "http", "unsuccessful", "missing_upload", "missing_url", "missing_asset", "invalid_asset", "long_asset", "put"])
def test_upload_failure_never_posts(failure):
    def handler(request):
        if request.method == "PUT":
            return httpx.Response(403)
        data = json.loads(request.content)
        assert "ForgeFileUpload" in data["query"]
        if failure == "graphql":
            return httpx.Response(200, json={"errors": [{"message": "failed"}]})
        if failure == "http":
            return httpx.Response(500)
        upload = {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": []}
        if failure == "missing_url":
            del upload["uploadUrl"]
        if failure == "missing_asset":
            del upload["assetUrl"]
        if failure == "invalid_asset":
            upload["assetUrl"] = "https://example.com/file"
        if failure == "long_asset":
            upload["assetUrl"] = ASSET + "a" * LIMIT
        payload = {"success": failure != "unsuccessful", "uploadFile": upload if failure != "missing_upload" else None}
        return httpx.Response(200, json={"data": {"fileUpload": payload}})

    with pytest.raises(LinearTrackerError):
        make_tracker(handler).comment(ISSUE, "x" * (LIMIT + 1))


def test_download_failure_raises():
    tracker = make_tracker(lambda request: httpx.Response(403))
    with pytest.raises(LinearTrackerError):
        tracker._client.download(ASSET)


def test_upload_keeps_returned_authorization():
    def handler(request):
        assert request.headers["authorization"] == "signed"
        return httpx.Response(200)

    tracker = make_tracker(handler)
    tracker._client.upload(UPLOAD, b"text", {"Authorization": "signed"})


def test_large_error_help_request_uses_file():
    from test_mi_issue_forge_engine import happy_world, make_engine
    from workflows.mi_issue_forge import messages as M

    error = "e" * 208_488
    uploaded = []
    posted = []

    def handler(request):
        if request.method == "PUT":
            uploaded.append(request.content.decode("utf-8"))
            return httpx.Response(200)
        data = json.loads(request.content)
        if "ForgeFileUpload" in data["query"]:
            return httpx.Response(200, json={"data": {"fileUpload": {"success": True, "uploadFile": {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": []}}}})
        posted.append(data["variables"]["input"]["body"])
        return httpx.Response(200, json={"data": {"commentCreate": {"success": True, "comment": {}}}})

    tracker = make_tracker(handler)
    runner = make_engine(happy_world())

    async def note(title, details):
        tracker.comment(ISSUE, M.needs_human(title, details, "run:human-1"))

    runner.needs_human = note
    asyncio.run(runner._on_failure("plan", error))
    assert error in uploaded[0]
    assert posted == [f"**Forge comment**\n\nThe text is too large and is attached as a file: [Open file]({ASSET})\n\n`mi-issue-forge-file:attached`"]
