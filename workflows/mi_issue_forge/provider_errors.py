"""Failed agent turns that are the model provider's fault, and their reset time.

The workflow host raises a failed turn with the terminal event's detail
(`.detail`: `status`, and when the run reported them `error`, `error_code`,
`reason`). A provider or server error (429, 5xx, overload, a dropped model
stream, a model-API timeout) is waited out and the turn goes on in the same
sandbox; any other failure, and a failure with no detail (the sandbox did not
start, the session was lost), keeps the retry in a new sandbox.

The classification follows porta's run-failure card
(`packages/rendering/src/run-failure.ts`): Codex's `error_code` first, then the
error text and the HTTP status of a provider error body. Claude Code reports
the status as `API Error: <status>` and an Anthropic error type
(`overloaded_error`, `rate_limit_error`, `api_error`, `timeout_error`).

Reset times the error text may give: Claude Code's `usage limit reached|<unix
seconds>`, "try again in" / "retry after" followed by a duration (for example
`20s`, `1m30s`, `2 hours`, `2 days 3 hours`), `retry-after: <seconds>`, and "reset(s) (at)"
followed by an ISO 8601 time.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

FAILED = "session.execution_failed"

#: Codex error codes (`codexErrorInfo`) that are the provider's fault.
CODES = {
    "serverOverloaded": "capacity",
    "usageLimitExceeded": "usage_limit",
    "internalServerError": "server_error",
    "responseStreamDisconnected": "stream_dropped",
    "responseStreamConnectionFailed": "stream_dropped",
    "httpConnectionFailed": "stream_dropped",
}
#: Anthropic API error types (Claude Code's `API Error: ...` body).
ANTHROPIC_TYPES = {
    "overloaded_error": "capacity",
    "rate_limit_error": "usage_limit",
    "api_error": "server_error",
    "timeout_error": "timeout",
}
#: One sentence per kind, for the agent and for people.
DESCRIPTIONS = {
    "capacity": "the model is at capacity",
    "usage_limit": "the usage limit was reached",
    "server_error": "the model provider had an internal error",
    "stream_dropped": "the connection to the model dropped",
    "timeout": "the model API timed out",
}

_STATUS_RE = re.compile(r"API Error: (\d{3})\b")
_EPOCH_RE = re.compile(r"limit reached\|(\d{10})\b", re.IGNORECASE)
_UNIT = r"(?:ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?|d|days?)"
_DURATION_RE = re.compile(
    rf"(?:try again|retry) (?:in|after) ((?:\d+(?:\.\d+)?\s*{_UNIT}(?![A-Za-z])\s*)+)",
    re.IGNORECASE,
)
_PART_RE = re.compile(rf"(\d+(?:\.\d+)?)\s*({_UNIT})(?![A-Za-z])", re.IGNORECASE)
_RETRY_AFTER_RE = re.compile(r"retry-after:?\s*(\d+)\b", re.IGNORECASE)
_ISO_RE = re.compile(
    r"resets?(?: at)?\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
    r"(?:Z|[+-]\d{2}:?\d{2}))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProviderFailure:
    kind: str
    #: Seconds from now until the provider's limit resets, when the error says.
    reset_in: float | None
    #: Unix time of the reset the error gave (also when it already passed).
    reset_at: float | None

    @property
    def description(self) -> str:
        return DESCRIPTIONS[self.kind]

    @property
    def reset_passed(self) -> bool:
        """The error gave a reset time that is already over."""
        return self.reset_at is not None and self.reset_in is None


def provider_failure(
    detail: Mapping[str, Any] | None, now: float
) -> ProviderFailure | None:
    """The provider failure behind a failed turn, or None for any other failure."""
    if (
        not detail
        or detail.get("status") != FAILED
        or str(detail.get("reason") or "").strip()
    ):
        # No terminal event, a cancelled turn, or a run stopped at its limit.
        return None
    text = str(detail.get("error") or "")
    kind = _kind(text, str(detail.get("error_code") or "").strip())
    if kind is None:
        return None
    reset_at = _reset_at(text, now)
    return ProviderFailure(
        kind=kind,
        reset_in=None if reset_at is None or reset_at <= now else reset_at - now,
        reset_at=reset_at,
    )


def _kind(text: str, code: str) -> str | None:
    if re.search(r"ran out of memory", text, re.IGNORECASE):
        return None
    if code in CODES:
        return CODES[code]
    status, error_type = _status_and_type(text)
    if error_type in ANTHROPIC_TYPES:
        return ANTHROPIC_TYPES[error_type]
    if re.search(r"at capacity|overloaded", text, re.IGNORECASE) or status in (
        503,
        529,
    ):
        return "capacity"
    if re.search(r"usage limit|rate limit", text, re.IGNORECASE) or status == 429:
        return "usage_limit"
    if re.search(r"context window|context_length", text, re.IGNORECASE):
        return None
    if re.search(r"stream disconnected|Reconnecting\.\.\.", text, re.IGNORECASE):
        return "stream_dropped"
    if re.search(r"request timed out|APITimeoutError", text, re.IGNORECASE):
        return "timeout"
    if status is not None and status >= 500:
        return "server_error"
    return None


def _status_and_type(text: str) -> tuple[int | None, str]:
    """The HTTP status and error type of a provider error in the text."""
    status: int | None = None
    error_type = ""
    match = _STATUS_RE.search(text)
    if match:
        status = int(match.group(1))
    body = _json_body(text)
    if body is not None:
        if isinstance(body.get("status"), int):
            status = body["status"]
        error = body.get("error")
        if isinstance(error, dict):
            error_type = str(error.get("type") or "")
    return status, error_type


def _json_body(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    end = text.rfind("}")
    while start >= 0 and end > start:
        try:
            value = json.loads(text[start : end + 1])
        except ValueError:
            end = text.rfind("}", start, end)
            continue
        return value if isinstance(value, dict) else None
    return None


def _reset_at(text: str, now: float) -> float | None:
    """The Unix time of the reset the text gives, or None."""
    match = _EPOCH_RE.search(text)
    if match:
        return float(match.group(1))
    match = _DURATION_RE.search(text)
    if match:
        return now + sum(
            _seconds(float(n), unit) for n, unit in _PART_RE.findall(match.group(1))
        )
    match = _RETRY_AFTER_RE.search(text)
    if match:
        return now + float(match.group(1))
    match = _ISO_RE.search(text)
    if match:
        stamp = match.group(1).replace("Z", "+00:00")
        return datetime.fromisoformat(stamp).timestamp()
    return None


def _seconds(value: float, unit: str) -> float:
    unit = unit.lower()
    if unit.startswith(("ms", "milli")):
        return value / 1000
    if unit.startswith("d"):
        return value * 86400
    if unit.startswith("h"):
        return value * 3600
    if unit.startswith("m"):
        return value * 60
    return value
