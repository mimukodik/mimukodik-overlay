from __future__ import annotations

import json
from typing import Any

import pytest
import typed_decisions as td

FIXTURE_STATE = {
    "title": "fix: guard against a missing user in session lookup",
    "diff": "+ if (!u) throw new NotFoundError(id)",
}

QUESTIONS = td.QuestionSet(
    name="pr-hunk",
    version="2026-09-20.1",
    questions={
        "weakens_tests": td.Noul(instructions="Does this remove, skip or weaken a test?"),
        "kind": td.Choice(
            instructions="What kind of change is this?",
            criteria={"bugfix": "Corrects behaviour", "feature": "Adds capability"},
        ),
        "blast_radius": td.Score(
            instructions="How much damage if this ships as written?",
            criteria=["No user-visible effect", "One feature misbehaves", "Data loss or outage"],
        ),
    },
)

RECORDED = {
    "model": "jev-1.13.0",
    "answers": {
        "weakens_tests": {"type": "noul", "noul": 0.05},
        "kind": {
            "type": "choice",
            "choice": "bugfix",
            "confidence": 1.0,
            "probabilities": {"bugfix": 1.0, "feature": 0.0},
        },
        "blast_radius": {
            "type": "score",
            "score": 0.95,
            "confidence": 0.59,
            "legend": {"0": "No user-visible effect", "1": "One feature misbehaves", "2": "Data loss or outage"},
            "probabilities": {"0": 0.2, "1": 0.7, "2": 0.1},
        },
    },
    "usage": {"input_tokens": 496, "output_tokens": 82},
}


class ReplayBackend:
    """Replays a recorded body. No network, so the suite never needs a key."""

    name = "replay"

    def __init__(self, payload: Any = None, error: Exception | None = None) -> None:
        self._payload = payload
        self._error = error
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def run(self, state: Any, questions: Any) -> tuple[dict[str, Any], int]:
        self.calls.append((state, {name: q.payload() for name, q in questions.items()}))
        if self._error is not None:
            raise self._error
        return self._payload, 1


def test_answers_every_question_type() -> None:
    decision = QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE)

    assert isinstance(decision["weakens_tests"], td.NoulAnswer)
    assert decision["weakens_tests"].probability == pytest.approx(0.05)
    assert isinstance(decision["kind"], td.ChoiceAnswer)
    assert decision["kind"].choice == "bugfix"
    assert decision["kind"].confidence == pytest.approx(1.0)
    assert isinstance(decision["blast_radius"], td.ScoreAnswer)
    assert decision["blast_radius"].score == pytest.approx(0.95)
    assert decision["blast_radius"].legend["2"] == "Data loss or outage"
    assert decision.model == "jev-1.13.0"
    assert decision.input_tokens == 496


def test_noul_certainty_is_derived_not_reported() -> None:
    assert td.NoulAnswer(0.5).certainty == pytest.approx(0.0)
    assert td.NoulAnswer(0.98).certainty == pytest.approx(0.96)
    assert td.NoulAnswer(0.02).certainty == pytest.approx(0.96)


def test_question_payloads_match_the_wire_format() -> None:
    backend = ReplayBackend(RECORDED)
    QUESTIONS.ask(backend, FIXTURE_STATE)
    _, sent = backend.calls[0]

    assert sent["weakens_tests"] == {
        "type": "noul",
        "instructions": "Does this remove, skip or weaken a test?",
    }
    assert sent["kind"]["type"] == "choice"
    assert sent["kind"]["criteria"] == {"bugfix": "Corrects behaviour", "feature": "Adds capability"}
    assert sent["blast_radius"]["criteria"] == [
        "No user-visible effect",
        "One feature misbehaves",
        "Data loss or outage",
    ]


def test_a_successful_call_writes_one_record(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log, source_ref="pr/1#hunk3")

    (record,) = log.read()
    assert record["source"] == "model"
    assert record["question_set"] == "pr-hunk"
    assert record["question_set_version"] == "2026-09-20.1"
    assert record["source_ref"] == "pr/1#hunk3"
    assert record["model"] == "jev-1.13.0"
    assert record["input_tokens"] == 496
    assert record["human_outcome"] is None
    assert record["answers"]["kind"]["probabilities"] == {"bugfix": 1.0, "feature": 0.0}
    assert record["answers"]["weakens_tests"]["noul"] == pytest.approx(0.05)


