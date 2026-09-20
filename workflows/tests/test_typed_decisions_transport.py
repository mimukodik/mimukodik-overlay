"""Transport behaviour of the TypeSafe backend, with no socket involved."""

from __future__ import annotations

import json
import threading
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


def backend(**kwargs: Any) -> td.TypeSafeBackend:
    """A backend that does not pace, so a test can assert on retry sleeps alone."""
    kwargs.setdefault("min_request_interval_s", 0)
    return td.TypeSafeBackend(**kwargs)


def test_sends_the_documented_request() -> None:
    FakeConnection.script = [FakeResponse(200, BODY)]

    payload, attempts = backend().run({"message": "hi"}, QUESTIONS)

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

    _payload, attempts = backend().run({"n": 1}, QUESTIONS)

    assert attempts == 2
    assert slept == [2.0]


def test_gives_up_after_the_attempt_limit() -> None:
    FakeConnection.script = [FakeResponse(503, b"down") for _ in range(td.MAX_ATTEMPTS)]

    with pytest.raises(td.DecisionUnavailable, match="503"):
        backend().run({"n": 1}, QUESTIONS)

    assert len(FakeConnection.instances[0].requests) == td.MAX_ATTEMPTS


def test_does_not_retry_a_client_error() -> None:
    FakeConnection.script = [FakeResponse(401, b"bad key"), FakeResponse(200, BODY)]

    with pytest.raises(td.DecisionUnavailable, match="401"):
        backend().run({"n": 1}, QUESTIONS)

    assert len(FakeConnection.instances[0].requests) == 1


def test_redials_after_the_far_end_drops_a_pooled_connection() -> None:
    FakeConnection.script = [ConnectionResetError("connection reset"), FakeResponse(200, BODY)]

    _payload, attempts = backend().run({"n": 1}, QUESTIONS)

    assert attempts == 2
    assert len(FakeConnection.instances) == 2
    assert FakeConnection.instances[0].closed is True


def test_a_non_json_body_is_malformed_not_a_retry() -> None:
    FakeConnection.script = [FakeResponse(200, b"<html>maintenance</html>")]

    with pytest.raises(td.DecisionMalformed):
        backend().run({"n": 1}, QUESTIONS)


def test_an_oversized_state_is_refused_before_it_is_sent() -> None:
    with pytest.raises(td.StateTooLarge):
        backend().run({"diff": "x" * (td.MAX_STATE_CHARS + 1)}, QUESTIONS)

    assert FakeConnection.instances == []


def test_a_missing_key_is_refused_at_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    with pytest.raises(ValueError, match="TYPESAFE_API_KEY"):
        td.TypeSafeBackend()


def test_a_failure_reports_the_attempts_it_actually_spent() -> None:
    FakeConnection.script = [FakeResponse(401, b"bad key")]

    with pytest.raises(td.DecisionUnavailable) as caught:
        backend().run({"n": 1}, QUESTIONS)

    # Not MAX_ATTEMPTS: a 401 is never retried, and a record that claimed three
    # attempts would misread as "we tried hard and it still failed".
    assert caught.value.attempts == 1


def test_an_exhausted_retry_reports_the_limit() -> None:
    FakeConnection.script = [FakeResponse(503, b"down") for _ in range(td.MAX_ATTEMPTS)]

    with pytest.raises(td.DecisionUnavailable) as caught:
        backend().run({"n": 1}, QUESTIONS)

    assert caught.value.attempts == td.MAX_ATTEMPTS


def test_paces_requests_so_the_rate_is_bounded_not_just_the_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slept: list[float] = []
    monkeypatch.setattr(td.time, "sleep", slept.append)
    FakeConnection.script = [FakeResponse(200, BODY), FakeResponse(200, BODY)]
    paced = td.TypeSafeBackend(min_request_interval_s=0.25)

    paced.run({"n": 1}, QUESTIONS)
    paced.run({"n": 2}, QUESTIONS)

    # Bounding threads does not bound the rate: a warm call returns in ~300 ms,
    # so four workers would issue ~13 requests a second. Pin the interval, not
    # merely that something slept.
    assert slept and slept[-1] >= 0.2


