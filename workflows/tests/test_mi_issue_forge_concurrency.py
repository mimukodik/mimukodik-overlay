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
from test_mi_issue_forge_engine import CFG, bodies, happy_world, make_engine, run
from test_mi_issue_forge_resume import ResumeContext, resume, stop, stopped_run

from workflows.mi_issue_forge import labels, slots
from workflows.mi_issue_forge.tracker import TrackerComment, TrackerIssue

SLOTS = "slots:linear"
ME = "issue-uuid-1"
FAR = 10**12


def holder(issue: str, kind: str = "regular", until: float = FAR) -> dict:
    return {
        "kind": kind,
        "key": issue.upper(),
        "owner": f"task-{issue}",
        "since": 0,
        "until": until,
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
    world = happy_world()
    busy(world, "a", "b")
    world.kv[SLOTS]["holders"]["b"]["until"] = 0  # a dead run's lease ran out
    world.tracker.other_issues["a"] = other_issue("a")
    assert run(world)["status"] == "merged"
    assert not any("slot.wait." in n for n in world.sleeps)

    for a, b in (
        (
            other_issue("a", status_kind="completed"),
            other_issue("b", labels=(labels.SKIP,)),
        ),
        (other_issue("a"), other_issue("b", status_kind="canceled")),
    ):
        world = happy_world()
        busy(world, "a", "b")
        world.tracker.other_issues.update(a=a, b=b)
        assert run(world)["status"] == "merged"
        assert sum("slot.wait." in n for n in world.sleeps) == 1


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


def test_a_comment_after_the_slot_went_takes_it_back_while_the_gate_still_waits():
    world = happy_world()
    world.gate_timeouts = 2
    world.on_gate_timeout = lambda w: (
        w.tracker.human_comment("One question first.") if w.gate_timeouts == 0 else None
    )
    states: list[tuple[str, object]] = []
    world.humans["plan"] = [
        lambda w: (
            states.append((mine(w), w.kv[SLOTS]["holders"][ME].get("boundary"))),
            approve_plan(w),
        )
    ]
    assert run(world)["status"] == "merged"
    # The comment brought the slot back; the run still waits for a person,
    # so a priority issue may take that slot.
    assert states == [("regular", slots.PERSON)]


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


# ------------------------------------------------------------------ leases


def test_a_long_run_renews_its_lease_and_takes_a_lost_slot_back():
    world = happy_world()
    untils: list[float] = []
    agent = world.agent

    def slow(text: str, kwargs: dict) -> dict:
        entry = world.kv[SLOTS]["holders"].get(ME)
        untils.append(entry["until"] if entry else 0)
        if len(untils) == 3:
            del world.kv[SLOTS]["holders"][ME]  # pruned by another run
        world.now += 3000  # every turn takes long
        return agent(text, kwargs)

    world.agent = slow  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert untils[0] < untils[1]  # renewed before the next turn
    assert untils[3] > untils[2]  # taken back after it was lost
    assert mine(world) == ""


def test_every_agent_turn_starts_with_a_full_lease():
    # A turn may run for the whole agent turn limit, so the lease is renewed
    # in full before each one, also before a turn that goes on after a
    # provider error.
    world = happy_world()
    lease = CFG.agent_max_duration_ms / 1000 + 1800
    left: list[float] = []
    agent = world.agent
    calls = [0]

    def turn(text: str, kwargs: dict) -> dict:
        left.append(world.kv[SLOTS]["holders"][ME]["until"] - world.now)
        world.now += 100
        calls[0] += 1
        if calls[0] == 2:
            raise TurnError("API Error: 529 overloaded")
        return agent(text, kwargs)

    world.agent = turn  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    assert len(left) > 3
    assert set(left) == {lease}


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
        if not name.startswith(("state.", "working.", "help.", "slot.", "priority."))
        and not name.endswith(":wait")
    ]
    assert numbers == list(range(1, len(numbers) + 1))
    assert any(n.startswith("slot.take.") for n in ctx.step_names)


# ---------------------------------------------------------------- stops


def test_pixi_skip_gives_the_slot_back():
    world = happy_world()
    world.humans["plan"] = [lambda w: w.tracker.human_add(labels.SKIP)]
    assert run(world)["status"] == "stopped"
    assert mine(world) == ""


