"""Constants, the registry shapes api-rs validates, and discovery safety of the new files."""

from __future__ import annotations

import ast
import builtins
import copy
import importlib.util
import io
import re
import socket
import sys
import tokenize
from pathlib import Path

import pytest
from _mi_issue_forge_decision_comment import DECISION_HEAD, DECISION_LINE
from _mi_issue_forge_fakes import BER_TEAM_ID, FIXTURES, make_cfg

import mi_issue_forge.workflow as entry
from mi_issue_forge.config import config_from_module

PACKAGE_DIR = Path(__file__).resolve().parents[2] / "mi_issue_forge"
WORKFLOWS_DIR = PACKAGE_DIR.parent
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
# The round interval the workflow ships with: 180 s while stage 2 is tested (user 2026-10-20), 600 s after it.
INTERVAL_SECONDS = 180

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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_switches_and_names() -> None:
    # Launch (the owner, 2026-10-19): on, BER and MIM, dry run first.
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_the_launch_has_no_probe_limit() -> None:
    assert entry.ONLY_ISSUE_IDS is None
    assert config_from_module(entry).only_issue_ids is None


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_allowlist_config_keeps_none_and_makes_a_frozenset(monkeypatch) -> None:
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", None)
    assert config_from_module(entry).only_issue_ids is None
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", ["a", "b"])
    assert config_from_module(entry).only_issue_ids == frozenset({"a", "b"})
    monkeypatch.setattr(entry, "ONLY_ISSUE_IDS", "abc")
    with pytest.raises(TypeError):
        config_from_module(entry)


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_limits_and_identities() -> None:
    assert (entry.MAX_RUNNING, entry.MAX_REVIEW_ROUNDS, entry.MAX_RUNS_PER_STEP) == (2, 5, 3)
    assert not hasattr(entry, "KEY_OWNER_USER_ID") and not hasattr(entry, "PROMPT_AUTHOR_IDS")
    assert not hasattr(entry, "LINEAR_USER_KEY_PLACEHOLDER")  # the program writes as its own app: no personal Linear key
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_config_is_read_at_call_time(monkeypatch) -> None:
    monkeypatch.setattr(entry, "ENABLED", False)
    assert config_from_module(entry).enabled is False
    monkeypatch.setattr(entry, "ENABLED", True)
    monkeypatch.setattr(entry, "MAX_RUNNING", 7)
    cfg = config_from_module(entry)
    assert cfg.enabled is True and cfg.max_running == 7
    assert config_from_module(vars(entry)).max_running == 7  # the handler passes globals()
    assert cfg.data_dir == PACKAGE_DIR / "data"
    assert cfg.templates_dir == PACKAGE_DIR.parents[2] / "mi-issue-forge-prompts"
    assert cfg.max_fix_rounds == 3
    assert cfg.webhook_max_age_seconds == 600.0
    monkeypatch.setattr(entry, "WEBHOOK_MAX_AGE_SECONDS", 90)
    assert config_from_module(entry).webhook_max_age_seconds == 90.0


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_every_decision_default_carries_a_decision_comment() -> None:
    lines = Path(entry.__file__).read_text(encoding="utf-8").splitlines()
    required = (
        "DRY_RUN", "PIXI_USER_IDS", "PIXI_BOT_ACTOR_IDS", "LINEAR_APP_AUTH", "PORTA_API_BASE_URL", "INTERRUPT_ENABLED",
        "INTERRUPT_FENCE", "TAKEOVER_SAME_LABEL", "ROW1_BLOCKING_SESSIONS", "CHAIN_AFTER_LABEL_ONLY",
        "REPLY_IGNORE_CODE_FENCES",
    )
    for name in required:
        line = next(l for l in lines if re.match(rf"{name}\b", l))
        assert DECISION_LINE.search(line), name
    assert any('"filter"' in l and DECISION_LINE.search(l) for l in lines)


def _decision_mentions(path: Path) -> list[tuple[int, str]]:
    """The line and text of every comment and docstring of ``path``."""
    source = path.read_text(encoding="utf-8")
    found = [
        (token.start[0], token.string)
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT
    ]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc is not None:
                found.append((node.body[0].lineno, doc))
    return found


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_every_decision_comment_names_who_decided_and_when() -> None:
    """A decision comment in the package or its tests starts as ``DECISION (the owner, 2026-10-20`` or
    ``DECISION (Claude, 2026-10-21``: a bare one, or one with an issue key or a decision number, fails."""
    paths = sorted(PACKAGE_DIR.glob("*.py")) + sorted(Path(__file__).resolve().parent.glob("*.py"))
    bad = []
    for path in paths:
        for line, text in _decision_mentions(path):
            for match in re.finditer(r"\bDECISION\b", text):
                if not DECISION_HEAD.match(text, match.start()):
                    bad.append(f"{path.name}:{line}: {text[match.start():match.start() + 60]!r}")
    assert not bad, bad


