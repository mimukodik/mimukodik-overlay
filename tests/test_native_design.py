import importlib.machinery
import importlib.util
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


loader = importlib.machinery.SourceFileLoader(
    "native_design", str(Path(__file__).resolve().parents[1] / "scripts/verify-native-design")
)
spec = importlib.util.spec_from_loader(loader.name, loader)
probe = importlib.util.module_from_spec(spec)
loader.exec_module(probe)


def test_missing_role_fails_before_a_metered_probe(tmp_path):
    (tmp_path / "config.toml").write_text('[agents]\nenabled = true\n')
    with pytest.raises(ValueError, match="existing absolute role path"):
        probe.verify_setup(tmp_path)


def test_disabled_native_agents_fail_before_a_metered_probe(tmp_path):
    (tmp_path / "config.toml").write_text('[agents]\nenabled = false\n')
    with pytest.raises(ValueError, match="explicitly enabled"):
        probe.verify_setup(tmp_path)


def test_receipt_reads_actual_turn_settings_without_copying_content(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    records = [
        {"type": "session_meta", "payload": {"agent_role": "design_partner"}},
        {"type": "turn_context", "payload": {"model": "gpt-6-astra", "effort": "high"}},
        {"type": "turn_context", "payload": {"model": "gpt-5.6-sol", "effort": "medium"}},
        {"type": "response_item", "payload": {"text": "private task content"}},
    ]
    (sessions / "rollout-child.jsonl").write_text("\n".join(map(json.dumps, records)))
    assert probe.turn_metadata(tmp_path, "child") == {
        "role": "design_partner", "model": "gpt-5.6-sol", "effort": "medium"
    }


def test_probe_accepts_a_thread_read_larger_than_64k(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    role = tmp_path / "role.toml"
    role.write_text('name = "design_partner"\n')
    (tmp_path / "config.toml").write_text(
        '[agents]\nenabled = true\n[agents.design_partner]\n'
        f'config_file = {json.dumps(str(role))}\n'
    )
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    for name, model, effort in [("parent", "gpt-5.6-sol", "medium"),
                                ("child", "gpt-6-astra", "high")]:
        records = [
            {"type": "session_meta", "payload": {"agent_role": "design_partner"}},
            {"type": "turn_context", "payload": {"model": model, "effort": effort}},
        ]
        (sessions / f"rollout-{name}.jsonl").write_text("\n".join(map(json.dumps, records)))
    fake = tmp_path / "codex"
    fake.write_text('''#!/usr/bin/env python3
import json, sys
def emit(value):
    print(json.dumps(value), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    method = request["method"]
    result = {}
    if method == "thread/start":
        result = {"thread": {"id": "parent"}}
    elif method == "thread/read":
        result = {"thread": {"turns": [{"status": "completed", "items": ["x" * 100000]}]}}
    emit({"id": request["id"], "result": result})
    if method == "turn/start":
        emit({"method": "item/completed", "params": {"item": {
            "type": "subAgentActivity", "kind": "started", "agentThreadId": "child"}}})
        emit({"method": "turn/completed", "params": {
            "threadId": "parent", "turn": {"status": "completed"}}})
''')
    fake.chmod(0o755)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Fixture")
    receipt = tmp_path / "receipt.json"
    args = SimpleNamespace(workspace=tmp_path, codex=str(fake), prompt=prompt,
                           receipt=receipt, child_model="gpt-6-astra", child_effort="high")
    asyncio.run(asyncio.wait_for(probe.run(args), timeout=10))
    assert json.loads(receipt.read_text())["children"][0]["status"] == "completed"
    assert receipt.stat().st_size < 1000
