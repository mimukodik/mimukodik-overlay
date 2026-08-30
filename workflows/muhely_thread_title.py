"""Generate a short title for a Műhely chat thread."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muhely_small_tasks import run_workflow

WORKFLOW_NAME = "muhely_thread_title"
WORKFLOW_PRINCIPAL = True


@dataclass
class Input:
    version: int = 0
    origin: dict[str, Any] = field(default_factory=dict)
    message: str = ""


async def handler(params: Input, ctx: Any) -> dict[str, Any]:
    return await run_workflow("thread_title", params, ctx)
