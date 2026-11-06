"""Checkpointed queue orchestration over one notified CAS record."""

import asyncio
from datetime import datetime, timezone
import inspect
import os

from workflows.merge_queue.github import GitHub, GitHubError, REPO, ROOT
from workflows.merge_queue.logic import (
    branch,
    candidate,
    eligible,
    green_completed,
    image_wake,
    latest_runs,
    normalized,
    refresh,
    skip_markers,
    uncovered_gates,
    verdict,
)

KEY = "slots:agent-native"
BELL = "merge-queue-bell"


def clock():
    return datetime.now(timezone.utc).timestamp()


class Stop(RuntimeError):
    pass


class Queue:
    def __init__(self, ctx, github):
        self.ctx = ctx
        self.gh = github
        self.seq = 0
        template = os.environ.get("MERGE_QUEUE_RUN_URL_TEMPLATE", "")
        self.run_url = getattr(ctx, "run_url", "") or template.format(
            task_id=ctx.task_id
        )

    async def step(self, label, fn):
        self.seq += 1

        async def run():
            try:
                value = fn()
                value = await value if inspect.isawaitable(value) else value
                return {"value": value}
            except GitHubError as exc:
                return {"error": str(exc), "kind": "github", "status": exc.status}
            except Stop as exc:
                return {"error": str(exc), "kind": "stop"}
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}", "kind": "unexpected"}

        answer = await self.ctx.step(f"mq:{self.seq}:{label}", run)
        if "error" in answer:
            if answer["kind"] == "github":
                raise GitHubError(answer["status"], answer["error"])
            if answer["kind"] == "stop":
                raise Stop(answer["error"])
            raise RuntimeError(answer["error"])
        return answer["value"]

    async def now(self):
        return await self.step("clock", clock)

    async def api(self, method, path, reconcile=None, **kwargs):
        def call():
            try:
                if reconcile:
                    found, value = reconcile()
                    if found:
                        return {"value": value}
                return {"value": self.gh.request(method, ROOT + path, **kwargs)}
            except GitHubError as exc:
                return {"error": str(exc), "status": exc.status}

        answer = await self.step(f"{method}:{path}", call)
        if "error" in answer:
            raise GitHubError(answer["status"], answer["error"])
        return answer["value"]

    def lookup(self, path):
        try:
            return self.gh.request("GET", ROOT + path)
        except GitHubError as exc:
            if exc.status != 404:
                raise
            return None

    async def pages(self, path, key=None, **params):
        return await self.step(path, lambda: self.gh.pages(path, key, **params))

    async def pull(self, pr):
        return await self.api("GET", f"/pulls/{pr}")

    async def runs(self, sha, train=False):
        return await self.step("runs", lambda: self.gh.runs(sha, train))

    async def cas(self, label, change):
        async def update():
            for _ in range(100):
                old = await self.ctx.kv_get(KEY)
                new, value = await change(normalized(old))
                if new == normalized(old):
                    return value
                if await self.ctx.kv_put(
                    KEY, new, expected=old, notify_slot="agent-native"
                ):
                    return value
            raise Stop("lane contention")

        return await self.step(label, update)

    async def tick(self):
        pulls = await self.pages("/pulls", state="open", base="main")
        candidates = []
        for pull in pulls:
            if not candidate(pull):
                continue
            runs = await self.runs(pull["head"]["sha"])
            if eligible(pull, runs):
                candidates.append(
                    {
                        "pr": pull["number"],
                        "head_sha": pull["head"]["sha"],
                        "green_at": green_completed(runs),
                    }
                )
        now = await self.now()

        async def change(old):
            new = refresh(old, candidates, now)
            holder = new["holder"]
            start = holder if holder and (old["holder"] != holder) else None
            if holder and holder.get("task_id"):
                status = await self.ctx.run_status(holder["task_id"])
                if not status["active"] and new["fifo"]:
                    start = {
                        **new["fifo"][0],
                        "state": "starting",
                        "since": now,
                        "previous": holder,
                    }
                    new["holder"] = start
            return new, start

        holder = await self.cas("tick", change)
        if holder:
            await self.step(
                "start",
                lambda: self.ctx.start_workflow(
                    "merge_queue",
                    {
                        "repo": REPO,
                        "pr": holder["pr"],
                        "head_sha": holder["head_sha"],
                        "reservation": holder["since"],
                    },
                    idempotency_key=f"merge-queue:{holder['pr']}:{holder['head_sha']}:{holder['since']}",
                ),
            )
        return {"started": bool(holder)}

    async def wait(self, topic, label):
        correlation = f"{self.ctx.task_id}:{self.seq}:{label}"
        await self.step(
            "subscribe", lambda: self.ctx.subscribe_bell(BELL, correlation, [topic])
        )
        return correlation

    async def wake(self, correlation):
        async def race():
            event = asyncio.create_task(
                self.ctx.wait_for_event(
                    correlation + ":event", BELL, correlation, timeout=60
                )
            )
            sleep = asyncio.create_task(self.ctx.sleep(correlation + ":sleep", 60))
            try:
                done, _ = await asyncio.wait(
                    {event, sleep}, return_when=asyncio.FIRST_COMPLETED
                )
                if event in done:
                    try:
                        event.result()
                        return "bell"
                    except RuntimeError as exc:
                        if "timed out waiting for event" not in str(exc):
                            raise
                if sleep in done:
                    sleep.result()
                else:
                    await sleep
                return "sleep"
            finally:
                for task in (event, sleep):
                    if not task.done():
                        task.cancel()
                await asyncio.gather(event, sleep, return_exceptions=True)

        reason = await self.step("wake", race)
        self.ctx.log("merge_queue_wake", reason=reason)
        return reason

    async def claim(self, pr, sha, reservation):
        while True:
            correlation = await self.wait(
                {"kind": "slot", "tracker": "agent-native"}, "slot"
            )

            async def change(old):
                fifo, holder = old["fifo"], old["holder"]
                if not fifo or (fifo[0]["pr"], fifo[0]["head_sha"]) != (pr, sha):
                    return old, {"kind": "gone"}
                if holder and holder.get("task_id") == self.ctx.task_id:
                    return old, {"kind": "owned", "previous": holder.get("previous")}
                if holder and holder.get("task_id"):
                    status = await self.ctx.run_status(holder["task_id"])
                    if status["active"]:
                        return old, {"kind": "wait"}
                elif holder and (holder["pr"], holder["head_sha"], holder["since"]) != (
                    pr,
                    sha,
                    reservation,
                ):
                    return old, {"kind": "gone"}
                previous = (
                    holder
                    if holder and holder.get("task_id")
                    else (holder or {}).get("previous")
                )
                old["holder"] = {
                    **(holder or {}),
                    "pr": pr,
                    "head_sha": sha,
                    "since": reservation,
                    "state": "running",
                    "task_id": self.ctx.task_id,
                    "previous": previous,
                }
                return old, {"kind": "owned", "previous": previous}

            result = await self.cas("claim", change)
            if result["kind"] == "wait":
                await self.wake(correlation)
                continue
            return result

    async def owned(self):
        record = await self.step("ownership", lambda: self.ctx.kv_get(KEY))
        if (
            not record
            or (record.get("holder") or {}).get("task_id") != self.ctx.task_id
        ):
            raise Stop("lane lost")

    async def clean_branch(self, name):
        errors = []
        pulls = await self.pages(
            "/pulls", state="open", head="mimukodik:" + name, base="main"
        )
        for pull in pulls:
            if pull["head"]["ref"] == name:

                def already_closed(pr=pull["number"]):
                    current = self.lookup(f"/pulls/{pr}")
                    return current is None or current["state"] == "closed", current

                try:
                    await self.api(
                        "PATCH",
                        f"/pulls/{pull['number']}",
                        reconcile=already_closed,
                        json={"state": "closed"},
                    )
                except Exception as exc:
                    errors.append(str(exc))
        try:
            await self.api(
                "DELETE",
                "/git/refs/heads/" + name,
                reconcile=lambda: (self.lookup("/git/ref/heads/" + name) is None, None),
            )
        except GitHubError as exc:
            if exc.status != 404:
                errors.append(str(exc))
        if errors:
            raise Stop("; ".join(errors))

    async def check(self, pr, sha):
        pull = await self.pull(pr)
        runs = await self.runs(sha)
        if pull["head"]["sha"] != sha:
            raise Stop("head moved, re-queue")
        if not eligible(pull, runs):
            raise Stop("member not eligible")
        settings = await self.api("GET", "")
        commits = await self.pages(f"/pulls/{pr}/commits")
        if skip_markers(settings, pull, commits):
            raise Stop("skip marker in squash text")
        return runs

    async def build(self, pr, sha, attempt):
        name = branch(pr, sha, attempt)
        base = (await self.api("GET", "/git/ref/heads/main"))["object"]["sha"]
        try:
            ref = await self.api("GET", "/git/ref/heads/" + name)
        except GitHubError as exc:
            if exc.status != 404:
                raise

            def existing_ref():
                found = self.lookup("/git/ref/heads/" + name)
                if found and found["object"]["sha"] != base:
                    raise Stop("unexpected existing train ref")
                return bool(found), found

            await self.api(
                "POST",
                "/git/refs",
                reconcile=existing_ref,
                json={"ref": "refs/heads/" + name, "sha": base},
            )
            ref = {"object": {"sha": base}}
        if ref["object"]["sha"] == base:
            try:

                def existing_merge():
                    current = self.lookup("/git/ref/heads/" + name)["object"]["sha"]
                    if current == base:
                        return False, None
                    commit = self.lookup("/git/commits/" + current)
                    if [p["sha"] for p in commit["parents"]] != [base, sha]:
                        raise Stop("unexpected existing train merge")
                    return True, commit

                merged = await self.api(
                    "POST",
                    "/merges",
                    reconcile=existing_merge,
                    json={
                        "base": name,
                        "head": sha,
                        "commit_message": f"Merge train: #{pr} at {sha}, to land by squash",
                    },
                )
            except GitHubError as exc:
                if exc.status and exc.status < 500:
                    raise
                tip = (await self.api("GET", "/git/ref/heads/" + name))["object"]["sha"]
                merged = await self.api("GET", "/git/commits/" + tip)
                if [p["sha"] for p in merged["parents"]] != [base, sha]:
                    raise Stop("uncertain train merge")
            if merged is None:
                raise Stop("train merge produced no commit")
        else:
            merged = await self.api("GET", "/git/commits/" + ref["object"]["sha"])
            if [p["sha"] for p in merged["parents"]] != [base, sha]:
                raise Stop("unexpected existing train")
        tip, tree = merged["sha"], merged["tree"]["sha"]
        pulls = await self.pages(
            "/pulls", state="open", head="mimukodik:" + name, base="main"
        )
        matches = [p for p in pulls if p["head"]["ref"] == name]
        if matches:
            train = matches[0]
        else:

            def existing_pull():
                matches = [
                    p
                    for p in self.gh.pages(
                        "/pulls", state="open", head="mimukodik:" + name, base="main"
                    )
                    if p["head"]["ref"] == name
                ]
                return bool(matches), matches[0] if matches else None

            train = await self.api(
                "POST",
                "/pulls",
                reconcile=existing_pull,
                json={
                    "head": name,
                    "base": "main",
                    "draft": True,
                    "title": f"Merge train: #{pr}",
                    "body": f"Merge train of #{pr} on main {base}. Do not merge this PR.\n\n- #{pr} at {sha}: prefix tree {tree}",
                },
            )
        return {
            "base": base,
            "tip": tip,
            "tree": tree,
            "pr": train["number"],
            "branch": name,
        }

    async def test(self, train):
        deadline = await self.now() + 3600
        rerun = False
        rerun_attempts = {}
        while True:
            correlation = await self.wait(
                {"kind": "github_ci", "repository": REPO, "head_sha": train["tip"]},
                "ci",
            )
            runs = await self.runs(train["tip"], True)
            current = latest_runs(runs)
            fresh = all(
                next((r.get("run_attempt", 1) for r in current if r["id"] == rid), 0)
                > attempt
                for rid, attempt in rerun_attempts.items()
            )
            state = verdict(runs) if fresh else "pending"
            if state == "green":
                return runs
            if state == "red":
                raise Stop(
                    "train red: "
                    + ", ".join(
                        str(r["id"])
                        for r in current
                        if r["conclusion"] not in {"success", "neutral", "skipped"}
                    )
                )
            if state == "cancelled":
                if rerun:
                    raise Stop("cancelled twice")
                rerun = True
                for run in current:
                    if run["conclusion"] == "cancelled":
                        rerun_attempts[run["id"]] = run.get("run_attempt", 1)

                        def rerun_started(run=run):
                            current = self.lookup(f"/actions/runs/{run['id']}")
                            return current["run_attempt"] > run.get(
                                "run_attempt", 1
                            ), None

                        await self.api(
                            "POST",
                            f"/actions/runs/{run['id']}/rerun",
                            reconcile=rerun_started,
                        )
            if await self.now() >= deadline:
                raise Stop("CI did not finish")
            await self.wake(correlation)

    async def image_window(self, tip):
        wake = image_wake(datetime.fromtimestamp(await self.now(), timezone.utc))
        if wake:
            self.seq += 1
            name = f"mq:image:{tip}:{self.seq}"
            await self.step("image-window", lambda: self.ctx.sleep_until(name, wake))

    async def land(self, pr, sha, train):
        await self.image_window(train["tip"])
        member_runs = await self.check(pr, sha)
        train_runs = await self.runs(train["tip"], True)
        if verdict(train_runs) != "green":
            raise Stop("train no longer green")
        if uncovered_gates(member_runs, train_runs):
            raise Stop("uncovered gate before land")
        train_pull = await self.pull(train["pr"])
        if train_pull["head"]["sha"] != train["tip"]:
            raise Stop("train head moved")
        for attempt in range(6):
            await self.image_window(train["tip"])
            await self.owned()
            main = (await self.api("GET", "/git/ref/heads/main"))["object"]["sha"]
            if main != train["base"]:
                after = await self.pull(pr)
                if after.get("merged") and after.get("merge_commit_sha"):
                    return after["merge_commit_sha"]
                return None
            await self.check(pr, sha)
            try:

                def existing_landing():
                    current = self.gh.pull(pr)
                    return bool(current.get("merged")), {
                        "merged": True,
                        "sha": current.get("merge_commit_sha"),
                    }

                answer = await self.api(
                    "PUT",
                    f"/pulls/{pr}/merge",
                    reconcile=existing_landing,
                    json={"sha": sha, "merge_method": "squash"},
                )
                if answer.get("merged"):
                    return answer["sha"]
                error, status = answer.get("message", "not merged"), 405
            except GitHubError as exc:
                error, status = str(exc), exc.status
            after = await self.pull(pr)
            if after.get("merged") and after.get("merge_commit_sha"):
                return after["merge_commit_sha"]
            if status in {405, 409, 422} or (status and status < 500):
                raise Stop("merge refused: " + error)
            if attempt < 5:
                await self.step(
                    "merge-backoff",
                    lambda: self.ctx.sleep(f"mq:merge:{attempt}", 5 * (attempt + 1)),
                )
        raise Stop("merge refused: retries exhausted")

    async def release(self, pr, sha):
        async def change(old):
            if (old["holder"] or {}).get("task_id") != self.ctx.task_id:
                return old, False
            old["holder"] = None
            old["fifo"] = [
                e for e in old["fifo"] if (e["pr"], e["head_sha"]) != (pr, sha)
            ]
            old["finished"][str(pr)] = sha
            return (old if old["fifo"] or old["finished"] else None), True

        await self.cas("release", change)

    async def run(self, params):
        if params.get("repo", REPO) != REPO:
            raise ValueError("agent-native only")
        if not params.get("pr"):
            return await self.tick()
        pr, sha = params["pr"], params["head_sha"]
        if not self.run_url.startswith("https://"):
            raise ValueError(
                "MERGE_QUEUE_RUN_URL_TEMPLATE must provide an HTTPS run URL"
            )
        claim = await self.claim(pr, sha, params.get("reservation"))
        if claim["kind"] != "owned":
            return {"reason": "not FIFO head"}
        reason, success = "unexpected failure", False
        errors = []
        try:
            previous = claim.get("previous")
            if previous:
                for attempt in range(3):
                    await self.clean_branch(
                        branch(previous["pr"], previous["head_sha"], attempt)
                    )
            for attempt in range(3):
                member_runs = await self.check(pr, sha)
                await self.owned()
                train = await self.build(pr, sha, attempt)
                train_runs = await self.test(train)
                missing = uncovered_gates(member_runs, train_runs)
                if missing:
                    raise Stop("uncovered gate: " + ", ".join(missing))
                landed = await self.land(pr, sha, train)
                if landed:
                    commit = await self.api("GET", "/git/commits/" + landed)
                    if [p["sha"] for p in commit["parents"]] != [
                        train["base"]
                    ] or commit["tree"]["sha"] != train["tree"]:
                        raise Stop(f"STOP: main {landed} untested")
                    reason, success = f"landed {landed}", True
                    break
                await self.clean_branch(train["branch"])
            else:
                raise Stop("main kept moving")
        except (Stop, GitHubError, ValueError) as exc:
            reason = str(exc)
        except Exception as exc:
            reason = f"unexpected failure: {type(exc).__name__}: {exc}"
            errors.append(reason)
        if reason.startswith("STOP:"):
            self.ctx.log("merge_queue_stop", level="error", reason=reason)
        try:
            status = {
                "context": "merge-queue",
                "state": "success" if success else "failure",
                "description": " ".join(reason.split())[:140],
                "target_url": self.run_url,
            }

            def existing_status():
                statuses = self.gh.pages(f"/commits/{sha}/statuses")
                return any(
                    all(s.get(k) == v for k, v in status.items()) for s in statuses
                ), None

            await self.api(
                "POST", f"/statuses/{sha}", reconcile=existing_status, json=status
            )
        except Exception as exc:
            errors.append("status: " + str(exc))
        for attempt in range(3):
            try:
                await self.clean_branch(branch(pr, sha, attempt))
            except Exception as exc:
                errors.append("cleanup: " + str(exc))
        await self.release(pr, sha)
        if errors:
            self.ctx.log("merge_queue_errors", level="error", errors=errors)
            raise Stop("; ".join(errors))
        return {"success": success, "reason": reason}


async def handler(params, ctx):
    github = GitHub()
    try:
        return await Queue(ctx, github).run(params)
    finally:
        github.http.close()
