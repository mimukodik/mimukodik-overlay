from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path

import httpx
import pytest

from workflows.merge_queue import engine
from workflows.merge_queue.engine import Queue, KEY, BELL
from workflows.merge_queue.github import GitHub, ROOT, REPO
from workflows.merge_queue.logic import (
    branch,
    eligible,
    green_completed,
    image_wake,
    latest_runs,
    refresh,
    skip_markers,
    uncovered_gates,
    verdict,
)

RESPONSES = json.loads(
    Path(__file__)
    .with_name("fixtures")
    .joinpath("merge_queue_github_responses.json")
    .read_text()
)


def recorded(method, path, status=200):
    response = RESPONSES["endpoints"][f"{method} {path}"]["responses"][str(status)]
    return deepcopy(RESPONSES["examples"][response["example"]])


def api_error(message):
    return {"message": message, "documentation_url": "https://docs.github.com/rest"}


HEAD = "a" * 40
BASE = "b" * 40
TIP = "c" * 40
LAND = "d" * 40
TREE = "e" * 40


def run(sha=HEAD, **changes):
    return {
        **recorded("GET", "/actions/runs/{run_id}"),
        "id": 1,
        "html_url": "https://github.com/mimukodik/agent-native/actions/runs/1",
        "workflow_id": 1,
        "name": "CI",
        "display_title": "CI full",
        "path": ".github/workflows/ci.yml",
        "head_sha": sha,
        "event": "pull_request",
        "status": "completed",
        "conclusion": "success",
        "created_at": "2026-11-06T01:00:00Z",
        "updated_at": "2026-11-06T01:10:00Z",
        "run_attempt": 1,
        **changes,
    }


def review_body(sha=HEAD, **changes):
    machine = dict(head=sha, accepted_commit=sha, verdict="ACCEPT")
    machine.update(changes)
    return (
        "Details\n\n<details>\n<summary>Evidence and context for agents</summary>\n\n"
        + "```json\n" + json.dumps(machine, indent=2) + "\n```\n</details>\n"
    )


def pull(number=1, sha=HEAD):
    value = recorded("GET", "/pulls/{pull_number}")
    return {
        **value,
        "number": number,
        "html_url": f"https://github.com/mimukodik/agent-native/pull/{number}",
        "state": "open",
        "draft": False,
        "merged": False,
        "merge_commit_sha": None,
        "head": {**value["head"], "sha": sha, "ref": f"feature-{number}"},
        "base": {**value["base"], "ref": "main"},
        "labels": [],
        "title": "Implement feature",
        "body": review_body(sha),
    }


def entry(number=1, sha=HEAD, green="2026-11-06T01:10:00Z"):
    return {"pr": number, "head_sha": sha, "green_at": green}


class Crash(BaseException):
    pass


class Context:
    def __init__(self, store=None, task="land-1"):
        self.task_id = task
        self.store = store if store is not None else {"value": None}
        self.memo = {}
        self.logs = []
        self.starts = []
        self.ticks = []
        self.effects = []
        self.now = datetime(2026, 11, 6, 12, 10, tzinfo=timezone.utc).timestamp()
        self.active = False
        self.bell = False
        self.on_wake = None
        self.crash = None
        self.cas_conflict = None

    async def step(self, name, fn):
        if name in self.memo:
            return deepcopy(self.memo[name])
        value = await fn()
        self.memo[name] = json.loads(json.dumps(value))
        if self.crash and self.crash(name):
            raise Crash(name)
        return deepcopy(value)

    async def kv_get(self, key):
        if key != KEY:
            assert key.startswith("notice-history:")
            return deepcopy(self.store.get("notice_history", {}).get(key))
        return deepcopy(self.store["value"])

    async def kv_put(self, key, value, *, expected, notify_slot=None):
        if notify_slot is not None and key != "slots:" + notify_slot:
            raise ValueError("key must match slots:<notify_slot>")
        if key != KEY:
            assert key.startswith("notice-history:") and notify_slot is None
            archive = self.store.setdefault("notice_history", {})
            if archive.get(key) != expected:
                return False
            archive[key] = deepcopy(value)
            return True
        if self.cas_conflict:
            callback, self.cas_conflict = self.cas_conflict, None
            callback(self)
        await asyncio.sleep(0)
        if expected != self.store["value"]:
            return False
        self.store["value"] = deepcopy(value)
        self.effects.append(("cas", deepcopy(value), notify_slot))
        return True

    async def start_workflow(self, name, params, *, idempotency_key):
        assert name == "merge_queue"
        if params == {}:
            self.ticks.append(idempotency_key)
            return {"task_id": "tick"}
        assert self.store["value"]["holder"]["state"] == "starting"
        self.starts.append((params, idempotency_key))
        return {"task_id": "child"}

    async def run_status(self, task):
        return {"active": self.active}

    async def subscribe_bell(self, event, correlation, topics):
        assert event == BELL
        self.effects.append(("subscribe", topics))
        return {"subscribed": True}

    async def wait_for_event(self, name, event, correlation, *, timeout):
        assert 0 < timeout <= 900
        self.effects.append(("event_wait", timeout))
        if self.bell:
            self.now += 30
            if self.on_wake:
                self.on_wake(self)
            return {"topic": []}
        self.now += timeout
        if self.on_wake:
            self.on_wake(self)
        raise RuntimeError("timed out waiting for event")

    async def sleep(self, name, seconds):
        self.effects.append(("sleep", seconds))
        if self.bell and seconds == 60:
            await asyncio.Future()
        self.now += seconds
        if self.on_wake:
            self.on_wake(self)

    async def sleep_until(self, name, when):
        self.effects.append(("sleep_until", when.isoformat()))
        self.now = when.timestamp()

    def log(self, event, **fields):
        self.logs.append((event, fields))


