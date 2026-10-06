import hashlib
import json
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/docmost-design"
MANIFEST = json.loads((SKILL / "UPSTREAM.json").read_text())


def test_pinned_files_exist_and_are_unchanged():
    for relative, digest in MANIFEST["sha256"].items():
        file = SKILL / relative
        assert file.is_file() and not file.is_symlink(), relative
        assert hashlib.sha256(file.read_bytes()).hexdigest() == digest, relative


def test_no_file_added_or_removed_by_hand():
    on_disk = {
        file.relative_to(SKILL).as_posix()
        for file in SKILL.rglob("*")
        if file.is_file() or file.is_symlink()
    } - {"UPSTREAM.json"}
    assert on_disk == set(MANIFEST["sha256"])


def test_manifest_pins_the_release_and_license_is_present():
    assert MANIFEST["tag"] == "v0.5.1"
    assert MANIFEST["version"] == "0.5.1"
    assert MANIFEST["source"] == "https://github.com/mimukodik/mi-skill-docmost-design"
    assert MANIFEST["commit"] == "67b23dd115b0099db93e9479d135ae57113d4a7d"
    assert (SKILL / "LICENSE").is_file()