def test_the_record_identifies_the_state_without_storing_it(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    (record,) = log.read()
    assert record["state_sha256"] == td.state_digest(FIXTURE_STATE)
    assert "NotFoundError" not in json.dumps(record)


def test_a_failed_call_raises_and_is_recorded_as_an_error(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    backend = ReplayBackend(error=td.DecisionUnavailable("HTTP 503 from the decision service"))

    with pytest.raises(td.DecisionUnavailable):
        QUESTIONS.ask(backend, FIXTURE_STATE, log=log, source_ref="pr/2#hunk1")

    (record,) = log.read()
    assert record["source"] == "error"
    assert record["answers"] == {}
    assert record["model"] is None
    assert "HTTP 503" in record["error"]


def test_a_missing_answer_is_malformed_not_a_partial_result() -> None:
    partial = {**RECORDED, "answers": {"weakens_tests": RECORDED["answers"]["weakens_tests"]}}

    with pytest.raises(td.DecisionMalformed, match="kind"):
        QUESTIONS.ask(ReplayBackend(partial), FIXTURE_STATE)


def test_an_answer_of_the_wrong_shape_is_malformed() -> None:
    wrong = {
        **RECORDED,
        "answers": {**RECORDED["answers"], "kind": {"type": "choice", "choice": "bugfix"}},
    }

    with pytest.raises(td.DecisionMalformed, match="kind"):
        QUESTIONS.ask(ReplayBackend(wrong), FIXTURE_STATE)


def test_a_body_without_answers_is_malformed() -> None:
    with pytest.raises(td.DecisionMalformed):
        QUESTIONS.ask(ReplayBackend({"model": "jev-1.13.0"}), FIXTURE_STATE)


def test_a_fallback_is_recorded_as_neither_answer_nor_failure(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    log.record_fallback(
        question_set=QUESTIONS,
        state=FIXTURE_STATE,
        source_ref="pr/3#hunk1",
        reason="confidence floor not met; deterministic rule decided",
    )

    (record,) = log.read()
    assert record["source"] == "fallback"
    assert record["backend"] == "fallback"
    assert record["answers"] == {}


def test_ask_many_returns_failures_in_place(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    class FlakyBackend:
        name = "flaky"

        def run(self, state: Any, questions: Any) -> tuple[dict[str, Any], int]:
            if state["n"] == 2:
                raise td.DecisionUnavailable("HTTP 429 from the decision service")
            return RECORDED, 1

    results = dict(
        td.ask_many(
            QUESTIONS,
            FlakyBackend(),
            [(f"hunk{n}", {"n": n}) for n in (1, 2, 3)],
            log=log,
            workers=2,
        )
    )

    assert isinstance(results["hunk1"], td.Decision)
    assert isinstance(results["hunk2"], td.DecisionUnavailable)
    assert isinstance(results["hunk3"], td.Decision)
    assert sorted(r["source"] for r in log.read()) == ["error", "model", "model"]


def test_a_choice_needs_at_least_two_options() -> None:
    with pytest.raises(ValueError, match="two options"):
        td.Choice(instructions="?", criteria={"only": "one"}).payload()


def test_a_score_needs_at_least_two_levels() -> None:
    with pytest.raises(ValueError, match="two levels"):
        td.Score(instructions="?", criteria=["only"]).payload()


def test_an_error_record_carries_the_real_attempt_count(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    backend = ReplayBackend(error=td.DecisionUnavailable("HTTP 401", attempts=1))

    with pytest.raises(td.DecisionUnavailable):
        QUESTIONS.ask(backend, FIXTURE_STATE, log=log)

    (record,) = log.read()
    assert record["attempts"] == 1


def test_an_error_before_any_request_records_unknown_attempts(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    backend = ReplayBackend(error=td.StateTooLarge("too big"))

    with pytest.raises(td.StateTooLarge):
        QUESTIONS.ask(backend, FIXTURE_STATE, log=log)

    (record,) = log.read()
    assert record["attempts"] is None