class Transport:
    def __init__(self):
        self.pulls = {1: pull()}
        self.refs = {"main": BASE}
        self.commits = {
            TIP: {
                **recorded("GET", "/git/commits/{commit_sha}"),
                "sha": TIP,
                "parents": [self.parent(BASE), self.parent(HEAD)],
                "tree": self.tree(),
            },
            LAND: {
                **recorded("GET", "/git/commits/{commit_sha}"),
                "sha": LAND,
                "parents": [self.parent(BASE)],
                "tree": self.tree(),
            },
        }
        self.settings = {
            **recorded("GET", "/"),
            "squash_merge_commit_title": "PR_TITLE",
            "squash_merge_commit_message": "PR_BODY",
        }
        message = recorded("GET", "/pulls/{pull_number}/commits")[0]
        message["sha"] = HEAD
        message["commit"]["message"] = "clean"
        self.messages = [message]
        self.member_runs = [run()]
        self.train_runs = [run(TIP)]
        self.calls = []
        self.next_pr = 100
        self.merge_mode = 200
        self.merge_uncertain_landed = False
        self.move_main = 0
        self.move_head = False
        self.move_train = False
        self.fail_status = False
        self.statuses = []
        self.statuses_by_sha = {}
        self.reviews = {}
        self.jobs = {}
        self.hook = None
        self.gh = GitHub(
            httpx.Client(
                base_url="https://api.github.com", transport=httpx.MockTransport(self)
            )
        )

    def batch(self, count):
        self.batch_members = {n: f"{n:040x}" for n in range(1, count + 1)}
        self.pulls = {n: pull(n, sha) for n, sha in self.batch_members.items()}
        self.member_runs = [run(sha) for sha in self.batch_members.values()]
        self.train_runs = []
        self.contents = {BASE: []}
        self.commits[BASE] = {
            **deepcopy(self.commits[TIP]),
            "sha": BASE,
            "parents": [],
            "tree": {"sha": "0" * 40},
        }
        self.conflicts = set()
        self.culprit = None
        return self

    def batch_commit(self, parent, head, merge=False):
        sha = hashlib.sha1((parent + head + str(merge)).encode()).hexdigest()
        contents = self.contents[parent] + [head]
        self.contents[sha] = contents
        tree = hashlib.sha1("".join(contents).encode()).hexdigest()
        self.commits[sha] = {
            **deepcopy(self.commits[TIP]),
            "sha": sha,
            "parents": [self.parent(parent)] + ([self.parent(head)] if merge else []),
            "tree": {**self.tree(), "sha": tree},
        }
        return sha

    def __call__(self, request):
        method, path = request.method, request.url.path.removeprefix(ROOT)
        data = json.loads(request.content) if request.content else None
        params = dict(request.url.params)
        self.calls.append((method, path, data, params))
        if self.hook:
            answer = self.hook(method, path, data, params)
            if answer is not None:
                return answer

        def response(value=None, status=200):
            return (
                httpx.Response(status, json=value)
                if status != 204
                else httpx.Response(204)
            )

        if path == "" and method == "GET":
            return response(self.settings)
        if path == "/pulls" and method == "GET":
            items = [
                p
                for p in self.pulls.values()
                if params["state"] == "all" or p["state"] == params["state"]
            ]
            if "head" in params:
                items = [
                    p
                    for p in items
                    if p["head"]["ref"] == params["head"].split(":", 1)[1]
                ]
            template = recorded("GET", "/pulls")[0]
            fields = ("number", "html_url", "state", "draft", "labels", "title", "body")
            return response(
                [
                    {
                        **template,
                        **{k: p[k] for k in fields},
                        "head": {
                            **template["head"],
                            "sha": p["head"]["sha"],
                            "ref": p["head"]["ref"],
                        },
                        "base": {**template["base"], "ref": p["base"]["ref"]},
                    }
                    for p in items
                ]
            )
        if path == "/pulls" and method == "POST":
            n = self.next_pr
            self.next_pr += 1
            self.pulls[n] = {
                **pull(n, self.refs.get(data["head"], TIP)),
                "draft": data["draft"],
                "body": data["body"],
                "head": {
                    **pull(n, self.refs.get(data["head"], TIP))["head"],
                    "ref": data["head"],
                },
                "title": data["title"],
            }
            return response(self.pulls[n], 201)
        if path.startswith("/pulls/"):
            bits = path.split("/")
            n = int(bits[2])
            if len(bits) == 4 and bits[3] == "reviews":
                reviews = self.reviews.setdefault(n, [])
                if method == "GET":
                    return response(reviews)
                assert method == "POST" and data["event"] == "COMMENT"
                review = {
                    "id": len(reviews) + 1,
                    "state": "COMMENTED",
                    "user": {"login": "mimukodik-merge-queue[bot]"},
                    "body": data["body"],
                }
                reviews.append(review)
                return response(review, 200)
            if len(bits) == 4 and bits[3] == "commits":
                return response(
                    self.messages[
                        (int(params.get("page", 1)) - 1) * 100 : int(
                            params.get("page", 1)
                        )
                        * 100
                    ]
                )
            if len(bits) == 4 and bits[3] == "merge":
                if hasattr(self, "batch_members"):
                    assert method == "PUT" and data == {
                        "sha": self.pulls[n]["head"]["sha"],
                        "merge_method": "squash",
                    }
                    if self.merge_mode != 200:
                        return response(api_error("refused"), self.merge_mode)
                    sha = self.batch_commit(self.refs["main"], data["sha"])
                    self.pulls[n].update(
                        merged=True, state="closed", merge_commit_sha=sha
                    )
                    self.refs["main"] = sha
                    return response({"merged": True, "sha": sha, "message": "merged"})
                assert method == "PUT" and data == {
                    "sha": HEAD,
                    "merge_method": "squash",
                }
                if self.merge_mode == 200 or self.merge_uncertain_landed:
                    self.pulls[n].update(
                        merged=True, merge_commit_sha=LAND, state="closed"
                    )
                    self.refs["main"] = LAND
                return response(
                    {**recorded("PUT", "/pulls/{pull_number}/merge"), "sha": LAND}
                    if self.merge_mode == 200
                    else (
                        recorded("PUT", "/pulls/{pull_number}/merge", self.merge_mode)
                        if self.merge_mode in {405, 409}
                        else api_error("refused")
                    ),
                    self.merge_mode,
                )
            if method == "PATCH":
                self.pulls[n]["state"] = data["state"]
                return response(self.pulls[n])
            if self.move_head and n == 1 and self.next_pr > 100:
                self.pulls[n]["head"]["sha"] = "f" * 40
            if self.move_train and n >= 100:
                self.pulls[n]["head"]["sha"] = "f" * 40
            return response(self.pulls[n])
        if path == "/actions/runs":
            sha = params["head_sha"]
            if hasattr(self, "batch_members"):
                runs = [
                    r
                    for r in self.member_runs + self.train_runs
                    if r["head_sha"] == sha
                ]
                return response(
                    {
                        **recorded("GET", "/actions/runs"),
                        "total_count": len(runs),
                        "workflow_runs": runs,
                    }
                )
            member_runs = [r for r in self.member_runs if r["head_sha"] == sha]
            runs = member_runs if sha == HEAD or member_runs else self.train_runs
            return response(
                {
                    **recorded("GET", "/actions/runs"),
                    "total_count": len(runs),
                    "workflow_runs": runs,
                }
            )
        if path.startswith("/actions/runs/") and path.endswith("/jobs"):
            return response({"jobs": self.jobs.get(int(path.split("/")[3]), [])})
        if path.startswith("/actions/runs/") and not path.endswith("/rerun"):
            return response(
                next(r for r in self.train_runs if r["id"] == int(path.split("/")[3]))
            )
        if path.endswith("/rerun"):
            for r in self.train_runs:
                if r["id"] == int(path.split("/")[3]):
                    r["run_attempt"] += 1
            return response(recorded("POST", "/actions/runs/{run_id}/rerun", 201), 201)
        if path.startswith("/git/ref/heads/"):
            name = path.removeprefix("/git/ref/heads/")
            if name == "main" and self.next_pr > 100 and self.move_main:
                self.refs["main"] = f"{self.next_pr:040x}"
            return response(
                self.ref(name, self.refs[name])
                if name in self.refs
                else api_error("Not Found"),
                200 if name in self.refs else 404,
            )
        if path == "/git/refs":
            self.refs[data["ref"].removeprefix("refs/heads/")] = data["sha"]
            return response(
                self.ref(data["ref"].removeprefix("refs/heads/"), data["sha"]), 201
            )
        if path.startswith("/git/refs/heads/"):
            name = path.removeprefix("/git/refs/heads/")
            found = name in self.refs
            self.refs.pop(name, None)
            return response(
                None if found else api_error("Not Found"), 204 if found else 404
            )
        if path == "/merges":
            if hasattr(self, "batch_members"):
                number = next(
                    n for n, sha in self.batch_members.items() if sha == data["head"]
                )
                if number in self.conflicts:
                    return response(api_error("merge conflict"), 409)
                tip = self.batch_commit(
                    self.refs[data["base"]], data["head"], merge=True
                )
                self.refs[data["base"]] = tip
                self.train_runs.append(
                    run(
                        tip,
                        conclusion="failure"
                        if self.culprit
                        and self.batch_members[self.culprit] in self.contents[tip]
                        else "success",
                    )
                )
                return response(self.rest_commit(tip), 201)
            self.refs[data["base"]] = TIP
            return response(
                self.rest_commit(TIP),
                201,
            )
        if path.startswith("/git/commits/"):
            return response(self.commits[path.split("/")[-1]])
        if path.startswith("/commits/") and path.endswith("/statuses"):
            return response(self.statuses_by_sha.get(path.split("/")[2], []))
        if path.startswith("/commits/"):
            return response(self.rest_commit(path.split("/")[-1]))
        if path.startswith("/statuses/"):
            if self.fail_status:
                return response(api_error("Internal Server Error"), 500)
            status = {
                **recorded("POST", "/statuses/{sha}", 201),
                "context": "default",
                "description": None,
                "target_url": None,
                **data,
            }
            self.statuses.append(status)
            self.statuses_by_sha.setdefault(path.split("/")[-1], []).append(status)
            return response(status, 201)
        raise AssertionError((method, path, data, params))

    def parent(self, sha):
        value = recorded("GET", "/git/commits/{commit_sha}")["parents"][0]
        value["sha"] = sha
        return value

    def tree(self):
        value = recorded("GET", "/git/commits/{commit_sha}")["tree"]
        value["sha"] = TREE
        return value

    def ref(self, name, sha):
        value = recorded("GET", "/git/ref/{ref}")
        value.update(
            ref="refs/heads/" + name,
            url=f"https://api.github.com{ROOT}/git/refs/heads/{name}",
        )
        value["object"]["sha"] = sha
        return value

    def rest_commit(self, sha):
        value = recorded("GET", "/commits/{ref}")
        commit = self.commits[sha]
        value.update(sha=sha, parents=deepcopy(commit["parents"]))
        value["commit"].update(tree=deepcopy(commit["tree"]), message=commit["message"])
        return value

    def writes(self, path=None):
        return [
            call
            for call in self.calls
            if call[0] != "GET" and (path is None or call[1] == path)
        ]


