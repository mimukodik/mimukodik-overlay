"""HTTP layer for mi-issue-forge: Linear GraphQL and the Porta interrupt and execution-result routes.

The transport is a small protocol so tests inject a fake. The real transport
uses ``urllib`` on purpose: it honours ``HTTPS_PROXY`` and ``SSL_CERT_FILE``
like the sandbox expects, while raw ``http.client`` honours neither, and
``httpx`` is not available to the CI command.

Credentials never appear in code. A granted replace-mode secret shows up in
the sandbox as an environment variable whose value is its own name; the proxy
swaps that placeholder for the real secret on the wire. An injected secret
needs no header at all. Neither request bodies (prompt text) nor headers are
logged anywhere in this module.
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from mi_issue_forge.config import Config
from mi_issue_forge.logic import (
    Comment,
    CreatedComment,
    DupTarget,
    GitAutomationRule,
    HistoryEntry,
    IssueCore,
    IssueRef,
    LabelInfo,
    Session,
    TeamInfo,
    is_human_prompt,
    parse_time,
    program_answer,
)

# Pages of a connection read at most. A session is read newest activity first (BER-980 V5, probe980): the
# 1000-activity cap (20 x 50) only matters for a session that a person wrote into, or whose answer is
# missing, because only then is the whole session read.
MAX_PAGES = 20
PAGE_SIZE = 50


class TransportError(RuntimeError):
    """Network error or timeout. HTTP status codes never raise."""


class CredentialMissing(RuntimeError):
    """A placeholder environment variable (or base URL) is not granted."""


class LinearError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"linear status {status}: {message}")
        self.status = status
        self.message = message


class LinearInputError(LinearError):
    """GraphQL ``INPUT_ERROR``, for example labels that are not exclusive (probe 9)."""

    def __init__(self, message: str, status: int = 200) -> None:
        super().__init__(status, message)


class Transport(Protocol):
    async def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        json_body: Any | None,
        timeout: float,
    ) -> tuple[int, Any]: ...


class UrllibTransport:
    async def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        json_body: Any | None,
        timeout: float,
    ) -> tuple[int, Any]:
        return await asyncio.to_thread(self._request, method, url, headers, json_body, timeout)

    @staticmethod
    def _request(
        method: str, url: str, headers: dict[str, str], json_body: Any | None, timeout: float
    ) -> tuple[int, Any]:
        data = None if json_body is None else json.dumps(json_body).encode("utf-8")
        request = urllib.request.Request(url, data=data, method=method, headers=dict(headers))
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TransportError(type(exc).__name__) from exc
        text = raw.decode("utf-8", errors="replace")
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text


def env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise CredentialMissing(name)
    return value


# --- GraphQL documents ---------------------------------------------------------
# One constant per operation; ``operationName`` is the constant name. Schema
# details that could not be checked offline (the ``labels.some`` filter,
# ``Issue.botActor`` and ``agentSession(id:)``) must be confirmed by the first
# DRY_RUN round.

TEAMS = "query Teams($keys:[String!]){teams(filter:{key:{in:$keys}}){nodes{id key states{nodes{id name type}}}}}"
# BER-980 D-62: the Git automation rules of one team (Team.gitAutomationStates), the states Linear itself names for the events
# start, review and merge. A separate document, because ``TEAMS`` (stage 1) must stay byte for byte what it is. Not run against the
# live API yet: the first live round logs what it found (mi_issue_forge_exec_state_forward_*).
GIT_AUTOMATION_STATES = (
    "query GitAutomationStates($id:String!){team(id:$id){gitAutomationStates(first:250)"
    "{pageInfo{hasNextPage} nodes{event state{id type} targetBranch{id}}}}}"
)
VIEWER = "query Viewer{viewer{id}}"
LABELS = (
    "query Labels($names:[String!]){issueLabels(filter:{name:{in:$names}}, first:50)"
    "{nodes{id name isGroup team{id} parent{id name}}}}"
)
LIST_NEW = (
    "query ListNew($teamId:ID!,$after:String){issues(filter:{team:{id:{eq:$teamId}}, "
    'state:{type:{eq:"triage"}}}, first:50, after:$after, orderBy:createdAt)'
    "{pageInfo{hasNextPage endCursor} nodes{id identifier createdAt labels{nodes{id}}}}}"
)
LIST_IN_PROGRESS = (
    "query ListInProgress($teamId:ID!,$flow:[ID!],$after:String){issues(filter:{team:{id:{eq:$teamId}}, "
    "labels:{some:{id:{in:$flow}}}}, first:50, after:$after)"
    "{pageInfo{hasNextPage endCursor} nodes{id identifier}}}"
)
# BER-980 (stage 2): the approved Todo issues with pixi-execute. The state filter keeps a Done or
# Canceled issue that still carries the label out of the list, so the page cap is not reached over time.
LIST_EXECUTE = (
    "query ListExecute($teamId:ID!,$execute:ID!,$after:String){issues(filter:{team:{id:{eq:$teamId}}, "
    'labels:{some:{id:{eq:$execute}}}, state:{type:{in:["unstarted","started"]}}}, first:50, after:$after)'
    "{pageInfo{hasNextPage endCursor} nodes{id identifier createdAt state{type} labels{nodes{id}}}}}"
)
ISSUE_CORE = (
    "query IssueCore($id:String!){issue(id:$id){id identifier createdAt team{id} state{id type name} "
    "labels{nodes{id name}} creator{id} botActor{id} delegate{id} description}}"
)
ISSUE_HISTORY = (
    "query IssueHistory($id:String!,$after:String){issue(id:$id){history(first:50, after:$after)"
    "{pageInfo{hasNextPage endCursor} nodes{id createdAt updatedAt actor{id} botActor{id} "
    "addedLabelIds removedLabelIds fromState{id type} toState{id type}}}}}"
)
ISSUE_COMMENTS = (
    "query IssueComments($id:String!,$after:String){issue(id:$id){comments(first:50, after:$after)"
    "{pageInfo{hasNextPage endCursor} nodes{id createdAt parentId body user{id} agentSession{id status}}}}}"
)
_SESSION_TERMINAL_ACTIVITIES = (
    "activities(first:50, after:$after){pageInfo{hasNextPage endCursor} "
    "nodes{createdAt signal user{id} content{__typename "
    "... on AgentActivityResponseContent{body} ... on AgentActivityErrorContent{body} "
    "... on AgentActivityElicitationContent{body} ... on AgentActivityPromptContent{body}}}}}}"
)
SESSION_TERMINAL = (
    "query SessionTerminal($id:String!,$after:String){agentSession(id:$id){id status " + _SESSION_TERMINAL_ACTIVITIES
)
# BER-980 (stage 2): the same two reads with the author's name (quoted in a human request) and ``endedAt``
# (the clock of the 60-minute CI wait). They are used only while EXECUTE_ENABLED, so with stage 2 off the
# requests of stage 1 stay byte for byte what they were; no real Linear answer has shown these two fields yet.
ISSUE_COMMENTS_EXEC = ISSUE_COMMENTS.replace("user{id}", "user{id name}")
SESSION_TERMINAL_EXEC = SESSION_TERMINAL.replace("{id status ", "{id status endedAt ", 1)
ISSUE_BY_IDENTIFIER = (
    "query IssueByIdentifier($id:String!){issue(id:$id){id identifier createdAt state{type}}}"
)
UPDATE_LABELS = (
    "mutation UpdateLabels($id:String!,$add:[String!],$remove:[String!]){issueUpdate(id:$id, "
    "input:{addedLabelIds:$add, removedLabelIds:$remove}){success issue{labels{nodes{id}}}}}"
)
SET_STATE = (
    "mutation SetState($id:String!,$stateId:String!){issueUpdate(id:$id, input:{stateId:$stateId}){success}}"
)
CREATE_RELATION = (
    "mutation CreateRelation($a:String!,$b:String!){issueRelationCreate(input:{issueId:$a, "
    "relatedIssueId:$b, type:duplicate}){success}}"
)
_COMMENT_MUTATION = (
    "mutation {name}($issueId:String!,$body:String!){{commentCreate(input:{{issueId:$issueId, body:$body}})"
    "{{success comment{{id createdAt user{{id}}}}}}}}"
)
CREATE_COMMENT = _COMMENT_MUTATION.format(name="CreateComment")
CREATE_PROMPT_COMMENT = _COMMENT_MUTATION.format(name="CreatePromptComment")

_TERMINAL_KINDS = {
    "AgentActivityResponseContent": "response",
    "AgentActivityErrorContent": "error",
    "AgentActivityElicitationContent": "elicitation",
    "AgentActivityPromptContent": "prompt",
}


def _ids(raw: Any) -> frozenset[str]:
    return frozenset(raw or ())


_PREFERRED_KIND = {"complete": "response", "error": "error", "awaitingInput": "elicitation"}


def _newest_answer_read(status: str, activities: list[Any], cfg: Config) -> bool:
    """BER-980 V5: the activities read so far (newest first) hold an activity of the kind the session's raw
    status prefers, and no human message."""
    preferred = _PREFERRED_KIND.get(status)
    return (
        preferred is not None
        and any(a[1] == preferred for a in activities)
        and not any(is_human_prompt(a, cfg) for a in activities)
    )


def _node_names(container: Any) -> dict[str, str]:
    nodes = (container or {}).get("nodes") or []
    return {n["id"]: n["name"] for n in nodes if "id" in n and isinstance(n.get("name"), str)}


def _node_ids(container: Any) -> frozenset[str]:
    nodes = (container or {}).get("nodes") or []
    return frozenset(n["id"] for n in nodes if "id" in n)


class LinearClient:
    """Typed Linear calls, all made as the program's own Linear app."""

    def __init__(self, transport: Transport, cfg: Config) -> None:
        self.transport = transport
        self.cfg = cfg

    def headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.cfg.linear_app_auth == "bearer_placeholder":
            headers["Authorization"] = "Bearer " + env(self.cfg.linear_app_token_placeholder)
        return headers  # "inject": the proxy adds the credential, no header needed

    def ensure_credential(self) -> None:
        """Raise ``CredentialMissing`` before any write if the credential is not granted."""
        self.headers()

    async def gql(self, op_name: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        headers = self.headers()  # raises CredentialMissing before anything is sent
        status, body = await self.transport.request(
            "POST",
            self.cfg.linear_api_url,
            headers,
            {"query": query, "variables": variables, "operationName": op_name},
            self.cfg.http_timeout_seconds,
        )
        errors = body.get("errors") if isinstance(body, dict) else None
        if errors:
            first = errors[0] if isinstance(errors[0], dict) else {}
            message = str(first.get("message") or "graphql error")
            code = (first.get("extensions") or {}).get("code")
            if code == "INPUT_ERROR":
                raise LinearInputError(message, status)
            raise LinearError(status, message)
        if status != 200:
            raise LinearError(status, "http error")
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict):
            raise LinearError(status, "no data in answer")
        return data

    # --- reads ---------------------------------------------------------------

    async def teams(self, keys: list[str]) -> list[TeamInfo]:
        data = await self.gql("Teams", TEAMS, {"keys": keys})
        out = []
        for team in data["teams"]["nodes"]:
            states = team["states"]["nodes"]
            triage = next((s["id"] for s in states if s["type"] == "triage"), None)
            duplicate = next((s["id"] for s in states if s["type"] == "duplicate"), None)
            names = {s["id"]: (s["name"], s["type"]) for s in states}  # D-61: the names in the row-14 comments
            out.append(TeamInfo(team["id"], team["key"], triage, duplicate, names))
        return out

    async def git_automation_rules(self, team_id: str) -> list[GitAutomationRule] | None:
        """BER-980 D-62: the team's Git automation rules (event, state, and whether a target branch binds the rule).

        None when the list is cut off (more rules than one page): then the rules are unknown and nothing moves."""
        data = await self.gql("GitAutomationStates", GIT_AUTOMATION_STATES, {"id": team_id})
        team = data.get("team")
        if not isinstance(team, dict):
            raise LinearError(200, "team not found")
        if (team["gitAutomationStates"].get("pageInfo") or {}).get("hasNextPage"):
            return None
        return [
            GitAutomationRule(n["event"], n["state"]["id"], n["state"]["type"], n.get("targetBranch") is not None)
            for n in team["gitAutomationStates"]["nodes"]
            if isinstance(n.get("state"), dict)
        ]

    async def viewer_id(self) -> str:
        """The user id the injected credential acts as (the identity guard compares it)."""
        data = await self.gql("Viewer", VIEWER, {})
        viewer = data.get("viewer")
        user_id = viewer.get("id") if isinstance(viewer, dict) else None
        if not isinstance(user_id, str) or not user_id:
            raise LinearError(200, "no viewer id in answer")
        return user_id

    async def labels(self, names: list[str]) -> list[LabelInfo]:
        data = await self.gql("Labels", LABELS, {"names": names})
        return [
            LabelInfo(
                id=n["id"],
                name=n["name"],
                is_group=bool(n.get("isGroup")),
                team_id=(n.get("team") or {}).get("id"),
                parent_name=(n.get("parent") or {}).get("name"),
            )
            for n in data["issueLabels"]["nodes"]
        ]

    async def _pages(self, op: str, query: str, variables: dict[str, Any], path: tuple[str, ...]):
        """All nodes of a connection, and whether MAX_PAGES cut the listing off."""
        nodes: list[dict[str, Any]] = []
        after = None
        for _ in range(MAX_PAGES):
            data = await self.gql(op, query, {**variables, "after": after})
            node: Any = data
            for key in path:
                node = (node or {}).get(key)
            if node is None:
                raise LinearError(200, "missing connection in answer")
            nodes.extend(node["nodes"])
            page = node.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return nodes, False
            after = page.get("endCursor")
        return nodes, True

    async def list_new(self, team_id: str) -> list[IssueRef]:
        nodes, truncated = await self._pages("ListNew", LIST_NEW, {"teamId": team_id}, ("issues",))
        if truncated:
            raise LinearError(200, "too many Triage issues to scan")
        refs = [
            IssueRef(
                id=n["id"],
                identifier=n["identifier"],
                created_at=parse_time(n["createdAt"]),
                label_ids=_node_ids(n.get("labels")),
            )
            for n in nodes
        ]
        refs.sort(key=lambda r: r.created_at)  # oldest first
        return refs

    async def list_in_progress(self, team_id: str, flow_ids: list[str]) -> list[IssueRef]:
        nodes, truncated = await self._pages(
            "ListInProgress", LIST_IN_PROGRESS, {"teamId": team_id, "flow": flow_ids}, ("issues",)
        )
        if truncated:
            raise LinearError(200, "too many issues in progress to scan")
        return [IssueRef(id=n["id"], identifier=n["identifier"]) for n in nodes]

    async def list_execute(self, team_id: str, execute_id: str) -> list[IssueRef]:
        """Stage 2 (BER-980): the issues with ``pixi-execute`` in an unstarted or started state, oldest first."""
        nodes, truncated = await self._pages(
            "ListExecute", LIST_EXECUTE, {"teamId": team_id, "execute": execute_id}, ("issues",)
        )
        if truncated:
            raise LinearError(200, "too many pixi-execute issues to scan")
        refs = [
            IssueRef(
                id=n["id"],
                identifier=n["identifier"],
                created_at=parse_time(n["createdAt"]),
                label_ids=_node_ids(n.get("labels")),
                state_type=(n.get("state") or {}).get("type"),
            )
            for n in nodes
        ]
        refs.sort(key=lambda r: r.created_at)
        return refs

    async def issue_core(self, issue_id: str) -> IssueCore:
        data = await self.gql("IssueCore", ISSUE_CORE, {"id": issue_id})
        i = data["issue"]
        if i is None:
            raise LinearError(200, "issue not found")
        return IssueCore(
            id=i["id"],
            identifier=i["identifier"],
            team_id=i["team"]["id"],
            created_at=parse_time(i["createdAt"]),
            state_id=i["state"]["id"],
            state_type=i["state"]["type"],
            label_ids=_node_ids(i.get("labels")),
            label_names=_node_names(i.get("labels")),
            creator_id=(i.get("creator") or {}).get("id"),
            creator_bot_actor_id=(i.get("botActor") or {}).get("id"),
            delegate_id=(i.get("delegate") or {}).get("id"),
            description=i.get("description") or "",
        )

    async def issue_history(self, issue_id: str) -> tuple[list[HistoryEntry], bool]:
        nodes, truncated = await self._pages(
            "IssueHistory", ISSUE_HISTORY, {"id": issue_id}, ("issue", "history")
        )
        entries = []
        for n in nodes:
            created = parse_time(n["createdAt"])
            entries.append(
                HistoryEntry(
                    id=n["id"],
                    at=parse_time(n["updatedAt"]) if n.get("updatedAt") else created,
                    created_at=created,
                    actor_id=(n.get("actor") or {}).get("id"),
                    bot_actor_id=(n.get("botActor") or {}).get("id"),
                    added=_ids(n.get("addedLabelIds")),
                    removed=_ids(n.get("removedLabelIds")),
                    to_state_type=(n.get("toState") or {}).get("type"),
                    from_state_type=(n.get("fromState") or {}).get("type"),
                )
            )
        entries.sort(key=lambda e: e.at)
        return entries, truncated

    async def issue_comments(self, issue_id: str) -> tuple[list[Comment], bool]:
        nodes, truncated = await self._pages(
            "IssueComments",
            ISSUE_COMMENTS_EXEC if self.cfg.execute_enabled else ISSUE_COMMENTS,
            {"id": issue_id},
            ("issue", "comments"),
        )
        # BER-980 V5: the authors of each thread's replies (the GraphQL document already returns parentId and
        # user{id} for them), so the reader of a session can tell whether a person wrote into it.
        replies: dict[str, set[str | None]] = {}
        for n in nodes:
            if n.get("parentId") is not None:
                replies.setdefault(n["parentId"], set()).add((n.get("user") or {}).get("id"))
        comments = []
        for n in nodes:
            if n.get("parentId") is not None:
                continue
            session = n.get("agentSession")
            comments.append(
                Comment(
                    id=n["id"],
                    created_at=parse_time(n["createdAt"]),
                    parent_id=None,
                    user_id=(n.get("user") or {}).get("id"),
                    body=n.get("body") or "",
                    session=Session(session["id"], session["status"]) if session else None,
                    user_name=(n.get("user") or {}).get("name"),
                    reply_user_ids=frozenset(replies.get(n["id"], ())),
                )
            )
        comments.sort(key=lambda c: c.created_at)
        return comments, truncated

    async def session_terminal(self, session_id: str, human_in_thread: bool = True) -> Session:
        """The program's answer in a session (see ``program_answer``): the status, the kind and the body of the session's
        terminal agent activity in Linear, never the comment.

        This body is what Linear shows, so it can be rewritten (a reply with uploads) and is cut at 50 000
        characters. The text the program parses is not read here: for a ``complete``/``response`` session the callers
        take Pixi's exact final answer from porta (``PortaClient.execution_result``, ``run.porta_final_answer``).
        What this read still gives alone: the status, the kind, ``ended_at``, the stop text, the run-limit error body and
        ``awaitingInput``.

        Linear returns a session's activities newest first (BER-980 V5, probe980/order.json), so the
        first page starts with the reply. Pixi's first answer can sit outside the newest activities
        once humans wrote into the thread, so the default reads every activity, page by page.

        With ``human_in_thread=False`` (no person replied under the prompt comment) the read stops after the
        page on which an activity of the kind the raw status prefers (``complete``: response, ``error``:
        error, ``awaitingInput``: elicitation) appears and no human message was seen in the pages read:
        the first preferred activity met newest-first is the latest one, which is what ``program_answer``
        picks when nobody wrote. A human prompt activity among the pages read (the self-check for a person
        who wrote without a reply comment) or a missing preferred kind reads on to the end, as before.
        """
        activities = []
        status = None
        sid = session_id
        ended_at = None
        after = None
        for _ in range(MAX_PAGES):
            data = await self.gql(
                "SessionTerminal",
                SESSION_TERMINAL_EXEC if self.cfg.execute_enabled else SESSION_TERMINAL,
                {"id": session_id, "after": after},
            )
            s = data["agentSession"]
            if s is None:
                raise LinearError(200, "agent session not found")
            if status is None:
                status = s["status"]
                sid = s.get("id") or session_id
                ended = s.get("endedAt")  # BER-980: the clock of the 60-minute CI wait
                ended_at = parse_time(ended) if isinstance(ended, str) and ended else None
            conn = s.get("activities") or {}
            for node in conn.get("nodes") or []:
                content = node.get("content") or {}
                activities.append(
                    (
                        parse_time(node["createdAt"]),
                        _TERMINAL_KINDS.get(content.get("__typename"), "other"),
                        content.get("body"),
                        (node.get("user") or {}).get("id"),
                        node.get("signal"),
                    )
                )
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            if not human_in_thread and _newest_answer_read(status, activities, self.cfg):
                break  # V5: nobody wrote into the thread, so the newest answer read is the answer
            after = page.get("endCursor")
        else:
            raise LinearError(200, "agent session has too many activities")
        status, kind, body = program_answer(status, activities, self.cfg)
        return Session(sid, status, kind, body, ended_at)

    async def issue_by_identifier(self, identifier: str) -> DupTarget | None:
        try:
            data = await self.gql("IssueByIdentifier", ISSUE_BY_IDENTIFIER, {"id": identifier})
        except LinearError as exc:
            if "not found" in exc.message.lower():
                return None
            raise
        i = data.get("issue")
        if not i:
            return None
        return DupTarget(i["id"], i["identifier"], parse_time(i["createdAt"]), i["state"]["type"])

    # --- writes --------------------------------------------------------------

    async def update_labels(self, issue_id: str, add: list[str], remove: list[str]) -> list[str]:
        data = await self.gql(
            "UpdateLabels", UPDATE_LABELS, {"id": issue_id, "add": add, "remove": remove}
        )
        update = data["issueUpdate"]
        if not update.get("success"):
            raise LinearError(200, "label update was not successful")
        return sorted(_node_ids(((update.get("issue") or {}).get("labels"))))

    async def set_state(self, issue_id: str, state_id: str) -> None:
        data = await self.gql("SetState", SET_STATE, {"id": issue_id, "stateId": state_id})
        if not data["issueUpdate"].get("success"):
            raise LinearError(200, "state update was not successful")

    async def create_relation(self, issue_id: str, related_issue_id: str) -> None:
        data = await self.gql(
            "CreateRelation", CREATE_RELATION, {"a": issue_id, "b": related_issue_id}
        )
        if not data["issueRelationCreate"].get("success"):
            raise LinearError(200, "relation was not created")

    async def create_comment(self, issue_id: str, body: str, prompt: bool = False) -> CreatedComment:
        """Write a comment as the app. ``prompt`` only changes the GraphQL operation name,
        so a prompt can be told apart from a program comment in logs and tests."""
        name, query = (
            ("CreatePromptComment", CREATE_PROMPT_COMMENT)
            if prompt
            else ("CreateComment", CREATE_COMMENT)
        )
        data = await self.gql(name, query, {"issueId": issue_id, "body": body})
        result = data["commentCreate"]
        if not result.get("success"):
            raise LinearError(200, "comment was not created")
        c = result["comment"]
        return CreatedComment(c["id"], parse_time(c["createdAt"]), (c.get("user") or {}).get("id"))


