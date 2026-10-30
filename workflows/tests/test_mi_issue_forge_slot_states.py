"""Slot ownership follows platform run state."""

import asyncio
import copy
import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    FakeContext,
    approve_plan,
    resolve_human,
)
from test_mi_issue_forge_concurrency import SLOTS, busy, free_on, mine, other_issue
from test_mi_issue_forge_engine import CFG, happy_world, make_engine, run
from test_mi_issue_forge_resume import ResumeContext, resume, stopped_run, stopper

from workflows.mi_issue_forge import labels, slots
from workflows.mi_issue_forge.engine import HELPED, REDISCOVER, ForgeEngine, StopRun
from workflows.mi_issue_forge.events import issue_topic, slot_topic, task_topic


async def observed_take(engine, *, returning):
    engine._slot_deps = {"tasks": set(), "issues": set()}
    engine._priority_asked = False
    for _ in range(3):
        engine._holder_priority = {}
        engine._checked = None
        subscribed = {name: set(values) for name, values in engine._slot_deps.items()}
        topics = [issue_topic(engine.issue_id), slot_topic(engine.tracker.name)]
        topics += [task_topic(task) for task in sorted(subscribed["tasks"])]
        topics += [issue_topic(issue) for issue in sorted(subscribed["issues"])]
        bell = await engine._subscribe("slot", topics)
        await engine.read_issue()
        engine._priority_read = False
        await engine._priority(return_after_help=True)
        if engine._priority_asked:
            engine._priority_asked = False
            continue
        result = await engine._take_slot(returning=returning)
        if result == HELPED:
            continue
        for name in subscribed:
            engine._slot_deps[name].update(engine._take_deps[name])
        for _ in range(4):
            await engine._check_holders()
            if engine._checked is None or engine._holder_asked:
                engine._holder_asked = False
                break
            for name in subscribed:
                engine._slot_deps[name].update(engine._checked[name])
            missing = {
                name: engine._slot_deps[name] - subscribed[name] for name in subscribed
            }
            if not any(missing.values()):
                engine.tracker.issue_reads.clear()
                result = await engine._take_slot(returning=returning)
                if result == HELPED:
                    break
                if result != REDISCOVER:
                    return result
                for name in subscribed:
                    engine._slot_deps[name].update(engine._take_deps[name])
                missing = {
                    name: engine._slot_deps[name] - subscribed[name]
                    for name in subscribed
                }
            topics = [task_topic(task) for task in sorted(missing["tasks"])]
            topics += [issue_topic(issue) for issue in sorted(missing["issues"])]
            if topics and await engine._add_topics(bell, topics):
                break
            for name, values in subscribed.items():
                values.update(missing[name])
        else:
            pytest.fail("too many checks")
    pytest.fail("too many observations")


class StatusContext(FakeContext):
    def __init__(self, world, states):
        super().__init__(world)
        self.states = states
        self.asked = []

    async def run_status(self, task_id):
        self.asked.append(task_id)
        value = self.states[task_id]
        if isinstance(value, Exception):
            raise value
        return {"active": value in ("pending", "running", "sleeping"), "state": value}


@pytest.mark.parametrize("state", ["completed", "failed", "cancelled", "not_found"])
def test_dead_holder_is_freed_at_the_next_look(state):
    world = happy_world()
    busy(world, "a", "b")
    ctx = StatusContext(world, {"task-a": state, "task-b": "running"})
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=False)) == "regular"
    assert "a" not in world.kv[SLOTS]["holders"]
    assert set(ctx.asked) == {"task-a", "task-b"}
    assert any(log["fields"].get("state") == state for log in ctx.logs)


def test_active_holders_and_queue_places_survive_elapsed_time():
    world = happy_world()
    busy(world, "a", "b")
    world.kv[SLOTS]["queue"] = [{"issue": "q", "owner": "task-q", "since": 0}]
    world.now = 10**15
    ctx = StatusContext(world, dict.fromkeys(["task-a", "task-b", "task-q"], "running"))
    world.tracker.other_issues.update(a=other_issue("a"), b=other_issue("b"))
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}
    assert world.kv[SLOTS]["queue"][0]["issue"] == "q"
    assert set(ctx.asked) == {"task-a", "task-b", "task-q"}


