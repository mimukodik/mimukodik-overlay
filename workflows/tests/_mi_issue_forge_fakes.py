"""In-memory fakes for the mi-issue-forge tests: durable context, tracker,
GitHub, scripted agents and scripted humans. Default agents give answers that
pass schemas.py."""

from __future__ import annotations

import copy
import inspect
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.events import (
    BELL_EVENT_TYPE,
    EVENT_TYPE,
    issue_topic,
    slot_topic,
    token_kind,
)
from workflows.mi_issue_forge.github import GitHubError
from workflows.mi_issue_forge.tracker import (
    LabelActor,
    MissingLabelError,
    TrackerComment,
    TrackerIssue,
)


class WouldSuspend(BaseException):
    """A fake wait would suspend without a scripted wake."""


class FakeWaitError(BaseException):
    """A fake wait violates its test contract."""


def _topic_key(topic: dict[str, str]) -> tuple[tuple[str, str], ...]:
    normalized = dict(topic)
    if normalized.get("kind") == "github_ci":
        normalized["repository"] = normalized["repository"].lower()
        normalized["head_sha"] = normalized["head_sha"].lower()
    return tuple(sorted(normalized.items()))


class TurnError(RuntimeError):
    """A failed agent turn as the workflow host raises it: the terminal
    event's detail (status, error, error_code, reason) in `.detail`."""

    def __init__(self, error: str = "", **detail: Any) -> None:
        super().__init__(
            f"agent turn exec for thread t ended with session.execution_failed: {error}"
        )
        self.detail = {"status": "session.execution_failed", "error": error, **detail}


def agent_text(payload: dict[str, Any]) -> str:
    return f"Done.\n\n```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"


class Clock:
    def __init__(self, day: str = "2026-01-01", hour: int = 0) -> None:
        self.n = 0
        self.day = day
        self.hour = hour

    def peek(self) -> str:
        """The current time without moving the clock."""
        h = self.hour + self.n // 3600
        return f"{self.day}T{h:02d}:{(self.n // 60) % 60:02d}:{self.n % 60:02d}.000Z"

    def now(self) -> str:
        self.n += 1
        h = self.hour + self.n // 3600
        return f"{self.day}T{h:02d}:{(self.n // 60) % 60:02d}:{self.n % 60:02d}.000Z"


