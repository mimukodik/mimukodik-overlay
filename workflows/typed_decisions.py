"""Typed decisions: one state, several typed questions, calibrated answers.

A System One model answers typed questions about a state and returns a
probability for each. It writes nothing and explains nothing, so callers use it
to decide things *about* work, never to do the work.

The module owns three things the callers must not each reinvent: the wire
format, a connection pool, and the decision log. Nothing outside it names the
vendor or the endpoint.
"""

from __future__ import annotations

import dataclasses
import hashlib
import http.client
import json
import os
import random
import threading
import time
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

CONTRACT_VERSION = 1

DEFAULT_MODEL = "jev-latest"
DEFAULT_HOST = "api.typesafe.ai"
DEFAULT_PATH = "/v1/systemone"
DEFAULT_TIMEOUT_S = 10.0

MAX_ATTEMPTS = 3
RETRY_STATUSES = frozenset((408, 429, 500, 502, 503, 504, 529))
MAX_RETRY_AFTER_S = 30.0
BACKOFF_INITIAL_S = 0.5
BACKOFF_MAX_S = 8.0

# The model's context window is 32k tokens. A caller that exceeds it has a bug
# in how it slices its state; truncating here would turn that bug into a
# confident answer about a fragment.
MAX_STATE_CHARS = 90_000

Source = Literal["model", "fallback", "error"]


class DecisionError(RuntimeError):
    """Base for every failure that leaves a caller without a real answer.

    ``attempts`` is how many requests were actually spent, or ``None`` when
    the failure happened before any were. A record must not guess it: "we do
    not know" and "we retried to the limit" read identically once written down.
    """

    def __init__(self, message: str, *, attempts: int | None = None) -> None:
        super().__init__(message)
        self.attempts = attempts


class DecisionUnavailable(DecisionError):
    """Transport failure, timeout, or retries exhausted."""


class DecisionMalformed(DecisionError):
    """The service answered, but not in a shape we can read."""


class StateTooLarge(DecisionError):
    """The caller's state exceeds the model's context window."""


@dataclasses.dataclass(frozen=True)
class Noul:
    """A yes/no question. The answer is the probability that it is true."""

    instructions: str
    criteria: Mapping[str, str] | None = None

    def payload(self) -> dict[str, Any]:
        body: dict[str, Any] = {"type": "noul", "instructions": self.instructions}
        if self.criteria:
            body["criteria"] = dict(self.criteria)
        return body


@dataclasses.dataclass(frozen=True)
class Choice:
    """Pick one of several named options."""

    instructions: str
    criteria: Mapping[str, str]

    def payload(self) -> dict[str, Any]:
        if len(self.criteria) < 2:
            raise ValueError("a choice needs at least two options")
        return {
            "type": "choice",
            "instructions": self.instructions,
            "criteria": dict(self.criteria),
        }


@dataclasses.dataclass(frozen=True)
class Score:
    """Place the state on an ordered scale. Levels read low to high."""

    instructions: str
    criteria: Sequence[str]

    def payload(self) -> dict[str, Any]:
        if len(self.criteria) < 2:
            raise ValueError("a score needs at least two levels")
        return {
            "type": "score",
            "instructions": self.instructions,
            "criteria": list(self.criteria),
        }


Question = Noul | Choice | Score


@dataclasses.dataclass(frozen=True)
class NoulAnswer:
    probability: float

    @property
    def certainty(self) -> float:
        """Distance from an even split, rescaled to 0..1.

        Derived here, not returned by the model: a noul answer carries only its
        probability. Do not present this next to a choice or score
        ``confidence`` as though the service produced both.
        """
        return abs(self.probability - 0.5) * 2


@dataclasses.dataclass(frozen=True)
class ChoiceAnswer:
    choice: str
    confidence: float
    probabilities: Mapping[str, float]


@dataclasses.dataclass(frozen=True)
class ScoreAnswer:
    score: float
    confidence: float
    legend: Mapping[str, str]
    probabilities: Mapping[str, float]


Answer = NoulAnswer | ChoiceAnswer | ScoreAnswer


@dataclasses.dataclass(frozen=True)
class Decision:
    answers: Mapping[str, Answer]
    model: str
    backend: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    attempts: int

    def __getitem__(self, key: str) -> Answer:
        return self.answers[key]


class Backend(Protocol):
    name: str

    def run(self, state: Any, questions: Mapping[str, Question]) -> tuple[dict[str, Any], int]:
        """Return the decoded response body and the number of attempts spent."""


