"""mi-issue-forge: how many issues run at once, against the fakes.

The slot record lives in the workflow's key-value store under SLOTS, shared
by every run; the other runs are simulated by writing it directly.
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
from datetime import UTC, datetime
from typing import Any

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    FakeContext,
    TurnError,
    World,
    approve_plan,
    change_answer,
    repo_entry,
    resolve_human,
    scope_of,
)
from test_mi_issue_forge_engine import (
    CFG,
    OVERLOADED,
    bodies,
    happy_world,
    make_engine,
    run,
    watch_working,
)
from test_mi_issue_forge_resume import ResumeContext, resume, stop, stopped_run

from workflows.mi_issue_forge import labels, slots
from workflows.mi_issue_forge.tracker import LabelActor, TrackerComment, TrackerIssue

SLOTS = "slots:linear"
ME = "issue-uuid-1"
FAR = 10**12


def holder(issue: str, kind: str = "regular") -> dict:
    return {
        "kind": kind,
        "key": issue.upper(),
        "owner": f"task-{issue}",
        "since": 0,
    }


def busy(world: World, *issues: str, extra: str = "") -> None:
    """Other runs hold these slots."""
    holders = {i: holder(i) for i in issues}
    if extra:
        holders[extra] = holder(extra, "extra")
    world.kv[SLOTS] = {"holders": holders, "queue": []}


def free_on(world: World, issue: str, after: str = "slot.wait.") -> None:
    """The run of `issue` ends the first time this run sleeps at `after`."""

    def act(w: World, name: str) -> None:
        if after in name and issue in w.kv[SLOTS]["holders"]:
            del w.kv[SLOTS]["holders"][issue]

    world.on_sleep = act


def mine(world: World) -> str:
    entry = (world.kv.get(SLOTS) or {}).get("holders", {}).get(ME)
    return entry["kind"] if entry else ""


def entries_for_me(record: dict[str, Any]) -> int:
    """The slot entries this issue has in a record: as a holder and in the
    queue."""
    holders = record.get("holders") or {}
    queue = record.get("queue") or []
    return int(ME in holders) + sum(1 for e in queue if e.get("issue") == ME)


class SlotRecordingContext(FakeContext):
    """Records the slot record after every write of it."""

    def __init__(self, world: World) -> None:
        super().__init__(world)
        self.records: list[dict[str, Any]] = []

    async def kv_put(self, key: str, value: Any, **kwargs: Any) -> bool:
        stored = await super().kv_put(key, value, **kwargs)
        if key == SLOTS:
            self.records.append(copy.deepcopy(value))
        return stored


class SlotRecordingResumeContext(SlotRecordingContext):
    """The same for a mode-resume run."""

    task_id = "task-0002-efgh"
    run_id = "run-0002"


def stamp(seconds: float) -> str:
    """A tracker timestamp for a moment of the fake wall clock."""
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def other_issue(issue_id: str, **changes) -> TrackerIssue:
    base = TrackerIssue(
        id=issue_id,
        key=issue_id.upper(),
        title="t",
        description="",
        url="",
        team_id="team-1",
        team_key="ENG",
        status_kind="started",
        status_name="In Progress",
    )
    return dataclasses.replace(base, **changes)


# ------------------------------------------------------------------ new issues


def test_a_new_issue_waits_untouched_in_triage_until_a_regular_slot_is_free():
    world = happy_world()
    busy(world, "a", "b")
    seen: list[tuple[list[str], list[str]]] = []

    def act(w: World, name: str) -> None:
        if "slot.wait." in name:
            seen.append((list(w.tracker.bodies()), list(w.tracker.label_names)))
            if len(seen) == 2:
                del w.kv[SLOTS]["holders"]["a"]

    world.on_sleep = act
    assert run(world)["status"] == "merged"
    assert seen == [([], []), ([], [])]  # no comment, no label while it waited
    assert world.tracker.statuses[0] == "in_progress"
    assert [e["issue"] for e in world.kv[SLOTS]["queue"]] == []
    assert mine(world) == ""  # given back at the end
    assert set(world.kv[SLOTS]["holders"]) == {"b"}


def test_a_new_issue_never_takes_an_extra_slot():
    world = happy_world()
    busy(world, "a", "b")
    waits: list[str] = []

    def act(w: World, name: str) -> None:
        if "slot.wait." in name:
            waits.append(name)
            if len(waits) == 3:
                del w.kv[SLOTS]["holders"]["b"]

    world.on_sleep = act
    assert run(world)["status"] == "merged"
    assert len(waits) == 3  # the free extra slot did not count


def test_a_waiting_new_issue_that_leaves_triage_ends_and_leaves_the_queue():
    world = happy_world()
    busy(world, "a", "b")

    def moved(w: World, name: str) -> None:
        if "slot.wait." in name:
            w.tracker.issue = dataclasses.replace(
                w.tracker.issue, status_kind="started"
            )

    world.on_sleep = moved
    result = run(world)
    assert (result["status"], result["reason"]) == ("skipped", "not_in_triage")
    assert world.kv[SLOTS]["queue"] == []
    assert world.tracker.bodies() == []


def test_a_finished_or_dead_holder_frees_its_slot():
    # Run state frees a dead run's holder, whatever its issue says: only a
    # run gives its slot back, and one that has ended does so through its
    # state.
    world = happy_world()
    busy(world, "a", "b")
    world.run_states = {"task-b": "failed"}
    world.tracker.other_issues["a"] = other_issue("a")
    assert run(world)["status"] == "merged"
    assert not any("slot.wait." in n for n in world.sleeps)

    for a, b in (
        (
            other_issue("a", status_kind="completed"),
            other_issue("b", labels=(labels.SKIP,)),
        ),
        (other_issue("a"), other_issue("b", labels=(labels.STOP,))),
        (other_issue("a"), other_issue("b", status_kind="canceled")),
    ):
        world = happy_world()
        busy(world, "a", "b")
        world.run_states = {"task-b": "failed"}
        world.tracker.other_issues.update(a=a, b=b)
        for name in (labels.SKIP, labels.STOP):
            world.tracker.other_actors[("b", name)] = LabelActor(
                added=True, by_human=True, actor_name="Ada"
            )
        assert run(world)["status"] == "merged"
        # The slot of the ended run is taken at once, without a wait.
        assert not any("slot.wait." in n for n in world.sleeps)


@pytest.mark.parametrize("state", ["completed", "canceled", "skipped"])
def test_a_closed_or_skipped_holder_whose_run_is_active_keeps_its_slot(state: str):
    # The issue's status and a person's label say nothing about the run: a
    # Done issue still merging and a canceled or skipped issue whose turn
    # still runs keep their slots, and another issue waits.
    world = happy_world()
    busy(world, "a", "b")
    if state == "skipped":
        world.tracker.other_issues["a"] = other_issue("a", labels=(labels.SKIP,))
        world.tracker.other_actors[("a", labels.SKIP)] = LabelActor(
            added=True, by_human=True, actor_name="Ada"
        )
    else:
        world.tracker.other_issues["a"] = other_issue("a", status_kind=state)
    still_held: list[bool] = []

    def act(w: World, name: str) -> None:
        if "slot.wait." in name and "a" in w.kv[SLOTS]["holders"]:
            still_held.append(True)
            del w.kv[SLOTS]["holders"]["a"]

    world.on_sleep = act
    assert run(world)["status"] == "merged"
    assert still_held == [True]  # held until its run ended
    assert mine(world) == ""  # given back at the end


def test_a_closed_holder_without_an_owner_frees_its_slot():
    # An entry of the old record names no run, so no run-state check can free
    # it: a closed one goes when a waiting issue looks.
    world = happy_world()
    world.kv[SLOTS] = {
        "holders": {
            "a": {"kind": "regular", "key": "A", "since": 0},
            "b": holder("b"),
        },
        "queue": [],
    }
    world.tracker.other_issues.update(
        a=other_issue("a", status_kind="completed"), b=other_issue("b")
    )
    assert run(world)["status"] == "merged"
    assert not any("slot.wait." in n for n in world.sleeps)


def test_an_ownerless_holder_taken_over_before_the_drop_keeps_its_slot():
    # The clean-up picks an ownerless entry of a closed issue, then its own
    # write finds the entry taken over by a run that started meanwhile: the
    # write leaves the occupied slot where it is.
    world = happy_world()
    old = {"kind": "regular", "key": "A", "since": 0}
    world.kv[SLOTS] = {"holders": {"a": dict(old), "b": holder("b")}, "queue": []}
    world.tracker.other_issues.update(
        a=other_issue("a", status_kind="completed"), b=other_issue("b")
    )
    taken: list[str] = []

    class TakeoverContext(FakeContext):
        """A run of the closed issue takes the entry over before the write."""

        async def kv_get(self, key: Any) -> Any:
            value = await super().kv_get(key)
            holders = (value or {}).get("holders") or {}
            if (
                key == SLOTS
                and self.step_names
                and ".drop." in self.step_names[-1]
                and "a" in holders
                and not holders["a"].get("owner")
            ):
                holders["a"]["owner"] = "task-new"
                self.world.kv[SLOTS] = copy.deepcopy(value)
                taken.append("a")
            return value

    free_on(world, "b")
    assert run(world, CFG, TakeoverContext(world))["status"] == "merged"
    assert taken == ["a"]  # the write found the entry taken over
    assert world.kv[SLOTS]["holders"]["a"]["owner"] == "task-new"


@pytest.mark.parametrize("label", [labels.SKIP, labels.STOP])
def test_a_stop_label_an_app_added_does_not_free_the_holders_slot(label: str):
    # Only a person's pixi-skip or pixi-stop stops a run, so only that frees
    # its slot for a waiting issue; the holder's own run ignores an app's. The
    # entry names no run: a named one is never freed by its issue's labels.
    world = happy_world()
    busy(world, "a")
    world.kv[SLOTS]["holders"]["b"] = {"kind": "regular", "key": "B", "since": 0}
    world.tracker.other_issues.update(
        a=other_issue("a"), b=other_issue("b", labels=(label,))
    )
    world.tracker.other_actors[("b", label)] = LabelActor(
        added=True, by_human=False, actor_name="Zapier"
    )
    free_on(world, "b")
    assert run(world)["status"] == "merged"
    # The issue waited until b's run ended by itself.
    assert any("slot.wait." in n for n in world.sleeps)


@pytest.mark.parametrize("label", [labels.SKIP, labels.STOP])
def test_a_person_stop_label_frees_an_ownerless_holders_slot_at_once(label: str):
    # The same ownerless entry, with a label a person added: nothing watches
    # that issue's run, so the waiting issue takes the slot at once.
    world = happy_world()
    busy(world, "a")
    world.kv[SLOTS]["holders"]["b"] = {"kind": "regular", "key": "B", "since": 0}
    world.tracker.other_issues.update(
        a=other_issue("a"), b=other_issue("b", labels=(label,))
    )
    world.tracker.other_actors[("b", label)] = LabelActor(
        added=True, by_human=True, actor_name="Ada"
    )
    free_on(world, "b")  # so an unfreed entry shows as a wait, not a hang
    assert run(world)["status"] == "merged"
    assert not any("slot.wait." in n for n in world.sleeps)


# --------------------------------------------------------------- human steps


def test_no_reaction_within_the_grace_period_gives_the_slot_back():
    world = happy_world()
    world.gate_timeouts = 1  # nobody reacts within the grace period
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert states == [""]  # the slot was free while Gate 1 waited
    assert "Waiting for a free slot" not in bodies(world)


def test_a_reaction_within_the_grace_period_keeps_the_slot():
    world = happy_world()
    world.gate_timeouts = 1
    world.on_gate_timeout = lambda w: w.tracker.human_comment("Looking at it now.")
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert states == ["regular"]


def test_a_persons_label_change_at_a_gate_keeps_the_slot():
    world = happy_world()
    world.now = _gate_opens_at(9, 40)
    world.gate_timeouts = 1

    def label_change(w: World) -> None:
        w.tracker.human_add("docs-needed")
        # The label change happens five minutes after the gate opened.
        w.tracker.human_label_times[-1] = stamp(w.now - 300)

    world.on_gate_timeout = label_change
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert states == ["regular"]


def _gate_opens_at(hour: int, minute: int) -> float:
    """The fake wall clock a run starts from so that Gate 1 opens at a time."""
    return datetime(2026, 1, 1, hour, minute, tzinfo=UTC).timestamp()


def test_the_grace_period_restarts_from_the_reactions_own_time():
    # The owner's example: the gate opens at 9:50, a person comments at 9:55,
    # the slot is kept until 10:05, not until the notice at 10:00 plus grace.
    world = happy_world()
    world.now = _gate_opens_at(9, 40)  # the grace period before the start
    world.gate_timeouts = 2
    opened = [0.0]
    looks: list[float] = []
    held: list[str] = []

    def at_timeout(w: World) -> None:
        if not looks:
            opened[0] = w.now - 600  # the gate opened one grace period ago
        looks.append(w.now - opened[0])
        held.append(mine(w))
        if len(looks) == 1:
            # Ada comments five minutes after the gate opened.
            w.tracker.comments.append(
                TrackerComment(
                    id="c-early",
                    body="Looking at it now.",
                    author="Ada",
                    from_workflow=False,
                    created_at=stamp(opened[0] + 300),
                )
            )

    world.on_gate_timeout = at_timeout
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert looks == [600, 900]  # the second look comes 5 minutes later
    assert held == ["regular", "regular"]  # still held at 10:05, freed there
    assert states == [""]


def test_an_unreadable_reaction_time_falls_back_to_the_notice_time():
    world = happy_world()
    world.now = _gate_opens_at(9, 40)
    world.gate_timeouts = 2
    opened = [0.0]
    looks: list[float] = []

    def at_timeout(w: World) -> None:
        if not looks:
            opened[0] = w.now - 600
        looks.append(w.now - opened[0])
        if len(looks) == 1:
            w.tracker.comments.append(
                TrackerComment(
                    id="c-early",
                    body="Looking at it now.",
                    author="Ada",
                    from_workflow=False,
                    created_at=stamp(opened[0] + 300) + " (clock skew)",
                )
            )

    world.on_gate_timeout = at_timeout
    world.humans["plan"] = [approve_plan]
    assert run(world)["status"] == "merged"
    assert looks == [600, 1200]  # noticed at 10:00, the full grace from then


def test_a_late_reaction_takes_the_extra_slot_when_the_regular_ones_are_gone():
    world = happy_world()
    world.gate_timeouts = 1

    def approve_when_busy(w: World) -> None:
        busy(w, "a", "b")  # two other issues started meanwhile
        approve_plan(w)

    world.humans["plan"] = [approve_when_busy]
    kinds: list[str] = []
    implement = DEFAULTS["implement"]
    world.responses["implement"] = [
        lambda w, t, k: (kinds.append(mine(w)), implement(w, t, k))[1]
    ]
    assert run(world)["status"] == "merged"
    assert kinds == ["extra"]
    assert "Waiting for a free slot" not in bodies(world)


def test_a_late_reaction_with_every_slot_taken_says_so_and_waits():
    world = happy_world()
    world.gate_timeouts = 1

    def approve_when_full(w: World) -> None:
        busy(w, "a", "b", extra="c")
        approve_plan(w)

    world.humans["plan"] = [approve_when_full]
    free_on(world, "c")
    assert run(world)["status"] == "merged"
    text = bodies(world)
    assert text.count("⏳ **Waiting for a free slot.**") == 1
    assert "before any new issue" in text


def test_a_decision_takes_the_slot_of_a_closed_issue_without_waiting():
    world = happy_world()
    world.gate_timeouts = 1

    def approve_when_full(w: World) -> None:
        busy(w, "a", "b", extra="c")
        w.tracker.other_issues["c"] = other_issue("c", status_kind="canceled")
        # The closed issue's run has ended, so run state frees its slot.
        w.run_states = {"task-c": "failed"}
        approve_plan(w)

    world.humans["plan"] = [approve_when_full]
    assert run(world)["status"] == "merged"
    assert not any("slot.wait." in n for n in world.sleeps)
    assert "Waiting for a free slot" not in bodies(world)


@pytest.mark.parametrize("others", [(), ("a", "b"), ("a", "b", "c")])
def test_a_comment_after_the_slot_went_takes_no_slot_while_the_gate_still_waits(
    others: tuple[str, ...],
):
    # Only the decision takes a slot back: a question in a comment is noticed
    # (the grace period would run from it), but the gate goes on waiting for
    # the person without a slot, neither queued nor saying it waits for one,
    # also when every slot, the extra one included, is taken.
    world = happy_world()
    world.gate_timeouts = 3
    looks: list[tuple[str, list[str]]] = []
    full = len(others) == 3

    def at_timeout(w: World) -> None:
        looks.append((mine(w), [e["issue"] for e in w.kv[SLOTS]["queue"]]))
        if w.gate_timeouts == 1:
            if full:
                busy(w, "a", "b", extra="c")
            elif others:
                busy(w, *others)
            w.tracker.human_comment("One question first.")

    world.on_gate_timeout = at_timeout
    if full:
        free_on(world, "c")
    states: list[tuple[str, bool]] = []
    world.humans["plan"] = [
        lambda w: (
            states.append((mine(w), "Waiting for a free slot" in bodies(w))),
            approve_plan(w),
        )
    ]
    kinds: list[str] = []
    implement = DEFAULTS["implement"]
    world.responses["implement"] = [
        lambda w, t, k: (kinds.append(mine(w)), implement(w, t, k))[1]
    ]
    assert run(world)["status"] == "merged"
    # The comment came after the second look; the third look took no slot.
    assert looks == [("regular", []), ("", []), ("", [])]
    # Nothing was posted about a slot before the decision.
    assert states == [("", False)]
    # The decision took the slot back: the extra one when the regular slots
    # were gone meanwhile; with every slot taken it said once that it waits,
    # and took the extra slot when that one was freed.
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == (1 if full else 0)
    assert kinds == (["extra"] if others else ["regular"])


def test_a_help_request_gives_the_slot_back_too():
    world = happy_world()

    def nothing(w, t, k):
        w.gate_timeouts = 1  # nobody reacts to the help request in time
        return change_answer([repo_entry(r, b, "") for r, b in scope_of(t)])

    world.responses["implement"] = [nothing, DEFAULTS["implement"]]
    states: list[str] = []
    world.humans["human"] = [resolve_human(lambda w: states.append(mine(w)))]
    assert run(world)["status"] == "merged"
    assert states == [""]


# ------------------------------------------------------------------ ownership


def test_a_long_run_keeps_its_slot_and_takes_a_lost_slot_back():
    world = happy_world()
    owners = []
    agent = world.agent

    def slow(text: str, kwargs: dict) -> dict:
        entry = world.kv[SLOTS]["holders"].get(ME)
        owners.append(entry["owner"])
        if len(owners) == 3:
            del world.kv[SLOTS]["holders"][ME]
        world.now += 10**10
        return agent(text, kwargs)

    world.agent = slow
    assert run(world)["status"] == "merged"
    assert set(owners) == {FakeContext.task_id}
    assert mine(world) == ""


def test_a_lost_slot_before_a_saved_decision_gate_waits_for_the_person():
    # A resumed run waits out a help request before its saved decision gate:
    # the help request is over, so the run has no open gate of its own, and
    # the saved gate still waits for its person. A priority issue takes its
    # slot meanwhile, and the next renewal finds it gone: that gate takes a
    # slot back when its decision completes, so the run takes none now and
    # queues for none, and it says nothing about waiting for a free slot.
    world = happy_world()
    busy(world, "a", "b", extra="c")
    free_on(world, "a")  # a wait for a free slot would end here
    engine = make_engine(world)
    asyncio.run(engine.read_issue())
    engine.slot = "regular"
    engine._open_gate = None
    engine._decision_gate_pending = True
    asyncio.run(engine._renew_slot())
    assert entries_for_me(world.kv[SLOTS]) == 0
    assert "Waiting for a free slot" not in bodies(world)


def test_a_yield_before_a_saved_decision_gate_leaves_no_queue_entry_for_the_run():
    # A resumed run waits out a help request before its saved decision gate,
    # so it has no open gate of its own while the saved one still waits for
    # its person. It writes its boundary, a priority issue takes its slot,
    # and the next renewal finds the slot gone. The run waits for the person
    # at that gate and queues for nobody: a holder entry marked as working
    # instead gets a yielded queue entry nobody waits on, and since only the
    # queue head may take a slot it keeps returning issues off the free one.
    world = happy_world()
    busy(world, "a", extra="c")
    world.kv[SLOTS]["holders"][ME] = {
        "kind": "regular",
        "key": "ENG-1",
        "owner": FakeContext.task_id,
        "since": 0,
    }
    free_on(world, "a")  # a wait for a free slot would end here
    engine = make_engine(world)
    asyncio.run(engine.read_issue())
    engine.slot = "regular"
    engine._open_gate = None
    engine._decision_gate_pending = True
    asyncio.run(engine._mark())
    world.kv[SLOTS], kind = slots.take(
        world.kv[SLOTS],
        issue_id="p",
        key="P",
        owner="task-p",
        returning=False,
        now=world.now,
        regular=CFG.regular_slots,
        extra=CFG.extra_slots,
        priority=1.0,
    )
    assert kind == "regular"
    assert ME not in world.kv[SLOTS]["holders"]
    asyncio.run(engine._renew_slot())
    assert entries_for_me(world.kv[SLOTS]) == 0
    assert "Waiting for a free slot" not in bodies(world)
    # The priority issue gives the slot up: a returning issue takes it, not a
    # queue entry of this run that nobody waits on.
    del world.kv[SLOTS]["holders"]["p"]
    _, kind = slots.take(
        world.kv[SLOTS],
        issue_id="r",
        key="R",
        owner="task-r",
        returning=True,
        now=world.now,
        regular=CFG.regular_slots,
        extra=CFG.extra_slots,
    )
    assert kind == "regular"


def test_a_stop_wait_before_a_saved_decision_gate_leaves_the_label_and_slot_off():
    # A resumed run waits for a person's pixi-stop after the help request it
    # waited out, so it has no open gate of its own, and only the saved
    # decision gate still waits for its person. The stop wait must leave
    # pixi-working off and take no slot: that gate's decision does both.
    world = happy_world()
    world.tracker.human_add(labels.STOP)
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    world.kv[SLOTS] = {
        "holders": {
            ME: {
                "kind": "regular",
                "key": "ENG-1",
                "owner": FakeContext.task_id,
                "since": 0,
            }
        },
        "queue": [],
    }
    engine = make_engine(world)
    asyncio.run(engine.read_issue())
    engine.slot = "regular"
    engine._open_gate = None
    engine._decision_gate_pending = True
    engine._started = True
    asyncio.run(engine._stop_wait(labels.STOP, world.tracker.issue))
    assert entries_for_me(world.kv[SLOTS]) == 0
    assert ("add", labels.WORKING) not in world.tracker.label_events
    assert "Waiting for a free slot" not in bodies(world)


def test_the_forge_sets_no_agent_time_limit_of_its_own():
    # The deployment's run limit applies to agent turns; the forge sends none.
    world = happy_world()
    assert run(world)["status"] == "merged"
    assert all("max_duration_ms" not in c["kwargs"] for c in world.agent_calls)
    assert not hasattr(CFG, "agent_max_duration_ms")


def test_a_slot_lost_before_an_agent_turn_is_taken_back_with_pixi_working_on():
    # Another run pruned this run's slot after the last look (here: whenever
    # the comments are read before the first agent turn). The renewal before
    # the turn finds it gone and waits for a free slot; the run takes a slot
    # back before the turn, and pixi-working stays on while it waits: waiting
    # for a slot is not waiting for a person.
    world = happy_world()
    list_comments = world.tracker.list_comments

    def pruned(issue):
        if not world.agent_calls and ME in world.kv.get(SLOTS, {}).get("holders", {}):
            busy(world, "a", "b", extra="c")
        return list_comments(issue)

    world.tracker.list_comments = pruned  # type: ignore[method-assign]
    free_on(world, "c")
    freeing = world.on_sleep
    assert freeing is not None
    waits: list[bool] = []

    def watch(w: World, name: str) -> None:
        if "slot.wait." in name:
            waits.append(labels.WORKING in w.tracker.label_names)
        freeing(w, name)

    world.on_sleep = watch
    held: list[bool] = []
    agent = world.agent

    def turn(text: str, kwargs: dict) -> dict:
        held.append(ME in world.kv.get(SLOTS, {}).get("holders", {}))
        return agent(text, kwargs)

    world.agent = turn  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert waits and all(waits)  # pixi-working stays on during the slot wait
    assert held and all(held)  # the slot is back before every agent turn


def test_every_agent_turn_checks_ownership():
    # Ownership is checked before each turn and provider continuation.
    world = happy_world()
    owners: list[str] = []
    agent = world.agent
    calls = [0]

    def turn(text: str, kwargs: dict) -> dict:
        owners.append(world.kv[SLOTS]["holders"][ME]["owner"])
        world.now += 100
        calls[0] += 1
        if calls[0] == 2:
            raise TurnError("API Error: 529 overloaded")
        return agent(text, kwargs)

    world.agent = turn  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert len(owners) > 3
    assert set(owners) == {FakeContext.task_id}


def test_pixi_working_stays_on_while_the_run_waits_for_a_slot_after_a_gate_decision():
    # After the person decided, the run needs its slot back. When no slot is
    # free it waits for one: waiting for a slot is not waiting for a person,
    # so pixi-working stays on.
    world = happy_world()
    list_comments = world.tracker.list_comments
    decided = [False]
    pruned_once = [False]

    def pruned(issue):
        # Another run pruned this run's slot while it waited at the gate.
        if (
            decided[0]
            and not pruned_once[0]
            and ME in world.kv.get(SLOTS, {}).get("holders", {})
        ):
            pruned_once[0] = True
            busy(world, "a", "b", extra="c")
        return list_comments(issue)

    world.tracker.list_comments = pruned  # type: ignore[method-assign]

    def approve(w: World) -> None:
        approve_plan(w)
        decided[0] = True

    world.humans["plan"] = [approve]
    free_on(world, "c")
    freeing = world.on_sleep
    assert freeing is not None
    waits: list[bool] = []

    def watch(w: World, name: str) -> None:
        if "slot.wait." in name:
            waits.append(labels.WORKING in w.tracker.label_names)
        freeing(w, name)

    world.on_sleep = watch
    assert run(world)["status"] == "merged"
    assert waits == [True]  # pixi-working stays on during the slot wait


def test_a_run_whose_slot_a_newer_run_of_the_issue_took_stops_and_leaves_it():
    # The newer run (the issue entered Triage again) took the slot over; the
    # older run neither takes it back nor frees it.
    world = happy_world()
    agent = world.agent
    calls = [0]

    def turn(text: str, kwargs: dict) -> dict:
        calls[0] += 1
        if calls[0] == 2:
            world.kv[SLOTS]["holders"][ME].update(owner="task-newer", born=FAR)
        return agent(text, kwargs)

    world.agent = turn  # type: ignore[method-assign]
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "superseded")
    assert world.kv[SLOTS]["holders"][ME]["owner"] == "task-newer"


def test_a_run_at_a_gate_whose_slot_a_newer_run_took_stops_at_its_next_look():
    world = happy_world()
    world.gate_timeouts = 1

    def newer_run(w: World) -> None:
        w.kv[SLOTS]["holders"][ME].update(owner="task-newer", born=FAR)

    world.on_gate_timeout = newer_run
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "superseded")
    assert world.kv[SLOTS]["holders"][ME]["owner"] == "task-newer"


def test_a_late_reaction_does_not_take_the_slot_a_newer_run_holds():
    world = happy_world()
    world.gate_timeouts = 1

    def newer_then_approve(w: World) -> None:
        w.kv[SLOTS]["holders"][ME] = dict(holder("x"), owner="task-newer", born=FAR)
        approve_plan(w)

    world.humans["plan"] = [newer_then_approve]
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "superseded")
    assert world.kv[SLOTS]["holders"][ME]["owner"] == "task-newer"


def test_slot_steps_leave_the_other_step_names_alone():
    world = happy_world()
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    numbers = [
        int(name.split(":", 1)[0])
        for name in ctx.step_names
        if not name.startswith(
            ("state.", "working.", "help.", "slot.", "priority.", "stop.", "thread.")
        )
        and not name.endswith(":wait")
    ]
    assert numbers == list(range(1, len(numbers) + 1))
    assert any(n.startswith("slot.take.") for n in ctx.step_names)


# ---------------------------------------------------------------- stops


def test_pixi_skip_gives_the_slot_back_and_takes_one_when_it_comes_off():
    world = happy_world()
    world.humans["plan"] = [lambda w: w.tracker.human_add(labels.SKIP), approve_plan]
    held: list[str] = []
    world.humans["stop"] = [
        lambda w: (held.append(mine(w)), w.tracker.human_remove(labels.SKIP))
    ]
    assert run(world)["status"] == "merged"
    assert held == [""]


def test_a_failing_slot_release_at_a_pixi_skip_stop_still_returns_it():
    world = happy_world()

    def skip_and_break_the_store(w: World) -> None:
        w.tracker.human_add(labels.SKIP)
        w.slot_conflicts = 60  # every write of the slot record is refused

    world.humans["plan"] = [skip_and_break_the_store]
    world.humans["stop"] = [person_closes]
    context = FakeContext(world)
    result = run(world, CFG, context)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert bodies(world).count("⏹️ Stopped because of the") == 1
    events = [log["event"] for log in context.logs]
    assert events[0] == "mi_issue_forge_slot_step_failed"  # the stop asks nobody


def test_a_resumed_run_keeps_the_slot_of_the_run_it_follows():
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    assert world.kv[SLOTS]["holders"][ME]["owner"] == "task-0001-abcd"
    owners: list[str] = []
    implement = DEFAULTS["implement"]
    world.responses["implement"] = [
        lambda w, t, k: (
            owners.append(w.kv[SLOTS]["holders"][ME]["owner"]),
            implement(w, t, k),
        )[1]
    ]
    assert resume(world)["status"] == "merged"
    assert owners == ["task-0002-efgh"]
    assert "Waiting for a free slot" not in bodies(world)


def test_a_resumed_gate_does_not_count_a_reaction_already_handled():
    world = happy_world()
    world.now = _gate_opens_at(9, 40)
    world.gate_timeouts = 2
    timeouts = [0]

    def at_timeout(w: World) -> None:
        timeouts[0] += 1
        if timeouts[0] == 1:
            # Ada comments; the stopped run sees it at this look and keeps
            # the slot until the moment the grace period ends.
            w.tracker.human_comment("Looking at it now.")

    world.on_gate_timeout = at_timeout
    world.humans["plan"] = [lambda w: stop(w)]  # the mode switch stops it here
    stopped_run(world)
    assert ME not in world.kv[SLOTS]["holders"]  # given back after the grace
    busy(world, "a", "b", extra="c")
    free_on(world, "c")
    before: list[tuple[str, list[str], int]] = []

    def approve_now(w: World) -> None:
        # The state after the resumed gate's first look, before anything else.
        before.append(
            (
                mine(w),
                [e["issue"] for e in w.kv[SLOTS]["queue"]],
                bodies(w).count("⏳ **Waiting for a free slot.**"),
            )
        )
        approve_plan(w)

    world.humans["plan"] = [approve_now]
    assert resume(world)["status"] == "merged"
    assert before == [("", [], 0)]  # no take, no queue entry, no comment


def test_a_resumed_run_stops_when_a_later_run_of_the_issue_holds_the_slot():
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    world.kv[SLOTS]["holders"][ME].update(owner="task-newer", born=FAR)
    result = resume(world)
    assert (result["status"], result["reason"]) == ("stopped", "superseded")
    assert world.kv[SLOTS]["holders"][ME]["owner"] == "task-newer"


def test_a_resumed_run_without_a_slot_counts_as_returning_and_says_it_waits():
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    busy(world, "a", "b", extra="c")  # its slot went while nothing ran
    free_on(world, "c")
    assert resume(world)["status"] == "merged"
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_a_resumed_run_of_a_finished_issue_frees_the_slot():
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="completed"
    )
    assert resume(world)["reason"] == "finished"
    assert mine(world) == ""


def test_a_failing_slot_release_of_a_finished_issue_asks_nobody():
    # Like every other stop path, release is best effort: another run checks
    # its state later, and a closed issue gets no help request.
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="completed"
    )
    world.slot_store_down = True
    world.humans["human"] = [
        resolve_human(lambda w: setattr(w, "slot_store_down", False))
    ]
    ctx = ResumeContext(world)
    count = len(world.tracker.bodies())
    result = resume(world, ctx=ctx)
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert len(world.tracker.bodies()) == count  # no help request, no comment
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    events = [log["event"] for log in ctx.logs]
    assert "mi_issue_forge_slot_step_failed" in events


def test_a_mode_resume_that_ends_on_a_closed_issue_takes_pixi_working_off():
    # The marker step fails before resume() reads the issue, so the run never
    # set its own label state: the label the stopped run left comes off all
    # the same.
    world = happy_world()
    world.responses["implement"] = [lambda w, t, k: stop(w), DEFAULTS["implement"]]
    stopped_run(world)
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="completed"
    )
    assert labels.WORKING in world.tracker.label_names
    world.slot_store_down = True
    world.humans["human"] = [
        resolve_human(lambda w: setattr(w, "slot_store_down", False))
    ]
    result = resume(world)
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert labels.WORKING not in world.tracker.label_names


def test_a_mode_switch_start_without_state_waits_as_a_returning_issue():
    world = happy_world()
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="started"
    )
    busy(world, "a", "b", extra="c")
    free_on(world, "c")
    engine = make_engine(world, CFG, ResumeContext(world))
    engine.trigger = "mode-resume"
    engine.resume_task = "task-0001-abcd"
    assert asyncio.run(engine.run())["status"] == "merged"
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_a_waiting_new_issue_stops_when_superseded_or_skipped():
    for change, reason in (
        ({"triage_entered_at": "2026-01-01T05:00:00.000Z"}, "superseded"),
        ({"labels": (labels.SKIP,)}, "pixi_skip"),
    ):
        world = happy_world()
        busy(world, "a", "b")

        def act(w: World, name: str, change=change) -> None:
            if name.startswith("slot.wait."):
                if "labels" in change:
                    w.tracker.human_add(labels.SKIP)
                else:
                    w.tracker.issue = dataclasses.replace(w.tracker.issue, **change)

        world.on_sleep = act
        result = run(world, CFG, None, triage_key="2026-01-01T00:00:00.000Z")
        assert result["reason"] == reason
        assert world.kv[SLOTS]["queue"] == []


def test_a_superseded_waiter_leaves_the_newer_runs_queue_entry():
    # The issue entered Triage again while its older run waited for a slot:
    # the older run ends as superseded and must not drop the queue entry of
    # the newer run of the same issue.
    world = happy_world()
    busy(world, "a", "b")
    newer = {
        "issue": ME,
        "key": "ENG-1",
        "owner": "task-newer",
        "since": 0,
        "returning": False,
        "born": 2e6,
    }

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            w.kv[SLOTS]["queue"] = [dict(newer)]
            w.tracker.issue = dataclasses.replace(
                w.tracker.issue, triage_entered_at="2026-01-01T05:00:00.000Z"
            )

    world.on_sleep = act
    result = run(world, CFG, None, triage_key="2026-01-01T00:00:00.000Z")
    assert result["reason"] == "superseded"
    assert [e["owner"] for e in world.kv[SLOTS]["queue"]] == ["task-newer"]


def test_a_waiting_resumed_issue_stops_when_finished_or_skipped():
    for finish in (True, False):
        world = happy_world()
        world.tracker.issue = dataclasses.replace(
            world.tracker.issue, status_kind="started"
        )
        busy(world, "a", "b", extra="c")

        def act(w: World, name: str, finish=finish) -> None:
            if name.startswith("slot.wait."):
                if finish:
                    w.tracker.issue = dataclasses.replace(
                        w.tracker.issue, status_kind="completed"
                    )
                else:
                    w.tracker.human_add(labels.SKIP)

        world.on_sleep = act
        # Skipped: the run waits for the label to come off; here the person
        # closes the issue instead.
        world.humans["stop"] = [person_closes]
        engine = make_engine(world, CFG, ResumeContext(world))
        engine.trigger = "mode-resume"
        engine.resume_task = "task-0001-abcd"
        result = asyncio.run(engine.run())
        assert result["reason"] == "finished"
        assert ("⏹️ Stopped because of the" in bodies(world)) is (not finish)


def test_an_issue_waiting_for_a_slot_mid_run_stops_when_skipped_or_closed():
    # Skipped: it leaves the queue and waits for the label to come off; here
    # the person closes the issue then.
    for change, reason in (
        ({"labels": (labels.SKIP,)}, "finished"),
        ({"status_kind": "canceled"}, "finished"),
    ):
        world = happy_world()
        world.gate_timeouts = 1

        def approve_when_full(w: World) -> None:
            busy(w, "a", "b", extra="c")
            approve_plan(w)

        world.humans["plan"] = [approve_when_full]

        def act(w: World, name: str, change=change) -> None:
            if name.startswith("slot.wait."):
                if "labels" in change:
                    w.tracker.human_add(labels.SKIP)
                else:
                    w.tracker.issue = dataclasses.replace(w.tracker.issue, **change)

        world.on_sleep = act
        queue_at_stop: list[list] = []
        world.humans["stop"] = [
            lambda w, seen=queue_at_stop: (
                seen.append(list(w.kv[SLOTS]["queue"])),
                person_closes(w, "canceled"),
            )
        ]
        result = run(world)
        assert (result["status"], result["reason"]) == ("stopped", reason)
        assert queue_at_stop in ([[]], [])  # stopped: out of the queue
        assert world.kv[SLOTS]["queue"] == []  # it no longer blocks new issues
        assert f"linear:{ME}" not in world.kv  # its saved state is gone


def person_closes(world: World, kind: str = "completed") -> None:
    """A person moves the issue to a done state: a human status change, which
    the fake reports as the newest human activity."""
    world.tracker.human_label_times.append(world.tracker.clock.peek())
    world.tracker.issue = dataclasses.replace(world.tracker.issue, status_kind=kind)


def test_a_stop_label_during_the_slot_wait_of_a_mode_switch_start_goes_on_when_it_comes_off():
    # The mode-switch run waits for a slot; a person adds pixi-stop and then
    # takes it off again. The run waits for the label, goes on, takes a slot
    # and ends as the happy path does. It holds one slot entry and one queue
    # entry at every point, and it waits for a slot once.
    world = happy_world()
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="started"
    )
    busy(world, "a", "b", extra="c")
    ctx = SlotRecordingResumeContext(world)
    waits = [0]

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            waits[0] += 1
            if waits[0] == 1:
                w.tracker.human_add(labels.STOP)

    world.on_sleep = act

    def stop_comes_off(w: World) -> None:
        w.tracker.human_remove(labels.STOP)
        del w.kv[SLOTS]["holders"]["c"]  # a slot is free for the run

    world.humans["stop"] = [stop_comes_off]
    engine = make_engine(world, CFG, ctx)
    engine.trigger = "mode-resume"
    engine.resume_task = "task-0001-abcd"
    result = asyncio.run(engine.run())
    assert result["status"] == "merged"
    assert waits[0] == 1
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1
    assert all(entries_for_me(record) <= 1 for record in ctx.records)


def test_a_stop_label_during_the_slot_wait_of_a_mode_switch_start_keeps_pixi_working_off_until_the_run_starts():
    # The mode-switch run waits for its first slot; a person adds pixi-stop
    # and then takes it off again, and the slot is still not free for two
    # more polls. The run has not started yet, so the issue does not carry
    # pixi-working: the label comes on only when the run starts.
    world = happy_world()
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="started"
    )
    busy(world, "a", "b", extra="c")
    ctx = SlotRecordingResumeContext(world)
    polls = [0]
    working_at_poll: list[bool] = []

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            polls[0] += 1
            working_at_poll.append(labels.WORKING in w.tracker.label_names)
            if polls[0] == 1:
                w.tracker.human_add(labels.STOP)
            if polls[0] == 3:
                del w.kv[SLOTS]["holders"]["c"]  # a slot is free two polls later

    world.on_sleep = act
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    seen = watch_working(world)
    engine = make_engine(world, CFG, ctx)
    engine.trigger = "mode-resume"
    engine.resume_task = "task-0001-abcd"
    result = asyncio.run(engine.run())
    assert result["status"] == "merged"
    assert polls[0] == 3
    # The label was off at every poll while the run waited for its slot.
    assert working_at_poll == [False, False, False]
    # It is on once the run works.
    assert seen[0] == ("plan", True)


def test_a_stop_label_during_the_slot_wait_of_a_mode_switch_start_waits_for_the_slot_once():
    # The mode-switch run waits for its first slot; a person adds pixi-stop
    # and then takes it off again, and the slot is still not free for two
    # more polls. It is one wait for a free slot, so the issue hears about
    # it once.
    world = happy_world()
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="started"
    )
    busy(world, "a", "b", extra="c")
    ctx = SlotRecordingResumeContext(world)
    polls = [0]

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            polls[0] += 1
            if polls[0] == 1:
                w.tracker.human_add(labels.STOP)
            if polls[0] == 3:
                del w.kv[SLOTS]["holders"]["c"]  # a slot is free two polls later

    world.on_sleep = act
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    engine = make_engine(world, CFG, ctx)
    engine.trigger = "mode-resume"
    engine.resume_task = "task-0001-abcd"
    result = asyncio.run(engine.run())
    assert result["status"] == "merged"
    assert polls[0] == 3
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_a_stop_label_during_the_slot_wait_after_a_gate_goes_on_when_it_comes_off():
    # The run loses its slot at Gate 1 and waits for a new one; a person adds
    # pixi-stop and then takes it off again. The run waits for the label, goes
    # on, takes a slot and ends as the happy path does. It holds one slot
    # entry and one queue entry at every point, and it waits for a slot once.
    world = happy_world()
    ctx = SlotRecordingContext(world)
    waits = [0]

    def approve_when_full(w: World) -> None:
        busy(w, "a", "b", extra="c")  # every slot is taken, ours is gone
        approve_plan(w)

    world.humans["plan"] = [approve_when_full]

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            waits[0] += 1
            if waits[0] == 1:
                w.tracker.human_add(labels.STOP)

    world.on_sleep = act

    def stop_comes_off(w: World) -> None:
        w.tracker.human_remove(labels.STOP)
        del w.kv[SLOTS]["holders"]["c"]  # a slot is free for the run

    world.humans["stop"] = [stop_comes_off]
    result = run(world, CFG, ctx)
    assert result["status"] == "merged"
    assert waits[0] == 1
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1
    assert all(entries_for_me(record) <= 1 for record in ctx.records)


def test_a_closed_issue_stops_a_run_waiting_at_a_gate_without_a_slot():
    world = happy_world()
    world.gate_timeouts = 2
    timeouts = [0]

    def at_timeout(w: World) -> None:
        timeouts[0] += 1
        if timeouts[0] == 2:
            person_closes(w)  # the slot went after the grace period

    world.on_gate_timeout = at_timeout
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert mine(world) == ""  # the closing status change took no slot
    assert world.kv[SLOTS]["holders"] == {}
    assert world.kv[SLOTS]["queue"] == []
    assert f"linear:{ME}" not in world.kv


def test_another_run_writing_the_slot_record_first_makes_this_one_read_again():
    world = happy_world()
    world.slot_conflicts = 2
    assert run(world)["status"] == "merged"
    assert world.slot_conflicts == 0  # both refused writes were tried again
    assert "touched" not in world.kv[SLOTS]  # rewritten from the newer record
    assert "Technical failure" not in bodies(world)


def test_a_conflicting_write_that_takes_the_last_slot_makes_this_run_wait():
    world = happy_world()
    busy(world, "a")  # one regular slot is free
    world.slot_conflicts = 1

    def competitor_takes_the_last_slot(w: World) -> None:
        w.kv[SLOTS]["holders"]["b"] = holder("b")

    world.on_slot_conflict = competitor_takes_the_last_slot
    seen: list[tuple[bool, int]] = []

    def act(w: World, name: str) -> None:
        if name.startswith("slot.wait."):
            queued = any(e["issue"] == ME for e in w.kv[SLOTS]["queue"])
            regular = sum(
                h["kind"] == "regular" for h in w.kv[SLOTS]["holders"].values()
            )
            seen.append((queued, regular))
            del w.kv[SLOTS]["holders"]["a"]

    world.on_sleep = act
    assert run(world)["status"] == "merged"
    assert seen and seen[0][0]  # the retry saw the last slot taken and queued
    assert max(regular for _, regular in seen) == CFG.regular_slots


def test_a_slot_record_that_keeps_changing_asks_a_person():
    world = happy_world()
    world.slot_conflicts = 60  # 20 tries in each of the 3 attempts
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “slot.take”" in bodies(world)
    assert "the slot record kept changing" in bodies(world)


# ------------------------------------------------------- an unreachable store


def _watch_help_label(world: World) -> list[int]:
    """Record the slot-record calls when a help request's label goes on."""
    opened: list[int] = []
    add_label = world.tracker.add_label

    def watching(issue, name):
        add_label(issue, name)
        if name == labels.NEEDS_HUMAN:
            opened.append(world.slot_calls)

    world.tracker.add_label = watching  # type: ignore[method-assign]
    return opened


