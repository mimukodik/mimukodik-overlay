"""The program reads Pixi's exact final answer from porta's execution-result route, not from the Linear activity body.

The route: ``GET /api/session/{thread_key}/execution-result?idempotency_key=session-{agentSessionId}`` answers 200 with ``status``
queued | running | completed | failed | cancelled and ``result_text`` (null unless completed with a non-empty answer), 404 for an
unknown thread or key, 413 for text over its cap, 403 outside the allowlist. Nothing here calls the real porta: ``FakePorta`` answers
(by default as a healthy porta would, with the text the fake Linear session holds).

When porta cannot give the answer, the issue is skipped this round and tried again in the next one: no comment, no try spent, one
``mi_issue_forge_porta_unavailable`` event, never the Linear body. Two answers follow the existing handling instead: 413 is the
truncated reply, a completed answer without text is the empty reply.
"""

from __future__ import annotations

import pytest
from _mi_issue_forge_exec_fakes import BUG, CR, EXE, IMPL, NH, add_xprompt, exec_setup, impl_reply, program_labels, review_reply, todo_issue
from _mi_issue_forge_fakes import LABELS, PROGRAM_ID, RUN_LIMIT_BODY, FakePorta, Store, install, j_type, run_schedule
from _support import FakeContext
from test_mi_issue_forge_exec_round import ctx_for_review, logs, person_comments, person_removes

from mi_issue_forge.clients import ExecutionResult, TransportError, prompt_thread_key

EL = LABELS.elaborating
STOPPED = "Stopped on request."

# What porta answers when it cannot give the answer: every one of these skips the issue this round.
UNAVAILABLE = [
    pytest.param(TransportError("URLError"), 0, None, id="network-error"),
    pytest.param(ExecutionResult(500, None, None, None), 500, None, id="500"),
    pytest.param(ExecutionResult(503, None, None, None), 503, None, id="503"),
    pytest.param(ExecutionResult(404, None, None, None), 404, None, id="404"),
    pytest.param(ExecutionResult(403, None, None, None), 403, None, id="403"),
    pytest.param(ExecutionResult(200, "queued", None, "e"), 200, "queued", id="200-queued"),
    pytest.param(ExecutionResult(200, "running", None, "e"), 200, "running", id="200-running"),
    pytest.param(ExecutionResult(200, "failed", None, "e"), 200, "failed", id="200-failed"),
    pytest.param(ExecutionResult(200, "cancelled", None, "e"), 200, "cancelled", id="200-cancelled"),
]


def completed(text: str | None) -> ExecutionResult:
    return ExecutionResult(200, "completed", text, "exe-1")


# --- stage 1 ----------------------------------------------------------------------------------------------------------------


def started(store: Store, linear_body: str | None, status: str = "complete", kind: str | None = "response"):
    """A Triage issue the program already started (label elaborating) with one elaborate prompt whose Linear terminal body is
    ``linear_body``."""
    issue = store.add_issue("BER-1", age_seconds=3600)
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    prompt = store.add_prompt(issue, "elaborate", status=status, terminal_kind=kind, terminal_body=linear_body)
    return issue, prompt


def round1(monkeypatch, store: Store, porta: FakePorta):
    install(monkeypatch, store, porta)
    ctx = FakeContext()
    return run_schedule(ctx), ctx


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_parses_porta_text_not_the_linear_body(monkeypatch) -> None:
    """The Linear body is rewritten (here: no reply block at all); porta holds the exact answer, which is read."""
    store, porta = Store(), FakePorta()
    issue, prompt = started(store, "garbled by the upload rewrite")
    porta.default_result = completed(j_type("Bug"))
    result, ctx = round1(monkeypatch, store, porta)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]  # the review prompt is posted: the type was read from porta's text
    # the round chains after the label write and reads the session again: one key, whatever the number of reads
    assert set(porta.result_calls) == {(prompt_thread_key(issue.id, prompt.id), f"session-{prompt.id}")}
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []
    assert result["errors"] == []


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_porta_text_that_is_unreadable_is_the_unreadable_row_even_if_the_linear_body_reads(monkeypatch) -> None:
    store, porta = Store(), FakePorta()
    started(store, j_type("Bug"))
    porta.default_result = completed("no keyword at all")
    round1(monkeypatch, store, porta)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]  # the unreadable-reply stop: porta's text decides