def test_dead_queue_place_is_dropped():
    world = happy_world()
    world.kv[SLOTS] = {
        "holders": {},
        "queue": [{"issue": "q", "owner": "task-q", "since": 0}],
    }
    ctx = StatusContext(world, {"task-q": "cancelled"})
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=False)) == "regular"
    assert world.kv[SLOTS]["queue"] == []
    assert ctx.asked == ["task-q"]


def test_status_error_keeps_the_record():
    world = happy_world()
    busy(world, "a", "b")
    before = copy.deepcopy(world.kv[SLOTS])
    ctx = StatusContext(world, {"task-a": RuntimeError("status unavailable")})
    engine = make_engine(world, ctx=ctx)
    assert (
        asyncio.run(
            engine._slot_change(
                "take", lambda record, now: (slots.EMPTY, None), best_effort=True
            )
        )
        is None
    )
    assert world.kv[SLOTS] == before
    assert any(log["event"] == "mi_issue_forge_slot_step_failed" for log in ctx.logs)


def test_mode_switch_keeps_yielded_precedence():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    world.kv[SLOTS]["yielded"] = {"q": {"owner": "old"}}
    world.kv[SLOTS]["queue"] = [
        {
            "issue": "q",
            "owner": "old",
            "born": 1,
            "since": 1,
            "yielded": True,
        },
    ]
    record, kind = slots.adopt(world.kv[SLOTS], "q", "new", 2, born=2)
    assert kind == ""
    assert record["yielded"]["q"]["owner"] == "new"
    record, kind = slots.take(
        record,
        issue_id="q",
        key="Q",
        owner="new",
        returning=True,
        now=3,
        born=2,
        regular=2,
        extra=1,
    )
    assert kind == ""
    assert record["queue"][0]["yielded"] is True


@pytest.mark.parametrize("operation", ["renew", "boundary", "adopt"])
def test_each_slot_operation_checks_other_runs(operation):
    world = happy_world()
    busy(world, "a", "b")
    ctx = StatusContext(world, {"task-a": "cancelled", "task-b": "sleeping"})
    engine = make_engine(world, ctx=ctx)
    record = world.kv[SLOTS]
    record["holders"][engine.issue_id] = {
        "owner": ctx.task_id,
        "kind": "extra",
    }
    record["queue"] = [{"issue": "q", "owner": "task-q"}]
    ctx.states["task-q"] = "failed"
    if operation == "adopt":
        record["holders"][engine.issue_id]["owner"] = "predecessor"

        def change(record, now):
            return slots.adopt(record, engine.issue_id, ctx.task_id, now, born=1)

        asyncio.run(engine._slot_change("adopt", change))
    else:
        engine.slot = "extra"
        asyncio.run(engine._renew_slot() if operation == "renew" else engine._mark())
    assert "a" not in world.kv[SLOTS]["holders"]
    assert "b" in world.kv[SLOTS]["holders"]
    assert world.kv[SLOTS]["queue"] == []
    assert ctx.task_id not in ctx.asked


def test_adoption_keeps_precedence_when_the_predecessor_has_ended():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    world.kv[SLOTS]["yielded"] = {"q": {"owner": "old"}}
    world.kv[SLOTS]["queue"] = [
        {
            "issue": "q",
            "owner": "old",
            "since": 1,
            "born": 1,
            "yielded": True,
        },
        {"issue": "r", "owner": "task-r", "since": 2, "yielded": True},
    ]
    ctx = StatusContext(
        world, dict.fromkeys(["task-a", "task-b", "task-c", "task-r"], "running")
    )
    engine = make_engine(world, ctx=ctx)
    engine.issue_id = "q"

    def change(record, now):
        return slots.adopt(record, "q", ctx.task_id, now, born=3)

    asyncio.run(engine._slot_change("adopt", change))
    record = world.kv[SLOTS]
    assert record["yielded"]["q"]["owner"] == ctx.task_id
    assert record["queue"][0]["owner"] == ctx.task_id
    assert record["queue"][0]["since"] == 1
    assert "old" not in ctx.asked


def test_an_older_adoption_cannot_take_a_newer_yielded_mark():
    record = {"yielded": {"q": {"owner": "new", "born": 3}}}
    adopted, kind = slots.adopt(record, "q", "old", 4, born=2)
    assert kind == slots.TAKEN
    assert adopted["yielded"]["q"]["owner"] == "new"


