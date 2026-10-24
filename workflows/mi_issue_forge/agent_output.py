"""Parse the structured JSON block every Pixi turn of mi-issue-forge ends its answer with."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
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
        if isinstance(value, dict):
            candidate = value
        index = text.find("{", end)
    return candidate


def _load_object(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def dict_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]  # type: ignore[misc]


def choice(value: Any, allowed: tuple[str, ...], default: str) -> str:
    text = str(value or "").strip().lower()
    return text if text in allowed else default
