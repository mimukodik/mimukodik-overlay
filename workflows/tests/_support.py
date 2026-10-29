from __future__ import annotations

import types
from collections.abc import Iterable
from typing import Any


def origin(
    resource: str | None = "clips:recording:recording-1",
    *,
    app: str = "clips",
) -> dict[str, Any]:
    return {
        "app": app,
        "resource": resource,
        "requester": "user-auth-1",
        "owner_context": "team-team-1",
    }


def response(text: str, *, input_tokens: int = 11, output_tokens: int = 7) -> Any:
    return types.SimpleNamespace(
        status="completed",
        output_text=text,
        usage=types.SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        ),
    )


class FakeResponses:
    def __init__(self, outcomes: Iterable[Any]):
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes: Iterable[Any]):
        self.responses = FakeResponses(outcomes)


class FakeContext:
    workflow_name = "mi_issue_forge"

    def __init__(self) -> None:
        self.steps: list[str] = []
        self.logs: list[tuple[str, dict[str, Any]]] = []

    async def step(self, name: str, fn: Any) -> Any:
        self.steps.append(name)
        return await fn()

    def log(self, event: str, **fields: Any) -> None:
        self.logs.append((event, fields))


class StatusError(RuntimeError):
    def __init__(self, status_code: int):
        super().__init__(f"status {status_code}")
        self.status_code = status_code
