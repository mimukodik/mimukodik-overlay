"""Stage 2 (execution) of mi-issue-forge, BER-980: the second pass of the schedule round.

``run_execute_pass`` runs inside the same schedule round, after every stage-1 write, and only when
``EXECUTE_ENABLED`` is on (``run.run_round`` calls it; with the switch off nothing here runs). It reads
the issues that carry a stage-2 flow label, and the approved Todo issues with ``pixi-execute``, builds
a snapshot of each, prefetches the pull request from GitHub, asks the pure decisions of
``exec_logic`` what to do, and writes the answer: the label first, then the send-back comment, then
the prompt, then the program comment (spec 02, "Részletek, 2. szakasz"). It never raises.

The pieces that make it safe next to stage 1:

- It shares the round's identity guard and ``rs.halted``: a halted stage 1 means stage 2 writes
  nothing, and a stage-2 prompt written under the wrong identity halts the rest of the round.
- A missing stage-2 label is ``exec_label_mismatch`` for stage 2 alone; stage 1 has already run.
- The global ``DRY_RUN`` covers every stage-2 write (``mi_issue_forge_would_write``).
- It has its own comment counter. Executions in progress run every round; the round's time budget and
  the comment budget only limit the new starts (E1, E19, E21).
- It never sets an issue's status (spec: a person does that).
- GitHub is read through ``GitHubClient``; the only writes to GitHub are the merge call and the branch update (BER-985
  D-90), each reached from exactly one place below, inside an ``if cfg.auto_merge``. In shadow mode (``AUTO_MERGE``
  False) that code is unreachable.
- Every ``ctx.step`` name starts with ``exec:`` and its result is a plain JSON-compatible dict.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

import mi_issue_forge.merge_gate as mg
import mi_issue_forge.run as run_module
from mi_issue_forge.clients import LinearError, LinearInputError, TransportError
from mi_issue_forge.config import Config
from mi_issue_forge.exec_base import (
    TOO_MANY,
    ExecLabels,
    ExecPrompt,
    exec_prompts_of,
    exec_session_state,
)
from mi_issue_forge.exec_logic import (
    EXEC_TAKEOVER_STATE_TYPES,
    ExecDecision,
    GhProblem,
    MERGE_STATUS_EVENT,
    PROMPT_STATUS_EVENT,
    GhView,
    NeedGitHub,
    after_failed_update,
    decide_exec_in_progress,
    decide_github_stop,
    e8_after_failed_put,
    exec_decision_log_fields,
    forward_status_move,
    github_transient_due,
    without_reply_format,
    without_review_method,
)
from mi_issue_forge.exec_resume import decide_exec_start, exec_start_kind, may_be_returning
from mi_issue_forge.exec_timeline import exec_in_scope, latest_e1_at
from mi_issue_forge.exec_prompts import (
    EXEC_KINDS,
    EXEC_REPLY_KEYS,
    ExecTexts,
    exec_heads,
    exec_program_text,
    exec_prompt_body,
    exec_prompt_kind,
    load_exec_texts,
)
from mi_issue_forge.github import GhComment, GitHubError, GitHubNotFound
from mi_issue_forge.logic import (
    FINISHED_STATUSES,
    NO_SESSION_ERROR,
    Comment,
    HistoryEntry,
    IssueCore,
    IssueRef,
    IssueSnapshot,
    Labels,
    Prompt,
    Session,
    TeamInfo,
    human_in_thread,
    label_set_at,
    with_session,
)
from mi_issue_forge.prompts import (
    REVIEW_METHOD,
    PromptFilesError,
    ReplyFormat,
    ReviewMethod,
    TemplateFilesError,
    load_reply_format,
    load_review_method,
    reply_format_rel,
)
from mi_issue_forge.run import RoundError, SnapshotIncomplete, _create_comment_json

MAX_GITHUB_ROUNDS = 8  # a decision asks for the pull request, then its gate data, the update check (D-90), the viewer (real mode) or the behind read (D-90), and once the pull request the issue follows for the mention read (D-54), plus one spare: never more
# Notes of an applied-or-skipped start that may still have left a live Pixi session behind. They count
# in the running total (the stage-1 rule): an unlisted skip (budget, assembly error, label error) wrote
# nothing before it stopped.
COUNTED_SKIPS = frozenset({"dry_run", "issue_changed_skip", "newer_prompt_skip", "late_session_skip", "prompt_author_mismatch"})
SENT_BACK_KIND_WORD = {"implement": "implement", "pr_review": "review", "fix": "fix"}


class ExecSnapshotIncomplete(SnapshotIncomplete):
    """History or comments were cut off at the page cap: the issue is skipped this round."""


class GhTransient(RuntimeError):
    """GitHub could not be read (network error, 5xx, 401, 403, 429, a repository the token cannot see, any
    other 4xx but a 404 on the pull request): there is no decision from the read this round. A broken GitHub
    credential or token scope must not start a second implementation, so what happens next is
    ``decide_github_stop`` (BER-980 J2 and V12): an answer a retry will not change (``permanent``) moves the
    issue to pixi-needs-human with a comment at once, a transient one after ``GITHUB_TRANSIENT_MAX_ROUNDS``
    rounds; before that, and at ``pixi-awaiting-merge``, the next round simply tries again.

    ``problem`` says what GitHub answered (repo, number, the read, status, message, the cause key)."""

    def __init__(self, message: str, problem: GhProblem) -> None:
        super().__init__(message)
        self.problem = problem

    @property
    def permanent(self) -> bool:
        return self.problem.permanent


# A 4xx that a retry may change: auth, rate limit, timeout. Any other 4xx but 404 will keep coming.
RETRYABLE_CLIENT_ERRORS = frozenset({401, 403, 404, 408, 429})


@dataclass
class _Exec:
    rs: run_module._Round
    xl: ExecLabels
    texts: ExecTexts
    heads: Mapping[tuple[str, str], str]
    review_method: ReviewMethod | None = None  # BER-985 D-70: None when the file cannot be read
    # The reply format file of each step (``EXEC_KINDS``): the loaded file, or in ``reply_format_problems`` why it cannot be used
    reply_formats: dict[str, ReplyFormat] = field(default_factory=dict)
    reply_format_problems: dict[str, str] = field(default_factory=dict)
    running: int = 0
    issues: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    # BER-985 D-90: the repositories the program merged a pull request in during this round (memory of the round only, nothing
    # is stored): at most one merge per repository per round
    merged_repos: set[str] = field(default_factory=set)

    @property
    def cfg(self) -> Config:
        return self.rs.cfg

    @property
    def labels(self) -> Labels:
        return self.rs.labels


@dataclass
class _Candidate:
    ref: IssueRef
    snap: IssueSnapshot
    eprompts: list[ExecPrompt]
    kind: str  # new | E19 | E21
    since: datetime  # when pixi-execute was put on the issue: the order of the starts


# --- allowlist, ordering helpers --------------------------------------------------------------


def exec_allowed(cfg: Config, refs: list[IssueRef]) -> list[IssueRef]:
    """The issue refs the stage-2 probe allowlist lets through (all of them when it is None)."""
    if cfg.execute_only_issue_ids is None:
        return refs
    return [r for r in refs if r.id in cfg.execute_only_issue_ids]


def exec_slot_delta(snap: IssueSnapshot, d: ExecDecision, xl: ExecLabels) -> int:
    """The change in running issues after an applied in-progress decision: a working label gone (-1)."""
    before = bool(snap.label_ids & xl.working)
    after = bool(((snap.label_ids - d.remove) | d.add) & xl.working)
    return int(after) - int(before)


def exec_running_count(items: Iterable[tuple[IssueSnapshot, Sequence[ExecPrompt]]], xl: ExecLabels) -> int:
    """Issues occupying a slot, each once: a working label (whatever else is on the issue), or the latest
    stage-2 prompt with an unfinished session."""
    count = 0
    for snap, eprompts in items:
        if snap.label_ids & xl.working:
            count += 1
        elif eprompts and exec_session_state(eprompts[-1].session) == "unfinished":
            count += 1
    return count


def exec_prompts_from_comments(
    comments: Iterable[Comment], heads: Mapping[tuple[str, str], str], cfg: Config
) -> list[Prompt]:
    """The program's stage-2 prompts among ``comments`` (the webhook has no snapshot): top level, written
    by the program's app, recognised by their head. Oldest first."""
    out: list[Prompt] = []
    for c in comments:
        if c.parent_id is not None or c.user_id is None or c.user_id not in cfg.program_actor_ids:
            continue
        kind = exec_prompt_kind(c.body, heads)
        if kind is not None:
            out.append(Prompt(c, kind))
    out.sort(key=lambda p: p.created_at)
    return out


