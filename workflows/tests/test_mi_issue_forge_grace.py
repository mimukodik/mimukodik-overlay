"""mi-issue-forge: the Triage grace period against the fakes.

pixi-priority never changes the grace period: it only decides which waiting
issue gets the next free slot.
"""

from __future__ import annotations

import dataclasses

from test_mi_issue_forge_engine import CFG, happy_world, run

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.events import issue_topic


def test_a_priority_issue_still_waits_the_whole_grace_period():
    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)
    start = world.now
    times: list[float] = []
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        times.append(world.now)
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    cfg = dataclasses.replace(CFG)
    assert run(world, cfg, None)["status"] == "merged"
    # A whole grace period runs before any step starts, also with the label.
    assert times[0] - start >= cfg.grace_seconds
    # The grace period is a plain durable sleep, no event wait.
    assert any(s.endswith(":grace.wait") for s in world.sleeps)
    assert not world.bell_waits
    # pixi-priority is a person's label: the start leaves it on.
    assert labels.PRIORITY in world.tracker.label_names


def test_an_issue_ring_during_the_grace_does_not_end_it():
    world = happy_world()
    world.on_sleep = lambda w, name: w.ring(issue_topic(w.tracker.issue.id))
    start = world.now
    times: list[float] = []
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        times.append(world.now)
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    cfg = dataclasses.replace(CFG)
    assert run(world, cfg, None)["status"] == "merged"
    # An issue ring does not end the grace period: the run still
    # waits it out in full before its first step.
    assert times[0] - start >= cfg.grace_seconds
    assert not [
        s for s in world.sleeps if ":grace" in s and not s.endswith(":grace.wait")
    ]
    assert not world.bell_waits
