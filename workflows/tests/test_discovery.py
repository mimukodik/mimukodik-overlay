from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

WORKFLOWS_DIR = Path(__file__).resolve().parents[1]


def _declared_workflow_name(path: Path) -> str | None:
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "WORKFLOW_NAME"
            for target in node.targets
        ):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                return node.value.value
    return None


def _load(path: Path):
    module_name = f"_test_workflow_discovery.{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_host_style_discovery_finds_the_workflows() -> None:
    discovered = {}
    for path in sorted(WORKFLOWS_DIR.glob("*.py")):
        workflow_name = _declared_workflow_name(path)
        if workflow_name is None:
            continue
        module = _load(path)
        assert getattr(module, "WORKFLOW_NAME", None) == workflow_name
        assert callable(getattr(module, "handler", None))
        assert getattr(module, "WORKFLOW_PRINCIPAL", None) is True
        discovered[workflow_name] = path.name

    assert discovered == {
        "muhely_recording_summary": "muhely_recording_summary.py",
        "muhely_recording_title": "muhely_recording_title.py",
        "muhely_thread_title": "muhely_thread_title.py",
        "muhely_transcript_cleanup": "muhely_transcript_cleanup.py",
        "mi_issue_forge": "mi_issue_forge.py",
    }


def test_shared_helper_is_ignored_by_discovery() -> None:
    helper = WORKFLOWS_DIR / "muhely_small_tasks.py"
    assert _declared_workflow_name(helper) is None


def test_mi_issue_forge_helpers_are_ignored_by_discovery() -> None:
    helpers = sorted(WORKFLOWS_DIR.glob("mi_issue_forge_*.py"))
    assert [path.name for path in helpers] == [
        "mi_issue_forge_config.py",
        "mi_issue_forge_http.py",
        "mi_issue_forge_logic.py",
        "mi_issue_forge_prompts.py",
        "mi_issue_forge_run.py",
    ]
    assert all(_declared_workflow_name(path) is None for path in helpers)