def exec_takeover_event(
    *,
    old_label_ids: set[str] | None,
    new_label_ids: set[str],
    state_type: str | None,
    state_changed: bool,
    labels: Labels | None,
    xl: ExecLabels | None,
) -> str | None:
    """Whether a webhook event takes over a running stage-2 issue (the program interrupts Pixi), and why.

    Only these count: a change of a stage-2 flow label, ``pixi-skip`` added, ``pixi-execute`` removed, a
    move into a completed, canceled, duplicate, backlog or triage state (D-5). A move into a started or
    unstarted state never counts, whoever makes it: the Linear GitHub automation moves the issue to In
    Review as the PR author or as an integration (BER-973, MIM-505, MIM-486)."""
    if old_label_ids is not None and labels is not None and xl is not None:
        diff = old_label_ids ^ new_label_ids
        if diff & xl.flow:
            return "flow_label"
        if labels.skip in new_label_ids and labels.skip not in old_label_ids:
            return "skip_added"
        if xl.execute in old_label_ids and xl.execute not in new_label_ids:
            return "execute_removed"
    if state_changed and state_type in EXEC_TAKEOVER_STATE_TYPES:
        return "closing_state"
    return None


# --- snapshot ------------------------------------------------------------------------------------


async def _raw_snapshot(
    ex: _Exec,
    issue_id: str,
    core: IssueCore | None = None,
    comments: list[Comment] | None = None,
    history: tuple[list[HistoryEntry], bool] | None = None,
) -> tuple[IssueSnapshot, list[ExecPrompt]]:
    """The issue, its history and its comments. Truncated history or comments skip the issue. ``core``,
    ``comments`` and ``history`` (with its cut flag) are passed in when the caller has read them already."""
    rs = ex.rs
    app = rs.clients.app
    if core is None:
        core = await app.issue_core(issue_id)
    history, history_cut = history if history is not None else await app.issue_history(issue_id)
    comments_cut = False
    if comments is None:
        comments, comments_cut = await app.issue_comments(issue_id)
    if history_cut or comments_cut:
        rs.ctx.log(
            "mi_issue_forge_snapshot_truncated", issue=core.identifier, history=history_cut, comments=comments_cut, stage=2
        )
        raise ExecSnapshotIncomplete(core.identifier)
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
    return snap, exec_prompts_of(snap, ex.heads, ex.cfg, rs.now)


def _readable_session(s: Session | None) -> bool:
    return s is not None and s is not NO_SESSION_ERROR and s.status in FINISHED_STATUSES


async def _fill_terminals(
    ex: _Exec, snap: IssueSnapshot, eprompts: list[ExecPrompt]
) -> tuple[IssueSnapshot, list[ExecPrompt]]:
    """The terminal activity (the end time, the kind; Pixi's reply is porta's exact final answer) of the sessions the
    decision reads, since the latest E1: every finished review (they feed the findings ledger), every finished implement and
    fix (the pull request and the preview come from the newest readable one), and the latest prompt of
    any kind. While the latest prompt's session is unfinished the decision is the wait: nothing is read.
    A session with more activities than can be read becomes the ``too_many`` stand-in (E15), so an
    issue never sticks."""
    t1 = latest_e1_at(snap, ex.labels, ex.xl, eprompts, ex.cfg)
    since = [p for p in eprompts if t1 is None or p.created_at > t1]
    if not since:
        return snap, eprompts
    if exec_session_state(since[-1].session) == "unfinished":
        return snap, eprompts  # the decision is the wait (C2_UNFINISHED): no reply is read, so none is fetched
    wanted: dict[str, ExecPrompt] = {since[-1].comment.id: since[-1]}
    for p in since:
        if p.session is not None and p.session.status == "complete":
            # Every finished review feeds the ledger. Every implement and fix is a candidate for the pull
            # request and the preview: the newest may be a "Needs human" reply, and then an older one counts.
            # At most the prompts of one run (MAX_ROUNDS + EXTRA_ROUNDS fixes and a few retries).
            wanted[p.comment.id] = p
    app = ex.rs.clients.app
    for p in since:
        if p.comment.id not in wanted or not _readable_session(p.session):
            continue
        assert p.session is not None
        try:
            terminal = await app.session_terminal(p.session.id, human_in_thread(p.comment, ex.cfg))
        except LinearError as exc:
            if "too many activities" not in exc.message:
                raise
            terminal = Session(p.session.id, TOO_MANY)
        # Pixi's exact answer from porta; when porta cannot give it the issue is read but not decided
        answer = await run_module.porta_final_answer(ex.rs, snap.identifier, snap.id, p.comment.id, terminal)
        if answer is None:
            ex.rs.porta_skipped.add(snap.id)
            break
        snap = with_session(snap, p.comment.id, answer)
    return snap, exec_prompts_of(snap, ex.heads, ex.cfg, ex.rs.now)


