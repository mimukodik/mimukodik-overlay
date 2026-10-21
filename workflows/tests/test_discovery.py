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


def _host_walk() -> list[Path]:
    """The host's walk: ``rglob("*.py")`` minus ``__init__.py`` and ``_``-prefixed files."""
    return [
        path
        for path in sorted(WORKFLOWS_DIR.rglob("*.py"))
        if path.name != "__init__.py" and not path.name.startswith("_")
    ]


def test_host_style_discovery_finds_the_workflows() -> None:
    discovered = {}
    for path in _host_walk():
        workflow_name = _declared_workflow_name(path)
        if workflow_name is None:
            continue
        module = _load(path)
        assert getattr(module, "WORKFLOW_NAME", None) == workflow_name
        assert callable(getattr(module, "handler", None))
        assert getattr(module, "WORKFLOW_PRINCIPAL", None) is True
        discovered[workflow_name] = str(path.relative_to(WORKFLOWS_DIR))

    assert discovered == {
        "muhely_recording_summary": "muhely_recording_summary.py",
        "muhely_recording_title": "muhely_recording_title.py",
        "muhely_thread_title": "muhely_thread_title.py",
        "muhely_transcript_cleanup": "muhely_transcript_cleanup.py",
        "mi_issue_forge": "mi_issue_forge/workflow.py",
    }


def test_shared_helper_is_ignored_by_discovery() -> None:
    helper = WORKFLOWS_DIR / "muhely_small_tasks.py"
    assert _declared_workflow_name(helper) is None


def test_mi_issue_forge_helpers_are_ignored_by_discovery() -> None:
    package = WORKFLOWS_DIR / "mi_issue_forge"
    helpers = sorted(path for path in package.glob("*.py") if path.name != "workflow.py")
    assert [path.name for path in helpers] == [
        "__init__.py",
        "clients.py",
        "config.py",
        "drift.py",
        "exec_base.py",
        "exec_logic.py",
        "exec_prompts.py",
        "exec_resume.py",
        "exec_timeline.py",
        "execute.py",
        "github.py",
        "logic.py",
        "merge_gate.py",
        "prompts.py",
        "run.py",
    ]
    assert all(_declared_workflow_name(path) is None for path in helpers)
    walked = [path for path in _host_walk() if package in path.parents]
    assert walked == [package / "clients.py", package / "config.py", package / "drift.py", package / "exec_base.py",
                      package / "exec_logic.py", package / "exec_prompts.py", package / "exec_resume.py",
                      package / "exec_timeline.py", package / "execute.py", package / "github.py",
                      package / "logic.py",
                      package / "merge_gate.py", package / "prompts.py", package / "run.py",
                      package / "workflow.py"]
