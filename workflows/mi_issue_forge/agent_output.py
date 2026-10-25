"""Find the JSON block an agent answer of mi-issue-forge ends with (schemas.py checks it)."""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Return the last JSON object in `text`: a fenced block wins, else a bare object."""
    if not text:
        return None
    for block in reversed(_FENCE_RE.findall(text)):
        parsed = _load_object(block.strip())
        if parsed is not None:
            return parsed
    decoder = json.JSONDecoder()
    candidate: dict[str, Any] | None = None
    index = text.find("{")
    while index != -1:
        try:
            value, end = decoder.raw_decode(text, index)
        except ValueError:
            index = text.find("{", index + 1)
            continue
        candidate = value  # decoding from "{" always yields an object
        index = text.find("{", end)
    return candidate


def final_json_kind(text: str) -> str | None:
    """ "object" or "array": the type of the JSON the answer ends with.

    The last fenced block that parses wins; without one, the last JSON value
    in the text, when nothing but whitespace follows it. None otherwise.
    """
    if not text:
        return None
    for block in reversed(_FENCE_RE.findall(text)):
        try:
            value = json.loads(block.strip())
        except ValueError:
            continue
        return _kind(value)
    decoder = json.JSONDecoder()
    stripped = text.rstrip()
    for index in range(len(stripped) - 1, -1, -1):
        if stripped[index] not in "[{":
            continue
        try:
            value, end = decoder.raw_decode(stripped, index)
        except ValueError:
            continue
        if end == len(stripped):
            return _kind(value)
    return None


def _kind(value: Any) -> str | None:
    if isinstance(value, dict):
        return "object"
    return "array" if isinstance(value, list) else None


def _load_object(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None
