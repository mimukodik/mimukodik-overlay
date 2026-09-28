"""Every overlay skill has frontmatter an agent harness can route on."""

from __future__ import annotations

from pathlib import Path

import pytest

SKILLS = sorted((Path(__file__).resolve().parents[1] / ".agents" / "skills").glob("*/SKILL.md"))


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    assert text.startswith("---\n"), f"{path} has no frontmatter"
    block = text.split("---\n", 2)[1]
    fields: dict[str, str] = {}
    key = None
    for line in block.splitlines():
        if line and not line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip().removeprefix(">-").strip()
        elif key:
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


@pytest.mark.parametrize("path", SKILLS, ids=lambda p: p.parent.name)
def test_skill_frontmatter_is_routable(path: Path) -> None:
    fields = frontmatter(path)
    assert fields.get("name") == path.parent.name
    description = fields.get("description", "")
    assert description, f"{path} has no description"
    assert len(description) <= 1024


def test_docmost_authoring_does_not_claim_plans() -> None:
    fields = frontmatter(next(p for p in SKILLS if p.parent.name == "docmost-authoring"))
    assert "Plan app" in fields["description"]
    assert "plans and design notes in Docmost" not in fields["description"]