class FakeTracker:
    name = "linear"

    def __init__(
        self,
        clock: Clock,
        *,
        key: str = "ENG-1",
        status_kind: str = "triage",
        status_name: str = "Triage",
    ) -> None:
        self.clock = clock
        self.on_write: Callable[[str], None] | None = None
        self.issue = TrackerIssue(
            id="issue-uuid-1",
            key=key,
            title="Fix the login button",
            description="The login button does nothing on Safari.",
            url=f"https://linear.example/{key}",
            team_id="team-1",
            team_key=key.split("-")[0],
            status_kind=status_kind,
            status_name=status_name,
            triage_entered_at="2026-01-01T00:00:00.000Z",
            attachments=(
                {"title": "Figma: login screen", "url": "https://figma.example/login"},
            ),
        )
        self.labels: dict[str, bool] = {}  # name -> added by human
        self.added_at: dict[str, str] = {}  # name -> when it was last added
        self.removed_by: dict[str, bool] = {}  # name -> last removed by human
        self.removed_at: dict[str, str] = {}
        self.label_names: list[str] = []
        self.comments: list[TrackerComment] = []
        self.statuses: list[str] = []
        self.status_kinds = {
            "In Progress": "started",
            "Done": "completed",
            "Triage": "triage",
            "Backlog": "backlog",
            "Todo": "unstarted",
            "In Review": "started",
            "Canceled": "canceled",
            "Duplicate": "canceled",
        }
        self.moves: list[dict[str, str]] = []
        self.mutations = 0
        self.fail_comments = 0
        #: Other issues of the team (the slot holders), by id.
        self.other_issues: dict[str, TrackerIssue] = {}
        #: Every issue id read through get_issue, in order.
        self.issue_reads: list[str] = []
        #: Who added a label on another issue: (issue id, label) -> actor.
        self.other_actors: dict[tuple[str, str], LabelActor] = {}
        #: When people changed labels (last_human_activity).
        self.human_label_times: list[str] = []
        #: When set, only these labels exist.
        self.known_labels: set[str] | None = None
        #: Every label change by the workflow: ("add" | "remove", name).
        self.label_events: list[tuple[str, str]] = []
        #: Shared event log (prompts and workflow comments in order).
        self.log: list[dict[str, str]] = []

    # helpers for scripted humans ---------------------------------------------
    def human_status(self, name: str) -> None:
        self.moves.append(
            {"from": self.issue.status_name, "to": name, "at": self.clock.peek()}
        )
        self.issue = TrackerIssue(
            **{
                **self.issue.to_dict(),
                "status_name": name,
                "status_kind": self.status_kinds[name],
            }
        )

    def status_history(self, issue):
        return list(self.moves)

    def human_add(self, name: str) -> None:
        self.human_label_times.append(self.clock.peek())
        self.added_at[name] = self.clock.peek()
        self.labels[name] = True
        if name not in self.label_names:
            self.label_names.append(name)

    def human_remove(self, name: str) -> None:
        self.human_label_times.append(self.clock.peek())
        self.removed_at[name] = self.clock.peek()
        self.removed_by[name] = True
        self.labels.pop(name, None)
        if name in self.label_names:
            self.label_names.remove(name)

    def human_comment(self, body: str, author: str = "Ada") -> None:
        self.comments.append(
            TrackerComment(
                id=f"c{len(self.comments) + 1}",
                body=body,
                author=author,
                from_workflow=False,
                created_at=self.clock.now(),
            )
        )

    def bot_add(self, name: str) -> None:
        """Another integration adds a label (not a person, not the workflow)."""
        self.added_at[name] = self.clock.peek()
        self.labels[name] = False
        if name not in self.label_names:
            self.label_names.append(name)

    def bot_remove(self, name: str) -> None:
        """Another integration removes a label (not a person, not the workflow)."""
        self.removed_at[name] = self.clock.peek()
        self.removed_by[name] = False
        self.labels.pop(name, None)
        if name in self.label_names:
            self.label_names.remove(name)

    def bodies(self) -> list[str]:
        return [c.body for c in self.comments if c.from_workflow]

    # IssueTracker -------------------------------------------------------------
    def get_issue(self, issue_id: str) -> TrackerIssue:
        self.issue_reads.append(issue_id)
        if issue_id in self.other_issues:
            return self.other_issues[issue_id]
        assert issue_id == self.issue.id
        return TrackerIssue(
            **{**self.issue.to_dict(), "labels": tuple(self.label_names)}  # type: ignore[arg-type]
        )

    def create_label(self, name):
        if self.known_labels is not None:
            self.known_labels.add(name)

    def delete_label(self, name):
        if self.known_labels is not None:
            self.known_labels.discard(name)

    def add_label(self, issue, name):
        if self.known_labels is not None and name not in self.known_labels:
            raise MissingLabelError(issue.team_key, name)
        self.mutations += 1
        if self.on_write:
            self.on_write(issue.id)
        self.label_events.append(("add", name))
        self.labels[name] = False
        if name not in self.label_names:
            self.label_names.append(name)

    def remove_label(self, issue, name):
        if self.known_labels is not None and name not in self.known_labels:
            raise MissingLabelError(issue.team_key, name)
        self.mutations += 1
        if self.on_write:
            self.on_write(issue.id)
        self.label_events.append(("remove", name))
        if name in self.labels:
            self.removed_at[name] = self.clock.peek()
        self.removed_by[name] = False
        self.labels.pop(name, None)
        if name in self.label_names:
            self.label_names.remove(name)

    def comment(self, issue, body):
        if self.fail_comments > 0:
            self.fail_comments -= 1
            raise RuntimeError("tracker is down")
        self.mutations += 1
        if self.on_write:
            self.on_write(issue.id)
        comment = TrackerComment(
            id=f"c{len(self.comments) + 1}",
            body=body,
            author="pixi",
            from_workflow=True,
            created_at=self.clock.now(),
        )
        self.comments.append(comment)
        self.log.append({"kind": "comment", "name": "comment", "text": body})
        return comment

    def list_comments(self, issue):
        return list(self.comments)

    def set_status(self, issue, name: str) -> str:
        self.mutations += 1
        if self.on_write:
            self.on_write(issue.id)
        kind = self.status_kinds[name]
        self.moves.append(
            {"from": self.issue.status_name, "to": name, "at": self.clock.peek()}
        )
        self.statuses.append(
            "in_progress"
            if name == "In Progress"
            else "done"
            if name == "Done"
            else name
        )
        self.issue = TrackerIssue(
            **{
                **self.issue.to_dict(),
                "status_kind": kind,
                "status_name": name,
                "labels": (),
            }  # type: ignore[arg-type]
        )
        return name

    def last_human_activity(self, issue):
        times = [c.created_at for c in self.comments if not c.from_workflow]
        return max(times + self.human_label_times, default="")

    def label_actor(self, issue, name, *, removed=False):
        if issue.id in self.other_issues:
            return self.other_actors.get(
                (issue.id, name), LabelActor(added=False, by_human=False)
            )
        if removed:
            if name not in self.removed_by:
                return LabelActor(added=False, by_human=False)
            human = self.removed_by[name]
            return LabelActor(
                added=True,
                by_human=human,
                actor_name="Ada" if human else "pixi",
                added_at=self.removed_at.get(name, ""),
            )
        if name not in self.labels:
            return LabelActor(added=False, by_human=False)
        human = self.labels[name]
        return LabelActor(
            added=True,
            by_human=human,
            actor_name="Ada" if human else "pixi",
            added_at=self.added_at.get(name, ""),
        )


@dataclass
class FakePull:
    repo: str
    number: int
    branch: str
    base: str
    merged: bool = False
    #: GitHub login of whoever merged the pull request ("" when unknown).
    merged_by: str = ""
    closed: bool = False


GREEN = [{"name": "test", "status": "completed", "conclusion": "success"}]
RED = [{"name": "test", "status": "completed", "conclusion": "failure"}]

