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

import json
import re
import time
import unicodedata
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from workflows.mi_issue_forge.tracker import (
    LabelActor,
    MissingLabelError,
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

FILE_UPLOAD_MUTATION = """
mutation ForgeFileUpload($contentType: String!, $filename: String!, $size: Int!) {
  fileUpload(contentType: $contentType, filename: $filename, size: $size) {
    success
    uploadFile { uploadUrl assetUrl headers { key value } }
  }
}
"""

COMMENT_LIMIT = 100_000
COMMENT_SAFETY_MARGIN = 1_000
FILE_MARKER = "mi-issue-forge-file:"
FILE_URL = re.compile(r"https://uploads\.linear\.app/[^\s)]+")
FILE_NOTICE_TEMPLATE = (
    "{title} (file {number})\n\n"
    "The text is too large and is attached as a file: [Open file]({url})\n\n"
    f"`{FILE_MARKER}attached`"
)
FILE_NOTICE = re.compile(
    re.escape(FILE_NOTICE_TEMPLATE)
    .replace(r"\{title\}", r"(?P<title>[^\n]*)")
    .replace(r"\{number\}", r"(?P<number>[0-9]+)")
    .replace(r"\{url\}", f"(?P<url>{FILE_URL.pattern})")
)


def file_comment(title: str, number: int, url: str) -> str:
    return FILE_NOTICE_TEMPLATE.format(title=title, number=number, url=url)


def _short_name(title: str) -> str:
    title = re.sub(r"[*_`~]", "", title)
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text[:40].rstrip("-") or "comment"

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

# Upper bound on pages read from one issue connection (100 nodes each).
MAX_PAGES = 50


class GraphQLExecutor(Protocol):
    def execute(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def upload(self, url: str, content: bytes, headers: dict[str, str]) -> None: ...

    def download(self, url: str) -> str: ...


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
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise httpx.HTTPStatusError(
                f"{exc}\n{response.text}", request=exc.request, response=exc.response
            ) from exc
        data = response.json()
        if data.get("errors"):
            first = data["errors"][0]
            message = first.get("message") if isinstance(first, dict) else str(first)
            error = LinearTrackerError(
                f"Linear API error: {message}\n{json.dumps(data['errors'], ensure_ascii=False)}"
            )
            error.first_message = str(message)
            raise error
        return data.get("data") or {}

    def upload(self, url: str, content: bytes, headers: dict[str, str]) -> None:
        try:
            request = self._http.build_request(
                "PUT", url, content=content, headers=headers
            )
            if "authorization" not in {key.lower() for key in headers}:
                request.headers.pop("Authorization", None)
            self._http.send(request).raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeEncodeError) as exc:
            raise LinearTrackerError("Linear file upload failed") from exc

    def download(self, url: str) -> str:
        try:
            response = self._http.get(url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LinearTrackerError("Linear file download failed") from exc
        try:
            return response.content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LinearTrackerError("Linear file download is not UTF-8") from exc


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
        self._comment_files: dict[str, str] = {}
        self.now_fn = time.time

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
            body = str(node.get("body") or "")
            comment_id = str(node.get("id") or "")
            if user_id and user_id == viewer_id:
                match = FILE_NOTICE.fullmatch(body.rstrip())
                if match:
                    if comment_id not in self._comment_files:
                        self._comment_files[comment_id] = self._client.download(
                            match.group("url")
                        )
                    body = self._comment_files[comment_id]
            comments.append(
                TrackerComment(
                    id=comment_id,
                    body=body,
                    author=author,
                    from_workflow=from_workflow,
                    created_at=str(node.get("createdAt") or ""),
                )
            )
        comments.sort(key=lambda c: c.created_at)
        return comments

    def status_history(self, issue: TrackerIssue) -> list[dict[str, str]]:
        _, nodes = self._issue_connection(HUMAN_HISTORY_QUERY, issue.id, "history")
        data = self._client.execute(TEAM_STATES_QUERY, {"id": issue.team_id})
        states = (((data.get("team") or {}).get("states")) or {}).get("nodes") or []
        names = {
            str(state.get("id") or ""): str(state.get("name") or "") for state in states
        }
        moves = [
            {
                "from": names.get(str(node.get("fromStateId") or ""), ""),
                "to": names.get(str(node.get("toStateId") or ""), ""),
                "at": str(node.get("createdAt") or ""),
            }
            for node in nodes
            if node.get("toStateId")
        ]
        return sorted(moves, key=lambda move: move["at"])

    def label_actor(
        self, issue: TrackerIssue, name: str, *, removed: bool = False
    ) -> LabelActor:
        if not self._resolve_label(issue, name, required=False):
            return LabelActor(added=False, by_human=False)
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
            actor_name=str(
                actor.get("name") or (latest.get("botActor") or {}).get("name") or ""
            ),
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

    def add_label(self, issue: TrackerIssue, name: str) -> None:
        label_id = self._resolve_label(issue, name, required=True)
        try:
            self._mutate(
                ADD_LABEL_MUTATION,
                {"id": issue.id, "labelId": label_id},
                "issueAddLabel",
            )
        except LinearTrackerError:
            self._labels = None
            self._resolve_label(issue, name, required=True, refresh=False)
            raise

    def remove_label(self, issue: TrackerIssue, name: str) -> None:
        label_id = self._resolve_label(issue, name, required=True)
        try:
            self._mutate(
                REMOVE_LABEL_MUTATION,
                {"id": issue.id, "labelId": label_id},
                "issueRemoveLabel",
            )
        except LinearTrackerError as exc:
            if "label not on issue" in getattr(exc, "first_message", str(exc)).lower():
                return
            self._labels = None
            self._resolve_label(issue, name, required=True, refresh=False)
            raise

    def comment(self, issue: TrackerIssue, body: str) -> TrackerComment:
        original = body
        try:
            content = body.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise LinearTrackerError("Linear file content is not UTF-8") from exc
        if len(body.encode("utf-16-le", "surrogatepass")) // 2 > (
            COMMENT_LIMIT - COMMENT_SAFETY_MARGIN
        ):
            viewer_id, nodes = self._issue_connection(
                COMMENTS_QUERY, issue.id, "comments"
            )
            number = 1 + sum(
                1 for node in nodes
                if str((node.get("user") or {}).get("id") or "") == viewer_id
                and viewer_id
                and FILE_NOTICE.fullmatch(str(node.get("body") or "").rstrip())
            )
            title = body.split("\n", 1)[0]
            stamp = datetime.fromtimestamp(self.now_fn(), UTC).strftime("%Y%m%dT%H%MZ")
            filename = f"{issue.key}-file-{number}-{_short_name(title)}-{stamp}.txt"
            try:
                data = self._client.execute(
                    FILE_UPLOAD_MUTATION,
                    {
                        "contentType": "text/plain",
                        "filename": filename,
                        "size": len(content),
                    },
                )
            except httpx.HTTPError as exc:
                raise LinearTrackerError("Linear fileUpload failed") from exc
            payload = data.get("fileUpload")
            if not isinstance(payload, dict):
                raise LinearTrackerError("Linear fileUpload failed")
            upload = payload.get("uploadFile")
            if (
                not payload.get("success")
                or not isinstance(upload, dict)
                or not isinstance(upload.get("uploadUrl"), str)
                or not upload["uploadUrl"]
                or not isinstance(upload.get("assetUrl"), str)
                or not upload["assetUrl"]
            ):
                raise LinearTrackerError("Linear fileUpload failed")
            notice = file_comment(title, number, upload["assetUrl"])
            if (
                not FILE_URL.fullmatch(upload["assetUrl"])
                or len(notice.encode("utf-16-le")) // 2
                > COMMENT_LIMIT - COMMENT_SAFETY_MARGIN
            ):
                raise LinearTrackerError("Linear fileUpload returned an invalid asset URL")
            headers = httpx.Headers(
                {
                    "Content-Type": "text/plain",
                    "Cache-Control": "public, max-age=31536000",
                }
            )
            returned_headers = upload.get("headers", [])
            if not isinstance(returned_headers, list):
                raise LinearTrackerError("Linear fileUpload returned invalid headers")
            for item in returned_headers:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("key"), str)
                    or not isinstance(item.get("value"), str)
                ):
                    raise LinearTrackerError("Linear fileUpload returned invalid headers")
                headers[item["key"]] = item["value"]
            self._client.upload(upload["uploadUrl"], content, dict(headers))
            body = notice
        data = self._client.execute(
            COMMENT_MUTATION, {"input": {"issueId": issue.id, "body": body}}
        )
        payload = data.get("commentCreate") or {}
        comment = payload.get("comment") or {}
        if not payload.get("success"):
            raise LinearTrackerError("Linear commentCreate failed")
        return TrackerComment(
            id=str(comment.get("id") or ""),
            body=original,
            author="",
            from_workflow=True,
            created_at=str(comment.get("createdAt") or ""),
        )

    def set_status(self, issue: TrackerIssue, name: str) -> str:
        data = self._client.execute(TEAM_STATES_QUERY, {"id": issue.team_id})
        states = (((data.get("team") or {}).get("states")) or {}).get("nodes") or []
        state = next((state for state in states if state.get("name") == name), None)
        if state is None:
            raise LinearTrackerError(
                f"team {issue.team_key or issue.team_id} has no {name!r} state"
            )
        self._mutate(
            ISSUE_STATE_MUTATION,
            {"id": issue.id, "stateId": state["id"]},
            "issueUpdate",
        )
        return name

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

    def _resolve_label(
        self, issue: TrackerIssue, name: str, *, required: bool, refresh: bool = True
    ) -> str:
        for attempt in range(2 if refresh else 1):
            entries = self._label_entries(name)
            for team_id in (issue.team_id, ""):
                match = next((e for e in entries if e["team_id"] == team_id), None)
                if match:
                    return str(match["id"])
            if attempt == 0 and refresh:
                self._labels = None
        if required:
            raise MissingLabelError(issue.team_key, name)
        return ""
