"""Slot changes notify the platform after successful writes."""

import asyncio
import copy

import pytest
from _mi_issue_forge_fakes import FakeContext, WouldSuspend
from test_mi_issue_forge_concurrency import busy
from test_mi_issue_forge_engine import happy_world, make_engine


def test_slot_change_notifies_after_successful_compare_and_swap():
    world = happy_world()
    engine = make_engine(world)
    asyncio.run(
        engine._slot_change(
            "release",
            lambda record, now: (
                {**record, "queue": [{"issue": "q", "owner": "task-q"}]},
                None,
            ),
        )
    )
    assert world.slot_rings == ["linear"]


def test_refused_write_does_not_ring_and_notification_requires_matching_key():
    world = happy_world()
    ctx = FakeContext(world)

    async def check():
        assert not await ctx.kv_put(
            "slots:linear", {}, expected={"wrong": True}, notify_slot="linear"
        )
        assert world.slot_rings == []
        with pytest.raises(ValueError):
            await ctx.kv_put("slots:linear", {}, notify_slot="linear")
        with pytest.raises(AssertionError):
            await ctx.kv_put("slots:other", {}, expected=None, notify_slot="linear")

    asyncio.run(check())


def test_slot_dependencies_include_pruned_protected_issue():
    world = happy_world()
    engine = make_engine(world)
    engine.resume_stopped = {"stopped", "stale"}
    record = {
        "holders": {},
        "queue": [{"issue": "q", "owner": "stopped"}],
        "continuing": {"q": "stale"},
    }
    before = engine._slot_dependencies(record)
    after = engine._slot_dependencies({**record, "continuing": {}})
    assert before == {"tasks": ["stale", "stopped"], "issues": []}
    assert after == {"tasks": ["stopped"], "issues": ["q"]}


def test_take_without_checked_record_only_prunes():
    from workflows.mi_issue_forge.engine import REDISCOVER

    world = happy_world()
    engine = make_engine(world)
    assert asyncio.run(engine._take_slot(returning=False)) == REDISCOVER
    assert world.kv.get("slots:linear") is None
    assert world.slot_rings == []


def test_acquisition_subscribes_and_reads_before_taking():
    world = happy_world()
    engine = make_engine(world)

    async def wanted():
        await engine.read_issue()
        return ""

    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    names = engine.ctx.step_names
    subscribe = next(
        i for i, name in enumerate(names) if name.startswith("bell.subscribe.")
    )
    read = next(i for i, name in enumerate(names) if "issue.read" in name)
    takes = [i for i, name in enumerate(names) if name.startswith("slot.take.")]
    check = next(i for i, name in enumerate(names) if name.startswith("slot.check."))
    assert subscribe < read < takes[0] < check < takes[1]


def test_blocked_slot_suspends_on_an_untimed_bell():
    world = happy_world()
    world.suspend_probe = True
    busy(world, "a", "b")
    engine = make_engine(world)

    async def wanted():
        await engine.read_issue()
        return ""

    with pytest.raises(WouldSuspend, match="the run would wait forever"):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert world.bell_waits
    assert world.wait_timeouts[-1][1] is None


def test_ended_holder_wakes_waiter_and_is_pruned():
    world = happy_world()
    busy(world, "a", "b")
    world.run_states = {"task-a": "running", "task-b": "running"}
    engine = make_engine(world)
    ended = []
    sleeps = []
    sleep = engine.ctx.sleep

    async def capture_sleep(name, seconds):
        sleeps.append(name)
        await sleep(name, seconds)

    engine.ctx.sleep = capture_sleep

    def end_holder(w, bell):
        w.run_states["task-b"] = "completed"
        ended.append(w.now)

    world.on_bell_wait = end_holder

    async def wanted():
        await engine.read_issue()
        return ""

    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    assert engine.slot == "regular"
    assert "b" not in world.kv["slots:linear"]["holders"]
    assert world.bell_waits
    assert not sleeps
    assert world.now == ended[0]


def test_failed_check_asks_and_starts_a_new_observation():
    world = happy_world()
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    original = ctx.kv_get
    failures = [3]
    requests = []

    async def read(key):
        if ctx.step_names[-1].startswith("slot.check.") and failures[0]:
            failures[0] -= 1
            raise RuntimeError("store unavailable")
        return await original(key)

    async def help_request(label, error):
        requests.append((label, error))

    async def wanted():
        await engine.read_issue()
        return ""

    ctx.kv_get = read
    engine._on_failure = help_request
    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    assert requests == [("slot.check", "RuntimeError: store unavailable")]
    assert len([n for n in ctx.step_names if n.startswith("slot.check.")]) == 2
    assert len([n for n in ctx.step_names if n.startswith("bell.subscribe.")]) == 2