#: The four status names the configuration requires, as environment variables.
STATUS_ENV = {
    "MI_ISSUE_FORGE_STATUS_TRIAGE": "Triage",
    "MI_ISSUE_FORGE_STATUS_IN_PROGRESS": "In Progress",
    "MI_ISSUE_FORGE_STATUS_DONE": "Done",
    "MI_ISSUE_FORGE_STATUS_CANCELED": "Canceled",
}

#: The same names as ForgeConfig keyword arguments.
STATUS_FIELDS = {
    "status_triage": "Triage",
    "status_in_progress": "In Progress",
    "status_done": "Done",
    "status_canceled": "Canceled",
}


class FakeGitHub:
    def __init__(self) -> None:
        self.repos: dict[str, dict[str, Any]] = {
            "acme/api": {"default_branch": "main"},
            "acme/web": {"default_branch": "main"},
        }
        self.branches: dict[tuple[str, str], str] = {}
        self.pulls: dict[tuple[str, int], FakePull] = {}
        #: The description of every pull request the workflow opened.
        self.pr_bodies: dict[tuple[str, int], str] = {}
        #: Check runs per head sha, consumed one read at a time (last one sticks).
        self.ci: dict[str, list[list[dict[str, Any]]]] = {}
        self.ci_default: list[dict[str, Any]] = GREEN
        self.ci_attempts: dict[str, int] = {}
        #: Per repository: the CI of every new head until the queue is empty.
        self.ci_by_repo: dict[str, list[list[dict[str, Any]]]] = {}
        self.mergeable_states: dict[str, list[str]] = {}
        self.files: dict[str, list[dict[str, Any]]] = {}
        self.merges: list[dict[str, Any]] = []
        self.merge_results: list[dict[str, Any]] = []
        self.deleted: list[tuple[str, str]] = []
        self.updated: list[tuple[str, int]] = []
        self.update_branch_ok = True
        self.closed: list[tuple[str, int]] = []
        self.reruns: list[tuple[str, str]] = []
        #: Commit subject per sha, as `compare` reports it.
        self.commit_subjects: dict[str, str] = {}
        #: Committer e-mail per sha (default: the agents' committer).
        self.commit_committers: dict[str, str] = {}
        self.sha_n = 0
        self.fail_repo_reads = 0

    def push(self, repo: str, branch: str) -> str:
        self.sha_n += 1
        sha = f"sha{self.sha_n:04d}"
        self.branches[(repo, branch)] = sha
        queue = self.ci_by_repo.get(repo)
        if queue:
            self.ci[sha] = [queue.pop(0)]
        return sha

    # GitHubClient surface -------------------------------------------------------
    def repo(self, full_name):
        if self.fail_repo_reads > 0:
            self.fail_repo_reads -= 1
            raise RuntimeError("network down")
        if full_name not in self.repos:
            raise GitHubError(404, "Not Found")
        return {
            "full_name": full_name,
            **self.repos[full_name],
            "private": True,
            "can_push": True,
        }

    def branch_head(self, full_name, branch):
        return self.branches.get((full_name, branch))

    def delete_branch(self, full_name, branch):
        self.deleted.append((full_name, branch))
        return True

    def compare(self, full_name, base, head):
        subject = self.commit_subjects.get(head, f"fix: change in {full_name}")
        committer = self.commit_committers.get(
            head, "347982630+mi-issue-forge[bot]@users.noreply.github.com"
        )
        return [{"sha": head, "subject": subject, "committer_email": committer}]

    def find_open_pull(self, full_name, branch):
        if full_name not in self.repos:
            raise GitHubError(404, "Not Found")
        for pull in self.pulls.values():
            if (
                pull.repo == full_name
                and pull.branch == branch
                and not pull.merged
                and not pull.closed
            ):
                return self.pull(full_name, pull.number)
        return None

    def any_pull_exists(self, full_name, branch):
        if full_name not in self.repos:
            raise GitHubError(404, "Not Found")
        return any(
            pull.repo == full_name and pull.branch == branch
            for pull in self.pulls.values()
        )

    def create_pull(self, full_name, *, head, base, title, body):
        for pull in self.pulls.values():
            if (
                pull.repo == full_name
                and pull.branch == head
                and not pull.merged
                and not pull.closed
            ):
                return self.pull(full_name, pull.number)
        number = len(self.pulls) + 1
        self.pulls[(full_name, number)] = FakePull(full_name, number, head, base)
        self.pr_bodies[(full_name, number)] = body
        return self.pull(full_name, number)

    def pull(self, full_name, number):
        if (full_name, number) not in self.pulls:
            raise GitHubError(404, "Not Found")
        pull = self.pulls[(full_name, number)]
        queue = self.mergeable_states.get(full_name) or []
        state = queue[0] if queue else "clean"
        return {
            "number": number,
            "url": f"https://github.com/{full_name}/pull/{number}",
            "state": "closed" if pull.merged or pull.closed else "open",
            "merged": pull.merged,
            "merged_by": pull.merged_by,
            "draft": False,
            "mergeable": None if state == "unknown" else state != "dirty",
            "mergeable_state": state,
            "head_ref": pull.branch,
            "head_sha": self.branches.get((full_name, pull.branch), ""),
            "base_ref": pull.base,
            "changed_lines": sum(
                f["additions"] + f["deletions"]
                for f in self.pull_files(full_name, number)
            ),
        }

    def pull_files(self, full_name, number):
        return self.files.get(
            full_name,
            [
                {
                    "filename": "src/button.ts",
                    "status": "modified",
                    "additions": 5,
                    "deletions": 1,
                }
            ],
        )

    def close_pull(self, full_name, number):
        self.pulls[(full_name, number)].closed = True
        self.closed.append((full_name, number))
        return self.pull(full_name, number)

    def update_branch(self, full_name, number, expected_head_sha):
        self.updated.append((full_name, number))
        if not self.update_branch_ok:
            return False
        pull = self.pulls[(full_name, number)]
        self.push(full_name, pull.branch)
        return True

    def merge_pull(self, full_name, number, *, sha, method, title, message):
        if self.merge_results:
            return self.merge_results.pop(0)
        pull = self.pulls[(full_name, number)]
        if self.branches.get((full_name, pull.branch)) != sha:
            return {"merged": False, "status": 409, "message": "head moved"}
        pull.merged = True
        self.merges.append(
            {"repo": full_name, "number": number, "sha": sha, "method": method}
        )
        return {"merged": True, "sha": f"merge-{sha}"}

    def check_runs(self, full_name, sha):
        if sha in self.ci:
            queue = self.ci[sha]
            rows = queue.pop(0) if len(queue) > 1 else queue[0]
        else:
            rows = self.ci_default
        attempt = self.ci_attempts.get(sha, 1)
        return [
            {"app": "github-actions", "id": 1000 * attempt + i, **row}
            for i, row in enumerate(rows, 1)
        ]

    def statuses(self, full_name, sha):
        return []

    def failed_runs(self, full_name, sha):
        runs = self.check_runs(full_name, sha)
        return [
            {
                "id": 7,
                "name": r["name"],
                "url": f"https://github.com/{full_name}/actions/runs/7",
            }
            for r in runs
            if r.get("conclusion") == "failure"
        ]

    def rerun_failed_jobs(self, full_name, sha):
        self.reruns.append((full_name, sha))
        names = [r["name"] for r in self.failed_runs(full_name, sha)]
        self.ci[sha] = [list(GREEN)]
        self.ci_attempts[sha] = self.ci_attempts.get(sha, 1) + 1
        return names

    def advance_mergeable(self, full_name: str) -> None:
        queue = self.mergeable_states.get(full_name)
        if queue:
            queue.pop(0)


