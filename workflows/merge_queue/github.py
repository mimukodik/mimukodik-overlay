"""Repository-scoped GitHub transport; no automatic write retries."""

from urllib.parse import unquote
import httpx

REPO = "mimukodik/agent-native"
ROOT = f"/repos/{REPO}"
METHODS = {"GET", "POST", "PATCH", "PUT", "DELETE"}
FAMILIES = ("/pulls", "/git", "/actions/runs", "/commits", "/statuses", "/compare")


class GitHubError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class GitHub:
    def __init__(self, http=None):
        self.http = http or httpx.Client(
            base_url="https://api.github.com",
            timeout=30,
            follow_redirects=False,
            headers={
                "Authorization": "Bearer GITHUB_TOKEN",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

    def request(self, method, path, **kwargs):
        method = method.upper()
        decoded = unquote(path)
        suffix = path[len(ROOT) :] if path.startswith(ROOT) else None
        allowed = (path == ROOT and method == "GET") or (
            method in METHODS
            and suffix is not None
            and (
                suffix == "/merges"
                or any(
                    suffix == base or suffix.startswith(base + "/") for base in FAMILIES
                )
            )
        )
        if (
            not allowed
            or decoded != path
            or any(p in {".", ".."} for p in path.split("/"))
            or "?" in path
            or "#" in path
            or "\\" in path
        ):
            raise ValueError(f"GitHub path refused: {method} {path}")
        try:
            response = self.http.request(method, path, **kwargs)
        except httpx.TransportError as exc:
            raise GitHubError(0, str(exc)) from exc
        if not 200 <= response.status_code < 300:
            raise GitHubError(response.status_code, response.text)
        return response.json() if response.content else None

    def pages(self, path, key=None, **params):
        items = []
        for page in range(1, 101):
            data = self.request(
                "GET", ROOT + path, params={**params, "per_page": 100, "page": page}
            )
            batch = data[key] if key else data
            if not isinstance(batch, list):
                raise ValueError("GitHub list response required")
            items.extend(batch)
            if len(batch) < 100:
                return items
        raise ValueError("GitHub pagination limit reached")

    def pull(self, pr):
        return self.request("GET", f"{ROOT}/pulls/{pr}")

    def review_block(self, pr, sha):
        try:
            reviews = self.pages(f"/pulls/{pr}/reviews")
        except GitHubError as exc:
            cause = f"HTTP {exc.status}" if exc.status else "transport error"
            return f"GitHub review check unavailable ({cause})"
        except ValueError:
            return "GitHub review list incomplete or invalid"

        blockers = {}
        # GitHub returns reviews oldest first. Dismissal changes the state of
        # the dismissed review in place.
        for review in reviews:
            if not isinstance(review, dict):
                return "Invalid GitHub review"
            state = review.get("state")
            if state in ("COMMENTED", "PENDING", "DISMISSED"):
                continue
            commit = review.get("commit_id")
            if (
                state not in ("APPROVED", "CHANGES_REQUESTED")
                or not isinstance(commit, str)
                or not commit
            ):
                return "Invalid GitHub review decision"
            if commit != sha:
                continue
            user = review.get("user")
            if not isinstance(user, dict) or not isinstance(user.get("id"), int):
                return "GitHub review decision missing reviewer"
            if state == "APPROVED":
                blockers.pop(user["id"], None)
            else:
                login = user.get("login")
                blockers[user["id"]] = (
                    login if isinstance(login, str) and login else str(user["id"])
                )
        if blockers:
            return "CHANGES_REQUESTED on this head by " + ", ".join(
                sorted(blockers.values())
            )
        return None

    def runs(self, sha, train=False):
        params = {"head_sha": sha}
        if train:
            params["event"] = "pull_request"
        return [
            r
            for r in self.pages("/actions/runs", "workflow_runs", **params)
            if r["head_sha"] == sha and (not train or r["event"] == "pull_request")
        ]
