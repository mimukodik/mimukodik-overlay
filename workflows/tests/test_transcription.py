from __future__ import annotations

import asyncio

import pytest

import muhely_transcription as workflow
from _support import origin


def test_registration() -> None:
    assert workflow.WORKFLOW_NAME == "muhely_transcription"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_stub_raises_named_failure_without_context_or_model_access() -> None:
    with pytest.raises(
        workflow.TranscriptionNotImplementedError,
        match="^TRANSCRIPTION_NOT_IMPLEMENTED$",
    ):
        asyncio.run(
            workflow.handler(
                workflow.Input(
                    version=1,
                    origin=origin(),
                    recordingId="recording-fixture",
                    language="hu",
                ),
                None,
            )
        )


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"version": 2}, "version must be 1"),
        ({"version": True}, "version must be 1"),
        ({"version": False}, "version must be 1"),
        ({"origin": {}}, "origin.app"),
        ({"recordingId": ""}, "recordingId is required"),
        ({"recordingId": "x" * 501}, "recordingId exceeds"),
        ({"language": 1}, "language must"),
    ],
)
def test_invalid_inputs(changes, message) -> None:
    values = {
        "version": 1,
        "origin": origin(),
        "recordingId": "recording-fixture",
    }
    values.update(changes)
    with pytest.raises(ValueError, match=message):
        asyncio.run(workflow.handler(workflow.Input(**values), None))
