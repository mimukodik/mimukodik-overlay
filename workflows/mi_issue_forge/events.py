"""Signalling contract between a tracker ingress and the mi-issue-forge workflow.

Run marker. Once a run starts working it posts a comment whose last line is
`mi-issue-forge-run:<run_id>`. A Triage entry starts a run only when the issue
has never been In Progress, Done or Canceled. The ingress does not cancel a run
when the issue enters Triage. A run that finds a newer run marker than its own
stops silently.

Gate marker. A human gate comment ends with
`mi-issue-forge-gate:<run>:<kind>-<n>`. The forge receiver finds gates by
this marker and emits `mi-issue-forge-signal` for them. The workflow waits on a
bell subscribed to the issue topic instead; the receiver rings it for every
admitted state, label and comment change of the issue.

Bells. The event type is `mi-issue-forge-bell` and its correlation is
`mi-issue-forge:<tracker>:<issue_id>:bell:<run>:<seq>:<purpose>`. The purpose
is the gate or stop token's kind and number, `slot` for a slot wait, or `ci`
for a CI or re-run wait. Topics identify an issue, a tracker slot, a task end,
or a repository and head SHA for CI. Each observation uses a fresh bell.

Slots. Every slot record write rings the slot topic with `notify_slot`; the
platform rings `task_end`. A slot waiter subscribes its issue, the slot topic,
and the tasks and issues named by the record before reading the record and
holders again.

Markers only count on the last non-empty line of a comment and never inside a
quote, so a person quoting an older gate comment does not move the gate.

Stop interrupt. Every agent turn declares `interrupt_on` for EVENT_TYPE and
`stop_signal_prefix(tracker, issue_id)`. When a person adds `pixi-stop`, the
ingress emits `mi-issue-forge-signal` with correlation id
`mi-issue-forge:<tracker>:<issue_id>:stop:<suffix>`. The fresh suffix interrupts
a running turn; pixi-skip emits no interrupt. The stop wait waits on its own bell, like a gate.

Resume. When the receiver's MI_ISSUE_FORGE_MODE changes, its mode sweep
cancels every running run and starts a new run with the trigger `mode-resume`
for each stopped issue that the new mode handles and that is not finished. That run
continues from the state its predecessor saved last (the workflow key-value
store, key `<tracker>:<issue_id>`), and posts its own run marker. The input
names the stopped run's task (`resume_task`) and a JSON array of the task ids
whose saved state the run may take over (`resume_owners`: the stopped run's
task id first, then, when the stopped run was a resume run itself, that run's
own `resume_owners`, because it may have been stopped before it took the state
over); state another run saved is not resumed. A third input, `resume_stopped`,
is a JSON array of the task ids of every run the switch stopped that gets a
continuation. A listed owner stays protected while its marked continuation is
active, or while it has no marker and its issue is open; the README's Run state
section (under Concurrency limit) has the rest. Without such state the run
starts from the beginning at once, without the grace period.

CI. The forge receiver takes the forge GitHub App's `check_run`,
`check_suite`, `workflow_run` and `status` deliveries and rings the head's
`github_ci` topic for each; with its two replay settings set it asks the
Console to redeliver the failed deliveries of the last three days. The
workflow subscribes a bell to the issue and head,
then reads the head and checks. While CI runs it reads again at least every
`MI_ISSUE_FORGE_CI_FALLBACK_POLL_SECONDS` (one hour by default). Before a
re-run it subscribes to the issue and re-run heads. A read with no GitHub
Actions identity new since dispatch counts as not settled.

Keep this file in sync with `services/mi-issue-forge-ingress/src/forge.ts`
in porta.
"""

from __future__ import annotations

import re

from workflows.mi_issue_forge import labels

EVENT_TYPE = "mi-issue-forge-signal"
BELL_EVENT_TYPE = "mi-issue-forge-bell"
RESUME_TRIGGER = "mode-resume"

GATE_MARKER_RE = re.compile(r"^`?mi-issue-forge-gate:([0-9a-z]+):([a-z]+)-(\d+)`?$")
RUN_MARKER_RE = re.compile(r"^`?mi-issue-forge-run:([0-9A-Za-z-]+)`?$")