def _sleep_for(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            return min(MAX_RETRY_AFTER_S, max(0.0, float(retry_after)))
        except ValueError:
            pass
    backoff = min(BACKOFF_MAX_S, BACKOFF_INITIAL_S * (2**attempt))
    return backoff * (0.5 + random.random() / 2)


class TypeSafeBackend:
    """Talks to the System One HTTP API over a per-thread kept-alive connection.

    Connection reuse is not a micro-optimisation here: measured from Budapest a
    fresh TLS handshake costs ~790 ms against ~300 ms warm, and a per-hunk
    fan-out pays it on every call. ``http.client`` connections are not
    thread-safe, so each worker thread keeps its own.
    """

    name = "typesafe"

    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str = DEFAULT_MODEL,
        host: str = DEFAULT_HOST,
        path: str = DEFAULT_PATH,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        key = api_key or os.environ.get("TYPESAFE_API_KEY", "")
        if not key.strip():
            raise ValueError("TYPESAFE_API_KEY is not set")
        self._key = key.strip()
        self._model = model
        self._host = host
        self._path = path
        self._timeout_s = timeout_s
        self._local = threading.local()

    def _connection(self) -> http.client.HTTPSConnection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = http.client.HTTPSConnection(self._host, timeout=self._timeout_s)
            self._local.conn = conn
        return conn

    def _drop_connection(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            finally:
                self._local.conn = None

    def close(self) -> None:
        self._drop_connection()

    def run(self, state: Any, questions: Mapping[str, Question]) -> tuple[dict[str, Any], int]:
        body = json.dumps(
            {
                "model": self._model,
                "state": state,
                "questions": {name: q.payload() for name, q in questions.items()},
            }
        )
        if len(body) > MAX_STATE_CHARS:
            raise StateTooLarge(
                f"request body is {len(body)} characters; slice the state instead of truncating it"
            )
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
        }
        last: Exception | None = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                conn = self._connection()
                conn.request("POST", self._path, body, headers)
                response = conn.getresponse()
                raw = response.read()
                status = response.status
                if status in RETRY_STATUSES:
                    last = DecisionUnavailable(
                        f"HTTP {status} from the decision service", attempts=attempt + 1
                    )
                    if attempt + 1 < MAX_ATTEMPTS:
                        time.sleep(_sleep_for(attempt, response.getheader("retry-after")))
                        continue
                    raise last
                if status >= 400:
                    # A 4xx that is not in the retry set is a caller error and
                    # will not improve on the next attempt.
                    raise DecisionUnavailable(
                        f"HTTP {status} from the decision service", attempts=attempt + 1
                    )
                try:
                    return json.loads(raw), attempt + 1
                except json.JSONDecodeError as error:
                    raise DecisionMalformed(
                        "response body was not JSON", attempts=attempt + 1
                    ) from error
            except (http.client.HTTPException, OSError) as error:
                # A pooled connection can be closed by the far end between
                # calls; drop it so the next attempt dials afresh.
                self._drop_connection()
                last = DecisionUnavailable(
                    str(error) or error.__class__.__name__, attempts=attempt + 1
                )
                if attempt + 1 < MAX_ATTEMPTS:
                    time.sleep(_sleep_for(attempt, None))
                    continue
                raise last from error
        raise last or DecisionUnavailable("no attempt was made")


def _parse_answers(payload: Mapping[str, Any], questions: Mapping[str, Question]) -> dict[str, Answer]:
    raw = payload.get("answers")
    if not isinstance(raw, Mapping):
        raise DecisionMalformed("response carried no answers object")
    missing = sorted(set(questions) - set(raw))
    if missing:
        raise DecisionMalformed(f"no answer for {', '.join(missing)}")
    answers: dict[str, Answer] = {}
    for name, question in questions.items():
        item = raw[name]
        if not isinstance(item, Mapping):
            raise DecisionMalformed(f"answer for {name} was not an object")
        try:
            if isinstance(question, Noul):
                answers[name] = NoulAnswer(probability=float(item["noul"]))
            elif isinstance(question, Choice):
                answers[name] = ChoiceAnswer(
                    choice=str(item["choice"]),
                    confidence=float(item["confidence"]),
                    probabilities={str(k): float(v) for k, v in item["probabilities"].items()},
                )
            else:
                answers[name] = ScoreAnswer(
                    score=float(item["score"]),
                    confidence=float(item["confidence"]),
                    legend={str(k): str(v) for k, v in item.get("legend", {}).items()},
                    probabilities={str(k): float(v) for k, v in item["probabilities"].items()},
                )
        except (KeyError, TypeError, ValueError) as error:
            raise DecisionMalformed(f"answer for {name} was not the shape {question.__class__.__name__} expects") from error
    return answers


def state_digest(state: Any) -> str:
    """Stable hash of a state, so a record can identify it without storing it."""
    encoded = json.dumps(state, sort_keys=True, default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


@dataclasses.dataclass
class QuestionSet:
    """A named, versioned set of questions, so a later change is visible.

    The version belongs to the questions, not the code: rewording an
    instruction changes what the recorded probabilities mean, and comparing
    across that change without noticing is the failure this guards.
    """

    name: str
    version: str
    questions: Mapping[str, Question]

    def ask(
        self,
        backend: Backend,
        state: Any,
        *,
        log: DecisionLog | None = None,
        source_ref: str | None = None,
    ) -> Decision:
        started = time.perf_counter()
        attempts: int | None = None
        try:
            payload, attempts = backend.run(state, self.questions)
            answers = _parse_answers(payload, self.questions)
        except DecisionError as error:
            if log is not None:
                log.append(
                    self._record(
                        source="error",
                        source_ref=source_ref,
                        state=state,
                        answers={},
                        model=None,
                        backend=backend.name,
                        latency_ms=(time.perf_counter() - started) * 1000,
                        usage={},
                        attempts=getattr(error, "attempts", None) or attempts,
                        error=f"{error.__class__.__name__}: {error}",
                    )
                )
            raise
        latency_ms = (time.perf_counter() - started) * 1000
        usage = payload.get("usage") or {}
        decision = Decision(
            answers=answers,
            model=str(payload.get("model", "")),
            backend=backend.name,
            latency_ms=latency_ms,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            attempts=attempts,
        )
        if log is not None:
            log.append(
                self._record(
                    source="model",
                    source_ref=source_ref,
                    state=state,
                    answers=answers,
                    model=decision.model,
                    backend=backend.name,
                    latency_ms=latency_ms,
                    usage=usage,
                    attempts=attempts,
                    error=None,
                )
            )
        return decision

    def _record(
        self,
        *,
        source: Source,
        source_ref: str | None,
        state: Any,
        answers: Mapping[str, Answer],
        model: str | None,
        backend: str,
        latency_ms: float,
        usage: Mapping[str, Any],
        attempts: int | None,
        error: str | None,
    ) -> dict[str, Any]:
        return {
            "contract_version": CONTRACT_VERSION,
            "question_set": self.name,
            "question_set_version": self.version,
            "source_ref": source_ref,
            "state_sha256": state_digest(state),
            "answers": {name: _answer_json(a) for name, a in answers.items()},
            "model": model,
            "backend": backend,
            "latency_ms": round(latency_ms, 1),
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "attempts": attempts,
            "source": source,
            "error": error,
            # Filled in later, when a person accepts, corrects or overrides the
            # decision. Absent is not the same as "nobody disagreed".
            "human_outcome": None,
            "created_at": datetime.now(UTC).isoformat(),
        }


def _answer_json(answer: Answer) -> dict[str, Any]:
    if isinstance(answer, NoulAnswer):
        return {"type": "noul", "noul": answer.probability}
    if isinstance(answer, ChoiceAnswer):
        return {
            "type": "choice",
            "choice": answer.choice,
            "confidence": answer.confidence,
            "probabilities": dict(answer.probabilities),
        }
    return {
        "type": "score",
        "score": answer.score,
        "confidence": answer.confidence,
        "legend": dict(answer.legend),
        "probabilities": dict(answer.probabilities),
    }


class DecisionLog:
    """Append-only JSONL. One line per call, including the calls that failed.

    A failed call is recorded as ``source: "error"`` with no answers. Dropping
    it would leave a log in which every recorded decision succeeded, which is
    the reading it must never support.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = str(path)
        self._lock = threading.Lock()

    @property
    def path(self) -> str:
        return self._path

    def append(self, record: Mapping[str, Any]) -> None:
        line = json.dumps(record, sort_keys=True) + "\n"
        with self._lock, open(self._path, "a", encoding="utf-8") as handle:
            handle.write(line)

    def record_fallback(
        self,
        *,
        question_set: QuestionSet,
        state: Any,
        source_ref: str | None,
        reason: str,
    ) -> None:
        """Log that a caller's deterministic path answered instead of the model."""
        self.append(
            question_set._record(
                source="fallback",
                source_ref=source_ref,
                state=state,
                answers={},
                model=None,
                backend="fallback",
                latency_ms=0.0,
                usage={},
                attempts=0,
                error=reason,
            )
        )

    def read(self) -> list[dict[str, Any]]:
        if not os.path.exists(self._path):
            return []
        with open(self._path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


def ask_many(
    question_set: QuestionSet,
    backend: Backend,
    items: Iterable[tuple[str, Any]],
    *,
    log: DecisionLog | None = None,
    workers: int = 4,
) -> list[tuple[str, Decision | DecisionError]]:
    """Ask the same questions about many states, bounded to ``workers`` threads.

    Failures come back in place rather than cancelling the batch, so a caller
    can report how much of its population actually got an answer. Keep
    ``workers`` low: bursts above roughly four or five requests per second draw
    rate limits.
    """
    pairs = list(items)

    def one(pair: tuple[str, Any]) -> tuple[str, Decision | DecisionError]:
        ref, state = pair
        try:
            return ref, question_set.ask(backend, state, log=log, source_ref=ref)
        except DecisionError as error:
            return ref, error

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(one, pairs))
