"""The base of the stage-2 (execution) modules of mi-issue-forge (BER-980): the types and the small readers every
other stage-2 module stands on. No I/O, no clock.

``exec_timeline`` (the flow timeline and the requests read back from it), ``exec_logic`` (the decisions of a step in
progress) and ``exec_resume`` (the starts: E1, E2, E19, E21) import from here; the import direction is
``exec_resume`` -> ``exec_logic`` -> ``exec_timeline`` -> ``exec_base``, and this module imports none of them. ``exec_logic``
re-exports these names, so ``exec_logic.ExecLabels`` stays valid.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from mi_issue_forge.config import Config
from mi_issue_forge.exec_prompts import (
    FixReply,
    ImplementReply,
    PromptMeta,
    ReviewReply,
    exec_prompt_kind,
    parse_exec_prompt,
    parse_fix_json,
    parse_fix_reply,
    parse_implement_json,
    parse_implement_reply,
    parse_review_json,
    parse_review_reply,
)
from mi_issue_forge.logic import (
    NO_SESSION_ERROR,
    Comment,
    HistoryEntry,
    IssueSnapshot,
    Prompt,
    Session,
    classify_actor,
    no_session_expired,
    session_state,
)
from mi_issue_forge.prompts import json_reply_prompt

# --- constants --------------------------------------------------------------------------------

TOO_MANY = "too_many"  # the Session.status stand-in for "more activities than can be read" (E15)
START_STATE_TYPES = frozenset({"unstarted", "started"})
# DECISION (BER-980 M3, user 2026-10-20): the comment code that marks "the fix rounds are used up, one
# send-back is left": E10 writes it, and so does the E19 whose next step would be a fix beyond the budget.
# A person removing that needs-human is a send-back (+EXTRA_ROUNDS), recognised by this code.
BUDGET_STOP_CODE = "E10_ROUNDS_SEND_BACK_LEFT"
# DECISION (BER-980 J2 / V12, user 2026-10-20): the comment codes of a GitHub stop (E25). A start candidate
# that carries one is not an E2 first start when a person takes the needs-human off.
GITHUB_STOP_CODES = frozenset({"E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE"})
GATE_STOP_CODE = "E25_GITHUB_UNREADABLE_GATE"

_PR_URL_CACHE: dict[str, re.Pattern[str]] = {}


# --- labels and read models -----------------------------------------------------------------------


@dataclass(frozen=True)
class ExecLabels:
    """Label ids of stage 2, resolved once per round. ``needs_human`` is the stage-1 label (shared)."""

    implementing: str
    code_review: str
    fixing: str
    awaiting_merge: str
    needs_human: str
    manual_only: str
    auto_merged: str
    execute: str
    post_review: str
    would_merge: str | None = None  # optional: without it the merge-jelzes comment still goes

    @property
    def working(self) -> frozenset[str]:
        return frozenset({self.implementing, self.code_review, self.fixing})

    @property
    def gates(self) -> frozenset[str]:
        return frozenset({self.awaiting_merge, self.needs_human})

    @property
    def finals(self) -> frozenset[str]:
        return frozenset({self.manual_only, self.auto_merged})

    @property
    def flow(self) -> frozenset[str]:
        return self.working | self.gates | self.finals

    @property
    def selected(self) -> frozenset[str]:
        """The labels an in-progress pass steps: the working and the gate labels (never the finals)."""
        return self.working | self.gates

    def kind_of(self, label_id: str) -> str:
        """The prompt kind of a working label."""
        if label_id == self.implementing:
            return "implement"
        if label_id == self.code_review:
            return "pr_review"
        if label_id == self.fixing:
            return "fix"
        raise ValueError("not a working label")


@dataclass(frozen=True)
class ExecPrompt:
    """A stage-2 prompt of the program: the comment, its kind, and the state read back from its body."""

    prompt: Prompt  # kind in EXEC_KINDS
    meta: PromptMeta

    @property
    def kind(self) -> str:
        return self.prompt.kind

    @property
    def created_at(self) -> datetime:
        return self.prompt.created_at

    @property
    def session(self) -> Session | None:
        return self.prompt.session

    @property
    def comment(self) -> Comment:
        return self.prompt.comment


# --- small helpers ----------------------------------------------------------------------------------


def actor_of(e: HistoryEntry, cfg: Config) -> str:
    return classify_actor(e.actor_id, e.bot_actor_id, cfg)


def parse_pr_url(url: str | None, cfg: Config) -> tuple[str, int] | None:
    """(repo, number) of ``https://github.com/<owner>/<repo>/pull/<n>``, or None for any other form."""
    if not url:
        return None
    pattern = _PR_URL_CACHE.get(cfg.github_owner)
    if pattern is None:
        pattern = re.compile(r"https://github\.com/" + re.escape(cfg.github_owner) + r"/([A-Za-z0-9._-]+)/pull/(\d+)")
        _PR_URL_CACHE[cfg.github_owner] = pattern
    m = pattern.fullmatch(url)
    return (m.group(1), int(m.group(2))) if m else None