def setup(monkeypatch):
    ctx, transport = Context(), Transport()
    ctx.store["value"] = {
        "fifo": [entry()],
        "holder": {**entry(), "state": "starting", "since": ctx.now},
        "finished": {},
        "terminal": None,
        "errors": [],
    }
    monkeypatch.setattr(engine, "clock", lambda: ctx.now)
    return ctx, transport


def land(ctx, transport):
    if not hasattr(ctx, "initial"):
        ctx.initial = ctx.now
    return asyncio.run(
        Queue(ctx, transport.gh).run(
            {"repo": REPO, "pr": 1, "head_sha": HEAD, "reservation": ctx.initial}
        )
    )


def test_happy_and_replay(monkeypatch):
    ctx, t = setup(monkeypatch)
    result = land(ctx, t)
    assert result["success"]
    assert t.writes("/pulls")[0][2]["draft"] is True
    assert t.writes("/pulls/1/merge")[0][2]["sha"] == HEAD
    assert t.writes("/statuses/" + HEAD)[0][2]["state"] == "success"
    assert t.pulls[100]["state"] == "closed"
    assert list(t.refs) == ["main"]
    assert ctx.store["value"]["holder"] is None
    assert not any("label" in c[1] for c in t.writes())
    writes = deepcopy(t.writes())
    effects = deepcopy(ctx.effects)
    assert land(ctx, t) == result
    assert t.writes() == writes and ctx.effects == effects