@pytest.mark.rule("D-99", "S1-11")
@pytest.mark.parametrize(
    ("kind", "status", "body"),
    [("response", "complete", STOPPED), ("error", "error", RUN_LIMIT_BODY), ("elicitation", "awaitingInput", "Which one?"),
     ("error", "error", "some other error"), ("error", "complete", j_type("Bug")), (None, "complete", None)],
    ids=["stopped", "run-limit", "question", "error", "complete-with-error-activity", "complete-without-activity"],
)
def test_stage_1_asks_porta_only_for_a_finished_answer(monkeypatch, kind, status, body) -> None:
    """A stop, a run-limit error, a question and an error have nothing to read from porta: no call, and the row is the one it was.
    A complete session whose picked terminal activity is an error, or that has none, is not a finished response either."""
    store, porta = Store(), FakePorta()
    started(store, body, status=status, kind=kind)
    porta.default_result = ExecutionResult(500, None, None, None)  # would skip the issue if it were asked
    _result, ctx = round1(monkeypatch, store, porta)
    assert porta.result_calls == []
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []
    assert store.mutations() != []  # a row decided


@pytest.mark.rule("D-99", "S1-11")
@pytest.mark.parametrize(("scripted", "status_code", "porta_status"), UNAVAILABLE)
def test_stage_1_skips_the_issue_when_porta_cannot_answer_and_tries_again_next_round(
    monkeypatch, scripted, status_code, porta_status
) -> None:
    store, porta = Store(), FakePorta()
    issue, prompt = started(store, j_type("Bug"))  # the Linear body is readable, and is never the fallback
    porta.default_result = scripted
    result, ctx = round1(monkeypatch, store, porta)
    assert store.calls == []  # no label, no prompt, no comment: no try is spent
    assert result["errors"] == [] and result["issues"] == []
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == [
        {"issue": "BER-1", "status_code": status_code, "porta_status": porta_status,
         "thread_key": prompt_thread_key(issue.id, prompt.id)}
    ]
    assert len(porta.result_calls) == 1
    # the next round: porta is back and the same reply is read
    porta.default_result = completed(j_type("Bug"))
    round1(monkeypatch, store, porta)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_porta_unavailable_keeps_the_issue_in_the_running_count(monkeypatch) -> None:
    """A skipped issue still holds its slot (its label is elaborating), so a new issue does not start above MAX_RUNNING."""
    store, porta = Store(), FakePorta()
    started(store, j_type("Bug"))
    store.add_issue("BER-2", age_seconds=100)  # a new issue the limit would let in if the first were not counted
    porta.default_result = ExecutionResult(503, None, None, None)
    install(monkeypatch, store, porta, MAX_RUNNING=1)
    run_schedule(FakeContext())
    assert store.calls == []


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_a_413_is_todays_handling_of_a_cut_body(monkeypatch) -> None:
    """Text over porta's cap: no skip and no decision on the Linear body. Even when that body holds a valid reply
    (the first lines of a cut answer), the reply is unreadable, as a cut Linear body is."""
    store, porta = Store(), FakePorta()
    started(store, j_type("Bug"))
    porta.default_result = ExecutionResult(413, None, None, None)
    _result, ctx = round1(monkeypatch, store, porta)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]  # the unreadable-reply stop, not the Bug triage the Linear body reads as
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_a_completed_answer_without_text_is_the_empty_body(monkeypatch) -> None:
    store, porta = Store(), FakePorta()
    started(store, j_type("Bug"))  # the Linear body is not used
    porta.default_result = completed(None)
    _result, ctx = round1(monkeypatch, store, porta)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]  # the unreadable-reply stop, as for an empty Linear body
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_an_older_review_session_is_read_from_porta_too_and_its_failure_skips_the_issue(monkeypatch) -> None:
    """The review sessions of the loop are fetched for the round count; each finished answer is asked from porta, and a
    failure of any of them leaves the issue undecided."""
    store, porta = Store(), FakePorta()
    issue = store.add_issue("BER-1", age_seconds=9000)
    store.human_change(issue, add=[LABELS.plan_review], actor=PROGRAM_ID)
    old = store.add_prompt(issue, "review", "Bug", status="complete", terminal_kind="response", terminal_body="Summary: s\nVerdict: Fixed")
    store.advance(10)
    new = store.add_prompt(issue, "review", "Bug", status="complete", terminal_kind="response", terminal_body="Summary: s\nVerdict: Ready")
    porta.results[f"session-{old.id}"] = ExecutionResult(404, None, None, None)
    _result, ctx = round1(monkeypatch, store, porta)
    assert store.calls == []
    assert [f["thread_key"] for f in logs(ctx, "mi_issue_forge_porta_unavailable")] == [prompt_thread_key(issue.id, old.id)]
    assert {s for _, s in porta.result_calls} <= {f"session-{old.id}", f"session-{new.id}"}