@pytest.mark.parametrize("failure", ["history", "time"])
def test_priority_help_ends_observation_before_another_take(failure):
    from _mi_issue_forge_fakes import resolve_human

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)
    if failure == "time":
        world.tracker.added_at[labels.PRIORITY] = "bad"
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    actor = world.tracker.label_actor
    requests = []

    def read_actor(issue, name, **kwargs):
        if (
            failure == "history"
            and name == labels.PRIORITY
            and labels.NEEDS_HUMAN not in world.tracker.label_names
        ):
            raise RuntimeError("history unavailable")
        return actor(issue, name, **kwargs)

    async def help_request(*args):
        requests.append(args)
        world.tracker.human_status("Backlog")

    async def wanted():
        issue = await engine.read_issue()
        return "not_in_triage" if issue.status_name == "Backlog" else ""

    world.tracker.label_actor = read_actor
    if failure == "history":
        world.humans["human"] = [
            resolve_human(lambda w: w.tracker.human_status("Backlog"))
        ]
    else:
        engine._on_failure = help_request
        engine.needs_human = help_request
    assert (
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
        == "not_in_triage"
    )
    if failure == "history":
        comments = world.tracker.bodies()
        assert (
            sum(
                "Technical failure in step “priority.when”" in body for body in comments
            )
            == 1
        )
        assert any("RuntimeError: history unavailable" in body for body in comments)
    else:
        assert len(requests) == 1
    assert len([n for n in ctx.step_names if n.startswith("priority.when.")]) == 1
    assert not any(n.startswith("slot.take.") for n in ctx.step_names)


def test_other_slot_operations_log_a_failed_protected_issue_read():
    from workflows.mi_issue_forge import slots

    world = happy_world()
    engine = make_engine(world)
    engine.resume_stopped = {"task-q"}
    world.kv["slots:linear"] = {
        "holders": {},
        "queue": [{"issue": "q", "owner": "task-q"}],
    }
    original = world.tracker.get_issue

    def read(issue):
        if issue == "q":
            raise RuntimeError("tracker unavailable")
        return original(issue)

    world.tracker.get_issue = read
    asyncio.run(engine._slot_change("renew", lambda record, now: (record, None)))
    assert slots.normalized(world.kv["slots:linear"])["queue"][0]["issue"] == "q"
    assert any(
        log["event"] == "mi_issue_forge_slot_issue_read_failed"
        for log in engine.ctx.logs
    )


def test_dependency_with_no_owner_still_subscribes_holder_issue():
    engine = make_engine(happy_world())
    assert engine._slot_dependencies(
        {"holders": {"a": {}}, "queue": [], "continuing": {}}
    ) == {"tasks": [], "issues": ["a"]}


@pytest.mark.parametrize("after_take", [False, True])
def test_answered_added_subscription_restarts_before_taking(after_take):
    from test_mi_issue_forge_concurrency import holder, other_issue

    world = happy_world()
    if not after_take:
        busy(world, "a", "b")
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    subscribe = ctx.subscribe_bell
    take = engine._take_slot
    takes = []
    helped = []
    subscriptions = []
    reads = []
    failures = [3]

    async def subscribe_topics(event, bell, topics):
        subscriptions.append((len(helped), bell, ctx.step_names[-1]))
        if failures[0] and any(
            t.get("task_id") == ("task-c" if after_take else "task-a") for t in topics
        ):
            failures[0] -= 1
            raise RuntimeError("subscription unavailable")
        return await subscribe(event, bell, topics)

    async def answer(label, error):
        helped.append((label, error))
        world.tracker.human_status("Backlog")

    async def take_slot(*, returning):
        takes.append(True)
        if after_take and len(takes) == 2:
            world.kv["slots:linear"] = {"holders": {"c": holder("c")}, "queue": []}
            world.tracker.other_issues["c"] = other_issue("c")
        return await take(returning=returning)

    async def wanted():
        reads.append((len(helped), len(subscriptions)))
        issue = await engine.read_issue()
        return "not_in_triage" if issue.status_name == "Backlog" else ""

    ctx.subscribe_bell = subscribe_topics
    engine._on_failure = answer
    engine._take_slot = take_slot
    assert (
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
        == "not_in_triage"
    )
    assert helped == [("bell.subscribe", "RuntimeError: subscription unavailable")]
    assert len(takes) == (2 if after_take else 1)
    before = [bell for phase, bell, _ in subscriptions if not phase]
    after = [(bell, step) for phase, bell, step in subscriptions if phase]
    assert after and after[-1][0] not in before
    assert after[-1][1].startswith("bell.subscribe.")
    assert reads[-1] == (1, len(subscriptions))