# --- GitHub --------------------------------------------------------------------------------------------


def _cause_key(status: int) -> str:
    """The key of ``GITHUB_CAUSES`` for an HTTP status (0 = no HTTP answer). A 404 here is one on the file list,
    the GitHub Actions runs or the login (the pull request's own 404 is handled in ``_fetch_view``)."""
    if status == 0:
        return "network"
    if status in (401, 403, 404, 408, 429):
        return {401: "auth", 403: "forbidden", 404: "not_found", 408: "timeout", 429: "rate_limit"}[status]
    if status == 410:
        return "gone"
    if status == 422:
        return "invalid"
    if 400 <= status < 500:
        return "refused"
    return "server"  # 5xx, and any unexpected answer (a 2xx or 3xx that is not the pull request)


def _problem(repo: str, number: int, read: str, exc: Exception) -> GhProblem:
    status = getattr(exc, "status", 0)
    message = getattr(exc, "message", None) or str(exc)
    permanent = 400 <= status < 500 and status not in RETRYABLE_CLIENT_ERRORS
    return GhProblem(repo, number, read, status, str(message)[:200], permanent, _cause_key(status))


def mentions_pixi(comments: Iterable[GhComment], login: str) -> tuple[GhComment, ...]:
    """DECISION (BER-980 E19 redesign, user 2026-10-20): the comments of a pull request that mention Pixi (D-54). The
    ``@login`` must stand on a word boundary (no letter, digit, ``_`` or ``-`` right after it, no word character
    right before it, so an e-mail address is no mention), the case does not matter, and Pixi's own comments never
    count (they would stop the step Pixi is working on)."""
    pattern = re.compile(r"(?<![\w@])@" + re.escape(login) + r"(?![\w-])", re.IGNORECASE)
    return tuple(c for c in comments if (c.author or "").lower() != login.lower() and pattern.search(c.body))


async def _fetch_view(ex: _Exec, need: NeedGitHub, prior: GhView | None) -> GhView:
    """The GitHub data a decision asked for, adding to what ``prior`` already holds for the same PR.

    DECISION (BER-980 E19 redesign, user 2026-10-20): an ``optional`` ask (the would-merge check of E18, D-50, and the
    mention read of D-54) never stops the step: when a read of it fails, the answer is a view with ``unreadable`` set
    (what was read before stays), the reason goes to the log, and the decision goes on (no E25)."""
    try:
        return await _read_view(ex, need, prior)
    except _OptionalUnread as unread:
        problem = unread.problem
        event = "mi_issue_forge_exec_mentions_unchecked" if need.mentions else "mi_issue_forge_exec_would_merge_unchecked"
        ex.rs.ctx.log(
            event, repo=need.repo, number=need.number, read=problem.read, status=problem.status, cause=problem.cause_key
        )
        return replace(unread.have, unreadable=True)


class _OptionalUnread(Exception):
    """An optional read failed: ``have`` is what was read before it (the view to mark ``unreadable``)."""

    def __init__(self, have: GhView, problem: GhProblem) -> None:
        super().__init__(problem.message)
        self.have = have
        self.problem = problem


async def _read_vouch(gh: Any, repo: str, number: int, pr: Any, reviewed: str, ex: _Exec) -> mg.Vouch:
    """BER-985 D-90: the reads that show what the pull request's head is made of after the program's own branch update, and the
    verdict of ``merge_gate.vouch_update``. All GETs, in this order, each only when the check before it passed: the commit's
    parents; whether the second parent is in the pull request's own base branch; what the head adds over the reviewed commit; what
    the base gained since the merge base of the reviewed commit and that parent; what the pull request changed itself. A failed
    read is a read failure (``GhTransient`` through ``_read_view``), never "cannot vouch"."""
    head = pr.head_sha
    parents = await gh.commit_parents(repo, head)
    on_base = added = gained = own = None
    try:
        if len(parents) == 2:
            on_base = await gh.on_branch(repo, parents[1], pr.base_ref)
            if on_base:
                added = await gh.compare(repo, reviewed, head)
                if mg.reviewed_in_head(added, reviewed):
                    gained = await gh.compare(repo, reviewed, parents[1])
                    own = await gh.compare(repo, parents[1], reviewed)
    except ValueError:  # a commit that is no sha cannot be compared: nothing can be vouched for
        added = gained = own = None
    vouch = mg.vouch_update(
        reviewed=reviewed, head=head, parents=parents, base_parent_on_base=on_base, added=added, gained=gained, own=own
    )
    ex.rs.ctx.log(
        "mi_issue_forge_exec_vouch",
        repo=repo, number=number, reviewed_sha=reviewed, head_sha=head, base_parent=vouch.base_parent, ok=vouch.ok,
        why=vouch.why, added=len(added.files) if added else None, gained=len(gained.files) if gained else None,
        own=len(own.files) if own else None,
    )
    return vouch


