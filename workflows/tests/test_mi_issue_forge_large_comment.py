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
    file_comment,
    _short_name,
)
from workflows.mi_issue_forge.tracker import TrackerIssue


ISSUE = TrackerIssue("id", "ENG-1", "title", "", "", "team", "ENG", "started", "In Progress")
ASSET = "https://uploads.linear.app/workspace/file"
UPLOAD = "https://storage.example/upload"
LIMIT = COMMENT_LIMIT - COMMENT_SAFETY_MARGIN


def make_tracker(handler, nodes=None):
    posted = False

    def dispatch(request):
        nonlocal posted
        if request.method == "POST":
            query = json.loads(request.content)["query"]
            if "ForgeComments" in query and (not posted or nodes is not None):
                return httpx.Response(200, json={"data": {
                    "viewer": {"id": "me"}, "issue": {"comments": {
                        "nodes": nodes or [], "pageInfo": {}
                    }}
                }})
            if "mutation ForgeComment(" in query:
                posted = True
        return handler(request)

    client = httpx.Client(transport=httpx.MockTransport(dispatch), base_url="https://api.linear.app/graphql", headers={"Authorization": "Bearer test"})
    return LinearTracker(LinearHttpClient("Bearer test", http_client=client))


@pytest.mark.parametrize(
    "body,uploads",
    [
        ("hello", False),
        ("a" * LIMIT, False),
        ("a" * (LIMIT + 1), True),
        ("a" * 99_999, True),
        ("a" * 100_000, True),
        ("😀" * (LIMIT // 2), False),
        ("😀" * (LIMIT // 2) + "a", True),
    ],
)
def test_comment_size_and_readback(body, uploads):
    body = "T\n" + (body[1:] if body.startswith("😀") else body[2:])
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
        assert posted == [file_comment("T", 1, ASSET)]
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
        make_tracker(handler).comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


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
            assert request.headers["content-type"] == "text/plain"
            assert request.headers["cache-control"] == "public, max-age=31536000"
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
    assert posted == [file_comment(uploaded[0].split("\n", 1)[0], 1, ASSET)]


def test_only_own_notice_is_downloaded_once():
    requests = []
    notice = file_comment("📝 **Plan**", 1, ASSET)
    wrong_host = file_comment("📝 **Plan**", 1, "https://evil.example/file")
    lookalike_host = file_comment("📝 **Plan**", 1, "https://uploads.linear.app.evil.example/file")

    def handler(request):
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(200, text="full text")
        nodes = [
            {"id": "old", "body": "**Forge comment**\n\nThe text is too large and is attached as a file: [Open file](" + ASSET + ")\n\n`mi-issue-forge-file:attached`", "user": {"id": "me"}},
            {"id": "person", "body": notice, "user": {"id": "person"}},
            {"id": "app", "body": notice, "user": {"id": "app", "app": True}},
            {"id": "bot", "body": notice, "botActor": {"name": "bot"}},
            {"id": "own", "body": notice + "\n", "user": {"id": "me"}},
            {"id": "before", "body": "quoted:\n" + notice, "user": {"id": "me"}},
            {"id": "after", "body": notice + "\nquoted", "user": {"id": "me"}},
            {"id": "wrong-host", "body": wrong_host, "user": {"id": "me"}},
            {"id": "lookalike", "body": lookalike_host, "user": {"id": "me"}},
            {
                "id": "no-url",
                "body": "`mi-issue-forge-file:attached`",
                "user": {"id": "me"},
            },
        ]
        return httpx.Response(
            200,
            json={"data": {"viewer": {"id": "me"},
                           "issue": {"comments": {"nodes": nodes, "pageInfo": {}}}}},
        )

    tracker = LinearTracker(LinearHttpClient("Bearer test", http_client=httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://api.linear.app/graphql"
    )))
    for _ in range(2):
        comments = tracker.list_comments(ISSUE)
        assert [comment.body for comment in comments] == [
            "**Forge comment**\n\nThe text is too large and is attached as a file: [Open file](" + ASSET + ")\n\n`mi-issue-forge-file:attached`",
            notice, notice, notice, "full text", "quoted:\n" + notice,
            notice + "\nquoted", wrong_host, lookalike_host,
            "`mi-issue-forge-file:attached`"
        ]
    assert sum(request.method == "GET" for request in requests) == 1


def test_non_utf8_download_raises():
    tracker = make_tracker(lambda request: httpx.Response(200, content=b"\xff"))
    with pytest.raises(LinearTrackerError):
        tracker._client.download(ASSET)


@pytest.mark.parametrize("body", ["\ud800", "x" * (LIMIT - 1) + "\ud800",
                                  "x" * LIMIT + "\ud800"])
def test_lone_surrogate_body_raises(body):
    with pytest.raises(LinearTrackerError):
        make_tracker(lambda request: httpx.Response(500)).comment(ISSUE, body)


@pytest.mark.parametrize("entry", [
    {"key": "x"}, {"value": "y"}, None, "invalid",
    {"key": None, "value": "y"}, {"key": "x", "value": None},
])
def test_invalid_upload_header_raises(entry):
    def handler(request):
        upload = {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": [entry]}
        return httpx.Response(200, json={"data": {"fileUpload": {
            "success": True, "uploadFile": upload
        }}})

    with pytest.raises(LinearTrackerError):
        make_tracker(handler).comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


@pytest.mark.parametrize("headers", [5, True, {}])
def test_invalid_upload_headers_container_raises(headers):
    def handler(request):
        upload = {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": headers}
        return httpx.Response(200, json={"data": {"fileUpload": {
            "success": True, "uploadFile": upload
        }}})

    with pytest.raises(
        LinearTrackerError, match="^Linear fileUpload returned invalid headers$"
    ):
        make_tracker(handler).comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


def test_upload_url_with_lone_surrogate_raises():
    def handler(request):
        upload = {"uploadUrl": "https://x/\ud800", "assetUrl": ASSET}
        return httpx.Response(200, content=json.dumps({"data": {"fileUpload": {
            "success": True, "uploadFile": upload
        }}}).encode())

    with pytest.raises(LinearTrackerError, match="^Linear file upload failed$"):
        make_tracker(handler).comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


def test_returned_headers_override_defaults_case_insensitively():
    def handler(request):
        if request.method == "PUT":
            assert request.headers["content-type"] == "application/custom"
            assert request.headers["cache-control"] == "private"
            return httpx.Response(200)
        data = json.loads(request.content)
        if "ForgeFileUpload" in data["query"]:
            upload = {"uploadUrl": UPLOAD, "assetUrl": ASSET, "headers": [
                {"key": "content-type", "value": "application/custom"},
                {"key": "CACHE-CONTROL", "value": "private"},
            ]}
            return httpx.Response(200, json={"data": {"fileUpload": {
                "success": True, "uploadFile": upload
            }}})
        return httpx.Response(200, json={"data": {"commentCreate": {
            "success": True, "comment": {}
        }}})

    make_tracker(handler).comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


@pytest.mark.parametrize("payload", [
    None, "invalid", {"success": True, "uploadFile": "invalid"},
    {"success": True, "uploadFile": {"uploadUrl": 1, "assetUrl": ASSET}},
    {"success": True, "uploadFile": {"uploadUrl": UPLOAD, "assetUrl": 1}},
    {"success": True, "uploadFile": {"uploadUrl": "", "assetUrl": ASSET}},
    {"success": True, "uploadFile": {"uploadUrl": UPLOAD, "assetUrl": ""}},
])
def test_invalid_upload_shapes_raise(payload):
    tracker = make_tracker(
        lambda request: httpx.Response(200, json={"data": {"fileUpload": payload}})
    )
    with pytest.raises(LinearTrackerError):
        tracker.comment(ISSUE, "Title\n" + "x" * (LIMIT + 1))


def test_invalid_upload_request_raises(monkeypatch):
    tracker = make_tracker(lambda request: httpx.Response(200))

    def invalid_request(*args, **kwargs):
        raise httpx.InvalidURL("invalid URL")

    monkeypatch.setattr(tracker._client._http, "build_request", invalid_request)
    with pytest.raises(LinearTrackerError):
        tracker._client.upload(UPLOAD, b"text", {})


@pytest.mark.parametrize("title, expected", [
    ("📝 **Térv: Ár / X!**", "terv-ar-x"),
    ("A" * 39 + " - longer", "a" * 39),
    ("📝 **!!!**", "comment"),
])
def test_short_name(title, expected):
    assert _short_name(title) == expected


def test_number_filename_and_retry():
    notice = file_comment("📝 **Plan**", 1, ASSET)
    nodes = [
        {"user": {"id": "me"}, "body": notice + "  \n"},
        {"user": {"id": "me"}, "body": file_comment("Other", 2, ASSET)},
        {"user": {"id": "person"}, "body": notice},
        {"user": {"id": "app", "app": True}, "body": notice},
        {"user": {"id": "me"}, "body": "quoted\n" + notice},
        {"user": {"id": "me"}, "body": "ordinary"},
    ]
    filenames = []
    notices = []

    def handler(request):
        if request.method == "PUT":
            return httpx.Response(200)
        data = json.loads(request.content)
        if "ForgeFileUpload" in data["query"]:
            filenames.append(data["variables"]["filename"])
            return httpx.Response(200, json={"data": {"fileUpload": {
                "success": True, "uploadFile": {"uploadUrl": UPLOAD, "assetUrl": ASSET}
            }}})
        notices.append(data["variables"]["input"]["body"])
        return httpx.Response(200, json={"data": {"commentCreate": {
            "success": len(notices) > 1, "comment": {}
        }}})

    tracker = make_tracker(handler, nodes)
    tracker.now_fn = lambda: 1793541900
    issue = TrackerIssue("id", "ABC-1", "title", "", "", "team", "ABC", "started", "In Progress")
    body = "📝 **Plan**\n" + "x" * LIMIT
    with pytest.raises(LinearTrackerError, match="commentCreate"):
        tracker.comment(issue, body)
    assert tracker.comment(issue, body).body == body
    assert filenames == ["ABC-1-file-3-plan-20261101T1405Z.txt"] * 2
    assert notices == [file_comment("📝 **Plan**", 3, ASSET)] * 2