Responder = Callable[["World", str, dict[str, Any]], Any]


@dataclass
class World:
    clock: Clock = field(default_factory=Clock)
    self_rings: bool = False
    suspend_probe: bool = False
    pending_rings: list[dict[str, str]] = field(default_factory=list)
    bells: dict[str, dict[str, Any]] = field(default_factory=dict)
    wait_timeouts: list[tuple[str, int | None]] = field(default_factory=list)
    on_subscribe: Callable[[World, str, Any], None] | None = None
    before_wait: Callable[[World, str, str], None] | None = None
    tracker: FakeTracker | None = None
    github: FakeGitHub = field(default_factory=FakeGitHub)
    responses: dict[str, list[Responder]] = field(default_factory=dict)
    humans: dict[str, list[Callable[[World], None]]] = field(default_factory=dict)
    agent_calls: list[dict[str, Any]] = field(default_factory=list)
    waits: list[str] = field(default_factory=list)
    sleeps: list[str] = field(default_factory=list)
    on_sleep: Callable[[World, str], None] | None = None
    #: Fake wall clock (seconds) read by the engine inside steps.
    now: float = 1_000_000.0
    #: Whether the CI bell rings (else the wait times out).
    ci_events: bool = True
    ci_waits: list[tuple[str, int | None]] = field(default_factory=list)
    on_ci_wait: Callable[[World, str], None] | None = None
    #: Gate waits that time out (lost webhooks) before the scripted human acts.
    gate_timeouts: int = 0
    thread_prompts: dict[str, str] = field(default_factory=dict)
    #: Plan repositories the default planner returns.
    plan_repos: list[str] = field(default_factory=lambda: ["acme/api"])
    #: The workflow's key-value store (ctx.kv_*), shared by every run.
    kv: dict[str, Any] = field(default_factory=dict)
    #: Every kv_put: (key, saved phase).
    kv_puts: list[tuple[str, str]] = field(default_factory=list)
    #: State kv calls that fail before they reach the store (the slot record
    #: is not affected).
    kv_failures: int = 0
    #: Writes of the slot record that find it changed by another run.
    slot_conflicts: int = 0
    slot_rings: list[str] = field(default_factory=list)
    #: The slot record's store fails: every read or write of it raises, until
    #: the test turns it back.
    slot_store_down: bool = False
    #: Every read or write of the slot record, whether it reached the store.
    slot_calls: int = 0
    #: Called after a refused slot write found the record changed: the
    #: competing run's write is simulated here.
    on_slot_conflict: Callable[[World], None] | None = None
    #: Called when a gate wait times out, before the workflow looks again.
    on_gate_timeout: Callable[[World], None] | None = None
    #: The forge receiver's pixi-priority doorbell: called at each wait for it (the
    #: grace period, a new issue's slot wait); True when it rings. Latched
    #: like the runtime: once rung, every later wait returns at once.
    #: Called at each slot bell wait before it times out, with the bell: the
    #: test may hand a slot over and emit the bell there (another run).
    on_bell_wait: Callable[[World, str], None] | None = None
    bell_waits: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.tracker is None:
            self.tracker = FakeTracker(self.clock)
        if self.self_rings:
            self.tracker.on_write = lambda issue_id: self.pending_rings.append(
                issue_topic(issue_id)
            )

    def ring(self, topic: dict[str, str]) -> None:
        key = _topic_key(topic)
        for bell in self.bells.values():
            if not bell["fired"] and key in bell["topics"]:
                bell["fired"] = True
                bell["payload"] = {"topic": [dict(key)]}

    def deliver_pending_rings(self) -> None:
        pending, self.pending_rings = self.pending_rings, []
        for topic in pending:
            self.ring(topic)

    # scripted agents ----------------------------------------------------------
    def agent(self, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        meta = kwargs.get("metadata") or {}
        role = meta.get("forge_role", "")
        step = meta.get("forge_step", "")
        self.agent_calls.append(
            {"role": role, "step": step, "text": text, "kwargs": kwargs}
        )
        self.tracker.log.append({"kind": "prompt", "name": step, "text": text})
        key = role
        thread = str(kwargs.get("thread_key") or "")
        if ".restart" in step:
            # A stop continuation carries its task even when the conversation is lost.
            if ".repair" in step:
                key = f"{role}.repair"
            text = self.thread_prompts.get(thread, text)
            if "-----BEGIN TASK-----\n\n" in text:
                text = text.split("-----BEGIN TASK-----\n\n", 1)[1].rsplit(
                    "\n\n-----END TASK-----", 1
                )[0]
            self.thread_prompts[thread] = text
        elif step.endswith(".repair"):
            # A repair turn continues the sandbox: the agent still has the
            # original prompt, which is what the scripted responder reads.
            key = f"{role}.repair"
            text = self.thread_prompts.get(thread, text)
        elif ".continue" in step:
            # Going on after a provider error, in the same sandbox: the
            # scripted responder answers the original prompt of its role.
            text = self.thread_prompts.get(thread, text)
        else:
            self.thread_prompts[thread] = text
        queue = self.responses.get(key)
        if queue:
            responder = queue.pop(0) if len(queue) > 1 else queue[0]
        else:
            responder = DEFAULTS.get(key) or DEFAULTS[role]
        value = responder(self, text, kwargs)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, dict):
            value = agent_text(value)
        self.tracker.log.append({"kind": "answer", "name": step, "text": value})
        return {"result_text": value, "execution_id": f"exec-{len(self.agent_calls)}"}

    # scripted humans -----------------------------------------------------------
    def on_wait(self, name: str, correlation: str) -> dict[str, Any]:
        token = correlation.rsplit(":", 1)[-1]
        kind = token_kind(token)
        self.waits.append(token)
        queue = self.humans.get(kind) or []
        if not queue:
            last = self.tracker.bodies()[-1] if self.tracker.bodies() else ""
            raise AssertionError(
                f"workflow waits on gate {token} but no human action is scripted; "
                f"last comment:\n{last}"
            )
        queue.pop(0)(self)
        return {"label": token}

    def roles(self) -> list[str]:
        return [c["role"] for c in self.agent_calls]

    def calls(self, role: str) -> list[dict[str, Any]]:
        return [c for c in self.agent_calls if c["role"] == role]


