"""Reconcile a finished head with the queue App's GitHub reviews."""

from datetime import datetime
from html import escape
import re

from workflows.merge_queue.github import REPO, ROOT
from workflows.merge_queue.logic import candidate, latest_runs, review_details, verdict

BOT = "mimukodik-merge-queue[bot]"
TRAIN_PR = re.compile(rf"https://github\.com/{REPO}/pull/([0-9]+)")
NOTICE_ERROR = "notice: "


def reviewed(review, marker):
    return (
        (review.get("user") or {}).get("login") == BOT
        and review.get("state") == "COMMENTED"
        and marker in (review.get("body") or "").splitlines()
    )


def red_details(gh, head, red_at):
    # The terminal status already links the train, including after its ref is deleted.
    for status in gh.pages(f"/commits/{head}/statuses"):
        if (
            status["context"] != "merge-queue" or status["state"] != "failure"
            or (status.get("creator") or {}).get("login") != BOT
            or datetime.fromisoformat(status["created_at"]).timestamp() > red_at
        ):
            continue
        url = status.get("target_url") or ""
        train = TRAIN_PR.fullmatch(url)
        if not train:
            continue
        tip = gh.pull(int(train[1]))["head"]["sha"]
        details = []
        for run in latest_runs(gh.runs(tip, train=True)):
            if run["status"] == "completed" and run["conclusion"] not in {
                "success", "neutral", "skipped", "cancelled",
            }:
                run_id, attempt = run["id"], run.get("run_attempt")
                link = f"https://github.com/{REPO}/actions/runs/{run_id}"
                if attempt:
                    link += f"/attempts/{attempt}"
                jobs = gh.jobs(run_id, attempt)
                details.append(f"[Train run {run_id}]({link})")
                details.extend(f"- <code>{escape(j['name'])}</code> (job {j['id']})" for j in jobs)
        return "\n".join(details) if details else f"[Train PR]({url}). Failed job details are unavailable."
    return "The train link and failed job details are unavailable."


def reconcile(gh, pr, entry):
    head = entry["head"]
    kind, attempt = ("stale", 1) if entry.get("stale") else ("red", entry["reds"])
    marker = f"<!-- mimukodik-merge-queue-notice v1 pr={pr} head={head} kind={kind} attempt={attempt} -->"
    path = f"/pulls/{pr}/reviews"
    if gh.pull(pr)["head"]["sha"] != head:
        return False
    if any(reviewed(review, marker) for review in gh.pages(path)):
        return True

    if kind == "red":
        details = red_details(gh, head, entry["red_at"])
        next_step = (
            "If the failure is outside your change, file it as a flake first. "
            "Search for a duplicate and include both job IDs and the failing lines inline. "
            "Then add and remove `hold` to retry this head once. Otherwise push a fix."
            if attempt == 1 else "This head was red twice. A new head is needed."
        )
        body = f"The merge train failed for head `{head}`.\n\n{details}\n\n{next_step}"
    elif verdict(gh.runs(head)) != "green":
        return False

    pull = gh.pull(pr)
    if pull["head"]["sha"] != head or pull["state"] != "open":
        return False
    if kind == "stale":
        result, sha = review_details(pull)
        if not candidate(pull) or result != "other-commit":
            return False
        named = f"names `{sha}`" if sha else "does not name a valid commit"
        body = (
            f"The accepted review in the PR body {named}, but the head is `{head}`. "
            "The queue skips this PR until the verdict names the head."
        )
    posted = gh.request("POST", ROOT + path, json={
        "event": "COMMENT",
        "commit_id": head,
        "body": f"{body}\n\nMerge queue (mimukodik-overlay), automated.\n\n{marker}",
    })
    return reviewed(posted, marker)