def _bound_sleeps(world: World) -> list[str]:
    """Fail instead of sleeping for ever while the slot store is down; returns
    the sleeps the fake clock saw meanwhile."""
    slept: list[str] = []

    def bound(w: World, name: str) -> None:
        if not w.slot_store_down:
            return
        slept.append(name)
        assert len(slept) <= 4, (
            f"the run slept on while the slot store was down: {name}"
        )

    world.on_sleep = bound
    return slept


def test_a_slot_store_outage_at_the_next_slot_write_asks_a_person():
    # The first slot write after the implementer's turn is the one that
    # marks the holder as no longer in an agent turn.
    world = happy_world()
    implement = DEFAULTS["implement"]
    mark = {"comments": 0, "labels": []}

    def go_down_after_implementing(w: World, text: str, kwargs: dict) -> dict:
        value = implement(w, text, kwargs)
        mark["comments"] = len(w.tracker.bodies())
        mark["labels"] = list(w.tracker.label_names)
        w.slot_store_down = True
        w.gate_timeouts = 2  # the help gate looks again while it waits
        return value

    world.responses["implement"] = [go_down_after_implementing]
    slept = _bound_sleeps(world)
    opened = _watch_help_label(world)
    waiting: list[tuple[list[str], list[str]]] = []
    #: (the run's slot, slot-record calls) at every gate timeout after the
    #: help: a later gate that renews and gives the slot back earns these.
    gate_looks: list[tuple[str, int]] = []
    answered = [False]

    def watch_later(w: World) -> None:
        if answered[0]:
            gate_looks.append((mine(w), w.slot_calls))

    world.on_gate_timeout = watch_later

    def help_arrives(w: World) -> None:
        assert opened, "the failed slot write never asked for help"
        assert w.slot_calls == opened[0]  # the wait touched no slot record
        waiting.append(
            (w.tracker.bodies()[mark["comments"] :], list(w.tracker.label_names))
        )
        w.slot_store_down = False  # the store is back
        answered[0] = True
        w.gate_timeouts = 2  # the next gate looks past its grace period
        resolve_human()(w)

    world.humans["human"] = [help_arrives]
    assert run(world)["status"] == "merged"

    later = world.tracker.bodies()[mark["comments"] :]
    assert "Technical failure in step “slot.boundary”" in later[0]
    assert later[1].startswith("🛠️ **Implementation**")
    assert labels.NEEDS_HUMAN not in mark["labels"]
    assert labels.NEEDS_HUMAN in waiting[0][1]
    assert world.waits == ["plan-1", "human-1", "review-1"]
    assert any("ci.settle." in name for name in world.sleeps)  # it reached CI
    assert slept == []  # no quiet retry loop while the store was down
    # The flag is off again: the later gate holds the slot, uses its record
    # again, then gives it back after the grace period. A flag that stayed
    # set keeps the look from the record and never lets the slot go.
    assert [slot for slot, _ in gate_looks] == ["regular", ""]
    assert gate_looks[0][1] > opened[0]
    assert gate_looks[1][1] > gate_looks[0][1]
    assert mine(world) == ""