def test_precedence_survives_pruning_before_adoption():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    record = world.kv[SLOTS]
    record["yielded"] = {"q": {"owner": "old"}}
    record["queue"] = [
        {"issue": "q", "owner": "old", "born": 1, "since": 1, "yielded": True},
        {"issue": "r", "owner": "task-r", "since": 2, "yielded": True},
    ]
    record = slots.prune(record, {"old": "cancelled"})
    assert [e["issue"] for e in record["queue"]] == ["r"]
    record, _ = slots.adopt(record, "q", "new", 3, born=3)
    record, kind = slots.take(
        record,
        issue_id="q",
        key="Q",
        owner="new",
        returning=True,
        now=4,
        born=3,
        regular=2,
        extra=1,
    )
    assert kind == ""
    assert [e["issue"] for e in record["queue"]] == ["q", "r"]


def test_an_older_take_cannot_remove_a_newer_yielded_mark():
    record = {"yielded": {"q": {"owner": "new", "born": 3}}}
    changed, kind = slots.take(
        record,
        issue_id="q",
        key="Q",
        owner="old",
        returning=True,
        now=4,
        born=2,
        regular=2,
        extra=1,
    )
    assert kind == slots.TAKEN
    assert changed == slots.normalized(record)


def test_a_replay_after_a_slot_wait_matches_the_checkpoints():
    world = happy_world()
    busy(world, "a", "b")
    free_on(world, "a")
    ctx = FakeContext(world)
    first = run(world, CFG, ctx)
    replay = FakeContext(world, memo=dict(ctx.memo))
    assert run(world, CFG, replay) == first
    outer = lambda names: [n for n in names if not n.endswith(":wait")]
    assert replay.step_names == outer(ctx.step_names)


def test_a_failed_check_of_finished_holders_logs_nothing_as_a_slot_failure():
    world = happy_world()
    busy(world, "a", "b")
    ctx = StatusContext(world, {"task-a": RuntimeError("status unavailable")})
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(engine._check_holders()) is None
    assert not any(
        log["event"] == "mi_issue_forge_slot_step_failed" for log in ctx.logs
    )
    assert ctx.asked == []


def test_a_transferred_entry_is_not_logged_as_dropped():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    engine_ctx = StatusContext(
        world, dict.fromkeys(["task-a", "task-b", "task-c"], "running")
    )
    engine = make_engine(world, ctx=engine_ctx)
    world.kv[SLOTS]["holders"][engine.issue_id] = {
        "kind": "extra",
        "owner": "predecessor",
    }

    def change(record, now):
        return slots.adopt(record, engine.issue_id, engine_ctx.task_id, now, born=1)

    asyncio.run(engine._slot_change("adopt", change))
    holder = world.kv[SLOTS]["holders"][engine.issue_id]
    assert holder["owner"] == engine_ctx.task_id
    assert not any(
        log["event"] == "mi_issue_forge_slot_inactive" for log in engine_ctx.logs
    )


@pytest.mark.parametrize("operation", ["release", "leave"])
def test_giving_a_slot_back_does_not_ask_about_other_runs(operation):
    world = happy_world()
    busy(world, "a", "b")
    ctx = StatusContext(world, {"task-a": RuntimeError("status unavailable")})
    engine = make_engine(world, ctx=ctx)
    asyncio.run(
        engine._slot_change(
            operation, lambda record, now: (record, None), best_effort=True
        )
    )
    assert ctx.asked == []
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}


def test_a_failed_run_status_in_a_take_asks_a_person_and_frees_nothing():
    world = happy_world()
    busy(world, "a", "b")
    free_on(world, "a")
    world.run_states = {"task-a": RuntimeError("status unavailable")}
    asked = []

    def help_arrives(w):
        asked.append((w.tracker.bodies()[-1], set(w.kv[SLOTS]["holders"])))
        w.run_states = {}
        resolve_human()(w)

    world.humans["human"] = [help_arrives]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “slot.take”" in asked[0][0]
    assert "status unavailable" in asked[0][0]
    assert asked[0][1] == {"a", "b"}
    assert mine(world) == ""


def test_an_old_record_with_lease_fields_is_read_by_run_state_only():
    world = happy_world()
    world.tracker.other_issues.update(a=other_issue("a"), b=other_issue("b"))
    world.now = 10**15
    world.kv[SLOTS] = {
        "holders": {
            issue: {
                "kind": "regular",
                "key": issue.upper(),
                "owner": f"task-{issue}",
                "since": 0,
                "until": 0,
            }
            for issue in ("a", "b")
        },
        "queue": [{"issue": "q", "owner": "task-q", "since": 0, "until": 0}],
    }
    ctx = StatusContext(world, dict.fromkeys(["task-a", "task-b", "task-q"], "running"))
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}
    assert world.kv[SLOTS]["queue"][0]["issue"] == "q"


