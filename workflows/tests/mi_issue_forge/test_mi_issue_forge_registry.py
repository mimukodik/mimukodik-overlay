"""Constants, the registry shapes api-rs validates, and discovery safety of the new files."""

from __future__ import annotations

import ast
import builtins
import copy
import importlib.util
import re
import socket
import sys
from pathlib import Path

import pytest
from _mi_issue_forge_fakes import BER_TEAM_ID, FIXTURES, make_cfg

import mi_issue_forge.workflow as entry
from mi_issue_forge.config import config_from_module

PACKAGE_DIR = Path(__file__).resolve().parents[2] / "mi_issue_forge"
WORKFLOWS_DIR = PACKAGE_DIR.parent
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
# The round interval the workflow ships with (10-minute rounds, BER-974).
INTERVAL_SECONDS = 600

# --- a Python mirror of the api-rs validation -----------------------------------------------------
# centaur-workflows/src/lib.rs: normalize_webhook_filter_node (filters) and the webhook, slug and schedule
# normalizers next to it. A malformed registry stops api-rs from starting, so the shapes are checked here.

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
AUTH_TYPES = {"none", "hmac", "github", "standard_webhooks", "bearer"}
LEAF_OPS = {"equals", "in", "contains", "prefix", "exists"}


def validate_filter(node) -> None:
    assert isinstance(node, dict), "filter node must be an object"
    keys = {"any", "all"} & set(node)
    if keys:
        assert len(node) == 1, "any/all nodes carry nothing else"
        (key,) = keys
        assert isinstance(node[key], list) and node[key], f"{key} must be a non-empty list"
        for child in node[key]:
            validate_filter(child)
        return
    assert node.get("source") in ("header", "body")
    assert isinstance(node.get("key"), str) and node["key"]
    assert node.get("op") in LEAF_OPS
    if node["op"] == "in":
        assert "value" not in node
        assert isinstance(node.get("values"), list) and node["values"]
        assert all(isinstance(v, str) for v in node["values"])
    elif node["op"] == "exists":
        assert "value" not in node and "values" not in node
    else:
        assert "values" not in node
        assert isinstance(node.get("value"), str)


def validate_webhook(webhook) -> None:
    assert isinstance(webhook, dict)
    assert SLUG_RE.match(webhook["slug"])
    auth = webhook.get("auth", {"type": "none"})
    assert auth["type"] in AUTH_TYPES
    if auth["type"] == "hmac":
        assert isinstance(auth["secret_ref"], str) and auth["secret_ref"]
        assert auth.get("encoding", "hex") in ("hex", "base64")
        assert auth.get("algorithm", "sha256") == "sha256"
        assert auth["signature_prefix"] == "", "Linear sends bare hex; the default 'sha256=' would reject it"
        assert auth["signature_header"]
    trigger = webhook.get("trigger_key")
    if trigger is not None:
        assert trigger["type"] in ("header", "static")
        assert trigger["header" if trigger["type"] == "header" else "value"]
    assert set(webhook.get("allowed_methods", ["POST"])) <= {"POST", "GET", "PUT", "PATCH", "DELETE"}
    assert webhook.get("allowed_content_types", ["application/json"])
    if "filter" in webhook:
        validate_filter(webhook["filter"])


def validate_schedule(schedule) -> None:
    assert isinstance(schedule, dict)
    assert ("cron" in schedule) or isinstance(schedule.get("interval_seconds"), int)
    if "interval_seconds" in schedule:
        assert schedule["interval_seconds"] > 0
    if "enabled" in schedule:
        assert isinstance(schedule["enabled"], bool)
    assert isinstance(schedule.get("input", {}), dict)


# --- constants ------------------------------------------------------------------------------------


def test_switches_and_names() -> None:
    # BER-974 launch (user 2026-10-19): on, BER and MIM, dry run first.
    assert entry.ENABLED is True
    assert entry.SCHEDULE["enabled"] is True
    assert entry.TEAMS == ["BER", "MIM"]
    assert entry.LANGUAGE == "en"
    assert entry.WORKFLOW_NAME == "mi_issue_forge"
    assert entry.WORKFLOW_PRINCIPAL is True
    assert entry.DRY_RUN is False
    assert entry.SCHEDULE["interval_seconds"] == INTERVAL_SECONDS
    assert entry.TEAM_IDS["BER"] == BER_TEAM_ID
    assert entry.TEAM_IDS["MIM"] == "f2db7508-fd8d-47b6-8440-b225d5e3acfc"
    assert set(entry.TEAM_IDS) == set(entry.TEAMS)
    assert callable(entry.handler)