# kind -> (labels whose addition opens the door, labels whose removal opens it)
GATE_TRANSITIONS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "plan": (frozenset({labels.PLAN_APPROVED, labels.PLAN_CHANGES}), frozenset()),
    "review": (frozenset({labels.REVIEW_APPROVED, labels.REVIEW_CHANGES}), frozenset()),
    "input": (frozenset(), frozenset({labels.NEEDS_INPUT})),
    "human": (frozenset(), frozenset({labels.NEEDS_HUMAN})),
    "comment": (frozenset(), frozenset()),
    # A run stopped by pixi-stop or pixi-skip goes on when the label comes off.
    "stop": (frozenset(), frozenset({labels.STOP, labels.SKIP})),
}
# Gates opened by a new comment from a person instead of a label change.
COMMENT_GATES = frozenset({"comment"})


def run_tag(task_id: str) -> str:
    """Short, stable run identifier used in gate tokens."""
    tag = re.sub(r"[^0-9a-z]", "", str(task_id or "").lower())[:12]
    return tag or "run"


def gate_token(run: str, kind: str, seq: int) -> str:
    if kind not in GATE_TRANSITIONS:
        raise ValueError(f"unknown gate kind {kind!r}")
    return f"{run}:{kind}-{seq}"


def token_kind(token: str) -> str:
    return token.rsplit(":", 1)[-1].rsplit("-", 1)[0]


def marker_line(token: str) -> str:
    return f"`mi-issue-forge-gate:{token}`"


def run_marker_line(run_id: str) -> str:
    return f"`mi-issue-forge-run:{run_id}`"


def correlation_id(tracker: str, issue_id: str, token: str) -> str:
    return f"mi-issue-forge:{tracker}:{issue_id}:{token}"


def bell_correlation(
    tracker: str, issue_id: str, run: str, seq: int, purpose: str
) -> str:
    return correlation_id(tracker, issue_id, f"bell:{run}:{seq:04d}:{purpose}")


def issue_topic(issue_id: str) -> dict[str, str]:
    return {"kind": "linear_issue", "issue_id": issue_id}


def slot_topic(tracker: str) -> dict[str, str]:
    return {"kind": "slot", "tracker": tracker}


def task_topic(task_id: str) -> dict[str, str]:
    return {"kind": "task_end", "task_id": task_id}


def ci_topic(repo: str, head_sha: str) -> dict[str, str]:
    return {
        "kind": "github_ci",
        "repository": repo.lower(),
        "head_sha": head_sha.lower(),
    }


def stop_signal_prefix(tracker: str, issue_id: str) -> str:
    """The prefix of every person stop interrupt for this issue."""
    return correlation_id(tracker, issue_id, "stop:")


def _last_line(body: str) -> str:
    for line in reversed(str(body or "").splitlines()):
        if line.strip():
            return line.strip()
    return ""


def gate_marker(body: str) -> str | None:
    match = GATE_MARKER_RE.match(_last_line(body))
    if not match:
        return None
    run, kind, seq = match.groups()
    return f"{run}:{kind}-{seq}"


def run_marker(body: str) -> str | None:
    match = RUN_MARKER_RE.match(_last_line(body))
    return match.group(1) if match else None


def latest_marker(bodies: list[str]) -> str | None:
    """Token of the newest gate marker; `bodies` are comment bodies, oldest first."""
    for body in reversed(bodies):
        token = gate_marker(body)
        if token:
            return token
    return None


def latest_run(bodies: list[str]) -> str | None:
    """Run id of the newest run marker; `bodies` are oldest first."""
    for body in reversed(bodies):
        run_id = run_marker(body)
        if run_id:
            return run_id
    return None


def transition_opens_gate(kind: str, added: set[str], removed: set[str]) -> bool:
    if added & {labels.SKIP, labels.STOP}:
        return True
    opening = GATE_TRANSITIONS.get(kind)
    if opening is None:
        return False
    on_add, on_remove = opening
    return bool(added & on_add) or bool(removed & on_remove)
