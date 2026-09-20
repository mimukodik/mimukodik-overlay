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


# --- values, not just shapes: a probability outside 0..1, a choice that was
# --- never offered, or a distribution that does not sum to one is a degraded
# --- answer, and recording it as `source: "model"` would read as a clean one.


def _with_answer(name: str, answer: Any) -> dict[str, Any]:
    return {**RECORDED, "answers": {**RECORDED["answers"], name: answer}}


@pytest.mark.parametrize(
    "answer, expected",
    [
        ({"type": "noul", "noul": 1.7}, "outside"),
        ({"type": "noul", "noul": -0.2}, "outside"),
        ({"type": "noul", "noul": True}, "not a number"),
        ({"type": "noul", "noul": "0.05"}, "not a number"),
        ({"type": "noul"}, "no noul"),
    ],
)
def test_a_noul_outside_the_unit_interval_is_malformed(answer: Any, expected: str) -> None:
    with pytest.raises(td.DecisionMalformed, match=expected):
        QUESTIONS.ask(ReplayBackend(_with_answer("weakens_tests", answer)), FIXTURE_STATE)


def test_a_choice_that_was_never_offered_is_malformed() -> None:
    answer = {
        "type": "choice",
        "choice": "sabotage",
        "confidence": 0.9,
        "probabilities": {"bugfix": 0.5, "feature": 0.5},
    }

    with pytest.raises(td.DecisionMalformed, match="not offered"):
        QUESTIONS.ask(ReplayBackend(_with_answer("kind", answer)), FIXTURE_STATE)


def test_a_confidence_above_one_is_malformed() -> None:
    answer = {**RECORDED["answers"]["kind"], "confidence": 1.7}

    with pytest.raises(td.DecisionMalformed, match="outside"):
        QUESTIONS.ask(ReplayBackend(_with_answer("kind", answer)), FIXTURE_STATE)


def test_a_probability_map_missing_an_option_is_malformed() -> None:
    answer = {**RECORDED["answers"]["kind"], "probabilities": {"bugfix": 1.0}}

    with pytest.raises(td.DecisionMalformed, match="missing feature"):
        QUESTIONS.ask(ReplayBackend(_with_answer("kind", answer)), FIXTURE_STATE)


def test_a_probability_map_that_does_not_sum_to_one_is_malformed() -> None:
    answer = {**RECORDED["answers"]["kind"], "probabilities": {"bugfix": 0.4, "feature": 0.2}}

    with pytest.raises(td.DecisionMalformed, match="sums to"):
        QUESTIONS.ask(ReplayBackend(_with_answer("kind", answer)), FIXTURE_STATE)


def test_a_score_beyond_its_last_level_is_malformed() -> None:
    answer = {**RECORDED["answers"]["blast_radius"], "score": 7.0}

    with pytest.raises(td.DecisionMalformed, match="outside"):
        QUESTIONS.ask(ReplayBackend(_with_answer("blast_radius", answer)), FIXTURE_STATE)


# --- no failure escapes untyped or unrecorded


