"""Fenced CAS intents and read-before-resend for every GitHub mutation."""

from copy import deepcopy
import hashlib
import json
from uuid import UUID

from workflows.merge_queue.domain import (
    Effect,
    Disposition,
    Tag,
    PublicationError,
    PendingVerification,
    Plan,
    Stop,
    notice_key,
    summary,
)
from workflows.merge_queue.github import GitHubError, ROOT
from workflows.merge_queue.logic import landed_matches, members, squash_pins

KEY = "slots:agent-native"
READ_ATTEMPTS = 3
DISPATCH_LIMIT = 3
STACK_REFUSAL = "Merging stacked PRs via this endpoint is not supported. Use the asynchronous merge endpoint instead."
ASYNC_POLLS = 60


class Journal:
    def __init__(self, ctx, github, stopped_task=None, *, notices=False):
        self.ctx, self.gh, self.stopped_task = ctx, github, stopped_task
        self.notices = notices

    def target(self, record):
        if self.notices:
            return {"intents": record["notices"]}
        holder = (record or {}).get("holder") or {}
        owner = self.stopped_task or self.ctx.task_id
        state = "stopped" if self.stopped_task else "running"
        if holder.get("task_id") != owner or holder.get("state") != state:
            raise Stop("lane lost")
        return holder

    def terminal(self, record):
        value = (record or {}).get("terminal")
        return (
            Disposition.load(value)
            if value and value["task_id"] == self.ctx.task_id
            else None
        )

    async def read(self):
        record = await self.ctx.kv_get(KEY)
        return self.target(record)

    async def change(self, fn):
        for _ in range(100):
            old = await self.ctx.kv_get(KEY)
            record = deepcopy(old)
            target = self.target(record)
            value = fn(target)
            if record == old:
                return value
            if await self.ctx.kv_put(
                KEY, record, expected=old, notify_slot="agent-native"
            ):
                return value
        raise Stop("intent contention")

    def outcomes(self, record):
        value = (record or {}).get("terminal") or {}
        if value.get("task_id") != self.ctx.task_id:
            return []
        if "members" in value:
            return value["members"]
        holder = (record or {}).get("holder")
        return (
            [{**m, **Disposition.load(value).record()} for m in members(holder)]
            if holder
            else []
        )

    async def finish(self, terminal, resolved=False, errors=(), pr=None):
        errors = list(errors)
        for _ in range(3):
            try:
                old = await self.ctx.kv_get(KEY)
            except Exception as exc:
                errors.append("terminal storage: " + str(exc))
                continue
            self.target(old)
            held = members(old["holder"])
            prior = {m["pr"]: m for m in self.outcomes(old)}
            for member in held:
                number = member["pr"]
                if pr is not None and number != pr:
                    continue
                existing = prior.get(number)
                if not existing or (existing["tag"] == "uncertain" and resolved):
                    prior[number] = {**member, **terminal.record()}
            outcomes = [prior[m["pr"]] for m in held if m["pr"] in prior]
            chosen = (
                summary(outcomes)
                if len(outcomes) == len(held)
                else Disposition(Tag.RETRY, "train landing in progress")
            )
            record = deepcopy(old)
            record["terminal"] = {
                **(old.get("terminal") or {}),
                "task_id": self.ctx.task_id,
                **chosen.record(),
                "members": outcomes,
            }
            record["errors"] = list(dict.fromkeys([*record.get("errors", []), *errors]))
            if record == old:
                return chosen
            try:
                if await self.ctx.kv_put(
                    KEY, record, expected=old, notify_slot="agent-native"
                ):
                    return chosen
            except Exception as exc:
                errors.append("terminal storage: " + str(exc))
        self.ctx.log(
            "merge_queue_stop",
            level="error",
            reason="STOP: terminal publication unavailable",
            errors=errors,
        )
        raise PublicationError(errors or ["terminal contention"])

    async def bounded_read(self, key, fn, squash=False, *, retry_unknown=False):
        error = None
        for attempt in range(READ_ATTEMPTS):
            try:
                result = fn()
                if not retry_unknown or result[0] != "unknown":
                    return result
                error = Stop(result[1], Tag.STOP)
            except GitHubError as exc:
                error = exc
                if not squash and exc.status and exc.status < 500:
                    raise
            if attempt + 1 < READ_ATTEMPTS:
                await self.ctx.sleep(f"mq:reconcile:{key}:{attempt}", attempt + 1)
        if squash:
            raise PendingVerification(
                f"STOP: uncertain squash {key}; verification pending: {error}"
            )
        raise error

    def get(self, path):
        try:
            return self.gh.request("GET", ROOT + path)
        except GitHubError as exc:
            if exc.status != 404:
                raise
            return None

    def resolution(self, intent):
        kind, data, pins = Effect(intent["kind"]), intent["payload"], intent["pins"]
        if kind is Effect.REF:
            ref = self.get("/git/ref/heads/" + data["ref"].removeprefix("refs/heads/"))
            if ref and ref["object"]["sha"] != data["sha"]:
                raise Stop("unexpected existing train ref")
            return ("done", ref) if ref else ("absent", None)
        if kind is Effect.TRAIN_MERGE:
            ref = self.get("/git/ref/heads/" + data["base"])
            if ref is None:
                return "unknown", f"STOP: train ref {data['base']} not visible"
            tip = ref["object"]["sha"]
            if tip == pins["base"]:
                return "absent", None
            commit = self.get("/git/commits/" + tip)
            if [p["sha"] for p in commit["parents"]] != [pins["base"], data["head"]]:
                raise Stop("unexpected existing train merge")
            # Reconciliation reads a git commit; build consumes a REST commit.
            return "done", {
                "sha": commit["sha"],
                "commit": {"tree": commit["tree"]},
                "parents": commit["parents"],
            }
        if kind is Effect.TRAIN_PR:
            pulls = self.gh.pages(
                "/pulls", state="all", head="mimukodik:" + data["head"]
            )
            matches = [
                p
                for p in pulls
                if p["head"]["ref"] == data["head"]
                and (
                    p.get("body") == data["body"]
                    or data["body"].rsplit("\n", 1)[-1] in (p.get("body") or "")
                )
            ]
            return ("done", matches[0]) if matches else ("absent", None)
        if kind is Effect.RERUN:
            run = self.get(intent["path"].removesuffix("/rerun"))
            return (
                ("done", None)
                if run["run_attempt"] > pins["attempt"]
                else ("unknown", None)
            )
        if kind is Effect.SQUASH:
            pull = self.gh.pull(pins["pr"])
            if pull.get("merged") and pull.get("merge_commit_sha"):
                return "landed", pull["merge_commit_sha"]
            if intent.get("async_requested") and not intent.get("async_failed"):
                uuid = intent.get("async_uuid")
                if uuid:
                    result = self.gh.request(
                        "GET",
                        f"{ROOT}/pulls/{pins['pr']}/merge-async/{uuid}",
                        headers={"X-GitHub-Api-Version": "2026-03-10"},
                    )
                    if result.get("status") == "merged":
                        return "landed", result["details"]["sha"]
                    if result.get("status") == "failed":
                        return "failed", result.get("details", {}).get(
                            "message", "async merge failed"
                        )
                return "pending", None
            return "absent", None
        if kind is Effect.STATUS:
            statuses = self.gh.pages(
                intent["path"].replace("/statuses/", "/commits/") + "/statuses"
            )
            fields = {"context", "state", "description", "target_url"}
            return (
                ("done", None)
                if any(all(s.get(k) == data.get(k) for k in fields) for s in statuses)
                else ("absent", None)
            )
        if kind is Effect.NOTICE:
            marker = f"<!-- {intent['key']} -->"
            for review in self.gh.pages(intent["path"]):
                if (
                    (review.get("user") or {}).get("login") == "mimukodik-merge-queue[bot]"
                    and review.get("state") == "COMMENTED"
                    and (review.get("body") or "").endswith(marker)
                ):
                    return "done", {"id": review["id"]}
            # A missing review after dispatch does not establish that GitHub
            # rejected the request. Only a matching submitted review resolves it.
            ambiguous = intent["dispatches"] and intent["state"] != "retryable"
            return ("unknown" if ambiguous else "absent"), None
        if kind is Effect.CLOSE:
            pull = self.get(intent["path"])
            return (
                ("done", pull)
                if pull is None or pull["state"] == "closed"
                else ("absent", None)
            )
        if kind is Effect.DELETE:
            ref = self.get(intent["path"].replace("/git/refs/", "/git/ref/"))
            return ("done", None) if ref is None else ("absent", None)
        raise ValueError(kind)

    async def save(self, key, **fields):
        def update(holder):
            intent = holder["intents"][key]
            if self.notices and fields.get("state") == "done":
                for field in ("payload", "failed_runs", "train_url", "error", "status"):
                    intent.pop(field, None)
            intent.update(fields)
            return deepcopy(intent)

        return await self.change(update)

    async def discard_pending_notice(self, key):
        def discard(target):
            intents = target["intents"]
            intent = intents.get(key)
            if intent and (
                intent["state"] in {"pending", "retryable"}
                or not intent.get("dispatches")
            ) and intent["state"] != "done":
                del intents[key]

        await self.change(discard)

    async def verify(self, key, sha, pins):
        await self.save(key, landed_sha=sha)

        def commit_read():
            commit = self.get("/git/commits/" + sha)
            if commit is None:
                raise GitHubError(404, "landed commit not visible")
            return commit

        commit = await self.bounded_read(key, commit_read, squash=True)
        good = landed_matches(commit, pins["base"], pins["tree"])
        reason = f"landed {sha}" if good else f"STOP: main {sha} untested"
        await self.finish(
            Disposition(Tag.LANDED if good else Tag.STOP, reason),
            resolved=True,
            pr=pins["pr"],
        )
        await self.save(
            key,
            state="done",
            response={"merged": True, "sha": sha},
            verified=good,
        )
        if not good:
            raise Stop(reason, Tag.STOP)
        return {"merged": True, "sha": sha}

    async def reconcile(self, intent):
        key, kind = intent["key"], Effect(intent["kind"])
        if intent.get("landed_sha"):
            return "done", await self.verify(key, intent["landed_sha"], intent["pins"])
        state, value = await self.bounded_read(
            key,
            lambda: self.resolution(intent),
            squash=kind is Effect.SQUASH,
            retry_unknown=kind is Effect.TRAIN_MERGE,
        )
        if state == "pending":
            raise PendingVerification(
                f"STOP: asynchronous squash {key} pending or unknown; keep lane held"
            )
        if state == "failed":
            await self.save(key, state="absent", async_failed=True)
            return "failed", {"merged": False, "status": 405, "message": value}
        if state == "landed":
            return "done", await self.verify(key, value, intent["pins"])
        if state == "done":
            await self.save(key, state="done", response=value)
        elif state == "absent" and kind is Effect.SQUASH:
            await self.save(key, state="absent")
        return state, value

    async def async_merge(self, intent):
        key, pins = intent["key"], intent["pins"]
        pull = self.gh.pull(pins["pr"])
        if (
            pull["base"]["ref"] != "main"
            or pull["head"]["sha"] != pins["head"]
            or (pull.get("stack") or {}).get("base", {}).get("ref") != "main"
        ):
            return {
                "merged": False,
                "status": 405,
                "message": "stack merge requires the bottom PR on main at the tested head",
            }
        # Persist before dispatch: an unmerged PR cannot resolve an async write.
        intent = await self.save(key, async_requested=True, state="unresolved")
        try:
            result = self.gh.request(
                "PUT",
                f"{ROOT}/pulls/{pins['pr']}/merge-async",
                json={
                    **intent["payload"],
                    "merge_action": "direct_merge",
                    "bypass_rules": False,
                },
                headers={"X-GitHub-Api-Version": "2026-03-10"},
            )
        except GitHubError as exc:
            if exc.status == 409:
                try:
                    result = json.loads(str(exc))
                except (ValueError, TypeError):
                    raise PendingVerification(
                        "STOP: async merge conflict without readable request"
                    ) from exc
            elif exc.status and exc.status < 500:
                await self.save(key, async_failed=True, state="absent")
                return {"merged": False, "status": exc.status, "message": str(exc)}
            else:
                # Reconcile only; never resubmit an unknown asynchronous write.
                _, value = await self.reconcile(intent)
                return value
        if result.get("status") == "merged":
            return await self.verify(key, result["details"]["sha"], pins)
        details = result.get("details") or {}
        uuid = details.get("uuid")
        try:
            valid_uuid = isinstance(uuid, str) and str(UUID(uuid)) == uuid
        except ValueError:
            valid_uuid = False
        if result.get("status") != "pending" or not valid_uuid:
            raise PendingVerification(
                "STOP: async merge returned no pending request; keep lane held"
            )
        intent = await self.save(key, async_uuid=uuid)
        if (
            details.get("expected_head_sha") != pins["head"]
            or details.get("merge_method") != "squash"
            or details.get("merge_action") != "direct_merge"
            or details.get("bypass_rules") is not False
        ):
            raise PendingVerification(
                "STOP: async merge options differ from pinned request; keep lane held"
            )
        for poll in range(ASYNC_POLLS):
            state, value = await self.bounded_read(
                key, lambda: self.resolution(intent), squash=True
            )
            if state == "landed":
                return await self.verify(key, value, pins)
            if state == "failed":
                await self.save(key, async_failed=True, state="absent")
                return {"merged": False, "status": 405, "message": value}
            await self.ctx.sleep(f"mq:async:{key}:{poll}", 5)
        raise PendingVerification(f"STOP: async merge {uuid} still pending; keep lane held")

    async def execute(self, plan, now=None):
        if self.stopped_task and plan.effect is not Effect.STATUS:
            raise ValueError("stopped lane permits only failure status")
        if self.notices != (plan.effect is Effect.NOTICE):
            raise ValueError("notice intents must use the slot notice journal")

        def reserve(holder):
            intents = holder.setdefault("intents", {})
            if self.notices and plan.key not in intents:
                return False, None
            if plan.key in intents:
                saved = intents[plan.key]
                if saved["state"] != "pending":
                    return False, deepcopy(saved)
                saved.update(plan.record(), state="unresolved", dispatches=0, payload={})
                return True, deepcopy(saved)
            intent = {**plan.record(), "state": "unresolved", "dispatches": 0}
            intents[plan.key] = intent
            return True, deepcopy(intent)

        if plan.effect is Effect.TRAIN_MERGE:
            holder = await self.read()
            for saved in holder.get("intents", {}).values():
                if (
                    saved["kind"] == plan.effect.value
                    and saved["path"] == plan.path
                    and saved["payload"] == plan.payload
                    and saved["pins"] == plan.pins
                ):
                    plan = Plan(
                        plan.effect, saved["key"], plan.path, plan.payload, plan.pins
                    )
                    break
        created, intent = await self.change(reserve)
        if intent is None:
            return None
        if intent["state"] == "done":
            return intent.get("response")
        if intent["state"] == "failed":
            return None
        if plan.effect is Effect.NOTICE and intent.get("retry_at", 0) > now:
            return None
        if not created or plan.effect not in {Effect.RERUN, Effect.SQUASH}:
            state, value = await self.reconcile(intent)
            if state == "done":
                return value
            if plan.effect is Effect.NOTICE and state == "unknown":
                raise Stop(f"notice {plan.key} delivery is uncertain")
            if not created and plan.effect is Effect.RERUN:
                return {"uncertain": True}
            if not created and plan.effect is Effect.SQUASH:
                return {
                    "merged": False,
                    "status": 0,
                    "message": "prior intent resolved absent",
                }

        def dispatch(holder):
            saved = holder["intents"].get(plan.key)
            if plan.effect is Effect.NOTICE:
                if (
                    not saved
                    or saved["dispatches"] != intent["dispatches"]
                    or saved["state"] != intent["state"]
                ):
                    return None
                saved.update(state="unresolved", dispatched_at=now)
                saved.pop("retry_at", None)
            if saved["dispatches"] >= DISPATCH_LIMIT:
                raise Stop(f"uncertain {plan.effect.value}: dispatch limit")
            saved["dispatches"] += 1
            result = deepcopy(saved)
            if plan.effect is Effect.NOTICE:
                result["payload"] = plan.payload
            return result

        intent = await self.change(dispatch)
        if intent is None:
            # Another tick reserved the only dispatch after our read.
            return None
        try:
            response = self.gh.request(
                intent["method"],
                ROOT + intent["path"],
                **({"json": intent["payload"]} if intent["payload"] else {}),
            )
        except GitHubError as exc:
            if plan.effect is Effect.NOTICE and exc.retry_after is not None:
                state = "retryable" if intent["dispatches"] < DISPATCH_LIMIT else "failed"
                await self.save(
                    plan.key, state=state, retry_at=now + exc.retry_after, error=str(exc)
                )
                raise
            await self.save(plan.key, error=str(exc), status=exc.status)
            state, value = await self.reconcile(intent)
            if state == "done":
                return value
            if plan.effect is Effect.RERUN and (not exc.status or exc.status >= 500):
                return {"uncertain": True}
            if plan.effect is Effect.SQUASH:
                if STACK_REFUSAL in str(exc):
                    return await self.async_merge(intent)
                return {"merged": False, "message": str(exc), "status": exc.status}
            raise
        if plan.effect is Effect.SQUASH:
            if response and response.get("merged"):
                return await self.verify(plan.key, response["sha"], plan.pins)
            state, value = await self.reconcile(intent)
            if state == "done":
                return value
            return {
                "merged": False,
                "message": (response or {}).get("message", "not merged"),
                "status": 405,
            }
        if plan.effect is Effect.NOTICE:
            response = {"id": response["id"]}
        await self.save(plan.key, state="done", response=response)
        return response

    async def squashes(self, pr):
        holder = await self.read()
        intents = [
            i
            for i in holder.get("intents", {}).values()
            if i["kind"] == Effect.SQUASH.value and i["pins"]["pr"] == pr
        ]
        for intent in intents:
            if intent["state"] == "unresolved":
                state, value = await self.reconcile(intent)
                if state == "done":
                    return value
            elif intent["state"] == "done":
                if not intent.get("verified"):
                    raise Stop(
                        f"STOP: main {intent['response']['sha']} untested", Tag.STOP
                    )
                return intent["response"]
        return None

    async def squash_plan(self, pr, sha, train):
        def reserve(holder):
            intents = holder.setdefault("intents", {})
            count = sum(
                i["kind"] == Effect.SQUASH.value and i["pins"]["pr"] == pr
                for i in intents.values()
            )
            if count >= 6:
                raise Stop("merge refused: retries exhausted")
            return count

        count = await self.change(reserve)
        return Plan(
            Effect.SQUASH,
            f"squash:{pr}:{count + 1}",
            f"/pulls/{pr}/merge",
            {"sha": sha, "merge_method": "squash"},
            squash_pins(pr, sha, train),
        )


