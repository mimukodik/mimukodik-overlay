"""Pin the stage-2 switches and the guides list of the module for the behaviour tests.

The shipped values of EXECUTE_ENABLED and EXECUTE_ONLY_ISSUE_IDS are a rollout setting (the owner decided to
switch it on for four trial issues); it changes when the trial widens. The behaviour tests must not depend on it, so every
test of this directory runs with stage 2 off and unlimited unless it says otherwise: a test that needs the switch on
sets it itself (``exec_setup``/``install`` do), and a test that reads the shipped values carries
``@pytest.mark.shipped_switches`` and sees the module unpatched. The same goes for GUIDES_REPOS (a temporary owner decision): the
shipped list is the owner's choice of repositories, and the tests of the prompts are written for the list empty; a test of the
guides sets the list itself.
"""

from __future__ import annotations

import pytest

import mi_issue_forge.workflow as entry


def pytest_configure(config) -> None:
    config.addinivalue_line(
        "markers",
        "shipped_switches: the test reads the shipped EXECUTE_ENABLED / EXECUTE_ONLY_ISSUE_IDS / GUIDES_REPOS unpatched "
        "(the autouse fixture pin_stage_2_switches leaves them alone)",
    )


@pytest.fixture(autouse=True)
def pin_stage_2_switches(request, monkeypatch) -> None:
    if request.node.get_closest_marker("shipped_switches"):
        return
    monkeypatch.setattr(entry, "EXECUTE_ENABLED", False)
    monkeypatch.setattr(entry, "EXECUTE_ONLY_ISSUE_IDS", None)
    monkeypatch.setattr(entry, "GUIDES_REPOS", [])