async def _read_view(ex: _Exec, need: NeedGitHub, prior: GhView | None) -> GhView:
    """The reads of ``_fetch_view``; a failure of an ``optional`` ask is raised as ``_OptionalUnread``."""
    gh = ex.rs.clients.github
    repo, number = need.repo, need.number
    have = prior if prior is not None and (prior.repo_name, prior.number) == (repo, number) else None
    if have is not None and have.unreadable and not need.optional:
        # DECISION (BER-980 E19 redesign, user 2026-10-20): a view that an optional read left unreadable (D-54, D-50) is
        # no answer to a decision that needs the pull request for real: read it again, so the real read fails as it
        # always did (E25) instead of the decision asking until MAX_GITHUB_ROUNDS.
        have = None
    if gh is None:
        problem = GhProblem(repo, number, "pull", 0, "no GitHub client", False, "no_client")
        if need.optional:
            raise _OptionalUnread(have or GhView(repo, number, None), problem)
        raise GhTransient("no GitHub client", problem)
    read = "pull"  # which read is running, for the comment of a failure
    try:
        if have is None:
            try:
                pr = await gh.pull(repo, number)
            except ValueError:  # a form GitHub cannot be asked about
                return GhView(repo, number, None)
            except GitHubNotFound as pull_missing:
                # A fine-grained token answers 404 for a repository it cannot see, so a 404 is "no such pull
                # request" (E4; E19 and E21 would start a new implementation) only when the repository itself
                # is readable.
                read = "repo"
                try:
                    info = await gh.repo(repo)
                except GitHubNotFound as exc:
                    raise GhTransient(
                        f"{repo}: the pull request and the repository both answer 404 (token scope?)",
                        GhProblem(repo, number, "pull", 404, pull_missing.message, True, "repo_not_visible"),
                    ) from exc
                return GhView(repo, number, None, info)
            read = "repo"
            try:
                info = await gh.repo(repo)
            except GitHubNotFound:
                info = None
            have = GhView(repo, number, pr, info)
        if need.gate and have.pr is not None and not have.gate_loaded:
            read = "pull_files"
            files = await gh.pull_files(repo, number)
            read = "workflow_runs"
            runs = await gh.workflow_runs(repo, have.pr.head_sha)
            have = replace(have, files=tuple(files), runs=tuple(runs), gate_loaded=True)
        if need.vouch_from is not None and have.pr is not None and not have.vouch_checked:
            read = "vouch"
            have = replace(have, vouch=await _read_vouch(gh, repo, number, have.pr, need.vouch_from, ex), vouch_checked=True)
        if need.behind and have.pr is not None and not have.behind_checked:
            read = "compare"
            if need.behind_required:
                # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest): a real merge or branch update decides on the lag, so
                # a failed read is a GitHub read failure (the E25 grace as for every read), never "unknown": an unknown lag
                # must not become a merge.
                behind = await gh.compare_behind(repo, have.pr.base_ref, have.pr.head_sha)
            else:
                # DECISION (BER-985, owner 2026-10-21, D-90): the shadow behind read never fails the step. A failure is "unknown"
                # (``behind_by`` None) and a line in the log; the view stays readable, so the decision does not read again.
                try:
                    behind = await gh.compare_behind(repo, have.pr.base_ref, have.pr.head_sha)
                except (TransportError, GitHubError, ValueError) as exc:
                    problem = _problem(repo, number, "compare", exc)
                    ex.rs.ctx.log(
                        "mi_issue_forge_exec_behind_unread", repo=repo, number=number, status=problem.status,
                        cause=problem.cause_key,
                    )
                    behind = None
            have = replace(have, behind_by=behind, behind_checked=True)
        if need.viewer and not have.viewer_checked:
            read = "user"
            have = replace(have, viewer_login=await gh.viewer_login(), viewer_checked=True)
        if need.mentions and have.pr is not None and not have.mentions_checked:
            read = "pr_conversation"
            talk = await gh.pr_conversation(repo, number)
            have = replace(have, mentions=mentions_pixi(talk, ex.cfg.pixi_github_login), mentions_checked=True)
        return have
    except GhTransient as exc:
        if need.optional:
            raise _OptionalUnread(have or GhView(repo, number, None), exc.problem) from exc
        raise
    except (TransportError, GitHubError) as exc:
        problem = _problem(repo, number, read, exc)
        if need.optional:
            raise _OptionalUnread(have or GhView(repo, number, None), problem) from exc
        raise GhTransient(f"{type(exc).__name__}: {str(exc)[:120]}", problem) from exc


async def _decide_with_github(ex: _Exec, decide: Callable[[GhView | None], ExecDecision]) -> ExecDecision:
    """Call a pure decision; whenever it asks for a pull request, fetch it and call again. DECISION (BER-980 D-54, C2): one view
    per pull request is kept for the decision, so the mention read of the followed pull request and the read of a pull request
    a reply names do not evict each other; the decision gets the last fetched view with the others in ``GhView.others``."""
    views: dict[tuple[str, int], GhView] = {}
    view: GhView | None = None
    for _ in range(MAX_GITHUB_ROUNDS):
        try:
            return decide(view)
        except NeedGitHub as need:
            ref = (need.repo, need.number)
            views[ref] = await _fetch_view(ex, need, views.get(ref))
            view = replace(views[ref], others=tuple(v for k, v in views.items() if k != ref))
    raise RuntimeError("the decision kept asking for GitHub")


# --- applying one decision ------------------------------------------------------------------------------


def _idle(d: ExecDecision) -> bool:
    return not (d.add or d.remove or d.prompt or d.comment or d.comment_text or d.merge or d.update or d.send_back)


def _log_issue(ex: _Exec, snap: IssueSnapshot, d: ExecDecision, applied: bool, note: str | None = None) -> None:
    ex.rs.ctx.log(
        "mi_issue_forge_exec_issue", issue=snap.identifier, row=d.row, reason=d.reason, applied=applied, note=note
    )
    ex.issues.append({"issue": snap.identifier, "row": d.row, "reason": d.reason, "applied": applied})


def _program_comments(snap: IssueSnapshot, cfg: Config) -> int:
    """How many top-level comments the program has written on the issue: the counter that keeps step
    names of one issue apart across rounds."""
    return sum(1 for c in snap.comments if c.parent_id is None and c.user_id in cfg.program_actor_ids)


def _comment_text(d: ExecDecision, lang: str, **extra: Any) -> str | None:
    if d.comment_text is not None:
        return d.comment_text
    if d.comment is None:
        return None
    code, params = d.comment
    return exec_program_text(code, lang, **{**params, **extra})


async def _move_forward(ex: _Exec, snap: IssueSnapshot, event: str, n: int) -> None:
    """BER-980 D-62: when ``event`` (``start``, ``review`` or ``merge``) happens, move the issue to the state of the team's default
    Git automation rule for that event, if that is forward of where the issue is now; otherwise leave it. The state is read again
    here, so a person's or Linear's own earlier move counts. When the team has no such rule, or the issue is in a started state no
    rule names, nothing moves and the log says what was found. A failure is logged and recorded; the next event tries again."""
    rs, ctx = ex.rs, ex.rs.ctx
    app = rs.clients.app
    try:
        core = await app.issue_core(snap.id)
        rules = await app.git_automation_rules(core.team_id)
        if rules is None:  # the list is cut off: the rules are unknown, so nothing moves (fail safe)
            ctx.log(
                "mi_issue_forge_exec_state_forward_none", issue=snap.identifier, status_event=event, why="rules_cut_off",
                state=core.state_id, found="",
            )
            return
        move = forward_status_move(rules, core.state_id, core.state_type, event)
        found = ",".join(f"{r.event}:{'branch' if r.has_target_branch else 'default'}:{r.state_id}" for r in rules)
        if move.state_id is None:
            if move.why in ("no_rule", "ambiguous_rule", "unnamed_started", "wrong_target_type"):
                ctx.log(
                    "mi_issue_forge_exec_state_forward_none", issue=snap.identifier, status_event=event, why=move.why,
                    state=core.state_id, found=found,
                )
            return
        await ctx.step(f"exec:state:{snap.identifier}:{event}:{n}", lambda: app.set_state(snap.id, move.state_id))
        ctx.log("mi_issue_forge_exec_state_forward", issue=snap.identifier, status_event=event, state=move.state_id, found=found)
    except Exception as exc:  # noqa: BLE001 - a failed status write must never break the run (D-62)
        detail = str(getattr(exc, "message", None) or exc)[:200]
        ctx.log("mi_issue_forge_exec_state_forward_failed", issue=snap.identifier, status_event=event, detail=detail)
        ex.errors.append({"issue": snap.identifier, "error": "state_forward_failed", "detail": detail})


