"""Tracker comment templates (Markdown, English).

Gate comments end with the marker line from events.py. Facts about code
(branches, commits, CI) come from GitHub, never from an agent's answer; an
agent contributes only its summary, deviations and responses.
"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from typing import Any

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.events import marker_line, run_marker_line
from workflows.mi_issue_forge.tracker import LabelActor


def _bullets(items: Sequence[str]) -> str:
    return "\n".join(f"- {item}" for item in items if str(item).strip())


def _code(label: str) -> str:
    return f"`{label}`"


def _join(parts: Sequence[str]) -> str:
    return "\n\n".join(p for p in parts if p)


def short(sha: str) -> str:
    return sha[:7]


def commit_link(repo: str, sha: str) -> str:
    return f"[`{short(sha)}`](https://github.com/{repo}/commit/{sha})"


STARTED_HEAD = "🤖 **Pixi started working on this issue.**"


def is_started(body: str) -> bool:
    """Whether a workflow comment is the one a run posts when it starts."""
    return body.startswith(STARTED_HEAD)


def started(run_id: str) -> str:
    return _join(
        [
            f"{STARTED_HEAD} I will post a plan here for approval first.",
            run_marker_line(run_id),
        ]
    )


def resumed(run_id: str) -> str:
    return _join(
        [
            (
                "▶️ **Pixi is continuing this issue.** The earlier run was stopped when "
                "mi-issue-forge's mode changed; this run picks up where the issue is."
            ),
            run_marker_line(run_id),
        ]
    )


def superseded_prs(prs: Sequence[str]) -> str:
    return _join(
        [
            (
                "♻️ Closed the open pull requests of an earlier Pixi run (this run works on a "
                "new branch):"
            ),
            _bullets(prs),
        ]
    )


def stopped_by_skip() -> str:
    return (
        f"⏹️ Stopped because of the {_code(labels.SKIP)} label. Remove the label to "
        "continue from here."
    )


def stopped_by_stop() -> str:
    return (
        f"⏹️ Stopped at once because of the {_code(labels.STOP)} label. Remove the "
        "label to continue from here."
    )


def stop_added_by_app(label: str) -> str:
    """A stop label an app added does not stop the run."""
    return (
        f"⚠️ The {_code(label)} label was added by an app, not a person, so I keep "
        "going. To stop the run, a person has to add it."
    )


def stop_author_unreadable(label: str, error: str) -> str:
    """The author of a stop label cannot be read: the run keeps going."""
    return _join(
        [
            (
                f"⚠️ I could not read who added the {_code(label)} label, so I keep going "
                "and check again at my next step."
            ),
            _value_line("Error:", error) if error else "",
        ]
    )


def stop_author_missing(label: str) -> str:
    return (
        f"⚠️ The label history holds no addition of the {_code(label)} label, "
        "so I keep going and check again at my next step."
    )


def status_restored(found: str, in_progress: str, canceled: str) -> str:
    return (
        f"ℹ️ **Status set back to {in_progress}.** This issue was moved to {found} "
        f"while Pixi works on it; during a run only {in_progress} is allowed. "
        f"To pause the run, add the `pixi-stop` label; to stop it for good, "
        f"set the issue to {canceled}."
    )


def still_merging(
    prs: Sequence[Mapping[str, Any]], found: str, in_progress: str, canceled: str
) -> str:
    links = ", ".join(_pr_link(pr) for pr in prs)
    verb = "is" if len(prs) == 1 else "are"
    return (
        f"ℹ️ **Still merging.** {links} {verb} not merged yet, so I set the status "
        f"back to {in_progress} from {found}. To pause the run, add the `pixi-stop` "
        f"label; to stop it for good, set the issue to {canceled}."
    )


def triage_restored(previous: str) -> str:
    return (
        "This issue has already started, so it cannot go back to Triage. "
        f"I moved it back to {previous}. Rollback is not supported: to start over, "
        "set this issue to Canceled and create a new issue."
    )


# -- questions & failures ----------------------------------------------------


def question(questions: Sequence[str], token: str) -> str:
    return _join(
        [
            "❓ **I need input before I continue:**",
            _bullets(questions) or "(no details)",
            f"Answer in a comment, then remove the {_code(labels.NEEDS_INPUT)} label.",
            marker_line(token),
        ]
    )


def priority_time_unreadable_title() -> str:
    return "I could not read when pixi-priority was added."


def needs_human(title: str, details: Sequence[str], token: str) -> str:
    return _join(
        [
            f"🛑 **{title}**",
            _bullets(details),
            (
                "Please help (a fix or guidance in a comment), then remove the "
                f"{_code(labels.NEEDS_HUMAN)} label and I will continue."
            ),
            marker_line(token),
        ]
    )


def technical_failure_title(step: str) -> str:
    return f"Technical failure in step “{step}”, also after retrying."


def label_missing_title(label: str, team: str) -> str:
    return f"The label {_code(label)} does not exist in team {team}."


def needs_human_label_missing(
    title: str, details: Sequence[str], team: str, token: str
) -> str:
    return _join(
        [
            f"🛑 **{title}**",
            _bullets(details),
            (
                f"I could not add the {_code(labels.NEEDS_HUMAN)} label: team {team} "
                "has no label of that name and there is no workspace label of that name. "
                "Please help (a fix or guidance in a comment), then create the label, "
                "add it to this issue and remove it, and I will continue."
            ),
            marker_line(token),
        ]
    )


def label_missing_notice(label: str, team: str, error: str) -> str:
    return _join(
        [
            f"⚠️ **{label_missing_title(label, team)}**",
            _bullets([error]),
            "I could not take it off while stopping.",
        ]
    )


def provider_failure_title(step: str) -> str:
    return f"The model provider stopped step “{step}”."


def provider_failure_reason(
    description: str, reset_at: float | None, *, passed: bool = False
) -> str:
    """What the provider error was and when its limit resets, if it said
    (`passed`: the time it gave was already over)."""
    first = description[:1].upper() + description[1:]
    if reset_at is None:
        return (
            f"{first}. The error gave no reset time, and Pixi waited 15 minutes "
            "in vain."
        )
    when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(reset_at))
    if passed:
        return (
            f"{first}. The reset time the error gave ({when}) has already passed, "
            "and Pixi waited 15 minutes in vain."
        )
    return f"{first}. It resets at {when}."


def invalid_answer_title(step: str) -> str:
    return f"The agent's answer in step “{step}” failed the check twice."


def ci_stuck_title(attempts: int) -> str:
    return f"CI is still red after {attempts} fix attempts."


def security_stuck_title(rounds: int) -> str:
    return f"The security review still finds vulnerabilities after {rounds} fix rounds."


def agent_blocked_title(step: str) -> str:
    return f"I am stuck in step “{step}”."


def push_mismatch(repo: str, branch: str) -> str:
    return (
        f"The agent reported a push to {repo} ({branch}), but the branch did not move on "
        "GitHub."
    )


def merge_stuck_title(repo: str, number: int, state: str) -> str:
    return f"Cannot merge {repo}#{number} (state: {state})"


def unreachable_repos(repos: Sequence[tuple[str, str]]) -> list[str]:
    return [
        f"I cannot reach repository {repo} from the plan ({error}). "
        "Which repository should I use?"
        for repo, error in repos
    ]


def _unverified_change(
    label: str, token: str, actor: LabelActor, *, removed: bool
) -> str:
    verb = "removed" if removed else "added"
    noun = "removal" if removed else "addition"
    consequence = (
        "so I put it back. Remove it yourself when you are done."
        if removed
        else "so I do not accept it. Please add it again yourself."
    )
    details = []
    if actor.actor_name:
        details.append(("actor:", actor.actor_name))
    if actor.added_at:
        details.append(("time:", actor.added_at))
    extra = ""
    if actor.added:
        if details and all(
            len(value.strip().splitlines()) <= 1 for _, value in details
        ):
            extra = " (" + "; ".join(f"{key} {value}" for key, value in details) + ")"
            details = []
        text = f"⚠️ The {_code(label)} label was not {verb} by a person{extra}, {consequence}"
    else:
        details = []
        text = f"⚠️ The label history holds no {noun} of the {_code(label)} label, {consequence}"
    return _join(
        [text, *(_value_line(key, value) for key, value in details), marker_line(token)]
    )


def unverified_label(label: str, token: str, actor: LabelActor) -> str:
    return _unverified_change(label, token, actor, removed=False)


def unverified_removal(label: str, token: str, actor: LabelActor) -> str:
    return _unverified_change(label, token, actor, removed=True)


def comment_request(label: str, token: str) -> str:
    return _join(
        [
            (
                f"✍️ I saw the {_code(label)} label but no comment with it. Write what to change "
                "in a comment; I continue at your next new comment."
            ),
            marker_line(token),
        ]
    )


def answer_request(token: str) -> str:
    """A person removed pixi-needs-input without answering in a comment."""
    return _join(
        [
            (
                f"✍️ The {_code(labels.NEEDS_INPUT)} label came off, but I found no "
                "answer in a comment. Write your answer in a comment, then remove "
                "the label again; I continue when it comes off with a new comment."
            ),
            marker_line(token),
        ]
    )


def conflict_stuck_title(repo: str, number: int, attempts: int) -> str:
    return f"Could not resolve the merge conflicts of {repo}#{number} after {attempts} attempts."


def merge_state_line(mergeable: bool | None, state: str) -> str:
    value = "null" if mergeable is None else str(mergeable).lower()
    return f"GitHub reports mergeable: {value}, mergeable_state: {state}"


def waiting_for_slot(regular: int, extra: int) -> str:
    """A returning issue (a person reacted after it gave its slot up, or a
    mode switch resumed it) finds every slot taken."""
    slots = f"{regular} issue{'s' if regular != 1 else ''} at a time"
    if extra:
        slots += f", plus {extra} extra slot{'s' if extra != 1 else ''} for issues coming back to it"
    return _join(
        [
            "⏳ **Waiting for a free slot.**",
            (
                f"Pixi works on at most {slots}, and every slot is taken. This issue "
                "goes on as soon as one is free, before any new issue."
            ),
        ]
    )


def still_waiting(token: str, kind: str) -> str:
    approved, changes = {
        "plan": (labels.PLAN_APPROVED, labels.PLAN_CHANGES),
        "review": (labels.REVIEW_APPROVED, labels.REVIEW_CHANGES),
    }[kind]
    return _join(
        [
            (
                "⏳ Still waiting for your decision (I saw a label change, but the condition is "
                "not met)."
            ),
            f"Waiting for {_code(approved)} or {_code(changes)}.",
            marker_line(token),
        ]
    )


def no_changes_anywhere(repositories: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        (
            "Implementation found nothing to change in any repository. Please clarify the task "
            "or the plan in a comment."
        ),
        *[
            "\n".join(
                [f"**{repo['repo']}**", _value_line("Pixi:", repo["summary"])]
                + _check_lines(repo["checks"])
            )
            for repo in repositories
        ],
    ]


# -- plan ---------------------------------------------------------------------


PLAN_GATE_LIMIT_HEAD = "🛑 **The plan was sent back at all "


def is_plan_gate_limit(body: str) -> bool:
    """Whether a workflow comment is the notice that the plan gate limit closed the run."""
    return body.startswith(PLAN_GATE_LIMIT_HEAD)


def plan_gate_limit(gates: int) -> str:
    return (
        f"{PLAN_GATE_LIMIT_HEAD}{gates} gate{'s' if gates != 1 else ''}.**\n\n"
        "This run is closed and will not continue. Please open a new follow-up "
        "issue; consider narrowing the issue or splitting it into smaller issues."
    )


def plan(
    plan_data: Mapping[str, Any],
    check: Mapping[str, Any],
    *,
    check_failed: bool,
    token: str,
    rounds: int,
    responses: Sequence[Mapping[str, Any]] = (),
) -> str:
    sections = ["📝 **Plan**", str(plan_data.get("summary") or "")]
    if plan_data.get("context"):
        sections += ["**Context**", str(plan_data["context"])]
    lines = []
    for repo in plan_data.get("repositories") or []:
        lines.append(
            f"**{repo.get('repo')}** — {repo.get('reason') or ''}".rstrip(" —")
        )
        for change in repo.get("changes") or []:
            lines.append(f"  - {change}")
        files = repo.get("files") or []
        if files:
            lines.append("  - " + ", ".join(f"`{f}`" for f in files))
    if lines:
        sections += ["**Repositories**", "\n".join(lines)]
    for title, key in (
        ("**Approach**", "approach"),
        ("**Acceptance criteria**", "acceptance_criteria"),
        ("**Test plan**", "test_plan"),
        ("**Risks**", "risks"),
        ("**Out of scope**", "out_of_scope"),
    ):
        items = [str(i) for i in plan_data.get(key) or []]
        if items:
            sections += [title, _bullets(items)]
    reuse = [f"`{r['path']}` — {r['what']}" for r in plan_data.get("reuse") or []]
    if reuse:
        sections += ["**Reuses**", _bullets(reuse)]
    ui = plan_data.get("ui")
    if ui:
        sections += ["**UI**\n" + _ui_line(ui)]
    if responses:
        sections += [
            "**What changed since the previous plan**",
            _bullets(
                [f"{r['request']} ({r['outcome']}): {r['response']}" for r in responses]
            ),
        ]
    objections = [
        f"[{o['severity']}] {o['text']} ({o['evidence']})"
        for o in check.get("objections") or []
    ]
    if check_failed:
        sections.append(
            f"⚠️ **The automatic plan check rejected the plan in all {rounds} rounds** "
            f"({_code(labels.PLAN_CHECK_FAILED)}). Objections:"
        )
        sections.append(_bullets(objections))
    else:
        sections.append(f"✅ **Automatic plan check:** {check.get('summary') or ''}")
        if objections:
            sections.append(_bullets(objections))
    sections.append(
        f"Approve with {_code(labels.PLAN_APPROVED)}. Request changes with "
        f"{_code(labels.PLAN_CHANGES)} plus a comment."
    )
    sections.append(marker_line(token))
    return _join(sections)


def _ui_line(ui: Mapping[str, Any]) -> str:
    reason = str(ui.get("reason") or "")
    if not ui.get("touches_ui"):
        return f"The change does not touch the UI. {reason}".rstrip()
    what = "a video" if ui.get("kind") == "interaction" else "screenshots"
    when = "before and after the fix" if ui.get("before_recording") else "after the fix"
    if what == "screenshots" and not ui.get("before_recording"):
        what = "a screenshot"
    return f"The change touches the UI ({ui.get('kind')}: {what} {when}). {reason}".rstrip()


# -- UI recordings ----------------------------------------------------------------

MISSING_LABELS = {
    "browser_test": "the browser test",
    "before": "the before recording",
    "after": "the after recording",
}


def missing_ui(verification: Mapping[str, Any] | None) -> list[str]:
    """Each missing part of the UI verification with its reason."""
    return [
        f"{MISSING_LABELS[m['what']]} ({m['reason']})"
        for m in (verification or {}).get("missing") or []
    ]


def missing_ui_line(missing: Sequence[str]) -> str:
    return f"⚠️ Missing UI verification: {'; '.join(missing)}." if missing else ""


def _recording(title: str, rec: Mapping[str, Any]) -> str:
    shows = f" — {rec['shows']}" if rec.get("shows") else ""
    if rec["kind"] == "screenshot":
        return f"{title}:\n![{title.lower()}]({rec['url']}){shows}"
    return f"{title}: [video]({rec['url']}){shows}"


def ui_recordings(kind: str, before_video: str, verification: Mapping[str, Any]) -> str:
    """One comment with every recording of a UI change (files in Linear's
    storage), the issue's own before video included, plus the browser test and
    what is missing."""
    recordings = verification.get("recordings") or []
    lines = []
    if before_video:
        lines.append(f"Before the fix (from the issue): [video]({before_video})")
    lines += [
        _recording("Before the fix", r) for r in recordings if r["moment"] == "before"
    ]
    lines += [
        _recording("After the fix", r) for r in recordings if r["moment"] == "after"
    ]
    lines.append(
        f"Browser test: {verification['browser_test'].replace('_', ' ')} — {verification['summary']}"
    )
    missing = missing_ui(verification)
    if missing:
        lines.append(f"Missing: {'; '.join(missing)}")
    what = "video" if kind == "interaction" else "screenshots"
    return _join([f"🎬 **UI recordings** ({kind}: {what})", "\n\n".join(lines)])


# -- implementation / PR / CI ---------------------------------------------------


def prs_opened(prs: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        f"- [{pr['repo']}#{pr['number']}]({pr['url']}) — `{pr['branch']}`" for pr in prs
    ]
    return _join(
        ["🔀 **Pull requests opened**", "\n".join(lines), "Waiting for CI now."]
    )


CHANGE_SUMMARY_HEAD = "🛠️ **"


def is_change_summary(body: str) -> bool:
    """Whether a workflow comment is a change summary (the only kind that names pushed branches)."""
    return body.startswith(CHANGE_SUMMARY_HEAD)


def _check_lines(checks: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        _value_line(f"Check ({check['result']}):", check["command"]) for check in checks
    ]


def _push_block(
    push: Mapping[str, Any], summary: str = "", checks: Sequence[Mapping[str, Any]] = ()
) -> str:
    repo = str(push["repo"])
    lines = [f"**{repo}** — `{push['branch']}`"]
    if push.get("moved"):
        lines.append(f"head {commit_link(repo, str(push['head_sha']))} (GitHub)")
        for commit in push.get("commits") or []:
            lines.append(f"- {commit_link(repo, commit['sha'])} {commit['subject']}")
    else:
        lines.append("no new commits on GitHub")
    if summary:
        lines.append(_value_line("Pixi:", summary))
    return _join(["\n".join(lines), "\n".join(_check_lines(checks))])


def change_summary(
    title: str,
    pushes: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, str],
    *,
    checks: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    deviations: Sequence[str] = (),
    responses: Sequence[str] = (),
    details: Sequence[str] = (),
) -> str:
    """`pushes`: per repository what GitHub shows (branch, head, new commits)."""
    parts = [f"{CHANGE_SUMMARY_HEAD}{title}**"]
    parts += [
        _push_block(
            p, summaries.get(str(p["repo"]), ""), (checks or {}).get(str(p["repo"]), ())
        )
        for p in pushes
    ]
    if details:
        parts += ["**Details**", _bullets(details)]
    if responses:
        parts += ["**Responses**", _bullets(responses)]
    if deviations:
        parts += ["**Deviations from the plan**", _bullets(deviations)]
    return _join(parts)


def implement_title() -> str:
    return "Implementation"


def ci_fix_title(attempt: int, max_attempts: int) -> str:
    return f"CI fix, attempt {attempt}/{max_attempts}"


def security_fix_title(round_no: int, max_rounds: int) -> str:
    return f"Fixing security findings, round {round_no}/{max_rounds}"


def change_fix_title() -> str:
    return "Applying requested changes"


def conflict_fix_title() -> str:
    return "Resolving merge conflicts"


def ci_results(rows: Sequence[Mapping[str, Any]]) -> str:
    """`rows`: repo, number, head_sha, state, checks [(name, outcome)], reran."""
    parts = ["🚦 **CI results** (GitHub)"]
    for row in rows:
        repo = str(row["repo"])
        head = f"{repo}#{row['number']} at {commit_link(repo, str(row['head_sha']))}"
        if row["state"] == "none":
            parts.append(f"{head}: this repo has no CI.")
            continue
        lines = [f"{head}: {row['state']}"]
        for name, outcome in row.get("checks") or []:
            lines.append(f"- {name}: {outcome}")
        if row.get("reran"):
            lines.append(f"CI passed only after re-running: {', '.join(row['reran'])}")
        parts.append("\n".join(lines))
    return _join(parts)


def _value_line(prefix: str, value: Any) -> str:
    """`prefix value` on one line. A value of several lines (by the same rule
    the marker reader uses) goes in a code block, so none of its lines can end
    the comment and be read as a marker."""
    text = str(value)
    lines = text.strip().splitlines()
    if len(lines) > 1:
        return prefix + "\n```\n" + "\n".join(lines) + "\n```"
    return f"{prefix} {lines[0] if lines else text}"


def value_line(value: Any) -> str:
    text = _value_line("", value).removeprefix(" ")
    if text.startswith("\n"):
        fence = "```"
        while fence in str(value):
            fence += "`"
        lines = text.removeprefix("\n").split("\n")
        lines[0] = lines[-1] = fence
        return "\n  ".join(lines)
    return text


def diagnosis_lines(repo: str, diagnosis: Mapping[str, Any]) -> list[str]:
    lines = [
        _value_line(f"{repo}: {diagnosis['failure_type']} —", diagnosis["root_cause"]),
    ]
    for item in diagnosis.get("attempted") or []:
        lines.append(_value_line(f"{repo}: tried", item))
    excerpt = str(diagnosis.get("log_excerpt") or "")
    if excerpt:
        lines.append(_value_line(f"{repo}: log:", excerpt))
    return lines


def rerun_note(jobs: Sequence[str]) -> str:
    return (
        "🔁 The CI fixer found no fault in the change (flaky test or infrastructure), so I "
        f"re-ran the failed jobs once: {', '.join(jobs)}."
    )


# -- review ---------------------------------------------------------------------


def review_summary(
    repositories: Sequence[Mapping[str, Any]], pushes: Sequence[Mapping[str, Any]]
) -> str:
    parts = ["🔍 **Automatic review** (code review, then security review)"]
    for repo in repositories:
        name = str(repo["repo"])
        lines = [f"**{name}**"]
        findings = repo["code_review"]["findings"]
        if not findings:
            lines.append("Code review: no findings.")
        for f in findings:
            where = f"{f['file']}:{f['line']}" if f.get("line") else str(f["file"])
            reason = (
                f" — skipped: {f['skip_reason']}" if f["outcome"] == "skipped" else ""
            )
            lines.append(
                f"- [{f['outcome']}] {where} ({f['category']}) {f['summary']}{reason}"
            )
            lines.append(_value_line("Failure scenario:", f["failure_scenario"]))
        security = repo["security_review"]["findings"]
        if not security:
            lines.append("Security review: no vulnerabilities.")
        for f in security:
            where = f"{f['file']}:{f['line']}" if f.get("line") else str(f["file"])
            lines.append(
                f"- [security {f['severity']}] {where} ({f['category']}) {f['description']}"
            )
            lines.append(_value_line("Exploit scenario:", f["exploit_scenario"]))
            lines.append(_value_line("Recommendation:", f["recommendation"]))
        parts.append("\n".join(lines))
    moved = [p for p in pushes if p.get("moved")]
    if moved:
        parts.append("**Review fixes pushed**")
        parts += [_push_block(p) for p in moved]
    return _join(parts)


def risk(level: str, route: str, shadow: bool, reasons: Sequence[str]) -> str:
    if route == "auto":
        route_text = "Low risk: merging without human review."
    elif shadow:
        route_text = (
            "Low risk, but auto-merge is in shadow mode: human review required."
        )
    else:
        route_text = "Human review required."
    return _join([f"⚖️ **Risk: {level}**", _bullets(list(reasons)), route_text])


def outside_merge(pr: Mapping[str, Any]) -> str:
    return (
        f"ℹ️ {_pr_link(pr)} was merged outside the workflow by "
        f"@{pr['merged_by_login']}. The workflow no longer changes it; reverting "
        "it, if needed, is up to a person."
    )


def foreign_push(pr: Mapping[str, Any]) -> str:
    return (
        f"🔁 New commits on {_pr_link(pr)} did not come from the reviewer: the "
        "review runs again on the new state."
    )


def changes_not_made() -> str:
    return (
        "⚠️ The requested changes were not made: every pull request was merged "
        "outside the workflow while Gate 2 was waiting. Open a new issue for them."
    )


def human_review_switch() -> str:
    return _join(
        [
            "⚖️ **Switched to human review**",
            (
                f"{_code(labels.HUMAN_REVIEW)} was added after the risk decision. "
                "The earlier low-risk decision no longer applies: the pull requests "
                "not merged yet wait for human review."
            ),
        ]
    )


def _pr_link(pr: Mapping[str, Any]) -> str:
    return f"[{pr['repo']}#{pr['number']}]({pr['url']})"


NOTES_TITLE = "Notes for the reviewer"


def reviewer_notes(
    plan_check: Sequence[Mapping[str, Any]],
    deviations: Sequence[str],
    later: Sequence[str] = (),
) -> list[str]:
    """The items of "Notes for the reviewer": the notes of the plan check that
    accepted the plan, the implementer's deviations from it, then what later
    rounds (review, fixes) changed after the implementation."""
    return (
        [
            f"From the plan check ({o['severity']}): {o['text']} "
            f"(evidence: {o['evidence']})"
            for o in plan_check
        ]
        + [f"Deviation from the plan: {d}" for d in deviations]
        + list(later)
    )


def later_change(title: str, repo: str, summary: str, fixed: Sequence[str]) -> str:
    """One note on a push after the implementation."""
    text = f"Changed later by {title} in {repo}: {summary}"
    if fixed:
        text += f" (fixed: {'; '.join(fixed)})"
    return text


def pr_notes(notes: Sequence[str]) -> str:
    """The section in a pull request description; empty without notes."""
    if not notes:
        return ""
    return f"## {NOTES_TITLE}\n\n{_bullets(notes)}"


def review_gate(
    prs: Sequence[Mapping[str, Any]],
    token: str,
    merged: Sequence[Mapping[str, Any]] = (),
    notes: Sequence[str] = (),
    missing_ui: Sequence[str] = (),
) -> str:
    lines = [f"- {_pr_link(pr)}" for pr in prs]
    already = [
        "\n".join(
            [
                (
                    "Already merged, not part of this review (reverting is up to a "
                    "person):"
                ),
                *(f"- {_pr_link(pr)}" for pr in merged),
            ]
        )
    ]
    return _join(
        [
            # The first line says what of the UI verification is missing.
            missing_ui_line(missing_ui),
            "👀 **Human code review needed**",
            "\n".join(lines),
            *(already if merged else []),
            f"**{NOTES_TITLE}**\n{_bullets(notes)}" if notes else "",
            (
                f"Approve with {_code(labels.REVIEW_APPROVED)}. Request changes with "
                f"{_code(labels.REVIEW_CHANGES)} plus a comment."
            ),
            marker_line(token),
        ]
    )


# -- done -------------------------------------------------------------------------

DONE_HEAD = "✅ **Done, merged.**"


def is_done(body: str) -> bool:
    """Whether a workflow comment is the summary a finished issue gets."""
    return body.startswith(DONE_HEAD)


def done(
    prs: Sequence[Mapping[str, Any]],
    *,
    summary: str,
    level: str | None,
    approved_by: str,
    auto_merged: bool,
    sampled: bool,
) -> str:
    """`merged_by` on each pull request is "auto", "human" or "outside". When
    they are not all "auto" or all "human", every pull request gets its own
    line saying how it went in. `level` is None when every pull request was
    merged by hand before any risk decision: then there is no footer."""
    auto_text = "automatically, without human review (low)"
    person = approved_by or "a person"
    kinds = [pr.get("merged_by") for pr in prs]
    if "outside" not in kinds and len(set(kinds)) <= 1:
        lines = [f"- {_pr_link(pr)}" for pr in prs]
        footer = f"Risk: {level}. Approved: {auto_text if auto_merged else person}."
    else:
        lines = [
            f"- {_pr_link(pr)} — {_merged_how(pr, auto_text, person)}" for pr in prs
        ]
        footer = (
            f"Risk: {level}. Approved: per pull request, see above."
            if {"auto", "human"} & set(kinds)
            else (f"Risk: {level}." if level else "")
        )
    parts = [DONE_HEAD, summary, "\n".join(lines), footer]
    if sampled:
        parts.append(
            f"🔎 Selected for after-the-fact human review ({_code(labels.SAMPLED)}). If it "
            "is wrong: revert PR and a new issue."
        )
    return _join(parts)


def _merged_how(pr: Mapping[str, Any], auto_text: str, person: str) -> str:
    kind = pr.get("merged_by")
    if kind == "auto":
        return f"approved: {auto_text}"
    if kind == "outside":
        return f"merged outside the workflow by @{pr['merged_by_login']}"
    return f"approved: {person}"


def sandbox_missing() -> str:
    return "The sandbox is gone, so work will continue in a new sandbox."


def implementation_sandbox_missing() -> str:
    return "The sandbox is gone, so the implementation starts again in a new sandbox on a new branch."
