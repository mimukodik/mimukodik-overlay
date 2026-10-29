"""Signalling contract between a tracker ingress and the mi-issue-forge workflow.

Run marker. Once a run starts working it posts a comment whose last line is
`mi-issue-forge-run:<run_id>`. When the issue enters Triage again, the ingress cancels
the run named by the newest run marker posted before that Triage entry, then
starts the new run; a run that finds a newer run marker than its own stops
silently.

Gate marker. When the workflow opens a human gate it posts a tracker comment
whose last line is `mi-issue-forge-gate:<run>:<kind>-<n>` and then waits for the
durable workflow event:

    event_type     = "mi-issue-forge-signal"
    correlation_id = "mi-issue-forge:<tracker>:<issue_id>:<run>:<kind>-<n>"

`<run>` identifies the run (the first 12 letters and digits of its task id, in
lower case), so a later
run on the same issue never reuses an earlier run's events. The tracker
ingress (linearbot for Linear) watches label changes and new comments. On a
label change it takes the newest gate marker whose kind that change opens (see
GATE_TRANSITIONS; adding `pixi-skip` or `pixi-stop` opens every kind, so a
waiting gate notices the stop at once), because a gate opened inside
another can be newer than the outer one. On a person's new comment it takes the
newest comment-gate marker (COMMENT_GATES), also when a gate opened inside it
is newer. Then it emits the
event. Workflow events are first-write-wins per correlation id,
so every gate uses a fresh token; the event is only a doorbell — after waking,
the workflow re-reads the issue and decides from its labels and comments.

Markers only count on the last non-empty line of a comment and never inside a
quote, so a person quoting an older gate comment does not move the gate.

Stop interrupt. Every agent turn declares `interrupt_on` for EVENT_TYPE and
`stop_signal_prefix(tracker, issue_id)`. When a person adds `pixi-stop`, the
ingress emits `mi-issue-forge-signal` with correlation id
`mi-issue-forge:<tracker>:<issue_id>:stop:<suffix>`. The fresh suffix interrupts
a running turn; pixi-skip emits no interrupt. The stop gate above remains the
doorbell for waiting and resuming after removal.

Resume. When linearbot's MI_ISSUE_FORGE_MODE changes, linearbot cancels every
running run and starts a new run with the trigger `mode-resume` for each
stopped issue that the new mode handles and that is not finished. That run
continues from the state its predecessor saved last (the workflow key-value
store, key `<tracker>:<issue_id>`), and posts its own run marker. The input
names the stopped run's task (`resume_task`) and a JSON array of the task ids
whose saved state the run may take over (`resume_owners`: the stopped run's
task id first, then, when the stopped run was a resume run itself, that run's
own `resume_owners`, because it may have been stopped before it took the state
over); state another run saved is not resumed. A third input, `resume_stopped`,
is a JSON array of the task ids of every run the switch stopped that gets a
continuation: the run asks the platform about none of them when it looks at the
slot record. A listed owner stays protected while its marked continuation is
active, or while it has no marker and its issue is open; the README's Run state
section (under Concurrency limit) has the rest. Without such state the run
starts from the beginning at once, without the grace period.

CI. The workflow also listens for githubbot's `ci-completed` event
(correlation `<owner>/<repo>:<head_sha>`, lowercased), with polling as the
fallback.

Keep this file in sync with `services/linearbot/src/mi-issue-forge.ts`.
"""

from __future__ import annotations

import re

from workflows.mi_issue_forge import labels

EVENT_TYPE = "mi-issue-forge-signal"
RESUME_TRIGGER = "mode-resume"
CI_EVENT_TYPE = "ci-completed"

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


def stop_signal_prefix(tracker: str, issue_id: str) -> str:
    """The prefix of every person stop interrupt for this issue."""
    return correlation_id(tracker, issue_id, "stop:")


def ci_correlation_id(repo: str, head_sha: str) -> str:
    return f"{repo}:{head_sha}".lower()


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