async def apply_exec_decision(
    ex: _Exec, snap: IssueSnapshot, eprompts: list[ExecPrompt], d: ExecDecision, *, budgeted: bool = False
) -> tuple[bool, str | None]:
    """Write one decision. Returns (applied, note): applied is True when it was written (or would be, in
    a dry run); the note says why it was not. ``budgeted`` (the new starts) lets the comment budget stop
    it; an execution already in progress is never held back."""
    rs, cfg, ctx = ex.rs, ex.cfg, ex.rs.ctx
    app = rs.clients.app

    if _idle(d):
        _log_issue(ex, snap, d, False)
        return False, None
    if rs.halted:  # a write already came out under the wrong identity: nothing more this round
        _log_issue(ex, snap, d, False, "round_halted")
        return False, "round_halted"
    n_comments = int(d.prompt is not None) + int(d.comment is not None or d.comment_text is not None) + int(d.send_back)
    if budgeted and n_comments and rs.exec_comments_written + n_comments > cfg.max_comments_per_round:
        _log_issue(ex, snap, d, False, "comment_budget")
        return False, "comment_budget"

    # 1. Build everything that can fail before the first write.
    lang = cfg.language
    body: str | None = None
    send_back_text: str | None = None
    try:
        if d.prompt is not None:
            kind, pctx = d.prompt
            body = exec_prompt_body(ex.texts, kind, lang, pctx)
        if d.send_back:
            word = SENT_BACK_KIND_WORD[d.prompt[0]] if d.prompt is not None else "fix"
            send_back_text = exec_program_text("SENT_BACK", lang, extra=cfg.extra_rounds, kind=word)
        # E7 gets its commit sha from the merge answer; the template is checked now with a stand-in.
        comment_text = _comment_text(d, lang, **({"sha": "0000000"} if d.merge is not None else {}))
        if d.fallback is not None:  # the E8 that replaces a refused merge: its text must build as well
            fb = d.fallback
            if fb.comment is not None:
                exec_program_text(fb.comment[0], lang, **{**fb.comment[1], "failed": "merge call returned 0: x"})
        if d.refused is not None and d.refused.comment is not None:  # the stop for a refused branch update (D-90)
            exec_program_text(d.refused.comment[0], lang, **{**d.refused.comment[1], "answer": "HTTP 0: x"})
    except (ValueError, KeyError, IndexError) as exc:
        ex.errors.append({"issue": snap.identifier, "error": "exec_prompt_assembly", "detail": str(exc)[:200]})
        _log_issue(ex, snap, d, False, "exec_prompt_assembly")
        return False, "exec_prompt_assembly"
    app.ensure_credential()  # a missing credential must not leave a label without its prompt

    if cfg.dry_run:
        ctx.log("mi_issue_forge_would_write", issue=snap.identifier, **exec_decision_log_fields(d))
        if d.log_event is not None:
            ctx.log(d.log_event, **d.log)
        _log_issue(ex, snap, d, True, "dry_run")
        return True, "dry_run"

    # 1b. A third error, or a retry, that is only the 15-minute no-session stand-in: Linearbot may have
    # opened the real session since (the stage-1 rule).
    latest = eprompts[-1] if eprompts else None
    if d.reason in ("E14_RETRY", "E15_THIRD_ERROR") and latest is not None and latest.session is NO_SESSION_ERROR:
        fresh_comments, cut = await app.issue_comments(snap.id)
        if cut:
            raise ExecSnapshotIncomplete(snap.identifier)
        fresh = exec_prompts_of(replace(snap, comments=tuple(fresh_comments)), ex.heads, cfg)
        if any(p.comment.id == latest.comment.id and p.session is not None for p in fresh):
            ctx.log("mi_issue_forge_late_session_skip", issue=snap.identifier, row=d.row, stage=2)
            _log_issue(ex, snap, d, False, "late_session_skip")
            return False, "late_session_skip"

    # 2. Re-read: write only if the labels and the status did not change since the snapshot.
    if d.add or d.remove:
        fresh_core = await app.issue_core(snap.id)
        if fresh_core.label_ids != snap.label_ids or fresh_core.state_id != snap.state_id:
            ctx.log("mi_issue_forge_issue_changed_skip", issue=snap.identifier, row=d.row, stage=2)
            _log_issue(ex, snap, d, False, "issue_changed_skip")
            return False, "issue_changed_skip"

    n = _program_comments(snap, cfg)
    ident = snap.identifier
    merged_now = False  # BER-980 D-62: the program's own merge went through in this call

    # 3. E7: the merge call, before the labels (spec 6.4). The ONLY place in the program that calls
    # ``merge_pull``, and only with AUTO_MERGE on: in shadow mode this code is unreachable.
    if cfg.auto_merge and d.merge is not None:
        repo, number, head_sha = d.merge
        github = rs.clients.github
        # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest: "Repónként körönként legfeljebb egy merge mehet"): the program's
        # own merges go in order. After a merge in this repository the next pull request of it waits for the next round, which
        # reads its lag against the base as it is then (and updates the branch first when it is behind). The issues of a
        # round are handled one after the other, so remembering the repository for the round is enough.
        if repo in ex.merged_repos:
            ctx.log("mi_issue_forge_exec_merge_next_round", issue=snap.identifier, repo=repo, pr=number)
            _log_issue(ex, snap, d, False, "one_merge_per_repo")
            return False, "one_merge_per_repo"

        async def _put() -> dict[str, Any]:
            result = await github.merge_pull(repo, number, head_sha, cfg.merge_method)
            return {"status": result.status, "merged": result.merged, "sha": result.sha, "message": result.message}

        outcome = await ctx.step(f"exec:merge:{ident}:{head_sha}", _put)
        if outcome["merged"] is True:
            merged_now = True
            ex.merged_repos.add(repo)
            assert d.comment is not None
            code, params = d.comment
            d = replace(d, comment=(code, {**params, "sha": outcome["sha"] or head_sha}))
            comment_text = _comment_text(d, lang)
        else:  # GitHub refused (conditions held a moment ago): E8, with the message (spec 6.4)
            d = e8_after_failed_put(d, int(outcome["status"]), str(outcome["message"]))
            comment_text = _comment_text(d, lang)
    elif d.merge is not None:  # never from exec_logic: a merge decision in shadow mode would be a bug
        ctx.log("mi_issue_forge_error", error="merge_while_auto_merge_off", issue=ident)
        ex.errors.append({"issue": ident, "error": "merge_while_auto_merge_off"})
        _log_issue(ex, snap, d, False, "merge_while_auto_merge_off")
        return False, "merge_while_auto_merge_off"

    # 3b. E7: the branch update (BER-985 D-90), before the program's comment and instead of a merge. The ONLY place in the program
    # that calls ``update_branch``, and only with AUTO_MERGE on: in shadow mode this code is unreachable (the verdict
    # says what it would do).
    if cfg.auto_merge and d.update is not None:
        repo, number, head_sha = d.update
        github = rs.clients.github

        async def _put_update() -> dict[str, Any]:
            result = await github.update_branch(repo, number, head_sha)
            return {"status": result.status, "accepted": result.accepted, "message": result.message}

        outcome = await ctx.step(f"exec:update:{ident}:{head_sha}:{n}", _put_update)
        if outcome["accepted"] is not True:
            d = after_failed_update(d, int(outcome["status"]), str(outcome["message"]))
            if _idle(d):  # a refusal other than 403/404 writes nothing; the next round reads everything again
                ctx.log("mi_issue_forge_exec_branch_update_not_accepted", issue=ident, repo=repo, pr=number, status=outcome["status"])
                _log_issue(ex, snap, d, False, "update_not_accepted")
                return False, "update_not_accepted"
            if d.add or d.remove:  # the stop has labels, and the update decision had none: the re-read of step 2 now
                fresh_core = await app.issue_core(snap.id)
                if fresh_core.label_ids != snap.label_ids or fresh_core.state_id != snap.state_id:
                    ctx.log("mi_issue_forge_issue_changed_skip", issue=snap.identifier, row=d.row, stage=2)
                    _log_issue(ex, snap, d, False, "issue_changed_skip")
                    return False, "issue_changed_skip"
            comment_text = _comment_text(d, lang)
    elif d.update is not None:  # never from exec_logic: an update decision in shadow mode would be a bug
        ctx.log("mi_issue_forge_error", error="update_while_auto_merge_off", issue=ident)
        ex.errors.append({"issue": ident, "error": "update_while_auto_merge_off"})
        _log_issue(ex, snap, d, False, "update_while_auto_merge_off")
        return False, "update_while_auto_merge_off"

    # 4. Labels: one issueUpdate removes the old flow label and adds the new one (probe 9).
    if d.add or d.remove:
        add, remove = sorted(d.add), sorted(d.remove)
        try:
            await ctx.step(
                f"exec:labels:{ident}:{d.row}:{','.join(add)}:{','.join(remove)}:{n}",
                lambda: app.update_labels(snap.id, add, remove),
            )
        except LinearInputError as exc:
            ctx.log("mi_issue_forge_label_input_error", issue=ident, detail=exc.message[:200], stage=2)
            _log_issue(ex, snap, d, False, "label_input_error")
            return False, "label_input_error"

    # 5. The send-back comment sits between the label and the prompt.
    if send_back_text is not None:
        text = send_back_text
        await ctx.step(f"exec:comment:{ident}:SENT_BACK:{n}", lambda: _create_comment_json(app, snap.id, text))
        rs.exec_comments_written += 1

    # 6. Prompt, as the app, under the guard against an overlapping round.
    if d.prompt is not None and body is not None:
        fresh_comments, cut = await app.issue_comments(snap.id)
        if cut:
            raise ExecSnapshotIncomplete(snap.identifier)
        fresh = exec_prompts_of(replace(snap, comments=tuple(fresh_comments)), ex.heads, cfg)
        if {p.comment.id for p in fresh} - {p.comment.id for p in eprompts}:
            ctx.log("mi_issue_forge_newer_prompt_skip", issue=ident, row=d.row, stage=2)
            _log_issue(ex, snap, d, False, "newer_prompt_skip")
            return False, "newer_prompt_skip"
        kind, pctx = d.prompt
        prompt_body = body
        created = await ctx.step(
            f"exec:prompt:{ident}:{kind}:{pctx.round or 0}:{n}",
            lambda: _create_comment_json(app, snap.id, prompt_body, True),
        )
        rs.exec_comments_written += 1
        if created.get("user_id") not in cfg.program_actor_ids:
            # Written by someone other than the program's app (a wrong credential): the next round would
            # not see it as a prompt and would post it again, so every further write stops.
            ctx.log("mi_issue_forge_error", error="exec_prompt_author_mismatch", issue=ident)
            ex.errors.append({"issue": ident, "error": "exec_prompt_author_mismatch"})
            rs.halted = True
            _log_issue(ex, snap, d, True, "prompt_author_mismatch")
            return True, "prompt_author_mismatch"
        # BER-980 D-62: the implementation or the review has started, so the issue moves to the state of the start / review event.
        if kind in PROMPT_STATUS_EVENT:
            await _move_forward(ex, snap, PROMPT_STATUS_EVENT[kind], n)

    # 7. Program comment, after the labels (and the prompt).
    if comment_text is not None:
        text = comment_text
        code = d.comment[0] if d.comment is not None else d.row
        which = f"E8:{d.log.get('head_sha') or n}" if d.row == "E8" else f"{code}:{n}"
        await ctx.step(f"exec:comment:{ident}:{which}", lambda: _create_comment_json(app, snap.id, text))
        rs.exec_comments_written += 1

    # BER-980 D-62: the program's automatic merge (AUTO_MERGE on, the pull request really merged) moves the issue to the state of the merge event.
    if merged_now:
        await _move_forward(ex, snap, MERGE_STATUS_EVENT, n)

    if d.log_event is not None:
        ctx.log(d.log_event, **d.log)
    _log_issue(ex, snap, d, True)
    return True, None