def test_the_launch_has_no_probe_limit() -> None:
    assert entry.ONLY_ISSUE_IDS is None
    assert config_from_module(entry).only_issue_ids is None


def test_allowlist_config_keeps_none_and_makes_a_frozenset(monkeypatch) -> None:
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", None)
    assert config_from_module(entry).only_issue_ids is None
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", ["a", "b"])
    assert config_from_module(entry).only_issue_ids == frozenset({"a", "b"})
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", "abc")
    with pytest.raises(TypeError):
        config_from_module(entry)


def test_limits_and_identities() -> None:
    assert (entry.MAX_RUNNING, entry.MAX_REVIEW_ROUNDS, entry.MAX_RUNS_PER_STEP) == (2, 5, 3)
    assert not hasattr(entry, "KEY_OWNER_USER_ID") and not hasattr(entry, "PROMPT_AUTHOR_IDS")
    assert not hasattr(entry, "LINEAR_USER_KEY_PLACEHOLDER")  # option C: no personal Linear key
    assert entry.PROGRAM_ACTOR_IDS == {"32f95a43-1384-48a8-979a-d3de092daa1c"}
    assert "c04af407-c5ca-4338-9606-db67fbf0f1dc" not in entry.PROGRAM_ACTOR_IDS | entry.PIXI_USER_IDS
    assert entry.PIXI_USER_IDS == {"f6b9b9e6-3c59-4f37-9874-f1605c06e58d"} and entry.PIXI_BOT_ACTOR_IDS == frozenset()
    assert entry.NO_SESSION_ERROR_AFTER_SECONDS == 900
    assert entry.PORTA_API_BASE_URL == "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"
    assert entry.LINEAR_APP_AUTH == "inject" and entry.INTERRUPT_ENABLED is True
    assert entry.TAKEOVER_SAME_LABEL == "repost" and entry.REPLY_IGNORE_CODE_FENCES is True
    assert entry.PROGRAM_ACTOR_IDS.isdisjoint(entry.PIXI_USER_IDS)
    assert entry.INTERRUPT_REASON == "Stopped on request."
    assert entry.WEBHOOK_MAX_AGE_SECONDS == 600


def test_config_is_read_at_call_time(monkeypatch) -> None:
    monkeypatch.setattr(entry, "ENABLED", False)
    assert config_from_module(entry).enabled is False
    monkeypatch.setattr(entry, "ENABLED", True)
    monkeypatch.setattr(entry, "MAX_RUNNING", 7)
    cfg = config_from_module(entry)
    assert cfg.enabled is True and cfg.max_running == 7
    assert config_from_module(vars(entry)).max_running == 7  # the handler passes globals()
    assert cfg.data_dir == PACKAGE_DIR / "data"
    assert cfg.templates_dir == PACKAGE_DIR.parents[2] / "mi-issue-forge-prompts"  # BER-973
    assert cfg.max_fix_rounds == 3
    assert cfg.webhook_max_age_seconds == 600.0
    monkeypatch.setattr(entry, "WEBHOOK_MAX_AGE_SECONDS", 90)
    assert config_from_module(entry).webhook_max_age_seconds == 90.0


def test_every_decision_default_carries_a_decision_comment() -> None:
    lines = Path(entry.__file__).read_text(encoding="utf-8").splitlines()
    required = {
        "DRY_RUN": "Q11", "PIXI_USER_IDS": "Q1", "PIXI_BOT_ACTOR_IDS": "Q1", "LINEAR_APP_AUTH": "Q2",
        "PORTA_API_BASE_URL": "Q3", "INTERRUPT_ENABLED": "Q3", "INTERRUPT_FENCE": "Q4",
        "TAKEOVER_SAME_LABEL": "Q5", "ROW1_BLOCKING_SESSIONS": "Q7", "CHAIN_AFTER_LABEL_ONLY": "Q9",
        "REPLY_IGNORE_CODE_FENCES": "Q10",
    }
    for name, question in required.items():
        line = next(l for l in lines if re.match(rf"{name}\b", l))
        assert f"# DECISION {question}:" in line, name
    assert any('"filter"' in l and "# DECISION Q13:" in l for l in lines)


# --- registry shapes ----------------------------------------------------------------------------------