@pytest.mark.parametrize(
    "case,expected",
    [
        ("red", "train red"),
        ("cancelled", "cancelled twice"),
        ("timeout", "CI did not finish"),
        ("coverage", "uncovered gate"),
        ("main", "main kept moving"),
        ("head", "head moved"),
        ("train", "train head moved"),
        ("405", "merge refused"),
        ("409", "merge refused"),
        ("422", "merge refused"),
        ("uncertain", "retries exhausted"),
        ("tree", "STOP: main"),
        ("parent", "STOP: main"),
    ],
)
def test_case_table(monkeypatch, case, expected):
    ctx, t = setup(monkeypatch)
    if case == "red":
        t.train_runs[0]["conclusion"] = "failure"
    if case == "cancelled":
        t.train_runs[0]["conclusion"] = "cancelled"
    if case == "timeout":
        t.train_runs = []
    if case == "coverage":
        t.member_runs.append(run(workflow_id=2, name="preview", id=2))
    if case == "main":
        t.move_main = 1
    if case == "head":
        t.move_head = True
    if case == "train":
        t.move_train = True
    if case in {"405", "409", "422"}:
        t.merge_mode = int(case)
    if case == "uncertain":
        t.merge_mode = 503
    if case == "tree":
        t.commits[LAND]["tree"]["sha"] = "f" * 40
    if case == "parent":
        t.commits[LAND]["parents"].append({"sha": HEAD})
    result = land(ctx, t)
    assert not result["success"] and expected in result["reason"]
    assert ctx.store["value"]["holder"] is None
    assert not any(p["state"] == "open" for n, p in t.pulls.items() if n >= 100)
    assert list(t.refs) == ["main"]
    if case == "coverage":
        assert result["reason"] == "uncovered gate: preview"
    if case == "cancelled":
        assert len([c for c in t.writes() if c[1].endswith("/rerun")]) == 1
    if case == "main":
        assert len(t.writes("/pulls")) == 3
    if case == "timeout":
        assert ctx.now - ctx.initial == 3600
    if case == "uncertain":
        assert len(t.writes("/pulls/1/merge")) == 6
    if case not in {"405", "409", "422", "uncertain", "tree", "parent"}:
        assert not t.writes("/pulls/1/merge")
    if case in {"tree", "parent"}:
        assert any(
            e == "merge_queue_stop" and f["level"] == "error" for e, f in ctx.logs
        )


