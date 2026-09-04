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