EXEC_FORBIDDEN_PATHS = [
    ".github/**", "**/Dockerfile*",
    "**/package.json", "**/package-lock.json", "**/pnpm-lock.yaml", "**/yarn.lock", "**/pyproject.toml",
    "**/uv.lock", "**/requirements*.txt", "**/Cargo.toml", "**/Cargo.lock", "**/go.mod", "**/go.sum",
    "**/pom.xml", "**/build.gradle*",
]
EXEC_CONSTANTS = {
    # The general stage-2 switch; the allowlist below limits it to the four trial issues and the owner's
    # e2e-fix issue.
    "EXECUTE_ENABLED": True,
    "EXECUTE_ONLY_ISSUE_IDS": frozenset(
        {
            "5b76fe2f-4796-4d0d-9000-f1e1cac7f0c1",
            "f94efd6a-61d7-4b9a-81f2-d9b518f80d6c",
            "77635d78-6c58-4043-93bb-b3f73361c80f",
            "c726541c-05f4-4663-aa03-448d9b15224d",
            "946ff9c3-471e-44ca-a0cb-b796279cdf76",  # the owner's e2e-fix issue (2026-10-22)
            "dbe910eb-56e4-46e0-9010-423ef7f45865",  # the owner's typecheck-memory issue (2026-10-22)
        }
    ),
    "AUTO_MERGE": False,
    "AUTO_MERGE_SHADOW": True,
    "EXECUTION_CONCURRENCY": 2,
    "MAX_ROUNDS": 3,
    "EXTRA_ROUNDS": 2,
    "AUTO_MERGE_MAX_LINES": 400,
    "AUTO_MERGE_MAX_FILES": 20,
    "MERGE_METHOD": "merge",
    "HUMAN_ONLY_REPOS": [],
    "FORBIDDEN_PATHS": EXEC_FORBIDDEN_PATHS,
    # general conventions, no project in them; and the limits of a confirmed translation-only pull request
    "TEST_PATHS": [
        "**/*.spec.*", "**/*.test.*", "**/test_*.py", "**/*_test.py", "**/*_test.go", "**/tests/**", "**/__tests__/**",
        "**/e2e/**", "**/__snapshots__/**",
    ],
    "AUTO_MERGE_TRANSLATION_MAX_LINES": 1000,
    "AUTO_MERGE_TRANSLATION_MAX_FILES": 40,
    "CI_WAIT_MAX_SECONDS": 3600,
    "GITHUB_TRANSIENT_MAX_ROUNDS": 2,
    "GITHUB_API_URL": "https://api.github.com",
    "GITHUB_OWNER": "mimukodik",
    "GITHUB_TOKEN_PLACEHOLDER": "GITHUB_TOKEN",
}


@pytest.mark.shipped_switches
@pytest.mark.rule("D-4", "D-3", "D-8")
def test_exec_constants_and_decision_comments() -> None:
    """Stage 2 ships on for the four trial issues and the owner's e2e-fix issue: every constant has its value and a decision comment."""
    lines = Path(entry.__file__).read_text(encoding="utf-8").splitlines()
    for name, value in EXEC_CONSTANTS.items():
        assert getattr(entry, name) == value, name
        assert type(getattr(entry, name)) is type(value), name
        index = next(i for i, l in enumerate(lines) if re.match(rf"{name}\b", l))
        block = [lines[index]]
        j = index - 1
        while j >= 0 and lines[j].startswith("#"):  # the comment lines directly above
            block.append(lines[j])
            j -= 1
        assert any(DECISION_LINE.match(l) for l in block), name
    # the owner's decisions over the package defaults ("squash", True)
    assert entry.AUTO_MERGE is False and entry.AUTO_MERGE_SHADOW is True and entry.MERGE_METHOD == "merge"
    assert len(set(entry.FORBIDDEN_PATHS)) == len(entry.FORBIDDEN_PATHS) == 15
    # stage 1 is untouched: its switches keep their values
    assert entry.ENABLED is True and entry.DRY_RUN is False and entry.ONLY_ISSUE_IDS is None
    assert "stage 2" in (entry.__doc__ or "").lower()


