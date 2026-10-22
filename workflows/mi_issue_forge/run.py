"""Orchestration for mi-issue-forge: the schedule round and the webhook run.

``run`` never raises. A raised error would make the platform retry the run up
to five times at once in fresh sandboxes; the next 10-minute round is the
retry. Only the schedule round writes to Linear; the webhook run only reads
and, for a takeover, asks Porta to interrupt Pixi's session.

Write order inside one decision is normative (spec 02, "Címkeírás"): labels
first, then the comment. Everything that writes goes through ``ctx.step`` with
a unique semantic name and a JSON-compatible result, so a platform replay
skips the identical write.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any

from mi_issue_forge.config import Config
from mi_issue_forge.exec_logic import ExecLabels
from mi_issue_forge.exec_prompts import TRUNCATED_SUFFIX
from mi_issue_forge.github import GitHubClient
from mi_issue_forge.clients import (
    LinearClient,
    LinearInputError,
    PortaClient,
    TransportError,
    UrllibTransport,
    prompt_thread_key,
)
from mi_issue_forge.logic import (
    FINISHED_STATUSES,
    MISSING,
    NO_SESSION_ERROR,
    STOPPED_TEXT,
    Decision,
    IssueRef,
    IssueSnapshot,
    LabelInfo,
    Labels,
    Prompt,
    Session,
    TeamInfo,
    decide_in_progress,
    decide_new,
    decision_log_fields,
    human_in_thread,
    label_set_at,
    needs_duplicate_lookup,
    prompts_from_comments,
    prompts_of,
    running_count,
    webhook_event_fields,
    webhook_event_time,
    webhook_age_seconds,
    webhook_stale_reason,
    with_session,
    without_reply_format,
)
from mi_issue_forge.prompts import (
    STAGE1_REPLY_KEYS,
    PromptFilesError,
    ReplyFormat,
    TemplateFilesError,
    Templates,
    Texts,
    load_reply_format,
    load_templates,
    load_texts,
    program_text,
    prompt_body,
    prompt_heads,
    reply_format_rel,
    stage1_test_guide,
)

VERSION = 1
ACTIVE_LABELS = ("elaborating", "plan_review")
EXEC_PROMPT_KINDS = ("implement", "pr_review", "fix")  # the kinds of a stage-2 prompt (exec_prompts.EXEC_KINDS)


def _monotonic() -> float:
    return time.monotonic()


def _now() -> float:
    """Epoch seconds. A seam for tests: the webhook freshness check compares it to the signed
    timestamp, and a schedule round takes its "now" from it once, at the start."""
    return time.time()


def _round_now() -> datetime:
    return datetime.fromtimestamp(_now(), timezone.utc)


@dataclass
class Clients:
    app: Any  # LinearClient: the program's own Linear app writes everything, prompts included
    porta: Any
    github: Any = None  # GitHubClient (stage 2, BER-980); None in a test that has no pull request to read


def _make_clients(cfg: Config) -> Clients:
    """Module-level factory so tests can replace it with fakes."""
    transport = UrllibTransport()
    return Clients(
        app=LinearClient(transport, cfg),
        porta=PortaClient(transport, cfg),
        github=GitHubClient(transport, cfg),
    )


class RoundError(RuntimeError):
    """A round-level problem: nothing is written."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class SnapshotIncomplete(RuntimeError):
    """History or comments were cut off at the page cap: treat the issue as unchanged."""


@dataclass
class _Round:
    ctx: Any
    cfg: Config
    clients: Clients
    texts: Texts
    heads: Mapping[tuple[str, str], str]
    labels: Labels
    now: datetime  # the round's clock, read once at the top of run_round
    templates: Templates | None = None  # None: the template files were unreadable (BER-973)
    # The reply format file of each stage-1 step: the loaded file, or in ``reply_format_problems`` why it cannot be used
    reply_formats: dict[str, ReplyFormat] = field(default_factory=dict)
    reply_format_problems: dict[str, str] = field(default_factory=dict)
    comments_written: int = 0
    halted: bool = False  # set when a write came out as the wrong identity: no more writes this round
    issues: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    # BER-980 (stage 2): its own comment counter, so its writes never use up stage 1's budget, and the
    # label answer of the round's single Labels query, which the second pass resolves its labels from.
    exec_comments_written: int = 0
    # The ids of the issues whose final answer porta could not give this round. They are read
    # and counted like any other, but decided on nothing: no comment, no try spent, the next round reads them again.
    porta_skipped: set[str] = field(default_factory=set)
    label_infos: list[LabelInfo] = field(default_factory=list)


# --- entry -----------------------------------------------------------------------


async def run(inp: Any, ctx: Any, cfg: Config) -> dict[str, Any]:
    if not cfg.enabled:
        return {"version": VERSION, "skipped": "disabled"}
    try:
        clients = _make_clients(cfg)
        webhook = inp.get("webhook") if isinstance(inp, Mapping) else None
        if webhook is not None:
            return await run_webhook(webhook, ctx, cfg, clients)
        return await run_round(ctx, cfg, clients)
    except RoundError as exc:
        ctx.log("mi_issue_forge_error", error=exc.code, detail=exc.detail[:200])
        return {"version": VERSION, "error": exc.code, "detail": exc.detail[:200]}
    except Exception as exc:  # noqa: BLE001 - never raise, see the module docstring
        detail = str(exc)[:200]
        ctx.log("mi_issue_forge_error", error=type(exc).__name__, detail=detail)
        return {"version": VERSION, "error": type(exc).__name__, "detail": detail}


# --- shared lookups ---------------------------------------------------------------


def _label_names(cfg: Config) -> list[str]:
    return [
        cfg.flow_group_name,
        *cfg.flow_label_names,
        cfg.skip_label_name,
        *cfg.type_label_names.values(),
    ]


