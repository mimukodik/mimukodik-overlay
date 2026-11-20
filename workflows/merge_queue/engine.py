"""Checkpointed queue orchestration over one notified CAS record."""

from datetime import datetime, timezone
import inspect

from workflows.merge_queue.github import GitHub, GitHubError, REPO, ROOT
from workflows.merge_queue.logic import (
    branch,
    candidate,
    eligible,
    entrant,
    admission_run,
    entry_missed,
    green_completed,
    github_review_refusals,
    github_review_snapshot,
    image_wake,
    input_digest,
    latest_runs,
    landed_matches,
    normalized,
    refresh,
    select,
    members,
    identity,
    release,
    release_version,
    land_key,
    combined_tree,
    TRAIN_CAP,
    release_tick,
    member_check,
    squash_settings,
    train_event,
    verdict,
)

from workflows.merge_queue.domain import (
    Disposition,
    MemberInputs,
    MemberStage,
    Tag,
    PublicationError,
    Stop,
    PendingVerification,
    CompletionError,
)
from workflows.merge_queue.effects import Journal, plan_for
from workflows.merge_queue.version import QUEUE_VERSION

KEY = "slots:agent-native"
BELL = "merge-queue-bell"
CI_POLL_SECONDS = 180
HOLDER_FALLBACK_SECONDS = 900


def clock():
    return datetime.now(timezone.utc).timestamp()


class MemberChanged(Stop):
    def __init__(self, member, terminal):
        super().__init__(terminal.text, terminal.tag, terminal.target_url)
        self.member = member