def plan_for(method, path, payload, pins=None):
    if method == "POST" and path == "/git/refs":
        kind, identity = Effect.REF, payload["ref"]
    elif method == "POST" and path == "/merges":
        kind, identity = (
            Effect.TRAIN_MERGE,
            payload["base"] + ":" + payload["head"] + ":" + pins["base"],
        )
    elif method == "POST" and path == "/pulls":
        kind, identity = Effect.TRAIN_PR, payload["head"]
    elif method == "POST" and path.endswith("/rerun"):
        kind, identity = Effect.RERUN, path + ":" + str(pins["attempt"])
    elif method == "POST" and path.startswith("/statuses/"):
        kind = Effect.STATUS
        identity = (
            path
            + ":"
            + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[
                :16
            ]
        )
    elif method == "POST" and path == f"/pulls/{(pins or {}).get('pr')}/reviews":
        key = notice_key(pins["pr"], pins["head"], pins["kind"], pins["attempt"])
        return Plan(Effect.NOTICE, key, path, payload, pins)
    elif (
        method == "PATCH"
        and path.startswith("/pulls/")
        and payload == {"state": "closed"}
    ):
        kind, identity = Effect.CLOSE, path
    elif method == "DELETE" and path.startswith("/git/refs/"):
        kind, identity = Effect.DELETE, path
    else:
        raise ValueError(f"no typed intent for {method} {path}")
    return Plan(kind, kind.value + ":" + identity, path, payload, pins or {})