# --- registry shapes ----------------------------------------------------------------------------------


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_schedule_passes_the_api_rs_validation() -> None:
    validate_schedule(entry.SCHEDULE)
    assert entry.SCHEDULE == {"interval_seconds": INTERVAL_SECONDS, "input": {}, "enabled": True}


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_data_folder_holds_no_python_and_no_namespace_clash() -> None:
    data = PACKAGE_DIR / "data"
    assert data.is_dir() and not list(data.rglob("*.py"))
    assert (PACKAGE_DIR / "__init__.py").is_file()  # helpers import as ``mi_issue_forge.<name>``


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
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


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_import_does_not_read_the_environment() -> None:
    tree = ast.parse((PACKAGE_DIR / "workflow.py").read_text(encoding="utf-8"))
    module_level = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    text = "\n".join(ast.unparse(n) for n in module_level)
    for banned in ("os.environ", "getenv", "open(", "print(", "read_text", "read_bytes", "urllib", "socket"):
        assert banned not in text, banned


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_no_module_prints() -> None:
    """Stdout is the host's NDJSON protocol channel; a stray print breaks the run."""
    for path in PACKAGE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id != "print", path.name


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_gitattributes_keep_data_files_byte_exact() -> None:
    data_rules = (PACKAGE_DIR / "data" / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "* -text" in data_rules
    golden_rules = (FIXTURES_DIR / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "golden/** -text" in golden_rules


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_fixtures_readme_lists_every_fixture() -> None:
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for path in sorted(FIXTURES.glob("*.json")):
        assert path.name in readme, path.name


@pytest.mark.shipped_switches
@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_default_config_matches_the_module() -> None:
    cfg = config_from_module(entry)
    assert cfg.language == "en" and cfg.max_running == 2 and make_cfg().teams == ("BER",)
    # stage 2: every new field reads its module constant; the shipped switch is on for the five allowlisted
    # issues, the program still does not merge
    assert cfg.execute_enabled is True and cfg.execute_only_issue_ids == EXEC_CONSTANTS["EXECUTE_ONLY_ISSUE_IDS"]
    assert cfg.auto_merge is False and cfg.auto_merge_shadow is True
    assert (cfg.execution_concurrency, cfg.max_rounds, cfg.extra_rounds) == (2, 3, 2)
    assert (cfg.auto_merge_max_lines, cfg.auto_merge_max_files, cfg.merge_method) == (400, 20, "merge")
    assert cfg.human_only_repos == frozenset() and cfg.ci_wait_max_seconds == 3600.0
    assert cfg.forbidden_paths == tuple(entry.FORBIDDEN_PATHS) and len(cfg.forbidden_paths) == 15
    assert cfg.test_paths == tuple(EXEC_CONSTANTS["TEST_PATHS"])
    assert (cfg.auto_merge_translation_max_lines, cfg.auto_merge_translation_max_files) == (1000, 40)
    assert cfg.github_api_url == "https://api.github.com" and cfg.github_owner == "mimukodik"
    assert cfg.github_token_placeholder == "GITHUB_TOKEN"
    assert cfg.exec_flow_label_names == (
        "pixi-implementing", "pixi-code-review", "pixi-fixing", "pixi-awaiting-merge",
        "pixi-manual-only", "pixi-auto-merged",
    )
    assert (cfg.execute_label_name, cfg.post_review_label_name, cfg.would_merge_label_name) == (
        "pixi-execute", "pixi-post-review", "pixi-would-merge",
    )
    assert set(cfg.exec_flow_label_names).isdisjoint(cfg.flow_label_names)  # pixi-needs-human stays stage 1's


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_exec_config_is_read_at_call_time(monkeypatch) -> None:
    monkeypatch.setattr(entry, "EXECUTE_ENABLED", True)
    monkeypatch.setattr(entry, "EXECUTE_ONLY_ISSUE_IDS", ["a", "b"])
    monkeypatch.setattr(entry, "HUMAN_ONLY_REPOS", ["mi-bolt"])
    monkeypatch.setattr(entry, "CI_WAIT_MAX_SECONDS", 90)
    cfg = config_from_module(entry)
    assert cfg.execute_enabled is True and cfg.execute_only_issue_ids == frozenset({"a", "b"})
    assert cfg.human_only_repos == frozenset({"mi-bolt"}) and cfg.ci_wait_max_seconds == 90.0
    monkeypatch.setattr(entry, "GITHUB_TRANSIENT_MAX_ROUNDS", 5)
    cfg = config_from_module(entry)
    assert cfg.github_transient_max_rounds == 5 and cfg.schedule_interval_seconds == float(entry.SCHEDULE["interval_seconds"])
    monkeypatch.setattr(entry, "EXECUTE_ONLY_ISSUE_IDS", "abc")
    with pytest.raises(TypeError):
        config_from_module(entry)
    monkeypatch.setattr(entry, "EXECUTE_ONLY_ISSUE_IDS", None)
    monkeypatch.setattr(entry, "HUMAN_ONLY_REPOS", "mi-bolt")
    with pytest.raises(TypeError):
        config_from_module(entry)


# --- stage 2: the wiring is switched off, has one merge call, and never sets a status --------------------


def _source(name: str) -> str:
    return (PACKAGE_DIR / name).read_text(encoding="utf-8")


@pytest.mark.shipped_switches
@pytest.mark.rule("D-4", "D-3", "D-8")
def test_the_shipped_stage_2_constants_are_in_the_source() -> None:
    source = _source("workflow.py")
    for line in (
        "EXECUTE_ENABLED = True", "AUTO_MERGE = False", "AUTO_MERGE_SHADOW = True", "EXECUTION_CONCURRENCY = 2",
        "MAX_ROUNDS = 3", "EXTRA_ROUNDS = 2", "GITHUB_TRANSIENT_MAX_ROUNDS = 2",
    ):
        assert re.search(rf"^{re.escape(line)}\b", source, re.MULTILINE), line
    assert entry.EXECUTE_ENABLED is True and entry.AUTO_MERGE is False and entry.AUTO_MERGE_SHADOW is True
    assert entry.EXECUTE_ONLY_ISSUE_IDS == EXEC_CONSTANTS["EXECUTE_ONLY_ISSUE_IDS"] and len(entry.EXECUTE_ONLY_ISSUE_IDS) == 6


@pytest.mark.rule("D-4", "E7")
def test_merge_pull_is_called_once_from_execute_under_an_auto_merge_test() -> None:
    sites = []
    for path in sorted(PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "merge_pull":
                tests, cursor = [], node
                while cursor in parents:
                    cursor = parents[cursor]
                    if isinstance(cursor, ast.If):
                        tests.append(ast.unparse(cursor.test))
                sites.append((path.name, tests))
    assert len(sites) == 1, sites
    name, tests = sites[0]
    assert name == "execute.py" and any("cfg.auto_merge" in t for t in tests), sites


@pytest.mark.no_rule("stage 2 decisions never set the status: a text rule of the docs, not a row")
def test_stage_2_decisions_never_reference_set_state() -> None:
    # The pass moves the status forward, in one place (``execute._move_forward``); no decision asks for a status.
    for name in ("execute.py", "exec_base.py", "exec_timeline.py", "exec_logic.py", "exec_resume.py"):
        tree = ast.parse(_source(name))
        if name == "execute.py":
            tree.body = [
                n for n in tree.body if not (isinstance(n, ast.AsyncFunctionDef) and n.name == "_move_forward")
            ]
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
        }
        assert not {"set_state", "SetState", "create_relation", "SET_STATE"} & names, name
        assert "set_state_id" not in names, name


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_every_stage_2_step_name_starts_with_exec() -> None:
    tree = ast.parse(_source("execute.py"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "step":
            first = node.args[0]
            assert isinstance(first, ast.JoinedStr), ast.unparse(first)  # an f-string with the issue in it
            head = first.values[0]
            assert isinstance(head, ast.Constant) and head.value.startswith("exec:"), ast.unparse(first)
            names.append(ast.unparse(first))
    assert len(names) == 7  # merge, branch update, labels, send-back comment, prompt, program comment (and one E8 variant), the forward status move


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_run_imports_execute_only_inside_functions() -> None:
    # execute.py imports run.py, so run.py may only import it lazily; and stage 1 imports nothing from stage 2's logic
    tree = ast.parse(_source("run.py"))
    top_level = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    imported = {n.module for n in top_level if isinstance(n, ast.ImportFrom)}
    assert "mi_issue_forge.execute" not in imported
    logic_tree = ast.parse(_source("logic.py"))
    logic_imports = {n.module for n in logic_tree.body if isinstance(n, ast.ImportFrom)}
    assert not {m for m in logic_imports if m and ("exec" in m or "github" in m or "merge_gate" in m)}


@pytest.mark.no_rule("registry, config and module shape checks of the workflow package")
def test_the_program_names_the_owner_and_the_pixi_login_only_in_their_two_settings() -> None:
    """Owner 2026-10-21 19:5x Budapest, "Egy beállításból": every owner name comes from GITHUB_OWNER,
    the Pixi user name from PIXI_GITHUB_LOGIN; no string of the program, no prompt file, holds either literally."""
    found: dict[str, set[str]] = {}
    for path in sorted(PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "mimukodik" in node.value.lower():
                found.setdefault(path.name, set()).add(node.value)
    # Temporary: the third place is the owner's list of repositories (owner/name), which names the owner in its entry
    assert found == {"workflow.py": {"mimukodik", "pixi-mimukodik", "mimukodik/agent-native"}}, found
    tree = ast.parse((PACKAGE_DIR / "workflow.py").read_text(encoding="utf-8"))
    named = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
        and "mimukodik" in node.value.value.lower()
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert named == {"GITHUB_OWNER", "PIXI_GITHUB_LOGIN"}
    for data_file in sorted((PACKAGE_DIR / "data").rglob("*.md")):
        assert "mimukodik" not in data_file.read_text(encoding="utf-8").lower(), data_file.name