@dataclass(frozen=True)
class InterruptResult:
    status_code: int
    interrupted: bool
    execution_id: str | None


@dataclass(frozen=True)
class ExecutionResult:
    """Porta's answer for one turn of a session. ``status_code`` is the HTTP status; the other fields
    are set only on a 200 that carries them (``status``: queued | running | completed | failed | cancelled)."""

    status_code: int
    status: str | None
    result_text: str | None
    execution_id: str | None


def prompt_thread_key(issue_id: str, comment_id: str) -> str:
    """The porta thread of a program prompt: linearbot keys a session on a top-level comment as
    ``linear:{issue}:c:{root comment}``, and the program's prompts are top-level comments. The interrupt and the
    read of the final answer use the same key."""
    return f"linear:{issue_id}:c:{comment_id}"


class PortaClient:
    def __init__(self, transport: Transport, cfg: Config) -> None:
        self.transport = transport
        self.cfg = cfg

    def base_url(self) -> str:
        base = self.cfg.porta_api_base_url or os.environ.get("CENTAUR_API_URL")
        if not base:
            raise CredentialMissing("CENTAUR_API_URL")
        return base.rstrip("/")

    async def interrupt(self, thread_key: str, agent_session_id: str) -> InterruptResult:
        """Stop the first turn of a session; later ``prompted`` turns have another key."""
        url = f"{self.base_url()}/api/session/{urllib.parse.quote(thread_key, safe='')}/interrupt"
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + env(self.cfg.porta_key_placeholder),
        }
        body: dict[str, Any] = {"reason": self.cfg.interrupt_reason}
        if self.cfg.interrupt_fence == "idempotency_key":
            body["expected_idempotency_key"] = f"session-{agent_session_id}"
        status, answer = await self.transport.request(
            "POST", url, headers, body, self.cfg.http_timeout_seconds
        )
        if status == 200 and isinstance(answer, dict):
            execution_id = answer.get("execution_id")
            return InterruptResult(
                status,
                bool(answer.get("interrupted")),
                execution_id if isinstance(execution_id, str) else None,
            )
        return InterruptResult(status, False, None)

    async def execution_result(self, thread_key: str, agent_session_id: str) -> ExecutionResult:
        """The exact final answer of the first turn of a session (the execution that linearbot started
        with ``session-{agentSessionId}``, the last one of an OOM continuation chain), as porta stored it, without the
        rewrite and the cut that the Linear activity body goes through. A network error raises ``TransportError``;
        every HTTP status is an ``ExecutionResult``."""
        key = urllib.parse.quote(f"session-{agent_session_id}", safe="")
        url = (
            f"{self.base_url()}/api/session/{urllib.parse.quote(thread_key, safe='')}"
            f"/execution-result?idempotency_key={key}"
        )
        headers = {"Authorization": "Bearer " + env(self.cfg.porta_key_placeholder)}
        status, answer = await self.transport.request("GET", url, headers, None, self.cfg.http_timeout_seconds)
        if status == 200 and isinstance(answer, dict):
            porta_status = answer.get("status")
            text = answer.get("result_text")
            execution_id = answer.get("execution_id")
            return ExecutionResult(
                status,
                porta_status if isinstance(porta_status, str) else None,
                text if isinstance(text, str) else None,
                execution_id if isinstance(execution_id, str) else None,
            )
        return ExecutionResult(status, None, None, None)