def test_holder_label_changed_during_subscription_is_read_again(monkeypatch):
    import dataclasses

    from test_mi_issue_forge_concurrency import other_issue
    from test_mi_issue_forge_engine import CFG

    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.tracker import LabelActor

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
    busy(world, "a")
    world.kv["slots:linear"]["holders"]["a"]["boundary"] = slots.WORK
    engine = make_engine(
        world, dataclasses.replace(CFG, regular_slots=1, extra_slots=0)
    )
    known = []
    take = slots.take

    def capture(*args, **kwargs):
        known.append(kwargs["known"])
        return take(*args, **kwargs)

    def subscribe(w, bell, topics):
        if any(t.get("issue_id") == "a" for t in topics):
            w.tracker.other_issues["a"] = other_issue("a", labels=(labels.PRIORITY,))
            w.tracker.other_actors[("a", labels.PRIORITY)] = LabelActor(
                added=True, by_human=True, added_at="1970-01-01T00:00:20Z"
            )

    async def wanted():
        await engine.read_issue()
        return ""

    monkeypatch.setattr(slots, "take", capture)
    world.on_subscribe = subscribe
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert known and known[0]["a"] == 20.0
    assert "a" not in world.kv["slots:linear"].get("yielded", {})


def test_ended_holder_is_pruned_before_its_unreadable_issue_is_checked():
    world = happy_world()
    busy(world, "a", "b")
    world.run_states = {"task-a": "completed", "task-b": "running"}
    engine = make_engine(world)
    original = world.tracker.get_issue
    trace = []
    take = engine._take_slot

    async def capture_take(*, returning):
        rings = len(world.slot_rings)
        result = await take(returning=returning)
        trace.append(
            (
                "take",
                result,
                copy.deepcopy(world.kv["slots:linear"]),
                len(world.slot_rings) - rings,
            )
        )
        return result

    def read(issue):
        trace.append(("read", issue))
        if issue == "a":
            raise RuntimeError("deleted")
        return original(issue)

    async def wanted():
        await engine.read_issue()
        return ""

    world.tracker.get_issue = read
    engine._take_slot = capture_take
    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    assert engine.slot == "regular"
    assert "a" not in world.kv["slots:linear"]["holders"]
    assert not world.bell_waits
    first = next(x for x in trace if x[0] == "take")
    assert first[1] == "rediscover" and "a" not in first[2]["holders"] and first[3] == 1
    assert trace.index(first) < trace.index(("read", "b"))


