import importlib.machinery
import importlib.util
import json
from pathlib import Path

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