def test_a_slot_store_outage_while_a_gate_gives_the_slot_back_asks_a_person():
    world = happy_world()
    world.gate_timeouts = 1  # nobody reacts within the grace period
    looks = [0]
    activity = world.tracker.last_human_activity

    def at_the_grace_end(issue):
        value = activity(issue)
        looks[0] += 1
        if looks[0] == 2:  # the look that would give the slot back
            world.slot_store_down = True
        return value

    world.tracker.last_human_activity = at_the_grace_end  # type: ignore[method-assign]
    slept = _bound_sleeps(world)
    opened = _watch_help_label(world)
    waiting: list[tuple[str, list[str]]] = []

    def help_arrives(w: World) -> None:
        assert opened, "the failed release never asked for help"
        assert w.slot_calls == opened[0]  # the wait touched no slot record
        waiting.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        w.slot_store_down = False  # the store is back
        resolve_human()(w)

    world.humans["human"] = [help_arrives]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “slot.release”" in waiting[0][0]
    assert labels.NEEDS_HUMAN in waiting[0][1]
    assert slept == []  # no quiet retry loop while the store was down
    assert mine(world) == ""


def test_a_slot_take_that_fails_behind_the_help_asks_again():
    world = happy_world()
    slept = _bound_sleeps(world)
    bound = world.on_sleep
    assert bound is not None

    def go_down_after_the_grace(w: World, name: str) -> None:
        bound(w, name)
        if name.endswith(":grace.wait:wait"):
            w.slot_store_down = True  # the first take meets a dead store

    world.on_sleep = go_down_after_the_grace
    opened = _watch_help_label(world)
    asked: list[tuple[str, list[str]]] = []

    def still_down(w: World) -> None:
        assert opened, "the failed take never asked for help"
        assert w.slot_store_down
        asked.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        resolve_human()(w)  # the person answers while the store is still down

    def store_back(w: World) -> None:
        assert len(opened) == 2, "the take behind the help stayed quiet"
        assert w.slot_store_down
        asked.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        w.slot_store_down = False  # the store is back
        resolve_human()(w)

    world.humans["human"] = [still_down, store_back]
    assert run(world)["status"] == "merged"

    failed = "Technical failure in step “slot.take”"
    assert failed in asked[0][0]
    assert failed in asked[1][0]
    assert labels.NEEDS_HUMAN in asked[1][1]  # the label is back
    assert len(opened) == 2  # a second help request
    assert world.waits == ["human-1", "human-2", "plan-1", "review-1"]
    assert slept == []  # no quiet retry loop while the store was down
    assert mine(world) == ""