def test_uncertain_landed(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.merge_mode, t.merge_uncertain_landed = 503, True
    assert land(ctx, t)["success"]
    assert len(t.writes("/pulls/1/merge")) == 1


def ci_subscriptions(ctx):
    return [
        e
        for e in ctx.effects
        if e[0] == "subscribe" and any(t["kind"] == "github_ci" for t in e[1])
    ]


def test_cancelled_then_green_polls_without_a_ci_bell(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.bell = True
    t.train_runs[0]["conclusion"] = "cancelled"
    ctx.on_wake = lambda _: t.train_runs[0].update(conclusion="success")
    assert land(ctx, t)["success"]
    assert not ci_subscriptions(ctx)
    assert ("sleep", 180) in ctx.effects


def test_ci_waits_on_a_three_minute_timer_without_a_bell(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.train_runs[0]["status"] = "in_progress"
    ctx.on_wake = lambda _: t.train_runs[0].update(status="completed")
    assert land(ctx, t)["success"]
    assert not ci_subscriptions(ctx)
    assert not any(e[0] == "event_wait" for e in ctx.effects)
    assert [e[1] for e in ctx.effects if e[0] == "sleep"] == [180]


@pytest.mark.parametrize(
    "field,value",
    [
        ("state", "closed"),
        ("draft", True),
        ("base", {"ref": "stack-parent"}),
        ("head", {"ref": "merge-train/q-1", "sha": HEAD}),
        ("labels", [{"name": "hold"}]),
        ("merged", True),
    ],
)
def test_entry_conditions(monkeypatch, field, value):
    ctx, t = setup(monkeypatch)
    t.pulls[1][field] = value
    assert not eligible(t.pulls[1], [run()])
    if field == "merged":
        t.pulls[1]["state"] = "closed"
    ctx.store["value"]["holder"] = None
    result = asyncio.run(Queue(ctx, t.gh).tick())
    assert result == {"started": False, "entry_workflow_missed": [], "review_refused": []}
    assert not ctx.store["value"]["fifo"]
    assert not land(ctx, t).get("success")


@pytest.mark.parametrize(
    "conclusion,status,title",
    [
        ("failure", "completed", "CI"),
        ("cancelled", "completed", "CI"),
        (None, "in_progress", "CI"),
        ("success", "completed", "CI · light plan"),
    ],
)
def test_non_green_entry(monkeypatch, conclusion, status, title):
    ctx, t = setup(monkeypatch)
    ctx.store["value"] = None
    t.member_runs = [run(conclusion=conclusion, status=status, display_title=title)]
    assert not asyncio.run(Queue(ctx, t.gh).tick())["started"]


def test_tick_order_overlap_and_start_before_dispatch(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"] = None
    t.pulls[2] = pull(2)
    t.pulls = {2: t.pulls[2], 1: t.pulls[1]}
    other = Context(ctx.store, "tick-2")

    async def overlap():
        return await asyncio.gather(Queue(ctx, t.gh).tick(), Queue(other, t.gh).tick())

    results = asyncio.run(overlap())
    assert sum(r["started"] for r in results) == 1
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [1, 2]
    assert len(ctx.starts + other.starts) == 1
    assert all(e[2] == "agent-native" for e in ctx.effects if e[0] == "cas")


def test_order_and_repushed_reenters_at_back():
    first, second = entry(), entry(2, "f" * 40, "2026-11-06T02:00:00Z")
    rec = refresh(None, [second, first], 0)
    assert [e["pr"] for e in rec["fifo"]] == [1, 2]
    rec = refresh(rec, [second], 1)
    assert [e["pr"] for e in rec["fifo"]] == [2]
    repushed = entry(1, "9" * 40, "2026-11-06T03:00:00Z")
    rec = refresh(rec, [repushed, second], 2)
    assert [e["pr"] for e in rec["fifo"]] == [2, 1]
    assert green_completed([run()]) == "2026-11-06T01:10:00Z"


def test_stale_starting_and_late_child(monkeypatch):
    ctx, t = setup(monkeypatch)
    old = ctx.now
    ctx.now += 601
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert ctx.store["value"]["holder"]["since"] == ctx.now
    assert (
        asyncio.run(
            Queue(ctx, t.gh).run({"pr": 1, "head_sha": HEAD, "reservation": old})
        )["reason"]
        == "not FIFO head"
    )
    assert not t.writes()


def test_live_holder_wait(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"]["holder"].update(task_id="live", state="running")
    ctx.active = True

    def free(c):
        c.active = False

    ctx.on_wake = free
    assert land(ctx, t) == {"reason": "not FIFO head"}
    assert (
        "subscribe",
        [
            {"kind": "slot", "tracker": "agent-native"},
            {"kind": "task_end", "task_id": "live"},
        ],
    ) in ctx.effects
    assert [e[1] for e in ctx.effects if e[0] == "event_wait"] == [900]


def test_holder_that_ended_before_the_subscription_is_not_waited_on(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"]["holder"].update(task_id="live", state="running")
    answers = iter([True, False, False])

    async def run_status(task):
        assert task == "live"
        return {"active": next(answers)}

    ctx.run_status = run_status
    assert land(ctx, t) == {"reason": "not FIFO head"}
    assert any(
        e[0] == "subscribe" and {"kind": "task_end", "task_id": "live"} in e[1]
        for e in ctx.effects
    )
    assert not any(e[0] == "event_wait" for e in ctx.effects)


def test_not_fifo_head(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"]["fifo"].insert(0, entry(2))
    assert land(ctx, t) == {"reason": "not FIFO head"}
    assert not t.writes()


@pytest.mark.parametrize(
    "hour,minute,wake",
    [
        (21, 43, None),
        (22, 39, None),
        (22, 40, (23, 5)),
        (22, 45, (23, 5)),
        (23, 4, (23, 5)),
        (23, 5, None),
        (23, 45, None),
        (23, 59, None),
        (4, 50, (5, 5)),
        (10, 40, (11, 5)),
        (16, 59, (17, 5)),
        (12, 45, None),
        (0, 1, None),
    ],
)
def test_image_window_follows_the_maintenance_timer(hour, minute, wake):
    now = datetime(2026, 11, 6, hour, minute, tzinfo=timezone.utc)
    expected = (
        datetime(2026, 11, 6, wake[0], wake[1], 1, tzinfo=timezone.utc)
        if wake
        else None
    )
    assert image_wake(now) == expected


def test_land_outside_the_maintenance_window_does_not_wait(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.now = datetime(2026, 11, 6, 21, 43, tzinfo=timezone.utc).timestamp()
    ctx.store["value"]["holder"]["since"] = ctx.now
    assert land(ctx, t)["success"]
    assert not any(e[0] == "sleep_until" for e in ctx.effects)


def test_image_sleep_until(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.now = datetime(2026, 11, 6, 22, 45, tzinfo=timezone.utc).timestamp()
    ctx.store["value"]["holder"]["since"] = ctx.now
    assert land(ctx, t)["success"]
    assert any(e[0] == "sleep_until" for e in ctx.effects)


@pytest.mark.parametrize(
    "checkpoint",
    [
        "POST:/git/refs",
        "POST:/merges",
        "POST:/pulls",
        "merge-attempt",
        "POST:/statuses/" + HEAD,
    ],
)
def test_restart_after_write(monkeypatch, checkpoint):
    ctx, t = setup(monkeypatch)
    ctx.crash = lambda name: name.endswith(checkpoint)
    with pytest.raises(Crash):
        land(ctx, t)
    path = (
        "/pulls/1/merge"
        if checkpoint == "merge-attempt"
        else checkpoint.split(":", 1)[1]
    )
    before = len(t.writes(path))
    ctx.crash = None
    assert land(ctx, t)["success"]
    assert len(t.writes(path)) == before


def test_notification_key_rule():
    ctx = Context()
    with pytest.raises(ValueError, match="key must match"):
        asyncio.run(
            ctx.kv_put(
                "lane:mimukodik/agent-native",
                {},
                expected=None,
                notify_slot="agent-native",
            )
        )
    assert asyncio.run(ctx.kv_put(KEY, {}, expected=None, notify_slot="agent-native"))


@pytest.mark.parametrize(
    "method,path,allowed",
    [
        ("GET", ROOT, True),
        ("POST", ROOT, False),
        ("PATCH", ROOT, False),
        ("PUT", ROOT, False),
        ("DELETE", ROOT, False),
        ("GET", "/search/issues", False),
        ("GET", ROOT + "-other/pulls", False),
        ("GET", "/repos/other/agent-native/pulls", False),
        ("GET", ROOT + "/../other/pulls", False),
        ("GET", ROOT + "/%2e%2e/pulls", False),
        ("GET", "https://api.github.com" + ROOT, False),
        ("GET", ROOT + "?a=b", False),
        *[
            (method, ROOT + "/pulls", True)
            for method in ["GET", "POST", "PATCH", "PUT", "DELETE"]
        ],
    ],
)
def test_client_scope(method, path, allowed):
    calls = []

    def send(request):
        calls.append(request)
        return httpx.Response(200, json={})

    gh = GitHub(
        httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(send)
        )
    )
    if allowed:
        gh.request(method, path)
        assert len(calls) == 1
    else:
        with pytest.raises(ValueError):
            gh.request(method, path)
        assert not calls


def test_run_sha_and_event_filter():
    def send(request):
        assert request.url.params["head_sha"] == TIP
        assert request.url.params["event"] == "pull_request"
        return httpx.Response(
            200, json={"workflow_runs": [run(TIP), run(HEAD), run(TIP, event="push")]}
        )

    gh = GitHub(
        httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(send)
        )
    )
    assert gh.runs(TIP, True) == [run(TIP)]


@pytest.mark.parametrize(
    "conclusion,expected",
    [
        ("success", "green"),
        ("neutral", "green"),
        ("skipped", "green"),
        ("failure", "red"),
        ("cancelled", "cancelled"),
    ],
)
def test_verdict(conclusion, expected):
    assert verdict([run(conclusion=conclusion)]) == expected


def test_latest_light_and_skip_semantics():
    old = run(display_title="CI · light plan")
    full = run(id=2, display_title="different full", created_at="z")
    assert latest_runs([old, full]) == [full]
    assert (
        verdict([full, run(id=3, display_title="new · light plan", created_at="zz")])
        == "light"
    )
    skipped_run = run(id=4, created_at="zzz", conclusion="skipped")
    assert latest_runs([run(), skipped_run]) == [run()]
    assert latest_runs([skipped_run, run()]) == [run()]
    assert latest_runs([run(id=1), run(id=2)]) == [run(id=2)]
    assert verdict([run(status="in_progress", conclusion=None)]) == "pending"
    assert verdict([]) == "none"
    assert (
        verdict([run(conclusion="cancelled"), run(workflow_id=2, conclusion="failure")])
        == "red"
    )
    assert uncovered_gates([run()], [run(conclusion="skipped")]) == ["CI"]
    assert uncovered_gates([run(conclusion="skipped")], []) == []


@pytest.mark.parametrize(
    "marker",
    [
        "[skip ci]",
        "[CI SKIP]",
        "[no ci]",
        "[skip actions]",
        "[actions skip]",
        "skip-checks: true",
    ],
)
def test_skip_markers(marker):
    settings = {
        "squash_merge_commit_title": "PR_TITLE",
        "squash_merge_commit_message": "PR_BODY",
    }
    p = pull()
    p["body"] = marker
    commits = [{"commit": {"message": "clean"}}]
    assert skip_markers(settings, p, commits)
    settings["squash_merge_commit_message"] = "BLANK"
    assert not skip_markers(settings, p, commits)
    settings["squash_merge_commit_title"] = "COMMIT_OR_PR_TITLE"
    commits[0]["commit"]["message"] = marker
    assert skip_markers(settings, p, commits)
    commits.append({"commit": {"message": "clean"}})
    assert not skip_markers(settings, p, commits)
    settings["squash_merge_commit_message"] = "COMMIT_MESSAGES"
    assert skip_markers(settings, p, commits)
    assert skip_markers(settings, p, commits * 125)


def test_skip_marker_blocks_workflow(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.pulls[1]["title"] = "[skip ci]"
    assert "skip marker" in land(ctx, t)["reason"]
    assert not t.writes("/pulls") and not t.writes("/pulls/1/merge")


def test_failure_on_status_still_cleans_and_releases(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.fail_status = True
    with pytest.raises(engine.CompletionError, match="status"):
        land(ctx, t)
    assert ctx.store["value"]["holder"] is None
    assert t.pulls[100]["state"] == "closed" and list(t.refs) == ["main"]


def test_failed_head_not_requeued_without_new_green_head(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "failure"
    assert not land(ctx, t)["success"]
    fresh = Context(ctx.store, "tick")
    assert not asyncio.run(Queue(fresh, t.gh).tick())["started"]


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/git/refs"),
        ("POST", "/merges"),
        ("POST", "/pulls"),
        ("PUT", "/pulls/1/merge"),
        ("POST", "/statuses/" + HEAD),
        ("POST", "/actions/runs/1/rerun"),
        ("PATCH", "/pulls/100"),
        ("DELETE", "/git/refs/heads/" + branch(1, HEAD, 0)),
    ],
)
def test_restart_between_effect_and_checkpoint(monkeypatch, method, path):
    ctx, t = setup(monkeypatch)
    if path.endswith("rerun"):
        t.train_runs[0]["conclusion"] = "cancelled"
        ctx.on_wake = lambda _: t.train_runs[0].update(conclusion="success")
    original = t.gh.request
    armed = True

    def interrupted(m, p, **kwargs):
        nonlocal armed
        value = original(m, p, **kwargs)
        if armed and m == method and p == ROOT + path:
            armed = False
            raise Crash("between effect and checkpoint")
        return value

    monkeypatch.setattr(t.gh, "request", interrupted)
    with pytest.raises(Crash):
        land(ctx, t)
    assert land(ctx, t)["success"]
    assert len(t.writes(path)) == 1


def test_tick_completion_order(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"] = None
    second_sha = "f" * 40
    t.pulls[2] = pull(2, second_sha)
    t.member_runs[0]["updated_at"] = "2026-11-06T03:00:00Z"
    t.train_runs = [run(second_sha, updated_at="2026-11-06T02:00:00Z")]
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2, 1]
    assert ctx.starts[0][0]["members"][0]["pr"] == 2


def test_cas_conflict_preserves_concurrent_fifo(monkeypatch):
    ctx, t = setup(monkeypatch)

    def concurrent(c):
        c.store["value"]["fifo"].append(entry(2))

    ctx.cas_conflict = concurrent
    assert land(ctx, t)["success"]
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2]


def test_head_moved_during_image_wait(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.now = datetime(2026, 11, 6, 22, 45, tzinfo=timezone.utc).timestamp()
    ctx.store["value"]["holder"]["since"] = ctx.now
    original = ctx.sleep_until

    async def push(name, when):
        await original(name, when)
        t.pulls[1]["head"]["sha"] = "f" * 40

    ctx.sleep_until = push
    assert "head moved" in land(ctx, t)["reason"]
    assert not t.writes("/pulls/1/merge")


def test_merge_transport_timeout(monkeypatch):
    ctx, t = setup(monkeypatch)

    def timeout(method, path, data, params):
        if method == "PUT" and path.endswith("/merge"):
            raise httpx.ReadTimeout("no answer")

    t.hook = timeout
    assert "retries exhausted" in land(ctx, t)["reason"]
    assert len(t.writes("/pulls/1/merge")) == 6


def test_no_train_light_plan_landing(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.train_runs[0]["display_title"] += " · light plan"
    assert "CI did not finish" in land(ctx, t)["reason"]
    assert not t.writes("/pulls/1/merge")


def test_rebuilds_after_one_main_move(monkeypatch):
    ctx, t = setup(monkeypatch)
    moved = "f" * 40

    def move(method, path, data, params):
        if path == "/git/ref/heads/main" and t.next_pr == 101:
            t.refs["main"] = moved
            t.commits[LAND]["parents"] = [{"sha": moved}]

    t.hook = move
    assert land(ctx, t)["success"]
    assert len(t.writes("/pulls")) == 2


def test_new_gate_during_image_wait(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.now = datetime(2026, 11, 6, 22, 45, tzinfo=timezone.utc).timestamp()
    ctx.store["value"]["holder"]["since"] = ctx.now
    original = ctx.sleep_until

    async def add(name, when):
        await original(name, when)
        t.member_runs.append(run(workflow_id=2, id=2, name="new gate"))

    ctx.sleep_until = add
    assert "uncovered gate" in land(ctx, t)["reason"]
    assert not t.writes("/pulls/1/merge")


def test_unknown_settings_and_commit_limit(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.settings["squash_merge_commit_title"] = "NEW_SETTING"
    assert "skip marker" in land(ctx, t)["reason"]
    ctx, t = setup(monkeypatch)
    t.settings["squash_merge_commit_message"] = "NEW_SETTING"
    assert "skip marker" in land(ctx, t)["reason"]
    ctx, t = setup(monkeypatch)
    t.messages *= 250
    assert "skip marker" in land(ctx, t)["reason"]


def test_tick_replay(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"] = None
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert asyncio.run(Queue(ctx, t.gh).tick())["started"]
    assert len(ctx.starts) == 1


def test_repush_entry_in_real_tick(monkeypatch):
    ctx, t = setup(monkeypatch)
    ctx.store["value"]["holder"] = None
    t.pulls[2] = pull(2, "f" * 40)
    t.train_runs = [run("f" * 40, updated_at="2026-11-06T02:00:00Z")]
    t.pulls[1]["head"]["sha"] = "9" * 40
    t.pulls[1]["body"] = review_body("9" * 40)
    t.member_runs = [run("9" * 40, status="in_progress", conclusion=None)]
    t.train_runs.append(t.member_runs[0])
    asyncio.run(Queue(ctx, t.gh).tick())
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2]
    t.train_runs[-1].update(
        status="completed", conclusion="success", updated_at="2026-11-06T03:00:00Z"
    )
    fresh = Context(ctx.store, "tick2")
    asyncio.run(Queue(fresh, t.gh).tick())
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2, 1]


def test_lost_lane_does_not_merge_or_release_successor(monkeypatch):
    ctx, t = setup(monkeypatch)

    def replace(method, path, data, params):
        if path == "/actions/runs" and params["head_sha"] == TIP:
            ctx.store["value"]["holder"]["task_id"] = "successor"

    t.hook = replace
    assert "lane lost" in land(ctx, t)["reason"]
    assert not t.writes("/pulls/1/merge")
    assert ctx.store["value"]["holder"]["task_id"] == "successor"


def test_rerun_waits_for_new_attempt(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.train_runs[0]["conclusion"] = "cancelled"

    def stale(method, path, data, params):
        if path.endswith("/rerun"):
            return httpx.Response(201, json={})

    t.hook = stale
    wakes = []

    def advance(c):
        wakes.append(c.now)
        if len(wakes) == 2:
            t.train_runs[0].update(run_attempt=2, conclusion="success")

    ctx.on_wake = advance
    assert land(ctx, t)["success"]
    assert len(wakes) == 2
    assert len([c for c in t.writes() if c[1].endswith("/rerun")]) == 1


def test_status_reason_is_one_line(monkeypatch):
    ctx, t = setup(monkeypatch)
    t.merge_mode = 409

    def refusal(method, path, data, params):
        if method == "PUT":
            return httpx.Response(409, text="first\nsecond")

    t.hook = refusal
    assert not land(ctx, t)["success"]
    status = t.writes("/statuses/" + HEAD)[0][2]
    assert "\n" not in status["description"]
    assert status["target_url"] == t.pulls[100]["html_url"]


@pytest.mark.parametrize("stage", ["claim", "release"])
def test_restart_between_cas_and_checkpoint(monkeypatch, stage):
    ctx, t = setup(monkeypatch)
    original = ctx.kv_put
    armed = True

    async def interrupt(key, value, **kwargs):
        nonlocal armed
        stored = await original(key, value, **kwargs)
        matches = (
            (value.get("holder") or {}).get("task_id") == ctx.task_id
            if stage == "claim"
            else value.get("holder") is None
        )
        if stored and matches and armed:
            armed = False
            raise Crash(stage)
        return stored

    ctx.kv_put = interrupt
    with pytest.raises(Crash):
        land(ctx, t)
    before = deepcopy(ctx.effects)
    assert land(ctx, t)["success"]
    before_cas = [e for e in before if e[0] == "cas"]
    after_cas = [e for e in ctx.effects if e[0] == "cas"]
    if stage == "claim":
        assert len(after_cas) > len(before_cas)
        assert len({json.dumps(e, sort_keys=True) for e in after_cas}) == len(after_cas)
    else:
        assert after_cas == before_cas
