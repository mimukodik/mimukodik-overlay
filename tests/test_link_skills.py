"""Desktop links follow the skills that remain in this checkout."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/link-skills"


@pytest.mark.parametrize("with_codex", [False, True])
def test_link_mode_prunes_only_its_own_dangling_links(tmp_path, with_codex):
    checkout = tmp_path / "checkout"
    (checkout / "scripts").mkdir(parents=True)
    script = checkout / "scripts/link-skills"
    shutil.copyfile(SCRIPT, script)
    home = tmp_path / "home"
    harnesses = [home / ".agents/skills", home / ".claude/skills"]
    if with_codex:
        codex = home / ".codex/skills"
        codex.mkdir(parents=True)
        harnesses.append(codex)
    for directory in (".agents/skills", "local-skills"):
        for state in ("retired", "live"):
            (checkout / directory / f"{state}-{Path(directory).name}").mkdir(parents=True)

    def run(*args):
        return subprocess.run(
            ["bash", str(script), *args],
            env={**os.environ, "HOME": str(home)},
            text=True, capture_output=True, check=True,
        )

    run()
    retired = []
    live = {}
    kept = {}
    for harness in harnesses:
        for name in ("retired-skills", "retired-local-skills"):
            link = harness / name
            assert link.is_symlink() and link.exists()
            retired.append(link)
        for name in ("live-skills", "live-local-skills"):
            link = harness / name
            live[link] = link.readlink()
        elsewhere = harness / "elsewhere"
        elsewhere.symlink_to(tmp_path / "missing-elsewhere")
        kept[elsewhere] = elsewhere.readlink()
        outside = tmp_path / "live-elsewhere"
        outside.mkdir(exist_ok=True)
        foreign_live = harness / "foreign-live"
        foreign_live.symlink_to(outside)
        live[foreign_live] = foreign_live.readlink()
        alias = harness / "alias"
        alias.symlink_to(checkout / ".agents/skills/other-name")
        kept[alias] = alias.readlink()
        if harness != home / ".claude/skills":
            relative = harness / "relative"
            relative.symlink_to("../../.agents/skills/relative")
            kept[relative] = relative.readlink()
        real = harness / "real"
        real.mkdir()
        (real / "sentinel").write_text("keep")

    # Absolute targets are also recognized in the Claude skills directory.
    for directory in (".agents/skills", "local-skills"):
        name = f"absolute-{Path(directory).name}"
        link = home / ".claude/skills" / name
        link.symlink_to(checkout / directory / name)
        retired.append(link)
    (checkout / ".agents/skills/retired-skills").rmdir()
    (checkout / "local-skills/retired-local-skills").rmdir()

    kept_inodes = {link: link.lstat().st_ino for link in {**kept, **live}}
    run_result = run()
    assert {line for line in run_result.stdout.splitlines() if line.startswith("pruned  ")} == {
        f"pruned  {link}" for link in retired
    }
    assert all(not link.is_symlink() and not link.exists() for link in retired)
    for link, target in {**kept, **live}.items():
        assert link.is_symlink() and link.readlink() == target
        assert link.lstat().st_ino == kept_inodes[link]
    assert all(link.exists() for link in live)
    assert all((harness / "real/sentinel").read_text() == "keep" for harness in harnesses)
    assert "pruned  " not in run().stdout
    if not with_codex:
        assert not (home / ".codex/skills").exists()
