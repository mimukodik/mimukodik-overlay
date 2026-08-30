from __future__ import annotations

import asyncio

import pytest

import muhely_recording_title as workflow
import muhely_small_tasks as shared
from _support import FakeClient, FakeContext, origin, response


def test_title_workflow_registration() -> None:
    assert workflow.WORKFLOW_NAME == "muhely_recording_title"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_title_handler_returns_an_80_character_contract_title(monkeypatch) -> None:
    fake_client = FakeClient([response("T" * 100)])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)

    result = asyncio.run(
        workflow.handler(
            workflow.Input(
                version=1,
                origin=origin(),
                transcript="The migration plan and release checkpoints.",
            ),
            FakeContext(),
        )
    )

    assert result == {
        "version": 1,
        "task": "title",
        "title": "T" * 80,
        "model": "gpt-5.6-luna",
        "usage": {"input_tokens": 11, "output_tokens": 7},
    }
    request = fake_client.responses.calls[0]
    assert request["max_output_tokens"] == 1_024
    assert "Keep it 4-9 words and under 80 characters." in request["instructions"]
    assert "<transcript>" in request["input"]


def test_title_handler_rejects_an_unknown_language(monkeypatch) -> None:
    monkeypatch.setattr(
        shared,
        "_client",
        lambda: pytest.fail("invalid input must not create a model client"),
    )

    with pytest.raises(ValueError, match="language must be hu or en"):
        asyncio.run(
            workflow.handler(
                workflow.Input(
                    version=1,
                    origin=origin(),
                    transcript="Raw",
                    language="de",
                ),
                FakeContext(),
            )
        )
