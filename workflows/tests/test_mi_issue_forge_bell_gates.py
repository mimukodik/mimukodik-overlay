"""Bell contracts for human gates and stopped runs."""

from workflows.mi_issue_forge import events


def test_bell_correlation_and_topics():
    issue_id = "issue-uuid-1"
    assert events.BELL_EVENT_TYPE == "mi-issue-forge-bell"
    assert events.bell_correlation("linear", issue_id, "task0001abcd", 3, "plan-1") == (
        "mi-issue-forge:linear:issue-uuid-1:bell:task0001abcd:0003:plan-1"
    )
    assert events.issue_topic(issue_id) == {
        "kind": "linear_issue",
        "issue_id": issue_id,
    }
    assert events.slot_topic("linear") == {"kind": "slot", "tracker": "linear"}
    assert events.task_topic("task-id") == {"kind": "task_end", "task_id": "task-id"}
    assert events.ci_topic("Acme/API", "ABCDEF") == {
        "kind": "github_ci",
        "repository": "acme/api",
        "head_sha": "abcdef",
    }


def test_subscriptions_are_unique_replay_stable_and_batched():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World
    from test_mi_issue_forge_engine import make_engine

    async def exercise(ctx, world):
        engine = make_engine(world, ctx=ctx)
        calls = []

        async def subscribe(event_type, correlation, topics):
            calls.append((event_type, correlation, list(topics)))
            return {"subscribed": True, "fired": False}

        ctx.subscribe_bell = subscribe
        first = await engine._subscribe("plan-1", [events.issue_topic(engine.issue_id)])
        second = await engine._subscribe(
            "plan-1", [events.issue_topic(engine.issue_id)]
        )
        assert (
            await engine._add_topics(
                second, [events.task_topic(str(i)) for i in range(201)]
            )
            is False
        )
        return first, second, calls

    world = World()
    ctx = FakeContext(world)
    first, second, calls = asyncio.run(exercise(ctx, world))
    assert first != second
    assert [len(call[2]) for call in calls] == [1, 1, 100, 100, 1]
    assert ctx.step_names == [f"bell.subscribe.{i:04d}" for i in range(1, 6)]
    replay = FakeContext(world, memo=dict(ctx.memo))
    replay_first, replay_second, replay_calls = asyncio.run(exercise(replay, world))
    assert (replay_first, replay_second) == (first, second)
    assert replay_calls == []


def test_failed_subscription_requests_help_and_retries():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World, resolve_human
    from test_mi_issue_forge_engine import make_engine

    world = World()
    world.humans = {"human": [resolve_human()]}
    ctx = FakeContext(world)
    calls = []
    original_subscribe = ctx.subscribe_bell

    async def subscribe(event_type, correlation, topics):
        calls.append(correlation)
        if len(calls) <= 3:
            raise RuntimeError("subscription unavailable")
        return await original_subscribe(event_type, correlation, topics)

    ctx.subscribe_bell = subscribe
    engine = make_engine(world, ctx=ctx)
    result = asyncio.run(
        engine._add_topics("identity", [events.issue_topic(engine.issue_id)])
    )
    assert result is True
    assert len(calls) == 7  # Returning from help observes the slot on a bell.
    assert "bell.subscribe.0001" in ctx.step_names
    assert "bell.subscribe.0002" in ctx.step_names
    assert "bell.subscribe.0003" in ctx.step_names
    assert any(
        "Technical failure in step “bell.subscribe”" in body
        for body in world.tracker.bodies()
    )


def test_fake_bell_subscription_delivery_and_hooks():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World

    async def exercise():
        world = World(self_rings=True)
        ctx = FakeContext(world)
        issue = world.tracker.issue
        world.tracker.comment(issue, "written by forge")
        seen = []
        world.on_subscribe = lambda w, correlation, topics: seen.append(correlation)
        first = await ctx.subscribe_bell(
            events.BELL_EVENT_TYPE, "first:plan-1", [events.issue_topic(issue.id)]
        )
        assert first == {"subscribed": True, "fired": False}
        assert world.bells["first:plan-1"]["fired"]
        again = await ctx.subscribe_bell(
            events.BELL_EVENT_TYPE, "first:plan-1", [events.ci_topic("Acme/API", "ABC")]
        )
        assert again["fired"] is True
        assert seen == ["first:plan-1", "first:plan-1"]
        await ctx.subscribe_bell(
            events.BELL_EVENT_TYPE,
            "second:plan-1",
            [events.ci_topic("Acme/API", "ABC")],
        )
        world.ring({"kind": "github_ci", "repository": "ACME/API", "head_sha": "ABC"})
        assert await ctx.wait_for_event(
            "wait", events.BELL_EVENT_TYPE, "second:plan-1", timeout=None
        ) == {
            "topic": [
                {"kind": "github_ci", "repository": "acme/api", "head_sha": "abc"}
            ]
        }
        assert world.wait_timeouts == [("wait", None)]

    asyncio.run(exercise())