@pytest.mark.parametrize("state", ["completed", "failed", "cancelled", "not_found"])
def test_a_later_run_takes_over_the_slot_of_an_ended_run_of_its_issue(state):
    world = happy_world()
    busy(world, "a", "c")
    record = world.kv[SLOTS]
    record["holders"]["c"]["kind"] = "extra"
    me = world.tracker.issue.id
    record["holders"][me] = {
        "kind": "regular",
        "key": "ME",
        "owner": "task-0000-old",
        "born": 0,
        "since": 0,
    }
    record["queue"] = [
        {"issue": "r", "owner": "task-r", "since": 5, "returning": True, "born": 0}
    ]
    ctx = StatusContext(
        world, {"task-a": "running", "task-c": "running", "task-r": "running"}
    )
    ctx.states["task-0000-old"] = state
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=True)) == "regular"
    record = world.kv[SLOTS]
    assert record["holders"][me]["owner"] == ctx.task_id
    assert [e["issue"] for e in record["queue"]] == ["r"]


def test_a_later_run_takes_over_the_queue_place_of_an_ended_run_of_its_issue():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    me = world.tracker.issue.id
    world.kv[SLOTS]["queue"] = [
        {
            "issue": me,
            "owner": "task-0000-old",
            "since": 1,
            "born": 0,
            "returning": True,
        },
        {"issue": "r", "owner": "task-r", "since": 5, "returning": True, "born": 0},
    ]
    ctx = StatusContext(
        world,
        {
            "task-a": "running",
            "task-b": "running",
            "task-c": "running",
            "task-r": "running",
            "task-0000-old": "cancelled",
        },
    )
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=True)) == ""
    queue = world.kv[SLOTS]["queue"]
    assert [e["issue"] for e in queue] == [me, "r"]
    assert queue[0]["owner"] == ctx.task_id
    assert queue[0]["since"] == 1
    assert "task-0000-old" not in ctx.asked


# A run that took the slot after the stopped one and before the resumed run
# looked: later than the stopped run, earlier than the clock of the look.
NEWER = 1


def stopped_world(*listed, statuses=None):
    """Holders a and b, and a queue place q, owned by runs that a mode switch
    stopped; the run under test lists `listed` as continuations. The tracker
    knows the three issues, open unless `statuses` names a status kind."""
    world = happy_world()
    busy(world, "a", "b")
    world.kv[SLOTS]["queue"] = [{"issue": "q", "owner": "task-q", "since": 0}]
    kinds = statuses or {}
    world.tracker.other_issues.update(
        a=other_issue(
            "a",
            status_kind=kinds.get("a", "started"),
            status_name={
                "triage": "Triage",
                "started": "In Progress",
                "completed": "Done",
                "canceled": "Canceled",
                "backlog": "Backlog",
                "unstarted": "Todo",
            }[kinds.get("a", "started")],
        ),
        b=other_issue(
            "b",
            status_kind=kinds.get("b", "started"),
            status_name={
                "triage": "Triage",
                "started": "In Progress",
                "completed": "Done",
                "canceled": "Canceled",
                "backlog": "Backlog",
                "unstarted": "Todo",
            }[kinds.get("b", "started")],
        ),
        q=other_issue(
            "q",
            status_kind=kinds.get("q", "started"),
            status_name={
                "triage": "Triage",
                "started": "In Progress",
                "completed": "Done",
                "canceled": "Canceled",
                "backlog": "Backlog",
                "unstarted": "Todo",
            }[kinds.get("q", "started")],
        ),
    )
    states = dict.fromkeys(["task-a", "task-b", "task-q"], "cancelled")
    ctx = StatusContext(world, states)
    engine = make_engine(world, ctx=ctx)
    engine.resume_stopped = tuple(listed)
    return world, ctx, engine


def test_a_stopped_run_with_a_continuation_keeps_its_holder_and_queue_place():
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", "b"}
    assert [e["issue"] for e in record["queue"]] == ["q", world.tracker.issue.id]
    assert ctx.asked == []
    assert not any(log["event"] == "mi_issue_forge_slot_inactive" for log in ctx.logs)


