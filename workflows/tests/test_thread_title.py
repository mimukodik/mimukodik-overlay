from __future__ import annotations

import asyncio

import pytest

import muhely_small_tasks as shared
import muhely_thread_title as workflow
from _support import FakeClient, FakeContext, origin, response


def test_thread_title_workflow_registration() -> None:
    assert workflow.WORKFLOW_NAME == "muhely_thread_title"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_thread_title_handler_returns_contract_without_quotes(monkeypatch) -> None:
    fake_client = FakeClient([response('"Quarterly planning next steps"')])
    monkeypatch.setattr(shared, "_client", lambda: fake_client)
    context = FakeContext()
    params = workflow.Input(
        version=1,
        origin=origin(None, app="plan"),
        message="Can we plan the next quarter?",
    )

    result = asyncio.run(workflow.handler(params, context))

    assert result == {
        "version": 1,
        "task": "thread_title",
        "title": "Quarterly planning next steps",
        "model": "gpt-5.6-luna",
        "usage": {"input_tokens": 11, "output_tokens": 7},
    }
    request = fake_client.responses.calls[0]
    assert request["max_output_tokens"] == 30
    assert "instructions" not in request
    assert request["input"] == (
        "Generate a very short title (3-6 words, no quotes) for a chat that "
        "starts with this message:\n\nCan we plan the next quarter?"
    )
    assert context.logs[0][1]["transcript_chars"] == len(params.message)
    assert params.message not in repr(context.logs)


def test_thread_title_trims_to_six_words_and_accepts_shorter(monkeypatch) -> None:
    fake_client = FakeClient(
        [
            response("One two"),
            response("One two three four five six seven eight"),
        ]
    )
    monkeypatch.setattr(shared, "_client", lambda: fake_client)
    params = workflow.Input(
        version=1,
        origin=origin("plan:plan:plan-1", app="plan"),
        message="Plan the launch",
    )

    short = asyncio.run(workflow.handler(params, FakeContext()))
    long = asyncio.run(workflow.handler(params, FakeContext()))

    assert short["title"] == "One two"
    assert long["title"] == "One two three four five six"


def test_thread_title_handler_rejects_messages_over_500_characters(monkeypatch) -> None:
    monkeypatch.setattr(
        shared,
        "_client",
        lambda: pytest.fail("invalid input must not create a model client"),
    )

    with pytest.raises(ValueError, match="message exceeds 500 characters"):
        asyncio.run(
            workflow.handler(
                workflow.Input(version=1, origin=origin(None), message="x" * 501),
                FakeContext(),
            )
        )
