"""In-memory fakes for the mi-issue-forge tests: durable context, tracker,
GitHub, scripted agents and scripted humans."""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.events import CI_EVENT_TYPE, EVENT_TYPE, token_kind
from workflows.mi_issue_forge.github import GitHubError
from workflows.mi_issue_forge.tracker import LabelActor, TrackerComment, TrackerIssue


def agent_text(payload: dict[str, Any]) -> str:
    return f"Done.\n\n```json\n{json.dumps(payload)}\n```"


class Clock:
    def __init__(self) -> None:
        self.n = 0

    def now(self) -> str:
        self.n += 1
        return f"2026-01-01T{self.n // 3600:02d}:{(self.n // 60) % 60:02d}:{self.n % 60:02d}.000Z"


class FakeTracker:
    name = "linear"

    def __init__(
        self, clock: Clock, *, key: str = "ENG-1", status_kind: str = "triage"
    ) -> None:
        self.clock = clock
        self.issue = TrackerIssue(
            id="issue-uuid-1",
            key=key,
            title="Fix the login button",
            description="The login button does nothing on Safari.",
            url=f"https://linear.example/{key}",
            team_id="team-1",
            team_key=key.split("-")[0],
            status_kind=status_kind,
            status_name="Triage",
            triage_entered_at="2026-01-01T00:00:00.000Z",
            attachments=(
                {"title": "Figma: login screen", "url": "https://figma.example/login"},
            ),
        )
        self.labels: dict[str, bool] = {}  # name -> added by human
        self.removed_by: dict[str, bool] = {}  # name -> last removed by human
        self.label_names: list[str] = []
        self.comments: list[TrackerComment] = []
        self.statuses: list[str] = []
        self.ensured = 0
        self.mutations = 0

    # helpers for scripted humans ---------------------------------------------
    def human_add(self, name: str) -> None:
        self.labels[name] = True
        if name not in self.label_names:
            self.label_names.append(name)

    def human_remove(self, name: str) -> None:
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

    def bodies(self) -> list[str]:
        return [c.body for c in self.comments if c.from_workflow]

    # IssueTracker -------------------------------------------------------------
    def get_issue(self, issue_id: str) -> TrackerIssue:
        assert issue_id == self.issue.id
        return TrackerIssue(
            **{**self.issue.to_dict(), "labels": tuple(self.label_names)}  # type: ignore[arg-type]
        )

    def ensure_labels(self, issue, specs):
        self.ensured += 1
        return list(specs)

    def add_label(self, issue, name):
        self.mutations += 1
        self.labels[name] = False
        if name not in self.label_names:
            self.label_names.append(name)

    def remove_label(self, issue, name):
        self.mutations += 1
        if name in self.labels:
            self.removed_by[name] = False
        self.labels.pop(name, None)
        if name in self.label_names:
            self.label_names.remove(name)

    def comment(self, issue, body):
        self.mutations += 1
        comment = TrackerComment(
            id=f"c{len(self.comments) + 1}",
            body=body,
            author="pixi",
            from_workflow=True,
            created_at=self.clock.now(),
        )
        self.comments.append(comment)
        return comment

    def list_comments(self, issue):
        return list(self.comments)

    def set_status(self, issue, target):
        self.mutations += 1
        self.statuses.append(target)
        self.issue = TrackerIssue(
            **{
                **self.issue.to_dict(),
                "status_kind": "started" if target == "in_progress" else "completed",
                "labels": (),
            }  # type: ignore[arg-type]
        )
        return "In Progress" if target == "in_progress" else "Done"

    def bot_remove(self, name: str) -> None:
        """Another integration removes a label (not a person, not the workflow)."""
        self.removed_by[name] = False
        self.labels.pop(name, None)
        if name in self.label_names:
            self.label_names.remove(name)

    def label_actor(self, issue, name, *, removed=False):
        if removed:
            if name not in self.removed_by:
                return LabelActor(added=False, by_human=False)
            human = self.removed_by[name]
            return LabelActor(
                added=True, by_human=human, actor_name="Ada" if human else "pixi"
            )
        if name not in self.labels:
            return LabelActor(added=False, by_human=False)
        human = self.labels[name]
        return LabelActor(
            added=True, by_human=human, actor_name="Ada" if human else "pixi"
        )