# --- the pass ---------------------------------------------------------------------------------------------


async def _guard(ex: _Exec, identifier: str, work: Callable[[], Awaitable[Any]]) -> Any:
    """Run one issue's work; record any failure and carry on with the next issue."""
    try:
        return await work()
    except GhTransient as exc:  # no decision, a retry next round (not an error of the issue)
        # What reaches here is a read that decide_github_stop left alone: a transient error that has not
        # lasted GITHUB_TRANSIENT_MAX_ROUNDS yet, anything at pixi-awaiting-merge, or an answer that will not
        # change at a gate whose comment is already written. Logged every round.
        event = "mi_issue_forge_exec_github_unreadable" if exc.permanent else "mi_issue_forge_exec_github_transient"
        ex.rs.ctx.log(event, issue=identifier, detail=str(exc)[:200])
        ex.errors.append({"issue": identifier, "error": "gh_unreadable" if exc.permanent else "gh_transient"})
        return None
    except Exception as exc:  # noqa: BLE001 - one issue must not stop the round
        detail = str(exc)[:200]
        ex.rs.ctx.log("mi_issue_forge_exec_issue_error", issue=identifier, error=type(exc).__name__, detail=detail)
        ex.errors.append({"issue": identifier, "error": type(exc).__name__, "detail": detail})
        return None


