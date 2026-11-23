"""Pure CI, landing-message, FIFO and image-window decisions."""

from copy import deepcopy
from datetime import datetime, timedelta
import re
import hashlib
import json
from typing import Literal
from uuid import UUID

from workflows.merge_queue.domain import (
    Disposition,
    MemberStage,
    Tag,
    head_retired,
    notice_key,
)
from workflows.merge_queue.github import REPO

PASSING = {"success", "neutral", "skipped"}
ENTRY_WORKFLOWS = (".github/workflows/ci.yml",)
NON_GATING_WORKFLOWS = (".github/workflows/plan-preview.yml",)
ENTRY_GRACE_SECONDS = 120
LIGHT = " · light plan"
MARKERS = [
    r"\[skip ci\]",
    r"\[ci skip\]",
    r"\[no ci\]",
    r"\[skip actions\]",
    r"\[actions skip\]",
    r"^skip-checks:\s*true\s*$",
]


def light(run):
    return run["display_title"].endswith(LIGHT)


def skipped(run):
    return run["status"] == "completed" and run["conclusion"] == "skipped"


def newer(run, seen):
    return (run["created_at"], run["id"]) > (seen["created_at"], seen["id"])


def latest_runs(runs):
    runs = [run for run in runs if run.get("path") not in NON_GATING_WORKFLOWS]
    newest = {}
    for run in runs:
        if light(run) and any(
            other["workflow_id"] == run["workflow_id"]
            and not light(other)
            and newer(other, run)
            for other in runs
        ):
            continue
        title = run["display_title"]
        family = title[: -len(LIGHT)] if light(run) else title
        key = (run["workflow_id"], family)
        seen = newest.get(key)
        if (
            seen is None
            or (skipped(seen) and not skipped(run))
            or (skipped(seen) == skipped(run) and newer(run, seen))
        ):
            newest[key] = run
    return sorted(newest.values(), key=lambda r: (r["name"], r["display_title"]))


def verdict(runs):
    latest = latest_runs(runs)
    if not latest:
        return "none"
    failed = [
        r
        for r in latest
        if r["status"] == "completed" and r["conclusion"] not in PASSING
    ]
    if any(r["conclusion"] != "cancelled" for r in failed):
        return "red"
    if failed:
        return "cancelled"
    if any(r["status"] != "completed" for r in latest):
        return "pending"
    if any(light(r) for r in latest):
        return "light"
    return "green"


def failed_train_runs(runs):
    return tuple(
        {"id": run["id"], "attempt": run.get("run_attempt", 1)}
        for run in latest_runs(runs)
        if run["status"] == "completed"
        and run["conclusion"] not in PASSING | {"cancelled"}
    )


def gate_coverage(runs):
    return {r["workflow_id"] for r in latest_runs(runs) if not skipped(r)}


def uncovered_gates(member_runs, train_runs):
    ran = gate_coverage(train_runs)
    return sorted(
        {
            r["name"]
            for r in latest_runs(member_runs)
            if not skipped(r) and r["workflow_id"] not in ran
        }
    )


TRAIN_PREFIX = "merge-train/"
TRAIN_CAP = 4


def train_event(webhook):
    body = (webhook or {}).get("body") or {}
    ref = (body.get("workflow_run") or {}).get("head_branch") or (
        (body.get("pull_request") or {}).get("head") or {}
    ).get("ref")
    return isinstance(ref, str) and ref.startswith(TRAIN_PREFIX)


def hold_removal(webhook, task_id):
    event = webhook or {}
    body = event.get("body") or {}
    if (
        (event.get("headers") or {}).get("x-github-event") != "pull_request"
        or body.get("action") != "unlabeled"
        or (body.get("label") or {}).get("name") != "hold"
        or (body.get("repository") or {}).get("full_name") != REPO
    ):
        return None
    pull = body.get("pull_request") or {}
    pr, head = pull.get("number"), (pull.get("head") or {}).get("sha")
    if not isinstance(pr, int) or not isinstance(head, str):
        return None
    try:
        task = UUID(task_id)
    except ValueError:
        return None
    # The workflow host gives a delivery task a UUIDv7 at ingress. A tick can
    # execute long after it was queued, so its current clock cannot order it.
    if task.version == 7:
        return pr, head, (task.int >> 80) / 1000
    return None


