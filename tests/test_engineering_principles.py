from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import shutil
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "engineering-principles"
SCRIPT = SKILL / "scripts" / "sync-principles"
SKILL_MD_MAX_LINES = 100


def load():
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("sync_principles", str(SCRIPT))
    spec = importlib.util.spec_from_loader("sync_principles", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


sync = load()


def source(root: Path = SKILL) -> dict:
    return json.loads((root / "source" / "principles.json").read_text(encoding="utf-8"))


def write_source(root: Path, data: dict) -> None:
    (root / "source" / "principles.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def copy_skill(tmp_path: Path) -> Path:
    root = tmp_path / "engineering-principles"
    shutil.copytree(SKILL, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def test_generated_files_are_current():
    assert sync.main(["--check"]) == 0


def test_skill_md_stays_within_its_line_budget():
    lines = len((SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines())
    assert lines <= SKILL_MD_MAX_LINES, (
        f"SKILL.md has {lines} lines, over {SKILL_MD_MAX_LINES}: shorten an entry, merge two principles, "
        "or raise SKILL_MD_MAX_LINES on purpose"
    )


def test_the_source_is_the_only_file_in_source():
    assert sorted(p.name for p in (SKILL / "source").iterdir()) == ["principles.json"]


def test_every_principle_has_a_reference_linked_from_the_index():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    ids = [p["id"] for p in source()["principles"]]
    assert len(ids) == len(set(ids)) > 0
    for pid in ids:
        assert (SKILL / "references" / f"{pid}.md").is_file()
        assert f"(references/{pid}.md)" in skill


def test_a_changed_principle_fails_the_check_until_regenerated(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = source(root)
    pid = data["principles"][0]["id"]
    data["principles"][0]["statement"] += " Changed."
    write_source(root, data)
    assert sync.main(["--check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert f"references/{pid}.md: out of date" in err
    assert "SKILL.md: out of date" in err
    assert sync.main(["--root", str(root)]) == 0
    assert "Changed." in (root / "references" / f"{pid}.md").read_text(encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 0


def test_a_hand_edited_reference_fails_the_check_and_is_rewritten(tmp_path):
    root = copy_skill(tmp_path)
    pid = source(root)["principles"][0]["id"]
    path = root / "references" / f"{pid}.md"
    original = path.read_text(encoding="utf-8")
    path.write_text(original + "\nAn extra line.\n", encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert path.read_text(encoding="utf-8") == original + "\nAn extra line.\n"
    assert sync.main(["--root", str(root)]) == 0
    assert path.read_text(encoding="utf-8") == original


def test_an_unknown_reference_file_fails_the_check(tmp_path, capsys):
    root = copy_skill(tmp_path)
    (root / "references" / "stray.md").write_text("# Stray\n", encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert "references/stray.md" in capsys.readouterr().err


def test_an_id_reserved_for_a_hand_written_reference_is_rejected(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = source(root)
    review = (root / "references" / "review.md").read_bytes()
    data["principles"][0]["id"] = "review"
    write_source(root, data)
    assert sync.main(["--root", str(root)]) == 1
    assert "reserved" in capsys.readouterr().err
    assert (root / "references" / "review.md").read_bytes() == review


def test_a_scope_note_outside_its_principles_group_is_rejected(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = source(root)
    first, other = data["principles"][0], next(p for p in data["principles"] if p["group"] != data["principles"][0]["group"])
    note = {"key": "a-note", "group": first["group"], "applies_to": other["id"], "text": "A note."}
    data["scope_notes"].append(note)
    write_source(root, data)
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert note["key"] in capsys.readouterr().err


def test_a_scope_note_is_rendered_under_its_group_and_principle(tmp_path):
    root = copy_skill(tmp_path)
    data = source(root)
    first = data["principles"][0]
    data["scope_notes"].append({"key": "a-note", "group": first["group"], "applies_to": first["id"], "text": "A note."})
    write_source(root, data)
    assert sync.main(["--root", str(root)]) == 0
    assert "## Scope\n\nA note." in (root / "references" / f"{first['id']}.md").read_text(encoding="utf-8")
    assert "\nA note.\n" in (root / "SKILL.md").read_text(encoding="utf-8")


def test_a_principle_in_an_unknown_group_is_rejected(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = source(root)
    data["principles"][0]["group"] = "no-such-group"
    write_source(root, data)
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert "unknown group" in capsys.readouterr().err


def test_duplicate_ids_and_missing_fields_are_rejected(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = source(root)
    data["principles"].append(dict(data["principles"][0]))
    write_source(root, data)
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert "duplicate ids" in capsys.readouterr().err
    data = source(copy_skill(tmp_path / "second"))
    del data["principles"][0]["why"]
    root = tmp_path / "second" / "engineering-principles"
    write_source(root, data)
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert "must have exactly the fields" in capsys.readouterr().err