def test_webhooks_pass_the_api_rs_validation() -> None:
    assert isinstance(entry.WEBHOOKS, list) and len(entry.WEBHOOKS) == 1
    for webhook in entry.WEBHOOKS:
        validate_webhook(webhook)
    webhook = entry.WEBHOOKS[0]
    assert webhook["slug"] == "mi-issue-forge"
    assert webhook["auth"]["signature_header"] == "Linear-Signature"
    assert webhook["trigger_key"] == {"type": "header", "header": "Linear-Delivery"}
    leaves = webhook["filter"]["all"]
    assert {"source": "body", "key": "data.teamId", "op": "in", "values": list(entry.TEAM_IDS.values())} in leaves
    assert {
        "any": [
            {"source": "body", "key": "updatedFrom.labelIds", "op": "exists"},
            {"source": "body", "key": "updatedFrom.stateId", "op": "exists"},
        ]
    } in leaves


# --- a Python mirror of the api-rs filter evaluator (routes.rs webhook_filter_matches) -------------------


def filter_matches(node, body: dict, headers: dict) -> bool:
    if "any" in node:
        return any(filter_matches(child, body, headers) for child in node["any"])
    if "all" in node:
        return all(filter_matches(child, body, headers) for child in node["all"])
    op = node["op"]
    if node["source"] == "header":
        lowered = {k.lower(): v for k, v in headers.items()}
        if node["key"].lower() not in lowered:
            return False
        found = lowered[node["key"].lower()]
    elif node["source"] == "body":
        found = body
        for part in node["key"].split("."):
            if not isinstance(found, dict) or part not in found:
                return False
            found = found[part]
    else:
        return False  # fail closed on an unknown source, as routes.rs does
    if op == "exists":
        return True
    if not isinstance(found, str):
        return False  # fail closed: string operators only match string values
    if op == "equals":
        return found == node["value"]
    if op == "in":
        return found in node["values"]
    if op == "contains":
        return node["value"] in found
    if op == "prefix":
        return found.lstrip().startswith(node["value"])
    return False


def linear_issue_update(updated_from: dict, **overrides) -> dict:
    body = {
        "type": "Issue",
        "action": "update",
        "data": {"id": "issue-1", "teamId": BER_TEAM_ID},
        "updatedFrom": updated_from,
    }
    body.update(overrides)
    return body


def test_the_filter_passes_only_label_and_state_changes() -> None:
    flt = entry.WEBHOOKS[0]["filter"]

    def matches(body: dict) -> bool:
        return filter_matches(flt, body, {})

    assert not matches(linear_issue_update({"priority": 2, "updatedAt": "2026-10-19T10:00:00.000Z"}))
    assert not matches(linear_issue_update({"description": "old", "updatedAt": "2026-10-19T10:00:00.000Z"}))
    assert matches(linear_issue_update({"labelIds": ["label-a"], "updatedAt": "2026-10-19T10:00:00.000Z"}))
    assert matches(linear_issue_update({"stateId": "state-a", "updatedAt": "2026-10-19T10:00:00.000Z"}))
    other_team = linear_issue_update({"labelIds": ["label-a"]})
    other_team["data"]["teamId"] = "00000000-0000-0000-0000-000000000000"
    assert not matches(other_team)
    assert not matches(linear_issue_update({"labelIds": ["label-a"]}, action="create"))
    assert not matches(linear_issue_update({"labelIds": ["label-a"]}, type="Comment"))


def test_schedule_passes_the_api_rs_validation() -> None:
    validate_schedule(entry.SCHEDULE)
    assert entry.SCHEDULE == {"interval_seconds": INTERVAL_SECONDS, "input": {}, "enabled": True}


def test_the_validator_rejects_what_api_rs_rejects() -> None:
    good = entry.WEBHOOKS[0]

    def broken(mutate):
        webhook = copy.deepcopy(good)
        mutate(webhook)
        with pytest.raises(AssertionError):
            validate_webhook(webhook)

    broken(lambda w: w.update(slug="Bad Slug"))
    broken(lambda w: w["auth"].update(type="oauth"))
    broken(lambda w: w["auth"].update(encoding="base32"))
    broken(lambda w: w["auth"].update(algorithm="sha1"))
    broken(lambda w: w["auth"].update(signature_prefix="sha256="))
    broken(lambda w: w["trigger_key"].update(type="body"))
    broken(lambda w: w.update(filter={"all": []}))
    broken(lambda w: w.update(filter={"all": [{"any": [], "all": []}]}))
    broken(lambda w: w.update(filter={"source": "query", "key": "a", "op": "equals", "value": "x"}))
    broken(lambda w: w.update(filter={"source": "body", "key": "a", "op": "regex", "value": "x"}))
    broken(lambda w: w.update(filter={"source": "body", "key": "a", "op": "in", "value": "x"}))
    broken(lambda w: w.update(filter={"source": "body", "key": "a", "op": "equals", "value": 3}))
    broken(lambda w: w.update(filter={"source": "body", "key": "a", "op": "exists", "value": "x"}))
    broken(lambda w: w.update(filter={"source": "body", "key": "a", "op": "exists", "values": ["x"]}))
    with pytest.raises(AssertionError):
        validate_schedule({"input": {}})
    with pytest.raises(AssertionError):
        validate_schedule({"interval_seconds": 600, "enabled": "no"})