def resolve_labels(infos: list[LabelInfo], cfg: Config) -> Labels:
    """Check the ten workspace labels and map them to their roles."""
    by_name: dict[str, LabelInfo] = {}
    for name in _label_names(cfg):
        matches = [i for i in infos if i.name == name and i.team_id is None]
        if len(matches) != 1:
            raise RoundError("label_mismatch", f"{name}: found {len(matches)} workspace labels")
        by_name[name] = matches[0]
    if not by_name[cfg.flow_group_name].is_group:
        raise RoundError("label_mismatch", f"{cfg.flow_group_name} is not a label group")
    for name in cfg.flow_label_names:
        if by_name[name].parent_name != cfg.flow_group_name:
            raise RoundError("label_mismatch", f"{name} is not in {cfg.flow_group_name}")
    elaborating, plan_review, needs_human, awaiting = (by_name[n].id for n in cfg.flow_label_names)
    return Labels(
        elaborating=elaborating,
        plan_review=plan_review,
        needs_human=needs_human,
        awaiting=awaiting,
        skip=by_name[cfg.skip_label_name].id,
        types={t: by_name[n].id for t, n in cfg.type_label_names.items()},
    )


def exec_label_names(cfg: Config) -> list[str]:
    """The stage-2 (BER-980) label names the Labels query adds: the six flow labels, pixi-execute,
    pixi-post-review and the optional pixi-would-merge. ``pixi-needs-human`` is stage 1's (shared)."""
    return [*cfg.exec_flow_label_names, cfg.execute_label_name, cfg.post_review_label_name, cfg.would_merge_label_name]


def _workspace_labels(infos: list[LabelInfo], name: str) -> list[LabelInfo]:
    return [i for i in infos if i.name == name and i.team_id is None]


def optional_exec_flow_ids(infos: list[LabelInfo], cfg: Config) -> frozenset[str]:
    """The ids of the stage-2 flow labels that exist (one workspace label of that name in the flow group).
    A missing one is simply absent: stage 1 only needs them to leave a Triage issue that carries one alone."""
    ids = set()
    for name in cfg.exec_flow_label_names:
        found = _workspace_labels(infos, name)
        if len(found) == 1 and found[0].parent_name == cfg.flow_group_name:
            ids.add(found[0].id)
    return frozenset(ids)


def optional_execute_id(infos: list[LabelInfo], cfg: Config) -> str | None:
    """The id of ``pixi-execute`` (BER-980 K1b), or None when there is not exactly one workspace label of
    that name. Stage 1 needs it only to tell a needs-human that execution waits on from one nobody does."""
    found = _workspace_labels(infos, cfg.execute_label_name)
    return found[0].id if len(found) == 1 else None


def execute_label_ambiguous(infos: list[LabelInfo], cfg: Config) -> bool:
    """More than one workspace label named ``pixi-execute``: stage 2 stops on ``exec_label_mismatch``, and
    stage 1 keeps every needs-human outside Triage until the labels are fixed (implementer choice)."""
    return len(_workspace_labels(infos, cfg.execute_label_name)) > 1


def resolve_exec_labels(infos: list[LabelInfo], cfg: Config, labels: Labels) -> ExecLabels:
    """Stage 2's labels. A missing, doubled or misplaced required label is ``exec_label_mismatch``;
    ``pixi-would-merge`` is optional (without it the merge-jelzes comment still goes)."""
    by_name: dict[str, LabelInfo] = {}
    for name in [*cfg.exec_flow_label_names, cfg.execute_label_name, cfg.post_review_label_name]:
        found = _workspace_labels(infos, name)
        if len(found) != 1:
            raise RoundError("exec_label_mismatch", f"{name}: found {len(found)} workspace labels")
        by_name[name] = found[0]
    for name in cfg.exec_flow_label_names:
        if by_name[name].parent_name != cfg.flow_group_name:
            raise RoundError("exec_label_mismatch", f"{name} is not in {cfg.flow_group_name}")
    implementing, code_review, fixing, awaiting_merge, manual_only, auto_merged = (
        by_name[n].id for n in cfg.exec_flow_label_names
    )
    would = _workspace_labels(infos, cfg.would_merge_label_name)
    if len(would) > 1:
        raise RoundError("exec_label_mismatch", f"{cfg.would_merge_label_name}: found {len(would)} workspace labels")
    return ExecLabels(
        implementing=implementing,
        code_review=code_review,
        fixing=fixing,
        awaiting_merge=awaiting_merge,
        needs_human=labels.needs_human,
        manual_only=manual_only,
        auto_merged=auto_merged,
        execute=by_name[cfg.execute_label_name].id,
        post_review=by_name[cfg.post_review_label_name].id,
        would_merge=would[0].id if would else None,
    )