# --- stage 2 ----------------------------------------------------------------------------------------------------------------


def implementing(store: Store, linear_reply: str):
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    prompt = add_xprompt(store, issue, "implement", reply=linear_reply)
    return issue, prompt


def _go_with(monkeypatch, store, porta):
    """One stage-2 round with ``porta`` as the porta client. Returns ((result, ctx), FakeGitHub)."""
    clients, github = exec_setup(monkeypatch, store)
    clients.porta = porta
    porta.store = store
    ctx = FakeContext()
    return (run_schedule(ctx), ctx), github


@pytest.mark.rule("D-99", "E15")
def test_stage_2_parses_porta_text_not_the_linear_body(monkeypatch) -> None:
    store, porta = Store(), FakePorta()
    issue, prompt = implementing(store, "garbled by the upload rewrite")
    porta.default_result = completed(impl_reply())
    ((result, ctx), _gh) = _go_with(monkeypatch, store, porta)
    assert issue.label_ids == {BUG, EXE, CR}  # the implement reply was read from porta's text: on to the review
    assert porta.result_calls == [(prompt_thread_key(issue.id, prompt.id), f"session-{prompt.id}")]
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []


@pytest.mark.rule("D-99", "E15")
@pytest.mark.parametrize(
    ("kind", "status", "body"),
    [("response", "complete", STOPPED), ("error", "error", RUN_LIMIT_BODY), ("elicitation", "awaitingInput", "Which one?"),
     ("error", "complete", impl_reply())],
    ids=["stopped", "run-limit", "question", "complete-with-error-activity"],
)
def test_stage_2_asks_porta_only_for_a_finished_answer(monkeypatch, kind, status, body) -> None:
    store, porta = Store(), FakePorta()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=body, status=status, terminal_kind=kind)
    porta.default_result = ExecutionResult(500, None, None, None)  # would skip the issue if it were asked
    ((_result, ctx), _gh) = _go_with(monkeypatch, store, porta)
    assert porta.result_calls == []
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == []
    assert store.mutations() != []  # a row decided


@pytest.mark.rule("D-99", "E15")
@pytest.mark.parametrize(("scripted", "status_code", "porta_status"), UNAVAILABLE)
def test_stage_2_skips_the_issue_when_porta_cannot_answer_and_tries_again_next_round(
    monkeypatch, scripted, status_code, porta_status
) -> None:
    store, porta = Store(), FakePorta()
    issue, prompt = implementing(store, impl_reply())  # readable in Linear, and never the fallback
    porta.default_result = scripted
    ((result, ctx), _gh) = _go_with(monkeypatch, store, porta)
    assert store.calls == []  # no label, no comment, no prompt: no try is spent
    assert result["execute"]["errors"] == [] and result["execute"]["issues"] == []
    assert issue.label_ids == {BUG, EXE, IMPL}
    assert logs(ctx, "mi_issue_forge_porta_unavailable") == [
        {"issue": "BER-1", "status_code": status_code, "porta_status": porta_status,
         "thread_key": prompt_thread_key(issue.id, prompt.id)}
    ]
    assert result["execute"]["running"] == 1  # the skipped issue still holds its execution slot
    # the next round: porta is back and the reply is read
    porta.default_result = completed(impl_reply())
    _go_with(monkeypatch, store, porta)
    assert issue.label_ids == {BUG, EXE, CR}