def load_module_from(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(name, None)
    return module


def declared_name(path: Path) -> str | None:
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = [t for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target]
        if any(t.id == "WORKFLOW_NAME" for t in targets):
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                return value.value
    return None


def test_slug_unique_across_workflows() -> None:
    slugs: dict[str, str] = {}
    for path in sorted(WORKFLOWS_DIR.rglob("*.py")):  # the host's walk
        if path.name == "__init__.py" or path.name.startswith("_") or declared_name(path) is None:
            continue
        module = load_module_from(path, f"_registry_probe.{path.stem}")
        webhooks = getattr(module, "WEBHOOKS", None) or []
        for webhook in [webhooks] if isinstance(webhooks, dict) else webhooks:
            assert webhook["slug"] not in slugs, f"{webhook['slug']} in {path} and {slugs[webhook['slug']]}"
            slugs[webhook["slug"]] = str(path.relative_to(WORKFLOWS_DIR))
    assert slugs == {"mi-issue-forge": "mi_issue_forge/workflow.py"}


# --- discovery safety -------------------------------------------------------------------------------------


def test_only_the_five_runnable_modules_declare_a_workflow_name() -> None:
    """The host scans ``rglob("*.py")``, so tests and helpers must declare none either."""
    declared = {
        str(path.relative_to(WORKFLOWS_DIR)): declared_name(path)
        for path in sorted(WORKFLOWS_DIR.rglob("*.py"))
        if not path.name.startswith("_") and path.name != "__init__.py" and declared_name(path)
    }
    assert declared == {
        "muhely_recording_summary.py": "muhely_recording_summary",
        "muhely_recording_title.py": "muhely_recording_title",
        "muhely_thread_title.py": "muhely_thread_title",
        "muhely_transcript_cleanup.py": "muhely_transcript_cleanup",
        "mi_issue_forge/workflow.py": "mi_issue_forge",
    }
    for path in PACKAGE_DIR.glob("*.py"):
        assert (declared_name(path) is not None) == (path.name == "workflow.py"), path.name


def test_data_folder_holds_no_python_and_no_namespace_clash() -> None:
    data = PACKAGE_DIR / "data"
    assert data.is_dir() and not list(data.rglob("*.py"))
    assert (PACKAGE_DIR / "__init__.py").is_file()  # helpers import as ``mi_issue_forge.<name>``


def test_import_is_side_effect_free(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("I/O at import time")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(Path, "iterdir", forbidden)
    module = load_module_from(PACKAGE_DIR / "workflow.py", "_side_effect_probe")
    assert module.WORKFLOW_NAME == "mi_issue_forge"


def test_import_does_not_read_the_environment() -> None:
    tree = ast.parse((PACKAGE_DIR / "workflow.py").read_text(encoding="utf-8"))
    module_level = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    text = "\n".join(ast.unparse(n) for n in module_level)
    for banned in ("os.environ", "getenv", "open(", "print(", "read_text", "read_bytes", "urllib", "socket"):
        assert banned not in text, banned


def test_no_module_prints() -> None:
    """Stdout is the host's NDJSON protocol channel; a stray print breaks the run."""
    for path in PACKAGE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id != "print", path.name


def test_gitattributes_keep_data_files_byte_exact() -> None:
    data_rules = (PACKAGE_DIR / "data" / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "* -text" in data_rules
    golden_rules = (FIXTURES_DIR / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "golden/** -text" in golden_rules


def test_fixtures_readme_lists_every_fixture() -> None:
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for path in sorted(FIXTURES.glob("*.json")):
        assert path.name in readme, path.name


def test_default_config_matches_the_module() -> None:
    cfg = make_cfg()
    assert cfg.teams == ("BER",) and cfg.language == "en" and cfg.max_running == 2
