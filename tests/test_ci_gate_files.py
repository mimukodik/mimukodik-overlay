from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_pr_open import AGENT_NATIVE_GATE, COMMON_GATE, NEAR_MISSES, pr_open

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "post-merge-review.yml"
TEXT = WORKFLOW.read_text()


def workflow_table() -> dict[str, list[str]]:
    raw = re.search(r"^      CI_GATE_FILES: '(.*)'$", TEXT, re.MULTILINE).group(1)
    return json.loads(raw.replace("''", "'"))


def workflow_match_program() -> str:
    block = re.search(r"^      MATCH: \|\n((?:        .*\n)+)", TEXT, re.MULTILINE).group(1)
    return "".join(line[8:] for line in block.splitlines(keepends=True))


def workflow_matches(repo: str, paths: list[str]) -> list[str]:
    jq = shutil.which("jq")
    assert jq, "jq is required: the workflow's matcher is a jq program"
    result = subprocess.run([jq, "-s", "-c", "--arg", "repo", repo, "--argjson", "table",
                             json.dumps(workflow_table()), workflow_match_program()],
                            input="".join(json.dumps(path) + "\n" for path in paths),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def test_workflow_table_is_pr_opens_table():
    assert workflow_table() == {repo: list(patterns) for repo, patterns in pr_open.CI_GATE_FILES.items()}


@pytest.mark.parametrize("repo", ["mimukodik/agent-native", "mimukodik/berek", "mimukodik/porta",
                                  "mimukodik/mimukodik-overlay", "MiMukodik/Agent-Native"])
def test_workflow_matcher_agrees_with_pr_open(repo):
    paths = COMMON_GATE + AGENT_NATIVE_GATE + NEAR_MISSES
    expected = sorted(path for path in paths if pr_open.is_ci_gate_file(repo, path))
    assert workflow_matches(repo, paths) == expected
    assert set(COMMON_GATE) <= set(expected)
    assert set(AGENT_NATIVE_GATE) <= set(expected) if repo.lower() == "mimukodik/agent-native" \
        else not set(AGENT_NATIVE_GATE) & set(expected)


def test_workflow_matches_its_own_file_and_a_previous_name():
    assert workflow_matches("mimukodik/berek", ["ci-disabled.yml", ".github/workflows/post-merge-review.yml"]) \
        == [".github/workflows/post-merge-review.yml"]
    assert ".previous_filename // empty" in TEXT


def test_workflow_never_runs_pr_code_and_flags_once():
    assert re.search(r"^on:\n  pull_request_target:\n    types: \[opened, synchronize, reopened\]\n", TEXT, re.MULTILINE)
    assert "actions/checkout" not in TEXT and "uses:" not in TEXT
    assert "pull_request.head" not in TEXT
    run = TEXT.split("        run: |\n", 1)[1]
    assert "${{" not in run
    assert re.search(r"^permissions:\n  contents: read\n  issues: write\n  pull-requests: write\n", TEXT, re.MULTILINE)
    assert 'event == "labeled" and .label.name == $label' in run
    assert run.index("team_reviewers[]=$TEAM") < run.index("assignees[]=$ASSIGNEE") < run.index("labels[]=$LABEL")
    assert "REVIEW_REQUEST_TOKEN: ${{ secrets.POST_MERGE_REVIEW_TOKEN }}" in TEXT
    assert "TEAM: agents" in TEXT and "ASSIGNEE: greg0x" in TEXT and "LABEL: post-merge-review" in TEXT