# prompt parsing ------------------------------------------------------------------

_SCOPE_RE = re.compile(
    r"^- (?P<repo>[\w.-]+/[\w.-]+): run `git-branch .*?`git checkout -B (?P<branch>\S+) origin/(?P=branch)`",
    re.MULTILINE,
)


def scope_of(text: str) -> list[tuple[str, str]]:
    """(repo, branch) of every working copy the prompt names."""
    return [(m.group("repo"), m.group("branch")) for m in _SCOPE_RE.finditer(text)]


def ids_of(text: str, prefix: str) -> list[str]:
    return re.findall(rf"^- ({prefix}\d+):", text, re.MULTILINE)


# default agent behaviour -------------------------------------------------------


def default_plan(repos: list[str]) -> dict[str, Any]:
    return {
        "status": "plan",
        "questions": [],
        "summary": "Wire the Safari click handler.",
        "context": "Safari users cannot log in.",
        "repositories": [
            {
                "repo": r,
                "reason": "button lives here",
                "changes": ["fix handler"],
                "files": ["src/button.ts"],
            }
            for r in repos
        ],
        "approach": ["fix handler", "add test"],
        "acceptance_criteria": ["clicking logs in on Safari"],
        "test_plan": ["unit test for handler"],
        "risks": [],
        "reuse": [{"what": "onPress helper", "path": "src/press.ts"}],
        "out_of_scope": ["the signup form"],
        "ui": {
            "touches_ui": False,
            "kind": "none",
            "before_recording": False,
            "reason": "only the handler changes; nothing looks or works differently",
        },
    }