def test_a_help_request_inside_a_gate_without_a_slot_takes_none():
    # Gate 1 gave its slot back; then reading the issue fails and a help
    # request opens inside the gate. Once it is answered the run goes back
    # to waiting for the plan decision, still without a slot: only the
    # decision takes one back (and says it waits, here once).
    world = happy_world()
    world.gate_timeouts = 2
    failures = [0]
    get_issue = world.tracker.get_issue

    def flaky(issue_id: str):
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("tracker is down")
        return get_issue(issue_id)

    world.tracker.get_issue = flaky  # type: ignore[method-assign]

    def at_timeout(w: World) -> None:
        if w.gate_timeouts == 0:  # the slot went at the first look
            busy(w, "a", "b", extra="c")
            failures[0] = 3  # the next read fails, also after its retries

    world.on_gate_timeout = at_timeout
    free_on(world, "c")
    world.humans["human"] = [resolve_human()]
    states: list[tuple[str, int]] = []
    world.humans["plan"] = [
        lambda w: (
            states.append((mine(w), bodies(w).count("Waiting for a free slot"))),
            approve_plan(w),
        )
    ]
    assert run(world)["status"] == "merged"
    assert "Technical failure in step “issue.read”" in bodies(world)
    assert states == [("", 0)]
    assert bodies(world).count("Waiting for a free slot") == 1


