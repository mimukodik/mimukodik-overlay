import hashlib
import json
from pathlib import Path

import pytest


SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
MIBOLT_COMMIT = "bb6df21eaf3a7b636e6f2eddba357aaec8f9c601"
DIRECTORIES = sorted(p.name for p in SKILLS.glob("mibolt-*") if p.is_dir())
EXPECTED = [
    "mibolt-admin-frontend",
    "mibolt-backend-code-standards",
    "mibolt-commerce-backend",
    "mibolt-cross-package-changes",
    "mibolt-frontend-code-standards",
    "mibolt-project-map",
    "mibolt-shop-frontend",
    "mibolt-verification",
    "mibolt-workspace-ops",
]


def test_the_nine_mibolt_skills_are_vendored():
    assert DIRECTORIES
    assert DIRECTORIES == EXPECTED


@pytest.mark.parametrize("name", DIRECTORIES)
def test_pinned_distribution_is_complete_and_unchanged(name):
    skill = SKILLS / name
    manifest = json.loads((skill / "UPSTREAM.json").read_text())
    for relative, digest in manifest["sha256"].items():
        file = skill / relative
        assert file.is_file() and not file.is_symlink(), relative
        assert hashlib.sha256(file.read_bytes()).hexdigest() == digest, relative
    on_disk = {
        file.relative_to(skill).as_posix()
        for file in skill.rglob("*")
        if file.is_file() or file.is_symlink()
    } - {"UPSTREAM.json"}
    assert on_disk == set(manifest["sha256"])
    assert manifest["source"] == "https://github.com/mimukodik/mi-bolt"
    assert manifest["commit"] == MIBOLT_COMMIT
    assert manifest["path"] == f".agents/skills/{name}"
