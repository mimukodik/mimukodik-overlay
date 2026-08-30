from __future__ import annotations

import asyncio

import pytest

import muhely_small_tasks as shared
import muhely_transcript_cleanup as workflow
from _support import FakeClient, FakeContext, origin, response


def test_cleanup_workflow_registration() -> None:
    assert workflow.WORKFLOW_NAME == "muhely_transcript_cleanup"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_cleanup_handler_returns_contract_and_logs_only_metadata(monkeypatch) -> None:
    fake_client = FakeClient([response("Cleaned transcript.")])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)
    context = FakeContext()
    params = workflow.Input(
        version=1,
        origin=origin(),
        transcript="um raw transcript",
        context="Use product spelling Műhely.",
        language="en",
    )

    result = asyncio.run(workflow.handler(params, context))

    assert result == {
        "version": 1,
        "task": "cleanup",
        "cleanedText": "Cleaned transcript.",
        "model": "gpt-5.6-luna",
        "usage": {"input_tokens": 11, "output_tokens": 7},
    }
    assert context.steps == ["model"]
    event, fields = context.logs[0]
    assert event == "muhely_small_task_completed"
    assert fields["task"] == "cleanup"
    assert fields["transcript_chars"] == len(params.transcript)
    assert fields["model"] == "gpt-5.6-luna"
    assert fields["usage"] == result["usage"]
    assert isinstance(fields["latency_ms"], int)
    assert params.transcript not in repr(context.logs)

    request = fake_client.responses.calls[0]
    assert request["temperature"] == 0
    assert request["max_output_tokens"] == 1_024
    assert request["reasoning"] == {"effort": "none"}
    assert request["store"] is False
    assert "Use product spelling Műhely." in request["input"]
    assert request["instructions"].endswith("The transcript language is en.")


def test_cleanup_handler_rejects_empty_transcript_before_model_call(monkeypatch) -> None:
    monkeypatch.setattr(
        shared,
        "_client",
        lambda: pytest.fail("invalid input must not create a model client"),
    )

    with pytest.raises(ValueError, match="transcript is required"):
        asyncio.run(
            workflow.handler(
                workflow.Input(version=1, origin=origin(), transcript=""),
                FakeContext(),
            )
        )