@pytest.mark.parametrize("race", ["new_holder", "conflict"])
def test_changed_record_is_checked_again_before_priority_take(monkeypatch, race):
    import dataclasses

    from test_mi_issue_forge_concurrency import holder, other_issue
    from test_mi_issue_forge_engine import CFG

    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.tracker import LabelActor

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
    busy(world, "a")
    world.kv["slots:linear"]["holders"]["a"]["boundary"] = slots.WORK
    ctx = FakeContext(world)
    engine = make_engine(
        world, dataclasses.replace(CFG, regular_slots=1, extra_slots=0), ctx
    )
    target = "c" if race == "new_holder" else "a"
    if race == "new_holder":
        world.tracker.other_issues["a"] = other_issue("a", labels=(labels.PRIORITY,))
        world.tracker.other_actors[("a", labels.PRIORITY)] = LabelActor(
            added=True, by_human=True, added_at="1970-01-01T00:00:10Z"
        )
    world.tracker.other_actors[(target, labels.PRIORITY)] = LabelActor(
        added=True, by_human=True, added_at="1970-01-01T00:00:20Z"
    )
    old_get = ctx.kv_get
    injected = []
    take = slots.take
    engine_take = engine._take_slot
    attempts = []
    known = []
    injected_record = []
    trace = []
    subscribe = ctx.subscribe_bell
    original_issue = world.tracker.get_issue

    async def traced_subscribe(event, bell, topics):
        trace.extend(("subscribe", topic.get("issue_id")) for topic in topics)
        return await subscribe(event, bell, topics)

    def traced_issue(issue):
        trace.append(("issue", issue))
        return original_issue(issue)

    async def capture_attempt(*, returning):
        before = len(world.slot_rings)
        result = await engine_take(returning=returning)
        trace.append(("take", result))
        if race == "new_holder" and len(attempts) == 1:
            assert world.kv.get("slots:linear") == injected_record[0]
        attempts.append((result, len(world.slot_rings) - before))
        return result

    engine._take_slot = capture_attempt

    def capture(*args, **kwargs):
        known.append(kwargs["known"])
        return take(*args, **kwargs)

    def modify():
        if race == "new_holder":
            world.kv["slots:linear"]["holders"]["c"] = {
                **holder("c"),
                "boundary": slots.WORK,
            }
        else:
            world.kv["slots:linear"]["holders"]["a"]["priority"] = 20.0
        world.tracker.other_issues[target] = other_issue(
            target, labels=(labels.PRIORITY,)
        )
        injected.append(True)
        injected_record.append(copy.deepcopy(world.kv["slots:linear"]))

    async def get(key):
        if (
            race == "new_holder"
            and not injected
            and len([n for n in ctx.step_names if n.startswith("slot.take.")]) == 2
        ):
            modify()
        trace.append(("record", key))
        return await old_get(key)

    if race == "conflict":
        world.slot_conflicts = 1
        world.on_slot_conflict = lambda w: modify()
    ctx.kv_get = get
    ctx.subscribe_bell = traced_subscribe
    world.tracker.get_issue = traced_issue
    monkeypatch.setattr(slots, "take", capture)

    async def wanted():
        await engine.read_issue()
        return ""

    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    rediscoveries = [
        v
        for n, v in ctx.memo.items()
        if n.startswith("slot.take.")
        and v.get("value", {}).get("result") == "rediscover"
    ]
    assert len(rediscoveries) >= 2
    assert attempts[1] == ("rediscover", 0)
    if race == "new_holder":
        rejected = trace.index(
            ("take", "rediscover"), trace.index(("take", "rediscover")) + 1
        )
        subscribed = trace.index(("subscribe", target), rejected)
        record = trace.index(("record", "slots:linear"), rejected)
        issue = trace.index(("issue", target), rejected)
        next_take = next(
            i for i in range(rejected + 1, len(trace)) if trace[i][0] == "take"
        )
        assert subscribed < record < issue < next_take
    assert known[-1][target] == 20.0
    assert target not in world.kv["slots:linear"].get("yielded", {})
    bell = next(
        b
        for b in world.bells.values()
        if (("kind", "task_end"), ("task_id", f"task-{target}")) in b["topics"]
    )
    assert (("issue_id", target), ("kind", "linear_issue")) in bell["topics"]


def test_stale_continuation_prune_discovers_protected_issue():
    from test_mi_issue_forge_concurrency import other_issue

    world = happy_world()
    world.suspend_probe = True
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    engine.resume_stopped = {"old", "stale"}
    world.tracker.other_issues["q"] = other_issue("q")
    world.kv["slots:linear"] = {
        "holders": {},
        "queue": [{"issue": "q", "owner": "old"}],
        "continuing": {"q": "stale"},
    }
    world.run_states = {"stale": "cancelled"}
    added = []
    trace = []
    take = engine._take_slot
    check = engine._check_holders

    def subscribed(w, bell, topics):
        added.extend(topics)
        trace.extend(("subscribe", t.get("issue_id")) for t in topics)

    async def traced_take(*, returning):
        rings = len(world.slot_rings)
        result = await take(returning=returning)
        trace.append(
            (
                "take",
                result,
                copy.deepcopy(world.kv["slots:linear"]),
                len(world.slot_rings) - rings,
            )
        )
        return result

    async def traced_check():
        trace.append(("check",))
        return await check()

    world.on_subscribe = subscribed
    before_wait = []
    world.before_wait = lambda w, name, bell: before_wait.append(len(trace))
    engine._take_slot = traced_take
    engine._check_holders = traced_check

    async def wanted():
        await engine.read_issue()
        return ""

    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    takes = [v for n, v in ctx.memo.items() if n.startswith("slot.take.")]
    assert takes[0]["value"]["result"] == "rediscover"
    assert "q" in takes[0]["value"]["issues"]
    assert {"kind": "linear_issue", "issue_id": "q"} in added
    assert takes[1]["value"]["result"] != "rediscover"
    assert world.slot_rings[0] == "linear"
    pruning = next(x for x in trace if x[0] == "take")
    assert (
        pruning[1] == "rediscover"
        and pruning[2].get("continuing", {}) == {}
        and pruning[3] == 1
    )
    trace = trace[: before_wait[0]]
    wait_takes = [x for x in trace if x[0] == "take"]
    assert len(wait_takes) == 2
    subscribed = trace.index(("subscribe", "q"))
    assert (
        trace.index(pruning)
        < subscribed
        < trace.index(("check",), subscribed)
        < trace.index(wait_takes[1])
    )