def test_an_unlisted_dead_entry_is_dropped_next_to_a_listed_one():
    world, ctx, engine = stopped_world("task-a")
    assert asyncio.run(observed_take(engine, returning=False)) == "regular"
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", world.tracker.issue.id}
    assert record["queue"] == []
    assert ctx.asked == ["task-b", "task-q"]


@pytest.mark.parametrize("operation", ["take", "renew", "boundary", "adopt"])
def test_every_slot_look_leaves_a_listed_entry_alone(operation):
    world, ctx, engine = stopped_world("task-a", "task-q")
    engine.slot = "regular"
    world.kv[SLOTS]["holders"][engine.issue_id] = {
        "kind": "extra",
        "owner": ctx.task_id,
        "born": 0,
    }
    if operation == "adopt":
        world.kv[SLOTS]["holders"][engine.issue_id]["owner"] = "predecessor"

        def change(record, now):
            return slots.adopt(record, engine.issue_id, ctx.task_id, now, born=1)

        asyncio.run(engine._slot_change("adopt", change))
    elif operation == "take":
        asyncio.run(observed_take(engine, returning=True))
    elif operation == "renew":
        asyncio.run(engine._renew_slot())
    else:
        asyncio.run(engine._mark())
    record = world.kv[SLOTS]
    assert "a" in record["holders"]
    assert "b" not in record["holders"]
    assert [e["issue"] for e in record["queue"]] == ["q"]
    assert ctx.asked == ["task-b"]


@pytest.mark.parametrize("status", ["completed", "canceled"])
def test_a_listed_unmarked_dead_entry_of_a_closed_issue_is_dropped(status):
    world, ctx, engine = stopped_world("task-a", statuses={"a": status})
    reads = []
    get_issue = world.tracker.get_issue

    def record_read(issue):
        reads.append(issue)
        return get_issue(issue)

    world.tracker.get_issue = record_read
    assert asyncio.run(observed_take(engine, returning=False)) == "regular"
    record = world.kv[SLOTS]
    assert "a" not in record["holders"]
    assert "task-a" in ctx.asked
    assert any(
        log["event"] == "mi_issue_forge_slot_inactive"
        and log["fields"].get("issue") == "a"
        for log in ctx.logs
    )
    assert "a" in reads


def test_a_listed_unmarked_entry_of_an_open_issue_stays_protected():
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", "b"}
    assert record["queue"][0]["issue"] == "q"
    assert ctx.asked == []
    assert set(world.tracker.issue_reads) == {"a", "b", "q"}


def test_a_listed_unmarked_entry_whose_issue_cannot_be_read_stays(monkeypatch):
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    original = world.tracker.get_issue
    calls = []
    failures = [3]
    helped = []
    outcomes = []
    take = engine._take_slot

    def unreadable(issue_id):
        if issue_id == "q":
            calls.append(issue_id)
            if failures[0]:
                failures[0] -= 1
                raise RuntimeError("tracker unavailable")
        return original(issue_id)

    async def answer(label, error):
        helped.append((label, error))

    async def record_take(*, returning):
        result = await take(returning=returning)
        outcomes.append(result)
        return result

    monkeypatch.setattr(world.tracker, "get_issue", unreadable)
    monkeypatch.setattr(engine, "_on_failure", answer)
    monkeypatch.setattr(engine, "_take_slot", record_take)
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", "b"}
    assert record["queue"][0]["issue"] == "q"
    assert ctx.asked == []
    assert helped == [
        (
            "slot.take",
            "RuntimeError: q: reading the issue failed: RuntimeError: tracker unavailable",
        )
    ]
    assert len(calls) >= 4
    assert outcomes[0] == HELPED


@pytest.mark.parametrize("marker", ["next-a", "task-a"])
def test_a_listed_entry_with_a_marker_never_reads_the_tracker(marker):
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    world.kv[SLOTS]["continuing"] = {"a": marker}
    ctx.states["next-a"] = "running"
    asyncio.run(engine._slot_change("take", lambda record, now: (record, None)))
    assert "a" in world.kv[SLOTS]["holders"]
    assert "a" not in world.tracker.issue_reads
    assert set(world.tracker.issue_reads) == {"b", "q"}