def reasons_of(monkeypatch, linear_reply: str, scripted: ExecutionResult | None):
    """The reasons of the round's decisions, and the events, for one implement reply and one scripted porta answer
    (None: a healthy porta that holds the Linear text)."""
    store, porta = Store(), FakePorta()
    implementing(store, linear_reply)
    porta.default_result = scripted
    ((result, ctx), _gh) = _go_with(monkeypatch, store, porta)
    return [i["reason"] for i in result["execute"]["issues"]], logs(ctx, "mi_issue_forge_porta_unavailable")


@pytest.mark.rule("D-99", "E15", "E15_TRUNCATED")
def test_stage_2_a_413_is_the_truncated_handling(monkeypatch) -> None:
    """Text over porta's cap: no skip. The decision is exactly the one a truncated Linear body had before the porta read
    (the first one is a format retry), whatever the Linear body is: here it is a valid implement reply that does not end
    in the cut marker, and it is not used."""
    cut = impl_reply() + "\n[truncated]"
    before = reasons_of(monkeypatch, cut, None)
    after = reasons_of(monkeypatch, impl_reply(), ExecutionResult(413, None, None, None))
    assert after == before == (["E15_RETRY_FORMAT"], [])
    assert reasons_of(monkeypatch, impl_reply(), None) != before  # the same Linear body, read as it is, decides otherwise


@pytest.mark.rule("D-99", "E15")
def test_stage_2_a_completed_answer_without_text_is_the_empty_body(monkeypatch) -> None:
    """Porta's completed answer without text decides as an empty Linear body did, and the readable Linear body is not used."""
    before = reasons_of(monkeypatch, "", None)
    after = reasons_of(monkeypatch, impl_reply(), completed(None))
    assert after == before == (["E15_RETRY_FORMAT"], [])


@pytest.mark.rule("D-99", "E15")
def test_stage_2_a_returning_issue_is_skipped_too_when_porta_cannot_answer(monkeypatch) -> None:
    """A person answered a Needs human review and gave the issue back: the previous steps' replies are read (from porta) before the
    issue is decided, and with porta unavailable it waits for the next round."""
    store, porta = Store(), FakePorta()
    issue = todo_issue(store)
    program_labels(store, issue, add=[IMPL])
    add_xprompt(store, issue, "implement", reply=impl_reply())
    program_labels(store, issue, add=[CR], remove=[IMPL])
    add_xprompt(store, issue, "pr_review", ctx_for_review(1), reply=review_reply("Needs human", [], []))
    program_labels(store, issue, add=[NH], remove=[CR])
    person_comments(store, issue, "The blocker is gone.")
    person_removes(store, issue, remove=[NH])
    porta.default_result = ExecutionResult(503, None, None, None)
    ((result, ctx), _gh) = _go_with(monkeypatch, store, porta)
    assert store.calls == [] and result["execute"]["errors"] == []
    assert len(logs(ctx, "mi_issue_forge_porta_unavailable")) == 1


@pytest.mark.rule("D-99", "S1-11")
def test_stage_1_a_new_issue_with_a_finished_prompt_is_skipped_when_porta_cannot_answer(monkeypatch) -> None:
    """An unlabelled Triage issue that already has a finished program prompt is read like any other; no answer from porta: no decision."""
    store, porta = Store(), FakePorta()
    issue = store.add_issue("BER-1", age_seconds=3600)
    store.add_prompt(issue, "elaborate", status="complete", terminal_kind="response", terminal_body=j_type("Bug"))
    porta.default_result = ExecutionResult(404, None, None, None)
    _result, ctx = round1(monkeypatch, store, porta)
    assert store.calls == []
    assert len(logs(ctx, "mi_issue_forge_porta_unavailable")) == 1