class Queue:
    def __init__(self, ctx, github, *, recovery=False):
        self.ctx = ctx
        self.gh = github
        self.seq = 0
        self.checkpoint_prefix = f"mq:{QUEUE_VERSION}" + (":recovery" if recovery else "")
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

        answer = await self.ctx.step(f"{self.checkpoint_prefix}:{self.seq}:{label}", run)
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

    def reviewed_pull(self, pr):
        pull = self.gh.pull(pr)
        reviews = self.gh.pages(f"/pulls/{pr}/reviews")
        return {**pull, "github_reviews": github_review_snapshot(pull, reviews)}

    def admission_inputs(self, pr, runs, settings):
        pull = self.reviewed_pull(pr)
        return {
            "pull": {**entrant(pull), "github_reviews": pull["github_reviews"]},
            "digest": input_digest(pull, settings, runs) if settings is not None else None,
        }

    async def tick(self):
        await self.reconcile_foreign()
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
        review_refused = []
        greened = {}
        settings = None
        for pull in pulls:
            if not candidate(pull):
                continue
            runs = await self.step(
                "runs",
                lambda: [
                    admission_run(run) for run in self.gh.runs(pull["head"]["sha"])
                ],
            )
            # Re-project legacy full-pull checkpoints; old projections fail closed.
            if "review" not in pull:
                pull = entrant(pull)
            if verdict(runs) != "green":
                continue
            pr, sha = pull["number"], pull["head"]["sha"]
            digest = None
            if pull["review"] == "accepted":
                is_deferred = str(pr) in record["deferred"]
                if is_deferred and settings is None:
                    settings = await self.step(
                        "deferred-settings",
                        lambda: squash_settings(self.gh.request("GET", ROOT)),
                    )
                snapshot = await self.step(
                    "admission-inputs",
                    lambda: self.admission_inputs(pr, runs, settings if is_deferred else None),
                )
                pull, digest = snapshot["pull"], snapshot["digest"]
                if pull["head"]["sha"] != sha or not candidate(pull):
                    continue
            refusals = [
                {"reason": "github-review", "reviewer": login, "state": state}
                for login, state in github_review_refusals(pull)
            ]
            if pull["review"] != "accepted":
                refusals.append({"reason": pull["review"]})
            review_refused.extend({"pr": pr, "head_sha": sha, **why} for why in refusals)
            if eligible(pull, runs):
                greened[(pr, sha)] = runs
                candidates.append(
                    {"pr": pr, "head_sha": sha, "green_at": green_completed(runs), "digest": digest}
                )
        now = await self.now()

        async def change(old):
            prior = old["holder"]
            if prior and prior.get("version") != QUEUE_VERSION:
                if prior.get("task_id"):
                    # An active owner or unresolved squash still owns this lane.
                    return old, {"holder": None, "version_release": old.get("version_release")}
                old = release_version(old, QUEUE_VERSION)
            new = refresh(old, candidates, now)
            holder = new["holder"]
            start = None
            if holder and "version" not in holder:
                holder.update(version=QUEUE_VERSION, reserved_by=self.ctx.task_id)
            if (
                holder
                and holder["state"] == "starting"
                and holder.get("reserved_by") == self.ctx.task_id
                and all(identity(member) in greened for member in members(holder))
            ):
                # Also resume a reservation whose CAS committed before dispatch.
                start = holder
            if holder and holder.get("task_id"):
                status = await self.ctx.run_status(holder["task_id"])
                if holder["state"] == "stopped" or not status["active"]:
                    holder["state"] = "stopped"
                    if not new.get("terminal"):
                        new["terminal"] = {
                            "task_id": holder["task_id"],
                            **self.dead_stop(holder).record(),
                        }
                    start = {"stopped": holder}
            return new, {"holder": start, "version_release": new.get("version_release")}

        result = await self.cas("tick", change)
        holder = result["holder"]
        released = result["version_release"]
        version_output = (
            {"version_release": released}
            if released and released["current"] == QUEUE_VERSION
            else {}
        )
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
            return {
                "started": False,
                "stopped": dead["task_id"],
                "entry_workflow_missed": [],
                "review_refused": review_refused,
                **version_output,
            }
        if holder:
            await self.step(
                "start",
                lambda: self.ctx.start_workflow(
                    "merge_queue",
                    {
                        "repo": REPO,
                        "members": members(holder),
                        "reservation": holder["since"],
                        "version": holder["version"],
                    },
                    idempotency_key=land_key(holder),
                ),
            )
        missed = [
            miss
            for member in members(holder or {"members": []})
            if (miss := entry_missed(member, greened[identity(member)], now))
        ]
        for miss in missed:
            self.ctx.log("merge_queue_entry_workflow_missed", **miss)
        return {
            "started": bool(holder),
            "entry_workflow_missed": missed,
            "review_refused": review_refused,
            **version_output,
        }

    async def reconcile_foreign(self):
        """Resolve foreign GitHub effects before allowing another owner to land."""
        for _ in range(100):
            raw = await self.ctx.kv_get(KEY)
            record = normalized(raw)
            holder = record["holder"] or {}
            owner = holder.get("task_id")
            if not owner or holder.get("version") == QUEUE_VERSION:
                return False
            if owner == self.ctx.task_id and holder["state"] == "running":
                break
            if owner != self.ctx.task_id and (await self.ctx.run_status(owner))["active"]:
                return False
            holder.update(task_id=self.ctx.task_id, state="running")
            if (record.get("terminal") or {}).get("task_id") == owner:
                record["terminal"]["task_id"] = self.ctx.task_id
            if await self.ctx.kv_put(KEY, record, expected=raw, notify_slot="agent-native"):
                break
        else:
            raise Stop("version recovery contention")

        # A tick can replay after releasing the holder. Recovery must keep a
        # separate sequence so those cleanup reads never become admission reads.
        recovery = Queue(self.ctx, self.gh, recovery=True)
        try:
            await recovery.complete(
                members(holder),
                Disposition(Tag.RETRY, "queue version changed; re-admit from fresh inputs"),
                holder.get("train"),
                rollover=True,
            )
        except PendingVerification as exc:
            self.ctx.log("merge_queue_stop", level="error", reason=str(exc))
            return False
        return True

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
            for intent in holder.get("intents", {}).values():
                if intent.get("async_requested") and not intent.get("async_failed"):
                    state, value = self.journal.resolution(intent)
                    if state == "landed":
                        pins = intent["pins"]
                        commit = self.lookup("/git/commits/" + value)
                        if not commit or not landed_matches(
                            commit, pins["base"], pins["tree"]
                        ):
                            raise Stop("release refused: asynchronous landing is untested")
                    elif state != "failed":
                        raise Stop(
                            "release refused: asynchronous merge pending or unknown; reconcile it first"
                        )
            if holder.get("version") != QUEUE_VERSION:
                old = release_version(old, QUEUE_VERSION)
            else:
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
        correlation = f"{self.ctx.task_id}:{QUEUE_VERSION}:{self.seq}:{label}"
        await self.step(
            "subscribe", lambda: self.ctx.subscribe_bell(BELL, correlation, [topic])
        )
        return correlation

    async def wake(self, correlation, timeout):
        async def wait_once():
            try:
                await self.ctx.wait_for_event(
                    correlation + ":event", BELL, correlation, timeout=timeout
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
                if holder and holder.get("version") != QUEUE_VERSION:
                    return old, {"kind": "gone"}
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
                        return old, {"kind": "wait", "task_id": holder["task_id"]}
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
                    "version": QUEUE_VERSION,
                }
                old["terminal"] = None
                old["errors"] = []
                return old, {"kind": "owned"}

            result = await self.cas("claim", change)
            if result["kind"] == "wait":
                holder = result["task_id"]
                await self.step(
                    "subscribe",
                    lambda: self.ctx.subscribe_bell(
                        BELL,
                        correlation,
                        [
                            {"kind": "slot", "tracker": "agent-native"},
                            {"kind": "task_end", "task_id": holder},
                        ],
                    ),
                )
                status = await self.step(
                    "holder-status", lambda: self.ctx.run_status(holder)
                )
                if status["active"]:
                    await self.wake(correlation, HOLDER_FALLBACK_SECONDS)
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

    async def remember_inputs(self, inputs):
        value = {
            "head_sha": inputs.pull["head"]["sha"],
            "digest": input_digest(inputs.pull, inputs.settings, inputs.runs),
            "at": clock(),
        }
        await self.journal.change(
            lambda holder: holder.setdefault("inputs", {}).update(
                {str(inputs.pull["number"]): value}
            )
        )

    def member_inputs(self, pr, sha):
        return MemberInputs(
            self.reviewed_pull(pr),
            self.gh.request("GET", ROOT),
            self.gh.runs(sha),
            self.gh.pages(f"/pulls/{pr}/commits"),
        )

    async def checked_member(self, inputs, sha, stage, train_runs=None):
        terminal = member_check(inputs, sha, stage, train_runs)
        await self.remember_inputs(inputs)
        if terminal:
            if stage is MemberStage.INITIAL:
                raise Stop(terminal.text, terminal.tag, terminal.target_url)
            raise MemberChanged(
                {"pr": inputs.pull["number"], "head_sha": sha}, terminal
            )

    async def check(self, pr, sha):
        pull = await self.step(f"GET:/pulls/{pr}", lambda: self.reviewed_pull(pr))
        runs = await self.runs(sha)
        settings = await self.api("GET", "")
        commits = await self.pages(f"/pulls/{pr}/commits")

        async def check_initial():
            inputs = MemberInputs(pull, settings, runs, commits)
            await self.checked_member(inputs, sha, MemberStage.INITIAL)

        # Replaying an early check must leave later refusal inputs intact.
        await self.step("initial-check", check_initial)
        return runs

    def check_train(self, train, pull, runs, count):
        if pull["head"]["sha"] != train["tip"]:
            raise Stop("train head moved")
        state = verdict(runs)
        if state != "green":
            raise Stop(
                "train no longer green",
                Tag.BISECT
                if state == "red" and count > 1
                else Tag.RED
                if state == "red"
                else Tag.REFUSED,
            )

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
            name = f"mq:{QUEUE_VERSION}:ci:{train['tip']}:{self.seq}"

            async def poll():
                remaining = min(CI_POLL_SECONDS, deadline - clock())
                if remaining > 0:
                    await self.ctx.sleep(name, remaining)

            await self.step("ci-poll", poll)

    async def merge_attempt(self, pr, sha, train):
        async def attempt():
            await self.journal.read()
            prior = await self.journal.squashes(pr)
            if prior:
                return {"kind": "landed", "sha": prior["sha"]}
            if train.get("precheck_members"):
                wake = await self.precheck(train["precheck_members"], train)
                if wake:
                    return {"kind": "wait", "until": wake}
            else:
                inputs = self.member_inputs(pr, sha)
                if inputs.pull.get("merged"):
                    own = [
                        i
                        for i in (await self.journal.read()).get("intents", {}).values()
                        if i["kind"] == "squash" and i["pins"]["pr"] == pr
                    ]
                    if own:
                        landed = await self.journal.verify(
                            own[-1]["key"],
                            inputs.pull["merge_commit_sha"],
                            own[-1]["pins"],
                        )
                        return {"kind": "landed", "sha": landed["sha"]}
                train_pull = self.gh.pull(train["pr"])
                train_runs = self.gh.runs(train["tip"], True)
                await self.checked_member(inputs, sha, MemberStage.LAND, train_runs)
                self.check_train(train, train_pull, train_runs, 1)
            await self.journal.read()
            main = self.lookup("/git/ref/heads/main")["object"]["sha"]
            if main != train["base"]:
                return {"kind": "rebuild"}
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
                name = f"mq:{QUEUE_VERSION}:image:{train['tip']}:{self.seq}"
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
                    lambda: self.ctx.sleep(f"mq:{QUEUE_VERSION}:merge:{writes}", 5 * writes),
                )
        raise MemberChanged(
            {"pr": pr, "head_sha": sha},
            Disposition(Tag.REFUSED, "merge refused: retries exhausted"),
        )

    async def precheck(self, chosen, train):
        await self.journal.read()
        snapshots = [
            (member, self.member_inputs(*identity(member))) for member in chosen
        ]
        train_pull = self.gh.pull(train["pr"])
        train_runs = self.gh.runs(train["tip"], True)
        for member, inputs in snapshots:
            pr, sha = identity(member)
            if inputs.pull.get("merged") and await self.journal.squashes(pr):
                continue
            await self.checked_member(inputs, sha, MemberStage.PRECHECK, train_runs)
        self.check_train(train, train_pull, train_runs, len(chosen))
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
                    f"mq:{QUEUE_VERSION}:image:{train['tip']}:{self.seq}", datetime.fromisoformat(wake)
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

    async def complete(self, chosen, terminal, train, errors=(), *, rollover=False):
        record = await self.ctx.kv_get(KEY)
        stored = self.journal.terminal(record)
        holder = (record or {}).get("holder")
        if not holder:
            if not stored:
                raise Stop("lane lost")
            if self.wake_after_release(record):
                await self.next_tick()
            return self.completed(record, stored, replay=True)
        if holder.get("task_id") != self.ctx.task_id:
            return terminal.response()
        # Reconcile each pending own squash before releasing any train evidence.
        try:
            for member in chosen:
                try:
                    await self.journal.squashes(member["pr"])
                except Stop as exc:
                    if not rollover or exc.terminal.tag is not Tag.STOP:
                        raise
                    terminal = exc.terminal
            if stored and stored.tag is Tag.UNCERTAIN:
                terminal = Disposition(
                    Tag.REFUSED, "uncertain squash resolved: not merged"
                )
        except Stop as exc:
            terminal = exc.terminal
            if terminal.tag is Tag.UNCERTAIN:
                if rollover:
                    raise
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
            if rollover:
                if errors:
                    raise CompletionError(errors)
                new = release_version(old, QUEUE_VERSION)
                new["terminal"]["wake"] = "version-release"
            else:
                new = release(old, outcomes, (train or {}).get("members", chosen), clock())
            new["errors"] = list(dict.fromkeys(errors))
            if await self.ctx.kv_put(
                KEY, new, expected=old, notify_slot="agent-native"
            ):
                if release_tick(new):
                    await self.next_tick()
                return self.completed(new, terminal)
        raise Stop("completion release contention")

    def wake_after_release(self, record):
        return release_tick(record) or (record.get("terminal") or {}).get("wake") == "version-release"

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
        if holder and holder.get("task_id") == self.ctx.task_id and holder.get("version") != QUEUE_VERSION:
            if await self.reconcile_foreign():
                await self.next_tick()
                return {"reason": "queue version changed", "version_release": {
                    "previous": holder.get("version"), "current": QUEUE_VERSION,
                }}
            return {"reason": "queue version reconciliation pending"}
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
            return await self.complete(chosen, terminal, (holder or {}).get("train"))
        if params.get("version") != QUEUE_VERSION:
            await self.next_tick()
            return {"reason": "queue version changed"}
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
                    await self.test(train)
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
            terminal = Disposition(Tag.STOP, f"STOP: queue engine error: {exc}")
        return await self.complete(chosen, terminal, train, errors)


async def handler(params, ctx):
    github = GitHub()
    try:
        return await Queue(ctx, github).run(params)
    finally:
        github.http.close()