def test_without_a_resume_list_the_tracker_is_not_read():
    world = happy_world()
    busy(world, "a", "b")
    world.tracker.other_issues.update(a=other_issue("a"), b=other_issue("b"))
    ctx = StatusContext(world, {"task-a": "cancelled", "task-b": "running"})
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(engine, returning=False)) == "regular"
    assert "a" not in world.kv[SLOTS]["holders"]
    assert world.tracker.issue_reads == []


def test_the_continuation_of_a_listed_issue_takes_its_slot_over():
    world = happy_world()
    me = world.tracker.issue.id
    busy(world, "a", "c")
    record = world.kv[SLOTS]
    record["holders"][me] = {
        "kind": "regular",
        "key": "ME",
        "owner": "task-0000-old",
        "born": 0,
        "since": 0,
    }
    other_ctx = StatusContext(
        world, {"task-a": "running", "task-c": "running", "task-0000-old": "cancelled"}
    )
    other = make_engine(world, ctx=other_ctx)
    other.issue_id = "x"
    world.tracker.other_issues["x"] = other_issue(
        "x", status_kind="triage", status_name="Triage"
    )
    other.resume_stopped = ("task-0000-old",)
    assert asyncio.run(observed_take(other, returning=False)) == ""
    assert world.kv[SLOTS]["holders"][me]["owner"] == "task-0000-old"
    assert "task-0000-old" not in other_ctx.asked
    ctx = StatusContext(world, {"task-a": "running", "task-c": "running"})
    own = make_engine(world, ctx=ctx)
    assert asyncio.run(observed_take(own, returning=True)) == "regular"
    assert world.kv[SLOTS]["holders"][me]["owner"] == ctx.task_id


def test_a_resumed_run_of_a_closed_issue_leaves_no_entry_of_its_issue():
    world = happy_world()
    me = world.tracker.issue.id
    world.kv[SLOTS] = {
        "holders": {me: {"kind": "regular", "owner": "task-0001-abcd", "born": 0}},
        "queue": [
            {"issue": "q", "owner": "task-q", "since": 0},
            {"issue": me, "owner": "task-0001-abcd", "since": 0},
        ],
        "yielded": {me: {"owner": "task-0001-abcd"}},
    }
    world.tracker.set_status(world.tracker.issue, "Done")
    assert resume(world, stopped_runs=["task-q"])["reason"] == "finished"
    record = world.kv[SLOTS]
    assert me not in record["holders"]
    assert me not in record["yielded"]
    assert [e["issue"] for e in record["queue"]] == ["q"]


def test_a_resumed_run_of_a_closed_issue_does_not_touch_a_newer_runs_entry():
    world = happy_world()
    me = world.tracker.issue.id
    newer = {
        "kind": "regular",
        "owner": "task-9999-new",
        "born": NEWER,
        "priority": None,
    }
    world.kv[SLOTS] = {"holders": {me: dict(newer)}, "queue": []}
    world.tracker.set_status(world.tracker.issue, "Done")
    assert resume(world)["reason"] == "finished"
    assert world.kv[SLOTS]["holders"][me] == newer


def back_in_triage(world):
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue,
        status_kind="triage",
        status_name="Triage",
        triage_entered_at="2026-01-02T00:00:00.000Z",
    )


def test_a_resumed_run_that_a_skip_label_ends_leaves_no_entry_of_its_issue():
    world = happy_world()
    me = world.tracker.issue.id
    world.kv[SLOTS] = {
        "holders": {me: {"kind": "regular", "owner": "task-0001-abcd", "born": 0}},
        "queue": [],
    }
    back_in_triage(world)
    world.tracker.human_add(labels.SKIP)
    assert resume(world)["reason"] == "pixi_skip"
    assert me not in world.kv[SLOTS]["holders"]


def test_a_resumed_run_that_a_skip_label_ends_does_not_touch_a_newer_runs_entry():
    world = happy_world()
    me = world.tracker.issue.id
    newer = {
        "kind": "regular",
        "owner": "task-9999-new",
        "born": NEWER,
        "priority": None,
    }
    world.kv[SLOTS] = {"holders": {me: dict(newer)}, "queue": []}
    back_in_triage(world)
    world.tracker.human_add(labels.SKIP)
    assert resume(world)["reason"] == "pixi_skip"
    assert world.kv[SLOTS]["holders"][me] == newer


