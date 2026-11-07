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
    members,
    identity,
    release,
    land_key,
    combined_tree,
    TRAIN_CAP,
    release_tick,
    skip_markers,
    train_event,
    uncovered_gates,
    verdict,
)

from workflows.merge_queue.domain import (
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


class MemberChanged(Stop):
    def __init__(self, member, terminal):
        super().__init__(terminal.text, terminal.tag, terminal.target_url)
        self.member = member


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
                    **(
                        {"member": exc.member} if isinstance(exc, MemberChanged) else {}
                    ),
                }
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}", "kind": "unexpected"}

        answer = await self.ctx.step(f"mq:{self.seq}:{label}", run)
        if "error" in answer:
            if answer["kind"] == "github":
                raise GitHubError(answer["status"], answer["error"])
            if answer["kind"] == "stop":
                if "member" in answer:
                    raise MemberChanged(
                        answer["member"], Disposition.load(answer["terminal"])
                    )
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
                    digest = input_digest(current, settings, runs)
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
            for member in members(dead):
                await self.step(
                    "dead-status",
                    lambda member=member: journal.execute(
                        plan_for(
                            "POST",
                            f"/statuses/{member['head_sha']}",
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
                        "members": members(holder),
                        "reservation": holder["since"],
                    },
                    idempotency_key=land_key(holder),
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

    async def claim(self, chosen, reservation):
        while True:
            correlation = await self.wait(
                {"kind": "slot", "tracker": "agent-native"}, "slot"
            )

            async def change(old):
                holder = old["holder"]
                if holder and holder.get("task_id") == self.ctx.task_id:
                    return old, {
                        "kind": "owned" if holder["state"] == "running" else "gone"
                    }
                selected = select(old, clock())
                if (
                    not selected
                    or members({"members": selected})[: len(chosen)] != chosen
                ):
                    return old, {"kind": "gone"}
                if holder and holder.get("task_id"):
                    status = await self.ctx.run_status(holder["task_id"])
                    if status["active"]:
                        return old, {"kind": "wait"}
                    return old, {"kind": "gone"}
                elif holder and (members(holder), holder["since"]) != (
                    chosen,
                    reservation,
                ):
                    return old, {"kind": "gone"}
                old["holder"] = {
                    **(holder or {}),
                    "members": chosen,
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

    async def remember_inputs(self, pull, settings=None, runs=None):
        settings = settings or self.gh.request("GET", ROOT)
        runs = self.gh.runs(pull["head"]["sha"]) if runs is None else runs
        value = {
            "head_sha": pull["head"]["sha"],
            "digest": input_digest(pull, settings, runs),
            "at": clock(),
            "eligible": eligible(pull, runs),
        }
        await self.journal.change(
            lambda holder: holder.setdefault("inputs", {}).update(
                {str(pull["number"]): value}
            )
        )

    async def check(self, pr, sha):
        pull = await self.pull(pr)
        if pull.get("merged"):
            raise Stop(
                f"merged outside queue; queue did not verify {pull.get('merge_commit_sha')}",
                Tag.MERGED_OUTSIDE,
            )
        runs = await self.runs(sha)
        await self.remember_inputs(pull, runs=runs)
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

    async def build(self, chosen, seed, attempt):
        name = branch(seed["pr"], seed["head_sha"], attempt)
        base = (await self.api("GET", "/git/ref/heads/main"))["object"]["sha"]
        held = await self.journal.read()
        for member in chosen:
            if not any(
                i["kind"] == "squash" and i["pins"]["pr"] == member["pr"]
                for i in held.get("intents", {}).values()
            ) and self.gh.pull(member["pr"]).get("merged"):
                raise MemberChanged(
                    member,
                    Disposition(
                        Tag.MERGED_OUTSIDE,
                        "merged outside queue; queue did not verify it",
                    ),
                )
        await self.api(
            "POST", "/git/refs", json={"ref": "refs/heads/" + name, "sha": base}
        )
        merges = []
        tip = base
        for member in chosen:
            try:
                merged = await self.api(
                    "POST",
                    "/merges",
                    pins={"base": tip},
                    json={
                        "base": name,
                        "head": member["head_sha"],
                        "commit_message": f"Merge train: #{member['pr']} at {member['head_sha']}, to land by squash",
                    },
                )
            except GitHubError as exc:
                if exc.status == 409:
                    raise MemberChanged(
                        member,
                        Disposition(
                            Tag.REFUSED if not merges else Tag.RETRY,
                            "merge conflict with main"
                            if not merges
                            else "merge conflict with earlier train members",
                        ),
                    ) from exc
                raise
            if not merged:
                raise Stop("train merge produced no commit")
            tip = merged["sha"]
            merges.append(merged)
        combined = combined_tree(chosen, merges)
        prefix = combined["members"]
        lines = "\n".join(
            f"- #{m['pr']} at {m['head_sha']}: prefix tree {m['tree']}" for m in prefix
        )
        title = ", ".join(f"#{m['pr']}" for m in prefix)
        train = await self.api(
            "POST",
            "/pulls",
            json={
                "head": name,
                "base": "main",
                "draft": True,
                "title": f"Merge train: {title}",
                "body": f"Merge train of {title} on main {base}. Do not merge this PR.\n\n{lines}\n\nWorkflow task: {self.ctx.task_id}",
            },
        )
        return {
            "base": base,
            **combined,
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
                            Tag.BISECT
                            if len(train.get("members", [None])) > 1
                            else Tag.RED,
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
                    Tag.BISECT if len(train.get("members", [None])) > 1 else Tag.RED,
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
            prior = await self.journal.squashes(pr)
            if prior:
                return {"kind": "landed", "sha": prior["sha"]}
            current = self.gh.pull(pr)
            await self.remember_inputs(current)
            if current.get("merged"):
                own_intents = [
                    i
                    for i in (await self.journal.read()).get("intents", {}).values()
                    if i["kind"] == "squash" and i["pins"]["pr"] == pr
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
            if train.get("precheck_members"):
                wake = await self.precheck(train["precheck_members"], train)
                if wake:
                    return {"kind": "wait", "until": wake}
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
            try:
                plan = await self.journal.squash_plan(pr, sha, train)
            except Stop as exc:
                raise MemberChanged({"pr": pr, "head_sha": sha}, exc.terminal) from exc
            answer = await self.journal.execute(plan)
            if answer.get("merged"):
                return {"kind": "landed", "sha": answer["sha"]}
            status = answer.get("status", 0)
            if status and status < 500:
                raise MemberChanged(
                    {"pr": pr, "head_sha": sha},
                    Disposition(
                        Tag.REFUSED,
                        "merge refused: " + answer.get("message", "not merged"),
                    ),
                )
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
        raise MemberChanged(
            {"pr": pr, "head_sha": sha},
            Disposition(Tag.REFUSED, "merge refused: retries exhausted"),
        )

    async def precheck(self, chosen, train):
        await self.journal.read()
        for member in chosen:
            pr, sha = identity(member)
            current = self.gh.pull(pr)
            await self.remember_inputs(current)
            if current.get("merged"):
                if await self.journal.squashes(pr):
                    continue
                raise MemberChanged(
                    member,
                    Disposition(
                        Tag.MERGED_OUTSIDE,
                        "merged outside queue; queue did not verify it",
                    ),
                )
            if current["head"]["sha"] != sha:
                raise MemberChanged(
                    member, Disposition(Tag.REFUSED, "head moved, re-queue")
                )
            runs = self.gh.runs(sha)
            if not eligible(current, runs):
                await self.remember_inputs(current, runs=runs)
                raise MemberChanged(
                    member, Disposition(Tag.WITHDRAWN, "member not eligible")
                )
            if uncovered_gates(runs, self.gh.runs(train["tip"], True)):
                raise MemberChanged(
                    member, Disposition(Tag.REFUSED, "uncovered gate before land")
                )
            settings = self.gh.request("GET", ROOT)
            if skip_markers(settings, current, self.gh.pages(f"/pulls/{pr}/commits")):
                raise MemberChanged(
                    member, Disposition(Tag.WITHDRAWN, "skip marker in squash text")
                )
        if self.gh.pull(train["pr"])["head"]["sha"] != train["tip"]:
            raise Stop("train head moved")
        state = verdict(self.gh.runs(train["tip"], True))
        if state != "green":
            raise Stop(
                "train no longer green",
                Tag.BISECT
                if state == "red" and len(chosen) > 1
                else Tag.RED
                if state == "red"
                else Tag.REFUSED,
            )
        wake = image_wake(datetime.fromtimestamp(clock(), timezone.utc))
        return wake.isoformat() if wake else None

    async def land_train(self, chosen, train):
        while True:
            wake = await self.step("precheck", lambda: self.precheck(chosen, train))
            if not wake:
                break
            await self.step(
                "image-window",
                lambda: self.ctx.sleep_until(
                    f"mq:image:{train['tip']}:{self.seq}", datetime.fromisoformat(wake)
                ),
            )
        parent = train["base"]
        for member in train["members"]:
            pinned = {
                **train,
                "base": parent,
                "tree": member["tree"],
                "precheck_members": chosen if parent == train["base"] else None,
            }
            try:
                landed = await self.land(member["pr"], member["head_sha"], pinned)
            except MemberChanged as exc:
                if parent == train["base"]:
                    raise
                await self.journal.finish(exc.terminal, pr=exc.member["pr"])
                raise Stop(
                    "landing stopped; remaining members await next tick", Tag.RETRY
                ) from exc
            except Stop as exc:
                if parent == train["base"]:
                    if exc.terminal.tag not in {Tag.STOP, Tag.UNCERTAIN}:
                        raise
                await self.journal.finish(exc.terminal, pr=member["pr"])
                raise Stop(
                    "landing stopped; remaining members await next tick", Tag.RETRY
                ) from exc
            if not landed:
                if parent == train["base"]:
                    return False
                raise Stop("main moved outside queue during landing", Tag.RETRY)
            parent = landed
        return True

    async def complete(self, chosen, terminal, train, errors=()):
        record = await self.ctx.kv_get(KEY)
        stored = self.journal.terminal(record)
        holder = (record or {}).get("holder")
        if not holder:
            if not stored:
                raise Stop("lane lost")
            if release_tick(record):
                await self.next_tick()
            return self.completed(record, stored, replay=True)
        if holder.get("task_id") != self.ctx.task_id:
            return terminal.response()
        # Reconcile each pending own squash before releasing any train evidence.
        try:
            for member in chosen:
                await self.journal.squashes(member["pr"])
            if stored and stored.tag is Tag.UNCERTAIN:
                terminal = Disposition(
                    Tag.REFUSED, "uncertain squash resolved: not merged"
                )
        except Stop as exc:
            terminal = exc.terminal
            if terminal.tag is Tag.UNCERTAIN:
                # Only the member with the unresolved squash is uncertain. The
                # unattempted suffix must remain queued without a false deferral.
                await self.journal.finish(
                    Disposition(Tag.RETRY, "waiting for member verification")
                )
        terminal = await self.journal.finish(terminal, resolved=True, errors=errors)
        record = await self.ctx.kv_get(KEY)
        outcomes = self.journal.outcomes(record)
        if terminal.tag in {Tag.STOP, Tag.UNCERTAIN}:
            self.ctx.log("merge_queue_stop", level="error", reason=terminal.text)
        errors = list(record.get("errors", []))
        for member in outcomes:
            try:
                await self.api(
                    "POST",
                    f"/statuses/{member['head_sha']}",
                    json=Disposition.load(member).status((train or {}).get("html_url")),
                )
            except Exception as exc:
                errors.append("status: " + str(exc))
        if any(m["tag"] == "uncertain" for m in outcomes):
            raise PendingVerification(terminal.text)
        # A verified bad landing follows v1's terminal STOP completion; dead-holder
        # STOP and unresolved verification continue to hold the entire lane.
        names = {branch(chosen[0]["pr"], chosen[0]["head_sha"], n) for n in range(3)}
        names.update(
            i["payload"]["ref"].removeprefix("refs/heads/")
            for i in (await self.journal.read()).get("intents", {}).values()
            if i["kind"] == "ref"
        )
        for name in sorted(names):
            try:
                await self.clean_branch(name)
            except Exception as exc:
                errors.append("cleanup: " + str(exc))
        for _ in range(100):
            old = await self.ctx.kv_get(KEY)
            self.journal.target(old)
            new = release(old, outcomes, (train or {}).get("members", chosen))
            new["errors"] = list(dict.fromkeys(errors))
            if await self.ctx.kv_put(
                KEY, new, expected=old, notify_slot="agent-native"
            ):
                if release_tick(new):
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
        if not params.get("pr") and "members" not in params:
            return await self.tick()
        chosen = members(params)
        if (
            not chosen
            or len(chosen) > TRAIN_CAP
            or len({m["pr"] for m in chosen}) != len(chosen)
        ):
            raise ValueError("one to four distinct train members required")
        record = await self.ctx.kv_get(KEY)
        terminal = self.journal.terminal(record)
        holder = (record or {}).get("holder")
        outcomes = self.journal.outcomes(record)
        if (
            holder
            and holder.get("task_id") == self.ctx.task_id
            and holder["state"] == "stopped"
        ):
            return self.dead_stop(holder).response()
        complete = len(outcomes) == len(chosen)
        if (
            terminal
            and (not holder or holder.get("task_id") == self.ctx.task_id)
            and (not holder or complete)
        ):
            if holder and holder["state"] == "stopped":
                return self.dead_stop(holder).response()
            return await self.complete(chosen, terminal, (holder or {}).get("train"))
        claim = await self.claim(chosen, params.get("reservation"))
        if claim["kind"] != "owned":
            return {"reason": "not FIFO head"}
        train = None
        errors = []
        try:
            active = list(chosen)
            for attempt in range(3):
                # Checkpoints replay this loop in the original order. Only own squash
                # intents, never cached reads, authorize recognising an own landing.
                remaining = []
                for member in active:
                    try:
                        await self.check(member["pr"], member["head_sha"])
                        remaining.append(member)
                    except Stop as exc:
                        await self.journal.finish(exc.terminal, pr=member["pr"])
                active = remaining
                if not active:
                    break
                await self.owned()
                try:
                    train = await self.build(active, chosen[0], attempt)
                    await self.journal.change(lambda held: held.update(train=train))
                    train_runs = await self.test(train)
                    for member in active:
                        missing = uncovered_gates(
                            await self.runs(member["head_sha"]), train_runs
                        )
                        if missing:
                            raise MemberChanged(
                                member,
                                Disposition(
                                    Tag.REFUSED, "uncovered gate: " + ", ".join(missing)
                                ),
                            )
                    landed = await self.land_train(active, train)
                    if landed:
                        break
                except MemberChanged as exc:
                    await self.journal.finish(exc.terminal, pr=exc.member["pr"])
                    active = [m for m in active if identity(m) != identity(exc.member)]
                    if not active:
                        break
                if train:
                    await self.clean_branch(train["branch"])
            else:
                raise Stop("main kept moving")
            terminal = Disposition(
                Tag.RETRY, "train unchanged; remaining members await next tick"
            )
        except PublicationError:
            raise
        except Stop as exc:
            terminal = exc.terminal
        except GitHubError as exc:
            terminal = Disposition(Tag.REFUSED, str(exc))
        except Exception as exc:
            errors.append("execution: " + str(exc))
            terminal = Disposition(Tag.REFUSED, str(exc))
        return await self.complete(chosen, terminal, train, errors)


async def handler(params, ctx):
    github = GitHub()
    try:
        return await Queue(ctx, github).run(params)
    finally:
        github.http.close()