async def porta_final_answer(
    rs: _Round, identifier: str, issue_id: str, comment_id: str, terminal: Session
) -> Session | None:
    """``terminal`` (read from Linear) with Pixi's exact final answer from porta as its body, or None when
    porta cannot give the answer and the issue is skipped this round.

    The Linear activity body can be rewritten (a reply with uploads) and is cut at 50 000 characters, so the text that is
    parsed comes from porta (``PortaClient.execution_result``). It is asked only for a ``complete``/``response`` session
    whose body is not the stop text; an error, a question and a stop have nothing to read from porta, and the status,
    the kind, the end time and the run-limit body stay Linear's.

    In every outcome but the two below there is no answer, and the caller skips the issue this round: a network error, a 5xx, a 404 or 403 (route not deployed, or unknown key), a 200
    with queued, running, failed or cancelled. Nothing is posted, no try is spent, the Linear body is never the
    fallback, and one ``mi_issue_forge_porta_unavailable`` event says why. Two answers are permanent, so they follow
    today's rules instead of looping: a 413 (the text is over porta's cap) gets a body that holds nothing of the
    Linear text and only the truncation marker, so stage 2 reads it as truncated and stage 1 as unreadable, exactly as
    for a Linear body cut at 50 000 characters, and no decision rests on text porta never confirmed; a completed
    turn without text is today's empty body.

    The call is not lazy: both snapshot readers call it for every
    ``complete``/``response`` session they fetch, whether or not the decision then parses it. That is one GET per fetched
    session, with no change in the pure decision functions (a lazy call would have to hand an async reader to them); a waiting issue's GET is the cost."""
    if terminal.status != "complete" or terminal.terminal_kind != "response":
        return terminal
    if (terminal.terminal_body or "").strip() == STOPPED_TEXT:
        return terminal
    thread_key = prompt_thread_key(issue_id, comment_id)
    status_code = 0
    porta_status: str | None = None
    try:
        result = await rs.clients.porta.execution_result(thread_key, terminal.id)
        status_code, porta_status = result.status_code, result.status
    except TransportError:
        result = None
    if result is not None:
        if status_code == 413:
            return replace(terminal, terminal_body=TRUNCATED_SUFFIX)
        if status_code == 200 and porta_status == "completed":
            return replace(terminal, terminal_body=result.result_text)
    rs.ctx.log(
        "mi_issue_forge_porta_unavailable",
        issue=identifier,
        status_code=status_code,
        porta_status=porta_status,
        thread_key=thread_key,
    )
    return None


async def _snapshot(rs: _Round, issue_id: str) -> IssueSnapshot:
    app = rs.clients.app
    core = await app.issue_core(issue_id)
    history, history_cut = await app.issue_history(issue_id)
    comments, comments_cut = await app.issue_comments(issue_id)
    if history_cut or comments_cut:
        rs.ctx.log(
            "mi_issue_forge_snapshot_truncated",
            issue=core.identifier,
            history=history_cut,
            comments=comments_cut,
        )
        raise SnapshotIncomplete(core.identifier)
    snap = IssueSnapshot(
        id=core.id,
        identifier=core.identifier,
        team_id=core.team_id,
        created_at=core.created_at,
        state_id=core.state_id,
        state_type=core.state_type,
        label_ids=core.label_ids,
        creator_id=core.creator_id,
        creator_bot_actor_id=core.creator_bot_actor_id,
        delegate_id=core.delegate_id,
        label_names=core.label_names,
        description=core.description,
        history=tuple(sorted(history, key=lambda e: e.at)),
        comments=tuple(sorted(comments, key=lambda c: c.created_at)),
    )
    prompts = prompts_of(snap, rs.heads, rs.cfg)
    if prompts:
        # review_rounds must not count a session that was stopped from the panel, so the
        # complete review sessions of the current review loop need their terminal activity
        # too (at most max_review_rounds extra reads). Error and awaitingInput sessions of
        # the loop are read as well: a human's later run can leave the raw status at error
        # or awaitingInput while the program's own answer was fine.
        elab_at = label_set_at(snap, rs.labels.elaborating)
        wanted = [
            q
            for q in prompts[:-1]
            if (elab_at is None or q.created_at > elab_at)
            and q.session is not None
            and (
                q.session.status in ("error", "awaitingInput")
                or (q.kind == "review" and q.session.status == "complete")
            )
        ]
        wanted.append(prompts[-1])
        for q in wanted:
            if q.session is not None and q.session.status in FINISHED_STATUSES:
                # V5: nobody wrote in this prompt's thread -> the newest activities hold the answer
                terminal = await app.session_terminal(q.session.id, human_in_thread(q.comment, rs.cfg))
                # Pixi's exact answer from porta; when porta cannot give it the issue is read but not decided
                answer = await porta_final_answer(rs, snap.identifier, snap.id, q.comment.id, terminal)
                if answer is None:
                    rs.porta_skipped.add(snap.id)
                    break
                snap = with_session(snap, q.comment.id, answer)
    return snap


def _active_ids(labels: Labels) -> frozenset[str]:
    return frozenset({labels.elaborating, labels.plan_review})


def _slot_delta(snap: IssueSnapshot, d: Decision, labels: Labels) -> int:
    active = _active_ids(labels)
    before = bool(snap.label_ids & active)
    after = bool(((snap.label_ids - d.remove) | d.add) & active)
    return int(after) - int(before)


# --- applying one decision ---------------------------------------------------------


def _comment_count(d: Decision) -> int:
    return int(d.post_prompt is not None) + int(d.program_comment is not None)


async def _create_comment_json(client: Any, issue_id: str, body: str, prompt: bool = False) -> dict[str, Any]:
    created = await client.create_comment(issue_id, body, prompt)
    return {"id": created.id, "created_at": created.created_at.isoformat(), "user_id": created.user_id}


def _log_issue(rs: _Round, snap: IssueSnapshot, d: Decision, applied: bool, note: str | None = None) -> None:
    rs.ctx.log(
        "mi_issue_forge_issue",
        issue=snap.identifier,
        row=d.row,
        reason=d.reason,
        applied=applied,
        note=note,
    )
    rs.issues.append(
        {"issue": snap.identifier, "row": d.row, "reason": d.reason, "applied": applied}
    )


# The row 14 removals that carry the D-61 comment: their comment goes out before the label comes off.
D61_COMMENT_FIRST_REASONS = frozenset({"R14_AWAITING_OUTSIDE_TRIAGE", "R14_NEEDS_HUMAN_OUTSIDE_TRIAGE"})