def test_releasing_earlier_runs_removes_only_the_named_predecessors_entries():
    me = "m"
    other = {"issue": "q", "owner": "task-q", "born": 0}
    record = {
        "holders": {me: {"kind": "regular", "owner": "old", "born": 0}},
        "queue": [{"issue": me, "owner": "old", "born": 0}, other],
        "yielded": {me: {"owner": "old"}},
    }
    cleared = slots.release_earlier(record, me, ("old",))
    assert cleared["holders"] == {}
    assert cleared["queue"] == [other]
    assert cleared["yielded"] == {}
    for owner, born in (("now", 5), ("later", 9)):
        kept = {
            "holders": {me: {"kind": "regular", "owner": owner, "born": born}},
            "queue": [{"issue": me, "owner": owner, "born": born}],
            "yielded": {me: {"owner": owner, "born": born}},
        }
        assert slots.release_earlier(kept, me, ("old",)) == slots.normalized(kept)


def test_a_resumed_run_that_ends_before_it_took_over_leaves_no_earlier_entry(
    monkeypatch,
):
    world = happy_world()
    me = world.tracker.issue.id
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    world.kv[SLOTS] = {
        "holders": {me: {"kind": "regular", "owner": "task-0001-abcd", "born": 0}},
        "queue": [
            {"issue": "q", "owner": "task-q", "since": 0},
            {"issue": me, "owner": "task-0001-abcd", "since": 0},
        ],
        "yielded": {me: {"owner": "task-0001-abcd"}},
    }

    async def closed(self):
        raise StopRun("finished")

    monkeypatch.setattr(ForgeEngine, "_run_born", closed)
    assert resume(world, stopped_runs=["task-q"])["reason"] == "finished"
    record = world.kv[SLOTS]
    assert me not in record["holders"]
    assert me not in record["yielded"]
    assert [e["issue"] for e in record["queue"]] == ["q"]


@pytest.mark.parametrize("state", ["completed", "failed", "cancelled", "not_found"])
@pytest.mark.parametrize("operation", ["take", "renew", "boundary", "adopt"])
def test_continuation_marker_ended_run_unprotects_listed_entries(state, operation):
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    world.kv[SLOTS]["continuing"] = {"a": "next-a", "q": "next-q"}
    ctx.states.update({"next-a": state, "next-q": state})
    asyncio.run(engine._slot_change(operation, lambda record, now: (record, None)))
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"b"}
    assert record["queue"] == []
    assert record["continuing"] == {}
    assert set(ctx.asked) == {"next-a", "next-q", "task-a", "task-q"}


@pytest.mark.parametrize("state", [None, "pending", "running", "sleeping"])
def test_continuation_marker_missing_or_active_keeps_listed_entries(state):
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    if state:
        world.kv[SLOTS]["continuing"] = {"a": "next-a", "q": "next-q"}
        ctx.states.update({"next-a": state, "next-q": state})
    asyncio.run(engine._slot_change("take", lambda record, now: (record, None)))
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", "b"}
    assert [entry["issue"] for entry in record["queue"]] == ["q"]
    assert record.get("continuing", {}) == (
        {"a": "next-a", "q": "next-q"} if state else {}
    )
    assert set(ctx.asked) == ({"next-a", "next-q"} if state else set())


def test_continuation_marker_pruned_without_entries_and_active_owner_stays():
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    world.kv[SLOTS]["continuing"] = {"a": "next-a", "absent": "next-absent"}
    ctx.states.update(
        {"task-a": "running", "next-a": "failed", "next-absent": "cancelled"}
    )
    world.slot_conflicts = 1
    asyncio.run(engine._slot_change("take", lambda record, now: (record, None)))
    assert world.kv[SLOTS]["continuing"] == {}
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}
    assert ctx.asked.count("task-a") == 2


@pytest.mark.parametrize("marker", ["task-a", "task-b"])
def test_a_stale_marker_naming_a_listed_run_keeps_the_listed_entry(marker):
    # A marker left by the switch before names a run the switch itself
    # stopped: the issue's continuation is a run that has not written its
    # marker yet, so the listed owner stays protected and the stale marker
    # goes.
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    world.kv[SLOTS]["continuing"] = {"a": marker}
    asyncio.run(engine._slot_change("take", lambda record, now: (record, None)))
    record = world.kv[SLOTS]
    assert set(record["holders"]) == {"a", "b"}
    assert [entry["issue"] for entry in record["queue"]] == ["q"]
    assert record["continuing"] == {}
    assert ctx.asked == [marker]