async def _snapshot_in_progress(ex: _Exec, ref: IssueRef) -> tuple[IssueSnapshot, list[ExecPrompt]] | None:
    app = ex.rs.clients.app
    core = await app.issue_core(ref.id)
    if (
        (core.label_ids & ex.xl.selected) == {ex.xl.needs_human}
        and ex.xl.execute not in core.label_ids
        and core.state_type != "triage"
    ):
        # DECISION (BER-980 K1b / J4, user 2026-10-20): a lone pixi-needs-human outside Triage without
        # pixi-execute is stage 1's: it removes it (row 14) this round or already did, whoever put it on.
        # Stage 2 reads nothing for it: no comments, no history.
        return None
    snap, eprompts = await _raw_snapshot(ex, ref.id, core)
    if not exec_in_scope(snap, ex.labels, ex.xl, eprompts, ex.cfg):
        return None  # a stage-1 needs-human, or a final label: not stage 2's
    if snap.label_ids & ex.xl.working:  # a gate label decides from the labels and the PR alone
        snap, eprompts = await _fill_terminals(ex, snap, eprompts)
    return snap, eprompts


async def _decide_or_stop(
    ex: _Exec, snap: IssueSnapshot, eprompts: list[ExecPrompt], decide: Callable[[GhView | None], ExecDecision]
) -> ExecDecision:
    """``decide`` with GitHub, and E25 when a GitHub read fails (BER-980 J2 and V12): ``decide_github_stop``
    says whether the failure stops the step. A transient error that is due (the step has waited
    GITHUB_TRANSIENT_MAX_ROUNDS rounds) is tried once more in this round, so that a single blip in a long
    wait does not stop it; if the retry fails too, the stop decision is made. With no stop the GhTransient
    goes on to ``_guard``, which logs it and leaves the issue for the next round."""
    retried = False
    while True:
        try:
            return await _decide_with_github(ex, decide)
        except GhTransient as exc:
            problem = exc.problem
            if not problem.permanent and not retried and github_transient_due(
                snap, ex.labels, ex.xl, eprompts, ex.cfg, ex.rs.now
            ):
                retried = True
                continue
            stop = decide_github_stop(snap, ex.labels, ex.xl, eprompts, ex.cfg, ex.rs.now, problem, retried)
            if stop is None:
                raise
            ex.rs.ctx.log(
                "mi_issue_forge_exec_github_stop",
                issue=snap.identifier, reason=stop.reason, read=problem.read, status=problem.status, cause=problem.cause_key,
            )
            return stop


def _review_needs_method(ex: _Exec, d: ExecDecision, current: str | None) -> ExecDecision:
    """BER-985 D-70: a decision that would post a review prompt becomes a stop when the review method file the prompt
    names cannot be read (the error was logged once, at the start of the pass). ``current`` is the flow label the
    issue holds (None for a start)."""
    if ex.review_method is not None or d.prompt is None or d.prompt[0] != "pr_review":
        return d
    return without_review_method(d, ex.xl, current, REVIEW_METHOD[ex.cfg.language], ex.cfg.github_owner)


def _prompt_needs_reply_format(ex: _Exec, d: ExecDecision, current: str | None) -> ExecDecision:
    """A decision that would post a prompt becomes a stop when the reply format file that prompt names cannot be used
    (the problem was logged once, at the start of the pass). ``current`` is the flow label the issue holds (None for a
    start)."""
    if d.prompt is None or not ex.reply_format_problems or d.prompt[0] not in ex.reply_format_problems:
        return d
    kind = d.prompt[0]
    return without_reply_format(
        d, ex.xl, current, reply_format_rel(kind, ex.cfg.language), ex.cfg.github_owner, ex.reply_format_problems[kind]
    )


async def _handle_in_progress(ex: _Exec, snap: IssueSnapshot, eprompts: list[ExecPrompt]) -> int:
    """Decide and apply one issue in progress. Returns the change in running issues."""
    rs = ex.rs
    d = await _decide_or_stop(
        ex, snap, eprompts, lambda view: decide_exec_in_progress(snap, ex.labels, ex.xl, eprompts, ex.cfg, rs.now, view)
    )
    held = snap.label_ids & ex.xl.flow
    current = next(iter(held)) if len(held) == 1 else None
    d = _prompt_needs_reply_format(ex, _review_needs_method(ex, d, current), current)
    applied, _note = await apply_exec_decision(ex, snap, eprompts, d)
    return exec_slot_delta(snap, d, ex.xl) if applied else 0


async def _handle_start(ex: _Exec, cand: _Candidate) -> None:
    """Decide and apply one new start (E1, E2, E19, E21)."""
    rs = ex.rs
    snap, eprompts = cand.snap, cand.eprompts
    d = await _decide_or_stop(
        ex,
        snap,
        eprompts,
        lambda view: decide_exec_start(snap, ex.labels, ex.xl, eprompts, ex.cfg, rs.now, ex.running, view),
    )
    d = _prompt_needs_reply_format(ex, _review_needs_method(ex, d, None), None)
    # DECISION (BER-985 D-71, withdrawn in BER-980, owner 2026-10-21 about 22:40 Budapest, "A) Az egész D-71 ki + prompt"): the program does not
    # compare the code the description cites with the default branch, and the E1 prompt carries no list of changes.
    # The first live run found no changed file, 27 same-place lines and one false "not found". The implement prompt asks the
    # agent instead: its step 1 says to open every cited file on the default branch now and work from where the quotes are.
    applied, note = await apply_exec_decision(ex, snap, eprompts, d, budgeted=True)
    # A start occupies a slot, applied or not: a skipped one may still be a live session (stage-1 rule);
    # an unfinished prompt on an unlabelled issue occupies one as well.
    if d.prompt is not None and (applied or note in COUNTED_SKIPS):
        ex.running += 1
    elif d.reason.endswith("_UNFINISHED_PROMPT"):
        ex.running += 1