async def apply_decision(rs: _Round, snap: IssueSnapshot, prompts: list[Prompt], d: Decision) -> bool:
    """Write one decision. Returns True when it was applied (or would be, in a dry run)."""
    ctx, cfg, clients = rs.ctx, rs.cfg, rs.clients
    app = clients.app

    if d.row in ("noop", "wait", "case13"):
        _log_issue(rs, snap, d, False)
        return False

    if rs.halted:  # a write already came out under the wrong identity: nothing more this round
        _log_issue(rs, snap, d, False, "round_halted")
        return False

    n_comments = _comment_count(d)
    if n_comments and rs.comments_written + n_comments > cfg.max_comments_per_round:
        _log_issue(rs, snap, d, False, "comment_budget")
        return False

    # 1. Build everything that can fail before the first write.
    body: str | None = None
    if d.post_prompt is not None:
        kind, type_ = d.post_prompt
        try:
            # D-96: the HOW_TO_TEST pointer of a listed repository; "" (the list is empty, or the repository is not on it) adds nothing
            guide = stage1_test_guide(kind, cfg.language, snap.description, cfg.guides_repos)
            body = prompt_body(rs.texts, kind, cfg.language, type_, d.prompt_fix, owner=cfg.github_owner, guide=guide)
        except ValueError as exc:
            rs.errors.append({"issue": snap.identifier, "error": "prompt_assembly", "detail": str(exc)[:200]})
            _log_issue(rs, snap, d, False, "prompt_assembly")
            return False
        app.ensure_credential()  # a missing credential must not leave a label without its prompt
    comment_text: str | None = None
    if d.program_comment is not None:
        comment_text = program_text(d.program_comment, cfg.language, **dict(d.comment_params))
        app.ensure_credential()

    if cfg.dry_run:
        ctx.log("mi_issue_forge_would_write", issue=snap.identifier, **decision_log_fields(d))
        _log_issue(rs, snap, d, True, "dry_run")
        return True

    # 1b. A third error that is only the 15-minute no-session stand-in: Linearbot may have opened
    # the real session since, and needs-human would then be written while Pixi is running. The same
    # fresh read as step 5; the next round sees the real session and waits.
    if d.reason == "R11_THIRD_ERROR" and prompts and prompts[-1].session is NO_SESSION_ERROR:
        fresh_comments, cut = await app.issue_comments(snap.id)
        if cut:
            raise SnapshotIncomplete(snap.identifier)
        fresh_prompts = prompts_of(replace(snap, comments=tuple(fresh_comments)), rs.heads, cfg)
        latest_id = prompts[-1].comment.id
        if any(p.comment.id == latest_id and p.session is not None for p in fresh_prompts):
            ctx.log("mi_issue_forge_late_session_skip", issue=snap.identifier, row=d.row)
            _log_issue(rs, snap, d, False, "late_session_skip")
            return False

    # 2. Re-read: write only if the labels and the status did not change since the snapshot.
    if d.add or d.remove or d.set_state_id is not None:
        fresh = await app.issue_core(snap.id)
        if fresh.label_ids != snap.label_ids or fresh.state_id != snap.state_id:
            ctx.log("mi_issue_forge_issue_changed_skip", issue=snap.identifier, row=d.row)
            _log_issue(rs, snap, d, False, "issue_changed_skip")
            return False

    async def write_comment() -> None:
        assert comment_text is not None and d.program_comment is not None
        code = d.program_comment
        await ctx.step(
            f"comment:{snap.identifier}:{code}",
            lambda: _create_comment_json(app, snap.id, comment_text),
        )
        rs.comments_written += 1

    # 2b. DECISION (BER-980 D-61, plan 8.3 "the comment is written once"; the write order is Claude's implementation choice of
    # 2026-10-21, D-42, not a user decision): the comment of a row 14 removal outside Triage is written BEFORE the label comes
    # off. After the removal the row never runs again, so a comment that failed to go out would be lost and the person would get
    # no notice at all; written first, a failed removal is retried next round and the saved comment is not written twice
    # (``logic._own_removal_comment_exists``). The other comments go after their labels (step 6).
    comment_first = comment_text is not None and d.reason in D61_COMMENT_FIRST_REASONS
    if comment_first:
        await write_comment()

    # 3. Labels: one issueUpdate removes the old flow label and adds the new one (probe 9).
    if d.add or d.remove:
        add, remove = sorted(d.add), sorted(d.remove)
        try:
            await ctx.step(
                f"labels:{snap.identifier}:{d.row}:{','.join(add)}:{','.join(remove)}",
                lambda: app.update_labels(snap.id, add, remove),
            )
        except LinearInputError as exc:
            ctx.log("mi_issue_forge_label_input_error", issue=snap.identifier, detail=exc.message[:200])
            _log_issue(rs, snap, d, False, "label_input_error")
            return False

    # 4. Duplicate (probe 12): the relation moves the issue to the Duplicate state by itself;
    # the state alone is rejected without a relation. Set the state only if it did not move.
    if d.relation_to is not None and d.set_state_id is not None:
        original, state_id = d.relation_to, d.set_state_id
        try:
            await ctx.step(
                f"relation:{snap.identifier}:{original}",
                lambda: app.create_relation(snap.id, original),
            )
            after = await app.issue_core(snap.id)
            moved_by_relation = after.state_type == "duplicate"
            if not moved_by_relation:
                await ctx.step(
                    f"state:{snap.identifier}:{state_id}",
                    lambda: app.set_state(snap.id, state_id),
                )
            ctx.log(
                "mi_issue_forge_duplicate",
                issue=snap.identifier,
                state_moved_by_relation=moved_by_relation,
            )
        except LinearInputError as exc:
            ctx.log("mi_issue_forge_duplicate_input_error", issue=snap.identifier, detail=exc.message[:200])
            rs.errors.append({"issue": snap.identifier, "error": "duplicate_input_error"})

    # 5. Prompt, as the app, under the guard against an overlapping round.
    if d.post_prompt is not None and body is not None:
        fresh_comments, cut = await app.issue_comments(snap.id)
        if cut:
            raise SnapshotIncomplete(snap.identifier)
        fresh_prompts = prompts_of(replace(snap, comments=tuple(fresh_comments)), rs.heads, cfg)
        if {p.comment.id for p in fresh_prompts} - {p.comment.id for p in prompts}:
            ctx.log("mi_issue_forge_newer_prompt_skip", issue=snap.identifier, row=d.row)
            _log_issue(rs, snap, d, False, "newer_prompt_skip")
            return False
        if d.reason == "R10_RETRY" and prompts and prompts[-1].session is NO_SESSION_ERROR:
            # The "error" was only the 15-minute stand-in for a missing session, and Linearbot may
            # have opened the real session since. fresh_prompts carry no stand-in, so a session
            # there is a real one: a repost would run Pixi twice on the issue.
            latest_id = prompts[-1].comment.id
            if any(p.comment.id == latest_id and p.session is not None for p in fresh_prompts):
                ctx.log("mi_issue_forge_late_session_skip", issue=snap.identifier, row=d.row)
                _log_issue(rs, snap, d, False, "late_session_skip")
                return False
        kind, type_ = d.post_prompt
        created = await ctx.step(
            f"prompt:{snap.identifier}:{kind}:{type_}:{len(prompts)}",
            lambda: _create_comment_json(app, snap.id, body, True),
        )
        rs.comments_written += 1
        if created.get("user_id") not in cfg.program_actor_ids:
            # Written by someone other than the program's app (a wrong credential): the next round
            # does not see it as a prompt (PROGRAM_ACTOR_IDS) and would post it again, so every
            # further write in this round stops and a person must look.
            ctx.log("mi_issue_forge_error", error="prompt_author_mismatch", issue=snap.identifier)
            rs.errors.append({"issue": snap.identifier, "error": "prompt_author_mismatch"})
            rs.halted = True
            _log_issue(rs, snap, d, True, "prompt_author_mismatch")
            return True

    # 6. Program comment, with the app credential, after the labels.
    if comment_text is not None and not comment_first:
        await write_comment()

    _log_issue(rs, snap, d, True)
    return True