@pytest.mark.parametrize("ending", ["finished", "stop", "normal", "triage_skip"])
def test_continuation_marker_is_first_top_level_step_and_cleared_on_end(
    monkeypatch, ending
):
    world = happy_world()
    if ending in ("stop", "normal"):
        world.responses["implement"] = [stopper, DEFAULTS["implement"]]
        stopped_run(world)
    elif ending == "finished":
        world.tracker.set_status(world.tracker.issue, "Done")
    else:
        back_in_triage(world)
        world.tracker.human_add(labels.SKIP)

    class TopLevelContext(ResumeContext):
        inside = False

        async def step(self, name, fn):
            assert not self.inside, "nested durable step"
            self.inside = True
            try:
                return await super().step(name, fn)
            finally:
                self.inside = False

        async def kv_get(self, key):
            if key == f"linear:{world.tracker.issue.id}":
                assert (
                    world.kv[SLOTS]["continuing"][world.tracker.issue.id]
                    == self.task_id
                )
            return await super().kv_get(key)

    ctx = TopLevelContext(world)
    original_resume = ForgeEngine.resume

    async def checked_resume(self):
        assert world.kv[SLOTS]["continuing"][self.issue_id] == ctx.task_id
        return await original_resume(self)

    async def superseded_before_adoption(self):
        # A stop that is not the closed issue: a newer run took the issue.
        raise StopRun("superseded")

    monkeypatch.setattr(ForgeEngine, "resume", checked_resume)
    if ending == "stop":
        monkeypatch.setattr(ForgeEngine, "_run_born", superseded_before_adoption)
    result = resume(world, ctx=ctx)
    assert (
        result["status"]
        == {
            "finished": "skipped",
            "stop": "stopped",
            "normal": "merged",
            "triage_skip": "skipped",
        }[ending]
    )
    assert ctx.step_names[0] == "slot.continuing.set.0001"
    assert world.kv[SLOTS]["continuing"] == {}


def test_a_mode_resume_that_ends_on_a_closed_issue_before_adoption_clears_the_marker():
    # The marker is written, then the saved state does not load and the run
    # asks a person for help: the issue is closed while the help request
    # waits, so the run ends before it adopts the stopped run's entries. The
    # marker goes with it.
    world = happy_world()
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    world.kv_failures = 3

    def close_issue(w):
        w.tracker.issue = dataclasses.replace(
            w.tracker.issue, status_kind="completed", status_name="Done"
        )

    world.humans["human"] = [resolve_human(close_issue)]

    class MarkerContext(ResumeContext):
        async def kv_get(self, key):
            if key == f"linear:{world.tracker.issue.id}":
                # The state is read after the marker step, so the marker is
                # already in the record.
                assert (
                    world.kv[SLOTS]["continuing"][world.tracker.issue.id]
                    == self.task_id
                )
            return await super().kv_get(key)

    ctx = MarkerContext(world)
    result = resume(world, ctx=ctx)
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert labels.WORKING not in world.tracker.label_names
    assert world.kv[SLOTS]["continuing"] == {}


@pytest.mark.parametrize("ending", [False, True])
def test_only_an_end_release_clears_the_continuing_marker(ending):
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    world.kv[SLOTS]["continuing"] = {engine.issue_id: ctx.task_id}
    asyncio.run(engine.release_slot(ending=ending))
    assert world.kv[SLOTS]["continuing"] == (
        {} if ending else {engine.issue_id: ctx.task_id}
    )


def test_a_gate_give_back_keeps_the_continuing_marker():
    # The run gives its slot back at a gate and goes on afterwards: the
    # marker of a run still alive stays until an end-path release.
    world = happy_world()
    world.gate_timeouts = 1  # nobody reacts within the grace period
    seen: list[dict[str, str]] = []
    world.humans["plan"] = [
        lambda w: (
            seen.append(dict(w.kv[SLOTS].get("continuing") or {})),
            approve_plan(w),
        )
    ]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert seen == [{world.tracker.issue.id: ctx.task_id}]
    assert world.kv[SLOTS]["continuing"] == {}


def test_continuation_marker_old_record_normalizes_to_empty_map():
    world, ctx, engine = stopped_world("task-a", "task-b", "task-q")
    assert slots.normalized(world.kv[SLOTS])["continuing"] == {}
    assert asyncio.run(observed_take(engine, returning=False)) == ""
    assert ctx.asked == []
