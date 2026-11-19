"""Check that the shared wait instructions agree with the sandbox persona."""

from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "services/sandbox"


@pytest.mark.parametrize(
    "guide",
    [
        ROOT / ".agents/skills/berek-delivery/references/efficient-execution.md",
        SANDBOX / "brief-format.md",
    ],
)
def test_long_wait_uses_the_persona_yield_for_both_calls(guide: Path) -> None:
    persona = (SANDBOX / "SYSTEM_PROMPT.md").read_text(encoding="utf-8")
    pragma = re.search(r'`// @exec: \{"yield_time_ms": (\d+)\}`', persona)
    assert pragma

    guidance = guide.read_text(encoding="utf-8")
    assert pragma[0] in guidance
    assert f"`yield_time_ms: {pragma[1]}`" in guidance
    assert "`max_yield_time_ms`" in guidance
    assert "30-minute" in guidance
