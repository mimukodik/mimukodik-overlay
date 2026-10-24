"""The mi-issue-forge delivery state machine.

Phases: start → plan (+ automatic check, gate 1) → implement → open PRs →
[CI → AI review → risk → (gate 2) → merge] until merged → done.

Durability rules (the handler may replay from the top after any suspension):
- Every external call runs inside `ctx.step` with a deterministic name built
  from a monotonic sequence, so a replay reuses the checkpointed result.
- A failed call is checkpointed as a failure value, never raised out of the
  step, so a replay takes exactly the same path; the retry runs under the next
  step name. After the retries a person is asked to help (pixi-needs-human).
- Agent turns carry stable `message_id` / `idempotency_key` values derived from
  the step name, so a replayed turn returns the original execution.
- Waits with a timeout run inside a step, so the timeout outcome is
  checkpointed too.
- Wall-clock time is only read inside steps; sampling hashes the issue id.
"""

from __future__ import annotations

import asyncio
import inspect
import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.agent_output import (
    choice,
    dict_list,
    extract_json_object,
    str_list,
)
from workflows.mi_issue_forge.ci import CiResult, evaluate_ci
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.events import (
    CI_EVENT_TYPE,
    EVENT_TYPE,
    ci_correlation_id,
    correlation_id,
    gate_token,
    latest_run,
    run_marker,
    run_tag,
)
from workflows.mi_issue_forge.github import GitHubClient, GitHubError
from workflows.mi_issue_forge.labels import LABEL_SPECS
from workflows.mi_issue_forge.messages import Messages
from workflows.mi_issue_forge.prompts import (
    REPAIR_PROMPT,
    REVIEW_LENSES,
    blocker_fix_prompt,
    change_request_prompt,
    ci_fix_prompt,
    conflict_prompt,
    implement_prompt,
    plan_check_prompt,
    planner_prompt,
    review_prompt,
    risk_prompt,
)
from workflows.mi_issue_forge.risk import (
    RiskDecision,
    decide,
    hard_rule_reasons,
    is_sampled,
    normalize_level,
)
from workflows.mi_issue_forge.tracker import (
    IssueTracker,
    LabelActor,
    TrackerComment,
    TrackerIssue,
)

CHANGE_STATUSES = ("pushed", "no_changes", "question", "blocked")
SEVERITIES = ("blocker", "should-fix", "nit")

# Labels a new run removes when it starts, so nothing from an earlier run
# (an old approval, a stale risk level) carries over.
STALE_LABELS = tuple(
    name for name in LABEL_SPECS if name not in (labels.SKIP, labels.HUMAN_REVIEW)
)
# Decision labels cleared right before a gate is posted: only a decision made
# for this gate counts.
# Gates a person opens by removing a label (the others: by adding one).
REMOVAL_GATES = frozenset({"input", "human"})
GATE_DECISION_LABELS: dict[str, tuple[str, ...]] = {
    "plan": (labels.PLAN_APPROVED, labels.PLAN_CHANGES),
    "review": (labels.REVIEW_APPROVED, labels.REVIEW_CHANGES),
}
PR_URL_RE = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)")
TIMEOUT_MARKER = "timed out waiting for event"
# Pauses between in-process retries of one external call (seconds).
RETRY_DELAYS: tuple[float, ...] = (2.0, 10.0)