def test_protected_issue_closing_wakes_waiter_without_a_slot_write():
    import dataclasses

    from test_mi_issue_forge_concurrency import other_issue
    from test_mi_issue_forge_engine import CFG

    world = happy_world()
    busy(world, "a")
    world.run_states = {"task-a": "cancelled"}
    engine = make_engine(
        world, dataclasses.replace(CFG, regular_slots=1, extra_slots=0)
    )
    engine.resume_stopped = {"task-a"}
    seen = []

    def close(w, bell):
        seen.append(len(w.slot_rings))
        w.tracker.other_issues["a"] = other_issue(
            "a", status_kind="completed", status_name="Done"
        )

    async def wanted():
        await engine.read_issue()
        return ""

    world.on_bell_wait = close
    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    assert seen
    assert engine.slot == "regular"
    assert "a" not in world.kv["slots:linear"]["holders"]


def test_issue_is_read_after_subscribing_before_the_first_take():
    world = happy_world()
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    original = ctx.subscribe_bell

    async def subscribe(event, bell, topics):
        world.tracker.human_status("Backlog")
        return await original(event, bell, topics)

    ctx.subscribe_bell = subscribe
    assert asyncio.run(engine.start()) == "not_in_triage"
    assert not any(name.startswith("slot.take.") for name in ctx.step_names)
    assert not world.slot_rings
    assert not world.tracker.bodies()
    assert not any(name.startswith("status.in_progress") for name in ctx.step_names)


def test_waiter_priority_time_is_read_in_each_observation(monkeypatch):
    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.events import issue_topic

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:10Z"
    busy(world, "a", "b", extra="c")
    world.kv["slots:linear"]["queue"] = [
        {"issue": "q", "owner": "task-q", "priority": 20.0}
    ]
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    take = slots.take
    priorities = []
    queues = []

    def capture(*args, **kwargs):
        priorities.append(kwargs["priority"])
        return take(*args, **kwargs)

    def change(w, bell):
        queues.append([e["issue"] for e in w.kv["slots:linear"]["queue"]])
        if len(queues) == 1:
            w.tracker.human_remove(labels.PRIORITY)
            w.tracker.human_add(labels.PRIORITY)
            w.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
            w.ring(issue_topic(engine.issue_id))

    async def wanted():
        await engine.read_issue()
        return ""

    monkeypatch.setattr(slots, "take", capture)
    world.on_bell_wait = change
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert 10.0 in priorities and 30.0 in priorities
    assert queues[0].index(engine.issue_id) < queues[0].index("q")
    assert queues[-1].index("q") < queues[-1].index(engine.issue_id)
    assert len([n for n in ctx.step_names if n.startswith("priority.when.")]) >= 2


def test_holder_added_during_discovery_is_subscribed_before_wait():
    from test_mi_issue_forge_concurrency import holder, other_issue

    from workflows.mi_issue_forge.events import issue_topic, task_topic

    world = happy_world()
    world.suspend_probe = True
    busy(world, "a", "b")
    engine = make_engine(world)
    added = []

    def subscribe(w, bell, topics):
        added.extend(topics)
        if (
            any(t.get("issue_id") == "a" for t in topics)
            and "c" not in w.kv["slots:linear"]["holders"]
        ):
            w.kv["slots:linear"]["holders"]["c"] = holder("c")
            w.tracker.other_issues["c"] = other_issue("c")

    async def wanted():
        await engine.read_issue()
        return ""

    world.on_subscribe = subscribe
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert task_topic("task-c") in added
    assert issue_topic("c") in added


