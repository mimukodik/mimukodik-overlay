import asyncio
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("native_design", str(ROOT / "scripts/verify-native-design"))
spec = importlib.util.spec_from_loader(loader.name, loader)
probe = importlib.util.module_from_spec(spec)
loader.exec_module(probe)


def settings(home, role):
    (home / "config.toml").write_text(
        '[agents]\nenabled = true\n[agents.design_partner]\n'
        f'config_file = {json.dumps(str(role))}\n'
    )


def rollout(home, thread, model="gpt-6-astra", effort="high", role="design_partner"):
    sessions = home / "sessions/2026/09/13"
    sessions.mkdir(parents=True, exist_ok=True)
    path = sessions / f"rollout-2026-09-13T00-00-00-{thread}.jsonl"
    records = [
        {"type": "session_meta", "payload": {"id": thread, "agent_role": role}},
        {"type": "turn_context", "payload": {"turn_id": f"turn-{thread}", "model": model, "effort": effort}},
        {"type": "response_item", "payload": {"text": "PRIVATE CONTENT"}},
    ]
    path.write_text("\n".join(map(json.dumps, records)) + "\n")
    return path


@pytest.fixture
def configured(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    settings(tmp_path, probe.ROLE)
    rollout(tmp_path, "parent", probe.PARENT_MODEL, "medium", None)
    rollout(tmp_path, "child")
    fake = tmp_path / "codex"
    fake.write_bytes((ROOT / "tests/fixtures/native_design_server.py").read_bytes())
    fake.chmod(0o755)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("PRIVATE CONTENT")
    return SimpleNamespace(workspace=tmp_path, codex=str(fake), prompt=prompt,
                           receipt=tmp_path / "receipt.json", child_model="gpt-6-astra",
                           child_effort="high", timeout=3)


def options(monkeypatch, **values):
    monkeypatch.setenv("NATIVE_PROBE_FIXTURE", json.dumps(values))


def run(args):
    return asyncio.run(probe.run(args))


def test_missing_role_fails_before_a_metered_probe(tmp_path):
    (tmp_path / "config.toml").write_text('[agents]\nenabled = true\n')
    with pytest.raises(probe.ProbeError, match="existing absolute role path"):
        probe.verify_setup(tmp_path)


def test_disabled_native_agents_fail_before_a_metered_probe(tmp_path):
    (tmp_path / "config.toml").write_text('[agents]\nenabled = false\n')
    with pytest.raises(probe.ProbeError, match="explicitly enabled"):
        probe.verify_setup(tmp_path)


@pytest.mark.parametrize("content", ["", "not toml [", 'name="database_admin"',
                                     'name="design_partner"\ndeveloper_instructions="write anything"'])
def test_wrong_role_fails_before_spawning(configured, content):
    configured.receipt.write_text('{"status": "completed"}')
    role = configured.workspace / "wrong.toml"
    role.write_text(content)
    settings(configured.workspace, role)
    with pytest.raises(probe.ProbeError, match="role"):
        run(configured)
    assert not (configured.workspace / "fixture.pid").exists()
    assert json.loads(configured.receipt.read_text())["status"] == "failed"


def test_exact_role_copy_is_supported(tmp_path):
    role = tmp_path / "role.toml"
    role.write_bytes(probe.ROLE.read_bytes())
    settings(tmp_path, role)
    assert probe.verify_setup(tmp_path) == hashlib.sha256(role.read_bytes()).hexdigest()


def test_metadata_uses_latest_context_and_requested_thread(tmp_path):
    path = rollout(tmp_path, "child")
    with path.open("a") as output:
        output.write(json.dumps({"type": "turn_context", "payload": {
            "turn_id": "second-turn", "model": "gpt-5.6-sol", "effort": "medium"}}) + "\n")
    rollout(tmp_path, "other", "wrong-model", "low")
    assert probe.turn_metadata(tmp_path, "child") == {
        "role": "design_partner", "model": "gpt-5.6-sol", "effort": "medium"}
    assert probe.turn_metadata(tmp_path, "child", "turn-child")["model"] == "gpt-6-astra"
    with pytest.raises(probe.ProbeError, match="requested thread and turn"):
        probe.turn_metadata(tmp_path, "child", "missing-turn")


def test_metadata_rejects_misnamed_session(tmp_path):
    path = rollout(tmp_path, "other")
    path.rename(path.with_name(path.name.replace("-other.", "-child.")))
    with pytest.raises(probe.ProbeError, match="session identity"):
        probe.turn_metadata(tmp_path, "child")


@pytest.mark.parametrize("shape", ["missing", "duplicate", "reverted", "compressed", "old-and-reverted"])
def test_unsupported_or_ambiguous_rollouts_fail_explicitly(tmp_path, shape):
    path = rollout(tmp_path, "child")
    if shape == "missing":
        path.unlink()
    elif shape == "duplicate":
        path.with_name(path.name.replace("00-00-00", "01-00-00")).write_bytes(path.read_bytes())
    elif shape == "compressed":
        path.rename(path.with_suffix(".jsonl.zst"))
    else:
        revised = path.with_name(path.name.replace("child.jsonl", "child_new-rollout.jsonl"))
        revised.write_bytes(path.read_bytes())
        if shape == "reverted":
            path.unlink()
    with pytest.raises(probe.ProbeError, match="one fresh, uncompressed, unreverted"):
        probe.turn_metadata(tmp_path, "child")


@pytest.mark.parametrize("early", [False, True])
def test_handshake_large_readback_early_events_and_sanitized_receipt(configured, monkeypatch, capsys, early):
    options(monkeypatch, early=early)
    before = {p: p.read_bytes() for p in configured.workspace.rglob("*") if p.is_file()}
    receipt = run(configured)
    assert receipt["status"] == "completed"
    assert receipt["children"] == [{"thread": "child", "status": "completed",
                                   "role": "design_partner", "model": "gpt-6-astra", "effort": "high"}]
    assert set(receipt) == {"status", "stage", "parent", "parent_status", "parent_metadata",
                            "children", "role_sha256", "cleanup"}
    assert receipt == json.loads(configured.receipt.read_text())
    assert "PRIVATE CONTENT" not in capsys.readouterr().out
    assert "PRIVATE CONTENT" not in configured.receipt.read_text()
    assert set(p for p in configured.workspace.rglob("*") if p.is_file()) - before.keys() == {
        configured.receipt, configured.workspace / "fixture.pid"}
    assert all(p.read_bytes() == content for p, content in before.items())


@pytest.mark.parametrize("thread,field,value", [
    ("parent", "model", "gpt-6-astra"), ("parent", "effort", "high"),
    ("child", "model", "gpt-5.6-sol"), ("child", "effort", "medium"),
    ("child", "role", "other"),
])
def test_actual_metadata_must_match_requested_pairing(configured, thread, field, value):
    data = dict(model=probe.PARENT_MODEL, effort="medium", role=None) if thread == "parent" else {}
    data[field] = value
    rollout(configured.workspace, thread, **data)
    with pytest.raises(probe.ProbeError, match=f"actual {thread}"):
        run(configured)
    receipt = json.loads(configured.receipt.read_text())
    assert receipt["status"] == "failed"
    metadata = receipt["parent_metadata"] if thread == "parent" else receipt["children"][0]
    assert metadata[field] == value  # Must not substitute requested model/effort.


@pytest.mark.parametrize("fixture", [{"parent_status": "interrupted"}, {"children": []},
                                     {"child_status": "failed"}, {"empty_turns": True}])
def test_incomplete_delegation_is_rejected(configured, monkeypatch, fixture):
    options(monkeypatch, **fixture)
    with pytest.raises(probe.ProbeError, match="did not"):
        run(configured)
    assert json.loads(configured.receipt.read_text())["status"] == "failed"


def test_one_good_child_cannot_hide_an_invalid_child(configured, monkeypatch):
    options(monkeypatch, children=["child", "second-child"])
    rollout(configured.workspace, "second-child", model="wrong-model")
    with pytest.raises(probe.ProbeError, match="actual child"):
        run(configured)


def test_expected_child_pairing_flags_check_actual_metadata(configured):
    # The bundled role pins Astra/high; these flags only set what the probe expects.
    configured.child_model = "gpt-5.6-sol"
    configured.child_effort = "medium"
    rollout(configured.workspace, "child", model="gpt-5.6-sol", effort="medium")
    assert run(configured)["status"] == "completed"


def test_wrong_readback_identity_is_rejected(configured, monkeypatch):
    options(monkeypatch, readback_id="other")
    with pytest.raises(probe.ProbeError, match="readback identity"):
        run(configured)


@pytest.mark.parametrize("fixture,stage", [
    ({"stall": "thread/read"}, "child readback"),
    ({"no_terminal": True}, "parent completion"),
    ({"stall": "initialize"}, "initialize"),
])
def test_timeout_keeps_partial_receipt(configured, monkeypatch, fixture, stage):
    options(monkeypatch, **fixture)
    configured.timeout = .4
    with pytest.raises(probe.ProbeError, match=f"timed out during {stage}"):
        run(configured)
    receipt = json.loads(configured.receipt.read_text())
    assert receipt["status"] == "timeout"
    assert receipt["stage"] == stage
    if stage == "child readback":
        assert receipt["parent_status"] == "completed"
        assert receipt["children"][0]["thread"] == "child"
    assert "PRIVATE CONTENT" not in configured.receipt.read_text()


def test_timeout_escalates_to_kill_and_reaps_process(configured, monkeypatch):
    options(monkeypatch, stall="thread/read", ignore_term=True)
    configured.timeout = .4
    monkeypatch.setattr(probe, "CLEANUP_TIMEOUT", .1)
    with pytest.raises(probe.ProbeError, match="timed out"):
        run(configured)
    assert json.loads(configured.receipt.read_text())["cleanup"] == "killed"
    pid = int((configured.workspace / "fixture.pid").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.parametrize("fixture", [{"rpc_error": "thread/read"}, {"exit": "turn/start"}])
def test_provider_failures_produce_sanitized_receipts(configured, monkeypatch, capsys, fixture):
    options(monkeypatch, **fixture)
    with pytest.raises(probe.ProbeError) as error:
        run(configured)
    assert "PRIVATE CONTENT" not in str(error.value)
    assert "PRIVATE CONTENT" not in configured.receipt.read_text()
    assert "PRIVATE CONTENT" not in capsys.readouterr().out
    assert json.loads(configured.receipt.read_text())["status"] == "failed"


def test_cli_timeout_has_stage_and_receipt_without_traceback(configured, monkeypatch):
    options(monkeypatch, stall="thread/read")
    result = subprocess.run([sys.executable, str(ROOT / "scripts/verify-native-design"),
        "--codex", configured.codex, "--workspace", str(configured.workspace),
        "--prompt", str(configured.prompt), "--receipt", str(configured.receipt),
        "--child-model", "gpt-6-astra", "--child-effort", "high", "--timeout", ".4"],
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    assert "child readback" in result.stderr
    assert "Traceback" not in result.stderr
    assert json.loads(configured.receipt.read_text())["status"] == "timeout"


def test_cli_expected_child_pairing_flags_are_applied(configured):
    rollout(configured.workspace, "child", model="gpt-5.6-sol", effort="medium")
    result = subprocess.run([sys.executable, str(ROOT / "scripts/verify-native-design"),
        "--codex", configured.codex, "--workspace", str(configured.workspace),
        "--prompt", str(configured.prompt), "--receipt", str(configured.receipt),
        "--child-model", "gpt-5.6-sol", "--child-effort", "medium", "--timeout", "3"],
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert json.loads(configured.receipt.read_text())["status"] == "completed"


def test_cancellation_keeps_receipt_and_stops_process(configured, monkeypatch):
    options(monkeypatch, stall="thread/read")

    async def cancel():
        task = asyncio.create_task(probe.run(configured))
        async with asyncio.timeout(2):
            while not (configured.workspace / "fixture.pid").exists():
                await asyncio.sleep(.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel())
    assert json.loads(configured.receipt.read_text())["status"] == "cancelled"
    pid = int((configured.workspace / "fixture.pid").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