def candidate(pull):
    return (
        pull["state"] == "open"
        and not pull.get("merged", False)
        and not pull["draft"]
        and pull["base"]["ref"] == "main"
        and not pull["head"]["ref"].startswith(TRAIN_PREFIX)
        and not any(label["name"] == "hold" for label in pull["labels"])
    )


ReviewResult = Literal["accepted", "no-block", "malformed", "not-accepted", "other-commit"]


def _reject_json_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def review_details(pull) -> tuple[ReviewResult, str | None]:
    """Read only the first fenced json block and retain its safe SHA for notices."""
    lines = iter(re.split(r"\r\n?|\n", pull.get("body") or ""))
    for line in lines:
        opening = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if opening is None:
            continue
        fence, info = opening.groups()
        if fence[0] == "`" and "`" in info:
            continue
        machine = fence == "```" and info.strip() == "json"
        closing = r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}[ \t]*"
        content = []
        # Consume the whole fence, including examples inside non-machine blocks.
        for line in lines:
            if re.fullmatch(closing, line):
                break
            if machine:
                content.append(line)
        else:
            return ("malformed" if machine else "no-block"), None
        if machine:
            break
    else:
        return "no-block", None
    try:
        block = json.loads("\n".join(content), parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        return "malformed", None
    if not isinstance(block, dict):
        return "malformed", None
    if block.get("verdict") != "ACCEPT":
        return "not-accepted", None
    sha = pull["head"]["sha"]
    accepted = block.get("accepted_commit")
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or accepted != sha:
        if not isinstance(accepted, str) or not re.fullmatch(r"[0-9a-fA-F]{1,40}", accepted):
            accepted = None
        return "other-commit", accepted
    return "accepted", None


def accepted_review(pull) -> ReviewResult:
    return review_details(pull)[0]


def entrant(pull):
    return {
        "number": pull["number"],
        "state": pull["state"],
        "merged": pull.get("merged", False),
        "draft": pull["draft"],
        "base": {"ref": pull["base"]["ref"]},
        "head": {"ref": pull["head"]["ref"], "sha": pull["head"]["sha"]},
        "labels": [{"name": label["name"]} for label in pull["labels"]],
        "review": accepted_review(pull),
    }


def admission_run(run):
    return {
        key: run[key]
        for key in (
            "id",
            "workflow_id",
            "name",
            "display_title",
            "path",
            "event",
            "status",
            "conclusion",
            "created_at",
            "updated_at",
        )
        if key in run
    }


def eligible(pull, runs):
    return (
        candidate(pull)
        and verdict(runs) == "green"
        and pull.get("review", accepted_review(pull)) == "accepted"
    )


def green_run(runs):
    return max(latest_runs(runs), key=lambda r: r["updated_at"])


def green_completed(runs):
    return green_run(runs)["updated_at"]


def entry_missed(member, runs, now):
    run = green_run(runs)
    path = run.get("path")
    completed = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
    waited = now - completed.timestamp()
    if waited <= ENTRY_GRACE_SECONDS or (
        path in ENTRY_WORKFLOWS and run.get("event") == "pull_request"
    ):
        return None
    return {**member, "path": path, "run_event": run.get("event"), "waited_s": round(waited)}


def skip_markers(settings, pull, commits):
    title_mode = settings["squash_merge_commit_title"]
    message_mode = settings["squash_merge_commit_message"]
    if title_mode not in {"PR_TITLE", "COMMIT_OR_PR_TITLE"}:
        return ["unknown squash title setting"]
    if message_mode not in {"PR_BODY", "COMMIT_MESSAGES", "BLANK"}:
        return ["unknown squash message setting"]
    if len(commits) >= 250:
        return ["250 or more commits: landing message cannot be checked"]
    messages = [c["commit"]["message"] for c in commits]
    title = (
        messages[0]
        if title_mode == "COMMIT_OR_PR_TITLE" and len(messages) == 1
        else pull["title"]
    )
    parts = [title]
    if message_mode == "PR_BODY":
        parts.append(pull.get("body") or "")
    elif message_mode == "COMMIT_MESSAGES":
        parts.extend(messages)
    return [
        pattern
        for pattern in MARKERS
        if any(re.search(pattern, text, re.I | re.M) for text in parts)
    ]


MAINTENANCE_HOURS = (5, 11, 17, 23)
IMAGE_WINDOW_BEFORE = timedelta(minutes=20)
IMAGE_WINDOW_AFTER = timedelta(minutes=5)


def image_wake(now):
    timer = (now + IMAGE_WINDOW_BEFORE).replace(minute=0, second=0, microsecond=0)
    if timer.hour in MAINTENANCE_HOURS and now < timer + IMAGE_WINDOW_AFTER:
        return timer + IMAGE_WINDOW_AFTER + timedelta(seconds=1)
    return None


DEFER_SECONDS = 6 * 3600


def squash_settings(settings):
    return {
        key: settings[key]
        for key in ("squash_merge_commit_title", "squash_merge_commit_message")
    }


def input_digest(pull, settings, runs):
    inputs = {
        "ci": {
            "verdict": verdict(runs),
            "gates": sorted(gate_coverage(runs)),
        },
        "review": accepted_review(pull),
        "title": pull["title"],
        "body": (pull.get("body") or "")
        if settings["squash_merge_commit_message"] == "PR_BODY"
        else None,
        "labels": sorted({label["name"] for label in pull["labels"]}),
        "base": {key: pull["base"].get(key) for key in ("ref", "sha")},
        "head_ref": pull["head"]["ref"],
        "draft": pull["draft"],
        "state": pull["state"],
        "merged": pull.get("merged", False),
        "settings": squash_settings(settings),
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def member_check(inputs, sha, stage, train_runs=None):
    """One decision over the same snapshot that supplies the deferral digest."""
    pull, runs = inputs.pull, inputs.runs
    if pull.get("merged"):
        return Disposition(
            Tag.MERGED_OUTSIDE,
            f"merged outside queue; queue did not verify {pull.get('merge_commit_sha')}",
        )
    if pull["head"]["sha"] != sha:
        return Disposition(Tag.REFUSED, "head moved, re-queue")
    if not eligible(pull, runs):
        if stage is MemberStage.INITIAL and candidate(pull) and verdict(runs) == "red":
            failed = [
                r
                for r in latest_runs(runs)
                if r["status"] == "completed"
                and r["conclusion"]
                not in {"success", "neutral", "skipped", "cancelled"}
            ]
            return Disposition(
                Tag.REFUSED,
                "member red: " + ", ".join(str(r["id"]) for r in failed),
                failed[0].get("html_url"),
            )
        return Disposition(Tag.WITHDRAWN, "member not eligible")
    if train_runs is not None and (missing := uncovered_gates(runs, train_runs)):
        text = (
            "uncovered gate: " + ", ".join(missing)
            if stage is MemberStage.PRECHECK
            else "uncovered gate before land"
        )
        return Disposition(Tag.REFUSED, text)
    if skip_markers(inputs.settings, pull, inputs.commits):
        return Disposition(Tag.WITHDRAWN, "skip marker in squash text")
    return None


def deferred(entry, record, now):
    prior = record.get("deferred", {}).get(str(entry["pr"]))
    return bool(
        prior
        and prior["head_sha"] == entry["head_sha"]
        and prior["digest"] == entry.get("digest")
        and now - prior["at"] < DEFER_SECONDS
    )


def members(value):
    """Normalize the deployed v1 wire/holder shape at the boundary."""
    return [
        {"pr": m["pr"], "head_sha": m["head_sha"]}
        for m in value.get("members", [value])
    ]


def identity(member):
    return member["pr"], member["head_sha"]


def retry_key(pr, head):
    return f"{pr}:{head}"


def red_finished(record, pr, head):
    notices = record.get("notices", {})
    retried = retry_key(pr, head) in record.get("retried", {})
    return (
        record["finished"].get(str(pr)) == head
        or notice_key(pr, head, "red", 2) in notices
        or (not retried and notice_key(pr, head, "red", 1) in notices)
    )


def retry_red(record, pr, head, received_at):
    key = retry_key(pr, head)
    first_red = record["notices"].get(notice_key(pr, head, "red", 1))
    if (
        red_finished(record, pr, head)
        and key not in record["retried"]
        and first_red
        and received_at > first_red["at"]
    ):
        record["retried"][key] = True
        if record["finished"].get(str(pr)) == head:
            del record["finished"][str(pr)]


def queue_notice(record, pr, head, kind, attempt, **evidence):
    record["notices"].setdefault(
        notice_key(pr, head, kind, attempt),
        {
            "pins": {"pr": pr, "head": head, "kind": kind, "attempt": attempt},
            "state": "pending",
            **evidence,
        },
    )


def select(record, now):
    pool = [
        e
        for e in record["fifo"]
        if not red_finished(record, *identity(e))
        and not deferred(e, record, now)
    ]
    bisect = record.get("bisect")
    if bisect:
        by_id = {identity(e): e for e in pool}
        focused = [
            by_id[identity(m)] for m in bisect["members"] if identity(m) in by_id
        ]
        if focused:
            return focused[: min(TRAIN_CAP, bisect["size"])]
    return pool[:TRAIN_CAP]


def normalized(record):
    value = (
        deepcopy(record)
        if record
        else {
            "fifo": [],
            "holder": None,
            "finished": {},
            "terminal": None,
            "errors": [],
        }
    )
    value.setdefault("deferred", {})
    value.setdefault("bisect", None)
    value.setdefault("retried", {})
    value.setdefault("notices", {})
    if value["holder"]:
        value["holder"]["members"] = members(value["holder"])
    return value


def bisect_remaining(state, fifo, excluded=()):
    if not state:
        return None
    available = {identity(e) for e in fifo}
    remaining = [
        m
        for m in state["members"]
        if identity(m) in available and identity(m) not in excluded
    ]
    return {"members": remaining, "size": state["size"]} if remaining else None


def release(record, outcomes, tested, now):
    """One release transition keeps unlanded order and narrows a red batch."""
    record = normalized(record)
    before_bisect = deepcopy(record["bisect"])
    retired = {identity(m) for m in outcomes if head_retired(m["tag"])}
    for m in outcomes:
        if m["tag"] == "red":
            pr, head = identity(m)
            record["finished"][str(pr)] = head
            attempt = 2 if retry_key(pr, head) in record["retried"] else 1
            failed_runs = m.get("failed_runs")
            if failed_runs is None:
                # A RED checkpoint from before notices retained only the run IDs.
                legacy = re.fullmatch(r"train red: ([0-9]+(?:, [0-9]+)*)", m["text"])
                failed_runs = (
                    [{"id": int(run)} for run in legacy[1].split(", ")] if legacy else []
                )
            queue_notice(
                record,
                pr,
                head,
                "red",
                attempt,
                at=now,
                failed_runs=failed_runs,
                train_url=(record["holder"].get("train") or {}).get("html_url"),
            )
        if m["tag"] in {"refused", "withdrawn"}:
            snapshot = record["holder"].get("inputs", {}).get(str(m["pr"]))
            if snapshot:
                record["deferred"][str(m["pr"])] = {
                    "head_sha": m["head_sha"],
                    "digest": snapshot["digest"],
                    "at": snapshot["at"],
                }
    # A verified wrong-tree STOP is a known applied squash, as in v1.
    retired.update(
        (i["pins"]["pr"], i["pins"]["head"])
        for i in record["holder"].get("intents", {}).values()
        if i["kind"] == "squash" and i.get("landed_sha") and i.get("verified") is False
    )
    held = record["holder"]["members"]
    available = {identity(e): e for e in record["fifo"]}
    # A concurrent tick may have removed an ineligible held entry. Do not revive it.
    order = [m for m in held if identity(m) in available]
    held_ids = {identity(m) for m in order}
    fifo = [available[identity(m)] for m in order]
    fifo += [e for e in record["fifo"] if identity(e) not in held_ids]
    record["fifo"] = [e for e in fifo if identity(e) not in retired]
    state = record["bisect"]
    excluded = {identity(m) for m in outcomes if m["tag"] in {"withdrawn", "refused"}}
    excluded.update(identity(e) for e in record["fifo"] if deferred(e, record, now))
    if any(m["tag"] == "bisect" for m in outcomes):
        state = {
            "members": (state or {}).get("members", members({"members": tested})),
            "size": (len(tested) + 1) // 2,
        }
    record["bisect"] = bisect_remaining(state, record["fifo"], excluded)
    if record.get("terminal"):
        record["terminal"]["wake"] = (
            "bisect-changed"
            if record["bisect"] != before_bisect
            else "partial"
            if partial_landing(record)
            else "head-retired"
            if any(head_retired(m["tag"]) for m in outcomes)
            else None
        )
    record["holder"] = None
    return record


def land_key(value):
    payload = {"members": members(value), "reservation": value["since"]}
    return (
        "merge-queue:"
        + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    )


def refresh(record, candidates, now, retry=None):
    record = normalized(record)
    for pr, head in record["finished"].items():
        number = int(pr)
        if not any(notice_key(number, head, "red", n) in record["notices"] for n in (1, 2)):
            queue_notice(record, number, head, "red", 1, at=now, state="legacy")
    if retry:
        retry_red(record, *retry)
    available = {
        identity(e): e
        for e in candidates
        if not red_finished(record, *identity(e))
    }
    fifo = [
        {**e, "digest": available[identity(e)].get("digest")}
        for e in record["fifo"]
        if identity(e) in available
    ]
    kept = {identity(e) for e in fifo}
    fifo.extend(
        sorted(
            (e for key, e in available.items() if key not in kept),
            key=lambda e: (e["green_at"], e["pr"]),
        )
    )
    record["fifo"] = fifo
    record["bisect"] = bisect_remaining(record["bisect"], fifo)
    if record["bisect"] and not any(
        identity(m) == identity(e) and not deferred(e, record, now)
        for m in record["bisect"]["members"]
        for e in fifo
    ):
        record["bisect"] = None
    holder = record["holder"]
    if (
        holder
        and holder["state"] == "starting"
        and not holder.get("task_id")
        and now - holder["since"] > 600
    ):
        record["holder"] = None
    selected = select(record, now)
    if record["holder"] is None and selected:
        record["holder"] = {
            "members": members({"members": selected}),
            "state": "starting",
            "since": now,
        }
    return record


def branch(pr, sha, attempt):
    return f"{TRAIN_PREFIX}q-{pr}-{sha[:12]}-{attempt}"


def landed_matches(commit, base, tree):
    return [p["sha"] for p in commit["parents"]] == [base] and commit["tree"][
        "sha"
    ] == tree


def combined_tree(chosen, merges):
    prefixes = [
        {**member, "tree": result["commit"]["tree"]["sha"]}
        for member, result in zip(chosen, merges, strict=True)
    ]
    return {"members": prefixes, "tip": merges[-1]["sha"], "tree": prefixes[-1]["tree"]}


def squash_pins(pr, sha, train):
    return {"pr": pr, "base": train["base"], "head": sha, "tree": train["tree"]}


def release_tick(record):
    terminal = record.get("terminal") or {}
    if "wake" in terminal:
        return terminal["wake"] is not None
    return head_retired(terminal.get("tag"))


def partial_landing(record):
    holder = record.get("holder") or {}
    train = holder.get("train")
    if not train:
        return False
    tested = train.get("members", members(holder))
    applied = {
        i["pins"]["pr"]: i
        for i in holder.get("intents", {}).values()
        if i["kind"] == "squash" and i.get("landed_sha")
    }
    return bool(applied) and not all(
        applied.get(m["pr"], {}).get("verified") for m in tested
    )
