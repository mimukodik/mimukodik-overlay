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

    def _page_batches(self, path, key=None, **params):
        for page in range(1, 101):
            data = self.request(
                "GET", ROOT + path, params={**params, "per_page": 100, "page": page}
            )
            batch = data[key] if key else data
            if not isinstance(batch, list):
                raise ValueError("GitHub list response required")
            yield batch
            if len(batch) < 100:
                return
        raise ValueError("GitHub pagination limit reached")

    def pages(self, path, key=None, **params):
        return [item for batch in self._page_batches(path, key, **params) for item in batch]

    def pull(self, pr):
        return self.request("GET", f"{ROOT}/pulls/{pr}")

    def review_snapshot(self, pr):
        """Read both review page sequences around the PR details, with one re-read."""
        def pages():
            return list(self._page_batches(f"/pulls/{pr}/reviews"))

        def fields(review):
            return (
                review.get("id"),
                review["state"],
                review.get("commit_id"),
                (review.get("user") or {}).get("login"),
                review.get("submitted_at"),
            )

        def signature(batches):
            return [[fields(review) for review in batch] for batch in batches]

        before = signature(pages())
        pull = self.pull(pr)
        after = pages()
        if before != signature(after):
            return pull, None
        return pull, [review for batch in after for review in batch]

    def runs(self, sha, train=False):
        params = {"head_sha": sha}
        if train:
            params["event"] = "pull_request"
        return [
            r
            for r in self.pages("/actions/runs", "workflow_runs", **params)
            if r["head_sha"] == sha and (not train or r["event"] == "pull_request")
        ]