def test_a_new_issue_stays_new_after_a_slot_store_help_request():
    # The first take of a new issue meets a dead store; once the help request
    # is answered the issue waits on as a new issue: no extra slot, no
    # "Waiting for a free slot", and leaving Triage still ends the wait.
    world = happy_world()
    busy(world, "a", "b")  # the extra slot is free
    waits: list[str] = []

    def act(w: World, name: str) -> None:
        if name.endswith(":grace.wait:wait"):
            w.slot_store_down = True
        if "slot.wait." in name:
            waits.append(mine(w))
            w.tracker.issue = dataclasses.replace(
                w.tracker.issue, status_kind="started"
            )

    world.on_sleep = act
    world.humans["human"] = [
        resolve_human(lambda w: setattr(w, "slot_store_down", False))
    ]
    result = run(world)
    assert (result["status"], result.get("reason")) == ("skipped", "not_in_triage")
    assert waits == [""]
    assert "Waiting for a free slot" not in bodies(world)
    assert world.kv[SLOTS]["queue"] == []
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}


def test_pixi_working_stays_off_while_a_new_issue_waits_for_its_first_slot():
    # The same help request, opened while the new issue waits for its first
    # slot: the run has not started, so pixi-working does not go on when the
    # gate ends. The issue waits on as a new issue, without the label.
    world = happy_world()
    busy(world, "a", "b")  # the extra slot is free
    waits: list[str] = []

    def act(w: World, name: str) -> None:
        if name.endswith(":grace.wait:wait"):
            w.slot_store_down = True
        if "slot.wait." in name:
            waits.append(mine(w))
            w.tracker.issue = dataclasses.replace(
                w.tracker.issue, status_kind="started"
            )

    world.on_sleep = act
    world.humans["human"] = [
        resolve_human(lambda w: setattr(w, "slot_store_down", False))
    ]
    result = run(world)
    assert (result["status"], result.get("reason")) == ("skipped", "not_in_triage")
    assert waits == [""]
    assert ("add", labels.WORKING) not in world.tracker.label_events
    assert labels.WORKING not in world.tracker.label_names


