from __future__ import annotations

import asyncio
import json

import pytest

import muhely_recording_summary as workflow
import muhely_small_tasks as shared
from _support import FakeClient, FakeContext, origin, response


def test_summary_workflow_registration() -> None:
    assert workflow.WORKFLOW_NAME == "muhely_recording_summary"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_summary_handler_parses_and_shapes_json(monkeypatch) -> None:
    model_json = json.dumps(
        {
            "summaryMd": "  We agreed the release plan.  ",
            "bullets": [{"text": "  Ship on Friday  "}, "Notify support", {}],
            "actionItems": [
                {
                    "text": "  Send the deck  ",
                    "assigneeEmail": "alice@example.com",
                    "dueDate": "2026-09-04",
                },
                {
                    "text": "Confirm capacity",
                    "assigneeEmail": "Alice",
                    "dueDate": "Friday",
                },
                {"text": ""},
            ],
        }
    )
    fake_client = FakeClient([response(model_json, input_tokens=80, output_tokens=25)])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)

    result = asyncio.run(
        workflow.handler(
            workflow.Input(
                version=1,
                origin=origin("clips:meeting:meeting-1"),
                transcript="Alice will send the deck by 2026-09-04.",
                context="Attendees: Alice <alice@example.com>",
            ),
            FakeContext(),
        )
    )

    assert result == {
        "version": 1,
        "task": "summary",
        "summaryMd": "We agreed the release plan.",
        "bullets": [
            {"text": "Ship on Friday"},
            {"text": "Notify support"},
        ],
        "actionItems": [
            {
                "text": "Send the deck",
                "assigneeEmail": "alice@example.com",
                "dueDate": "2026-09-04",
            },
            {"text": "Confirm capacity"},
        ],
        "model": "gpt-5.6-luna",
        "usage": {"input_tokens": 80, "output_tokens": 25},
    }
    request = fake_client.responses.calls[0]
    assert request["max_output_tokens"] == 4_096
    assert request["text"] == {"format": {"type": "json_object"}}
    assert '"summaryMd": string' in request["instructions"]
    assert "alice@example.com" in request["input"]


def test_summary_handler_rejects_invalid_origin(monkeypatch) -> None:
    monkeypatch.setattr(
        shared,
        "_client",
        lambda: pytest.fail("invalid input must not create a model client"),
    )

    with pytest.raises(ValueError, match="origin.resource is invalid"):
        asyncio.run(
            workflow.handler(
                workflow.Input(
                    version=1,
                    origin=origin("public-ingress:meeting-1"),
                    transcript="Raw",
                ),
                FakeContext(),
            )
        )