def test_fake_bell_wait_contract_and_suspension():
    import asyncio

    import pytest
    from _mi_issue_forge_fakes import FakeContext, FakeWaitError, World, WouldSuspend

    async def exercise():
        world = World(suspend_probe=True)
        ctx = FakeContext(world)
        topic = events.issue_topic(world.tracker.issue.id)
        await ctx.subscribe_bell(events.BELL_EVENT_TYPE, "first:plan-1", [topic])
        with pytest.raises(WouldSuspend, match="no human action is scripted"):
            await ctx.wait_for_event(
                "wait1", events.BELL_EVENT_TYPE, "first:plan-1", timeout=None
            )
        world.gate_timeouts = 1
        with pytest.raises(FakeWaitError, match="a wait without a timeout"):
            await ctx.wait_for_event(
                "wait2", events.BELL_EVENT_TYPE, "first:plan-1", timeout=None
            )
        with pytest.raises(RuntimeError, match="timed out"):
            await ctx.wait_for_event(
                "wait3", events.BELL_EVENT_TYPE, "first:plan-1", timeout=10
            )
        assert world.now == 1_000_010.0
        world.before_wait = lambda w, name, correlation: w.ring(topic)
        assert (
            await ctx.wait_for_event(
                "wait4", events.BELL_EVENT_TYPE, "first:plan-1", timeout=None
            )
        )["topic"] == [topic]

    asyncio.run(exercise())


def test_fake_tracker_writes_and_pending_delivery_at_wait():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World

    from workflows.mi_issue_forge import labels

    async def exercise():
        world = World(self_rings=True)
        ctx = FakeContext(world)
        issue = world.tracker.issue
        await ctx.subscribe_bell(
            events.BELL_EVENT_TYPE, "id:stop-1", [events.issue_topic(issue.id)]
        )
        world.tracker.add_label(issue, labels.STOP)
        world.tracker.remove_label(issue, labels.STOP)
        world.tracker.set_status(issue, "In Progress")
        assert len(world.pending_rings) == 3
        assert (await ctx.wait_for_event("wait", events.BELL_EVENT_TYPE, "id:stop-1"))[
            "topic"
        ] == [events.issue_topic(issue.id)]
        assert not world.pending_rings

    asyncio.run(exercise())


def test_fake_scripted_person_and_invalid_subscriptions():
    import asyncio

    import pytest
    from _mi_issue_forge_fakes import FakeContext, World

    async def exercise():
        world = World()
        ctx = FakeContext(world)
        topic = events.issue_topic(world.tracker.issue.id)
        with pytest.raises(AssertionError):
            await ctx.subscribe_bell("wrong", "id", [topic])
        with pytest.raises(AssertionError):
            await ctx.subscribe_bell(events.BELL_EVENT_TYPE, "id", [])
        await ctx.subscribe_bell(events.BELL_EVENT_TYPE, "id:plan-1", [topic])
        await ctx.subscribe_bell(events.BELL_EVENT_TYPE, "peer:plan-1", [topic])
        world.humans = {"plan": [lambda w: w.tracker.human_comment("hello")]}
        assert await ctx.wait_for_event(
            "wait", events.BELL_EVENT_TYPE, "id:plan-1"
        ) == {"label": "plan-1"}
        assert world.waits == ["plan-1"]
        assert world.bells["peer:plan-1"]["fired"]
        await ctx.subscribe_bell(events.BELL_EVENT_TYPE, "other:plan-1", [topic])
        with pytest.raises(AssertionError, match="no human action is scripted"):
            await ctx.wait_for_event("wait2", events.BELL_EVENT_TYPE, "other:plan-1")

    asyncio.run(exercise())