def test_gives_up_when_the_server_asks_for_longer_than_we_wait() -> None:
    FakeConnection.script = [
        FakeResponse(429, b"slow down", {"retry-after": str(int(td.MAX_RETRY_AFTER_S) + 60)}),
        FakeResponse(200, BODY),
    ]

    with pytest.raises(td.DecisionUnavailable, match="429"):
        backend().run({"n": 1}, QUESTIONS)

    # Retrying earlier than the server asked spends an attempt on a refusal.
    assert len(FakeConnection.instances[0].requests) == 1


def test_understands_an_http_date_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(td.time, "sleep", slept.append)
    soon = td.email.utils.format_datetime(td.datetime.fromtimestamp(td.time.time() + 5, td.UTC))
    FakeConnection.script = [
        FakeResponse(429, b"slow down", {"retry-after": soon}),
        FakeResponse(200, BODY),
    ]

    _payload, attempts = backend().run({"n": 1}, QUESTIONS)

    assert attempts == 2
    # Tight enough to fail against jittered backoff, which would sleep <= 0.5s.
    assert 4 <= slept[0] <= 5.5


def test_close_closes_connections_opened_on_other_threads() -> None:
    FakeConnection.script = [FakeResponse(200, BODY) for _ in range(6)]
    shared = backend()
    qs = td.QuestionSet(name="q", version="1", questions=QUESTIONS)
    # A pool spawns threads lazily, so one worker usually drains a fake-transport
    # batch before a second exists. Hold each call until both threads are in
    # flight, so this tests close() rather than the scheduler.
    both = threading.Barrier(2, timeout=5)
    original = shared._connection

    def gated() -> Any:
        both.wait()
        return original()

    shared._connection = gated  # type: ignore[method-assign]
    td.ask_many(qs, shared, [(f"r{n}", {"n": n}) for n in range(2)], workers=2)
    shared._connection = original  # type: ignore[method-assign]

    assert len(FakeConnection.instances) == 2
    shared.close()
    assert all(c.closed for c in FakeConnection.instances)


def _batches(*, executor: object | None, batches: int = 3, workers: int = 2) -> int:
    FakeConnection.instances = []
    FakeConnection.script = [FakeResponse(200, BODY) for _ in range(batches * 4)]
    shared = backend()
    qs = td.QuestionSet(name="q", version="1", questions=QUESTIONS)
    for b in range(batches):
        td.ask_many(
            qs,
            shared,
            [(f"{b}-{n}", {"n": n}) for n in range(2)],
            workers=workers,
            executor=executor,  # type: ignore[arg-type]
        )
    return len(FakeConnection.instances)


def test_one_executor_keeps_connections_warm_across_batches() -> None:
    with td.ThreadPoolExecutor(max_workers=2) as pool:
        shared_pool = _batches(executor=pool)
    fresh_pools = _batches(executor=None)

    # Connections are per thread, so a shared pool never exceeds its worker
    # count however many batches run through it.
    assert shared_pool <= 2
    # A fresh pool per batch means fresh threads, so each batch re-pays the
    # handshake the module exists to avoid.
    assert fresh_pools > shared_pool


def test_a_state_that_is_not_json_is_refused_before_it_is_sent() -> None:
    with pytest.raises(td.StateNotSerializable):
        backend().run({"when": {1, 2, 3}}, QUESTIONS)

    assert FakeConnection.instances == []


def test_a_dropped_connection_is_no_longer_tracked_for_close() -> None:
    FakeConnection.script = [ConnectionResetError("reset"), FakeResponse(200, BODY)]
    shared = backend()

    shared.run({"n": 1}, QUESTIONS)
    shared.close()

    # Two connections were dialled; both must end closed, including the one the
    # retry abandoned. A close() that walked a stale list would miss the live one.
    assert len(FakeConnection.instances) == 2
    assert all(c.closed for c in FakeConnection.instances)