def test_a_slot_store_outage_at_another_help_request_asks_a_person():
    world = happy_world()
    world.github.fail_repo_reads = 3  # the repository probe fails for good
    world.gate_timeouts = 1  # the help gate looks again while it waits
    slept = _bound_sleeps(world)
    opened = _watch_help_label(world)
    waiting: list[tuple[str, list[str]]] = []

    def store_dies_at_the_look(w: World) -> None:
        w.slot_store_down = True  # the store fails at the gate's next look

    world.on_gate_timeout = store_dies_at_the_look

    def help_arrives(w: World) -> None:
        assert len(opened) == 2, "the failed renewal stayed quiet"
        assert w.slot_store_down
        assert w.slot_calls == opened[1]  # no slot record call while it waits
        waiting.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        w.slot_store_down = False  # the store is back
        resolve_human()(w)

    world.humans["human"] = [help_arrives]
    assert run(world)["status"] == "merged"

    assert "Technical failure in step “slot.renew”" in waiting[0][0]
    assert labels.NEEDS_HUMAN in waiting[0][1]  # the label stayed on
    assert world.waits == ["human-2", "plan-1", "review-1"]
    assert slept == []  # no quiet retry loop while the store was down
    assert mine(world) == ""


def test_a_tracker_failure_after_a_nested_slot_help_request_waits_quietly():
    # A slot-store help request opened inside another help request; once it
    # is answered the outer request is still open, so a tracker failure there
    # waits quietly and tries again, as before the nested request.
    world = happy_world()
    world.github.fail_repo_reads = 3  # the repository probe fails for good
    world.gate_timeouts = 1  # the help gate looks again while it waits
    world.on_gate_timeout = lambda w: setattr(w, "slot_store_down", True)
    reads = [0]
    label_actor = world.tracker.label_actor

    def flaky(issue, name, *, removed=False):
        if name == labels.NEEDS_HUMAN and removed and not world.slot_store_down:
            reads[0] += 1
            if 2 <= reads[0] <= 4:  # the outer gate's read, with its retries
                raise RuntimeError("tracker is down")
        return label_actor(issue, name, removed=removed)

    world.tracker.label_actor = flaky  # type: ignore[method-assign]

    def help_arrives(w: World) -> None:
        w.slot_store_down = False  # the store is back
        resolve_human()(w)

    world.humans["human"] = [help_arrives, resolve_human()]
    assert run(world)["status"] == "merged"
    assert reads[0] > 4
    assert "Technical failure in step “label.actor" not in bodies(world)
    assert any("retry.label.actor." in name for name in world.sleeps)
    assert world.waits == ["human-2", "plan-1", "review-1"]


def test_a_slot_take_at_the_answer_to_another_help_request_asks_again():
    world = happy_world()
    world.github.fail_repo_reads = 3  # the repository probe fails for good
    world.gate_timeouts = 1  # nobody reacts within the grace period
    slept = _bound_sleeps(world)
    opened = _watch_help_label(world)
    asked: list[tuple[str, list[str]]] = []

    def answer_with_the_store_down(w: World) -> None:
        assert mine(w) == ""  # the grace period gave the slot back
        asked.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        w.slot_store_down = True  # the store fails when the take would run
        resolve_human()(w)

    def store_back(w: World) -> None:
        assert len(opened) == 2, "the failed take behind the help stayed quiet"
        assert w.slot_store_down
        asked.append((w.tracker.bodies()[-1], list(w.tracker.label_names)))
        w.slot_store_down = False  # the store is back
        resolve_human()(w)

    world.humans["human"] = [answer_with_the_store_down, store_back]
    assert run(world)["status"] == "merged"

    failed = "Technical failure in step “slot.take”"
    assert "Technical failure in step “github.repo.acme/api”" in asked[0][0]
    assert failed in asked[1][0]
    assert labels.NEEDS_HUMAN in asked[1][1]  # the label is back
    assert len(opened) == 2  # a slot-store help request
    assert world.waits == ["human-1", "human-2", "plan-1", "review-1"]
    assert slept == []  # no quiet retry loop while the store was down
    assert mine(world) == ""


def test_a_failing_label_change_after_a_help_request_asks_a_person_again():
    # The run loses its slot while the help request is open, so the run takes
    # its slot back when the gate ends. The label goes back on first and the
    # change fails: the run asks a person again instead of waiting quietly,
    # because the flag of the answered failure is reset before the label goes
    # back on.
    world = happy_world()
    world.github.fail_repo_reads = 3  # the repository probe fails for good
    opened = _watch_help_label(world)
    add_label = world.tracker.add_label
    failing = [0]

    def flaky(issue, name):
        if name == labels.WORKING and failing[0] > 0:
            failing[0] -= 1
            raise RuntimeError("tracker is down")
        return add_label(issue, name)

    world.tracker.add_label = flaky

    def help_arrives(w: World) -> None:
        del w.kv[SLOTS]["holders"][ME]  # the slot is gone while it waits
        failing[0] = 3  # the label goes back on and the change fails
        resolve_human()(w)

    world.humans["human"] = [help_arrives, resolve_human()]
    assert run(world)["status"] == "merged"
    assert len(opened) == 2  # the failing label change asked a person again
    assert "Technical failure in step “label.add.pixi-working”" in bodies(world)
    assert ("add", labels.WORKING) in world.tracker.label_events


STATE = f"linear:{ME}"


class StateRecordingContext(FakeContext):
    """Records every save of the issue's state, in order."""

    def __init__(self, world: World) -> None:
        super().__init__(world)
        self.saved: list[dict[str, Any]] = []

    async def kv_put(self, key: str, value: Any, **kwargs: Any) -> bool:
        ok = await super().kv_put(key, value, **kwargs)
        if ok and key == STATE:
            # A deep copy: the engine keeps mutating its open gate in place.
            self.saved.append(copy.deepcopy(value))
        return ok


def _store_dies_at_the_plan_look(
    world: World, outer: list[dict[str, Any]] | None = None
) -> None:
    """The plan gate's next look meets a dead slot store."""

    def act(w: World) -> None:
        if outer is not None:
            outer.append(copy.deepcopy(w.kv[STATE]["open_gate"]))
        w.slot_store_down = True

    world.on_gate_timeout = act


def test_a_run_stopped_during_the_slot_help_writes_no_state_after_the_newer_run():
    world = happy_world()
    world.gate_timeouts = 1  # the plan gate looks again and the store is dead
    _store_dies_at_the_plan_look(world)
    written: list[int] = []

    def newer_run(w: World) -> None:
        # The help request for the slot store is open; meanwhile the issue
        # entered Triage again and a newer run left its marker.
        assert labels.NEEDS_HUMAN in w.tracker.label_names
        w.tracker.comments.append(
            TrackerComment(
                id="newer",
                body="A newer run took the issue.\n\n`mi-issue-forge-run:run-0002`",
                author="pixi",
                from_workflow=True,
                created_at=w.clock.now(),
            )
        )
        written.append(len(w.kv_puts))

    world.humans["human"] = [newer_run]
    result = run(world)

    assert result == {
        "status": "stopped",
        "reason": "superseded",
        "issue_id": ME,
    }
    assert written, "the newer run marker showed up outside the help request"
    # The stopped run leaves the newer run's state alone: the last save before
    # the marker is the help request's own, and nothing follows it.
    assert world.kv_puts[written[0] :] == []


