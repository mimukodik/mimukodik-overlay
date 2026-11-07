"""Pure CI, landing-message, FIFO and image-window decisions."""

from copy import deepcopy
from datetime import datetime, timedelta
import re
import hashlib
import json

PASSING = {"success", "neutral", "skipped"}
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


def uncovered_gates(member_runs, train_runs):
    ran = {r["workflow_id"] for r in latest_runs(train_runs) if not skipped(r)}
    return sorted(
        {
            r["name"]
            for r in latest_runs(member_runs)
            if not skipped(r) and r["workflow_id"] not in ran
        }
    )


TRAIN_PREFIX = "merge-train/"


def train_event(webhook):
    body = (webhook or {}).get("body") or {}
    ref = (body.get("workflow_run") or {}).get("head_branch") or (
        (body.get("pull_request") or {}).get("head") or {}
    ).get("ref")
    return isinstance(ref, str) and ref.startswith(TRAIN_PREFIX)


def candidate(pull):
    return (
        pull["state"] == "open"
        and not pull.get("merged", False)
        and not pull["draft"]
        and pull["base"]["ref"] == "main"
        and not pull["head"]["ref"].startswith(TRAIN_PREFIX)
        and not any(label["name"] == "hold" for label in pull["labels"])
    )


def entrant(pull):
    return {
        "number": pull["number"],
        "state": pull["state"],
        "merged": pull.get("merged", False),
        "draft": pull["draft"],
        "base": {"ref": pull["base"]["ref"]},
        "head": {"ref": pull["head"]["ref"], "sha": pull["head"]["sha"]},
        "labels": [{"name": label["name"]} for label in pull["labels"]],
    }


def eligible(pull, runs):
    return candidate(pull) and verdict(runs) == "green"


def green_completed(runs):
    return max(r["updated_at"] for r in latest_runs(runs))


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


def input_digest(pull, settings):
    inputs = {
        "title": pull["title"],
        "body": pull.get("body")
        if settings["squash_merge_commit_message"] == "PR_BODY"
        else None,
        "labels": sorted(label["name"] for label in pull["labels"]),
        "base": pull["base"],
        "draft": pull["draft"],
        "state": pull["state"],
        "settings": {
            key: value
            for key, value in settings.items()
            if key.startswith("squash_merge_")
        },
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def deferred(entry, record, now):
    prior = record.get("deferred", {}).get(str(entry["pr"]))
    return bool(
        prior
        and prior["head_sha"] == entry["head_sha"]
        and prior["digest"] == entry.get("digest")
        and now - prior["at"] < DEFER_SECONDS
    )


def select(record, now):
    return [e for e in record["fifo"] if not deferred(e, record, now)][:1]


def normalized(record):
    return (
        deepcopy(record)
        if record
        else {
            "fifo": [],
            "holder": None,
            "finished": {},
            "deferred": {},
            "terminal": None,
            "errors": [],
        }
    )


def refresh(record, candidates, now):
    record = normalized(record)
    old = {(e["pr"], e["head_sha"]): e for e in record["fifo"]}
    fifo = []
    for entry in sorted(candidates, key=lambda e: (e["green_at"], e["pr"])):
        if record["finished"].get(str(entry["pr"])) == entry["head_sha"]:
            continue
        fifo.append({**old.get((entry["pr"], entry["head_sha"]), entry), **entry})
    record["fifo"] = fifo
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
        record["holder"] = {**selected[0], "state": "starting", "since": now}
    return record


def branch(pr, sha, attempt):
    return f"{TRAIN_PREFIX}q-{pr}-{sha[:12]}-{attempt}"


def landed_matches(commit, base, tree):
    return [p["sha"] for p in commit["parents"]] == [base] and commit["tree"][
        "sha"
    ] == tree
