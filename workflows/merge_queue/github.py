"""Repository-scoped GitHub transport; no automatic write retries."""

from urllib.parse import unquote
import httpx

REPO = "mimukodik/agent-native"
ROOT = f"/repos/{REPO}"
METHODS = {"GET", "POST", "PATCH", "PUT", "DELETE"}
FAMILIES = ("/pulls", "/git", "/actions/runs", "/commits", "/statuses", "/compare")


class GitHubError(RuntimeError):
    def __init__(self, status, message, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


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
            delay = response.headers.get("retry-after", "")
            retry_after = None
            if response.status_code == 429 or (
                response.status_code == 403
                and (
                    delay
                    or response.headers.get("x-ratelimit-remaining") == "0"
                    or "secondary rate limit" in response.text.lower()
                )
            ):
                retry_after = max(60, int(delay)) if delay.isascii() and delay.isdigit() else 60
            raise GitHubError(response.status_code, response.text, retry_after)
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

    def jobs(self, run, attempt):
        params = {"filter": "all"} if attempt else {}
        return [
            job
            for job in self.pages(f"/actions/runs/{run}/jobs", "jobs", **params)
            if (not attempt or job.get("run_attempt") == attempt)
            and job["status"] == "completed"
            and job["conclusion"] not in {"success", "neutral", "skipped", "cancelled"}
        ]

    def runs(self, sha, train=False):
        params = {"head_sha": sha}
        if train:
            params["event"] = "pull_request"
        return [
            r
            for r in self.pages("/actions/runs", "workflow_runs", **params)
            if r["head_sha"] == sha and (not train or r["event"] == "pull_request")
        ]