# --- the schedule round --------------------------------------------------------------


async def _guarded(rs: _Round, identifier: str, work: Callable[[], Awaitable[Any]]) -> Any:
    """Run one issue's work; record any failure and carry on with the next issue."""
    try:
        return await work()
    except Exception as exc:  # noqa: BLE001 - one issue must not stop the round
        detail = str(exc)[:200]
        rs.ctx.log("mi_issue_forge_issue_error", issue=identifier, error=type(exc).__name__, detail=detail)
        rs.errors.append({"issue": identifier, "error": type(exc).__name__, "detail": detail})
        return None


def _prompt_needs_reply_format(rs: _Round, snap: IssueSnapshot, d: Decision) -> Decision:
    """A decision that would post a prompt becomes a stop when the reply format file that prompt names cannot be used (the
    problem was logged once, at the start of the round)."""
    if d.post_prompt is None or d.post_prompt[0] not in rs.reply_format_problems:
        return d
    held = snap.label_ids & rs.labels.flow
    current = next(iter(held)) if len(held) == 1 else None
    kind = d.post_prompt[0]
    return without_reply_format(
        d, rs.labels, current, reply_format_rel(kind, rs.cfg.language), rs.reply_format_problems[kind]
    )


async def _decide_in_progress(rs: _Round, snap: IssueSnapshot, team: TeamInfo, prompts: list[Prompt]) -> Decision:
    target: Any = MISSING
    identifier = needs_duplicate_lookup(snap, rs.labels, team, prompts, rs.cfg)
    if identifier is not None:
        target = await rs.clients.app.issue_by_identifier(identifier)
    d = decide_in_progress(snap, rs.labels, team, prompts, rs.cfg, target, rs.templates, rs.now)
    return _prompt_needs_reply_format(rs, snap, d)


async def _handle_in_progress(rs: _Round, snap: IssueSnapshot, team: TeamInfo) -> int:
    """Decide and apply, chaining once after row 3. Returns the change in running issues."""
    delta = 0
    for attempt in range(2):
        if snap.id in rs.porta_skipped:  # porta gave no answer: nothing is decided, the next round reads again
            break
        prompts = prompts_of(snap, rs.heads, rs.cfg, rs.now)
        d = await _decide_in_progress(rs, snap, team, prompts)
        applied = await apply_decision(rs, snap, prompts, d)
        if applied:
            delta += _slot_delta(snap, d, rs.labels)
        # A row 3 that already posted the fix round (BER-973) has nothing left to chain.
        chain = applied and d.row == "3" and d.post_prompt is None
        chain = chain and rs.cfg.chain_after_label_only and not rs.cfg.dry_run
        if attempt == 0 and chain:
            snap = await _snapshot(rs, snap.id)
            continue
        break
    return delta


async def _remove_stage2_labels(rs: _Round, ref: IssueRef) -> None:
    """DECISION (BER-980 J5, user 2026-10-20): with EXECUTE_ENABLED False, a Triage issue that still holds a
    stage-2 pixi-flow label (a person moved it back to Triage while stage 2 was on) would make row 1 fail on
    the exclusive label group every round. Take those labels off; the issue starts by row 1 in a later round.
    ``pixi-execute``, ``pixi-post-review`` and ``pixi-would-merge`` stay (they are not in the group); the
    shared ``pixi-needs-human`` is stage 1's human gate and stays. With stage 2 on, E18 does this."""
    core = await rs.clients.app.issue_core(ref.id)  # labels and status only: no history or comments are needed
    stale = core.label_ids & rs.labels.other_flow
    if core.state_type != "triage" or not stale:
        return
    snap = IssueSnapshot(
        id=core.id,
        identifier=core.identifier,
        team_id=core.team_id,
        created_at=core.created_at,
        state_id=core.state_id,
        state_type=core.state_type,
        label_ids=core.label_ids,
        creator_id=core.creator_id,
        creator_bot_actor_id=core.creator_bot_actor_id,
        delegate_id=core.delegate_id,
        history=(),
        comments=(),
        label_names=core.label_names,
        description=core.description,
    )
    await apply_decision(rs, snap, [], Decision(row="1", reason="R1_REMOVE_STAGE2_LABEL", remove=stale))


