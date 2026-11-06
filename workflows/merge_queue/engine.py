"""Checkpointed queue orchestration over one notified CAS record."""

from datetime import datetime, timezone
import inspect

from workflows.merge_queue.github import GitHub, GitHubError, REPO, ROOT
from workflows.merge_queue.logic import (
    branch,
    candidate,
    eligible,
    green_completed,
    image_wake,
    latest_runs,
    landed_matches,
    normalized,
    refresh,
    skip_markers,
    uncovered_gates,
    verdict,
)

from workflows.merge_queue.domain import (
    Outcome,
    Stop,
    PendingVerification,
    CompletionError,
    Effect,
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
            except PendingVerification as exc:
                return {"error": str(exc), "kind": "pending"}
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
            if answer["kind"] == "pending":
                raise PendingVerification(answer["error"])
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
        self.journal = Journal(self.ctx, self.gh, reservation)
        token = f"{reservation['task_id']}:{reservation['since']}"
        record = await self.ctx.kv_get(KEY)
        receipt = (record or {}).get("last_recovery", {})
        if receipt.get("token") == token:
            if receipt.get("errors"):
                raise CompletionError(receipt["errors"])
            return receipt["result"]
        dead = await self.journal.read()
        pr, sha = dead["pr"], dead["head_sha"]
        train = dead.get("train")
        try:
            landed = await self.journal.squashes()
            for intent in list((await self.journal.read()).get("intents", {}).values()):
                if (
                    intent["state"] == "unresolved"
                    and intent["kind"] != Effect.SQUASH.value
                ):
                    try:
                        await self.journal.reconcile(intent)
                    except GitHubError as exc:
                        self.ctx.log(
                            "merge_queue_reconcile_retry",
                            level="warn",
                            intent=intent["key"],
                            error=str(exc),
                        )
            saved = await self.journal.read()
            if train is None:
                for intent in saved.get("intents", {}).values():
                    if (
                        intent["kind"] == Effect.TRAIN_MERGE.value
                        and intent["state"] == "done"
                        and intent.get("response")
                    ):
                        commit = intent["response"]
                        train = {
                            "base": intent["pins"]["base"],
                            "tip": commit["sha"],
                            "tree": commit["tree"]["sha"],
                        }
                if train is None and not saved.get("intents"):
                    for attempt in range(3):
                        ref = self.lookup("/git/ref/heads/" + branch(pr, sha, attempt))
                        if ref:
                            commit = self.lookup("/git/commits/" + ref["object"]["sha"])
                            if (
                                commit
                                and len(commit["parents"]) == 2
                                and commit["parents"][1]["sha"] == sha
                            ):
                                train = {
                                    "base": commit["parents"][0]["sha"],
                                    "tip": commit["sha"],
                                    "tree": commit["tree"]["sha"],
                                }
            member = (
                {"merged": True, "merge_commit_sha": landed["sha"]}
                if landed
                else await self.journal.bounded_read(
                    "recovery-member", lambda: self.gh.pull(pr), squash=True
                )
            )
            if member.get("merged") and member.get("merge_commit_sha") and not landed:
                if not train:
                    raise PendingVerification(
                        "STOP: recovered landing has no tested train; verification pending"
                    )
                await self.journal.adopt_landing(
                    pr, sha, train, member["merge_commit_sha"]
                )
            terminal = (await self.journal.read()).get("disposition") or dead.get(
                "result"
            )
            if not terminal and train and train.get("tip"):
                runs = await self.journal.bounded_read(
                    "recovery-ci", lambda: self.gh.runs(train["tip"], True)
                )
                if verdict(runs) == "red":
                    terminal = await self.journal.observe(
                        Outcome.RED, "train red: recovered"
                    )
            terminal = terminal or {
                "outcome": Outcome.RETRYABLE.value,
                "success": False,
                "reason": "recovered dead holder: no landing",
            }
        except PendingVerification as exc:
            return await self.complete(
                pr,
                sha,
                {
                    "outcome": Outcome.RETRYABLE.value,
                    "success": False,
                    "reason": str(exc),
                },
                train,
                token,
                pending=True,
            )
        except Stop as exc:
            terminal = (await self.journal.read()).get("disposition") or {
                "outcome": exc.outcome.value,
                "success": False,
                "reason": str(exc),
            }
        return await self.complete(pr, sha, terminal, train, token)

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
        tip, tree = merged["sha"], merged["tree"]["sha"]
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
                    await self.journal.observe(
                        Outcome.RED,
                        "train red: "
                        + ", ".join(
                            str(r["id"])
                            for r in latest_runs(runs)
                            if r["conclusion"] not in {"success", "neutral", "skipped"}
                        ),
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
            initial = await self.ctx.kv_get(KEY)
            own = ((initial or {}).get("holder") or {}).get(
                "task_id"
            ) == self.ctx.task_id
            if own:
                prior = await self.journal.squashes()
                if prior:
                    return {"kind": "landed", "sha": prior["sha"]}
            current = self.gh.pull(pr)
            if current.get("merged") and current.get("merge_commit_sha"):
                if own:
                    await self.journal.adopt_landing(
                        pr, sha, train, current["merge_commit_sha"]
                    )
                else:
                    commit = await self.journal.bounded_read(
                        "obsolete-owner-landing",
                        lambda: self.gh.request(
                            "GET", ROOT + "/git/commits/" + current["merge_commit_sha"]
                        ),
                        squash=True,
                    )
                    if not landed_matches(commit, train["base"], train["tree"]):
                        raise Stop(f"STOP: main {current['merge_commit_sha']} untested")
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

    async def complete(
        self,
        pr,
        sha,
        terminal,
        train,
        recovery_token=None,
        pending=False,
        initial_errors=(),
    ):
        record = await self.ctx.kv_get(KEY)
        receipt = (record or {}).get("last_completion", {})
        token = recovery_token or self.ctx.task_id
        if receipt.get("token") == token:
            if receipt["errors"]:
                raise CompletionError(receipt["errors"])
            return receipt["result"]
        try:
            await self.journal.read()
        except Stop:
            if recovery_token:
                raise
            return {"success": terminal["success"], "reason": terminal["reason"]}
        if not pending:
            try:
                landed = await self.journal.squashes()
                if landed:
                    terminal = (await self.journal.read())["disposition"]
            except PendingVerification as exc:
                terminal = {
                    "outcome": Outcome.RETRYABLE.value,
                    "success": False,
                    "reason": str(exc),
                }
                pending = True
            except Stop as exc:
                terminal = (await self.journal.read()).get("disposition") or {
                    "outcome": exc.outcome.value,
                    "success": False,
                    "reason": str(exc),
                }
        terminal = {
            **terminal,
            "success": terminal.get(
                "success", terminal["outcome"] == Outcome.LANDED.value
            ),
        }
        target_url = (train or {}).get("html_url") or terminal.get("target_url")
        await self.journal.observe(
            Outcome(terminal["outcome"]), terminal["reason"], target_url
        )
        if terminal["reason"].startswith("STOP:"):
            self.ctx.log("merge_queue_stop", level="error", reason=terminal["reason"])
        errors = list(initial_errors)
        try:
            if not target_url:
                for attempt in range(3):
                    name = branch(pr, sha, attempt)
                    pulls = await self.pages(
                        "/pulls", state="all", head="mimukodik:" + name
                    )
                    matches = [
                        p
                        for p in pulls
                        if p["head"]["ref"] == name and p.get("html_url")
                    ]
                    if matches:
                        target_url = matches[0]["html_url"]
            status = {
                "context": "merge-queue",
                "state": "success" if terminal["success"] else "failure",
                "description": " ".join(terminal["reason"].split())[:140],
            }
            if target_url:
                status["target_url"] = target_url
            await self.api("POST", f"/statuses/{sha}", json=status)
        except Exception as exc:
            errors.append("status: " + str(exc))
        if pending:
            self.ctx.log(
                "merge_queue_errors",
                level="error",
                errors=[terminal["reason"], *errors],
            )
            raise PendingVerification(terminal["reason"])
        for attempt in range(3):
            try:
                await self.clean_branch(branch(pr, sha, attempt))
            except Exception as exc:
                errors.append("cleanup: " + str(exc))
        result = {"success": terminal["success"], "reason": terminal["reason"]}
        for _ in range(100):
            old = await self.ctx.kv_get(KEY)
            self.journal.target(old)
            new = normalized(old)
            holder = new["holder"]
            subject = holder["previous"] if recovery_token else holder
            if subject.get("disposition", {}).get("outcome") == Outcome.RED.value:
                new["finished"][str(pr)] = sha
            new["holder"] = None
            if not recovery_token:
                new["fifo"] = [
                    e for e in new["fifo"] if (e["pr"], e["head_sha"]) != (pr, sha)
                ]
            receipt = {
                "token": token,
                "result": result,
                "errors": errors,
                "holder": holder,
            }
            new["last_completion"] = receipt
            if recovery_token:
                new["last_recovery"] = receipt
            if await self.ctx.kv_put(
                KEY, new, expected=old, notify_slot="agent-native"
            ):
                break
        else:
            raise Stop("completion release contention")
        if errors:
            self.ctx.log("merge_queue_errors", level="error", errors=errors)
            raise CompletionError(errors)
        return result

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
                    reason, success = f"landed {landed}", True
                    outcome = Outcome.LANDED
                    break
                await self.clean_branch(train["branch"])
            else:
                raise Stop("main kept moving")
        except PendingVerification as exc:
            return await self.complete(
                pr,
                sha,
                {
                    "outcome": Outcome.RETRYABLE.value,
                    "success": False,
                    "reason": str(exc),
                },
                train,
                pending=True,
            )
        except Stop as exc:
            reason, outcome, target_url = str(exc), exc.outcome, exc.target_url
        except (GitHubError, ValueError) as exc:
            reason = str(exc)
        except Exception as exc:
            reason = f"unexpected failure: {type(exc).__name__}: {exc}"
            errors.append(reason)

        terminal = {
            "outcome": outcome.value,
            "success": success,
            "reason": reason,
            "target_url": (train or {}).get("html_url") or target_url,
        }

        async def publish_disposition():
            record = await self.ctx.kv_get(KEY)
            if ((record or {}).get("holder") or {}).get("task_id") == self.ctx.task_id:
                await self.journal.observe(outcome, reason, terminal["target_url"])

        await self.step("publish-disposition", publish_disposition)

        async def save_outcome(old):
            if (old["holder"] or {}).get("task_id") == self.ctx.task_id:
                old["holder"]["result"] = terminal
            return old, None

        await self.cas("save-outcome", save_outcome)
        return await self.complete(pr, sha, terminal, train, initial_errors=errors)


async def handler(params, ctx):
    github = GitHub()
    try:
        return await Queue(ctx, github).run(params)
    finally:
        github.http.close()