def test_a_backend_returning_a_non_object_is_recorded_not_crashed(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    with pytest.raises(td.DecisionInternalError):
        QUESTIONS.ask(ReplayBackend("maintenance in progress"), FIXTURE_STATE, log=log)

    (record,) = log.read()
    assert record["source"] == "error"
    # Our own defect, not the service answering badly: counting `source ==
    # "error"` as service failures would otherwise inflate its failure rate.
    assert record["error_type"] == "DecisionInternalError"


@pytest.mark.parametrize("usage", ["none", {"input_tokens": "lots"}, {"input_tokens": True}, None])
def test_unreadable_token_counts_do_not_discard_the_answer(tmp_path: Any, usage: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    decision = QUESTIONS.ask(ReplayBackend({**RECORDED, "usage": usage}), FIXTURE_STATE, log=log)

    # The answers parsed and the request is already paid for. Unknown usage is
    # recorded as unknown; raising would throw a good answer away.
    assert decision["kind"].choice == "bugfix"
    assert decision.input_tokens is None
    (record,) = log.read()
    assert record["source"] == "model"
    assert record["input_tokens"] is None


def test_an_unexpected_backend_exception_is_typed_and_recorded(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    with pytest.raises(td.DecisionInternalError, match="ZeroDivisionError"):
        QUESTIONS.ask(ReplayBackend(error=ZeroDivisionError("boom")), FIXTURE_STATE, log=log)

    assert [r["source"] for r in log.read()] == ["error"]


def test_a_log_that_cannot_be_written_does_not_replace_the_decision_error(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "no-such-directory" / "decisions.jsonl")
    backend = ReplayBackend(error=td.DecisionUnavailable("HTTP 503", attempts=3))

    with pytest.raises(td.DecisionUnavailable):
        QUESTIONS.ask(backend, FIXTURE_STATE, log=log)


def test_ask_many_survives_an_unexpected_failure(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    class ExplodingBackend:
        name = "exploding"

        def run(self, state: Any, questions: Any) -> tuple[dict[str, Any], int]:
            if state["n"] == 2:
                raise ZeroDivisionError("boom")
            return RECORDED, 1

    results = dict(
        td.ask_many(QUESTIONS, ExplodingBackend(), [(f"h{n}", {"n": n}) for n in (1, 2, 3)], log=log)
    )

    # The batch keeps the two results it already paid for.
    assert isinstance(results["h1"], td.Decision)
    assert isinstance(results["h2"], td.DecisionInternalError)
    assert isinstance(results["h3"], td.Decision)


# --- the log can be joined to a later human outcome, and says what it means


def test_records_carry_a_record_id_and_a_shared_run_id(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    # Deliberately not passing run_id: the obvious call must still produce rows
    # that join to each other and to a fallback written into the same log.
    first = QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)
    second = QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    rows = log.read()
    assert first.record_id != second.record_id
    assert {r["record_id"] for r in rows} == {first.record_id, second.record_id}
    assert {r["run_id"] for r in rows} == {log.run_id}
    log.record_fallback(
        question_set=QUESTIONS, state=FIXTURE_STATE, source_ref=None, reason="floor not met"
    )
    assert {r["run_id"] for r in log.read()} == {log.run_id}


def test_records_pin_the_wording_that_produced_them(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    log.describe(QUESTIONS)
    QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    (record,) = log.read()
    sidecar = json.loads((tmp_path / "decisions.jsonl.questions.json").read_text())
    assert record["questions_sha256"] == QUESTIONS.digest()
    described = sidecar[QUESTIONS.digest()]
    assert described["questions"]["blast_radius"]["criteria"][2] == "Data loss or outage"


def test_rewording_a_question_changes_its_digest() -> None:
    reworded = td.QuestionSet(
        name=QUESTIONS.name,
        version=QUESTIONS.version,
        questions={**QUESTIONS.questions, "weakens_tests": td.Noul(instructions="Different?")},
    )

    assert reworded.digest() != QUESTIONS.digest()


def test_a_noul_records_a_null_confidence_rather_than_omitting_it(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    (record,) = log.read()
    assert record["answers"]["weakens_tests"]["confidence"] is None


def test_a_service_that_names_no_model_records_null_not_empty(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    body = {k: v for k, v in RECORDED.items() if k != "model"}

    decision = QUESTIONS.ask(ReplayBackend(body), FIXTURE_STATE, log=log)

    assert decision.model is None
    assert log.read()[0]["model"] is None


def test_a_fallback_records_a_reason_and_no_measurements(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    log.record_fallback(
        question_set=QUESTIONS,
        state=FIXTURE_STATE,
        source_ref="pr/3#hunk1",
        reason="confidence floor not met; deterministic rule decided",
    )

    (record,) = log.read()
    assert record["source"] == "fallback"
    assert record["reason"].startswith("confidence floor")
    # An `error IS NOT NULL` filter must not count fallbacks as failures, and
    # a zero latency would read as a measurement of a call never made.
    assert record["error"] is None
    assert record["latency_ms"] is None
    assert record["attempts"] is None


def test_reading_a_log_that_does_not_exist_is_not_an_empty_log(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "never-written.jsonl")

    with pytest.raises(FileNotFoundError):
        log.read()

    assert log.read(missing_ok=True) == []


def test_a_malformed_question_is_refused_at_construction() -> None:
    with pytest.raises(ValueError, match="two options"):
        td.Choice(instructions="?", criteria={"only": "one"})
    with pytest.raises(ValueError, match="two levels"):
        td.Score(instructions="?", criteria=["only"])


def test_a_probability_map_carrying_an_unoffered_option_is_malformed() -> None:
    answer = {
        **RECORDED["answers"]["kind"],
        "probabilities": {"bugfix": 0.5, "feature": 0.3, "sabotage": 0.2},
    }

    with pytest.raises(td.DecisionMalformed, match="unoffered sabotage"):
        QUESTIONS.ask(ReplayBackend(_with_answer("kind", answer)), FIXTURE_STATE)


def test_duplicate_probability_keys_cannot_hide_excess_mass() -> None:
    # `1` and `"1"` are two entries on the wire that a str-keyed comprehension
    # would fold into one, hiding a distribution that sums to 1.7.
    raw = {"type": "score", "score": 1.0, "confidence": 0.5, "legend": {}}
    raw["probabilities"] = {"0": 0.2, 1: 0.7, "1": 0.7, "2": 0.1}

    with pytest.raises(td.DecisionMalformed):
        QUESTIONS.ask(ReplayBackend(_with_answer("blast_radius", raw)), FIXTURE_STATE)


def test_the_sum_tolerance_scales_with_the_option_count() -> None:
    # Five options rounded to two decimals can legitimately sum to 1.025.
    five = td.QuestionSet(
        name="five",
        version="1",
        questions={
            "kind": td.Choice(
                instructions="?",
                criteria={k: k for k in ("a", "b", "c", "d", "e")},
            )
        },
    )
    body = {
        "model": "jev-1.13.0",
        "answers": {
            "kind": {
                "type": "choice",
                "choice": "a",
                "confidence": 0.9,
                "probabilities": {"a": 0.605, "b": 0.105, "c": 0.105, "d": 0.105, "e": 0.105},
            }
        },
    }

    assert five.ask(ReplayBackend(body), FIXTURE_STATE)["kind"].choice == "a"


def test_a_legend_that_is_not_an_object_is_malformed() -> None:
    answer = {**RECORDED["answers"]["blast_radius"], "legend": ["a", "b", "c"]}

    with pytest.raises(td.DecisionMalformed, match="legend"):
        QUESTIONS.ask(ReplayBackend(_with_answer("blast_radius", answer)), FIXTURE_STATE)


def test_a_failure_keeps_the_cause_that_produced_it() -> None:
    cause = td.DecisionUnavailable("HTTP 503", attempts=3)

    with pytest.raises(td.DecisionUnavailable) as caught:
        QUESTIONS.ask(ReplayBackend(error=cause), FIXTURE_STATE)

    # `raise x from None` on the identity case would clear the chain the
    # transport deliberately attached.
    assert caught.value is cause


def test_a_fallback_returns_a_joinable_record_id(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")

    record_id = log.record_fallback(
        question_set=QUESTIONS, state=FIXTURE_STATE, source_ref=None, reason="floor not met"
    )

    assert log.read()[0]["record_id"] == record_id


def test_a_human_outcome_is_its_own_row_joined_to_the_decision(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    decision = QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    log.record_outcome(record_id=decision.record_id, outcome="agreed", note="matched review")

    rows = {r["source"]: r for r in log.read()}
    # The decision row stays untouched; an append-only log cannot edit it.
    assert rows["model"]["human_outcome"] is None
    assert rows["outcome"]["decides"] == decision.record_id
    assert rows["outcome"]["human_outcome"] == "agreed"


def test_a_log_that_cannot_be_written_does_not_destroy_a_good_answer(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "no-such-directory" / "decisions.jsonl")

    # The model answered and the call is paid for; a failing disk must not turn
    # that into a failed decision.
    decision = QUESTIONS.ask(ReplayBackend(RECORDED), FIXTURE_STATE, log=log)

    assert decision["kind"].choice == "bugfix"


def test_describe_keeps_every_question_set_under_concurrency(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    sets = [
        td.QuestionSet(
            name=f"q{n}", version="1", questions={"a": td.Noul(instructions=f"question {n}?")}
        )
        for n in range(24)
    ]

    with td.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(log.describe, sets))

    sidecar = json.loads((tmp_path / "decisions.jsonl.questions.json").read_text())
    # A truncating read-modify-write outside the lock kept whichever finished
    # last, and every lost entry is a record whose wording nobody can recover.
    assert len(sidecar) == 24


def test_describe_survives_a_damaged_sidecar(tmp_path: Any) -> None:
    log = td.DecisionLog(tmp_path / "decisions.jsonl")
    (tmp_path / "decisions.jsonl.questions.json").write_text("{ not json")

    log.describe(QUESTIONS)

    sidecar = json.loads((tmp_path / "decisions.jsonl.questions.json").read_text())
    assert QUESTIONS.digest() in sidecar
