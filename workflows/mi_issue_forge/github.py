"""Minimal GitHub REST client for the mi-issue-forge workflow host.

The workflow host (not the agent) opens pull requests, reads CI, re-runs failed
jobs, updates and merges branches, and closes the pull requests and deletes
the branches of earlier runs. Authentication uses the SDK placeholder `GITHUB_TOKEN`:
iron-proxy swaps it for the real token granted to the workflow principal on
requests to api.github.com. Nothing here ever posts a comment or review.
"""

from __future__ import annotations

from typing import Any

import httpx

GITHUB_API_URL = "https://api.github.com"
MAX_PAGES = 30
FAILED_RUN_CONCLUSIONS = frozenset(
    {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}
)


class GitHubError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status


def _run_order(run: dict[str, Any]) -> int:
    return int(run.get("run_number") or 0) * 1000 + int(run.get("run_attempt") or 0)


def split_repo(full_name: str) -> tuple[str, str]:
    owner, _, repo = full_name.strip().partition("/")
    if not owner or not repo or "/" in repo:
        raise ValueError(f"repository must look like owner/name, got {full_name!r}")
    return owner, repo


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        *,
        api_url: str = GITHUB_API_URL,
        http_client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        if token is None:
            from centaur_sdk import secret

            token = secret("GITHUB_TOKEN", "GITHUB_TOKEN")
        self._http = http_client or httpx.Client(
            base_url=api_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "mi-issue-forge-workflow",
            },
            timeout=timeout,
        )

    # -- low level -----------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        response = self._http.request(method, path, **kwargs)
        if response.status_code >= 400:
            message = response.text
            try:
                body = response.json()
                if isinstance(body, dict) and body.get("message"):
                    message = f"{body['message']}\n{response.text}"
            except ValueError:
                pass
            raise GitHubError(response.status_code, message)
        return response

    def _paged(
        self, path: str, *, key: str | None = None, params: dict[str, Any] | None = None
    ) -> list[Any]:
        items: list[Any] = []
        query = {"per_page": 100, **(params or {})}
        for page in range(1, MAX_PAGES + 1):
            response = self._request("GET", path, params={**query, "page": page})
            body = response.json()
            batch = body.get(key, []) if key else body
            if not isinstance(batch, list):
                break
            items.extend(batch)
            if len(batch) < query["per_page"]:
                break
        return items

    # -- repositories --------------------------------------------------------

    def repo(self, full_name: str) -> dict[str, Any]:
        owner, name = split_repo(full_name)
        body = self._request("GET", f"/repos/{owner}/{name}").json()
        return {
            "full_name": str(body.get("full_name") or full_name),
            "default_branch": str(body.get("default_branch") or "main"),
            "private": bool(body.get("private")),
            "can_push": bool((body.get("permissions") or {}).get("push", True)),
        }

    def branch_head(self, full_name: str, branch: str) -> str | None:
        owner, name = split_repo(full_name)
        try:
            body = self._request(
                "GET", f"/repos/{owner}/{name}/git/ref/heads/{branch}"
            ).json()
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        return str((body.get("object") or {}).get("sha") or "") or None

    def delete_branch(self, full_name: str, branch: str) -> bool:
        owner, name = split_repo(full_name)
        try:
            self._request("DELETE", f"/repos/{owner}/{name}/git/refs/heads/{branch}")
        except GitHubError as exc:
            if exc.status in (404, 422):
                return False
            raise
        return True

    # -- pull requests -------------------------------------------------------

    @staticmethod
    def _pull_summary(body: dict[str, Any]) -> dict[str, Any]:
        head = body.get("head") or {}
        base = body.get("base") or {}
        return {
            "number": int(body.get("number") or 0),
            "url": str(body.get("html_url") or ""),
            "state": str(body.get("state") or ""),
            "merged": bool(body.get("merged")),
            "merged_by": str((body.get("merged_by") or {}).get("login") or ""),
            "draft": bool(body.get("draft")),
            "mergeable": body.get("mergeable"),
            "mergeable_state": str(body.get("mergeable_state") or "unknown"),
            "head_ref": str(head.get("ref") or ""),
            "head_sha": str(head.get("sha") or ""),
            "base_ref": str(base.get("ref") or ""),
            "changed_lines": int(body.get("additions") or 0)
            + int(body.get("deletions") or 0),
        }

    def find_open_pull(self, full_name: str, branch: str) -> dict[str, Any] | None:
        owner, name = split_repo(full_name)
        pulls = self._request(
            "GET",
            f"/repos/{owner}/{name}/pulls",
            params={"head": f"{owner}:{branch}", "state": "open", "per_page": 10},
        ).json()
        if isinstance(pulls, list) and pulls:
            return self._pull_summary(pulls[0])
        return None

    def any_pull_exists(self, full_name: str, branch: str) -> bool:
        """Whether a pull request of any state (open, closed or merged) exists."""
        owner, name = split_repo(full_name)
        pulls = self._request(
            "GET",
            f"/repos/{owner}/{name}/pulls",
            params={"head": f"{owner}:{branch}", "state": "all", "per_page": 1},
        ).json()
        return isinstance(pulls, list) and bool(pulls)

    def create_pull(
        self, full_name: str, *, head: str, base: str, title: str, body: str
    ) -> dict[str, Any]:
        existing = self.find_open_pull(full_name, head)
        if existing:
            return existing
        owner, name = split_repo(full_name)
        created = self._request(
            "POST",
            f"/repos/{owner}/{name}/pulls",
            json={
                "head": head,
                "base": base,
                "title": title,
                "body": body,
                "draft": False,
            },
        ).json()
        return self._pull_summary(created)

    def pull(self, full_name: str, number: int) -> dict[str, Any]:
        owner, name = split_repo(full_name)
        return self._pull_summary(
            self._request("GET", f"/repos/{owner}/{name}/pulls/{number}").json()
        )

    def close_pull(self, full_name: str, number: int) -> dict[str, Any]:
        """Close a pull request without commenting on it."""
        owner, name = split_repo(full_name)
        return self._pull_summary(
            self._request(
                "PATCH",
                f"/repos/{owner}/{name}/pulls/{number}",
                json={"state": "closed"},
            ).json()
        )

    def pull_files(self, full_name: str, number: int) -> list[dict[str, Any]]:
        owner, name = split_repo(full_name)
        files = self._paged(f"/repos/{owner}/{name}/pulls/{number}/files")
        return [
            {
                "filename": str(f.get("filename") or ""),
                "previous_filename": str(f.get("previous_filename") or ""),
                "status": str(f.get("status") or ""),
                "additions": int(f.get("additions") or 0),
                "deletions": int(f.get("deletions") or 0),
            }
            for f in files
        ]

    def compare(self, full_name: str, base: str, head: str) -> list[dict[str, str]]:
        """Commits in `head` that are not in `base` (oldest first): sha, subject
        and committer e-mail."""
        owner, name = split_repo(full_name)
        body = self._request(
            "GET", f"/repos/{owner}/{name}/compare/{base}...{head}"
        ).json()
        return [
            {
                "sha": str(c.get("sha") or ""),
                "subject": str((c.get("commit") or {}).get("message") or "").split(
                    "\n"
                )[0],
                "committer_email": str(
                    ((c.get("commit") or {}).get("committer") or {}).get("email") or ""
                ),
            }
            for c in body.get("commits") or []
        ]

    def update_branch(
        self, full_name: str, number: int, expected_head_sha: str
    ) -> bool:
        owner, name = split_repo(full_name)
        try:
            self._request(
                "PUT",
                f"/repos/{owner}/{name}/pulls/{number}/update-branch",
                json={"expected_head_sha": expected_head_sha},
            )
        except GitHubError as exc:
            if exc.status == 422:
                return False
            raise
        return True

    def merge_pull(
        self,
        full_name: str,
        number: int,
        *,
        sha: str,
        method: str,
        title: str,
        message: str,
    ) -> dict[str, Any]:
        owner, name = split_repo(full_name)
        try:
            body = self._request(
                "PUT",
                f"/repos/{owner}/{name}/pulls/{number}/merge",
                json={
                    "sha": sha,
                    "merge_method": method,
                    "commit_title": title,
                    "commit_message": message,
                },
            ).json()
        except GitHubError as exc:
            # 405: not mergeable; 409: head moved since `sha`.
            if exc.status in (405, 409):
                return {"merged": False, "status": exc.status, "message": str(exc)}
            raise
        result = {"merged": bool(body.get("merged")), "sha": str(body.get("sha") or "")}
        if not result["merged"]:
            result["message"] = str(body.get("message") or "")
        return result

    # -- CI ------------------------------------------------------------------

    def check_runs(self, full_name: str, sha: str) -> list[dict[str, Any]]:
        """Latest check runs of a commit.

        The forge calls GitHub with a GitHub App installation token, which can
        read the checks. A 403 here means the App has no Checks permission;
        then the newest GitHub Actions run of each workflow stands in for the
        checks.
        """
        owner, name = split_repo(full_name)
        try:
            runs = self._paged(
                f"/repos/{owner}/{name}/commits/{sha}/check-runs",
                key="check_runs",
                params={"filter": "latest"},
            )
        except GitHubError as exc:
            if exc.status != 403:
                raise
            return self.actions_runs(full_name, sha)
        return [
            {
                "id": int(r.get("id") or 0),
                "app": str((r.get("app") or {}).get("slug") or ""),
                "name": str(r.get("name") or ""),
                "status": str(r.get("status") or ""),
                "conclusion": str(r.get("conclusion") or ""),
            }
            for r in runs
        ]

    def _newest_runs(self, full_name: str, sha: str) -> list[dict[str, Any]]:
        """Newest GitHub Actions run per workflow for a commit (raw API rows)."""
        owner, name = split_repo(full_name)
        runs = self._paged(
            f"/repos/{owner}/{name}/actions/runs",
            key="workflow_runs",
            params={"head_sha": sha},
        )
        newest: dict[str, dict[str, Any]] = {}
        for run in runs:
            workflow = str(run.get("workflow_id") or run.get("name") or "")
            current = newest.get(workflow)
            if current is None or _run_order(run) > _run_order(current):
                newest[workflow] = run
        return list(newest.values())

    def actions_runs(self, full_name: str, sha: str) -> list[dict[str, Any]]:
        """Newest GitHub Actions run per workflow for a commit, shaped like check runs."""
        return [
            {
                "id": int(r.get("id") or 0),
                "attempt": int(r.get("run_attempt") or 0),
                "app": "github-actions",
                "name": str(r.get("name") or ""),
                "status": str(r.get("status") or ""),
                "conclusion": str(r.get("conclusion") or ""),
            }
            for r in self._newest_runs(full_name, sha)
        ]

    def failed_runs(self, full_name: str, sha: str) -> list[dict[str, Any]]:
        """Failed GitHub Actions runs of a commit: name, id and link."""
        return [
            {
                "id": int(r.get("id") or 0),
                "name": str(r.get("name") or ""),
                "url": str(r.get("html_url") or ""),
            }
            for r in self._newest_runs(full_name, sha)
            if str(r.get("conclusion") or "").lower() in FAILED_RUN_CONCLUSIONS
        ]

    def rerun_failed_jobs(self, full_name: str, sha: str) -> list[str]:
        """Re-run the failed jobs of every failed Actions run of a commit.

        Needs the GitHub App's "Actions: write" permission.
        """
        owner, name = split_repo(full_name)
        names = []
        for run in self.failed_runs(full_name, sha):
            self._request(
                "POST",
                f"/repos/{owner}/{name}/actions/runs/{run['id']}/rerun-failed-jobs",
            )
            names.append(run["name"])
        return names

    def statuses(self, full_name: str, sha: str) -> list[dict[str, Any]]:
        owner, name = split_repo(full_name)
        body = self._request(
            "GET", f"/repos/{owner}/{name}/commits/{sha}/status"
        ).json()
        return [
            {"context": str(s.get("context") or ""), "state": str(s.get("state") or "")}
            for s in body.get("statuses") or []
        ]