class StopRun(Exception):
    """Ends the run early (pixi-skip)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ForgeEngine:
    def __init__(
        self,
        ctx: Any,
        *,
        cfg: ForgeConfig,
        tracker: IssueTracker,
        github: GitHubClient,
        issue_id: str,
        trigger: str = "",
        triage_key: str = "",
    ) -> None:
        self.ctx = ctx
        self.cfg = cfg
        self.tracker = tracker
        self.github = github
        self.issue_id = issue_id
        self.trigger = trigger
        self.triage_key = triage_key
        self.tag = run_tag(str(getattr(ctx, "task_id", "") or ""))
        self.my_run = ""
        self.retry_delays = RETRY_DELAYS
        self.now_fn: Callable[[], float] = time.time
        self._escalating = False
        self.msgs = Messages(cfg.language)
        self.issue: TrackerIssue | None = None
        self.plan: dict[str, Any] = {}
        self.repo_info: dict[str, dict[str, Any]] = {}
        self.prs: list[dict[str, Any]] = []
        self.review_findings: list[dict[str, Any]] = []
        self.approved_by = ""
        self._seq = 0
        self._gate_seq: dict[str, int] = {}
        self._fresh: dict[str, int] = {}
        self._last_actor = ""

    # ------------------------------------------------------------------ plumbing

    def _name(self, label: str) -> str:
        self._seq += 1
        return f"{self._seq:04d}:{label}"

    async def _attempt(
        self, name: str, fn: Callable[[], Any], *, retries: int | None = None
    ) -> dict[str, Any]:
        """One checkpointed call. Errors are retried in process, then returned
        as `{"ok": False, "error": ...}` instead of raised, so a replay reads
        the same outcome and follows the same path."""
        delays = self.retry_delays if retries is None else self.retry_delays[:retries]

        async def run() -> dict[str, Any]:
            error = ""
            for attempt in range(len(delays) + 1):
                try:
                    value = fn()
                    if inspect.isawaitable(value):
                        value = await value
                    return {"ok": True, "value": value}
                except Exception as exc:  # noqa: BLE001 - checkpointed as a failure value
                    error = f"{exc.__class__.__name__}: {exc}"[:800]
                if attempt < len(delays) and delays[attempt] > 0:
                    await asyncio.sleep(delays[attempt])
            return {"ok": False, "error": error}

        return await self.ctx.step(name, run)

    async def _step(self, label: str, fn: Callable[[], Any]) -> Any:
        """Run an external call; on failure ask a person, then try again."""
        while True:
            data = await self._attempt(self._name(label), fn)
            if data.get("ok"):
                return data.get("value")
            await self._on_failure(label, str(data.get("error") or ""))

    async def _on_failure(self, label: str, error: str) -> None:
        if self._escalating:
            # The tracker itself is failing while we report a failure: wait
            # quietly and let the caller retry.
            await self._sleep(f"retry.{label}", self.cfg.failure_retry_seconds)
            return
        self._escalating = True
        try:
            await self.needs_human(self.msgs.technical_failure_title(label), [error])
        finally:
            self._escalating = False

    async def _sleep(self, label: str, seconds: int) -> None:
        await self.ctx.sleep(self._name(label), seconds)

    async def _wait(
        self, label: str, event_type: str, correlation: str, timeout: int
    ) -> bool:
        """Wait for a durable event or the timeout; True when the event came.

        The wait runs inside a step so the timeout outcome is checkpointed:
        the runtime does not record timeouts itself.
        """
        name = self._name(label)

        async def run() -> dict[str, Any]:
            try:
                await self.ctx.wait_for_event(
                    f"{name}:wait", event_type, correlation, timeout=timeout
                )
            except RuntimeError as exc:
                if TIMEOUT_MARKER in str(exc):
                    return {"event": False}
                raise
            return {"event": True}

        data = await self.ctx.step(name, run)
        return bool(data.get("event"))

    async def _now(self, label: str) -> float:
        return float(await self.ctx.step(self._name(f"clock.{label}"), self.now_fn))

    @property
    def key(self) -> str:
        if self.issue and self.issue.key:
            return self.issue.key
        return self.issue_id

    def _thread(self, role: str, suffix: str = "", *, fresh: bool = False) -> str:
        thread = f"mi-issue-forge-{role}:{self.key}:{self.tag}"
        if suffix:
            thread += f":{suffix}"
        if fresh:
            self._fresh[role] = self._fresh.get(role, 0) + 1
            thread += f":{self._fresh[role]}"
        return thread

    def _require_issue(self) -> TrackerIssue:
        if self.issue is None:
            raise RuntimeError("issue not loaded")
        return self.issue

    # ---------------------------------------------------------------- tracker ops

    async def read_issue(self) -> TrackerIssue:
        issue_id = self.issue_id
        data = await self._step(
            "issue.read", lambda: self.tracker.get_issue(issue_id).to_dict()
        )
        self.issue = TrackerIssue.from_dict(data)
        return self.issue

    async def comment(self, body: str) -> TrackerComment:
        issue = self._require_issue()
        data = await self._step(
            "comment", lambda: self.tracker.comment(issue, body).to_dict()
        )
        return TrackerComment.from_dict(data)

    async def add_label(self, name: str) -> None:
        issue = self._require_issue()

        def add() -> bool:
            self.tracker.add_label(issue, name)
            return True

        await self._step(f"label.add.{name}", add)

    async def remove_label(self, name: str) -> None:
        issue = self._require_issue()

        def remove() -> bool:
            self.tracker.remove_label(issue, name)
            return True

        await self._step(f"label.remove.{name}", remove)

    async def remove_labels_present(self, names: Sequence[str]) -> None:
        issue = self._require_issue()
        for name in names:
            if issue.has(name):
                await self.remove_label(name)

    async def list_comments(self) -> list[TrackerComment]:
        issue = self._require_issue()
        data = await self._step(
            "comments.list",
            lambda: [c.to_dict() for c in self.tracker.list_comments(issue)],
        )
        return [TrackerComment.from_dict(c) for c in data]

    async def human_comments_since(self, anchor: TrackerComment) -> list[str]:
        comments = await self.list_comments()
        return [
            f"{c.author or 'someone'}: {c.body.strip()}"
            for c in comments
            if not c.from_workflow
            and c.body.strip()
            and c.created_at > anchor.created_at
        ]

    async def guard(self) -> TrackerIssue:
        issue = await self.read_issue()
        if self.my_run:
            comments = await self.list_comments()
            newest = latest_run([c.body for c in comments if c.from_workflow])
            if newest and newest != self.my_run:
                # A newer run owns the issue now (it re-entered Triage).
                raise StopRun("superseded")
        if issue.has(labels.SKIP):
            await self.comment(self.msgs.stopped_by_skip())
            raise StopRun("pixi_skip")
        return issue

    # --------------------------------------------------------------------- gates

    def _next_token(self, kind: str) -> str:
        self._gate_seq[kind] = self._gate_seq.get(kind, 0) + 1
        return gate_token(self.tag, kind, self._gate_seq[kind])

    async def _gate_outcome(
        self, kind: str, issue: TrackerIssue, anchor: TrackerComment
    ) -> tuple[str, str] | None:
        """(outcome, label to verify) when the gate's condition holds."""
        if kind == "comment":
            if await self.human_comments_since(anchor):
                return ("commented", "")
            return None
        if kind == "plan":
            if issue.has(labels.PLAN_CHANGES):
                return ("changes", labels.PLAN_CHANGES)
            if issue.has(labels.PLAN_APPROVED):
                return ("approved", labels.PLAN_APPROVED)
        elif kind == "review":
            if issue.has(labels.REVIEW_CHANGES):
                return ("changes", labels.REVIEW_CHANGES)
            if issue.has(labels.REVIEW_APPROVED):
                return ("approved", labels.REVIEW_APPROVED)
        elif kind == "input":
            if not issue.has(labels.NEEDS_INPUT):
                return ("answered", labels.NEEDS_INPUT)
        elif kind == "human":
            if not issue.has(labels.NEEDS_HUMAN):
                return ("resolved", labels.NEEDS_HUMAN)
        return None

    async def gate(
        self, kind: str, body: Callable[[str], str]
    ) -> tuple[str, TrackerComment]:
        """Post the gate comment and wait until a human opens the gate.

        The tracker ingress rings the doorbell (a `mi-issue-forge-signal` event); the
        gate also re-checks every `gate_recheck_seconds` in case a webhook was
        lost. Waiting is silent and has no time limit.
        """
        decision_labels = GATE_DECISION_LABELS.get(kind, ())
        if decision_labels:
            await self.read_issue()
            await self.remove_labels_present(decision_labels)
        token = self._next_token(kind)
        anchor = await self.comment(body(token))
        spent = False
        while True:
            issue = await self.guard()
            outcome = await self._gate_outcome(kind, issue, anchor)
            if outcome is not None:
                result, label = outcome
                if not label:
                    return result, anchor
                # input/human gates open when their label is removed; the
                # others when a decision label is added. Either way only a
                # person's change counts.
                removed = kind in REMOVAL_GATES
                actor_data = await self._step(
                    f"label.actor.{label}",
                    lambda label=label, issue=issue, removed=removed: (
                        self.tracker.label_actor(
                            issue, label, removed=removed
                        ).to_dict()
                    ),
                )
                actor = LabelActor.from_dict(actor_data)
                if actor.by_human:
                    self._last_actor = actor.actor_name
                    return result, anchor
                token = self._next_token(kind)
                if removed:
                    await self.add_label(label)
                    await self.comment(self.msgs.unverified_removal(label, token))
                else:
                    await self.remove_label(label)
                    await self.comment(self.msgs.unverified_label(label, token))
                spent = False
                continue
            if spent:
                # The doorbell rang but the condition does not hold; events are
                # latched per token, so open a fresh one.
                token = self._next_token(kind)
                await self.comment(self.msgs.still_waiting(token))
            spent = await self._wait(
                f"gate.{token}",
                EVENT_TYPE,
                correlation_id(self.tracker.name, issue.id, token),
                self.cfg.gate_recheck_seconds,
            )

    async def ask_input(self, questions: Sequence[str]) -> list[str]:
        await self.add_label(labels.NEEDS_INPUT)
        _, anchor = await self.gate("input", lambda t: self.msgs.question(questions, t))
        return await self.human_comments_since(anchor)

    async def needs_human(self, title: str, details: Sequence[str]) -> None:
        await self.add_label(labels.NEEDS_HUMAN)
        await self.gate("human", lambda t: self.msgs.needs_human(title, details, t))

    async def change_requests(self, anchor: TrackerComment, label: str) -> list[str]:
        """Comments that explain a `*-changes` decision; waits for one if missing."""
        requests = await self.human_comments_since(anchor)
        if requests:
            return requests
        await self.gate("comment", lambda t: self.msgs.comment_request(label, t))
        return await self.human_comments_since(anchor)

    # -------------------------------------------------------------------- agents

    def _agent_kwargs(self, role: str, label: str) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "harness": self.cfg.harness,
            "model": self.cfg.model,
            "reasoning": self.cfg.effort(role),
            "max_duration_ms": self.cfg.agent_max_duration_ms,
            "metadata": {
                "forge_role": role,
                "forge_step": label,
                "forge_issue": self.key,
                "forge_tracker": self.tracker.name,
            },
        }
        if self.cfg.agent_principal:
            kwargs["principal"] = self.cfg.agent_principal
        return kwargs

    async def _agent_turn(
        self, role: str, label: str, prompt: str, thread: str
    ) -> tuple[bool, str, str]:
        """(ok, result text, error). A failed turn is checkpointed as a failure."""
        name = self._name(f"agent.{label}")
        task = str(getattr(self.ctx, "task_id", "") or "")

        async def run() -> dict[str, Any]:
            message_id = f"mi-issue-forge:{task}:{name}"
            result = await self.ctx.agent_turn(
                prompt,
                thread_key=thread,
                message_id=message_id,
                idempotency_key=message_id,
                **self._agent_kwargs(role, label),
            )
            return {
                "result_text": str((result or {}).get("result_text") or ""),
                "execution_id": str((result or {}).get("execution_id") or ""),
            }

        data = await self._attempt(name, run, retries=0)
        if not data.get("ok"):
            return False, "", str(data.get("error") or "agent turn failed")
        value = data.get("value") or {}
        return True, str(value.get("result_text") or ""), ""

    async def agent(
        self, role: str, label: str, prompt: str, thread: str
    ) -> dict[str, Any]:
        """Run one agent turn and return its JSON block.

        A failed turn or an unparseable answer is retried once (with a repair
        prompt for missing JSON); after that a human is asked to help.
        """
        while True:
            error = ""
            for _round in range(2):
                ok, text, error = await self._agent_turn(role, label, prompt, thread)
                if not ok:
                    continue
                parsed = extract_json_object(text)
                if parsed is None:
                    ok, text, error = await self._agent_turn(
                        role, f"{label}.repair", REPAIR_PROMPT, thread
                    )
                    if not ok:
                        continue
                    parsed = extract_json_object(text)
                if parsed is not None:
                    return parsed
                error = "the agent answer had no valid JSON block"
            await self.needs_human(
                self.msgs.technical_failure_title(label), [error[:500]]
            )

    # --------------------------------------------------------------------- start

    async def start(self) -> str:
        """Returns "" when the run proceeds, otherwise the skip reason."""
        await self._sleep("grace", self.cfg.grace_seconds)
        issue = await self.read_issue()
        if issue.status_kind != "triage":
            return "not_in_triage"
        if (
            self.triage_key
            and issue.triage_entered_at
            and issue.triage_entered_at != self.triage_key
        ):
            # The issue left Triage and came back during the grace period; the
            # run started for the newer Triage entry takes over.
            return "superseded"
        if issue.has(labels.SKIP):
            return "pixi_skip"
        await self._step(
            "labels.ensure", lambda: self.tracker.ensure_labels(issue, LABEL_SPECS)
        )
        await self.remove_labels_present(STALE_LABELS)
        await self._step(
            "status.in_progress", lambda: self.tracker.set_status(issue, "in_progress")
        )
        run_id = str(getattr(self.ctx, "run_id", "") or self.tag)
        started = await self.comment(self.msgs.started(run_id))
        self.my_run = run_marker(started.body) or run_id
        await self.close_superseded_prs()
        return ""

    async def close_superseded_prs(self) -> None:
        """Close pull requests that earlier runs on this issue left open."""
        comments = await self.list_comments()
        seen: list[tuple[str, int]] = []
        for comment in comments:
            if not comment.from_workflow:
                continue
            for repo, number in PR_URL_RE.findall(comment.body):
                if (repo, int(number)) not in seen:
                    seen.append((repo, int(number)))
        prefix = f"{self.cfg.branch_prefix}{self.key.lower()}"
        closed: list[str] = []
        for repo, number in seen:

            def close(repo: str = repo, number: int = number) -> dict[str, Any]:
                try:
                    info = self.github.pull(repo, number)
                except (GitHubError, ValueError) as exc:
                    return {"closed": False, "error": str(exc)}
                head = str(info.get("head_ref") or "")
                if (
                    info.get("state") != "open"
                    or not head.startswith(prefix)
                    or head == self._branch()
                ):
                    return {"closed": False}
                self.github.close_pull(repo, number)
                self.github.delete_branch(repo, head)
                return {"closed": True, "url": str(info.get("url") or "")}

            result = await self._step(f"github.pr.supersede.{repo}.{number}", close)
            if result.get("closed"):
                closed.append(str(result.get("url") or f"{repo}#{number}"))
        if closed:
            await self.comment(self.msgs.superseded_prs(closed))

    # ---------------------------------------------------------------------- plan

    def _plan_repos(self, plan: Mapping[str, Any]) -> list[str]:
        repos: list[str] = []
        for entry in dict_list(plan.get("repositories")):
            repo = str(entry.get("repo") or "").strip().strip("/")
            if repo.count("/") == 1 and repo not in repos:
                repos.append(repo)
        return repos

    async def _check_repos(self, repos: Sequence[str]) -> list[str]:
        unreachable = []
        for repo in repos:

            def probe(repo: str = repo) -> dict[str, Any]:
                try:
                    return {"ok": True, **self.github.repo(repo)}
                except (GitHubError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}

            info = await self._step(f"github.repo.{repo}", probe)
            if info.get("ok"):
                self.repo_info[repo] = info
            else:
                unreachable.append(repo)
        return unreachable

    async def plan_phase(self) -> dict[str, Any]:
        previous_plan: dict[str, Any] | None = None
        objections: list[str] = []
        feedback: list[str] = []
        check_round = 0
        planner_thread = self._thread("plan")
        while True:
            await self.guard()
            comments = await self.list_comments()
            plan = await self.agent(
                "planner",
                "plan",
                planner_prompt(
                    self._require_issue(),
                    comments,
                    language=self.cfg.language,
                    previous_plan=previous_plan,
                    check_objections=objections,
                    human_feedback=feedback,
                ),
                planner_thread,
            )
            status = choice(
                plan.get("status"), ("plan", "question", "not_actionable"), "question"
            )
            repos = self._plan_repos(plan) if status == "plan" else []
            if status != "plan" or not repos:
                questions = str_list(plan.get("questions")) or str_list(
                    plan.get("summary")
                )
                feedback = feedback + await self.ask_input(questions)
                objections = []
                continue
            unreachable = await self._check_repos(repos)
            if unreachable:
                feedback = feedback + await self.ask_input(
                    self.msgs.unreachable_repos(unreachable)
                )
                objections = []
                continue

            check_round += 1
            check = await self.agent(
                "plan_check",
                "plancheck",
                plan_check_prompt(
                    self._require_issue(), comments, plan, language=self.cfg.language
                ),
                self._thread("plancheck", fresh=True),
            )
            verdict = choice(check.get("verdict"), ("pass", "fail"), "fail")
            if verdict == "fail" and check_round < self.cfg.plan_max_rounds:
                previous_plan = plan
                objections = [
                    f"[{o.get('severity', '?')}] {o.get('text', '')}"
                    for o in dict_list(check.get("objections"))
                ] or str_list(check.get("summary"))
                continue

            check_failed = verdict == "fail"
            if check_failed:
                await self.add_label(labels.PLAN_CHECK_FAILED)
            await self.add_label(labels.PLAN_READY)
            outcome, anchor = await self.gate(
                "plan",
                lambda t, plan=plan, check=check, check_failed=check_failed: (
                    self.msgs.plan(
                        plan,
                        check,
                        check_failed=check_failed,
                        token=t,
                        rounds=self.cfg.plan_max_rounds,
                    )
                ),
            )
            await self.remove_label(labels.PLAN_READY)
            if check_failed:
                await self.remove_label(labels.PLAN_CHECK_FAILED)
            if outcome == "approved":
                self.plan = plan
                return plan
            feedback = await self.change_requests(anchor, labels.PLAN_CHANGES)
            previous_plan = plan
            objections = []
            check_round = 0

    # ----------------------------------------------------------------- implement

    def _branch(self) -> str:
        # One branch per run: a superseded run's agent may still push to its own.
        return f"{self.cfg.branch_prefix}{self.key.lower()}-{self.tag[:8]}"

    async def _run_change_agent(
        self,
        role: str,
        label: str,
        pr: Mapping[str, Any],
        make_prompt: Callable[[Sequence[str]], str],
        title: str,
    ) -> str:
        """Run an implement/fix turn until it pushes or reports no changes.

        Questions go to the tracker (pixi-needs-input); `blocked` asks a human
        to help (pixi-needs-human) and then tries again. Returns the final
        status ("pushed" or "no_changes").
        """
        answers: list[str] = []
        while True:
            await self.guard()
            result = await self.agent(
                role, label, make_prompt(answers), str(pr["thread"])
            )
            status = choice(result.get("status"), CHANGE_STATUSES, "blocked")
            if status == "question":
                questions = str_list(result.get("questions")) or str_list(
                    result.get("summary")
                )
                answers = answers + await self.ask_input(questions)
                continue
            if status == "blocked":
                details = str_list(result.get("summary")) + str_list(
                    result.get("questions")
                )
                await self.needs_human(
                    self.msgs.agent_blocked_title(str(pr["repo"])), details
                )
                continue
            if status == "pushed":
                await self.comment(
                    self.msgs.agent_summary(title, str(pr["repo"]), result)
                )
            return status

    async def implement_phase(self) -> list[dict[str, Any]]:
        issue = self._require_issue()
        # The implementer gets the issue text, its discussion and attachments
        # as context next to the approved plan.
        comments = await self.list_comments()
        while True:
            self.prs = []
            for repo in self._plan_repos(self.plan):
                base = str(self.repo_info.get(repo, {}).get("default_branch") or "main")
                pr: dict[str, Any] = {
                    "repo": repo,
                    "base": base,
                    "branch": self._branch(),
                    "thread": self._thread("impl", repo),
                    "number": 0,
                    "url": "",
                    "head_sha": "",
                    "merged": False,
                    "no_ci": False,
                }
                while True:
                    status = await self._run_change_agent(
                        "implement",
                        f"impl.{repo}",
                        pr,
                        lambda answers, repo=repo, base=base, pr=pr: implement_prompt(
                            issue,
                            self.plan,
                            repo=repo,
                            base=base,
                            branch=str(pr["branch"]),
                            language=self.cfg.language,
                            human_answers=answers,
                            comments=comments,
                        ),
                        self.msgs.implement_title(),
                    )
                    if status == "no_changes":
                        break
                    head = await self._step(
                        f"github.branch.{repo}",
                        lambda repo=repo, branch=pr["branch"]: self.github.branch_head(
                            repo, branch
                        ),
                    )
                    if head:
                        pr["head_sha"] = head
                        self.prs.append(pr)
                        break
                    await self.needs_human(
                        self.msgs.agent_blocked_title(repo),
                        [
                            f"branch {pr['branch']} was not found on origin after the push"
                        ],
                    )
            if self.prs:
                return self.prs
            await self.needs_human(
                self.msgs.agent_blocked_title(", ".join(self._plan_repos(self.plan))),
                self.msgs.no_changes_anywhere(),
            )

    async def open_prs(self) -> None:
        issue = self._require_issue()
        summary = str(self.plan.get("summary") or "")
        for pr in self.prs:
            body = "\n\n".join(
                p
                for p in [
                    summary,
                    f"Tracker issue: {issue.url}" if issue.url else "",
                    f"Refs {issue.key}",
                    (
                        "Opened by Pixi (mi-issue-forge). Discussion and approvals happen on the "
                        "tracker issue, not on this pull request."
                    ),
                ]
                if p
            )

            def create(pr: dict[str, Any] = pr, body: str = body) -> dict[str, Any]:
                return self.github.create_pull(
                    str(pr["repo"]),
                    head=str(pr["branch"]),
                    base=str(pr["base"]),
                    title=f"{issue.key}: {issue.title}",
                    body=body,
                )

            created = await self._step(f"github.pr.create.{pr['repo']}", create)
            pr["number"] = int(created.get("number") or 0)
            pr["url"] = str(created.get("url") or "")
            pr["head_sha"] = str(created.get("head_sha") or pr["head_sha"])
        await self.comment(self.msgs.prs_opened(self.prs))

    # ------------------------------------------------------------------------ CI

    async def _refresh_pr(self, pr: dict[str, Any]) -> dict[str, Any]:
        info = await self._step(
            f"github.pr.read.{pr['repo']}",
            lambda pr=pr: self.github.pull(str(pr["repo"]), int(pr["number"])),
        )
        pr["head_sha"] = str(info.get("head_sha") or pr["head_sha"])
        if info.get("merged"):
            pr["merged"] = True
        return info

    async def _read_ci(self, repo: str, sha: str) -> tuple[CiResult, float]:
        data = await self._step(
            f"ci.read.{repo}",
            lambda: {
                **evaluate_ci(
                    self.github.check_runs(repo, sha), self.github.statuses(repo, sha)
                ).to_dict(),
                "now": self.now_fn(),
            },
        )
        return CiResult.from_dict(data), float(data.get("now") or 0)

    async def wait_ci(self, pr: Mapping[str, Any]) -> CiResult:
        """Wait until CI on the PR head settles.

        githubbot's `ci-completed` event wakes the run early; without it the
        run re-checks every `ci_fallback_poll_seconds`. Green only counts once
        `ci_settle_seconds` passed since this head was first seen and two
        reads in a row were green, because right after a push a fast check can
        finish before GitHub Actions has even created its checks. There is no
        upper time limit.
        """
        repo, sha = str(pr["repo"]), str(pr["head_sha"])
        first_seen = await self._now(f"ci.{repo}")
        event_seen = False
        green_reads = 0
        while True:
            result, now = await self._read_ci(repo, sha)
            elapsed = now - first_seen
            if result.state == "failure":
                return result
            if result.state == "success":
                green_reads += 1
                if green_reads >= 2 and elapsed >= self.cfg.ci_settle_seconds:
                    return result
                await self._sleep(f"ci.settle.{repo}", self.cfg.ci_poll_seconds)
                continue
            green_reads = 0
            if result.state == "none" and elapsed >= self.cfg.no_ci_grace_seconds:
                return result
            if event_seen:
                # The event is latched per head; after it, poll.
                await self._sleep(f"ci.wait.{repo}", self.cfg.ci_poll_seconds)
            else:
                event_seen = await self._wait(
                    f"ci.event.{repo}",
                    CI_EVENT_TYPE,
                    ci_correlation_id(repo, sha),
                    self.cfg.ci_fallback_poll_seconds,
                )
            await self.guard()

    async def ci_phase(self) -> None:
        for pr in self.prs:
            if pr.get("merged"):
                continue
            attempts = 0
            while True:
                await self.guard()
                await self._refresh_pr(pr)
                result = await self.wait_ci(pr)
                if result.state == "success":
                    pr["no_ci"] = False
                    break
                if result.state == "none":
                    pr["no_ci"] = True
                    await self.comment(
                        self.msgs.no_ci(str(pr["repo"]), int(pr["number"]))
                    )
                    break
                if attempts >= self.cfg.ci_fix_max_attempts:
                    await self.needs_human(
                        self.msgs.ci_stuck_title(
                            str(pr["repo"]), int(pr["number"]), attempts
                        ),
                        list(result.failing),
                    )
                    attempts = 0
                    continue
                attempts += 1
                await self._run_change_agent(
                    "ci_fix",
                    f"cifix.{pr['repo']}",
                    pr,
                    lambda _answers, pr=pr, failing=result.failing, attempt=attempts: (
                        ci_fix_prompt(
                            key=self.key,
                            repo=str(pr["repo"]),
                            branch=str(pr["branch"]),
                            base=str(pr["base"]),
                            pr_number=int(pr["number"]),
                            head_sha=str(pr["head_sha"]),
                            failing=failing,
                            attempt=attempt,
                            max_attempts=self.cfg.ci_fix_max_attempts,
                            language=self.cfg.language,
                        )
                    ),
                    self.msgs.ci_fix_title(
                        int(pr["number"]),
                        attempts,
                        self.cfg.ci_fix_max_attempts,
                        result.failing,
                    ),
                )

    # -------------------------------------------------------------------- review

    def _finding_link(self, finding: Mapping[str, Any]) -> str:
        repo = str(finding.get("repo") or "")
        path = str(finding.get("file") or "")
        pr = next((p for p in self.prs if p["repo"] == repo), None)
        if not pr or not path:
            return ""
        line = finding.get("line")
        anchor = f"#L{int(line)}" if isinstance(line, (int, float)) and line else ""
        return f"https://github.com/{repo}/blob/{pr['head_sha']}/{path}{anchor}"

    async def run_review(self) -> tuple[list[dict[str, Any]], list[str]]:
        issue = self._require_issue()
        prs = [p for p in self.prs if not p.get("merged")]
        while True:
            items = []
            for lens in REVIEW_LENSES:
                item = {
                    "name": lens,
                    "text": review_prompt(
                        lens, issue, self.plan, prs, language=self.cfg.language
                    ),
                    **self._agent_kwargs("review", f"review.{lens}"),
                }
                items.append(item)
            batch = await self._step(
                "agents.review",
                lambda items=items: self.ctx.run_agents(
                    items,
                    max_concurrency=min(self.cfg.review_max_concurrency, len(items)),
                ),
            )
            findings: list[dict[str, Any]] = []
            failed: list[str] = []
            seen: set[tuple[str, str, str, str]] = set()
            for row in (batch or {}).get("results") or []:
                name = str(row.get("name") or "")
                parsed = None
                if row.get("ok"):
                    parsed = extract_json_object(
                        str((row.get("result") or {}).get("result_text") or "")
                    )
                if parsed is None:
                    failed.append(name)
                    continue
                for finding in dict_list(parsed.get("findings")):
                    item = {
                        "lens": name,
                        "severity": choice(
                            finding.get("severity"), SEVERITIES, "should-fix"
                        ),
                        "repo": str(finding.get("repo") or ""),
                        "file": str(finding.get("file") or ""),
                        "line": finding.get("line")
                        if isinstance(finding.get("line"), int)
                        else None,
                        "title": str(finding.get("title") or ""),
                        "detail": str(finding.get("detail") or ""),
                        "suggestion": str(finding.get("suggestion") or ""),
                    }
                    key = (
                        item["repo"],
                        item["file"],
                        str(item["line"]),
                        item["title"].lower(),
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    item["link"] = self._finding_link(item)
                    findings.append(item)
            if len(failed) < len(REVIEW_LENSES):
                return findings, failed
            await self.needs_human(
                self.msgs.technical_failure_title("review"),
                [f"failed reviewers: {', '.join(failed)}"],
            )

    async def review_phase(self) -> list[dict[str, Any]]:
        rounds = 0
        while True:
            await self.guard()
            findings, failed = await self.run_review()
            await self.comment(self.msgs.review_summary(findings, failed))
            blockers = [f for f in findings if f["severity"] == "blocker"]
            if not blockers:
                self.review_findings = findings
                return findings
            if rounds >= self.cfg.blocker_fix_max_rounds:
                await self.needs_human(
                    self.msgs.blockers_stuck_title(rounds),
                    [f"{b['repo']}:{b['file']} {b['title']}" for b in blockers],
                )
                rounds = 0
                await self.ci_phase()
                continue
            rounds += 1
            blocker_repos = {b["repo"] for b in blockers}
            for pr in self.prs:
                if pr.get("merged"):
                    continue
                if (
                    blocker_repos
                    and pr["repo"] not in blocker_repos
                    and "" not in blocker_repos
                ):
                    continue
                repo_findings = [b for b in blockers if b["repo"] in (pr["repo"], "")]
                await self._run_change_agent(
                    "fix",
                    f"blockerfix.{pr['repo']}",
                    pr,
                    lambda _answers, pr=pr, repo_findings=repo_findings: (
                        blocker_fix_prompt(
                            key=self.key,
                            repo=str(pr["repo"]),
                            branch=str(pr["branch"]),
                            base=str(pr["base"]),
                            findings=repo_findings,
                            language=self.cfg.language,
                        )
                    ),
                    self.msgs.blocker_fix_title(
                        rounds, self.cfg.blocker_fix_max_rounds
                    ),
                )
            await self.ci_phase()

    # ---------------------------------------------------------------------- risk

    async def risk_phase(self) -> RiskDecision:
        issue = self._require_issue()
        files: list[dict[str, Any]] = []
        for pr in self.prs:
            rows = await self._step(
                f"github.pr.files.{pr['repo']}",
                lambda pr=pr: self.github.pull_files(
                    str(pr["repo"]), int(pr["number"])
                ),
            )
            files.extend({**row, "repo": pr["repo"]} for row in rows)
        hard = hard_rule_reasons(
            files,
            patterns=self.cfg.high_risk_patterns,
            max_changed_lines=self.cfg.max_changed_lines,
            max_changed_files=self.cfg.max_changed_files,
        )
        assessment = await self.agent(
            "risk",
            "risk",
            risk_prompt(
                issue,
                self.plan,
                self.prs,
                files,
                self.review_findings,
                language=self.cfg.language,
            ),
            self._thread("risk", fresh=True),
        )
        raw_level = str(assessment.get("level") or "").strip().lower()
        classifier_level = (
            normalize_level(raw_level)
            if raw_level in ("low", "medium", "high")
            else None
        )
        issue = await self.guard()
        decision = decide(
            hard_reasons=hard,
            classifier_level=classifier_level,
            classifier_reasons=str_list(assessment.get("reasons")),
            no_ci=any(pr.get("no_ci") for pr in self.prs),
            human_review_requested=issue.has(labels.HUMAN_REVIEW),
            auto_merge_enabled=self.cfg.auto_merge_enabled,
        )
        target = labels.RISK_LABELS[decision.level]
        await self.remove_labels_present(
            [lab for lab in labels.RISK_LABELS.values() if lab != target]
        )
        if not issue.has(target):
            await self.add_label(target)
        await self.comment(
            self.msgs.risk(
                decision.level, decision.route, decision.shadow, decision.reasons
            )
        )
        return decision

    # -------------------------------------------------------------- human review

    async def review_gate(self) -> str:
        await self.add_label(labels.REVIEW_READY)
        outcome, anchor = await self.gate(
            "review",
            lambda t: self.msgs.review_gate(
                [p for p in self.prs if not p.get("merged")], t
            ),
        )
        await self.remove_label(labels.REVIEW_READY)
        if outcome == "approved":
            self.approved_by = self._last_actor
            return "approved"
        requests = await self.change_requests(anchor, labels.REVIEW_CHANGES)
        for pr in self.prs:
            if pr.get("merged"):
                continue
            await self._run_change_agent(
                "fix",
                f"changes.{pr['repo']}",
                pr,
                lambda answers, pr=pr: change_request_prompt(
                    key=self.key,
                    repo=str(pr["repo"]),
                    branch=str(pr["branch"]),
                    base=str(pr["base"]),
                    requests=list(requests) + list(answers),
                    language=self.cfg.language,
                ),
                self.msgs.change_fix_title(),
            )
        await self.remove_label(labels.REVIEW_CHANGES)
        return "changes"

    # --------------------------------------------------------------------- merge

    async def merge_phase(self) -> str:
        """Returns "merged", or "changed" when a branch moved and the loop must re-run."""
        issue = self._require_issue()
        for pr in self.prs:
            if pr.get("merged"):
                continue
            approved_sha = str(pr["head_sha"])
            polls = 0
            conflicts = 0
            while True:
                await self.guard()
                info = await self._refresh_pr(pr)
                if info.get("merged"):
                    break
                if str(info.get("head_sha") or "") != approved_sha:
                    return "changed"
                state = str(info.get("mergeable_state") or "unknown")
                if info.get("mergeable") is None or state == "unknown":
                    if polls < self.cfg.mergeable_max_polls:
                        polls += 1
                        await self._sleep(
                            f"merge.wait.{pr['repo']}", self.cfg.mergeable_poll_seconds
                        )
                        continue
                    await self.needs_human(
                        self.msgs.merge_stuck_title(
                            str(pr["repo"]), int(pr["number"]), state
                        ),
                        [],
                    )
                    polls = 0
                    continue
                if state == "behind":
                    updated = await self._step(
                        f"github.pr.update.{pr['repo']}",
                        lambda pr=pr: self.github.update_branch(
                            str(pr["repo"]), int(pr["number"]), str(pr["head_sha"])
                        ),
                    )
                    if updated:
                        return "changed"
                    state = "dirty"
                if state == "dirty":
                    if conflicts >= self.cfg.conflict_max_attempts:
                        await self.needs_human(
                            self.msgs.conflict_stuck_title(
                                str(pr["repo"]), int(pr["number"]), conflicts
                            ),
                            [],
                        )
                        conflicts = 0
                        continue
                    conflicts += 1
                    status = await self._run_change_agent(
                        "conflict",
                        f"conflict.{pr['repo']}",
                        pr,
                        lambda _answers, pr=pr: conflict_prompt(
                            key=self.key,
                            repo=str(pr["repo"]),
                            branch=str(pr["branch"]),
                            base=str(pr["base"]),
                            language=self.cfg.language,
                        ),
                        self.msgs.conflict_fix_title(),
                    )
                    if status == "pushed":
                        return "changed"
                    continue
                if state in ("blocked", "draft") or info.get("mergeable") is False:
                    await self.needs_human(
                        self.msgs.merge_stuck_title(
                            str(pr["repo"]), int(pr["number"]), state
                        ),
                        [],
                    )
                    continue
                # Re-check CI on exactly the sha that will be merged.
                ci, _ = await self._read_ci(str(pr["repo"]), approved_sha)
                ci_ok = ci.state == "success" or (
                    pr.get("no_ci") and ci.state == "none"
                )
                if not ci_ok:
                    await self.ci_phase()
                    if str(pr["head_sha"]) != approved_sha:
                        return "changed"
                    continue
                result = await self._step(
                    f"github.pr.merge.{pr['repo']}",
                    lambda pr=pr, approved_sha=approved_sha: self.github.merge_pull(
                        str(pr["repo"]),
                        int(pr["number"]),
                        sha=approved_sha,
                        method=self.cfg.merge_method,
                        title=f"Merge {issue.key}: {issue.title} (#{pr['number']})",
                        message=f"Refs {issue.key}\n\n{issue.url}".strip(),
                    ),
                )
                if result.get("merged"):
                    pr["merged"] = True
                    pr["merge_sha"] = str(result.get("sha") or "")
                    await self._step(
                        f"github.branch.delete.{pr['repo']}",
                        lambda pr=pr: self.github.delete_branch(
                            str(pr["repo"]), str(pr["branch"])
                        ),
                    )
                    break
                if result.get("status") == 409:
                    return "changed"
                await self.needs_human(
                    self.msgs.merge_stuck_title(
                        str(pr["repo"]), int(pr["number"]), state
                    ),
                    [str(result.get("message") or "")],
                )
        return "merged"

    # ---------------------------------------------------------------------- done

    async def finish(self, decision: RiskDecision) -> dict[str, Any]:
        issue = await self.read_issue()
        await self._step("status.done", lambda: self.tracker.set_status(issue, "done"))
        auto_merged = decision.route == "auto"
        sampled = auto_merged and is_sampled(issue.id, self.cfg.sample_rate)
        if auto_merged:
            await self.add_label(labels.AUTO_MERGED)
        if sampled:
            await self.add_label(labels.SAMPLED)
        await self.comment(
            self.msgs.done(
                self.prs,
                summary=str(self.plan.get("summary") or ""),
                level=decision.level,
                approved_by=self.approved_by,
                auto_merged=auto_merged,
                sampled=sampled,
            )
        )
        return {
            "status": "merged",
            "issue": issue.key,
            "risk": decision.level,
            "auto_merged": auto_merged,
            "sampled": sampled,
            "pull_requests": [
                {"repo": p["repo"], "number": p["number"], "url": p["url"]}
                for p in self.prs
            ],
        }

    # ----------------------------------------------------------------------- run

    async def run(self) -> dict[str, Any]:
        try:
            skipped = await self.start()
            if skipped:
                return {
                    "status": "skipped",
                    "reason": skipped,
                    "issue_id": self.issue_id,
                }
            await self.plan_phase()
            await self.implement_phase()
            await self.open_prs()
            while True:
                await self.ci_phase()
                await self.review_phase()
                decision = await self.risk_phase()
                if decision.route == "human" and await self.review_gate() == "changes":
                    continue
                if await self.merge_phase() == "changed":
                    # A new push invalidates an earlier human approval.
                    await self.read_issue()
                    await self.remove_labels_present([labels.REVIEW_APPROVED])
                    continue
                return await self.finish(decision)
        except StopRun as stop:
            return {
                "status": "stopped",
                "reason": stop.reason,
                "issue_id": self.issue_id,
            }
