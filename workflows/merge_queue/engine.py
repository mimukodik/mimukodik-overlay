"""Checkpointed queue orchestration over one notified CAS record."""

from datetime import datetime, timezone
import inspect

from workflows.merge_queue.github import GitHub, GitHubError, REPO, ROOT
from workflows.merge_queue.logic import (
    branch,
    candidate,
    eligible,
    entrant,
    green_completed,
    image_wake,
    input_digest,
    latest_runs,
    normalized,
    refresh,
    select,
    skip_markers,
    train_event,
    uncovered_gates,
    verdict,
)

from workflows.merge_queue.domain import (
    HEAD_RETIRED,
    Disposition,
    Tag,
    PublicationError,
    Stop,
    PendingVerification,
    CompletionError,
)
from workflows.merge_queue.effects import Journal, plan_for

KEY = "slots:agent-native"
BELL = "merge-queue-bell"


def clock():
    return datetime.now(timezone.utc).timestamp()


class Queue:
    def __init__(self, ctx, github):
        self.ctx = ctx
        self.gh = github
        self.seq = 0
        self.journal = Journal(ctx, github)

    async def step(self, label, fn):
        self.seq += 1

        async def run():
            try:
                value = fn()
                value = await value if inspect.isawaitable(value) else value
                return {"value": value}
            except PublicationError:
                raise
            except GitHubError as exc:
                return {"error": str(exc), "kind": "github", "status": exc.status}
            except Stop as exc:
                return {
                    "error": str(exc),
                    "kind": "stop",
                    "terminal": exc.terminal.record(),
                }
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}", "kind": "unexpected"}

        answer = await self.ctx.step(f"mq:{self.seq}:{label}", run)
        if "error" in answer:
            if answer["kind"] == "github":
                raise GitHubError(answer["status"], answer["error"])
            if answer["kind"] == "stop":
                if answer["terminal"]["tag"] == Tag.UNCERTAIN.value:
                    raise PendingVerification(answer["error"])
                raise Stop(
                    answer["error"],
                    Tag(answer["terminal"]["tag"]),
                    answer["terminal"].get("target_url"),
                )
            raise RuntimeError(answer["error"])
        return answer["value"]

    async def now(self):
        return await self.step("clock", clock)

    async def api(self, method, path, pins=None, **kwargs):
        async def call():
            if method != "GET":
                plan = plan_for(method, path, kwargs.get("json", {}), pins)
                return await self.journal.execute(plan)
            return self.gh.request(method, ROOT + path, **kwargs)

        return await self.step(f"{method}:{path}", call)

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
        pulls = await self.step(
            "/pulls",
            lambda: [
                entrant(pull)
                for pull in self.gh.pages("/pulls", state="open", base="main")
                if candidate(pull)
            ],
        )
        record = normalized(await self.ctx.kv_get(KEY))
        candidates = []
        for pull in pulls:
            if not candidate(pull):
                continue
            runs = await self.runs(pull["head"]["sha"])
            if eligible(pull, runs):
                digest = None
                if str(pull["number"]) in record.get("deferred", {}):
                    current = await self.pull(pull["number"])
                    settings = await self.api("GET", "")
                    digest = input_digest(current, settings)
                candidates.append(
                    {
                        "pr": pull["number"],
                        "head_sha": pull["head"]["sha"],
                        "green_at": green_completed(runs),
                        "digest": digest,
                    }
                )
        now = await self.now()

        async def change(old):
            new = refresh(old, candidates, now)
            holder = new["holder"]
            start = holder if holder and (old["holder"] != holder) else None
            if holder and holder.get("task_id"):
                status = await self.ctx.run_status(holder["task_id"])
                if holder["state"] == "stopped" or not status["active"]:
                    holder["state"] = "stopped"
                    if not new.get("terminal"):
                        new["terminal"] = {
                            "task_id": holder["task_id"],
                            **self.dead_stop(holder).record(),
                        }
                    return new, {"stopped": holder}
            return new, start

        holder = await self.cas("tick", change)
        if holder and holder.get("stopped"):
            dead = holder["stopped"]
            terminal = self.dead_stop(dead)
            self.ctx.log(
                "merge_queue_stop",
                level="error",
                task_id=dead["task_id"],
                reason=terminal.text,
            )
            journal = Journal(self.ctx, self.gh, stopped_task=dead["task_id"])
            await self.step(
                "dead-status",
                lambda: journal.execute(
                    plan_for(
                        "POST",
                        f"/statuses/{dead['head_sha']}",
                        terminal.status((dead.get("train") or {}).get("html_url")),
                    )
                ),
            )
            return {"started": False, "stopped": dead["task_id"]}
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

    def dead_stop(self, holder):
        return Disposition(
            Tag.STOP, f"STOP: queue run {holder['task_id']} died, needs a human"
        )

    async def release_stop(self, task_id):
        async def release(old):
            holder = old["holder"] or {}
            if holder.get("task_id") != task_id or holder.get("state") != "stopped":
                raise Stop("release refused: task is not the current STOPped holder")
            if (await self.ctx.run_status(task_id))["active"]:
                raise Stop("release refused: holder is still active")
            old["holder"] = None
            return old, {"released": task_id}

        released = await self.cas("release-stop", release)
        await self.next_tick()
        return released

    async def next_tick(self):
        try:
            await self.ctx.start_workflow(
                "merge_queue",
                {},
                idempotency_key=f"merge-queue:after:{self.ctx.task_id}",
            )
        except Exception as exc:
            self.ctx.log(
                "merge_queue_next_tick",
                level="error",
                error=f"{type(exc).__name__}: {exc}",
            )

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
                selected = select(old, clock())
                if not selected or (selected[0]["pr"], selected[0]["head_sha"]) != (
                    pr,
                    sha,
                ):
                    return old, {"kind": "gone"}
                if holder and holder.get("task_id") == self.ctx.task_id:
                    return old, {"kind": "owned"}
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
                old["holder"] = {
                    **(holder or {}),
                    "pr": pr,
                    "head_sha": sha,
                    "since": reservation,
                    "state": "running",
                    "task_id": self.ctx.task_id,
                }
                old["terminal"] = None
                old["errors"] = []
                return old, {"kind": "owned"}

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
        try:
            pulls = await self.pages("/pulls", state="all", head="mimukodik:" + name)
        except Exception as exc:
            pulls = []
            errors.append("list: " + str(exc))
        for pull in pulls:
            if pull["head"]["ref"] == name and pull["state"] != "closed":
                try:
                    await self.api(
                        "PATCH", f"/pulls/{pull['number']}", json={"state": "closed"}
                    )
                except Exception as exc:
                    errors.append("close: " + str(exc))
        try:
            await self.api("DELETE", "/git/refs/heads/" + name)
        except Exception as exc:
            errors.append("delete: " + str(exc))
        if errors:
            raise CompletionError(errors)

    async def remember_inputs(self, pull, settings=None):
        settings = settings or self.gh.request("GET", ROOT)
        value = {
            "head_sha": pull["head"]["sha"],
            "digest": input_digest(pull, settings),
            "at": clock(),
        }
        await self.journal.change(
            lambda holder: holder.setdefault("inputs", {}).update(
                {str(pull["number"]): value}
            )
        )

    async def check(self, pr, sha):
        pull = await self.pull(pr)
        await self.remember_inputs(pull)
        if pull.get("merged"):
            raise Stop(
                f"merged outside queue; queue did not verify {pull.get('merge_commit_sha')}",
                Tag.MERGED_OUTSIDE,
            )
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
            raise Stop("member not eligible", Tag.WITHDRAWN)
        settings = await self.api("GET", "")
        commits = await self.pages(f"/pulls/{pr}/commits")
        if skip_markers(settings, pull, commits):
            raise Stop("skip marker in squash text", Tag.WITHDRAWN)
        return runs

    async def build(self, pr, sha, attempt):
        name = branch(pr, sha, attempt)
        base = (await self.api("GET", "/git/ref/heads/main"))["object"]["sha"]
        await self.api(
            "POST", "/git/refs", json={"ref": "refs/heads/" + name, "sha": base}
        )
        merged = await self.api(
            "POST",
            "/merges",
            pins={"base": base},
            json={
                "base": name,
                "head": sha,
                "commit_message": f"Merge train: #{pr} at {sha}, to land by squash",
            },
        )
        if not merged:
            raise Stop("train merge produced no commit")
        tip, tree = merged["sha"], merged["commit"]["tree"]["sha"]
        train = await self.api(
            "POST",
            "/pulls",
            json={
                "head": name,
                "base": "main",
                "draft": True,
                "title": f"Merge train: #{pr}",
                "body": f"Merge train of #{pr} on main {base}. Do not merge this PR.\n\n- #{pr} at {sha}: prefix tree {tree}\n\nWorkflow task: {self.ctx.task_id}",
            },
        )
        return {
            "base": base,
            "tip": tip,
            "tree": tree,
            "pr": train["number"],
            "branch": name,
            "html_url": train["html_url"],
        }

    async def rerun_once(self, run):
        answer = await self.api(
            "POST",
            f"/actions/runs/{run['id']}/rerun",
            pins={"attempt": run.get("run_attempt", 1)},
        )
        return (
            "uncertain"
            if isinstance(answer, dict) and answer.get("uncertain")
            else "sent"
        )

    async def test(self, train):
        deadline = await self.now() + 3600
        rerun = False
        rerun_attempts = {}
        while True:
            correlation = await self.wait(
                {"kind": "github_ci", "repository": REPO, "head_sha": train["tip"]},
                "ci",
            )

            async def observe():
                if clock() >= deadline:
                    return {"now": clock(), "runs": []}
                runs = self.gh.runs(train["tip"], True)
                if clock() < deadline and verdict(runs) == "red":
                    await self.journal.finish(
                        Disposition(
                            Tag.RED,
                            "train red: "
                            + ", ".join(
                                str(r["id"])
                                for r in latest_runs(runs)
                                if r["conclusion"]
                                not in {"success", "neutral", "skipped"}
                            ),
                        )
                    )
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
                    Tag.RED,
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
            await self.journal.read()
            prior = await self.journal.squashes()
            if prior:
                return {"kind": "landed", "sha": prior["sha"]}
            current = self.gh.pull(pr)
            await self.remember_inputs(current)
            if current.get("merged"):
                own_intents = [
                    i
                    for i in (await self.journal.read()).get("intents", {}).values()
                    if i["kind"] == "squash"
                ]
                if own_intents:
                    intent = own_intents[-1]
                    await self.journal.verify(
                        intent["key"], current["merge_commit_sha"], intent["pins"]
                    )
                    return {"kind": "landed", "sha": current["merge_commit_sha"]}
                raise Stop(
                    f"merged outside queue; queue did not verify {current.get('merge_commit_sha')}",
                    Tag.MERGED_OUTSIDE,
                )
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
                raise Stop("member not eligible", Tag.WITHDRAWN)
            train_pull = self.gh.pull(train["pr"])
            if train_pull["head"]["sha"] != train["tip"]:
                raise Stop("train head moved")
            train_runs = self.gh.runs(train["tip"], True)
            state = verdict(train_runs)
            if state != "green":
                raise Stop(
                    "train no longer green",
                    Tag.RED if state == "red" else Tag.REFUSED,
                )
            if uncovered_gates(member_runs, train_runs):
                raise Stop("uncovered gate before land")
            settings = self.gh.request("GET", ROOT)
            commits = self.gh.pages(f"/pulls/{pr}/commits")
            if skip_markers(settings, current, commits):
                raise Stop("skip marker in squash text", Tag.WITHDRAWN)
            wake = image_wake(datetime.fromtimestamp(clock(), timezone.utc))
            if wake:
                return {"kind": "wait", "until": wake.isoformat()}
            plan = await self.journal.squash_plan(pr, sha, train)
            answer = await self.journal.execute(plan)
            if answer.get("merged"):
                return {"kind": "landed", "sha": answer["sha"]}
            status = answer.get("status", 0)
            if status and status < 500:
                raise Stop("merge refused: " + answer.get("message", "not merged"))
            return {"kind": "retry", "error": answer.get("message", "uncertain")}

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

    async def complete(self, pr, sha, terminal, train, errors=()):
        record = await self.ctx.kv_get(KEY)
        stored = self.journal.terminal(record)
        holder = (record or {}).get("holder")
        if not holder:
            if not stored:
                raise Stop("lane lost")
            if stored.tag in HEAD_RETIRED:
                await self.next_tick()
            return self.completed(record, stored, replay=True)
        if holder.get("task_id") != self.ctx.task_id:
            return terminal.response()
        if not stored or stored.tag is Tag.UNCERTAIN:
            try:
                if await self.journal.squashes():
                    stored = self.journal.terminal(await self.ctx.kv_get(KEY))
                elif stored and stored.tag is Tag.UNCERTAIN:
                    terminal = Disposition(
                        Tag.REFUSED, "uncertain squash resolved: not merged"
                    )
                    stored = None
            except Stop as exc:
                terminal = exc.terminal
        terminal = await self.journal.finish(
            stored or terminal, resolved=True, errors=errors
        )
        if terminal.tag in {Tag.STOP, Tag.UNCERTAIN}:
            self.ctx.log("merge_queue_stop", level="error", reason=terminal.text)
        errors = list((await self.ctx.kv_get(KEY)).get("errors", []))
        try:
            await self.api(
                "POST",
                f"/statuses/{sha}",
                json=terminal.status((train or {}).get("html_url")),
            )
        except Exception as exc:
            errors.append("status: " + str(exc))
        if terminal.tag is Tag.UNCERTAIN:
            if errors:
                self.ctx.log("merge_queue_errors", level="error", errors=errors)
            raise PendingVerification(terminal.text)
        for attempt in range(3):
            try:
                await self.clean_branch(branch(pr, sha, attempt))
            except Exception as exc:
                errors.append("cleanup: " + str(exc))
        for _ in range(100):
            old = await self.ctx.kv_get(KEY)
            self.journal.target(old)
            new = normalized(old)
            new["holder"] = None
            new["fifo"] = [
                e for e in new["fifo"] if (e["pr"], e["head_sha"]) != (pr, sha)
            ]
            if terminal.tag in {Tag.REFUSED, Tag.WITHDRAWN}:
                value = old["holder"].get("inputs", {}).get(str(pr))
                if value:
                    new.setdefault("deferred", {})[str(pr)] = value
            if terminal.tag is Tag.RED:
                new["finished"][str(pr)] = sha
            new["errors"] = list(dict.fromkeys(errors))
            if await self.ctx.kv_put(
                KEY, new, expected=old, notify_slot="agent-native"
            ):
                if terminal.tag in HEAD_RETIRED:
                    await self.next_tick()
                return self.completed(new, terminal)
        raise Stop("completion release contention")

    def completed(self, record, terminal, *, replay=False):
        if record.get("errors"):
            self.ctx.log("merge_queue_errors", level="error", errors=record["errors"])
            if not replay:
                raise CompletionError(record["errors"])
        return terminal.response()

    async def run(self, params):
        if params.get("repo", REPO) != REPO:
            raise ValueError("agent-native only")
        if "release_stop" in params:
            return await self.release_stop(params["release_stop"])
        if train_event(params.get("webhook")):
            return {"reason": "merge train event"}
        if not params.get("pr"):
            return await self.tick()
        pr, sha = params["pr"], params["head_sha"]
        record = await self.ctx.kv_get(KEY)
        terminal = self.journal.terminal(record)
        holder = (record or {}).get("holder")
        if terminal and (not holder or holder.get("task_id") == self.ctx.task_id):
            if holder and holder["state"] == "stopped":
                return self.dead_stop(holder).response()
            return await self.complete(pr, sha, terminal, (holder or {}).get("train"))
        claim = await self.claim(pr, sha, params.get("reservation"))
        if claim["kind"] != "owned":
            return {"reason": "not FIFO head"}
        train = None
        errors = []
        try:
            train = (await self.journal.read()).get("train")
            held = await self.journal.read()
            if not any(
                i["kind"] == "squash" for i in held.get("intents", {}).values()
            ) and self.gh.pull(pr).get("merged"):
                raise Stop(
                    "merged outside queue; queue did not verify it", Tag.MERGED_OUTSIDE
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
                    terminal = Disposition(Tag.LANDED, f"landed {landed}")
                    break
                await self.clean_branch(train["branch"])
            else:
                raise Stop("main kept moving")
        except PublicationError:
            raise
        except Stop as exc:
            terminal = exc.terminal
        except GitHubError as exc:
            terminal = Disposition(Tag.REFUSED, str(exc))
        except Exception as exc:
            errors.append("execution: " + str(exc))
            terminal = Disposition(Tag.REFUSED, str(exc))
        return await self.complete(pr, sha, terminal, train, errors)


async def handler(params, ctx):
    github = GitHub()
    try:
        return await Queue(ctx, github).run(params)
    finally:
        github.http.close()
