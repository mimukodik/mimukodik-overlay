"""Fakes and builders for the mi-issue-forge tests.

The leading underscore keeps this module out of host discovery and out of pytest
collection. ``FakeLinear`` mirrors the method names of ``LinearClient`` over one
shared in-memory ``Store`` whose label ids, state ids and shapes come from the
real probe payloads in ``fixtures/``. ``Store`` models these
measured Linear behaviours:

- probe 9: adding a second label of the exclusive ``pixi-flow`` group is
  rejected (``INPUT_ERROR``); removing the old one and adding the new one in one
  update succeeds;
- probe 6: with ``coalesce=True`` consecutive history changes by one actor merge
  into one entry (``createdAt`` of the first change, ``updatedAt`` of the last,
  net added/removed label ids);
- probe 12: a duplicate relation moves the issue to the Duplicate state by
  itself (``relation_sets_state``), and the state alone is rejected without it.

The fake clock advances one second per write.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import mi_issue_forge.config as config_module
import mi_issue_forge.workflow as entry
import mi_issue_forge.run as run_module
from mi_issue_forge.config import Config, config_from_module
from mi_issue_forge.clients import CredentialMissing, ExecutionResult, InterruptResult, LinearInputError, prompt_thread_key
from mi_issue_forge.logic import (
    Comment,
    CreatedComment,
    DupTarget,
    HistoryEntry,
    IssueCore,
    IssueRef,
    IssueSnapshot,
    GitAutomationRule,
    LabelInfo,
    Labels,
    Session,
    TeamInfo,
)
from mi_issue_forge.prompts import (
    PLACEHOLDER,
    TYPE_FILES,
    level2_headings,
    load_templates,
    load_texts,
    prompt_body,
    prompt_heads,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TEMPLATES_FIXTURE = FIXTURES / "templates"  # byte copies of mi-issue-forge-prompts@9ea923e (common.md: d2455c4), see fixtures/README.md

PROGRAM_ID = "32f95a43-1384-48a8-979a-d3de092daa1c"
FORMER_KEY_OWNER_ID = "c04af407-c5ca-4338-9606-db67fbf0f1dc"  # the old personal-key owner: a plain human now
PIXI_ID = "f6b9b9e6-3c59-4f37-9874-f1605c06e58d"
OTHER_HUMAN_ID = "11111111-2222-4333-8444-555555555555"
BER_TEAM_ID = "c1e2ba2b-2dee-41a8-9229-b9f9680006a6"
MIM_TEAM_ID = "f2db7508-fd8d-47b6-8440-b225d5e3acfc"
TEAM_BUG_LABEL_ID = "99999999-0000-4000-8000-000000000001"  # the team's own Bug label (synthetic)
TEAM_FEATURE_LABEL_ID = "99999999-0000-4000-8000-000000000002"  # the team's own Feature label (synthetic)
TEAM_IMPROVEMENT_LABEL_ID = "99999999-0000-4000-8000-000000000003"  # the team's Improvement label
WORKSPACE_BUG_LABEL_ID = "99999999-0000-4000-8000-000000000011"  # a workspace label also named Bug
PORTA_BASE = "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"  # PORTA_API_BASE_URL (Q3)
BASE_TIME = datetime(2026, 10, 18, 10, 0, 0, tzinfo=timezone.utc)

RUN_LIMIT_BODY = (
    "⚠️ **Pixi stopped before finishing.**\n"
    "Send your message again; if it fails the same way, tell the platform team.\n\n"
    "`execution exceeded its 24 h run limit`"
)  # shape of synthetic_error_run_limit.json


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def at(seconds: float) -> datetime:
    return BASE_TIME + timedelta(seconds=seconds)


# --- config, texts, labels ---------------------------------------------------------


def make_cfg(**overrides: Any) -> Config:
    cfg = config_from_module(entry.__dict__)
    # The shipped probe settings (allowlist, DRY_RUN) and the shipped stage-2 rollout switches (EXECUTE_ENABLED,
    # EXECUTE_ONLY_ISSUE_IDS: on for the four trial issues, BER-980 D-24) are off here, so a test keeps its
    # meaning unless it sets one. The registry tests that read the shipped values use config_from_module(entry).
    defaults = {
        "execute_enabled": False, "execute_only_issue_ids": None,
        "teams": ("BER",),
        "team_ids": {"BER": BER_TEAM_ID},
        "enabled": True, "only_issue_ids": None, "dry_run": False,
        "guides_repos": (),  # D-96: the shipped list is on in the registry tests only; here the prompts are what they were
        "templates_dir": TEMPLATES_FIXTURE,
    }
    return dataclasses.replace(cfg, **{**defaults, **overrides})


@lru_cache(maxsize=1)
def texts():
    return load_texts(make_cfg().data_dir)


@lru_cache(maxsize=1)
def heads():
    return prompt_heads(texts())


@lru_cache(maxsize=None)
def templates(lang: str = "en"):
    return load_templates(TEMPLATES_FIXTURE, lang)


def _all_sections(lang: str) -> str:
    """A description that passes the heading check for every type: common.md's headings before
    the placeholder, the three type files' headings, then the rest of common.md's."""
    common = (TEMPLATES_FIXTURE / lang / "common.md").read_text(encoding="utf-8")
    head, _, tail = common.partition(PLACEHOLDER[lang])
    parts = [head, *[(TEMPLATES_FIXTURE / lang / name).read_text(encoding="utf-8") for name in TYPE_FILES.values()], tail]
    return "\n\n".join(h for part in parts for h in level2_headings(part)) + "\n"


ALL_SECTIONS = {lang: _all_sections(lang) for lang in ("en", "hu")}
BOTH_LANGUAGES = ALL_SECTIONS["en"] + "\n" + ALL_SECTIONS["hu"]  # passes the check in either language


def _label_infos() -> list[LabelInfo]:
    out = []
    for n in load_fixture("baseline_labels.json")["data"]["issueLabels"]["nodes"]:
        out.append(
            LabelInfo(
                id=n["id"],
                name=n["name"],
                is_group=n["isGroup"],
                team_id=(n.get("team") or {}).get("id"),
                parent_name=(n.get("parent") or {}).get("name"),
            )
        )
    return out


LABEL_INFOS = _label_infos()
LABEL_ID = {i.name: i.id for i in LABEL_INFOS}


def _exec_label_infos() -> list[LabelInfo]:
    """The nine stage-2 workspace labels (BER-980), from the synthetic Labels answer. They are part of
    the fake workspace only when a store sets ``exec_labels_present``: stage-1 tests never see them."""
    out = []
    for n in load_fixture("s2_synthetic_labels.json")["data"]["issueLabels"]["nodes"]:
        out.append(LabelInfo(n["id"], n["name"], n["isGroup"], (n.get("team") or {}).get("id"), (n.get("parent") or {}).get("name")))
    return out


EXEC_LABEL_INFOS = _exec_label_infos()
XLABEL_ID = {i.name: i.id for i in EXEC_LABEL_INFOS}
EXEC_FLOW_IDS = frozenset(i.id for i in EXEC_LABEL_INFOS if i.parent_name == "pixi-flow")


def labels() -> Labels:
    return Labels(
        elaborating=LABEL_ID["pixi-elaborating"],
        plan_review=LABEL_ID["pixi-plan-review"],
        needs_human=LABEL_ID["pixi-needs-human"],
        awaiting=LABEL_ID["pixi-awaiting-approval"],
        skip=LABEL_ID["pixi-skip"],
        types={
            "Bug": LABEL_ID["pixi-bug"],
            "Feature": LABEL_ID["pixi-feature"],
            "Improvement": LABEL_ID["pixi-improvement"],
            "Research": LABEL_ID["pixi-research"],
        },
    )


LABELS = labels()
# Names of the labels an issue can carry, as ``issue { labels { nodes { id name } } }`` returns them.
LABEL_NAME_BY_ID = {i.id: i.name for i in LABEL_INFOS} | {
    TEAM_BUG_LABEL_ID: "Bug",
    TEAM_FEATURE_LABEL_ID: "Feature",
    TEAM_IMPROVEMENT_LABEL_ID: "Improvement",
    WORKSPACE_BUG_LABEL_ID: "Bug",
}
STATES = load_fixture("baseline_team.json")["data"]["team"]["states"]["nodes"]
STATE_ID_BY_TYPE = {s["type"]: s["id"] for s in reversed(STATES)}
STATE_TYPE_BY_ID = {s["id"]: s["type"] for s in STATES}
STATE_NAME_BY_ID = {s["id"]: (s["name"], s["type"]) for s in STATES}
STATE_ID_BY_NAME = {s["name"]: s["id"] for s in STATES}
IN_PROGRESS_ID, IN_REVIEW_ID, DONE_ID = (STATE_ID_BY_NAME[n] for n in ("In Progress", "In Review", "Done"))  # BER-980 D-62
TEAM = TeamInfo(
    BER_TEAM_ID, "BER", STATE_ID_BY_TYPE["triage"], STATE_ID_BY_TYPE["duplicate"], STATE_NAME_BY_ID
)
# The second team (a test asks for it with ``Store(team_keys=("BER", "MIM"))``): its own state ids,
# one per BER state (synthetic), so a mix-up of the two teams' states shows.
MIM_STATE_ID_BY_TYPE = {t: f"f2db7508-0000-4000-8000-{n:012d}" for n, t in enumerate(STATE_ID_BY_TYPE, 1)}
STATE_TYPE_BY_ID |= {i: t for t, i in MIM_STATE_ID_BY_TYPE.items()}
MIM_TEAM = TeamInfo(
    MIM_TEAM_ID,
    "MIM",
    MIM_STATE_ID_BY_TYPE["triage"],
    MIM_STATE_ID_BY_TYPE["duplicate"],
    {i: STATE_NAME_BY_ID[STATE_ID_BY_TYPE[t]] for t, i in MIM_STATE_ID_BY_TYPE.items()},
)
TEAMS_BY_KEY = {"BER": TEAM, "MIM": MIM_TEAM}
# BER-980 D-62: the Git automation rules the fake gives the teams (Team.gitAutomationStates). The baseline team: the default rules name
# In Progress (start), In Review (review) and Done (merge); a rule bound to a target branch names other states and must be ignored;
# draft and mergeable rules exist too. The second team has one state per type, so its start and review rules name the same state.
def _rule(event: str, state_id: str, branch: bool = False) -> GitAutomationRule:
    return GitAutomationRule(event, state_id, STATE_TYPE_BY_ID[state_id], branch)


DEFAULT_GIT_RULES = {
    BER_TEAM_ID: [
        _rule("draft", STATE_ID_BY_NAME["Ongoing"]), _rule("start", STATE_ID_BY_NAME["Ongoing"], branch=True),
        _rule("start", IN_PROGRESS_ID), _rule("review", IN_REVIEW_ID), _rule("mergeable", IN_REVIEW_ID),
        _rule("merge", STATE_ID_BY_NAME["Wait / Blocked"], branch=True), _rule("merge", DONE_ID),
    ],
    MIM_TEAM_ID: [
        _rule("start", MIM_STATE_ID_BY_TYPE["started"]), _rule("review", MIM_STATE_ID_BY_TYPE["started"]),
        _rule("merge", MIM_STATE_ID_BY_TYPE["completed"]),
    ],
}
STATE_ID_BY_TEAM = {BER_TEAM_ID: STATE_ID_BY_TYPE, MIM_TEAM_ID: MIM_STATE_ID_BY_TYPE}
TEAM_ID_BY_KEY = {"BER": BER_TEAM_ID, "MIM": MIM_TEAM_ID}


# --- model builders (for the pure logic tests) -------------------------------------------


def session(
    status: str = "complete",
    kind: str | None = None,
    body: str | None = None,
    sid: str = "s1",
) -> Session:
    if kind is None and status == "complete" and body is not None:
        kind = "response"
    if kind is None and status == "error" and body is not None:
        kind = "error"
    return Session(sid, status, kind, body)


def comment(
    cid: str = "c1",
    created_at: datetime | None = None,
    user_id: str | None = OTHER_HUMAN_ID,
    body: str = "hello",
    parent_id: str | None = None,
    sess: Session | None = None,
) -> Comment:
    return Comment(cid, created_at or at(0), parent_id, user_id, body, sess)


def prompt_comment(
    cid: str,
    kind: str,
    when: float,
    sess: Session | None,
    type_: str | None = None,
    user_id: str | None = PROGRAM_ID,
    lang: str = "en",
    fix: str | None = None,
) -> Comment:
    body = prompt_body(texts(), kind, lang, type_ if kind == "review" else None, fix, owner=make_cfg().github_owner)
    return Comment(cid, at(when), None, user_id, body, sess)


def hist(
    when: float,
    actor: str | None = OTHER_HUMAN_ID,
    add: Iterable[str] = (),
    remove: Iterable[str] = (),
    to_state: str | None = None,
    created: float | None = None,
    bot: str | None = None,
    hid: str | None = None,
    from_state: str | None = None,
) -> HistoryEntry:
    return HistoryEntry(
        id=hid or f"h-{when}-{actor}",
        at=at(when),
        created_at=at(created if created is not None else when),
        actor_id=actor,
        bot_actor_id=bot,
        added=frozenset(add),
        removed=frozenset(remove),
        to_state_type=to_state,
        from_state_type=from_state,
    )


def snap(
    labels_: Iterable[str] = (),
    state: str = "triage",
    history: Iterable[HistoryEntry] = (),
    comments: Iterable[Comment] = (),
    created_at: datetime | None = None,
    creator: str | None = OTHER_HUMAN_ID,
    delegate: str | None = None,
    identifier: str = "BER-1",
    description: str = BOTH_LANGUAGES,
) -> IssueSnapshot:
    return IssueSnapshot(
        id=f"id-{identifier}",
        identifier=identifier,
        team_id=BER_TEAM_ID,
        created_at=created_at or at(-3600),
        state_id=STATE_ID_BY_TYPE[state],
        state_type=state,
        label_ids=frozenset(labels_),
        creator_id=creator,
        creator_bot_actor_id=None,
        delegate_id=delegate,
        history=tuple(sorted(history, key=lambda e: e.at)),
        comments=tuple(sorted(comments, key=lambda c: c.created_at)),
        label_names={i: LABEL_NAME_BY_ID[i] for i in labels_ if i in LABEL_NAME_BY_ID},
        description=description,
    )


# --- in-memory Linear ---------------------------------------------------------------------


@dataclass
class _Entry:
    id: str
    actor: str | None
    bot: str | None
    created: datetime
    updated: datetime
    base_labels: frozenset[str]
    final_labels: frozenset[str]
    from_state: str | None
    to_state: str | None


@dataclass
class _CommentRec:
    id: str
    created_at: datetime
    user_id: str | None
    body: str
    session: Session | None = None
    parent_id: str | None = None
    terminal: Session | None = None  # what session_terminal returns, apart from the raw listing status
    user_name: str | None = None  # the author's name, as ``user { name }`` returns it


@dataclass
class IssueRec:
    id: str
    identifier: str
    team_id: str
    created_at: datetime
    state_id: str
    state_type: str
    label_ids: set[str]
    creator_id: str | None
    delegate_id: str | None
    entries: list[_Entry] = field(default_factory=list)
    comments: list[_CommentRec] = field(default_factory=list)
    duplicate_of: list[str] = field(default_factory=list)
    description: str = BOTH_LANGUAGES


DEFAULT_SESSION = object()


class Store:
    def __init__(self, coalesce: bool = False, team_keys: tuple[str, ...] = ("BER",)) -> None:
        self.coalesce = coalesce
        self.team_keys = team_keys  # the teams Linear knows; install() configures the workflow with them
        self.relation_sets_state = True
        self.credential_present = True
        self.comment_author: str | None = PROGRAM_ID  # who a new comment is attributed to
        self.viewer: str = PROGRAM_ID  # who ``viewer { id }`` says the credential acts as
        self.git_rules: dict[str, list[GitAutomationRule]] = {k: list(v) for k, v in DEFAULT_GIT_RULES.items()}  # BER-980 D-62
        self.exec_labels_present = False  # BER-980: the stage-2 workspace labels exist (setup step S1)
        self.hidden_labels: set[str] = set()  # label names the Labels answer leaves out (a missing label)
        self.auto_session_status: str | None = "active"
        self.next_session: Any = DEFAULT_SESSION
        self.issues: dict[str, IssueRec] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.reads: list[str] = []
        self.read_args: list[tuple[str, dict[str, Any]]] = []
        self.hooks: dict[str, Callable[["Store", dict[str, Any]], None]] = {}
        self._clock = 0
        self._counter = 0

    # clock and ids
    def now(self) -> datetime:
        self._clock += 1
        return at(self._clock)

    def advance(self, seconds: int) -> None:
        self._clock += seconds

    def _new_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{self._counter:04d}"

    # seeding
    def add_issue(
        self,
        identifier: str,
        state: str = "triage",
        labels_: Iterable[str] = (),
        age_seconds: int = 3600,
        creator: str | None = OTHER_HUMAN_ID,
        delegate: str | None = None,
        team: str = "BER",
    ) -> IssueRec:
        team_id = TEAM_ID_BY_KEY[team]
        rec = IssueRec(
            id=f"issue-{identifier}",
            identifier=identifier,
            team_id=team_id,
            created_at=at(-age_seconds),
            state_id=STATE_ID_BY_TEAM[team_id][state],
            state_type=state,
            label_ids=set(labels_),
            creator_id=creator,
            delegate_id=delegate,
        )
        self.issues[rec.id] = rec
        return rec

    def add_comment(
        self,
        issue: IssueRec,
        user_id: str | None,
        body: str,
        sess: Session | None = None,
        name: str | None = None,
    ) -> _CommentRec:
        rec = _CommentRec(self._new_id("comment"), self.now(), user_id, body, sess, user_name=name)
        issue.comments.append(rec)
        return rec

    def add_prompt(
        self,
        issue: IssueRec,
        kind: str,
        type_: str | None = None,
        status: str | None = "active",
        terminal_kind: str | None = None,
        terminal_body: str | None = None,
        user_id: str | None = PROGRAM_ID,
        lang: str = "en",
        fix: str | None = None,
        terminal: tuple[str, str | None, str | None] | None = None,
    ) -> _CommentRec:
        """``terminal`` is (status, kind, body) of the program's answer when it differs from the
        raw ``status`` in the comment listing (a human wrote into the thread)."""
        body = prompt_body(texts(), kind, lang, type_ if kind == "review" else None, fix, owner=make_cfg().github_owner)
        rec = self.add_comment(issue, user_id, body)
        if status is not None:
            rec.session = Session(f"session-{rec.id}", status, terminal_kind, terminal_body)
            if terminal is not None:
                rec.terminal = Session(rec.session.id, *terminal)
        return rec

    def comment(self, comment_id: str) -> _CommentRec:
        for issue in self.issues.values():
            for c in issue.comments:
                if c.id == comment_id:
                    return c
        raise KeyError(comment_id)

    def finish_session(
        self, comment_id: str, status: str, kind: str | None = None, body: str | None = None,
        ended: datetime | None = None,
    ) -> None:
        rec = self.comment(comment_id)
        assert rec.session is not None
        rec.session = Session(rec.session.id, status, kind, body, ended)
        self.advance(1)

    # history
    def _record(
        self,
        issue: IssueRec,
        actor: str | None,
        before: frozenset[str],
        after: frozenset[str],
        from_state: str | None = None,
        to_state: str | None = None,
        bot: str | None = None,
    ) -> None:
        now = self.now()
        if self.coalesce and issue.entries:
            last = issue.entries[-1]
            if last.actor == actor and last.bot == bot:
                last.final_labels = after
                last.updated = now
                if to_state is not None:
                    last.to_state = to_state
                    last.from_state = last.from_state or from_state
                return
        issue.entries.append(
            _Entry(self._new_id("hist"), actor, bot, now, now, before, after, from_state, to_state)
        )

    def human_change(
        self,
        issue: IssueRec,
        add: Iterable[str] = (),
        remove: Iterable[str] = (),
        to_state: str | None = None,
        actor: str | None = OTHER_HUMAN_ID,
        bot: str | None = None,
    ) -> None:
        before = frozenset(issue.label_ids)
        issue.label_ids = (issue.label_ids - set(remove)) | set(add)
        from_state = issue.state_type
        if to_state is not None:
            issue.state_type = to_state
            issue.state_id = STATE_ID_BY_TEAM[issue.team_id][to_state]
        self._record(issue, actor, before, frozenset(issue.label_ids), from_state, to_state, bot)

    def pixi_change(self, issue: IssueRec, actor: str = PIXI_ID, **kwargs: Any) -> None:
        self.human_change(issue, actor=actor, **kwargs)

    def mutations(self) -> list[str]:
        return [op for op, _ in self.calls]

    def _hook(self, op: str, args: dict[str, Any]) -> None:
        hook = self.hooks.get(op)
        if hook is not None:
            hook(self, args)


_LATEST_STORE: list[Any] = []


class FakeLinear:
    """Same method names as ``LinearClient``, over a shared ``Store``."""

    def __init__(self, store: Store) -> None:
        self.store = store
        _LATEST_STORE[:] = [store]  # the fake porta of a test that builds its own Clients reads the same store

    def ensure_credential(self) -> None:
        if not self.store.credential_present:
            raise CredentialMissing("MI_ISSUE_FORGE_LINEAR_APP_TOKEN")

    def _read(self, op: str, **args: Any) -> None:
        self.store.reads.append(op)
        self.store.read_args.append((op, args))
        self.store._hook(op, args)

    def _issue(self, issue_id: str) -> IssueRec:
        return self.store.issues[issue_id]

    # reads
    async def teams(self, keys: list[str]) -> list[TeamInfo]:
        self._read("Teams")
        return [TEAMS_BY_KEY[k] for k in keys if k in self.store.team_keys]

    async def git_automation_rules(self, team_id: str) -> list[GitAutomationRule]:
        self._read("GitAutomationStates", team_id=team_id)
        return list(self.store.git_rules[team_id])

    async def viewer_id(self) -> str:
        self._read("Viewer")
        return self.store.viewer

    async def labels(self, names: list[str]) -> list[LabelInfo]:
        self._read("Labels", names=sorted(names))
        infos = LABEL_INFOS + (EXEC_LABEL_INFOS if self.store.exec_labels_present else [])
        return [i for i in infos if i.name in names and i.name not in self.store.hidden_labels]

    async def list_new(self, team_id: str) -> list[IssueRef]:
        self._read("ListNew", team_id=team_id)
        rows = [i for i in self.store.issues.values() if i.team_id == team_id and i.state_type == "triage"]
        rows.sort(key=lambda i: i.created_at)
        return [IssueRef(i.id, i.identifier, i.created_at, frozenset(i.label_ids)) for i in rows]

    async def list_in_progress(self, team_id: str, flow_ids: list[str]) -> list[IssueRef]:
        self._read("ListInProgress", team_id=team_id)
        rows = [
            i
            for i in self.store.issues.values()
            if i.team_id == team_id and i.label_ids & set(flow_ids)
        ]
        return [IssueRef(i.id, i.identifier) for i in rows]

    async def list_execute(self, team_id: str, execute_id: str) -> list[IssueRef]:
        """BER-980: the issues with the execute label in an unstarted or started state, oldest first."""
        self._read("ListExecute", team_id=team_id)
        rows = [
            i
            for i in self.store.issues.values()
            if i.team_id == team_id and execute_id in i.label_ids and i.state_type in ("unstarted", "started")
        ]
        rows.sort(key=lambda i: i.created_at)
        return [IssueRef(i.id, i.identifier, i.created_at, frozenset(i.label_ids), i.state_type) for i in rows]

    async def issue_core(self, issue_id: str) -> IssueCore:
        self._read("IssueCore", id=issue_id)
        i = self._issue(issue_id)
        return IssueCore(
            i.id, i.identifier, i.team_id, i.created_at, i.state_id, i.state_type,
            frozenset(i.label_ids), i.creator_id, None, i.delegate_id,
            {x: LABEL_NAME_BY_ID[x] for x in i.label_ids if x in LABEL_NAME_BY_ID},
            description=i.description,
        )

    async def issue_history(self, issue_id: str) -> tuple[list[HistoryEntry], bool]:
        self._read("IssueHistory", id=issue_id)
        out = []
        for e in self._issue(issue_id).entries:
            out.append(
                HistoryEntry(
                    id=e.id,
                    at=e.updated,
                    created_at=e.created,
                    actor_id=e.actor,
                    bot_actor_id=e.bot,
                    added=e.final_labels - e.base_labels,
                    removed=e.base_labels - e.final_labels,
                    to_state_type=e.to_state,
                    from_state_type=e.from_state,
                )
            )
        out.sort(key=lambda h: h.at, reverse=True)  # Linear returns newest first
        return out, False

    async def issue_comments(self, issue_id: str) -> tuple[list[Comment], bool]:
        self._read("IssueComments", id=issue_id)
        out = []
        replies: dict[str, set[str | None]] = {}
        for c in self._issue(issue_id).comments:
            if c.parent_id is not None:
                replies.setdefault(c.parent_id, set()).add(c.user_id)
        for c in self._issue(issue_id).comments:
            if c.parent_id is not None:
                continue
            sess = Session(c.session.id, c.session.status) if c.session else None
            out.append(
                Comment(
                    c.id, c.created_at, None, c.user_id, c.body, sess, user_name=c.user_name,
                    reply_user_ids=frozenset(replies.get(c.id, ())),
                )
            )
        return out, False

    async def session_terminal(self, session_id: str, human_in_thread: bool = True) -> Session:
        self._read("SessionTerminal", id=session_id, human_in_thread=human_in_thread)
        for issue in self.store.issues.values():
            for c in issue.comments:
                if c.session is not None and c.session.id == session_id:
                    return c.terminal or c.session
        raise KeyError(session_id)

    async def issue_by_identifier(self, identifier: str) -> DupTarget | None:
        self._read("IssueByIdentifier", id=identifier)
        for i in self.store.issues.values():
            if i.identifier == identifier:
                return DupTarget(i.id, i.identifier, i.created_at, i.state_type)
        return None

    # writes
    def _write(self, op: str, **args: Any) -> None:
        self.store._hook(op, args)
        self.store.calls.append((op, args))

    async def update_labels(self, issue_id: str, add: list[str], remove: list[str]) -> list[str]:
        issue = self._issue(issue_id)
        self._write("UpdateLabels", id=issue_id, add=list(add), remove=list(remove))
        result = (issue.label_ids - set(remove)) | set(add)
        if len(result & (LABELS.flow | EXEC_FLOW_IDS)) > 1:
            raise LinearInputError("labelIds not exclusive child labels")
        before = frozenset(issue.label_ids)
        issue.label_ids = result
        self.store._record(issue, PROGRAM_ID, before, frozenset(result))
        return sorted(result)

    async def set_state(self, issue_id: str, state_id: str) -> None:
        issue = self._issue(issue_id)
        self._write("SetState", id=issue_id, state_id=state_id)
        new_type = STATE_TYPE_BY_ID[state_id]
        if new_type == "duplicate" and not issue.duplicate_of:
            raise LinearInputError(
                "Issues can only be moved to a duplicate state when a duplicate issue relation exists."
            )
        self._move(issue, state_id)

    def _move(self, issue: IssueRec, state_id: str) -> None:
        before = frozenset(issue.label_ids)
        from_state = issue.state_type
        issue.state_id = state_id
        issue.state_type = STATE_TYPE_BY_ID[state_id]
        self.store._record(issue, PROGRAM_ID, before, before, from_state, issue.state_type)

    async def create_relation(self, issue_id: str, related_issue_id: str) -> None:
        issue = self._issue(issue_id)
        self._write("CreateRelation", id=issue_id, related=related_issue_id)
        issue.duplicate_of.append(related_issue_id)
        if self.store.relation_sets_state:
            self._move(issue, STATE_ID_BY_TEAM[issue.team_id]["duplicate"])

    async def create_comment(self, issue_id: str, body: str, prompt: bool = False) -> CreatedComment:
        op = "CreatePromptComment" if prompt else "CreateComment"
        self.ensure_credential()
        issue = self._issue(issue_id)
        self._write(op, id=issue_id, body=body)
        author = self.store.comment_author
        rec = self.store.add_comment(issue, author, body)
        if prompt:
            # Linearbot opens Pixi's agent session on the app's prompt comment.
            if self.store.next_session is not DEFAULT_SESSION:
                rec.session = self.store.next_session
                self.store.next_session = DEFAULT_SESSION
            elif author == PROGRAM_ID and self.store.auto_session_status is not None:
                rec.session = Session(f"session-{rec.id}", self.store.auto_session_status)
        return CreatedComment(rec.id, rec.created_at, rec.user_id)


class FakePorta:
    """Porta's interrupt route and its execution-result route.

    ``execution_result`` answers by default the way a healthy porta would for the fake Linear store: 200, ``completed``
    and the body of the session's Linear terminal activity as the exact text (so the tests written before the porta read read what
    they always read). ``results`` scripts one agent session (an ``ExecutionResult`` or an exception to raise),
    ``default_result`` every session without a script. ``result_calls`` records (thread key, agent session id)."""

    def __init__(self, status: int = 200, interrupted: bool = True) -> None:
        self.status = status
        self.interrupted = interrupted
        self.calls: list[tuple[str, str]] = []
        self.store: Store | None = None
        self.result_calls: list[tuple[str, str]] = []
        self.results: dict[str, ExecutionResult | Exception] = {}
        self.default_result: ExecutionResult | Exception | None = None

    async def interrupt(self, thread_key: str, agent_session_id: str) -> InterruptResult:
        self.calls.append((thread_key, agent_session_id))
        ok = self.status == 200
        return InterruptResult(self.status, ok and self.interrupted, "exe_1" if ok else None)

    async def execution_result(self, thread_key: str, agent_session_id: str) -> ExecutionResult:
        self.result_calls.append((thread_key, agent_session_id))
        scripted = self.results.get(agent_session_id, self.default_result)
        if isinstance(scripted, Exception):
            raise scripted
        if scripted is not None:
            return scripted
        store = self.store or (_LATEST_STORE[0] if _LATEST_STORE else None)
        assert store is not None, "build the fake Linear (make_clients) before the porta read"
        for issue in store.issues.values():
            for c in issue.comments:
                if c.session is not None and c.session.id == agent_session_id:
                    # the thread key is the program's prompt comment, the way linearbot keys the session
                    assert thread_key == prompt_thread_key(issue.id, c.id), thread_key
                    terminal = c.terminal or c.session
                    return ExecutionResult(200, "completed", terminal.terminal_body, "exe_1")
        return ExecutionResult(404, None, None, None)


def make_clients(store: Store, porta: FakePorta | None = None, github: Any = None) -> run_module.Clients:
    porta = porta or FakePorta()
    porta.store = store
    return run_module.Clients(
        app=FakeLinear(store),
        porta=porta,
        github=github,
    )


# --- a scripted transport for the http tests ----------------------------------------------


class FakeTransport:
    """A scripted queue of (status, body) per (method, url prefix); records every request."""

    def __init__(self) -> None:
        self.queues: list[tuple[str, str, list[tuple[int, Any]]]] = []
        self.requests: list[dict[str, Any]] = []

    def script(self, method: str, url_prefix: str, *responses: tuple[int, Any]) -> None:
        self.queues.append((method, url_prefix, list(responses)))

    async def request(
        self, method: str, url: str, headers: dict[str, str], json_body: Any | None, timeout: float
    ) -> tuple[int, Any]:
        self.requests.append(
            {"method": method, "url": url, "headers": dict(headers), "json": json_body, "timeout": timeout}
        )
        for m, prefix, queue in self.queues:
            if m == method and url.startswith(prefix) and queue:
                return queue.pop(0)
        raise AssertionError(f"no scripted response for {method} {url}")


# --- running the workflow ------------------------------------------------------------------


def install(
    monkeypatch: Any,
    store: Store,
    porta: FakePorta | None = None,
    github: Any = None,
    **overrides: Any,
) -> run_module.Clients:
    """Switch the workflow on and route its clients to the fakes."""
    clients = make_clients(store, porta, github)
    monkeypatch.setattr(entry, "ENABLED", True)
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", None)  # the shipped probe allowlist; a test sets its own
    monkeypatch.setattr(entry, "DRY_RUN", False)  # the shipped launch DRY_RUN; a test sets its own
    # The workflow is configured with the teams the store knows (BER only unless a test asks for more).
    monkeypatch.setattr(entry, "TEAMS", list(store.team_keys))
    monkeypatch.setattr(entry, "TEAM_IDS", {k: entry.TEAM_IDS[k] for k in store.team_keys})
    for name, value in overrides.items():
        monkeypatch.setattr(entry, name, value)
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", TEMPLATES_FIXTURE)  # the real path is the sandbox's
    monkeypatch.setattr(run_module, "_make_clients", lambda cfg: clients)
    # The round's clock is the store's fake clock (BASE_TIME + seconds), read when a round starts.
    monkeypatch.setattr(run_module, "_now", lambda: at(store._clock).timestamp())
    return clients


def schedule_input() -> dict[str, Any]:
    return {"metadata": {"source": "workflow_schedule", "workflow_name": "mi_issue_forge"}}


def run_schedule(ctx: Any) -> dict[str, Any]:
    return asyncio.run(entry.handler(schedule_input(), ctx))


def run_webhook_body(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    return asyncio.run(entry.handler({"webhook": {"body": body, "headers": {}}}, ctx))


# --- Pixi's stage-1 replies: one json block at the end (what the prompts ask for) ---------------------------------


def reply_block(obj: dict[str, Any], intro: str = "Done.") -> str:
    """A reply as Pixi writes it: a sentence for the person, then the one fenced json block the program reads."""
    return f"{intro}\n\n```json\n{json.dumps(obj, ensure_ascii=False)}\n```"


def j_type(type_: str, summary: str = "s") -> str:
    return reply_block({"Type": type_, "Summary": summary, "Assumptions": 0, "Open questions": 0})


def j_verdict(verdict: str, changed: tuple[str, ...] = (), unresolved: tuple[str, ...] = ()) -> str:
    return reply_block({"Verdict": verdict, "Changed": list(changed), "Unresolved": list(unresolved)})


def j_dup(identifier: str) -> str:
    return reply_block({"Duplicate of": identifier})


def j_human(text: str) -> str:
    return reply_block({"Needs human": text})