async def _candidates(ex: _Exec, teams: Mapping[str, TeamInfo]) -> list[_Candidate]:
    """The approved Todo issues with pixi-execute and no stage-2 flow label, snapshotted and classified,
    oldest pixi-execute first across all teams."""
    cfg, xl, labels = ex.cfg, ex.xl, ex.labels
    app = ex.rs.clients.app
    out: list[_Candidate] = []
    for key in cfg.teams:
        team = teams.get(key)
        if team is None or team.id != cfg.team_ids.get(key) or team.duplicate_id is None:
            continue  # stage 1 already reported it
        refs = exec_allowed(cfg, await app.list_execute(team.id, xl.execute))
        for ref in refs:
            if ref.label_ids & xl.flow or labels.skip in ref.label_ids:
                continue  # in progress (handled above), or set aside by a person

            async def classify(ref: IssueRef = ref) -> _Candidate | None:
                core = await app.issue_core(ref.id)
                read = await app.issue_history(ref.id)
                # The history alone settles a started issue that no person gave back (it can only be E19 or
                # E21), before the comments are read. (J1: a merged issue no longer carries pixi-execute, so
                # there is no E20 guard to check here.)
                if not read[1]:
                    entries = sorted(read[0], key=lambda e: e.at)
                    if core.state_type == "started" and not may_be_returning(entries, labels, xl, cfg):
                        return None
                snap, eprompts = await _raw_snapshot(ex, ref.id, core, history=read)
                kind = exec_start_kind(snap, labels, xl, eprompts, cfg)
                if kind is None:
                    return None
                if kind != "new":  # a returning issue decides from the previous steps' replies
                    snap, eprompts = await _fill_terminals(ex, snap, eprompts)
                    if snap.id in ex.rs.porta_skipped:  # porta gave no answer: the next round reads again
                        return None
                since = label_set_at(snap, xl.execute) or snap.created_at
                return _Candidate(ref, snap, eprompts, kind, since)

            cand = await _guard(ex, ref.identifier, classify)
            if cand is not None:
                out.append(cand)
    out.sort(key=lambda c: (c.since, c.ref.identifier))
    return out


async def run_execute_pass(rs: run_module._Round, teams: Mapping[str, TeamInfo], started: float) -> dict[str, Any]:
    """The second pass of the schedule round. Never raises."""
    ctx = rs.ctx
    try:
        return await _run_pass(rs, teams, started)
    except Exception as exc:  # noqa: BLE001 - stage 1 has run; nothing here may break the round
        ctx.log("mi_issue_forge_error", error=type(exc).__name__, detail=str(exc)[:200], stage=2)
        return {"error": type(exc).__name__, "detail": str(exc)[:200]}


async def _run_pass(rs: run_module._Round, teams: Mapping[str, TeamInfo], started: float) -> dict[str, Any]:
    ctx, cfg = rs.ctx, rs.cfg
    try:
        texts = load_exec_texts(cfg.data_dir)
    except PromptFilesError as exc:
        ctx.log("mi_issue_forge_error", error="exec_prompt_files_unreadable", detail=str(exc)[:200])
        return {"error": "exec_prompt_files_unreadable", "detail": str(exc)[:200]}
    try:
        xl = run_module.resolve_exec_labels(rs.label_infos, cfg, rs.labels)
    except RoundError as exc:
        ctx.log("mi_issue_forge_error", error="exec_label_mismatch", detail=exc.detail[:200])
        return {"error": "exec_label_mismatch", "detail": exc.detail[:200]}

    ex = _Exec(rs, xl, texts, exec_heads(texts))
    try:  # D-70: the review prompt names this file; only a decision that would post a review needs it
        ex.review_method = load_review_method(cfg.templates_dir, cfg.language)
    except TemplateFilesError as exc:
        ctx.log("mi_issue_forge_error", error="review_method_unreadable", detail=str(exc)[:200])
    for kind in EXEC_KINDS:  # every prompt names the reply format file of its step; only a decision that posts one needs it
        try:
            ex.reply_formats[kind] = load_reply_format(cfg.templates_dir, kind, cfg.language, EXEC_REPLY_KEYS[kind])
        except TemplateFilesError as exc:
            rel = reply_format_rel(kind, cfg.language)
            ex.reply_format_problems[kind] = str(exc).removeprefix(f"{rel}: ")[:200]
            ctx.log("mi_issue_forge_error", error="reply_format_unreadable", kind=kind, detail=str(exc)[:200])
    github = rs.clients.github
    if github is not None and hasattr(github, "log"):
        github.log = ctx.log  # mi_issue_forge_github_call lines
    ctx.log(
        "mi_issue_forge_execute_start",
        files=dict(texts.sha256),
        review_method=(
            {"path": ex.review_method.path, "sha256": ex.review_method.sha256} if ex.review_method is not None else None
        ),
        reply_formats={kind: {"path": f.path, "sha256": f.sha256} for kind, f in ex.reply_formats.items()},
        auto_merge=cfg.auto_merge,
        shadow=(not cfg.auto_merge) and cfg.auto_merge_shadow,
        dry_run=cfg.dry_run,
        only_issues=None if cfg.execute_only_issue_ids is None else len(cfg.execute_only_issue_ids),
    )
    app = rs.clients.app

    # 1. Executions in progress: they run every round, whatever the round's time and comment budgets say.
    for key in cfg.teams:
        team = teams.get(key)
        if team is None or team.id != cfg.team_ids.get(key) or team.duplicate_id is None:
            continue
        refs = exec_allowed(cfg, await app.list_in_progress(team.id, sorted(xl.selected)))
        items: list[tuple[IssueSnapshot, list[ExecPrompt]]] = []
        for ref in refs:
            got = await _guard(ex, ref.identifier, lambda ref=ref: _snapshot_in_progress(ex, ref))
            if got is not None:
                items.append(got)
        # The running count is global across the teams: every team's running issues are counted before
        # any new issue starts (stage-1 rule), and kept current as the decisions free their slots.
        ex.running += exec_running_count(items, xl)
        for snap, eprompts in items:
            if snap.id in rs.porta_skipped:  # porta gave no answer: counted above, decided on nothing
                continue
            delta = await _guard(
                ex, snap.identifier, lambda snap=snap, eprompts=eprompts: _handle_in_progress(ex, snap, eprompts)
            )
            ex.running += delta or 0

    # 2. New starts and returning issues, oldest pixi-execute first, limited by EXECUTION_CONCURRENCY (the
    # decision itself checks it; E2 and the manual-only outcomes occupy no slot), the round's time and the
    # comment budget.
    for cand in await _candidates(ex, teams):
        if rs.halted:
            ctx.log("mi_issue_forge_round_halted", errors=len(ex.errors), stage=2)
            break
        if run_module._monotonic() - started >= cfg.round_budget_seconds:
            ctx.log("mi_issue_forge_budget_exhausted", seconds=round(run_module._monotonic() - started, 1), stage=2)
            break
        if rs.exec_comments_written >= cfg.max_comments_per_round:
            ctx.log("mi_issue_forge_comment_budget_exhausted", comments=rs.exec_comments_written, stage=2)
            break
        await _guard(ex, cand.ref.identifier, lambda cand=cand: _handle_start(ex, cand))

    return {"running": ex.running, "issues": ex.issues, "errors": ex.errors}
