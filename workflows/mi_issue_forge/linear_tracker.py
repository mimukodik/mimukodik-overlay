"""Linear adapter for the mi-issue-forge `IssueTracker` contract.

Talks to Linear's GraphQL API with its own small client (`LinearHttpClient`).
The workflow principal needs the existing mi-issue-forge Linear app's OAuth
credential (client credentials, not the `linear` tool secret). The workflow
host never holds the token: `secret("LINEAR_API_KEY")` gives it a placeholder,
which the client sends as the whole `Authorization` header value with every
request; iron-proxy replaces it with `Bearer <token>`, the access token of the
app's OAuth credential (README.md, Setup step 2).

Field names were checked against the `@linear/sdk` schema types
(IssueHistory.actor/botActor/addedLabelIds/removedLabelIds/fromStateId/
toStateId, Comment.user/botActor, User.app).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

import httpx

from workflows.mi_issue_forge.labels import LabelSpec
from workflows.mi_issue_forge.tracker import (
    LabelActor,
    TargetStatus,
    TrackerComment,
    TrackerIssue,
    as_status_kind,
)

ISSUE_QUERY = """
query ForgeIssue($id: String!) {
  issue(id: $id) {
    id
    identifier
    title
    description
    url
    startedTriageAt
    team { id key }
    state { id name type }
    labels(first: 100) { nodes { id name } }
    attachments(first: 100) { nodes { title url } }
  }
}
"""

FORGE_LABELS_QUERY = """
query ForgeLabels($prefix: String!) {
  issueLabels(first: 250, filter: { name: { startsWith: $prefix } }) {
    nodes { id name team { id } }
  }
}
"""

LABEL_CREATE_MUTATION = """
mutation ForgeLabelCreate($input: IssueLabelCreateInput!) {
  issueLabelCreate(input: $input) {
    success
    issueLabel { id name team { id } }
  }
}
"""

ADD_LABEL_MUTATION = """
mutation ForgeAddLabel($id: String!, $labelId: String!) {
  issueAddLabel(id: $id, labelId: $labelId) { success }
}
"""

REMOVE_LABEL_MUTATION = """
mutation ForgeRemoveLabel($id: String!, $labelId: String!) {
  issueRemoveLabel(id: $id, labelId: $labelId) { success }
}
"""

COMMENT_MUTATION = """
mutation ForgeComment($input: CommentCreateInput!) {
  commentCreate(input: $input) {
    success
    comment { id body createdAt }
  }
}
"""

COMMENTS_QUERY = """
query ForgeComments($id: String!, $after: String) {
  viewer { id }
  issue(id: $id) {
    comments(first: 100, after: $after, orderBy: createdAt) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id
        body
        createdAt
        user { id name app }
        botActor { name }
      }
    }
  }
}
"""

TEAM_STATES_QUERY = """
query ForgeTeamStates($id: String!) {
  team(id: $id) {
    states(first: 100) { nodes { id name type position } }
  }
}
"""

ISSUE_STATE_MUTATION = """
mutation ForgeIssueState($id: String!, $stateId: String!) {
  issueUpdate(id: $id, input: { stateId: $stateId }) { success }
}
"""

LABEL_HISTORY_QUERY = """
query ForgeLabelHistory($id: String!, $after: String) {
  viewer { id }
  issue(id: $id) {
    history(first: 100, after: $after, orderBy: createdAt) {
      pageInfo { hasNextPage endCursor }
      nodes {
        createdAt
        addedLabelIds
        removedLabelIds
        actor { id name app }
        botActor { name }
      }
    }
  }
}
"""

HUMAN_HISTORY_QUERY = """
query ForgeHumanHistory($id: String!, $after: String) {
  viewer { id }
  issue(id: $id) {
    history(first: 100, after: $after, orderBy: createdAt) {
      pageInfo { hasNextPage endCursor }
      nodes {
        createdAt
        addedLabelIds
        removedLabelIds
        fromStateId
        toStateId
        actor { id name app }
        botActor { name }
      }
    }
  }
}
"""

# Preferred state names for the two statuses the workflow writes; when a team
# renamed them, the first state of the matching type (by position) is used.
STATUS_TARGETS: dict[str, tuple[str, str]] = {
    "in_progress": ("In Progress", "started"),
    "done": ("Done", "completed"),
}

# Upper bound on pages read from one issue connection (100 nodes each).
MAX_PAGES = 50


class GraphQLExecutor(Protocol):
    def execute(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...


class LinearTrackerError(RuntimeError):
    pass


GRAPHQL_ENDPOINT = "https://api.linear.app/graphql"


class LinearHttpClient:
    """Minimal authenticated Linear GraphQL client."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        if api_key is None:
            from centaur_sdk import secret

            api_key = secret("LINEAR_API_KEY", "")
        if not api_key:
            raise LinearTrackerError("LINEAR_API_KEY is not available to the workflow")
        self._http = http_client or httpx.Client(
            base_url=GRAPHQL_ENDPOINT,
            headers={"Authorization": api_key, "Content-Type": "application/json"},
            timeout=timeout,
        )

    def execute(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = self._http.post(
            "", json={"query": query, "variables": variables or {}}
        )
        response.raise_for_status()
        data = response.json()
        if data.get("errors"):
            first = data["errors"][0]
            message = first.get("message") if isinstance(first, dict) else str(first)
            raise LinearTrackerError(f"Linear API error: {message}")
        return data.get("data") or {}


def _by_person(node: Mapping[str, Any], viewer_id: str) -> bool:
    """A history entry made by a person: not the workflow's own key, an app
    or a bot."""
    actor = node.get("actor") or {}
    actor_id = str(actor.get("id") or "")
    return (
        bool(actor_id)
        and actor_id != viewer_id
        and not bool(actor.get("app"))
        and not node.get("botActor")
    )


class LinearTracker:
    name = "linear"

    def __init__(self, client: GraphQLExecutor | None = None) -> None:
        self._client = client if client is not None else LinearHttpClient()
        self._labels: dict[str, list[dict[str, Any]]] | None = None

    # -- reads ---------------------------------------------------------------

    def get_issue(self, issue_id: str) -> TrackerIssue:
        data = self._client.execute(ISSUE_QUERY, {"id": issue_id})
        issue = data.get("issue")
        if not isinstance(issue, dict):
            raise LinearTrackerError(f"Linear issue {issue_id!r} not found")
        team = issue.get("team") or {}
        state = issue.get("state") or {}
        kind = str(state.get("type") or "unknown")
        labels = tuple(
            str(node.get("name") or "")
            for node in ((issue.get("labels") or {}).get("nodes") or [])
            if node.get("name")
        )
        return TrackerIssue(
            id=str(issue.get("id") or issue_id),
            key=str(issue.get("identifier") or ""),
            title=str(issue.get("title") or ""),
            description=str(issue.get("description") or ""),
            url=str(issue.get("url") or ""),
            team_id=str(team.get("id") or ""),
            team_key=str(team.get("key") or ""),
            status_kind=as_status_kind(kind),
            status_name=str(state.get("name") or ""),
            labels=labels,
            triage_entered_at=str(issue.get("startedTriageAt") or ""),
            attachments=tuple(
                {
                    "title": str(node.get("title") or ""),
                    "url": str(node.get("url") or ""),
                }
                for node in ((issue.get("attachments") or {}).get("nodes") or [])
                if isinstance(node, dict) and node.get("url")
            ),
        )

    def _issue_connection(
        self, query: str, issue_id: str, field: str
    ) -> tuple[str, list[dict[str, Any]]]:
        """Every node of an issue connection, reading all pages; returns (viewer id, nodes)."""
        viewer_id = ""
        nodes: list[dict[str, Any]] = []
        after: str | None = None
        for _ in range(MAX_PAGES):
            data = self._client.execute(query, {"id": issue_id, "after": after})
            viewer_id = viewer_id or str((data.get("viewer") or {}).get("id") or "")
            issue = data.get("issue")
            if not isinstance(issue, dict):
                raise LinearTrackerError(f"Linear issue {issue_id!r} not found")
            connection = issue.get(field) or {}
            nodes.extend(
                n for n in connection.get("nodes") or [] if isinstance(n, dict)
            )
            page = connection.get("pageInfo") or {}
            after = str(page.get("endCursor") or "") or None
            if not page.get("hasNextPage") or not after:
                return viewer_id, nodes
        raise LinearTrackerError(f"Linear issue {issue_id!r} has too many {field}")

    def list_comments(self, issue: TrackerIssue) -> list[TrackerComment]:
        viewer_id, nodes = self._issue_connection(COMMENTS_QUERY, issue.id, "comments")
        comments = []
        for node in nodes:
            user = node.get("user") or {}
            user_id = str(user.get("id") or "")
            from_workflow = (
                not user_id
                or user_id == viewer_id
                or bool(user.get("app"))
                or bool(node.get("botActor"))
            )
            author = str(
                user.get("name") or (node.get("botActor") or {}).get("name") or ""
            )
            comments.append(
                TrackerComment(
                    id=str(node.get("id") or ""),
                    body=str(node.get("body") or ""),
                    author=author,
                    from_workflow=from_workflow,
                    created_at=str(node.get("createdAt") or ""),
                )
            )
        comments.sort(key=lambda c: c.created_at)
        return comments

    def label_actor(
        self, issue: TrackerIssue, name: str, *, removed: bool = False
    ) -> LabelActor:
        label_ids = {entry["id"] for entry in self._label_entries(name)}
        if not label_ids:
            return LabelActor(added=False, by_human=False)
        viewer_id, nodes = self._issue_connection(
            LABEL_HISTORY_QUERY, issue.id, "history"
        )
        field = "removedLabelIds" if removed else "addedLabelIds"
        latest: dict[str, Any] | None = None
        for node in nodes:
            changed = set(node.get(field) or [])
            if not changed & label_ids:
                continue
            if latest is None or str(node.get("createdAt") or "") > str(
                latest.get("createdAt") or ""
            ):
                latest = node
        if latest is None:
            return LabelActor(added=False, by_human=False)
        actor = latest.get("actor") or {}
        return LabelActor(
            added=True,
            by_human=_by_person(latest, viewer_id),
            actor_name=str(actor.get("name") or ""),
            added_at=str(latest.get("createdAt") or ""),
        )

    def last_human_activity(self, issue: TrackerIssue) -> str:
        viewer_id, nodes = self._issue_connection(
            HUMAN_HISTORY_QUERY, issue.id, "history"
        )
        times = [
            str(node.get("createdAt") or "")
            for node in nodes
            if (
                node.get("addedLabelIds")
                or node.get("removedLabelIds")
                or node.get("toStateId")
            )
            and _by_person(node, viewer_id)
        ]
        times += [
            c.created_at for c in self.list_comments(issue) if not c.from_workflow
        ]
        return max(times, default="")

    # -- writes --------------------------------------------------------------

    def ensure_labels(
        self, issue: TrackerIssue, specs: Mapping[str, LabelSpec]
    ) -> list[str]:
        created = []
        for name, spec in specs.items():
            if self._resolve_label(issue, name, required=False):
                continue
            data = self._client.execute(
                LABEL_CREATE_MUTATION,
                {
                    "input": {
                        "name": name,
                        "color": spec.color,
                        "description": spec.description,
                        "teamId": issue.team_id,
                    }
                },
            )
            payload = data.get("issueLabelCreate") or {}
            label = payload.get("issueLabel") or {}
            if not payload.get("success") or not label.get("id"):
                raise LinearTrackerError(f"could not create Linear label {name!r}")
            self._cache().setdefault(name, []).append(
                {"id": str(label["id"]), "team_id": issue.team_id}
            )
            created.append(name)
        return created

    def add_label(self, issue: TrackerIssue, name: str) -> None:
        label_id = self._resolve_label(issue, name, required=True)
        self._mutate(
            ADD_LABEL_MUTATION, {"id": issue.id, "labelId": label_id}, "issueAddLabel"
        )

    def remove_label(self, issue: TrackerIssue, name: str) -> None:
        label_id = self._resolve_label(issue, name, required=False)
        if not label_id:
            return
        try:
            self._mutate(
                REMOVE_LABEL_MUTATION,
                {"id": issue.id, "labelId": label_id},
                "issueRemoveLabel",
            )
        except LinearTrackerError as exc:
            # Someone took it off after the issue was read: the label is
            # already where the workflow wanted it.
            if "label not on issue" not in str(exc).lower():
                raise

    def comment(self, issue: TrackerIssue, body: str) -> TrackerComment:
        data = self._client.execute(
            COMMENT_MUTATION, {"input": {"issueId": issue.id, "body": body}}
        )
        payload = data.get("commentCreate") or {}
        comment = payload.get("comment") or {}
        if not payload.get("success"):
            raise LinearTrackerError("Linear commentCreate failed")
        return TrackerComment(
            id=str(comment.get("id") or ""),
            body=str(comment.get("body") or body),
            author="",
            from_workflow=True,
            created_at=str(comment.get("createdAt") or ""),
        )

    def set_status(self, issue: TrackerIssue, target: TargetStatus) -> str:
        preferred_name, state_type = STATUS_TARGETS[target]
        data = self._client.execute(TEAM_STATES_QUERY, {"id": issue.team_id})
        states = (((data.get("team") or {}).get("states")) or {}).get("nodes") or []
        state = pick_state(states, preferred_name, state_type)
        if state is None:
            raise LinearTrackerError(
                f"team {issue.team_key or issue.team_id} has no {state_type!r} state"
            )
        self._mutate(
            ISSUE_STATE_MUTATION,
            {"id": issue.id, "stateId": state["id"]},
            "issueUpdate",
        )
        return str(state.get("name") or preferred_name)

    # -- helpers -------------------------------------------------------------

    def _mutate(self, query: str, variables: dict[str, Any], field: str) -> None:
        data = self._client.execute(query, variables)
        if not (data.get(field) or {}).get("success"):
            raise LinearTrackerError(f"Linear {field} failed")

    def _cache(self) -> dict[str, list[dict[str, Any]]]:
        if self._labels is None:
            data = self._client.execute(FORGE_LABELS_QUERY, {"prefix": "pixi-"})
            labels: dict[str, list[dict[str, Any]]] = {}
            for node in ((data.get("issueLabels") or {}).get("nodes")) or []:
                name = str(node.get("name") or "")
                if not name:
                    continue
                team = node.get("team") or {}
                labels.setdefault(name, []).append(
                    {
                        "id": str(node.get("id") or ""),
                        "team_id": str(team.get("id") or ""),
                    }
                )
            self._labels = labels
        return self._labels

    def _label_entries(self, name: str) -> list[dict[str, Any]]:
        return list(self._cache().get(name, []))

    def _resolve_label(self, issue: TrackerIssue, name: str, *, required: bool) -> str:
        entries = self._label_entries(name)
        team_scoped = [e for e in entries if e["team_id"] == issue.team_id]
        workspace = [e for e in entries if not e["team_id"]]
        for group in (team_scoped, workspace):
            if group:
                return str(group[0]["id"])
        if required:
            raise LinearTrackerError(
                f"Linear label {name!r} does not exist for this team"
            )
        return ""


def pick_state(
    states: list[Mapping[str, Any]], preferred_name: str, state_type: str
) -> Mapping[str, Any] | None:
    for state in states:
        name_matches = (
            str(state.get("name") or "").strip().lower() == preferred_name.lower()
        )
        if name_matches and str(state.get("type") or "") == state_type:
            return state
    typed = [s for s in states if str(s.get("type") or "") == state_type]
    if not typed:
        return None
    return min(typed, key=lambda s: float(s.get("position") or 0))
