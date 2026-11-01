from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muhely_small_tasks import _validate_origin

WORKFLOW_NAME = "muhely_transcription"
WORKFLOW_PRINCIPAL = True


@dataclass
class Input:
    version: int = 0
    origin: dict[str, Any] = field(default_factory=dict)
    recordingId: str = ""
    language: str | None = None


class TranscriptionNotImplementedError(NotImplementedError):
    pass


async def handler(params: Input, ctx: Any) -> dict[str, Any]:
    if isinstance(params.version, bool) or params.version != 1:
        raise ValueError("version must be 1")
    _validate_origin(params.origin)
    if not isinstance(params.recordingId, str) or not params.recordingId.strip():
        raise ValueError("recordingId is required")
    if len(params.recordingId) > 500:
        raise ValueError("recordingId exceeds 500 characters")
    if params.language is not None and not isinstance(params.language, str):
        raise ValueError("language must be a string or null")
    raise TranscriptionNotImplementedError("TRANSCRIPTION_NOT_IMPLEMENTED")
