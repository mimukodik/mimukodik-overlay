"""Transport behaviour of the TypeSafe backend, with no socket involved."""

from __future__ import annotations

import json
from typing import Any

import pytest
import typed_decisions as td

QUESTIONS = {"urgent": td.Noul(instructions="Does this need attention now?")}
BODY = {
    "model": "jev-1.13.0",
    "answers": {"urgent": {"type": "noul", "noul": 0.99}},
    "usage": {"input_tokens": 12, "output_tokens": 3},
}


class FakeResponse:
    def __init__(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
        self.status = status
        self._body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self._headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def getheader(self, name: str) -> str | None:
        return self._headers.get(name.lower())


class FakeConnection:
    """One scripted response per request; records how often it was dialled."""

    instances: list["FakeConnection"] = []

    def __init__(self, host: str, timeout: float | None = None) -> None:
        self.host = host
        self.timeout = timeout
        self.requests: list[dict[str, Any]] = []
        self.closed = False
        FakeConnection.instances.append(self)

    script: list[Any] = []

    def request(self, method: str, path: str, body: str, headers: dict[str, str]) -> None:
        self.requests.append({"method": method, "path": path, "body": body, "headers": headers})

    def getresponse(self) -> FakeResponse:
        item = FakeConnection.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def _fake_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeConnection.instances = []
    FakeConnection.script = []
    monkeypatch.setattr(td.http.client, "HTTPSConnection", FakeConnection)
    monkeypatch.setattr(td.time, "sleep", lambda _seconds: None)
    monkeypatch.setenv("TYPESAFE_API_KEY", "not-a-real-key")


def test_sends_the_documented_request() -> None:
    FakeConnection.script = [FakeResponse(200, BODY)]

    payload, attempts = td.TypeSafeBackend().run({"message": "hi"}, QUESTIONS)

    assert attempts == 1
    assert payload["model"] == "jev-1.13.0"
    sent = FakeConnection.instances[0].requests[0]
    assert sent["path"] == "/v1/systemone"
    assert sent["headers"]["Authorization"] == "Bearer not-a-real-key"
    body = json.loads(sent["body"])
    assert body["model"] == "jev-latest"
    assert body["state"] == {"message": "hi"}
    assert body["questions"]["urgent"]["type"] == "noul"


def test_reuses_one_connection_across_calls() -> None:
    FakeConnection.script = [FakeResponse(200, BODY), FakeResponse(200, BODY)]
    backend = td.TypeSafeBackend()

    backend.run({"n": 1}, QUESTIONS)
    backend.run({"n": 2}, QUESTIONS)

    assert len(FakeConnection.instances) == 1
    assert len(FakeConnection.instances[0].requests) == 2


def test_retries_a_429_and_honours_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(td.time, "sleep", slept.append)
    FakeConnection.script = [
        FakeResponse(429, b"slow down", {"retry-after": "2"}),
        FakeResponse(200, BODY),
    ]

    _payload, attempts = td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    assert attempts == 2
    assert slept == [2.0]


def test_gives_up_after_the_attempt_limit() -> None:
    FakeConnection.script = [FakeResponse(503, b"down") for _ in range(td.MAX_ATTEMPTS)]

    with pytest.raises(td.DecisionUnavailable, match="503"):
        td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    assert len(FakeConnection.instances[0].requests) == td.MAX_ATTEMPTS


def test_does_not_retry_a_client_error() -> None:
    FakeConnection.script = [FakeResponse(401, b"bad key"), FakeResponse(200, BODY)]

    with pytest.raises(td.DecisionUnavailable, match="401"):
        td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    assert len(FakeConnection.instances[0].requests) == 1


def test_redials_after_the_far_end_drops_a_pooled_connection() -> None:
    FakeConnection.script = [ConnectionResetError("connection reset"), FakeResponse(200, BODY)]

    _payload, attempts = td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    assert attempts == 2
    assert len(FakeConnection.instances) == 2
    assert FakeConnection.instances[0].closed is True


def test_a_non_json_body_is_malformed_not_a_retry() -> None:
    FakeConnection.script = [FakeResponse(200, b"<html>maintenance</html>")]

    with pytest.raises(td.DecisionMalformed):
        td.TypeSafeBackend().run({"n": 1}, QUESTIONS)


def test_an_oversized_state_is_refused_before_it_is_sent() -> None:
    with pytest.raises(td.StateTooLarge):
        td.TypeSafeBackend().run({"diff": "x" * (td.MAX_STATE_CHARS + 1)}, QUESTIONS)

    assert FakeConnection.instances == []


def test_a_missing_key_is_refused_at_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    with pytest.raises(ValueError, match="TYPESAFE_API_KEY"):
        td.TypeSafeBackend()


def test_a_failure_reports_the_attempts_it_actually_spent() -> None:
    FakeConnection.script = [FakeResponse(401, b"bad key")]

    with pytest.raises(td.DecisionUnavailable) as caught:
        td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    # Not MAX_ATTEMPTS: a 401 is never retried, and a record that claimed three
    # attempts would misread as "we tried hard and it still failed".
    assert caught.value.attempts == 1


def test_an_exhausted_retry_reports_the_limit() -> None:
    FakeConnection.script = [FakeResponse(503, b"down") for _ in range(td.MAX_ATTEMPTS)]

    with pytest.raises(td.DecisionUnavailable) as caught:
        td.TypeSafeBackend().run({"n": 1}, QUESTIONS)

    assert caught.value.attempts == td.MAX_ATTEMPTS