@pytest.mark.parametrize("leave", [False, True])
def test_holder_help_restarts_with_issue_read_and_pruning_take(monkeypatch, leave):
    from test_mi_issue_forge_concurrency import other_issue

    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.tracker import LabelActor

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
    busy(world, "a", "b", extra="c")
    world.kv["slots:linear"]["holders"]["a"]["boundary"] = slots.WORK
    world.tracker.other_issues["a"] = other_issue("a", labels=(labels.PRIORITY,))
    world.tracker.other_actors[("a", labels.PRIORITY)] = LabelActor(
        added=True, by_human=True, added_at="1970-01-01T00:00:20Z"
    )
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    actor = world.tracker.label_actor
    take = engine._take_slot
    fixed = [False]
    after = []
    take_calls = []
    slots_take = slots.take

    def read_actor(issue, name):
        if issue.id == "a" and not fixed[0]:
            raise RuntimeError("history unavailable")
        return actor(issue, name)

    def capture(*args, **kwargs):
        take_calls.append(kwargs["known"])
        return slots_take(*args, **kwargs)

    async def take_slot(*, returning):
        count, rings = len(take_calls), len(world.slot_rings)
        result = await take(returning=returning)
        if fixed[0]:
            after.append(
                (result, len(take_calls) - count, len(world.slot_rings) - rings)
            )
        return result

    async def answer(title, details):
        fixed[0] = True
        if leave:
            world.tracker.human_status("Backlog")

    async def wanted():
        issue = await engine.read_issue()
        return "not_in_triage" if issue.status_name == "Backlog" else ""

    world.tracker.label_actor = read_actor
    engine.needs_human = answer
    engine._take_slot = take_slot
    monkeypatch.setattr(slots, "take", capture)
    if leave:
        assert (
            asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
            == "not_in_triage"
        )
        assert not after
    else:
        with pytest.raises(WouldSuspend):
            asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
        assert after[0] == ("rediscover", 0, 0)
        assert take_calls[-1]["a"] == 20.0
        assert "a" not in world.kv["slots:linear"].get("yielded", {})


def test_self_ring_only_adds_one_observation_before_suspension():
    world = happy_world()
    world.self_rings = True
    world.suspend_probe = True
    busy(world, "a", "b")
    engine = make_engine(world)

    async def wanted():
        await engine.read_issue()
        return ""

    with pytest.raises(WouldSuspend, match="the run would wait forever"):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert len([name for name in world.bells if name.endswith(":slot")]) <= 2
    assert not world.tracker.bodies()


def test_take_help_restarts_and_reads_removed_priority(monkeypatch):
    from test_mi_issue_forge_concurrency import other_issue

    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.tracker import LabelActor

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
    busy(world, "a", "b", extra="c")
    world.kv["slots:linear"]["queue"] = [
        {"issue": "q", "key": "Q", "owner": "old", "priority": 20.0}
    ]
    world.tracker.other_issues["q"] = other_issue("q")
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    engine.resume_stopped = {"old"}
    original_read = world.tracker.get_issue
    original_take = slots.take
    original_engine_take = engine._take_slot
    failures = [3]
    requests = []
    outcomes = []
    priorities = []
    known = []

    def read(issue):
        if issue == "q" and failures[0]:
            failures[0] -= 1
            raise RuntimeError("tracker unavailable")
        return original_read(issue)

    def capture(*args, **kwargs):
        priorities.append(kwargs["priority"])
        known.append(kwargs["known"].copy())
        return original_take(*args, **kwargs)

    async def take(*, returning):
        result = await original_engine_take(returning=returning)
        outcomes.append(result)
        return result

    async def answer(label, error):
        requests.append((label, error))
        world.tracker.human_remove(labels.PRIORITY)
        world.tracker.other_issues["a"] = other_issue("a", labels=(labels.PRIORITY,))
        world.tracker.other_actors[("a", labels.PRIORITY)] = LabelActor(
            added=True, by_human=True, added_at="1970-01-01T00:00:20Z"
        )

    async def wanted():
        await engine.read_issue()
        return ""

    world.tracker.get_issue = read
    engine._take_slot = take
    engine._on_failure = answer
    monkeypatch.setattr(slots, "take", capture)
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert outcomes[0] == "helped"
    assert requests == [
        (
            "slot.take",
            "RuntimeError: Q: reading the issue failed: RuntimeError: tracker unavailable",
        )
    ]
    assert priorities and all(priority is None for priority in priorities)
    first_take = next(
        i for i, name in enumerate(ctx.step_names) if name.startswith("slot.take.")
    )
    after_help = ctx.step_names[first_take + 1 :]
    subscribe = next(
        i for i, name in enumerate(after_help) if name.startswith("bell.subscribe.")
    )
    read = next(i for i, name in enumerate(after_help) if name.endswith(":issue.read"))
    prune = next(
        i for i, name in enumerate(after_help) if name.startswith("slot.take.")
    )
    check = next(
        i for i, name in enumerate(after_help) if name.startswith("slot.check.")
    )
    commit = next(
        i
        for i, name in enumerate(after_help)
        if i > check and name.startswith("slot.take.")
    )
    assert subscribe < read < prune < check < commit
    assert known[0]["a"] == 20.0
    assert [e["issue"] for e in world.kv["slots:linear"]["queue"]].index("q") < [
        e["issue"] for e in world.kv["slots:linear"]["queue"]
    ].index(engine.issue_id)


