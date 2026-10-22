from __future__ import annotations

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WORKFLOWS_DIR = TESTS_DIR.parent

for path in (TESTS_DIR, WORKFLOWS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def pytest_configure(config) -> None:
    # The behaviour-rule markers of workflows/tests/mi_issue_forge (checked by test_mi_issue_forge_rules.py).
    config.addinivalue_line(
        "markers",
        'rule(*ids): the behaviour rule(s) the test protects: a stage-1 row ("S1-14b"), a stage-2 row ("E20"), '
        'a variant ("E15_QUESTION"), a merge condition ("MF-4") or a decision ("D-<number>"); see mi_issue_forge/rules.json',
    )
    config.addinivalue_line(
        "markers",
        'no_rule(reason): the test protects no behaviour rule of the registry (plumbing, fakes, document hashes); '
        "the reason is mandatory",
    )
