"""Keep the checkpoint push and turn-end reporting rules in sync."""

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "guide",
    [
        ".agents/skills/berek-delivery/SKILL.md",
        "services/sandbox/run-stop-rules.md",
        "services/sandbox/SYSTEM_PROMPT.md",
        "services/sandbox/SYSTEM_PROMPT.forge.md",
    ],
)
def test_checkpoint_push_and_turn_end_report(guide: str) -> None:
    guidance = " ".join((ROOT / guide).read_text(encoding="utf-8").split())
    assert (
        "After every completed set or checkpoint commit, push the issue branch "
        "with `git push -u origin <branch>`"
    ) in guidance
    assert "A checkpoint push needs no PR, review or verdict." in guidance
    assert "Fix rounds commit on top. Never amend or rebase a pushed checkpoint" in guidance
    assert "Name the pushed SHA in the turn-end report." in guidance
    assert "If commits remain unpushed, say so in the first line." in guidance
