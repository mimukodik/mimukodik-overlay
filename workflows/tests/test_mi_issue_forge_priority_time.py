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
    detail = {
        "time": 'OTHER: pixi-priority was added by a person, but its time in the Linear history is ""',
        "issue": "OTHER: reading the pixi-priority label failed: RuntimeError: issue unavailable",
        "label": "OTHER: reading the pixi-priority label failed: RuntimeError: label unavailable",
    }[failure]
    assert requests == [("I could not read when pixi-priority was added.", [detail])]
    # An answered help request ends the check: the slot take that follows it
    # (in the acquire loop) prunes holders whose runs ended, and the check
    # reads them again after that, in its next call.
    assert engine._holder_priority == {}
    assert len([n for n in ctx.step_names if n.startswith("slot.check.")]) == 1
    assert SLOTS in world.kv
    asyncio.run(engine._check_holders())
    assert engine._holder_priority == {"other": 10.0}
    assert len([n for n in ctx.step_names if n.startswith("slot.check.")]) == 2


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


def test_removed_priority_while_help_open_ends_without_help_again():
    """A person's malformed label time asks once; while the help request is
    open the person removes pixi-priority, and the next iteration re-reads
    the issue instead of asking with the same stale read again."""
    from _mi_issue_forge_fakes import resolve_human

    from workflows.mi_issue_forge.tracker import LabelActor

    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "not-a-time"
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    original = world.tracker.label_actor

    def actor(issue, name, **kwargs):
        # Linear's history read: the recorded add stays readable even after
        # the label is gone from the issue's current label set.
        if issue.id not in world.tracker.other_issues and name == labels.PRIORITY:
            return LabelActor(
                added=True,
                by_human=True,
                actor_name="Ada",
                added_at=world.tracker.added_at.get(name, ""),
            )
        return original(issue, name, **kwargs)

    def fix(w):
        w.tracker.human_remove(labels.PRIORITY)

    world.tracker.label_actor = actor
    world.humans["human"] = [resolve_human(fix)]
    assert asyncio.run(engine._priority()) is None
    assert len([b for b in world.tracker.bodies() if "I could not read when" in b]) == 1
    assert [n for n in ctx.step_names if n.startswith("priority.when.")] == [
        "priority.when.0001"
    ]


def test_answered_holder_help_takes_the_freed_slot_once():
    """An unreadable holder issue asks once; while the help request is open
    that holder's run ends, so after the answer the run takes the freed slot
    (the take prunes ended holders) without a second help request and
    without a wait in between."""
    from test_mi_issue_forge_concurrency import SLOTS, busy

    # One regular slot, held by "other": the run queues, so the holder help
    # and the take after its answer are the whole story.
    cfg = dataclasses.replace(CFG, regular_slots=1, extra_slots=0)
    world = World()
    busy(world, "other")
    ctx = FakeContext(world)
    engine = make_engine(world, cfg, ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    original_issue = world.tracker.get_issue
    registers: list[str] = []

    def get_issue(issue_id):
        # The issue is gone from the tracker: its read keeps failing.
        if issue_id == "other":
            raise RuntimeError("issue unavailable")
        return original_issue(issue_id)

    async def help_request(title, details):
        registers.append(title)
        if len(registers) > 1:
            raise AssertionError("asked about the holder a second time")
        world.run_states = {"task-other": "failed"}

    world.tracker.get_issue = get_issue
    engine.needs_human = help_request  # type: ignore[method-assign]

    async def still_wanted():
        return ""

    kind = asyncio.run(engine.acquire_slot(returning=True, still_wanted=still_wanted))
    assert kind == ""
    assert engine.slot == "regular"
    assert registers == ["I could not read when pixi-priority was added."]
    assert world.sleeps == []
    assert set(world.kv[SLOTS]["holders"]) == {engine.issue_id}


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


def test_removed_label_clears_cached_priority_without_history_read():
    world = World()
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:10Z"
    ctx = FakeContext(world)
    engine = make_engine(world, dataclasses.replace(CFG), ctx)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    original = world.tracker.label_actor
    reads = []

    def actor(issue, name):
        reads.append(name)
        return original(issue, name)

    world.tracker.label_actor = actor
    assert asyncio.run(engine._priority()) == 10.0
    assert reads == [labels.PRIORITY]
    world.tracker.human_remove(labels.PRIORITY)
    engine.issue = world.tracker.get_issue(engine.issue_id)
    assert asyncio.run(engine._priority()) is None
    assert reads == [labels.PRIORITY]
    assert engine._priority_at is None
    assert engine._priority_read is False