def exec_session_state(s: Session | None) -> str:
    """"unfinished" | "question" | "error" | "stopped" | "ok" | "too_many"."""
    if s is not None and s.status == TOO_MANY:
        return TOO_MANY
    return session_state(s)


def exec_prompts_of(
    snap: IssueSnapshot,
    heads: Mapping[tuple[str, str], str],
    cfg: Config,
    now: datetime | None = None,
) -> list[ExecPrompt]:
    """The program's stage-2 prompts: top level, written by the program's app, recognised text.

    With ``now`` a prompt without a session ``cfg.no_session_error_after_seconds`` after it was
    written gets the ``NO_SESSION_ERROR`` session, so it reads as an error (stage-1 rule)."""
    out: list[ExecPrompt] = []
    for c in snap.comments:
        if c.parent_id is not None or c.user_id is None or c.user_id not in cfg.program_actor_ids:
            continue
        kind = exec_prompt_kind(c.body, heads)
        if kind is None:
            continue
        if now is not None and c.session is None and no_session_expired(c, now, cfg):
            c = replace(c, session=NO_SESSION_ERROR)
        try:
            meta = parse_exec_prompt(kind, c.body)
        except ValueError:  # recognised by its head, but the body cannot be read back: replies fail closed
            meta = PromptMeta(
                None, None, None, "en", None, frozenset(), frozenset(), False, json_reply=json_reply_prompt(c.body)
            )
        out.append(ExecPrompt(Prompt(c, kind), meta))
    out.sort(key=lambda p: p.created_at)
    return out


def reply_of(ep: ExecPrompt, cfg: Config) -> ImplementReply | ReviewReply | FixReply:
    """Pixi's reply to ``ep``, read with the values of the posted prompt (never recomputed).

    The reader is the one the posted prompt asked for. A prompt that asks for one ``json`` block
    (``meta.json_reply``) has its reply read by the JSON reader; a prompt posted before that change by the line reader, which the
    ``REPLY_IGNORE_CODE_FENCES`` setting still governs. Every place that reads a stage-2 reply goes through here."""
    body = ep.session.terminal_body if ep.session is not None else None
    if ep.meta.json_reply:
        if ep.kind == "implement":
            return parse_implement_json(body)
        if ep.kind == "pr_review":
            return parse_review_json(body, ep.meta.previous_ids, ep.meta.next_finding or 1)
        return parse_fix_json(body, ep.meta.finding_ids, ep.meta.has_request)
    fences = cfg.reply_ignore_code_fences
    if ep.kind == "implement":
        return parse_implement_reply(body, fences)
    if ep.kind == "pr_review":
        return parse_review_reply(body, fences, ep.meta.previous_ids, ep.meta.next_finding or 1)
    return parse_fix_reply(body, fences, ep.meta.finding_ids, ep.meta.has_request)