def test_failed_ended_holder_status_asks_then_prunes_before_check():
    world = happy_world()
    busy(world, "a", "b")
    world.run_states = {"task-a": "completed", "task-b": "running"}
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    original_status = ctx.run_status
    original_issue = world.tracker.get_issue
    requests = []
    fixed = [False]
    trace = []
    take = engine._take_slot

    async def capture_take(*, returning):
        rings = len(world.slot_rings)
        result = await take(returning=returning)
        trace.append(
            (
                "take",
                result,
                copy.deepcopy(world.kv["slots:linear"]),
                len(world.slot_rings) - rings,
            )
        )
        return result

    async def status(task):
        if task == "task-a" and not fixed[0]:
            raise RuntimeError("status unavailable")
        return await original_status(task)

    def read(issue):
        trace.append(("read", issue))
        if issue == "a":
            raise RuntimeError("deleted")
        return original_issue(issue)

    async def answer(label, error):
        requests.append((label, error))
        fixed[0] = True

    async def wanted():
        await engine.read_issue()
        return ""

    ctx.run_status = status
    world.tracker.get_issue = read
    engine._on_failure = answer
    engine._take_slot = capture_take
    assert asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted)) == ""
    assert requests == [("slot.take", "RuntimeError: status unavailable")]
    assert engine.slot == "regular"
    assert not world.bell_waits
    pruning = next(x for x in trace if x[0] == "take" and x[1] == "rediscover")
    assert "a" not in pruning[2]["holders"] and pruning[3] == 1
    assert trace.index(pruning) < trace.index(("read", "b"))


def test_slot_api_has_no_targeted_bell_and_boundary_returns_status():
    import inspect

    from workflows.mi_issue_forge import slots
    from workflows.mi_issue_forge.config import ForgeConfig

    assert "slot_poll_seconds" not in ForgeConfig.__dataclass_fields__
    assert not hasattr(FakeContext, "emit_event")
    assert "bell" not in inspect.signature(slots.take).parameters
    record, status = slots.boundary(
        {}, "issue", "owner", 0.0, at=False, regular=2, extra=1
    )
    assert status == "lost"
    assert isinstance(record, dict)


def test_next_observation_uses_new_holder_and_waiter_priorities(monkeypatch):
    import dataclasses

    from test_mi_issue_forge_concurrency import other_issue
    from test_mi_issue_forge_engine import CFG

    from workflows.mi_issue_forge import labels, slots
    from workflows.mi_issue_forge.events import issue_topic
    from workflows.mi_issue_forge.tracker import LabelActor

    world = happy_world()
    world.suspend_probe = True
    busy(world, "a")
    world.kv["slots:linear"]["holders"]["a"]["boundary"] = slots.WORK
    engine = make_engine(
        world, dataclasses.replace(CFG, regular_slots=1, extra_slots=0)
    )
    original = slots.take
    known = []

    def capture(*args, **kwargs):
        known.append((kwargs["priority"], kwargs["known"]))
        return original(*args, **kwargs)

    def change(w, bell):
        w.tracker.other_issues["a"] = other_issue("a", labels=(labels.PRIORITY,))
        w.tracker.other_actors[("a", labels.PRIORITY)] = LabelActor(
            added=True, by_human=True, added_at="1970-01-01T00:00:20Z"
        )
        w.tracker.human_add(labels.PRIORITY)
        w.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
        w.ring(issue_topic(engine.issue_id))
        w.on_bell_wait = None

    async def wanted():
        await engine.read_issue()
        return ""

    monkeypatch.setattr(slots, "take", capture)
    world.on_bell_wait = change
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert any(priority == 30.0 and times["a"] == 20.0 for priority, times in known)
    assert "a" not in world.kv["slots:linear"].get("yielded", {})


