"""Find the JSON block an agent answer of mi-issue-forge ends with (schemas.py checks it)."""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_OPEN_FENCE_RE = re.compile(r"\A```(?:json)?[ \t]*\n(.*)\Z", re.DOTALL | re.IGNORECASE)
# Very deep nesting makes the decoder raise RecursionError instead of
# ValueError; both mean the text holds no usable JSON there.
_DECODE_ERRORS = (ValueError, RecursionError)
# Bracket depth above which a text without a fenced block is not searched for
# a final JSON value.
_MAX_BARE_DEPTH = 100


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
        except RecursionError:
            # Every "{" inside is nested too deep as well; skip the structure.
            index = text.find("{", _structure_end(text, index))
            continue
        except ValueError:
            index = text.find("{", index + 1)
            continue
        candidate = value  # decoding from "{" always yields an object
        index = text.find("{", end)
    return candidate


def final_json_kind(text: str) -> str | None:
    """ "object" or "array": the type of the JSON the answer ends with.

    The last fenced block (closed or not) decides when it parses, and also
    when it is a broken array, so a repair asks for an object instead of
    checking one of the array's elements. Otherwise the last fenced block that
    parses wins; without one, the last JSON value in the text, when nothing
    but whitespace follows it. A text whose last line opens an array that runs
    unparsed to a closing bracket at the end is a broken array too. None
    otherwise.
    """
    if not text:
        return None
    last = _last_fenced_block(text)
    if last is not None:
        try:
            return _kind(json.loads(last.strip()))
        except _DECODE_ERRORS:
            if last.lstrip().startswith("["):
                return "array"
    for block in reversed(_FENCE_RE.findall(text)):
        try:
            value = json.loads(block.strip())
        except _DECODE_ERRORS:
            continue
        return _kind(value)
    stripped = text.rstrip()
    if _nesting_exceeds(stripped, _MAX_BARE_DEPTH):
        # Decoding from every bracket of a very deep structure takes time
        # that grows with the square of its size; no real answer nests so deep.
        return None
    decoder = json.JSONDecoder()
    for index in range(len(stripped) - 1, -1, -1):
        if stripped[index] not in "[{":
            continue
        try:
            value, end = decoder.raw_decode(stripped, index)
        except _DECODE_ERRORS:
            continue
        if end == len(stripped):
            return _kind(value)
    start = _last_line_starting_with_array(stripped)
    if start is not None and stripped[start:].endswith("]"):
        return "array"
    return None


def _last_line_starting_with_array(text: str) -> int | None:
    """Index where the last line that opens an array of objects starts.

    A line whose first non-space character is "[" counts only when the next
    non-space character after the bracket, possibly on a later line, is "{";
    a bracketed word such as a prose reference is no array.
    """
    end = len(text)
    while end > 0:
        start = text.rfind("\n", 0, end) + 1
        line = text[start:end]
        bracket = start + len(line) - len(line.lstrip())
        if text[bracket : bracket + 1] == "[":
            if text[bracket + 1 :].lstrip().startswith("{"):
                return start
            return None
        end = start - 1
    return None


def _last_fenced_block(text: str) -> str | None:
    """The content of the text's last fenced block, also when it was never closed."""
    if text.count("```") % 2:
        tail = _OPEN_FENCE_RE.search(text[text.rindex("```") :])
        return tail.group(1) if tail else None
    blocks = _FENCE_RE.findall(text)
    return blocks[-1] if blocks else None


def _nesting_exceeds(text: str, limit: int) -> bool:
    """Whether the brackets of `text` ever nest deeper than `limit` (strings not excluded)."""
    depth = 0
    for char in text:
        if char in "[{":
            depth += 1
            if depth > limit:
                return True
        elif char in "]}":
            depth = max(depth - 1, 0)
    return False


def _structure_end(text: str, start: int) -> int:
    """Index after the bracket that closes the one at `start` (end of text if none)."""
    depth = 0
    in_string = escaped = False
    for pos in range(start, len(text)):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
            if depth == 0:
                return pos + 1
    return len(text)


def _kind(value: Any) -> str | None:
    if isinstance(value, dict):
        return "object"
    return "array" if isinstance(value, list) else None


def _load_object(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
    except _DECODE_ERRORS:
        return None
    return value if isinstance(value, dict) else None