async def _handle_new(rs: _Round, ref: IssueRef, running: int) -> int:
    """Decide row 1 for one Triage issue. Returns the new number of running issues."""
    snap = await _snapshot(rs, ref.id)
    if snap.id in rs.porta_skipped:  # porta gave no answer: nothing is decided this round
        return running
    prompts = prompts_of(snap, rs.heads, rs.cfg, rs.now)
    d = _prompt_needs_reply_format(rs, snap, decide_new(snap, rs.labels, rs.cfg, running, prompts, rs.now))
    applied = await apply_decision(rs, snap, prompts, d)
    # An unlabelled issue with an unfinished prompt occupies a slot as well. A start that became a stop (no prompt) holds none.
    if (applied and d.post_prompt is not None) or d.reason == "R1_UNFINISHED_PROMPT":
        running += 1
    return running


async def _check_identity(app: Any, cfg: Config) -> None:
    """Identity guard: the credential must act as the program's app, else nothing is written.

    One ``viewer { id }`` read per schedule round, before any write, never cached across rounds
    (a dry run runs it too: it only reads). Fails closed: a failed query is a mismatch as well.
    """
    try:
        viewer = await app.viewer_id()
    except Exception as exc:  # noqa: BLE001 - any failure to prove the identity ends the round
        raise RoundError("identity_mismatch", f"viewer query failed: {type(exc).__name__}") from exc
    if viewer not in cfg.program_actor_ids:
        raise RoundError("identity_mismatch", f"credential acts as {viewer}, not the program's app")


def _allowed(cfg: Config, refs: list[IssueRef]) -> list[IssueRef]:
    """The issue refs the probe allowlist lets through (all of them when it is None)."""
    if cfg.only_issue_ids is None:
        return refs
    return [r for r in refs if r.id in cfg.only_issue_ids]


async def run_round(ctx: Any, cfg: Config, clients: Clients) -> dict[str, Any]:
    started = _monotonic()
    now = _round_now()
    try:
        texts = load_texts(cfg.data_dir)
    except PromptFilesError as exc:
        ctx.log("mi_issue_forge_error", error="prompt_files_unreadable", detail=str(exc)[:200])
        return {"version": VERSION, "mode": "schedule", "error": "prompt_files_unreadable", "detail": str(exc)[:200]}

    app = clients.app
    teams = {t.key: t for t in await app.teams(list(cfg.teams))}
    # DECISION (BER-980 J5, user 2026-10-20): stage 1 always asks for the stage-2 label names in the same
    # query (19 names), in both positions of the EXECUTE_ENABLED switch. A stage-2 flow label on a Triage
    # issue keeps stage 1 from starting it (R1), and with the switch off stage 1 removes it itself.
    wanted_names = _label_names(cfg) + exec_label_names(cfg)
    label_infos = await app.labels(wanted_names)
    await _check_identity(app, cfg)
    labels = resolve_labels(label_infos, cfg)
    labels = replace(
        labels,
        other_flow=optional_exec_flow_ids(label_infos, cfg),
        execute=optional_execute_id(label_infos, cfg),
        execute_ambiguous=execute_label_ambiguous(label_infos, cfg),
    )
    try:
        templates: Templates | None = load_templates(cfg.templates_dir, cfg.language)
    except TemplateFilesError as exc:  # only a check point stops an issue; the round goes on
        templates = None
        ctx.log("mi_issue_forge_error", error="templates_unreadable", detail=str(exc)[:200])
    rs = _Round(
        ctx, cfg, clients, texts, prompt_heads(texts), labels, now, templates=templates, label_infos=label_infos
    )
    for kind, keys in STAGE1_REPLY_KEYS.items():  # each stage-1 prompt names the reply format file of its step
        try:
            rs.reply_formats[kind] = load_reply_format(cfg.templates_dir, kind, cfg.language, keys)
        except TemplateFilesError as exc:
            rel = reply_format_rel(kind, cfg.language)
            rs.reply_format_problems[kind] = str(exc).removeprefix(f"{rel}: ")[:200]
            ctx.log("mi_issue_forge_error", error="reply_format_unreadable", kind=kind, detail=str(exc)[:200])
    ctx.log(
        "mi_issue_forge_round_start",
        task_id=getattr(ctx, "task_id", None),
        files=dict(texts.sha256),
        reply_formats={kind: {"path": f.path, "sha256": f.sha256} for kind, f in rs.reply_formats.items()},
        dry_run=cfg.dry_run,
        only_issues=None if cfg.only_issue_ids is None else len(cfg.only_issue_ids),
    )

    # Two passes: MAX_RUNNING is global across TEAMS, so every team's running issues are counted
    # before any new issue starts, and the new ones start oldest first across the teams.
    running = 0
    new: list[IssueRef] = []
    for key in cfg.teams:
        team = teams.get(key)
        if team is None:
            raise RoundError("team_missing", key)
        if team.id != cfg.team_ids.get(key) or team.duplicate_id is None:
            ctx.log("mi_issue_forge_team_mismatch", team=key)
            rs.errors.append({"team": key, "error": "team_mismatch"})
            continue

        # Probe allowlist: both lists the round acts on are cut before any snapshot, decision,
        # chaining or MAX_RUNNING / MAX_COMMENTS accounting, so other issues cost nothing.
        in_progress = _allowed(cfg, await app.list_in_progress(team.id, sorted(labels.flow)))
        team_new = _allowed(cfg, await app.list_new(team.id))
        new += [r for r in team_new if not (r.label_ids & (labels.flow | labels.other_flow))]
        if not cfg.execute_enabled:  # J5: with stage 2 off nobody else takes a stage-2 label off a Triage issue
            for ref in team_new:
                if ref.label_ids & labels.other_flow:
                    await _guarded(rs, ref.identifier, lambda ref=ref: _remove_stage2_labels(rs, ref))

        snaps: list[IssueSnapshot] = []
        for ref in in_progress:
            snap = await _guarded(rs, ref.identifier, lambda ref=ref: _snapshot(rs, ref.id))
            if snap is not None:
                snaps.append(snap)
        running += running_count(
            ((s, prompts_of(s, rs.heads, cfg, rs.now)) for s in snaps), labels
        )

        for snap in snaps:
            delta = await _guarded(rs, snap.identifier, lambda snap=snap: _handle_in_progress(rs, snap, team))
            running += delta or 0

    new.sort(key=lambda r: (r.created_at or datetime.max.replace(tzinfo=timezone.utc), r.identifier))
    for ref in new:
        if rs.halted:
            ctx.log("mi_issue_forge_round_halted", errors=len(rs.errors))
            break
        if running >= cfg.max_running:
            break
        if _monotonic() - started >= cfg.round_budget_seconds:
            ctx.log("mi_issue_forge_budget_exhausted", seconds=round(_monotonic() - started, 1))
            break
        if rs.comments_written >= cfg.max_comments_per_round:
            ctx.log("mi_issue_forge_comment_budget_exhausted", comments=rs.comments_written)
            break
        before = running
        result = await _guarded(
            rs, ref.identifier, lambda ref=ref, running=running: _handle_new(rs, ref, running)
        )
        running = before if result is None else result

    # Stage 2 (BER-980): the second pass, after every stage-1 write. It never raises, and with
    # EXECUTE_ENABLED False nothing of it runs: no read, no key in the result.
    exec_result: dict[str, Any] | None = None
    if cfg.execute_enabled:
        if rs.halted:
            ctx.log("mi_issue_forge_round_halted", errors=len(rs.errors), stage=2)
            exec_result = {"skipped": "round_halted"}
        else:
            from mi_issue_forge.execute import run_execute_pass  # lazy: execute.py imports this module

            exec_result = await run_execute_pass(rs, teams, started)

    result_dict: dict[str, Any] = {
        "version": VERSION,
        "mode": "schedule",
        "dry_run": cfg.dry_run,
        "only_issues": None if cfg.only_issue_ids is None else sorted(cfg.only_issue_ids),
        "running": running,
        "issues": rs.issues,
        "errors": rs.errors,
    }
    if exec_result is not None:
        result_dict["execute"] = exec_result
    return result_dict


