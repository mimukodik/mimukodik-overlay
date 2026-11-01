from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import shutil
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "engineering-principles"
SCRIPT = SKILL / "scripts" / "sync-principles"


def load():
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("sync_principles", str(SCRIPT))
    spec = importlib.util.spec_from_loader("sync_principles", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


sync = load()


def snapshot(root: Path = SKILL) -> dict:
    return json.loads((root / "source" / "principles.hu.json").read_text(encoding="utf-8"))


def copy_skill(tmp_path: Path) -> Path:
    root = tmp_path / "engineering-principles"
    shutil.copytree(SKILL, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def test_generated_files_and_translations_are_current():
    assert sync.main(["--check"]) == 0


def test_every_principle_has_a_reference_linked_from_the_index():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    ids = [row["id"] for row in snapshot()["principles"]]
    assert len(ids) == len(set(ids)) > 0
    for pid in ids:
        assert (SKILL / "references" / f"{pid}.md").is_file()
        assert f"(references/{pid}.md)" in skill


def test_only_confirmed_rows_without_attributions_are_snapshotted():
    rows = snapshot()["principles"]
    assert all(set(row) == {"id", "group", "name", "statement", "why", "violated_when"} for row in rows)


def test_a_changed_hungarian_row_makes_its_translation_stale(tmp_path, capsys):
    root = copy_skill(tmp_path)
    data = snapshot(root)
    data["principles"][0]["statement"] += " Módosítva."
    (root / "source" / "principles.hu.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert f"{data['principles'][0]['id']} is a stale translation" in capsys.readouterr().err


def test_a_hand_edited_reference_fails_the_check_and_is_rewritten(tmp_path):
    root = copy_skill(tmp_path)
    pid = snapshot(root)["principles"][0]["id"]
    path = root / "references" / f"{pid}.md"
    original = path.read_text(encoding="utf-8")
    path.write_text(original + "\nAn extra line.\n", encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert sync.main(["--root", str(root)]) == 0
    assert path.read_text(encoding="utf-8") == original


def test_an_unknown_reference_file_fails_the_check(tmp_path, capsys):
    root = copy_skill(tmp_path)
    (root / "references" / "stray.md").write_text("# Stray\n", encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert "references/stray.md" in capsys.readouterr().err


def readback(data: dict, extra_row: list[str] | None = None) -> dict:
    blocks = []
    for group in data["groups"]:
        blocks.append({"id": f"h-{group['key']}", "type": "rich-text", "data": {"markdown": f"## {group['heading']}"}})
        rows = [[f"**{r['name']}**", "🟢 FELHASZNÁLÓ", r["statement"], r["why"], r["violated_when"], "**Források:** x"]
                for r in data["principles"] if r["group"] == group["key"]]
        if extra_row and group is data["groups"][0]:
            rows.append(extra_row)
        columns = ["Elv", "Ki döntött", "Mit mondunk ki", "Miért?", "Mikor sérül?", "Honnan ered"]
        blocks.append({"id": group["key"], "type": "table", "data": {"columns": columns, "rows": rows}})
        for note in data["scope_notes"]:
            if note["group"] == group["key"]:
                blocks.append({"id": note["key"], "type": "callout", "data": {"tone": "decision", "body": note["text"]}})
    plan = {"id": data["source"]["plan"], "updatedAt": data["source"]["updated_at"], "content": {"blocks": blocks}}
    return {"planId": data["source"]["plan"], "plan": plan}


def test_import_rebuilds_the_snapshot_and_skips_proposals(tmp_path):
    root = copy_skill(tmp_path)
    data = snapshot(root)
    proposal = ["**Egy javaslat**", "🔵 JAVASLAT", "Szöveg.", "Mert.", "Ha nem.", ""]
    path = tmp_path / "readback.json"
    path.write_text(json.dumps(readback(data, proposal), ensure_ascii=False), encoding="utf-8")
    assert sync.main(["--import", str(path), "--root", str(root)]) == 0
    assert snapshot(root) == data
    assert sync.main(["--check", "--root", str(root)]) == 0


def test_a_new_confirmed_row_needs_an_id(tmp_path):
    root = copy_skill(tmp_path)
    data = snapshot(root)
    row = ["**Új elv**", "🟢 FELHASZNÁLÓ", "Szöveg.", "Mert.", "Ha nem.", ""]
    path = tmp_path / "readback.json"
    path.write_text(json.dumps(readback(data, row), ensure_ascii=False), encoding="utf-8")
    try:
        sync.main(["--import", str(path), "--root", str(root)])
    except SystemExit as exc:
        assert "Új elv" in str(exc)
    else:
        raise AssertionError("an unknown confirmed row must stop the import")
    assert sync.main(["--import", str(path), "--id", "Új elv=new-principle", "--root", str(root)]) == 0
    assert snapshot(root)["principles"][len([r for r in data["principles"] if r["group"] == data["groups"][0]["key"]])]["id"] == "new-principle"
    assert sync.main(["--check", "--root", str(root)]) == 1


def test_stamp_marks_a_rewritten_translation_current(tmp_path):
    root = copy_skill(tmp_path)
    data = snapshot(root)
    pid = data["principles"][0]["id"]
    data["principles"][0]["why"] += " Módosítva."
    (root / "source" / "principles.hu.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert sync.main(["--check", "--root", str(root)]) == 1
    assert sync.main(["--stamp", pid, "--root", str(root)]) == 0
    assert sync.main(["--check", "--root", str(root)]) == 0
    assert sync.main(["--stamp", "no-such-id", "--root", str(root)]) == 1
