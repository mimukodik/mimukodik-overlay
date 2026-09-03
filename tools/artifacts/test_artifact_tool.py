from pathlib import Path

import artifact_tool
import httpx
import pytest


def test_health_uses_brokered_request_without_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARTIFACTS_BASE_URL", "https://artifacts.mimukodik.hu")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("authorization") is None
        assert request.url.path == "/-/list"
        return httpx.Response(200, json={"count": 0, "objects": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        artifact_tool.health(client)


def test_publish_html_uses_index_and_returns_stable_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ARTIFACTS_BASE_URL", "https://artifacts.mimukodik.hu")
    source = tmp_path / "recap.html"
    source.write_text("<h1>Recap</h1>", encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repo-pr-7-recap/index.html"
        assert request.headers.get("authorization") is None
        return httpx.Response(200, json={"key": "repo-pr-7-recap/index.html"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = artifact_tool.publish(source, "repo-pr-7-recap", client)

    assert result == "https://artifacts.mimukodik.hu/repo-pr-7-recap/"


def test_rejects_unbrokered_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTIFACTS_BASE_URL", "https://example.com")
    with pytest.raises(ValueError, match="must be exactly"):
        artifact_tool.base_url()