def test_a_nested_slot_help_request_restores_the_outer_gate_in_the_saved_state():
    world = happy_world()
    world.gate_timeouts = 1  # the plan gate looks again and the store is dead
    ctx = StateRecordingContext(world)
    outer: list[dict[str, Any]] = []
    answered: list[int] = []
    _store_dies_at_the_plan_look(world, outer)

    def help_arrives(w: World) -> None:
        assert labels.NEEDS_HUMAN in w.tracker.label_names
        w.slot_store_down = False  # the store is back
        resolve_human()(w)  # the person answers the nested request
        answered.append(len(ctx.saved))

    world.humans["human"] = [help_arrives]
    assert run(world, ctx=ctx)["status"] == "merged"

    assert answered, "the nested help request never ended"
    mark = answered[0]
    assert outer[0]["kind"] == "plan"
    # The request's own end saves no gate; the save right after it puts the
    # outer plan gate back, so a resume in between still waits there.
    assert ctx.saved[mark]["open_gate"] is None
    assert ctx.saved[mark + 1]["phase"] == "plan_gate"
    assert ctx.saved[mark + 1]["open_gate"] == outer[0]
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    assert world.slot_store_down is False


# ---------------------------------------------------------------- priority


def priority_entry(issue: str, when: float = 1.0) -> dict:
    return {
        "issue": issue,
        "key": issue.upper(),
        "owner": f"task-{issue}",
        "since": 0,
        "returning": False,
        "priority": when,
    }


def test_a_priority_issue_skips_the_grace_period():
    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)
    assert run(world)["status"] == "merged"
    assert not any(":grace" in s for s in world.sleeps)
    assert world.priority_waits == []
    # pixi-priority is a person's label: the start leaves it on.
    assert labels.PRIORITY in world.tracker.label_names


def test_an_unreadable_issue_at_the_start_waits_out_the_grace_period():
    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)
    read = world.tracker.get_issue
    calls = [0]

    def flaky(issue_id: str) -> TrackerIssue:
        calls[0] += 1
        if calls[0] <= 3:  # the call and both in-process retries
            raise RuntimeError("Linear is down")
        return read(issue_id)

    world.tracker.get_issue = flaky  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    # Read as "no label": the grace period runs (the label still counts for
    # the slot later).
    assert any(s.endswith(":grace.wait:wait") for s in world.priority_waits)


def test_pixi_priority_added_during_the_grace_period_ends_it():
    world = happy_world()
    start = world.now

    def added(w: World, name: str) -> bool:
        w.tracker.human_add(labels.PRIORITY)
        return True

    world.priority_doorbell = added
    times: list[float] = []
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        times.append(world.now)
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert world.priority_waits and world.priority_waits[0].endswith(":grace.wait:wait")
    assert times[0] - start < CFG.grace_seconds  # no full grace period


@pytest.mark.parametrize("entered", ["now", "unknown", "long ago", "200 s ago"])
def test_a_pixi_priority_an_app_added_does_not_end_the_grace_period(entered: str):
    # linearbot rings the priority doorbell for any pixi-priority; only a
    # person's label counts, so the run waits out the rest of the grace period
    # (counted from the Triage entry; without one, the whole period again).
    world = happy_world()
    start = world.now
    key = {
        "now": stamp(start),
        "unknown": "",
        "long ago": stamp(start - 2 * CFG.grace_seconds),
        "200 s ago": stamp(start - 200),
    }[entered]
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, triage_entered_at=key
    )

    def added_by_an_app(w: World, name: str) -> bool:
        w.tracker.bot_add(labels.PRIORITY)
        return True

    world.priority_doorbell = added_by_an_app
    times: list[float] = []
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        times.append(world.now)
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    assert run(world, CFG, None, triage_key=key)["status"] == "merged"
    rest = [n for n in world.sleeps if n.endswith("grace.rest")]
    if entered == "long ago":
        # The grace period is over already: no rest to wait.
        assert rest == []
    elif entered == "200 s ago":
        # Only what is left of the period counted from the Triage entry.
        assert times[0] - start == CFG.grace_seconds - 200
        assert len(rest) == 1
    else:
        assert times[0] - start >= CFG.grace_seconds
        assert len(rest) == 1


def test_after_the_doorbell_rang_the_run_sleeps_between_slot_tries():
    # pixi-priority was added in the grace period and removed again: the run
    # no longer has priority, and the doorbell, which stays rung, is not
    # waited for again.
    world = happy_world()
    busy(world, "a", "b", extra="c")
    world.priority_doorbell = lambda w, name: True
    free_on(world, "a")
    assert run(world)["status"] == "merged"
    slot_waits = [n for n in world.sleeps if "slot.wait." in n]
    assert len(slot_waits) == 1 and "priority" not in slot_waits[0]
    assert len(world.priority_waits) == 1  # the grace period only


def test_the_holder_entry_says_whether_an_agent_works_on_the_issue():
    # In an agent turn, also while it waits out a model provider error: no
    # agent-free moment. Waiting for CI: no agent works. A help request
    # inside the CI wait: a person's step, then back to work.
    world = happy_world()
    marks: list[tuple[str, object]] = []
    failures = [3]  # the call and both in-process retries
    read = world.github.check_runs

    def flaky(full_name: str, sha: str) -> list:
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("GitHub is down")
        return read(full_name, sha)

    world.github.check_runs = flaky  # type: ignore[method-assign]
    implement = DEFAULTS["implement"]
    overloaded = [True]

    def busy_provider(w: World, text: str, kwargs: dict):
        marks.append(("turn", w.kv[SLOTS]["holders"][ME].get("boundary")))
        if overloaded[0]:
            overloaded[0] = False
            return OVERLOADED
        return implement(w, text, kwargs)

    world.responses["implement"] = [busy_provider]

    def look(w: World, name: str) -> None:
        where = (w.kv.get(SLOTS) or {}).get("holders", {}).get(ME, {}).get("boundary")
        if ":ci." in name:
            marks.append(("ci", where))
        if ":provider." in name:
            marks.append(("provider", where))

    world.on_sleep = look
    at_help: list[object] = []
    world.humans["human"] = [
        resolve_human(
            lambda w: at_help.append(w.kv[SLOTS]["holders"].get(ME, {}).get("boundary"))
        )
    ]
    assert run(world)["status"] == "merged"
    assert at_help == [slots.PERSON]
    assert ("provider", False) in marks and ("turn", False) in marks
    assert {where for kind, where in marks if kind == "ci"} == {slots.WORK}


def test_a_holder_waiting_for_the_merge_state_gives_its_slot_to_a_priority_issue():
    # No agent works while the run waits for GitHub's mergeable state: a
    # priority issue with no free slot takes the slot, and the run waits for
    # the next one before it merges.
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["unknown", "clean"]
    taken = [False]

    def merge_wait(w: World, name: str) -> None:
        if ":merge.wait." in name:
            w.github.advance_mergeable("acme/api")
        if ":merge.wait." in name and not taken[0]:
            taken[0] = True
            record = w.kv[SLOTS]
            assert record["holders"][ME]["boundary"] == slots.WORK
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            w.kv[SLOTS], kind = slots.take(
                record,
                issue_id="p",
                key="P",
                owner="task-p",
                returning=False,
                now=w.now,
                regular=CFG.regular_slots,
                extra=CFG.extra_slots,
                priority=1.0,
            )
            assert kind == "regular"
        if "slot.wait." in name and "p" in w.kv[SLOTS]["holders"]:
            del w.kv[SLOTS]["holders"]["p"]

    world.on_sleep = merge_wait
    assert run(world)["status"] == "merged"
    assert taken[0]
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_a_new_priority_issue_takes_the_extra_slot():
    world = happy_world()
    busy(world, "a", "b")
    world.tracker.human_add(labels.PRIORITY)
    kinds: list[str] = []
    agent = world.agent

    def seen(text: str, kwargs: dict) -> dict:
        kinds.append(mine(world))
        return agent(text, kwargs)

    world.agent = seen  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert kinds[0] == "extra"
    assert not any("slot.wait." in n for n in world.sleeps)


def test_a_priority_issue_takes_the_slot_of_the_latest_started_holder_no_agent_works_on():
    # a waits at a gate, b waits for CI (no agent on either), c's agent works:
    # the priority issue takes the slot of the one that started later (b),
    # never c's.
    world = happy_world()
    busy(world, "a", "b", extra="c")
    world.kv[SLOTS]["holders"]["a"].update(boundary=slots.PERSON, born=1)
    world.kv[SLOTS]["holders"]["b"].update(boundary=slots.WORK, born=2)
    world.tracker.human_add(labels.PRIORITY)
    taken: list[dict] = []
    agent = world.agent

    def seen(text: str, kwargs: dict) -> dict:
        if not taken:
            taken.append(copy.deepcopy(world.kv[SLOTS]))
        return agent(text, kwargs)

    world.agent = seen  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    record = taken[0]
    assert set(record["holders"]) == {"a", "c", ME}
    assert record["holders"][ME]["priority"] is not None
    # b was working: it queues at once, first among issues without the label.
    assert [(e["issue"], e["yielded"]) for e in record["queue"]] == [("b", True)]
    assert set(record["yielded"]) == {"b"}


def test_a_waiting_priority_issue_starts_at_once_when_a_holder_rings_its_bell():
    world = happy_world()
    busy(world, "a", "b", extra="c")  # every holder runs an agent turn
    world.tracker.human_add(labels.PRIORITY)
    started: list[float] = []

    def a_finishes_its_turn(w: World, bell: str) -> None:
        if len(w.bell_waits) == 2 and bell not in w.emitted:
            # a's agent turn ends: it hands its slot over and rings.
            w.kv[SLOTS], (status, rung) = slots.boundary(
                w.kv[SLOTS],
                "a",
                "task-a",
                w.now,
                at=slots.WORK,
                regular=CFG.regular_slots,
                extra=CFG.extra_slots,
            )
            assert (status, rung) == (slots.YIELDED, bell)
            started.append(w.now)
            w.emitted.append(rung)

    world.on_bell_wait = a_finishes_its_turn
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        started.append(world.now)
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert len(world.bell_waits) == 2
    # The second wait ended at the ring, not after a poll interval.
    assert started[1] - started[0] < CFG.slot_poll_seconds
    assert [n for n in world.sleeps if "slot.wait.bell" in n] == [world.bell_waits[0]]