def test_returning_waiter_comments_once_across_observations():
    from workflows.mi_issue_forge.events import issue_topic

    world = happy_world()
    world.suspend_probe = True
    busy(world, "a", "b", extra="c")
    engine = make_engine(world)
    wakes = []

    def wake(w, bell):
        if len(wakes) < 2:
            wakes.append(bell)
            w.ring(issue_topic(engine.issue_id))

    async def wanted():
        await engine.read_issue()
        return ""

    world.on_bell_wait = wake
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=True, still_wanted=wanted))
    assert len(wakes) == 2
    assert (
        sum("⏳ **Waiting for a free slot.**" in b for b in world.tracker.bodies()) == 1
    )


def test_subscription_help_rechecks_removed_waiter_priority(monkeypatch):
    from workflows.mi_issue_forge import labels, slots

    world = happy_world()
    world.suspend_probe = True
    world.tracker.human_add(labels.PRIORITY)
    world.tracker.added_at[labels.PRIORITY] = "1970-01-01T00:00:30Z"
    busy(world, "a", "b", extra="c")
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    subscribe = ctx.subscribe_bell
    take = slots.take
    failures = [3]
    priorities = []
    requests = []

    async def subscribe_topics(event, bell, topics):
        if failures[0] and any(t.get("task_id") == "task-a" for t in topics):
            failures[0] -= 1
            raise RuntimeError("subscription unavailable")
        return await subscribe(event, bell, topics)

    async def answer(label, error):
        requests.append((label, error))
        world.tracker.human_remove(labels.PRIORITY)

    def capture(*args, **kwargs):
        priorities.append(kwargs["priority"])
        return take(*args, **kwargs)

    async def wanted():
        await engine.read_issue()
        return ""

    ctx.subscribe_bell = subscribe_topics
    engine._on_failure = answer
    monkeypatch.setattr(slots, "take", capture)
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))
    assert requests == [("bell.subscribe", "RuntimeError: subscription unavailable")]
    assert priorities and all(priority is None for priority in priorities)


def test_slot_discovery_subscribes_before_each_deciding_read():
    from workflows.mi_issue_forge.events import issue_topic, slot_topic, task_topic

    world = happy_world()
    world.suspend_probe = True
    busy(world, "a", "b")
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    get = ctx.kv_get
    reads = []

    async def read(key):
        if key == "slots:linear":
            bell = next(reversed(world.bells.values()))
            reads.append((ctx.step_names[-1], set(bell["topics"])))
        return await get(key)

    async def wanted():
        await engine.read_issue()
        return ""

    ctx.kv_get = read
    with pytest.raises(WouldSuspend):
        asyncio.run(engine.acquire_slot(returning=False, still_wanted=wanted))

    def key(topic):
        return tuple(sorted(topic.items()))

    assert reads[0][0].startswith("slot.take.")
    assert {key(issue_topic(engine.issue_id)), key(slot_topic("linear"))} <= reads[0][1]
    assert any(
        name.startswith("slot.check.")
        and {
            key(task_topic("task-a")),
            key(task_topic("task-b")),
            key(issue_topic("a")),
            key(issue_topic("b")),
        }
        <= topics
        for name, topics in reads
    )
    assert world.wait_timeouts[-1][1] is None


def test_priority_handoff_rings_the_slot_topic():
    from test_mi_issue_forge_concurrency import (
        SLOTS,
        assert_handoff,
        free_on,
        handoff_context,
        holder,
        priority_entry,
        register_holders,
    )
    from test_mi_issue_forge_engine import DEFAULTS, run

    world = happy_world()
    ctx, writes = handoff_context(world)
    queued = [False]
    implement = DEFAULTS["implement"]

    def queue_priority(w, text, kwargs):
        if not queued[0]:
            queued[0] = True
            register_holders(w, "a", "c", "p")
            w.kv[SLOTS]["holders"].update(a=holder("a"), c=holder("c", "extra"))
            w.kv[SLOTS]["queue"].append(priority_entry("p"))
        return implement(w, text, kwargs)

    world.responses["implement"] = [queue_priority]
    free_on(world, "p")
    assert run(world, ctx=ctx)["status"] == "merged"
    assert_handoff(writes, world)
    assert not hasattr(FakeContext, "emit_event")
