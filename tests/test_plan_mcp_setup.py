import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tomllib

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "setup-plan-mcp"


@pytest.fixture
def run_setup(tmp_path):
    def run(*args, config=None, env=None):
        destination = config if config is not None else tmp_path / "codex" / "config.toml"
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--config", str(destination), *args],
            text=True,
            capture_output=True,
            env={**os.environ, **(env or {})},
        )

    return run


def test_fresh_install_and_idempotence(tmp_path, run_setup):
    config = tmp_path / "codex" / "config.toml"
    first = run_setup(config=config)
    assert first.returncode == 0, first.stderr
    assert "codex mcp login plan" in first.stdout
    assert "new Codex session" in first.stdout
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    data = config.read_bytes()
    assert tomllib.loads(data.decode())["mcp_servers"]["plan"]["oauth"] == {
        "client_id": "plan-local-codex",
        "callback_url": "http://127.0.0.1/callback",
    }
    second = run_setup(config=config)
    assert second.returncode == 0
    assert config.read_bytes() == data


def test_unrelated_settings_comments_and_mode_preserved(tmp_path, run_setup):
    config = tmp_path / "config.toml"
    original = b'# keep this comment\napproval_policy = "on-request"\nsecret_note = "do not log"\n\n[agents]\nenabled = true\n'
    config.write_bytes(original)
    config.chmod(0o640)
    result = run_setup(config=config)
    assert result.returncode == 0
    installed = config.read_bytes()
    assert installed.startswith(original)
    assert installed.count(original) == 1
    assert stat.S_IMODE(config.stat().st_mode) == 0o640
    assert "do not log" not in result.stdout + result.stderr


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS ACL and xattr behavior")
def test_existing_acl_and_xattr_preserved(tmp_path, run_setup):
    config = tmp_path / "config.toml"
    config.write_text('approval_policy = "on-request"\n')
    subprocess.run(["chmod", "+a", "everyone deny write", str(config)], check=True)
    subprocess.run(["xattr", "-w", "com.example.plan-setup-test", "keep", str(config)], check=True)
    acl_before = subprocess.check_output(["ls", "-le", str(config)], text=True).splitlines()[1:]

    result = run_setup(config=config)

    assert result.returncode == 0, result.stderr
    assert subprocess.check_output(["ls", "-le", str(config)], text=True).splitlines()[1:] == acl_before
    assert subprocess.check_output(
        ["xattr", "-p", "com.example.plan-setup-test", str(config)], text=True
    ).strip() == "keep"


def test_existing_manual_registration_is_byte_identical(tmp_path, run_setup):
    config = tmp_path / "config.toml"
    original = (
        b'# hand configured\n'
        b'[mcp_servers.plan]\n'
        b'enabled = true\n'
        b'url = "https://plan.mimukodik.hu/mcp"\n'
        b'[mcp_servers.plan.oauth]\n'
        b'callback_url = "http://127.0.0.1/callback"\n'
        b'client_id = "plan-local-codex"\n'
    )
    config.write_bytes(original)
    result = run_setup(config=config)
    assert result.returncode == 0, result.stderr
    assert config.read_bytes() == original


@pytest.mark.parametrize(
    "existing",
    [
        b'[mcp_servers.plan]\nurl = "https://elsewhere.invalid/mcp"\n',
        b'[mcp_servers.plan]\nurl = "https://plan.mimukodik.hu/mcp"\nenabled = false\n',
        b'[mcp_servers.plan]\nurl = "https://plan.mimukodik.hu/mcp"\nbearer_token_env_var = "TOKEN"\n',
        b'[mcp_servers.plan]\nurl = "https://plan.mimukodik.hu/mcp"\n\n[mcp_servers.plan.oauth]\nclient_id = "other"\ncallback_url = "http://127.0.0.1/callback"\n',
    ],
)
def test_conflict_is_refused_without_mutation(tmp_path, run_setup, existing):
    config = tmp_path / "config.toml"
    config.write_bytes(existing)
    result = run_setup(config=config)
    assert result.returncode != 0
    assert config.read_bytes() == existing


def test_malformed_config_is_refused_without_leaking_contents(tmp_path, run_setup):
    config = tmp_path / "config.toml"
    original = b'secret = "PRIVATE"\nnot = [valid\n'
    config.write_bytes(original)
    result = run_setup(config=config)
    assert result.returncode != 0
    assert config.read_bytes() == original
    assert "PRIVATE" not in result.stdout + result.stderr


def test_check_and_dry_run_are_read_only(tmp_path, run_setup):
    config = tmp_path / "codex" / "config.toml"
    assert run_setup("--check", config=config).returncode != 0
    assert run_setup("--dry-run", config=config).returncode == 0
    assert not config.parent.exists()
    assert run_setup(config=config).returncode == 0
    original = config.read_bytes()
    assert run_setup("--check", config=config).returncode == 0
    assert run_setup("--dry-run", config=config).returncode == 0
    assert config.read_bytes() == original


def test_symlink_destination_refused(tmp_path, run_setup):
    target = tmp_path / "actual.toml"
    target.write_bytes(b"# target\n")
    link = tmp_path / "config.toml"
    link.symlink_to(target)
    result = run_setup(config=link)
    assert result.returncode != 0
    assert link.is_symlink()
    assert target.read_bytes() == b"# target\n"


def test_changed_config_is_not_replaced(tmp_path):
    functions = runpy.run_path(str(SCRIPT))
    config = tmp_path / "config.toml"
    config.write_bytes(b"# original\n")
    original, mode, info = functions["read_destination"](config)
    config.write_bytes(b"# changed by another process\n")
    with pytest.raises(functions["ConfigError"], match="changed during setup"):
        functions["install"](config, original, mode, info, b"# replacement\n")
    assert config.read_bytes() == b"# changed by another process\n"
    assert list(tmp_path.iterdir()) == [config]


def test_codex_home_override(tmp_path):
    codex_home = tmp_path / "alternate-home"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        text=True,
        capture_output=True,
        env={**os.environ, "CODEX_HOME": str(codex_home)},
    )
    assert result.returncode != 0
    assert not codex_home.exists()


def test_login_runs_only_when_requested(tmp_path, run_setup):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log = tmp_path / "login.txt"
    fake_codex = fake_bin / "codex"
    fake_codex.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$PLAN_TEST_LOG\"\n")
    fake_codex.chmod(0o755)
    env = {"PATH": str(fake_bin) + os.pathsep + os.environ.get("PATH", ""), "PLAN_TEST_LOG": str(log)}
    assert run_setup(env=env).returncode == 0
    assert not log.exists()
    destination = tmp_path / "codex" / "config.toml"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--login"],
        text=True,
        capture_output=True,
        env={**os.environ, **env, "CODEX_HOME": str(destination.parent)},
    )
    assert result.returncode == 0, result.stderr
    assert log.read_text().splitlines() == ["mcp", "login", "plan", "--scopes", "openid,profile,email,offline_access"]


def test_custom_config_login_refused_before_mutation(tmp_path, run_setup):
    config = tmp_path / "other" / "config.toml"
    result = run_setup("--login", config=config)
    assert result.returncode != 0
    assert not config.parent.exists()