def test_a_slot_handed_to_a_waiter_that_stops_waiting_is_freed():
    # A holder hands its slot to the waiting priority issue, but before the
    # waiter takes it the issue leaves Triage: the run ends and must not keep
    # the slot it was given while its run remains active.
    world = happy_world()
    busy(world, "a", "b", extra="c")  # every holder runs an agent turn
    world.tracker.human_add(labels.PRIORITY)

    def a_hands_over_then_the_issue_leaves(w: World, bell: str) -> None:
        if bell in w.emitted:
            return
        w.kv[SLOTS], (status, rung) = slots.boundary(
            w.kv[SLOTS],
            "a",
            "task-a",
            w.now,
            at=slots.WORK,
            regular=CFG.regular_slots,
            extra=CFG.extra_slots,
        )
        assert (status, rung) == (slots.YIELDED, bell)
        assert ME in w.kv[SLOTS]["holders"]
        w.emitted.append(rung)
        w.tracker.issue = dataclasses.replace(w.tracker.issue, status_kind="backlog")

    world.on_bell_wait = a_hands_over_then_the_issue_leaves
    result = run(world, CFG, None, triage_key="2026-01-01T00:00:00.000Z")
    assert result["reason"] == "not_in_triage"
    assert ME not in world.kv[SLOTS]["holders"]
    assert [e["issue"] for e in world.kv[SLOTS]["queue"]] == ["a"]


def test_a_holder_that_hands_its_slot_over_rings_the_bell_and_waits_for_the_next():
    world = happy_world()
    queued = [False]
    implement = DEFAULTS["implement"]

    def queue_priority(w: World, text: str, kwargs: dict):
        if not queued[0]:
            queued[0] = True
            record = w.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            entry = priority_entry("p")
            entry["bell"] = "bell-p"
            record["queue"].append(entry)
        return implement(w, text, kwargs)

    world.responses["implement"] = [queue_priority]
    free_on(world, "p")
    assert run(world)["status"] == "merged"
    assert world.emitted == ["bell-p"]
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_without_the_hosts_event_call_the_handover_only_logs_it():
    world = happy_world()
    queued = [False]
    implement = DEFAULTS["implement"]

    def queue_priority(w: World, text: str, kwargs: dict):
        if not queued[0]:
            queued[0] = True
            record = w.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            entry = priority_entry("p")
            entry["bell"] = "bell-p"
            record["queue"].append(entry)
        return implement(w, text, kwargs)

    world.responses["implement"] = [queue_priority]
    free_on(world, "p")
    ctx = FakeContext(world)
    ctx.emit_event = None  # type: ignore[assignment,method-assign]
    assert run(world, ctx=ctx)["status"] == "merged"
    assert world.emitted == []
    assert any(e["event"] == "mi_issue_forge_bell_unavailable" for e in ctx.logs)


def test_a_failed_ring_is_logged_and_the_run_goes_on():
    world = happy_world()
    queued = [False]
    implement = DEFAULTS["implement"]

    def queue_priority(w: World, text: str, kwargs: dict):
        if not queued[0]:
            queued[0] = True
            record = w.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            entry = priority_entry("p")
            entry["bell"] = "bell-p"
            record["queue"].append(entry)
        return implement(w, text, kwargs)

    world.responses["implement"] = [queue_priority]
    free_on(world, "p")
    ctx = FakeContext(world)

    def broken(event_type: str, correlation_id: str, payload: object) -> None:
        raise RuntimeError("events down")

    ctx.emit_event = broken  # type: ignore[method-assign]
    assert run(world, ctx=ctx)["status"] == "merged"
    assert any(e["event"] == "mi_issue_forge_bell_failed" for e in ctx.logs)


def test_a_priority_holder_gives_way_to_an_issue_whose_label_came_earlier():
    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)  # this issue's label: now
    queued = [False]
    implement = DEFAULTS["implement"]

    def earlier_priority(w: World, text: str, kwargs: dict):
        if not queued[0]:
            queued[0] = True
            record = w.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            entry = priority_entry("p", when=1.0)  # its label came first
            entry["bell"] = "bell-p"
            record["queue"].append(entry)
        return implement(w, text, kwargs)

    world.responses["implement"] = [earlier_priority]
    free_on(world, "p")
    assert run(world)["status"] == "merged"
    assert world.emitted == ["bell-p"]


def test_a_priority_holder_keeps_its_slot_before_an_issue_whose_label_came_later():
    world = happy_world()
    world.tracker.human_add(labels.PRIORITY)
    queued = [False]
    implement = DEFAULTS["implement"]

    def later_priority(w: World, text: str, kwargs: dict):
        if not queued[0]:
            queued[0] = True
            record = w.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            record["queue"].append(priority_entry("p", when=FAR))
        return implement(w, text, kwargs)

    world.responses["implement"] = [later_priority]
    assert run(world)["status"] == "merged"
    assert world.emitted == [] and "Waiting for a free slot" not in bodies(world)


def test_a_holders_label_counts_from_when_a_person_added_it():
    # b took its slot without the label; a person added it before this
    # issue's label. This priority issue leaves b alone and takes c's slot,
    # also though the slot record still says b has no label.
    world = happy_world()
    world.now = 1_000_000.0
    busy(world, "a", "b", extra="c")
    for issue in ("b", "c"):
        world.kv[SLOTS]["holders"][issue].update(boundary=slots.WORK, born=5)
    world.kv[SLOTS]["holders"]["b"]["born"] = 9  # b started later than c
    world.tracker.other_issues.update(
        a=other_issue("a"),
        b=other_issue("b", labels=(labels.PRIORITY,)),
        c=other_issue("c"),
    )
    world.tracker.other_actors[("b", labels.PRIORITY)] = LabelActor(
        added=True, by_human=True, actor_name="Ada", added_at=stamp(10)
    )
    # c's label was added by an app: it does not count.
    world.tracker.other_issues["c"] = other_issue("c", labels=(labels.PRIORITY,))
    world.tracker.other_actors[("c", labels.PRIORITY)] = LabelActor(
        added=True, by_human=False, actor_name="bot", added_at=stamp(1)
    )
    world.tracker.human_add(labels.PRIORITY)  # this issue's label: now
    # Every holder is busy at first, so the run reads the holders' labels.
    for issue in ("b", "c"):
        world.kv[SLOTS]["holders"][issue]["boundary"] = False

    def turns_end(w: World, bell: str) -> None:
        for issue in ("b", "c"):
            if issue in w.kv[SLOTS]["holders"]:
                w.kv[SLOTS]["holders"][issue]["boundary"] = slots.WORK

    world.on_bell_wait = turns_end
    taken: list[dict] = []
    agent = world.agent

    def seen(text: str, kwargs: dict) -> dict:
        if not taken:
            taken.append(copy.deepcopy(world.kv[SLOTS]))
        return agent(text, kwargs)

    world.agent = seen  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert set(taken[0]["holders"]) == {"a", "b", ME}
    assert taken[0]["holders"]["b"]["priority"] == 10.0


def test_a_pixi_priority_an_app_added_does_not_count():
    world = happy_world()
    world.tracker.bot_add(labels.PRIORITY)
    seen: list[object] = []
    agent = world.agent

    def first(text: str, kwargs: dict) -> dict:
        if not seen:
            seen.append(world.kv[SLOTS]["holders"][ME]["priority"])
        return agent(text, kwargs)

    world.agent = first  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    # The grace period ran in full, and the slot counts as one without it.
    assert any(s.endswith(":grace.wait:wait") for s in world.priority_waits)
    assert any(":grace.wait" in s for s in world.sleeps)
    assert seen == [None]


def test_a_priority_issue_takes_the_slot_of_a_run_waiting_at_a_gate():
    # The run keeps its slot at the gate for the grace period; meanwhile a
    # priority issue with no free slot takes it, as no agent works on the
    # issue. The run notices at its next look and waits without a slot.
    world = happy_world()
    world.now = _gate_opens_at(9, 40)
    world.gate_timeouts = 1

    def at_timeout(w: World) -> None:
        w.tracker.comments.append(
            TrackerComment(
                id="c-early",
                body="Looking at it now.",
                author="Ada",
                from_workflow=False,
                created_at=stamp(w.now - 300),
            )
        )
        record = w.kv[SLOTS]
        record["holders"].update(a=holder("a"), c=holder("c", "extra"))
        w.kv[SLOTS], kind = slots.take(
            record,
            issue_id="p",
            key="P",
            owner="task-p",
            returning=False,
            now=w.now,
            regular=CFG.regular_slots,
            extra=CFG.extra_slots,
            priority=1.0,
        )
        assert kind == "regular"

    world.on_gate_timeout = at_timeout
    states: list[tuple[str, list]] = []

    def approve(w: World) -> None:
        states.append((mine(w), [e["issue"] for e in w.kv[SLOTS]["queue"]]))
        del w.kv[SLOTS]["holders"]["p"]
        approve_plan(w)

    world.humans["plan"] = [approve]
    assert run(world)["status"] == "merged"
    # No slot while the person decides, and not queued for one: only the
    # decision takes a slot back.
    assert states == [("", [])]


def test_a_priority_issue_queued_during_a_turn_gets_the_slot_when_the_turn_ends():
    world = happy_world()
    plan_turns = [0]
    agent = world.agent

    def queue_priority(text: str, kwargs: dict) -> dict:
        if kwargs["metadata"]["forge_step"] == "plancheck" and not plan_turns[0]:
            plan_turns[0] = 1
            record = world.kv[SLOTS]
            record["holders"].update(a=holder("a"), c=holder("c", "extra"))
            record["queue"].append(priority_entry("p"))
        return agent(text, kwargs)

    world.agent = queue_priority  # type: ignore[method-assign]
    at_gate: list[str] = []
    world.humans["plan"] = [lambda w: (at_gate.append(mine(w)), approve_plan(w))]
    free_on(world, "p")
    assert run(world)["status"] == "merged"
    # The plan check's turn ended: the slot went to p at once, and the run
    # waited for the next free one before it posted the plan.
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1
    assert at_gate == ["regular"]