# --- the webhook run ----------------------------------------------------------------------


def _skipped(reason: str) -> dict[str, Any]:
    return {"version": VERSION, "mode": "webhook", "skipped": reason}


def _skipped_logged(
    ctx: Any, reason: str, data: Mapping[str, Any], age_s: float | None = None
) -> dict[str, Any]:
    """A skip that a person debugging a missed takeover needs to see in the run log."""
    fields: dict[str, Any] = {"reason": reason}
    issue = data.get("identifier") or data.get("id")
    if issue:
        fields["issue"] = str(issue)
    if age_s is not None:
        fields["age_s"] = round(age_s, 1)
    ctx.log("mi_issue_forge_webhook_skipped", **fields)
    return _skipped(reason)


async def run_webhook(wh: Any, ctx: Any, cfg: Config, clients: Clients) -> dict[str, Any]:
    """Takeover detection. Writes nothing to Linear; may ask Porta to interrupt.

    Only a fresh event (``webhookTimestamp`` within ``cfg.webhook_max_age_seconds``) that
    happened strictly after the latest prompt comment can interrupt.

    With ``EXECUTE_ENABLED`` the program's stage-2 prompts count as well (BER-980): when the latest prompt
    is a stage-2 one, only a stage-2 takeover interrupts (see ``execute.exec_takeover_event``); when it is
    a stage-1 prompt, today's rules apply unchanged. With the switch off none of that code runs.
    """
    body = wh.get("body") if isinstance(wh, Mapping) else None
    if not isinstance(body, dict) or body.get("type") != "Issue" or body.get("action") != "update":
        return _skipped("not_issue_update")
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    if data.get("teamId") not in cfg.team_ids.values():
        return _skipped("other_team")
    # Probe allowlist, before any Linear read or Porta call. With stage 2 on, an issue passes when either
    # stage's list lets it through; the list of the stage of the latest prompt is enforced below.
    s1_allowed = cfg.only_issue_ids is None or data.get("id") in cfg.only_issue_ids
    s2_allowed = cfg.execute_enabled and (
        cfg.execute_only_issue_ids is None or data.get("id") in cfg.execute_only_issue_ids
    )
    if not (s1_allowed or s2_allowed):
        return _skipped("issue_not_allowed")
    try:  # structure of the real body (probe 6/13); logging must never break the run
        ctx.log("mi_issue_forge_webhook_event", **webhook_event_fields(body))
    except Exception:  # noqa: BLE001
        pass
    if not cfg.interrupt_enabled:
        return _skipped("interrupt_disabled")

    # Replay guard, before any Linear call: a signed takeover event replayed later must not stop a
    # newer Pixi session. The signed webhookTimestamp bounds the age; the event time is compared
    # with the latest prompt once that is known.
    timestamp = body.get("webhookTimestamp")
    now_s = _now()
    age_s = webhook_age_seconds(timestamp, now_s)
    stale = webhook_stale_reason(timestamp, now_s, cfg.webhook_max_age_seconds)
    if stale is not None:
        return _skipped_logged(ctx, stale, data, age_s)
    event_time = webhook_event_time(body)
    if event_time is None:
        return _skipped_logged(ctx, "no_event_time", data, age_s)

    updated_from = body.get("updatedFrom") if isinstance(body.get("updatedFrom"), dict) else {}
    old_ids = updated_from.get("labelIds")
    old = set(old_ids) if isinstance(old_ids, list) else None
    new = set(data.get("labelIds") or [])
    label_diff = (old ^ new) if old is not None else set()
    state_changed = "stateId" in updated_from
    if not label_diff and not state_changed:
        return _skipped("irrelevant")  # for example a description-only edit

    actor = body.get("actor") if isinstance(body.get("actor"), dict) else {}
    actor_id = actor.get("id")
    if actor_id in cfg.program_actor_ids:
        return _skipped("program_actor")
    if actor_id in cfg.pixi_user_ids:
        return _skipped("pixi_actor")

    try:
        texts = load_texts(cfg.data_dir)
    except PromptFilesError as exc:
        raise RoundError("prompt_files_unreadable", str(exc)) from exc
    heads = prompt_heads(texts)
    app = clients.app

    # Stage 2 on: its prompt files and labels. Unreadable files or missing labels never break the webhook;
    # it falls back to the stage-1 behaviour and says so.
    exec_texts: Any = None
    exec_head_map: Mapping[tuple[str, str], str] = {}
    if cfg.execute_enabled:
        from mi_issue_forge import execute  # lazy: execute.py imports this module
        from mi_issue_forge.exec_prompts import exec_heads, load_exec_texts

        try:
            exec_texts = load_exec_texts(cfg.data_dir)
            exec_head_map = exec_heads(exec_texts)
        except PromptFilesError as exc:
            ctx.log("mi_issue_forge_error", error="exec_prompt_files_unreadable", detail=str(exc)[:200])
            exec_texts = None

    labels: Labels | None = None
    xl: Any = None
    if not state_changed or (exec_texts is not None and label_diff):
        wanted = _label_names(cfg) + (exec_label_names(cfg) if exec_texts is not None else [])
        infos = await app.labels(wanted)
        try:
            labels = resolve_labels(infos, cfg)
        except RoundError:
            if not state_changed:
                raise  # as before: a label event cannot be judged without the stage-1 labels
            # a state change never needed them; stage 2 only asked for them to read a label diff
        if exec_texts is not None and labels is not None:
            try:
                xl = resolve_exec_labels(infos, cfg, labels)
            except RoundError as exc:  # only the stage-1 set counts
                ctx.log("mi_issue_forge_error", error="exec_label_mismatch", detail=exc.detail[:200])
    if not state_changed:
        assert labels is not None
        watched = labels.flow | {labels.skip}
        if xl is not None:
            watched = watched | xl.flow | {xl.execute}
        if not label_diff & watched:
            return _skipped("irrelevant")  # a team label such as Bug

    issue_id = data.get("id")
    if not isinstance(issue_id, str):
        return _skipped("no_issue_id")
    comments, _cut = await app.issue_comments(issue_id)
    prompts = prompts_from_comments(comments, heads, cfg)
    if exec_texts is not None:
        prompts = sorted(
            [*prompts, *execute.exec_prompts_from_comments(comments, exec_head_map, cfg)],
            key=lambda p: p.created_at,
        )
    latest = prompts[-1] if prompts else None
    if latest is None or latest.session is None or latest.session.status not in ("pending", "active", "stale"):
        return _skipped("no_active_session")
    if event_time <= latest.created_at:  # spec 04, "Issue-történet": a takeover is after the prompt
        return _skipped_logged(ctx, "event_before_prompt", data, age_s)

    if exec_texts is not None and latest.kind in EXEC_PROMPT_KINDS:
        # Stage 2: only a stage-2 takeover interrupts, and only inside the stage-2 allowlist.
        if not s2_allowed:
            return _skipped("issue_not_allowed")
        if label_diff and (xl is None or labels is None):  # a label event needs the ids; a state event does not
            return _skipped_logged(ctx, "exec_labels_unavailable", data, age_s)
        state_type: str | None = None
        if state_changed:
            state = data.get("state") if isinstance(data.get("state"), dict) else {}
            state_type = state.get("type") if isinstance(state.get("type"), str) else None
            if state_type is None:  # the body carries the state in the real shape; else one read
                state_type = (await app.issue_core(issue_id)).state_type
        why = execute.exec_takeover_event(
            old_label_ids=old,
            new_label_ids=new,
            state_type=state_type,
            state_changed=state_changed,
            labels=labels,
            xl=xl,
        )
        if why is None:
            return _skipped_logged(ctx, "exec_irrelevant", data, age_s)
    else:
        if not s1_allowed:
            return _skipped("issue_not_allowed")
        if exec_texts is not None and labels is not None and not state_changed:
            # The label pre-filter above admitted the stage-2 labels too; a stage-2 label alone does not
            # stop a stage-1 run.
            if not label_diff & (labels.flow | {labels.skip}):
                return _skipped("irrelevant")

    thread_key = prompt_thread_key(issue_id, latest.comment.id)
    session_id = latest.session.id
    result = await ctx.step(
        f"interrupt:{issue_id}:{latest.comment.id}",
        lambda: _interrupt_json(clients.porta, thread_key, session_id),
    )
    ctx.log(
        "mi_issue_forge_interrupt",
        issue=str(data.get("identifier") or issue_id),
        status=result["status"],
        interrupted=result["interrupted"],
    )
    return {
        "version": VERSION,
        "mode": "webhook",
        "interrupted": result["interrupted"],
        "status": result["status"],
    }


async def _interrupt_json(porta: Any, thread_key: str, session_id: str) -> dict[str, Any]:
    r = await porta.interrupt(thread_key, session_id)
    return {"status": r.status_code, "interrupted": r.interrupted, "execution_id": r.execution_id}