def test_wait_bell_passes_unlimited_timeout():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World
    from test_mi_issue_forge_engine import make_engine

    async def exercise():
        world = World()
        ctx = FakeContext(world)
        engine = make_engine(world, ctx=ctx)
        bell = await engine._subscribe("plan-1", [events.issue_topic(engine.issue_id)])
        world.ring(events.issue_topic(engine.issue_id))
        assert await engine._wait_bell("gate.plan-1", bell, None)
        assert world.wait_timeouts == [("0001:gate.plan-1:wait", None)]

    asyncio.run(exercise())


def test_gate_subscribes_before_read_and_observes_approval():
    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    world = happy_world()
    ctx = FakeContext(world)
    seen = []

    def approve_on_subscribe(w, correlation, topics):
        if correlation.endswith(":plan-1") and not seen:
            seen.append((correlation, topics))
            approve_plan(w)

    world.on_subscribe = approve_on_subscribe
    assert run(world, ctx=ctx)["status"] == "merged"
    assert seen[0][1] == [events.issue_topic(world.tracker.issue.id)]
    subscribe = ctx.step_names.index("bell.subscribe.0001")
    assert any("issue.read" in name for name in ctx.step_names[subscribe + 1 :])
    assert "plan-1" not in world.waits


def test_gate_irrelevant_wake_and_label_change():
    import pytest
    from _mi_issue_forge_fakes import WouldSuspend
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.self_rings = True
    world.tracker.on_write = lambda issue_id: world.pending_rings.append(
        events.issue_topic(issue_id)
    )
    world.suspend_probe = True
    world.humans["plan"] = []
    seen = []

    def change(w, name, correlation):
        if correlation.endswith(":plan-1") and not seen:
            seen.append(correlation)
            w.tracker.human_remove(labels.PLAN_READY)
            w.ring(events.issue_topic(w.tracker.issue.id))

    world.before_wait = change
    with pytest.raises(WouldSuspend, match="no human action is scripted"):
        run(world)
    assert (
        sum(
            "Still waiting for your decision" in body for body in world.tracker.bodies()
        )
        == 1
    )
    assert "plan-2" in world.waits


def test_hold_without_slot_or_during_slot_help_has_no_timeout():
    import asyncio

    from _mi_issue_forge_fakes import World
    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge.engine import GateHold

    async def exercise():
        engine = make_engine(World())
        engine._slot_help = True
        assert await engine._hold_at_gate(GateHold(seen="")) is None
        engine._slot_help = False
        engine._human_activity = lambda: asyncio.sleep(0, result="")
        engine.slot = False
        assert await engine._hold_at_gate(GateHold(seen="")) is None

    asyncio.run(exercise())


def test_missing_label_help_suppresses_comment_on_label_change():
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {
        labels.WORKING,
        labels.NEEDS_HUMAN,
    }

    def add_help(w):
        w.tracker.create_label(labels.NEEDS_HUMAN)
        w.tracker.human_add(labels.NEEDS_HUMAN)

    def finish(w):
        w.tracker.create_label(labels.WORKING)
        w.clock.now()
        w.tracker.human_remove(labels.NEEDS_HUMAN)

    world.humans["human"] = [add_help, finish]
    assert run(world)["status"] == "merged"
    assert not any(
        "Still waiting for your decision" in body for body in world.tracker.bodies()
    )


def test_gate_approval_between_read_and_wait_wakes_bell():
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    world = happy_world()
    world.humans["plan"] = []
    seen = []

    def approve(w, name, correlation):
        if correlation.endswith(":plan-1") and not seen:
            seen.append(correlation)
            approve_plan(w)
            w.ring(events.issue_topic(w.tracker.issue.id))

    world.before_wait = approve
    assert run(world)["status"] == "merged"
    assert len(seen) == 1
    assert world.waits.count("plan-1") == 1


