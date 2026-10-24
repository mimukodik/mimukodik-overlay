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


def _load_object(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None