def test_a_failing_slot_release_at_a_pixi_skip_stop_still_returns_it():
    world = happy_world()

    def skip_and_break_the_store(w: World) -> None:
        w.tracker.human_add(labels.SKIP)
        w.slot_conflicts = 60  # every write of the slot record is refused

    world.humans["plan"] = [skip_and_break_the_store]
    context = FakeContext(world)
    result = run(world, CFG, context)
    assert (result["status"], result["reason"]) == ("stopped", "pixi_skip")
    assert bodies(world).count("⏹️ Stopped because of the") == 1
    assert [log["event"] for log in context.logs] == ["mi_issue_forge_slot_step_failed"]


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
        engine = make_engine(world, CFG, ResumeContext(world))
        engine.trigger = "mode-resume"
        engine.resume_task = "task-0001-abcd"
        result = asyncio.run(engine.run())
        assert result["reason"] == ("finished" if finish else "pixi_skip")


def test_an_issue_waiting_for_a_slot_mid_run_stops_when_skipped_or_closed():
    for change, reason in (
        ({"labels": (labels.SKIP,)}, "pixi_skip"),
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
        result = run(world)
        assert (result["status"], result["reason"]) == ("stopped", reason)
        assert world.kv[SLOTS]["queue"] == []  # it no longer blocks new issues
        assert f"linear:{ME}" not in world.kv  # its saved state is gone


def person_closes(world: World, kind: str = "completed") -> None:
    """A person moves the issue to a done state: a human status change, which
    the fake reports as the newest human activity."""
    world.tracker.human_label_times.append(world.tracker.clock.peek())
    world.tracker.issue = dataclasses.replace(world.tracker.issue, status_kind=kind)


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


def test_a_closed_issue_stops_a_run_queued_at_a_gate():
    world = happy_world()
    world.gate_timeouts = 3
    timeouts = [0]

    def at_timeout(w: World) -> None:
        timeouts[0] += 1
        if timeouts[0] == 2:
            busy(w, "a", "b", extra="c")
            w.tracker.human_comment("Still thinking about it.")
        if timeouts[0] == 3:
            del w.kv[SLOTS]["holders"]["c"]  # a slot is free when it closes
            person_closes(w, "canceled")

    world.on_gate_timeout = at_timeout
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert [e["issue"] for e in world.kv[SLOTS]["queue"]] == []
    assert set(world.kv[SLOTS]["holders"]) == {"a", "b"}
    assert mine(world) == ""  # the closing status change took no slot
    assert f"linear:{ME}" not in world.kv


def test_a_comment_while_every_slot_is_taken_queues_the_issue_at_the_gate():
    world = happy_world()
    world.gate_timeouts = 4
    timeouts = [0]

    def at_timeout(w: World) -> None:
        timeouts[0] += 1
        if timeouts[0] == 2:
            busy(w, "a", "b", extra="c")
            w.tracker.human_comment("Still thinking about it.")
        if timeouts[0] == 4:
            del w.kv[SLOTS]["holders"]["c"]

    world.on_gate_timeout = at_timeout
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert states == ["extra"]
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_an_issue_queued_at_a_gate_frees_the_slot_of_a_closed_issue():
    world = happy_world()
    world.gate_timeouts = 3
    timeouts = [0]

    def at_timeout(w: World) -> None:
        timeouts[0] += 1
        if timeouts[0] == 2:
            busy(w, "a", "b", extra="c")
            w.tracker.human_comment("Still thinking about it.")
            w.tracker.other_issues["c"] = other_issue("c", status_kind="canceled")

    world.on_gate_timeout = at_timeout
    states: list[str] = []
    world.humans["plan"] = [lambda w: (states.append(mine(w)), approve_plan(w))]
    assert run(world)["status"] == "merged"
    assert states == ["extra"]  # c's run is gone; its slot freed while queued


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


def test_a_slot_store_outage_at_the_next_renewal_asks_a_person():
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
        assert opened, "the failed renewal never asked for help"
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
    assert later[0].startswith("🛠️ **Implementation**")
    assert "Technical failure in step “slot.renew”" in later[1]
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
        "until": FAR,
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


def test_a_help_request_inside_a_ci_wait_keeps_the_ci_mark_when_it_ends():
    world = happy_world()
    marks: list[object] = []
    failures = [3]  # the call and both in-process retries
    read = world.github.check_runs

    def flaky(full_name: str, sha: str) -> list:
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("GitHub is down")
        return read(full_name, sha)

    world.github.check_runs = flaky  # type: ignore[method-assign]

    def ci_mark(w: World, name: str) -> None:
        if ":ci." in name:
            marks.append(w.kv[SLOTS]["holders"][ME].get("boundary"))

    world.on_sleep = ci_mark
    at_help: list[object] = []
    world.humans["human"] = [
        resolve_human(
            lambda w: at_help.append(w.kv[SLOTS]["holders"].get(ME, {}).get("boundary"))
        )
    ]
    assert run(world)["status"] == "merged"
    assert at_help == [slots.PERSON]  # the help request is a person's step
    assert marks and set(marks) == {slots.CI}  # back to the CI wait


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


def test_a_priority_issue_takes_the_slot_of_the_latest_holder_at_a_boundary():
    world = happy_world()
    busy(world, "a", "b", extra="c")
    world.kv[SLOTS]["holders"]["a"].update(boundary=slots.PERSON, since=1)
    world.kv[SLOTS]["holders"]["b"].update(boundary=slots.CI, since=2)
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
    assert record["holders"][ME]["priority"] is True
    # b waits for CI: it queues at once, first among issues without the label.
    assert [(e["issue"], e["yielded"]) for e in record["queue"]] == [("b", True)]
    assert set(record["yielded"]) == {"b"}


def test_a_priority_issue_waits_for_the_first_holder_to_reach_a_boundary():
    world = happy_world()
    busy(world, "a", "b", extra="c")  # every holder runs an agent turn
    world.tracker.human_add(labels.PRIORITY)
    waits: list[str] = []

    def a_reaches_ci(w: World, name: str) -> None:
        if "slot.wait." in name:
            waits.append(name)
            if len(waits) == 2:
                # a's run starts waiting for CI: it hands its slot over.
                w.kv[SLOTS], status = slots.boundary(
                    w.kv[SLOTS],
                    "a",
                    "task-a",
                    w.now,
                    at=slots.CI,
                    regular=CFG.regular_slots,
                    extra=CFG.extra_slots,
                    lease=FAR,
                    queue_lease=FAR,
                )
                assert status == slots.YIELDED

    world.on_sleep = a_reaches_ci
    assert run(world)["status"] == "merged"
    assert len(waits) == 2
    queue = world.kv[SLOTS]["queue"]
    assert [(e["issue"], e.get("yielded")) for e in queue] == [("a", True)]


def test_a_run_that_gave_its_slot_to_a_priority_issue_waits_for_the_next_one():
    world = happy_world()
    taken = [False]

    def priority_takes_it(w: World, name: str) -> None:
        # While this issue waits for CI (a step boundary), a priority issue
        # with no free slot takes its slot.
        if ":ci." in name and not taken[0]:
            taken[0] = True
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
                lease=FAR,
                queue_lease=FAR,
                priority=1.0,
            )
            assert kind == "regular"
        if "slot.wait." in name and taken[0] and "p" in w.kv[SLOTS]["holders"]:
            del w.kv[SLOTS]["holders"]["p"]  # the priority issue is done

    world.ci_events = False
    world.on_sleep = priority_takes_it
    assert run(world)["status"] == "merged"
    assert taken[0]
    assert bodies(world).count("⏳ **Waiting for a free slot.**") == 1


