"""Operational mistakes are refused; unit scope includes staged and new files."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

GUARD = Path(__file__).resolve().parents[1] / ".agents/skills/berek-delivery/scripts/execution-guard.py"


def hook(command, cwd="/tmp/unit", tool="Bash"):
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps({"tool_name": tool, "tool_input": {"command": command}, "cwd": cwd}),
        text=True, capture_output=True,
    )


@pytest.mark.parametrize("command", [
    "find / -name omniauth",
    "bfs / -name omniauth",
    "rg -n omniauth /Users",
    "rg --files /",
    'rg --files "$HOME"',
    'rg -n omniauth "$HOME"',
    'rg -n omniauth "${HOME}"',
    'find "~" -name omniauth',
    "ls -R /Users",
    "grep -R omniauth /",
    "sh -c 'find / -name omniauth'",
    "/usr/bin/lockf -k /tmp/run/heavy-claude-c.lock bin/rails test",
    "for i in $(seq 1 45); do bin/rails test; done",
    "while true; do docker exec rig bundle exec rspec; done",
    "for seed in 1 2 3; do bun test --timeout 30000; done",
    "for i in 1 2; do bundle exec rspec --out /tmp/rspec.log; done",
    "for i in 1 2; do bun test --preload ./test/setup.ts; done",
    "for i in 1 2; do bin/rails test > /tmp/tests.log 2>&1; done",
])
def test_refuses_known_expensive_commands(command):
    result = hook(command)
    assert result.returncode == 2
    assert "execution-guard:" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize("command", [
    "rg -n 'omniauth' .",
    "rg -n '/' app/",
    "rg '/' app/; rg --files lib/",
    "rg --glob '*.rb' --regexp omniauth app/",
    "find /tmp/unit -name '*.rb'",
    "docker exec rig bundle show omniauth",
    "cat /tmp/run/heavy-claude.lock",
    "printf '%s' 'find /'",
    "/usr/bin/lockf -k /tmp/run/heavy.lock bin/rails test",
    "for seed in 1 2; do bin/rails test test/auth_test.rb --seed $seed; done",
    "bun test lib/auth.test.ts",
    "for i in 1 2; do bun test src; done",
])
def test_preserves_focused_work(command):
    assert hook(command).returncode == 0


def test_implicit_root_search_and_non_bash_calls():
    assert hook("rg omniauth .", cwd="/").returncode == 2
    assert hook("find /", tool="Read").returncode == 0


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(tmp_path), *args], check=True, capture_output=True,
            env={**os.environ, "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                 "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"},
        )
    git("init", "--quiet")
    (tmp_path / "owned.txt").write_text("before\n")
    (tmp_path / "shared.txt").write_text("before\n")
    git("add", ".")
    git("-c", "core.hooksPath=/dev/null", "commit", "--no-gpg-sign", "-qm", "fixture")
    return tmp_path, git


def scope(root, *allowed):
    args = [sys.executable, str(GUARD), "--worktree", str(root)]
    for pattern in allowed:
        args += ["--allow", pattern]
    return subprocess.run(args, text=True, capture_output=True)


def test_scope_detects_other_owners_staged_and_untracked_changes(repo):
    root, git = repo
    (root / "owned.txt").write_text("owned change\n")
    assert scope(root, "owned.txt").returncode == 0
    (root / "shared.txt").write_text("other owner's fix\n")
    git("add", "shared.txt")
    result = scope(root, "owned.txt")
    assert result.returncode == 1
    assert "shared.txt" in result.stderr
    git("restore", "--staged", "--worktree", "shared.txt")
    (root / "new shared.txt").write_text("new shared helper\n")
    result = scope(root, "owned.txt")
    assert result.returncode == 1
    assert "new shared.txt" in result.stderr


def test_scope_catches_rename_outside_boundary(repo):
    root, git = repo
    git("mv", "owned.txt", "other.txt")
    assert scope(root, "owned.txt").returncode == 1
    assert scope(root, "owned.txt", "other.txt").returncode == 0


def test_scope_catches_index_change_canceled_in_worktree(repo):
    root, git = repo
    (root / "shared.txt").write_text("staged for the next commit\n")
    git("add", "shared.txt")
    (root / "shared.txt").write_text("before\n")
    result = scope(root, "owned.txt")
    assert result.returncode == 1
    assert "shared.txt" in result.stderr


def test_scope_accepts_explicit_glob_and_rejects_bad_roots(repo):
    root, _ = repo
    (root / "feature").mkdir()
    (root / "feature/new.txt").write_text("new\n")
    assert scope(root, "feature/**").returncode == 0
    assert scope(root, "../*").returncode == 1
    assert scope(root / "feature", "*").returncode == 1
