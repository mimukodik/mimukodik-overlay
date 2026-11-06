"""Checkpointed queue orchestration over one notified CAS record."""

from datetime import datetime, timezone
import inspect
from enum import Enum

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


class Outcome(Enum):
    RETRYABLE = "retryable"
    RED = "red"
    LANDED = "landed"


class Stop(RuntimeError):
    def __init__(
        self, message: str, outcome: Outcome = Outcome.RETRYABLE, target_url=None
    ):
        super().__init__(message)
        self.outcome = outcome
        self.target_url = target_url


class Queue:
    def __init__(self, ctx, github):
        self.ctx = ctx
        self.gh = github
        self.seq = 0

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
                return {
                    "error": str(exc),
                    "kind": "stop",
                    "outcome": exc.outcome.value,
                    "target_url": exc.target_url,
                }
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}", "kind": "unexpected"}

        answer = await self.ctx.step(f"mq:{self.seq}:{label}", run)
        if "error" in answer:
            if answer["kind"] == "github":
                raise GitHubError(answer["status"], answer["error"])
            if answer["kind"] == "stop":
                raise Stop(
                    answer["error"], Outcome(answer["outcome"]), answer["target_url"]
                )
            raise RuntimeError(answer["error"])
        return answer["value"]

    async def now(self):
        return await self.step("clock", clock)

    async def api(self, method, path, reconcile=None, **kwargs):
        async def call():
            try:
                if reconcile:
                    result = reconcile()
                    found, value = (
                        await result if inspect.isawaitable(result) else result
                    )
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
                if (
                    holder["state"] == "recovering"
                    and holder["task_id"] == self.ctx.task_id
                ):
                    return new, {"kind": "recover", "holder": holder}
                status = await self.ctx.run_status(holder["task_id"])
                if not status["active"]:
                    dead = (
                        holder["previous"]
                        if holder["state"] == "recovering"
                        else holder
                    )
                    recovery = {
                        "state": "recovering",
                        "task_id": self.ctx.task_id,
                        "since": now,
                        "previous": dead,
                    }
                    new["holder"] = recovery
                    return new, {"kind": "recover", "holder": recovery}
            return new, start

        holder = await self.cas("tick", change)
        if holder and holder.get("kind") == "recover":
            await self.recover(holder["holder"])
            return {"started": False, "recovered": True}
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

    async def recover(self, reservation):
        async def recovery():
            token = f"{reservation['task_id']}:{reservation['since']}"
            record = await self.ctx.kv_get(KEY)
            receipt = (record or {}).get("last_recovery", {})
            if receipt.get("token") == token:
                return receipt["result"]

            async def fenced():
                record = await self.ctx.kv_get(KEY)
                if (record or {}).get("holder") != reservation:
                    raise Stop("recovery fence lost")
                return record

            await fenced()
            dead = reservation["previous"]
            pr, sha = dead["pr"], dead["head_sha"]
            member = self.gh.pull(pr)
            train = dead.get("train")
            if train is None:
                for attempt in range(3):
                    ref = self.lookup("/git/ref/heads/" + branch(pr, sha, attempt))
                    if ref:
                        commit = self.lookup("/git/commits/" + ref["object"]["sha"])
                        train = {
                            "base": commit["parents"][0]["sha"],
                            "tree": commit["tree"]["sha"],
                        }
            terminal = dead.get("result", {})
            success, reason = (
                False,
                terminal.get("reason", "recovered dead holder: no landing"),
            )
            if member.get("merged") and member.get("merge_commit_sha"):
                landed = member["merge_commit_sha"]
                commit = self.lookup("/git/commits/" + landed)
                if (
                    train
                    and [p["sha"] for p in commit["parents"]] == [train["base"]]
                    and commit["tree"]["sha"] == train["tree"]
                ):
                    success, reason = True, f"landed {landed} (recovered)"
                else:
                    reason = f"STOP: main {landed} untested (recovered)"
                    self.ctx.log("merge_queue_stop", level="error", reason=reason)
            status = {
                "context": "merge-queue",
                "state": "success" if success else "failure",
                "description": " ".join(reason.split())[:140],
            }
            target_url = (train or {}).get("html_url")
            if not target_url:
                for attempt in range(3):
                    name = branch(pr, sha, attempt)
                    pulls = self.gh.pages(
                        "/pulls", state="all", head="mimukodik:" + name
                    )
                    matches = [
                        p
                        for p in pulls
                        if p["head"]["ref"] == name and p.get("html_url")
                    ]
                    if matches:
                        target_url = matches[0]["html_url"]
            if target_url or terminal.get("target_url"):
                status["target_url"] = target_url or terminal["target_url"]
            await fenced()
            statuses = self.gh.pages(f"/commits/{sha}/statuses")
            if not any(all(s.get(k) == v for k, v in status.items()) for s in statuses):
                await fenced()
                self.gh.request("POST", ROOT + f"/statuses/{sha}", json=status)
            for attempt in range(3):
                name = branch(pr, sha, attempt)
                pulls = self.gh.pages("/pulls", state="all", head="mimukodik:" + name)
                for pull in pulls:
                    if pull["head"]["ref"] == name and pull["state"] != "closed":
                        await fenced()
                        self.gh.request(
                            "PATCH",
                            ROOT + f"/pulls/{pull['number']}",
                            json={"state": "closed"},
                        )
                if self.lookup("/git/ref/heads/" + name):
                    await fenced()
                    self.gh.request("DELETE", ROOT + "/git/refs/heads/" + name)
            for _ in range(100):
                old = await fenced()
                record = normalized(old)
                record["holder"] = None
                if terminal.get("outcome") == Outcome.RED.value:
                    record["finished"][str(pr)] = sha
                record["last_recovery"] = {
                    "token": token,
                    "result": {"success": success, "reason": reason},
                }
                if await self.ctx.kv_put(
                    KEY, record, expected=old, notify_slot="agent-native"
                ):
                    return {"success": success, "reason": reason}
            raise Stop("recovery release contention")

        return await self.step("recover", recovery)

    async def wait(self, topic, label):
        correlation = f"{self.ctx.task_id}:{self.seq}:{label}"
        await self.step(
            "subscribe", lambda: self.ctx.subscribe_bell(BELL, correlation, [topic])
        )
        return correlation

    async def wake(self, correlation, timeout=60, deadline=None):
        async def wait_once():
            remaining = (
                min(timeout, max(0, deadline - clock()))
                if deadline is not None
                else timeout
            )
            if remaining <= 0:
                return "timeout"
            try:
                await self.ctx.wait_for_event(
                    correlation + ":event", BELL, correlation, timeout=remaining
                )
                return "bell"
            except RuntimeError as exc:
                if "timed out waiting for event" not in str(exc):
                    raise
                return "timeout"

        reason = await self.step("wake", wait_once)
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
                    return old, {"kind": "gone"}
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
            if candidate(pull) and verdict(runs) == "red":
                failed = [
                    r
                    for r in latest_runs(runs)
                    if r["status"] == "completed"
                    and r["conclusion"]
                    not in {"success", "neutral", "skipped", "cancelled"}
                ]
                raise Stop(
                    "member red: " + ", ".join(str(r["id"]) for r in failed),
                    target_url=failed[0].get("html_url"),
                )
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

            try:
                train = await self.api(
                    "POST",
                    "/pulls",
                    reconcile=existing_pull,
                    json={
                        "head": name,
                        "base": "main",
                        "draft": True,
                        "title": f"Merge train: #{pr}",
                        "body": f"Merge train of #{pr} on main {base}. Do not merge this PR.\n\n- #{pr} at {sha}: prefix tree {tree}\n\nWorkflow task: {self.ctx.task_id}",
                    },
                )
            except GitHubError as exc:
                if exc.status and exc.status < 500:
                    raise
                found, train = await self.step("reconcile-train-open", existing_pull)
                if not found:
                    raise

        return {
            "base": base,
            "tip": tip,
            "tree": tree,
            "pr": train["number"],
            "branch": name,
            "html_url": train["html_url"],
        }

    async def rerun_once(self, run):
        async def dispatch():
            key = f"{run['id']}:{run.get('run_attempt', 1)}"
            for _ in range(100):
                old = await self.ctx.kv_get(KEY)
                record = normalized(old)
                holder = record["holder"] or {}
                if holder.get("task_id") != self.ctx.task_id:
                    raise Stop("lane lost")
                intents = holder.setdefault("reruns", {})
                if key in intents:
                    current = self.lookup(f"/actions/runs/{run['id']}")
                    return (
                        "advanced"
                        if current["run_attempt"] > run.get("run_attempt", 1)
                        else "uncertain"
                    )
                intents[key] = {"attempt": run.get("run_attempt", 1), "state": "intent"}
                if await self.ctx.kv_put(
                    KEY, record, expected=old, notify_slot="agent-native"
                ):
                    break
            else:
                raise Stop("rerun intent contention")
            try:
                self.gh.request("POST", ROOT + f"/actions/runs/{run['id']}/rerun")
            except GitHubError as exc:
                if exc.status and exc.status < 500:
                    raise Stop("rerun refused: " + str(exc))
                return "uncertain"
            return "sent"

        return await self.step("rerun-once", dispatch)

    async def test(self, train):
        deadline = await self.now() + 3600
        rerun = False
        rerun_attempts = {}
        while True:
            correlation = await self.wait(
                {"kind": "github_ci", "repository": REPO, "head_sha": train["tip"]},
                "ci",
            )

            def observe():
                if clock() >= deadline:
                    return {"now": clock(), "runs": []}
                runs = self.gh.runs(train["tip"], True)
                return {"now": clock(), "runs": runs}

            observed = await self.step("observe-ci", observe)
            if observed["now"] >= deadline:
                raise Stop(
                    "rerun uncertain: attempt did not advance"
                    if rerun_attempts
                    else "CI did not finish"
                )
            runs = observed["runs"]
            current = latest_runs(runs)
            fresh = all(
                next((r.get("run_attempt", 1) for r in current if r["id"] == rid), 0)
                > attempt
                for rid, attempt in rerun_attempts.items()
            )
            if fresh:
                rerun_attempts = {}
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
                    ),
                    Outcome.RED,
                    next(
                        (
                            r.get("html_url")
                            for r in current
                            if r["status"] == "completed"
                            and r["conclusion"]
                            not in {"success", "neutral", "skipped", "cancelled"}
                        ),
                        None,
                    ),
                )
            if state == "cancelled":
                if rerun:
                    raise Stop("cancelled twice")
                rerun = True
                for run in current:
                    if run["conclusion"] == "cancelled":
                        rerun_attempts[run["id"]] = run.get("run_attempt", 1)
                        await self.rerun_once(run)
            await self.wake(
                correlation,
                timeout=min(60, deadline - observed["now"]),
                deadline=deadline,
            )

    async def merge_attempt(self, pr, sha, train):
        async def attempt():
            current = self.gh.pull(pr)
            if current.get("merged") and current.get("merge_commit_sha"):
                return {"kind": "landed", "sha": current["merge_commit_sha"]}
            record = await self.ctx.kv_get(KEY)
            holder = (record or {}).get("holder") or {}
            if (
                holder.get("task_id") != self.ctx.task_id
                or holder.get("state") != "running"
            ):
                raise Stop("lane lost")
            main = self.lookup("/git/ref/heads/main")["object"]["sha"]
            if main != train["base"]:
                return {"kind": "rebuild"}
            if current["head"]["sha"] != sha:
                raise Stop("head moved, re-queue")
            member_runs = self.gh.runs(sha)
            if not eligible(current, member_runs):
                raise Stop("member not eligible")
            train_pull = self.gh.pull(train["pr"])
            if train_pull["head"]["sha"] != train["tip"]:
                raise Stop("train head moved")
            train_runs = self.gh.runs(train["tip"], True)
            state = verdict(train_runs)
            if state != "green":
                raise Stop(
                    "train no longer green",
                    Outcome.RED if state == "red" else Outcome.RETRYABLE,
                )
            if uncovered_gates(member_runs, train_runs):
                raise Stop("uncovered gate before land")
            settings = self.gh.request("GET", ROOT)
            commits = self.gh.pages(f"/pulls/{pr}/commits")
            if skip_markers(settings, current, commits):
                raise Stop("skip marker in squash text")
            wake = image_wake(datetime.fromtimestamp(clock(), timezone.utc))
            if wake:
                return {"kind": "wait", "until": wake.isoformat()}
            try:
                answer = self.gh.request(
                    "PUT",
                    ROOT + f"/pulls/{pr}/merge",
                    json={"sha": sha, "merge_method": "squash"},
                )
                if answer.get("merged"):
                    return {"kind": "landed", "sha": answer["sha"]}
                error, status = answer.get("message", "not merged"), 405
            except GitHubError as exc:
                error, status = str(exc), exc.status
            after = self.gh.pull(pr)
            if after.get("merged") and after.get("merge_commit_sha"):
                return {"kind": "landed", "sha": after["merge_commit_sha"]}
            if status and status < 500:
                raise Stop("merge refused: " + error)
            return {"kind": "retry", "error": error}

        return await self.step("merge-attempt", attempt)

    async def land(self, pr, sha, train):
        writes = 0
        while writes < 6:
            answer = await self.merge_attempt(pr, sha, train)
            if answer["kind"] == "landed":
                return answer["sha"]
            if answer["kind"] == "rebuild":
                return None
            if answer["kind"] == "wait":
                name = f"mq:image:{train['tip']}:{self.seq}"
                await self.step(
                    "image-window",
                    lambda: self.ctx.sleep_until(
                        name, datetime.fromisoformat(answer["until"])
                    ),
                )
                continue
            writes += 1
            if writes < 6:
                await self.step(
                    "merge-backoff",
                    lambda: self.ctx.sleep(f"mq:merge:{writes}", 5 * writes),
                )
        raise Stop("merge refused: retries exhausted")

    async def release(self, pr, sha, outcome: Outcome):
        async def change(old):
            if (old["holder"] or {}).get("task_id") != self.ctx.task_id:
                return old, False
            old["holder"] = None
            old["fifo"] = [
                e for e in old["fifo"] if (e["pr"], e["head_sha"]) != (pr, sha)
            ]
            if outcome is Outcome.RED:
                old["finished"][str(pr)] = sha
            return old, True

        await self.cas("release", change)

    async def run(self, params):
        if params.get("repo", REPO) != REPO:
            raise ValueError("agent-native only")
        if not params.get("pr"):
            return await self.tick()
        pr, sha = params["pr"], params["head_sha"]
        claim = await self.claim(pr, sha, params.get("reservation"))
        if claim["kind"] != "owned":
            return {"reason": "not FIFO head"}
        reason, success = "unexpected failure", False
        outcome = Outcome.RETRYABLE
        train, target_url = None, None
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

                async def save_train(old):
                    if (old["holder"] or {}).get("task_id") != self.ctx.task_id:
                        raise Stop("lane lost")
                    old["holder"]["train"] = train
                    return old, None

                await self.cas("save-train", save_train)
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
                    outcome = Outcome.LANDED
                    break
                await self.clean_branch(train["branch"])
            else:
                raise Stop("main kept moving")
        except Stop as exc:
            reason, outcome, target_url = str(exc), exc.outcome, exc.target_url
        except (GitHubError, ValueError) as exc:
            reason = str(exc)
        except Exception as exc:
            reason = f"unexpected failure: {type(exc).__name__}: {exc}"
            errors.append(reason)

        target_url = (train or {}).get("html_url") or target_url

        async def save_outcome(old):
            if (old["holder"] or {}).get("task_id") == self.ctx.task_id:
                old["holder"]["result"] = {
                    "outcome": outcome.value,
                    "success": success,
                    "reason": reason,
                    "target_url": target_url,
                }
            return old, None

        await self.cas("save-outcome", save_outcome)
        if reason.startswith("STOP:"):
            self.ctx.log("merge_queue_stop", level="error", reason=reason)
        try:
            status = {
                "context": "merge-queue",
                "state": "success" if success else "failure",
                "description": " ".join(reason.split())[:140],
            }

            if target_url:
                status["target_url"] = target_url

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
        await self.release(pr, sha, outcome)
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