@dataclass
class FakePull:
    repo: str
    number: int
    branch: str
    base: str
    merged: bool = False
    closed: bool = False


class FakeGitHub:
    def __init__(self) -> None:
        self.repos: dict[str, dict[str, Any]] = {
            "acme/api": {"default_branch": "main"},
            "acme/web": {"default_branch": "main"},
        }
        self.branches: dict[tuple[str, str], str] = {}
        self.pulls: dict[tuple[str, int], FakePull] = {}
        self.ci: dict[str, list[dict[str, Any]]] = {}
        self.ci_default: list[dict[str, Any]] = [
            {"name": "test", "status": "completed", "conclusion": "success"}
        ]
        self.ci_fail_all = False
        self.mergeable_states: dict[str, list[str]] = {}
        self.files: dict[str, list[dict[str, Any]]] = {}
        self.merges: list[dict[str, Any]] = []
        self.deleted: list[tuple[str, str]] = []
        self.updated: list[tuple[str, int]] = []
        self.update_branch_ok = True
        self.closed: list[tuple[str, int]] = []
        self.sha_n = 0

    def push(self, repo: str, branch: str) -> str:
        self.sha_n += 1
        sha = f"sha{self.sha_n:04d}"
        self.branches[(repo, branch)] = sha
        return sha

    # GitHubClient surface -------------------------------------------------------
    def repo(self, full_name):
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
        return self.pull(full_name, number)

    def pull(self, full_name, number):
        pull = self.pulls[(full_name, number)]
        queue = self.mergeable_states.get(full_name) or []
        state = queue[0] if queue else "clean"
        return {
            "number": number,
            "url": f"https://github.com/{full_name}/pull/{number}",
            "state": "closed" if pull.merged or pull.closed else "open",
            "merged": pull.merged,
            "draft": False,
            "mergeable": None if state == "unknown" else state != "dirty",
            "mergeable_state": state,
            "head_ref": pull.branch,
            "head_sha": self.branches.get((full_name, pull.branch), ""),
            "base_ref": pull.base,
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
            return queue.pop(0) if len(queue) > 1 else queue[0]
        if self.ci_fail_all:
            return [{"name": "test", "status": "completed", "conclusion": "failure"}]
        return list(self.ci_default)

    def statuses(self, full_name, sha):
        return []

    def advance_mergeable(self, full_name: str) -> None:
        queue = self.mergeable_states.get(full_name)
        if queue:
            queue.pop(0)


Responder = Callable[["World", str, dict[str, Any]], Any]


@dataclass
class World:
    clock: Clock = field(default_factory=Clock)
    tracker: FakeTracker | None = None
    github: FakeGitHub = field(default_factory=FakeGitHub)
    responses: dict[str, list[Responder]] = field(default_factory=dict)
    reviews: list[list[dict[str, Any]]] = field(default_factory=list)
    humans: dict[str, list[Callable[[World], None]]] = field(default_factory=dict)
    agent_calls: list[dict[str, Any]] = field(default_factory=list)
    review_calls: int = 0
    waits: list[str] = field(default_factory=list)
    sleeps: list[str] = field(default_factory=list)
    on_sleep: Callable[[World, str], None] | None = None
    #: Fake wall clock (seconds) read by the engine inside steps.
    now: float = 1_000_000.0
    #: Whether githubbot's ci-completed event arrives (else the wait times out).
    ci_events: bool = True
    ci_waits: list[str] = field(default_factory=list)
    #: Gate waits that time out (lost webhooks) before the scripted human acts.
    gate_timeouts: int = 0

    def __post_init__(self) -> None:
        if self.tracker is None:
            self.tracker = FakeTracker(self.clock)

    # scripted agents ----------------------------------------------------------
    def agent(self, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        meta = kwargs.get("metadata") or {}
        role = meta.get("forge_role", "")
        step = meta.get("forge_step", "")
        self.agent_calls.append(
            {"role": role, "step": step, "text": text, "kwargs": kwargs}
        )
        if step.endswith(".repair"):
            role = f"{role}.repair"
        queue = self.responses.get(role)
        responder = (
            (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else DEFAULTS[role]
        )
        value = responder(self, text, kwargs)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, dict):
            value = agent_text(value)
        return {"result_text": value, "execution_id": f"exec-{len(self.agent_calls)}"}

    def run_agents(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        self.review_calls += 1
        findings = self.reviews.pop(0) if self.reviews else []
        results = []
        for index, item in enumerate(items):
            self.agent_calls.append(
                {
                    "role": "review",
                    "step": item["name"],
                    "text": item["text"],
                    "kwargs": item,
                }
            )
            mine = findings if index == 0 else []
            results.append(
                {
                    "index": index,
                    "name": item["name"],
                    "ok": True,
                    "result": {
                        "result_text": agent_text({"summary": "ok", "findings": mine})
                    },
                }
            )
        return {"results": results, "succeeded": len(items), "failed": 0}

    # scripted humans -----------------------------------------------------------
    def on_wait(self, name: str, correlation: str) -> dict[str, Any]:
        token = correlation.rsplit(":", 1)[-1]
        kind = token_kind(token)
        self.waits.append(token)
        queue = self.humans.get(kind) or []
        if not queue:
            raise AssertionError(
                f"workflow waits on gate {token} but no human action is scripted"
            )
        queue.pop(0)(self)
        return {"label": token}

    def roles(self) -> list[str]:
        return [c["role"] for c in self.agent_calls]


# default agent behaviour -------------------------------------------------------


def _plan(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return default_plan(["acme/api"])


def default_plan(repos: list[str]) -> dict[str, Any]:
    return {
        "status": "plan",
        "summary": "Wire the Safari click handler.",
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
    }


def _check_pass(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": "pass", "summary": "Looks right.", "objections": []}


def push_responder(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    thread = kwargs["thread_key"]
    repo = (
        thread.split(":")[3]
        if thread.startswith("mi-issue-forge-impl:")
        else "acme/api"
    )
    match = re.search(r"pixi/eng-1-[0-9a-z]+", text)
    branch = match.group(0) if match else "pixi/eng-1"
    sha = world.github.push(repo, branch)
    return {
        "status": "pushed",
        "branch": branch,
        "head_sha": sha,
        "summary": f"pushed {repo}",
        "responses": [],
    }


def _risk_low(world: World, text: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    return {"level": "low", "reasons": ["tiny local change"]}


DEFAULTS: dict[str, Responder] = {
    "planner": _plan,
    "plan_check": _check_pass,
    "implement": push_responder,
    "ci_fix": push_responder,
    "fix": push_responder,
    "conflict": push_responder,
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


class FakeContext:
    """Mimics the durable context: steps, sleeps and waits are checkpointed by name."""

    task_id = "task-0001-abcd"
    run_id = "run-0001"

    def __init__(self, world: World, memo: dict[str, Any] | None = None) -> None:
        self.world = world
        self.memo: dict[str, Any] = memo if memo is not None else {}
        self.seen: set[str] = set()
        self.step_names: list[str] = []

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

    async def wait_for_event(
        self, name: str, event_type: str, correlation_id: str, *, timeout=None
    ):
        """Like the runtime: an event is checkpointed, a timeout is not."""
        self._claim(name)
        if name in self.memo:
            return self.memo[name]
        if event_type == CI_EVENT_TYPE:
            self.world.ci_waits.append(correlation_id)
            if not self.world.ci_events:
                self.world.now += timeout or 0
                raise RuntimeError(f"timed out waiting for event {correlation_id!r}")
            self.world.now += 30
            payload: Any = {"failed": False, "failing": []}
        else:
            assert event_type == EVENT_TYPE
            if self.world.gate_timeouts > 0:
                self.world.gate_timeouts -= 1
                self.world.now += timeout or 0
                raise RuntimeError(f"timed out waiting for event {correlation_id!r}")
            payload = self.world.on_wait(name, correlation_id)
        self.memo[name] = payload
        return payload

    async def agent_turn(self, text: str, **kwargs: Any) -> dict[str, Any]:
        return self.world.agent(text, kwargs)

    async def run_agents(
        self, items: list[dict[str, Any]], *, max_concurrency: int | None = None
    ):
        return self.world.run_agents(items)