def test_a_priority_issue_takes_the_slot_of_a_run_waiting_at_a_gate():
    # The run keeps its slot at the gate for the grace period; meanwhile a
    # priority issue with no free slot takes it, as the run is at a step
    # boundary. The run notices at its next renewal and waits without a slot.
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
            lease=FAR,
            queue_lease=FAR,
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
    # No slot while the person decides; its yielded queue entry keeps its
    # place for when the decision comes.
    assert states == [("", [ME])]


def test_at_a_gate_a_run_gives_its_slot_to_a_waiting_priority_issue_at_once():
    world = happy_world()

    def queue_priority(w: World) -> None:
        record = w.kv[SLOTS]
        record["holders"]["a"] = holder("a")
        record["holders"]["c"] = holder("c", "extra")
        record["queue"].append(priority_entry("p"))

    plan_turns = [0]
    agent = world.agent

    def before_gate(text: str, kwargs: dict) -> dict:
        if kwargs["metadata"]["forge_step"] == "plancheck" and not plan_turns[0]:
            plan_turns[0] = 1
            queue_priority(world)
        return agent(text, kwargs)

    world.agent = before_gate  # type: ignore[method-assign]
    at_gate: list[tuple[str, str]] = []

    def approve(w: World) -> None:
        at_gate.append((mine(w), w.kv[SLOTS]["holders"].get("p", {}).get("kind", "")))
        del w.kv[SLOTS]["holders"]["p"]
        approve_plan(w)

    world.humans["plan"] = [approve]
    assert run(world)["status"] == "merged"
    assert at_gate == [("", "regular")]  # given way at the gate, at once
    assert "Waiting for a free slot" not in bodies(world)