def _plan(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return default_plan(world.plan_repos)


def _re_plan(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    plan = default_plan(world.plan_repos)
    plan["responses"] = [
        {"request": i, "outcome": "changed", "response": "done"}
        for i in ids_of(text, "[OH]")
    ]
    return plan


def _check_pass(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": "pass", "summary": "Looks right.", "objections": []}


def repo_entry(repo: str, branch: str, sha: str, **extra: Any) -> dict[str, Any]:
    return {
        "repo": repo,
        "status": "pushed" if sha else "no_changes",
        "branch": branch,
        "head_sha": sha,
        "commits": [f"fix: change in {repo}"] if sha else [],
        "checks": [{"command": "npm test", "result": "pass"}],
        "summary": f"pushed {repo}" if sha else f"nothing to change in {repo}",
        **extra,
    }


def change_answer(entries: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "status": "done",
        "repositories": entries,
        "deviations": [],
        "questions": [],
        "responses": [],
        **extra,
    }


def push_all(world: World, text: str, **repo_extra: Any) -> list[dict[str, Any]]:
    return [
        repo_entry(repo, branch, world.github.push(repo, branch), **repo_extra)
        for repo, branch in scope_of(text)
    ]


def _implement(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return change_answer(push_all(world, text))


DIAGNOSIS = {
    "failure_type": "test",
    "root_cause": "the handler ignored touch events",
    "attempted": ["listen to pointer events"],
    "log_excerpt": "expected true, got false",
}


def _ci_fix(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return change_answer(push_all(world, text, diagnosis=dict(DIAGNOSIS)))


def _conflict(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return change_answer(
        push_all(
            world,
            text,
            resolutions=[{"file": "src/button.ts", "rationale": "kept both handlers"}],
        )
    )


def _security_fix(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return change_answer(
        push_all(world, text),
        responses=[
            {
                "finding": i,
                "outcome": "fixed",
                "response": "escaped",
                "test": "test_xss",
            }
            for i in ids_of(text, "S")
        ],
    )


def _change_requests(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return change_answer(
        push_all(world, text),
        responses=[
            {"request": i, "outcome": "changed", "response": "done"}
            for i in ids_of(text, "R")
        ],
    )


UPLOADS = "https://uploads.linear.app/ws-1"


def recording(moment: str, kind: str = "video") -> dict[str, Any]:
    ext = "webm" if kind == "video" else "png"
    return {
        "moment": moment,
        "kind": kind,
        "url": f"{UPLOADS}/{moment}.{ext}",
        "shows": f"the login button {moment} the fix",
    }


def ui_verification(
    recordings: list[dict[str, Any]] | None = None,
    missing: list[dict[str, Any]] | None = None,
    browser_test: str = "done",
) -> dict[str, Any]:
    return {
        "browser_test": browser_test,
        "summary": "clicked the login button in Safari: it logs in",
        "recordings": recordings if recordings is not None else [],
        "missing": missing or [],
    }


def finder(name: str, result: str = "no_findings") -> dict[str, Any]:
    summary = {
        "findings": "reported findings",
        "no_findings": "found nothing",
        "not_reported": "no result arrived",
    }[result]
    return {"finder": name, "result": result, "summary": summary}


def review_entry(
    repo: str,
    branch: str,
    sha: str = "",
    *,
    code: list[dict[str, Any]] | None = None,
    security: list[dict[str, Any]] | None = None,
    finders: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    entry = repo_entry(repo, branch, sha)
    entry["summary"] = "reviewed"
    if finders is None:
        finders = [
            finder("correctness", "findings" if code else "no_findings"),
            finder("conventions"),
        ]
    entry["code_review"] = {"level": "high", "finders": finders, "findings": code or []}
    entry["security_review"] = {"findings": security or []}
    return entry


def review_answer(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"status": "done", "repositories": entries, "blockers": []}


def _review(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return review_answer([review_entry(r, b) for r, b in scope_of(text)])


def code_finding(**overrides: Any) -> dict[str, Any]:
    finding = {
        "file": "src/button.ts",
        "line": 3,
        "summary": "missing await",
        "failure_scenario": "the click resolves before login",
        "category": "correctness",
        "outcome": "fixed",
        "skip_reason": "",
    }
    finding.update(overrides)
    return finding


def security_finding(**overrides: Any) -> dict[str, Any]:
    finding = {
        "file": "src/button.ts",
        "line": 9,
        "severity": "high",
        "category": "xss",
        "description": "label is rendered as HTML",
        "exploit_scenario": "a crafted name runs script",
        "recommendation": "escape the label",
        "confidence": 9,
    }
    finding.update(overrides)
    return finding


_FILE_RE = re.compile(r"^- (?P<repo>[\w.-]+/[\w.-]+):(?P<file>\S+) \(\+", re.MULTILINE)


def risk_answer(text: str, level: str = "low", **overrides: Any) -> dict[str, Any]:
    answer = {
        "level": level,
        "confidence": 9,
        "changes": [
            {
                "repo": m.group("repo"),
                "file": m.group("file"),
                "category": "local_fix",
                "reason": "small",
            }
            for m in _FILE_RE.finditer(text)
        ],
        "risk_signals": [],
        "reasons": ["tiny local change"],
    }
    answer.update(overrides)
    return answer


def _risk_low(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return risk_answer(text)


DEFAULTS: dict[str, Responder] = {
    "planner": _plan,
    "re_planner": _re_plan,
    "plan_check": _check_pass,
    "implement": _implement,
    "ci_fix": _ci_fix,
    "fix": _change_requests,
    "security_fix": _security_fix,
    "conflict": _conflict,
    "review": _review,
    "risk": _risk_low,
}


# scripted human actions ----------------------------------------------------------


def approve_plan(world: World) -> None:
    world.tracker.human_add(labels.PLAN_APPROVED)


def approve_review(world: World) -> None:
    world.tracker.human_add(labels.REVIEW_APPROVED)


def request_changes(label: str, comment: str) -> Callable[[World], None]:
    def act(world: World) -> None:
        world.tracker.human_comment(comment)
        world.tracker.human_add(label)

    return act


def answer(comment: str, label: str = labels.NEEDS_INPUT) -> Callable[[World], None]:
    def act(world: World) -> None:
        world.tracker.human_comment(comment)
        world.tracker.human_remove(label)

    return act


def resolve_human(
    extra: Callable[[World], None] | None = None,
) -> Callable[[World], None]:
    def act(world: World) -> None:
        if extra:
            extra(world)
        world.tracker.human_remove(labels.NEEDS_HUMAN)

    return act


_UNSET: Any = object()


class FakeContext:
    """Mimics the durable context: steps, sleeps and waits are checkpointed by name."""

    workflow_name = "mi_issue_forge"
    task_id = "task-0001-abcd"
    run_id = "run-0001"

    def __init__(self, world: World, memo: dict[str, Any] | None = None) -> None:
        self.world = world
        self.memo: dict[str, Any] = memo if memo is not None else {}
        self.seen: set[str] = set()
        self.step_names: list[str] = []
        #: ctx.log calls: event, level and fields.
        self.logs: list[dict[str, Any]] = []
        self.thread_status_script: list[Any] = []
        self.thread_status_calls: list[str] = []

    async def thread_status(self, thread_key: str) -> dict[str, Any]:
        self.thread_status_calls.append(thread_key)
        value = self.thread_status_script.pop(0) if self.thread_status_script else True
        if isinstance(value, Exception):
            raise value
        return {"exists": value}

    async def run_status(self, task_id: str) -> dict[str, Any]:
        state = getattr(self.world, "run_states", {}).get(task_id, "running")
        if isinstance(state, Exception):
            raise state
        return {"active": state in ("pending", "running", "sleeping"), "state": state}

    def log(self, event: str, *, level: str = "info", **fields: Any) -> None:
        assert level in ("info", "warn", "error"), level
        self.logs.append({"event": event, "level": level, "fields": fields})

    def _claim(self, name: str) -> None:
        if name in self.seen:
            raise AssertionError(f"duplicate durable step name {name!r}")
        self.seen.add(name)
        self.step_names.append(name)

    async def step(self, name: str, fn: Callable[[], Any]) -> Any:
        self._claim(name)
        if name in self.memo:
            return self.memo[name]
        value = fn()
        if inspect.isawaitable(value):
            value = await value
        value = json.loads(json.dumps(value))  # checkpoints must be JSON
        self.memo[name] = value
        return value

    async def sleep(self, name: str, seconds: int) -> None:
        self._claim(name)
        if name in self.memo:
            return
        self.world.now += seconds
        self.world.sleeps.append(name)
        if self.world.on_sleep:
            self.world.on_sleep(self.world, name)
        self.memo[name] = True

    async def subscribe_bell(
        self, event_type: str, correlation_id: str, topics: list[dict[str, str]]
    ) -> dict[str, bool]:
        assert event_type == BELL_EVENT_TYPE
        assert 1 <= len(topics) <= 100
        bell = self.world.bells.setdefault(
            correlation_id, {"topics": set(), "fired": False}
        )
        fired = bell["fired"]
        bell["topics"].update(_topic_key(topic) for topic in topics)
        self.world.deliver_pending_rings()
        if self.world.on_subscribe:
            self.world.on_subscribe(self.world, correlation_id, topics)
        self.world.deliver_pending_rings()
        return {"subscribed": True, "fired": fired}

    async def wait_for_event(
        self, name: str, event_type: str, correlation_id: str, *, timeout=None
    ):
        """Like the runtime: an event is checkpointed, a timeout is not."""
        self._claim(name)
        if name in self.memo:
            return self.memo[name]
        if event_type == BELL_EVENT_TYPE:
            self.world.deliver_pending_rings()
            self.world.wait_timeouts.append((name, timeout))
            is_slot = token_kind(correlation_id) == "slot"
            is_ci = token_kind(correlation_id) == "ci"
            if is_ci:
                self.world.ci_waits.append((correlation_id, timeout))
            if is_slot:
                self.world.bell_waits.append(name)
            if self.world.before_wait:
                self.world.before_wait(self.world, name, correlation_id)
            bell = self.world.bells[correlation_id]
            if bell["fired"]:
                self.world.waits.append(correlation_id.rsplit(":", 1)[-1])
                payload = bell["payload"]
            elif is_ci:
                if timeout is None:
                    raise FakeWaitError("a wait without a timeout")
                if self.world.ci_events:
                    self.world.now += 30
                    if self.world.on_ci_wait:
                        self.world.on_ci_wait(self.world, correlation_id)
                    payload = {"topic": []}
                else:
                    self.world.now += timeout
                    self.world.sleeps.append(name)
                    if self.world.on_sleep:
                        self.world.on_sleep(self.world, name)
                    raise RuntimeError(
                        f"timed out waiting for event {correlation_id!r}"
                    )
            elif is_slot:
                record = copy.deepcopy(self.world.kv.get("slots:linear"))
                states = copy.deepcopy(getattr(self.world, "run_states", {}))
                tracker = self.world.tracker
                issues = copy.deepcopy(
                    (tracker.issue, tracker.label_names, tracker.other_issues)
                )
                self.world.sleeps.append(name)
                if self.world.on_bell_wait:
                    self.world.on_bell_wait(self.world, correlation_id)
                if self.world.on_sleep:
                    self.world.on_sleep(self.world, name)
                topics = bell["topics"]
                if (
                    record != self.world.kv.get("slots:linear")
                    and _topic_key(slot_topic("linear")) in topics
                ):
                    self.world.ring(slot_topic("linear"))
                for task, state in getattr(self.world, "run_states", {}).items():
                    if states.get(task, "running") != state and state not in (
                        "pending",
                        "running",
                        "sleeping",
                    ):
                        self.world.ring({"kind": "task_end", "task_id": task})
                old_issue, old_labels, old_others = issues
                if (old_issue, old_labels) != (tracker.issue, tracker.label_names):
                    self.world.ring(issue_topic(tracker.issue.id))
                for issue, current in tracker.other_issues.items():
                    if old_others.get(issue) != current:
                        self.world.ring(issue_topic(issue))
                self.world.deliver_pending_rings()
                if not bell["fired"]:
                    message = f"bell {correlation_id}: the run would wait forever"
                    if self.world.suspend_probe:
                        raise WouldSuspend(message)
                    raise FakeWaitError(message)
                payload = bell["payload"]
            elif self.world.gate_timeouts > 0:
                if timeout is None:
                    raise FakeWaitError("a wait without a timeout")
                self.world.gate_timeouts -= 1
                self.world.now += timeout
                if self.world.on_gate_timeout:
                    self.world.on_gate_timeout(self.world)
                raise RuntimeError(f"timed out waiting for event {correlation_id!r}")
            else:
                try:
                    payload = self.world.on_wait(name, correlation_id)
                    self.world.ring(issue_topic(self.world.tracker.issue.id))
                except AssertionError as exc:
                    if self.world.suspend_probe:
                        raise WouldSuspend(str(exc)) from exc
                    raise
        else:
            assert event_type == EVENT_TYPE
            if self.world.gate_timeouts > 0:
                self.world.gate_timeouts -= 1
                self.world.now += timeout or 0
                if self.world.on_gate_timeout:
                    self.world.on_gate_timeout(self.world)
                raise RuntimeError(f"timed out waiting for event {correlation_id!r}")
            payload = self.world.on_wait(name, correlation_id)
        self.memo[name] = payload
        return payload

    def _kv_fail(self, key: str) -> None:
        if key.startswith("slots:"):
            self.world.slot_calls += 1
            if self.world.slot_store_down:
                raise RuntimeError("context RPC failed: slot store unavailable")
        if self.world.kv_failures > 0 and not key.startswith("slots:"):
            self.world.kv_failures -= 1
            raise RuntimeError("context RPC failed: kv store unavailable")

    async def kv_get(self, key: str) -> Any:
        self._kv_fail(key)
        return json.loads(json.dumps(self.world.kv.get(key)))

    async def kv_put(
        self, key: str, value: Any, *, expected: Any = _UNSET, notify_slot=None
    ) -> bool:
        """Like api-rs: with `expected`, a compare-and-swap."""
        if notify_slot is not None:
            if expected is _UNSET:
                raise ValueError("notify_slot requires expected")
            assert key == f"slots:{notify_slot}"
        self._kv_fail(key)
        if key.startswith("slots:") and self.world.slot_conflicts > 0:
            # Another run wrote the record between this run's read and write.
            self.world.slot_conflicts -= 1
            record = dict(self.world.kv.get(key) or {"holders": {}, "queue": []})
            record["touched"] = record.get("touched", 0) + 1
            self.world.kv[key] = record
            if self.world.on_slot_conflict:
                self.world.on_slot_conflict(self.world)
        if expected is not _UNSET and self.world.kv.get(key) != expected:
            return False
        self.world.kv[key] = json.loads(json.dumps(value))
        if notify_slot is not None:
            self.world.slot_rings.append(notify_slot)
            topic = slot_topic(notify_slot)
            if self.world.self_rings:
                self.world.pending_rings.append(topic)
            else:
                self.world.ring(topic)
        if not key.startswith("slots:"):
            self.world.kv_puts.append((key, str((value or {}).get("phase") or "")))
        return True

    async def kv_delete(self, key: str) -> None:
        self._kv_fail(key)
        self.world.kv.pop(key, None)

    async def agent_turn(self, text: str, **kwargs: Any) -> dict[str, Any]:
        return self.world.agent(text, kwargs)
