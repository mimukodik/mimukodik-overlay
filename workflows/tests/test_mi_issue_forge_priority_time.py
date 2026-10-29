"""Priority timestamps come from tracker history and failures ask for help."""

import asyncio
import dataclasses

import pytest
from _mi_issue_forge_fakes import FakeContext, World
from test_mi_issue_forge_engine import CFG, make_engine

from workflows.mi_issue_forge import labels


@pytest.mark.parametrize("bad", ["", "not-a-time"])
def test_own_unreadable_time_asks_then_reads_again(bad):
    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = bad
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    requests = []

    async def help_request(title, details):
        requests.append((title, details))
        world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:10Z"

    engine.needs_human = help_request
    assert asyncio.run(engine._priority()) == 10.0
    assert requests == [
        (
            "I could not read when pixi-priority was added.",
            [
                f'ENG-1: pixi-priority was added by a person, but its time in the Linear history is "{bad}"'
            ],
        )
    ]


def test_own_read_failure_asks_after_each_three_attempts():
    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:10Z"
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    original = world.tracker.label_actor
    calls = []
    requests = []

    def actor(issue, name):
        calls.append(name)
        if len(calls) <= 6:
            raise RuntimeError("history unavailable")
        return original(issue, name)

    async def help_request(title, details):
        requests.append((title, details))

    world.tracker.label_actor = actor
    engine.needs_human = help_request
    assert asyncio.run(engine._priority()) == 10.0
    assert len(calls) == 7
    assert len(requests) == 2
    assert all(
        details == ["RuntimeError: history unavailable"] for _, details in requests
    )
    names = [name for name in ctx.step_names if name.startswith("priority.when.")]
    assert len(names) == len(set(names)) == 3


@pytest.mark.parametrize("failure", ["time", "issue", "label"])
def test_holder_failure_asks_and_checks_again(failure):
    from test_mi_issue_forge_concurrency import SLOTS, busy, other_issue

    from workflows.mi_issue_forge.tracker import LabelActor

    world = World()
    busy(world, "other")
    world.tracker.other_issues["other"] = other_issue(
        "other", labels=(labels.PRIORITY,)
    )
    world.tracker.other_actors[("other", labels.PRIORITY)] = LabelActor(
        added=True, by_human=True, added_at=""
    )
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    original_issue = world.tracker.get_issue
    original_actor = world.tracker.label_actor
    fixed = False
    requests = []

    def get_issue(issue_id):
        if not fixed and failure == "issue":
            raise RuntimeError("issue unavailable")
        return original_issue(issue_id)

    def actor(issue, name):
        if not fixed and failure == "label":
            raise RuntimeError("label unavailable")
        return original_actor(issue, name)

    async def help_request(title, details):
        nonlocal fixed
        requests.append((title, details))
        fixed = True
        world.tracker.other_actors[("other", labels.PRIORITY)] = LabelActor(
            added=True, by_human=True, added_at="1970-01-01T00:00:10Z"
        )

    world.tracker.get_issue = get_issue
    world.tracker.label_actor = actor
    engine.needs_human = help_request
    asyncio.run(engine._check_holders())
    assert engine._holder_priority == {"other": 10.0}
    detail = {
        "time": 'OTHER: pixi-priority was added by a person, but its time in the Linear history is ""',
        "issue": "OTHER: reading the pixi-priority label failed: RuntimeError: issue unavailable",
        "label": "OTHER: reading the pixi-priority label failed: RuntimeError: label unavailable",
    }[failure]
    assert requests == [("I could not read when pixi-priority was added.", [detail])]
    assert len([n for n in ctx.step_names if n.startswith("slot.check.")]) == 2
    assert SLOTS in world.kv


def test_help_waiting_with_slot_does_not_reenter_priority():
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_concurrency import SLOTS, holder

    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "bad"
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    engine.slot = "regular"
    world.kv[SLOTS] = {
        "holders": {engine.issue_id: holder(engine.issue_id)},
        "queue": [],
    }
    world.kv[SLOTS]["holders"][engine.issue_id]["owner"] = engine._owner
    original = world.tracker.label_actor
    reads = []

    def actor(issue, name, **kwargs):
        if name == labels.PRIORITY:
            reads.append(world.tracker.added_at[name])
        return original(issue, name, **kwargs)

    def fix(w):
        assert reads == ["bad"]
        w.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:10Z"

    world.tracker.label_actor = actor
    world.humans["human"] = [resolve_human(fix)]
    assert asyncio.run(engine._priority()) == 10.0
    assert reads == ["bad", "1970-01-01T00:00:10Z"]
    assert len([b for b in world.tracker.bodies() if "I could not read when" in b]) == 1
    assert world.waits == ["human-1"]


@pytest.mark.parametrize("value", ["123", [], {}])
def test_slot_rejects_non_numeric_priority(value):
    from test_mi_issue_forge_slots import full_record

    from workflows.mi_issue_forge import slots

    record = full_record()
    record["holders"]["a"]["priority"] = value
    with pytest.raises(ValueError, match="invalid priority time"):
        slots.normalized(record)


def test_epoch_zero_is_a_valid_history_time():
    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:00Z"
    engine = make_engine(world, dataclasses.replace(CFG))
    engine.issue = world.tracker.get_issue(engine.issue_id)
    assert asyncio.run(engine._priority()) == 0.0


def test_the_check_leaves_the_runs_own_entry_alone():
    from test_mi_issue_forge_concurrency import SLOTS, busy, holder

    world = World()
    busy(world, "other")
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    world.kv[SLOTS]["holders"][engine.issue_id] = holder(engine.issue_id)
    world.tracker.issue_reads.clear()
    asyncio.run(engine._check_holders())
    assert engine._holder_priority == {"other": None}
    assert world.tracker.issue_reads == ["other"]