def test_gate_self_rings_settle_without_comment_loop():
    import asyncio

    import pytest
    from _mi_issue_forge_fakes import FakeContext, World, WouldSuspend
    from test_mi_issue_forge_engine import make_engine

    world = World(self_rings=True, suspend_probe=True)
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)
    with pytest.raises(WouldSuspend, match="no human action is scripted"):
        asyncio.run(engine._gate("plan", lambda token: "gate " + token))
    assert len(world.bells) == 2
    assert next(iter(world.bells.values()))["fired"]
    assert len(world.tracker.bodies()) == 1


def test_irrelevant_comment_waits_again_on_fresh_bell():
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    world = happy_world()
    ids = []
    world.before_wait = lambda w, name, correlation: (
        ids.append(correlation) if correlation.endswith(":plan-1") else None
    )
    world.humans["plan"] = [
        lambda w: w.tracker.human_comment("A question."),
        approve_plan,
    ]
    assert run(world)["status"] == "merged"
    assert len(ids) == 2 and ids[0] != ids[1]
    assert world.waits[:2] == ["plan-1", "plan-1"]
    assert not any(
        "Still waiting for your decision" in body for body in world.tracker.bodies()
    )


def test_unverified_label_does_not_trigger_still_waiting():
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.humans["plan"] = [
        lambda w: w.tracker.bot_add(labels.PLAN_APPROVED),
        approve_plan,
    ]
    assert run(world)["status"] == "merged"
    assert world.waits[:2] == ["plan-1", "plan-2"]
    assert not any(
        "Still waiting for your decision" in body for body in world.tracker.bodies()
    )


def test_gate_timeout_is_hold_and_then_unlimited():
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    world = happy_world()
    world.gate_timeouts = 1
    world.humans["plan"] = [approve_plan]
    assert run(world)["status"] == "merged"
    waits = [
        timeout
        for name, timeout in world.wait_timeouts
        if ":gate." in name and ":plan-" in name
    ]
    assert waits == [600, None]


def test_gate_hold_counts_from_reaction_time():
    from _mi_issue_forge_fakes import TrackerComment
    from test_mi_issue_forge_concurrency import _gate_opens_at, stamp
    from test_mi_issue_forge_engine import approve_plan, happy_world, run

    world = happy_world()
    world.now = _gate_opens_at(9, 40)
    world.gate_timeouts = 2

    def reaction(w):
        if w.gate_timeouts == 1:
            w.tracker.comments.append(
                TrackerComment(
                    id="reaction",
                    body="Looking.",
                    author="Ada",
                    from_workflow=False,
                    created_at=stamp(w.now - 300),
                )
            )

    world.on_gate_timeout = reaction
    world.humans["plan"] = [approve_plan]
    assert run(world)["status"] == "merged"
    waits = [
        timeout
        for name, timeout in world.wait_timeouts
        if ":gate." in name and ":plan-" in name
    ]
    assert waits == [600, 300, None]


def test_stop_wait_observes_changes_on_fresh_bells():
    import asyncio

    from _mi_issue_forge_fakes import FakeContext, World
    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import labels

    world = World()
    world.tracker.human_add(labels.STOP)
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)
    waits = []

    def change(w, name, correlation):
        if correlation.endswith(":stop-1"):
            waits.append(correlation)
            if len(waits) == 1:
                w.tracker.human_status("In Progress")
            else:
                w.tracker.human_remove(labels.STOP)
            w.ring(events.issue_topic(w.tracker.issue.id))

    world.before_wait = change
    asyncio.run(engine._stop_wait(labels.STOP, world.tracker.issue))
    assert len(waits) == 2 and waits[0] != waits[1]
    assert all(timeout is None for _, timeout in world.wait_timeouts)
    assert not any(":stop.wait" in name for name, _ in world.sleeps)
    for index, name in enumerate(ctx.step_names):
        if name.startswith("bell.subscribe."):
            assert "issue.read" in ctx.step_names[index + 1]
    assert len(world.tracker.bodies()) == 1
    assert world.tracker.statuses == []


def test_removed_gate_recheck_setting_has_no_effect():
    from test_mi_issue_forge_units import STATUS_ENV

    from workflows.mi_issue_forge.config import load_config

    baseline = load_config(STATUS_ENV)
    configured = load_config({**STATUS_ENV, "MI_ISSUE_FORGE_GATE_RECHECK_SECONDS": "1"})
    assert not hasattr(baseline, "gate_recheck_seconds")
    assert configured == baseline
