from __future__ import annotations

import asyncio
import types

import pytest

import muhely_small_tasks as shared
from _support import FakeClient, StatusError, origin, response


@pytest.mark.parametrize(
    ("transcript_length", "expected"),
    ((1, 1_024), (3_000, 1_512), (200_000, 32_000)),
)
def test_cleanup_output_budget_is_clamped(transcript_length: int, expected: int) -> None:
    assert shared.cleanup_max_output_tokens(transcript_length) == expected


def test_model_override_uses_trimmed_nonempty_value(monkeypatch) -> None:
    monkeypatch.setenv("MUHELY_SMALL_TASKS_MODEL", "  gpt-4o-mini  ")
    assert shared.model_id() == "gpt-4o-mini"
    monkeypatch.setenv("MUHELY_SMALL_TASKS_MODEL", "  ")
    assert shared.model_id() == shared.DEFAULT_MODEL


def test_client_supplies_neither_key_nor_base_url(monkeypatch) -> None:
    captured = {}

    def fake_openai(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(shared, "AsyncOpenAI", fake_openai)
    shared._client()

    assert captured == {"max_retries": 0}


@pytest.mark.parametrize("status_code", (429, 500))
def test_provider_retries_once_on_retryable_status(monkeypatch, status_code: int) -> None:
    fake_client = FakeClient([StatusError(status_code), response("Clean")])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)

    result = asyncio.run(
        shared.run_task(
            "cleanup",
            {"version": 1, "origin": origin(), "transcript": "Raw"},
        )
    )

    assert result["cleanedText"] == "Clean"
    assert len(fake_client.responses.calls) == 2


def test_provider_does_not_retry_400(monkeypatch) -> None:
    fake_client = FakeClient([StatusError(400)])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)

    with pytest.raises(StatusError, match="status 400"):
        asyncio.run(
            shared.run_task(
                "cleanup",
                {"version": 1, "origin": origin(), "transcript": "Raw"},
            )
        )

    assert len(fake_client.responses.calls) == 1


def test_provider_stops_after_one_retry(monkeypatch) -> None:
    fake_client = FakeClient([StatusError(503), StatusError(503)])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)

    with pytest.raises(StatusError, match="status 503"):
        asyncio.run(
            shared.run_task(
                "cleanup",
                {"version": 1, "origin": origin(), "transcript": "Raw"},
            )
        )

    assert len(fake_client.responses.calls) == 2


@pytest.mark.parametrize(
    ("params", "message"),
    (
        ({"version": 2, "origin": origin(), "transcript": "Raw"}, "version must be 1"),
        ({"version": True, "origin": origin(), "transcript": "Raw"}, "version must be 1"),
        ({"version": 1, "transcript": "Raw"}, "origin is required"),
        (
            {"version": 1, "origin": {**origin(), "app": "chat"}, "transcript": "Raw"},
            "origin.app must be a known app",
        ),
        (
            {
                "version": 1,
                "origin": {**origin(), "requester": "auth-1"},
                "transcript": "Raw",
            },
            "origin.requester is invalid",
        ),
        (
            {
                "version": 1,
                "origin": {**origin(), "owner_context": "org-1"},
                "transcript": "Raw",
            },
            "origin.owner_context is invalid",
        ),
        (
            {"version": 1, "origin": origin(), "transcript": "x" * 200_001},
            "transcript exceeds 200000 characters",
        ),
        (
            {"version": 1, "origin": origin(), "transcript": "Raw", "context": {}},
            "context must be a string",
        ),
    ),
)
def test_transcript_validation_failures(params, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        shared.validate_input("cleanup", params)


def test_plan_resource_is_valid() -> None:
    params = {
        "version": 1,
        "origin": origin("plan:plan:plan-1", app="plan"),
        "transcript": "Raw",
    }

    assert shared.validate_input("summary", params) == "Raw"


def test_invalid_summary_json_falls_back_to_raw_text() -> None:
    assert shared._shape_result(
        "summary",
        "```markdown\nPlain fallback summary.\n```",
        "model",
        {"input_tokens": 1, "output_tokens": 1},
    ) == {
        "version": 1,
        "task": "summary",
        "summaryMd": "Plain fallback summary.",
        "bullets": [],
        "actionItems": [],
        "model": "model",
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def test_incomplete_response_raises(monkeypatch) -> None:
    incomplete = types.SimpleNamespace(
        status="incomplete",
        output_text="partial",
        usage=types.SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    monkeypatch.setattr(shared, "_client", lambda: FakeClient([incomplete]))

    with pytest.raises(RuntimeError, match="model response was incomplete"):
        asyncio.run(
            shared.run_task(
                "cleanup",
                {"version": 1, "origin": origin(), "transcript": "Raw"},
            )
        )
