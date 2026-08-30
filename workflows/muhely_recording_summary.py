"""Generate a structured summary for a Műhely recording."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muhely_small_tasks import run_workflow

WORKFLOW_NAME = "muhely_recording_summary"
WORKFLOW_PRINCIPAL = True


@dataclass
class Input:
    version: int = 0
    origin: dict[str, Any] = field(default_factory=dict)
    transcript: str = ""
    context: str | None = None
    language: str | None = None


async def handler(params: Input, ctx: Any) -> dict[str, Any]:
    return await run_workflow("summary", params, ctx)
