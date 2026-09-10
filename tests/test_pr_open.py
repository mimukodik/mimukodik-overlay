from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery" / "scripts" / "pr-open"


def load():
    loader = importlib.machinery.SourceFileLoader("pr_open", str(SCRIPT))
    spec = importlib.util.spec_from_loader("pr_open", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


pr_open = load()


def test_body_starts_with_part_of_and_ends_with_requester():
    body = pr_open.compose_body(
        issue="PX-653", why="Because.", verification="pnpm typecheck\n  ok", requester="Greg, delegating PX-653 from Linear", fixes=False
    )
    lines = body.splitlines()
    assert lines[0] == "Part of PX-653"
    assert "## Why" in lines and "## Verification" in lines
    assert lines[-1] == "Prompted by: Greg, delegating PX-653 from Linear"


def test_fixes_replaces_part_of_and_requester_is_optional():
    body = pr_open.compose_body(issue="PX-1", why="w", verification="", requester=None, fixes=True)
    assert body.startswith("Fixes PX-1\n")
    assert "Prompted by" not in body
    assert "No checks were run." in body


def test_branch_must_carry_the_identifier():
    assert pr_open.branch_carries_issue("pixi/px-653-practices-1788000000", "PX-653")
    assert pr_open.branch_carries_issue("greg/px-653-overlay", "PX-653")
    assert not pr_open.branch_carries_issue("pixi/document-surfaces-1788000000", "PX-653")


def test_default_base_is_deploy_for_porta_only():
    assert pr_open.default_base("mimukodik/porta") == "deploy"
    assert pr_open.default_base("mimukodik/muhely") == "main"


def test_dry_run_prints_command_and_body(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("Because the drill says so.\n", encoding="utf-8")
    verify = tmp_path / "verify.md"
    verify.write_text("bash test.sh\n  all green\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            "--repo", "mimukodik/porta", "--issue", "PX-653", "--title", "docs: example",
            "--why-file", str(why), "--verification-file", str(verify),
            "--requester", "Greg", "--head", "pixi/px-653-example-1", "--dry-run",
        ],
        capture_output=True, text=True, check=True,
    )
    command, _, body = result.stdout.partition("---\n")
    assert command.startswith("gh pr create --repo mimukodik/porta --base deploy --head pixi/px-653-example-1 --title docs: example --body-file ")
    assert "/pr-open-" in command  # temp file outside any repository
    assert body.startswith("Part of PX-653\n")
    assert "all green" in body and body.rstrip().endswith("Prompted by: Greg")


def test_refuses_branch_without_identifier(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("w\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/berek", "--issue", "PX-653", "--title", "t",
         "--why-file", str(why), "--head", "pixi/no-identifier-1", "--dry-run"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "does not carry PX-653" in result.stderr


def test_refuses_malformed_issue(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("w\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/berek", "--issue", "653", "--title", "t",
         "--why-file", str(why), "--head", "pixi/px-653-x", "--dry-run"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2


def test_visual_body_preserves_order_and_markdown():
    preview = "[HU](https://preview.example/) · [EN](https://preview.example/en/)"
    visual = "![Desktop](https://preview.example/story.png)\n\n[Mobile](https://preview.example/mobile.png)"
    body = pr_open.compose_body(
        issue="PX-807", why="Explain the workflow.", verification="Browser checks passed.",
        requester="Greg", fixes=False, preview=preview, visual_recap=visual,
    )
    assert body == (
        f"Part of PX-807\n\n{preview}\n\n## Why\nExplain the workflow.\n\n"
        f"### Visual recap\n\n{visual}\n\n## Verification\nBrowser checks passed.\n\n"
        "Prompted by: Greg\n"
    )


def test_blank_visual_inputs_keep_nonvisual_body_unchanged():
    args = dict(issue="PX-807", why="Fix delivery.", verification="Checks passed.", requester=None, fixes=False)
    assert pr_open.compose_body(**args, preview=" \n", visual_recap="\n") == pr_open.compose_body(**args)


def test_dry_run_reads_optional_visual_files(tmp_path):
    content = {
        "why": "A concrete reason.",
        "preview": "[Preview](https://preview.example/)",
        "visual-recap": "![Result](https://preview.example/result.png)\n\n[Mobile](https://preview.example/mobile.png)",
    }
    files = []
    for name, text in content.items():
        path = tmp_path / f"{name}.md"
        path.write_text(text + "\n", encoding="utf-8")
        files.extend([f"--{name}-file", str(path)])
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/sites", "--issue", "PX-807",
         "--title", "feat: explain work", "--head", "greg/px-807-story", "--dry-run", *files],
        capture_output=True, text=True, check=True,
    )
    _, _, body = result.stdout.partition("---\n")
    assert body.index(content["preview"]) < body.index("## Why")
    assert body.count("### Visual recap") == 1
    assert content["visual-recap"] in body
    assert body.index(content["visual-recap"]) < body.index("## Verification")
