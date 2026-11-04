"""mi-issue-forge: a run stopped by a mode switch and the run that resumes it.

The first run is stopped where a mode switch would cancel it (a gate wait or
an agent turn raises `Stopped`, a BaseException like the runtime's
cancellation). People may act while nothing runs. The resuming run starts
with the trigger `mode-resume` and a new task id, and continues from the
state the first run saved in the key-value store.
"""

from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    DIAGNOSIS,
    GREEN,
    RED,
    FakeContext,
    World,
    answer,
    approve_plan,
    approve_review,
    change_answer,
    default_plan,
    ids_of,
    push_all,
    repo_entry,
    request_changes,
    resolve_human,
    review_answer,
    review_entry,
    scope_of,
)
from test_mi_issue_forge_engine import (
    AUTO,
    BRANCH,
    CFG,
    _earlier,
    _skipped_cache_finding,
    bodies,
    happy_world,
    make_engine,
    run,
    watch_working,
)

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge.events import RESUME_TRIGGER

KEY = "linear:issue-uuid-1"
NEW_BRANCH = "mi-issue-forge/eng-1-task0002"


class Stopped(BaseException):
    """The run was cancelled (a mode switch stopped it)."""


def stop(world: World) -> None:
    raise Stopped()


def stopper(world: World, text: str, kwargs: dict) -> dict:
    raise Stopped()


class ResumeContext(FakeContext):
    task_id = "task-0002-efgh"
    run_id = "run-0002"


class ThirdContext(FakeContext):
    task_id = "task-0003-ijkl"
    run_id = "run-0003"


def resume(
    world: World,
    cfg=CFG,
    *,
    stopped: str = "task-0001-abcd",
    ctx: FakeContext | None = None,
    owners: Sequence[str] = (),
    stopped_runs: Sequence[str] = (),
) -> dict:
    """A mode-resume run for the task the switch stopped (`owners`: the task ids
    whose saved state it may take over; `stopped_runs`: the stopped runs of the
    whole switch that get a continuation)."""
    engine = make_engine(world, cfg, ctx or ResumeContext(world))
    engine.trigger = RESUME_TRIGGER
    engine.resume_task = stopped
    engine.resume_owners = tuple(owners)
    engine.resume_stopped = tuple(stopped_runs)
    return asyncio.run(engine.run())


def stopped_run(world: World, cfg=CFG) -> None:
    with pytest.raises(Stopped):
        run(world, cfg)


def phase(world: World) -> str:
    return str(world.kv[KEY]["phase"])


def slot_kind(world: World) -> str:
    """The kind of slot the issue holds ("" when it holds none)."""
    holders = (world.kv.get("slots:linear") or {}).get("holders") or {}
    entry = holders.get(world.tracker.issue.id)
    return str(entry["kind"]) if entry else ""


def entries_for_me(world: World) -> int:
    """The slot entries this issue has: as a holder and in the queue."""
    record = world.kv.get("slots:linear") or {}
    holders = record.get("holders") or {}
    queue = record.get("queue") or []
    return int(world.tracker.issue.id in holders) + sum(
        1 for e in queue if e.get("issue") == world.tracker.issue.id
    )


def _slot_holder(issue: str, kind: str = "regular") -> dict:
    """A slot record entry of another run."""
    return {
        "kind": kind,
        "key": issue.upper(),
        "owner": f"task-{issue}",
        "since": 0,
    }


def review_gates(world: World) -> int:
    return sum(
        "mi-issue-forge-gate:task0001abcd:review-" in b
        for b in bodies(world).split("\n\n")
    )


# ----------------------------------------------------------------- saving


@pytest.mark.parametrize("old_state", [False, True])
def test_plan_gate_count_survives_resume_and_old_state_counts_as_one(old_state):
    world = happy_world()
    world.humans["plan"] = [stop]
    cfg = dataclasses.replace(CFG, plan_max_gates=1)
    stopped_run(world, cfg)
    assert world.kv[KEY]["phase_data"]["gate_count"] == 1
    if old_state:
        del world.kv[KEY]["phase_data"]["gate_count"]
    world.tracker.human_add(labels.PLAN_CHANGES)
    result = resume(world, cfg)
    assert (result["status"], result["reason"]) == ("stopped", "plan_gate_limit")
    assert world.roles().count("re_planner") == 0
    assert labels.NEEDS_HUMAN in world.tracker.label_names
    assert KEY not in world.kv


def test_old_plan_gate_count_is_one_below_the_limit():
    world = happy_world()
    world.humans["plan"] = [stop, approve_plan]
    cfg = dataclasses.replace(CFG, plan_max_gates=2)
    stopped_run(world, cfg)
    del world.kv[KEY]["phase_data"]["gate_count"]
    world.tracker.human_comment("Adjust the plan.")
    world.tracker.human_add(labels.PLAN_CHANGES)
    result = resume(world, cfg)
    assert result["status"] == "merged"
    assert world.roles().count("re_planner") == 1


@pytest.mark.parametrize("label_removed", [False, True])
def test_resume_after_plan_gate_limit_comment_does_not_repeat_it(label_removed):
    world = happy_world()
    world.humans["plan"] = [stop]
    cfg = dataclasses.replace(CFG, plan_max_gates=1)
    stopped_run(world, cfg)
    world.tracker.human_add(labels.PLAN_CHANGES)
    world.tracker.comment(world.tracker.issue, M.plan_gate_limit(1))
    if label_removed:
        world.tracker.remove_label(world.tracker.issue, labels.PLAN_CHANGES)
    events_before_resume = len(world.tracker.label_events)
    result = resume(world, cfg)
    assert (result["status"], result["reason"]) == ("stopped", "plan_gate_limit")
    assert world.tracker.bodies().count(M.plan_gate_limit(1)) == 1
    assert (labels.PLAN_CHANGES in world.tracker.label_names) is not label_removed
    assert ("remove", labels.PLAN_CHANGES) not in world.tracker.label_events[events_before_resume:]
    assert labels.NEEDS_HUMAN in world.tracker.label_names
    assert KEY not in world.kv


def test_resume_recognizes_plan_gate_limit_with_changed_tail():
    world = happy_world()
    world.humans["plan"] = [stop]
    cfg = dataclasses.replace(CFG, plan_max_gates=1)
    stopped_run(world, cfg)
    world.tracker.human_add(labels.PLAN_CHANGES)
    recorded = "🛑 **The plan was sent back at all 1 gates.** A different ending."
    world.tracker.comment(world.tracker.issue, recorded)
    result = resume(world, cfg)
    assert (result["status"], result["reason"]) == ("stopped", "plan_gate_limit")
    assert world.tracker.bodies().count(recorded) == 1
    assert M.plan_gate_limit(1) not in world.tracker.bodies()


def test_resume_ignores_plan_gate_limit_comment_before_run_start():
    world = happy_world()
    world.tracker.comment(world.tracker.issue, M.plan_gate_limit(1))
    world.humans["plan"] = [stop]
    cfg = dataclasses.replace(CFG, plan_max_gates=1)
    stopped_run(world, cfg)
    world.tracker.human_add(labels.PLAN_CHANGES)
    result = resume(world, cfg)
    assert (result["status"], result["reason"]) == ("stopped", "plan_gate_limit")
    assert world.tracker.bodies().count(M.plan_gate_limit(1)) == 2


def test_resume_preserves_a_later_plan_gate_count():
    world = happy_world()
    world.humans["plan"] = [request_changes(labels.PLAN_CHANGES, "Adjust it."), stop]
    cfg = dataclasses.replace(CFG, plan_max_gates=2)
    stopped_run(world, cfg)
    assert world.kv[KEY]["phase_data"]["gate_count"] == 2
    world.tracker.human_add(labels.PLAN_CHANGES)
    result = resume(world, cfg)
    assert (result["status"], result["reason"]) == ("stopped", "plan_gate_limit")
    assert world.roles().count("re_planner") == 1
    assert KEY not in world.kv


def test_a_run_saves_its_state_at_each_phase_and_clears_it_when_done():
    world = happy_world()
    assert run(world)["status"] == "merged"
    phases = list(dict.fromkeys(p for _, p in world.kv_puts))
    assert phases == [
        "planning",
        "plan_gate",
        "implementing",
        "loop",
        "review_gate",
        "merging",
    ]
    assert {k for k, _ in world.kv_puts} == {KEY}
    assert KEY not in world.kv


def test_a_failed_save_is_logged_and_the_run_goes_on():
    world = happy_world()
    world.kv_failures = 3  # the save and both in-process retries
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    failed = [e for e in ctx.logs if e["event"] == "mi_issue_forge_state_failed"]
    assert len(failed) == 1
    assert failed[0]["level"] == "error"
    assert failed[0]["fields"]["action"] == "save"
    assert "kv store unavailable" in failed[0]["fields"]["error"]


def test_a_failed_save_is_logged_once_and_not_again_on_a_replay():
    world = happy_world()
    world.kv_failures = 3
    world.humans["review"] = [stop, approve_review]
    ctx = FakeContext(world)
    with pytest.raises(Stopped):
        run(world, CFG, ctx)
    assert [e["event"] for e in ctx.logs] == ["mi_issue_forge_state_failed"]
    replay = FakeContext(world, memo=ctx.memo)

    assert run(world, CFG, replay)["status"] == "merged"

    assert [e for e in replay.logs if e["event"] == "mi_issue_forge_state_failed"] == []


def test_a_resumed_run_goes_on_with_the_pixi_working_label_of_the_stopped_run():
    # The label follows the whole run: the resumed run keeps it on through
    # the implementation and takes it off first at Gate 2.
    world = happy_world()
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    assert labels.WORKING in world.tracker.label_names  # stopped mid-run
    world.tracker.label_events.clear()
    seen: list[bool] = []
    implement = DEFAULTS["implement"]
    world.responses["implement"] = [
        lambda w, t, k: (
            seen.append(labels.WORKING in w.tracker.label_names),
            implement(w, t, k),
        )[1]
    ]
    assert resume(world)["status"] == "merged"
    working = [a for a, n in world.tracker.label_events if n == labels.WORKING]
    assert seen == [True]
    assert working[0] == "remove"
    assert labels.WORKING not in world.tracker.label_names


def test_a_resumed_run_does_not_put_pixi_working_on_before_a_person_stops_it():
    # The first run is stopped with pixi-stop during implementing, so
    # pixi-working is off. A mode switch resumes it from its saved state: the
    # resumed run must not put pixi-working on while pixi-stop is still there.
    world = happy_world()
    added = [False]

    def stop_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        if not added[0]:
            added[0] = True
            w.tracker.human_add(labels.STOP)
        return DEFAULTS["implement"](w, text, kwargs)

    world.responses["implement"] = [stop_meanwhile]
    world.humans["stop"] = [stop]  # the mode switch stops the run there
    stopped_run(world)
    assert labels.STOP in world.tracker.label_names
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    seen: list[tuple[bool, list[tuple[str, str]]]] = []

    def go_on(w: World) -> None:
        seen.append(
            (labels.WORKING in w.tracker.label_names, list(w.tracker.label_events))
        )
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [go_on]
    assert resume(world)["status"] == "merged"
    # While the resumed run waits for the person, pixi-working was not put on.
    assert seen == [(False, [])]


def test_a_run_stopped_at_gate_2_and_resumed_puts_pixi_working_back_on_after_the_gate():
    # A person stops the run at Gate 2 with pixi-stop, so pixi-working comes
    # off, and the mode switch stops the run there. A mode-resume takes the
    # state over and the person approves the gate. The run is past its start,
    # so the label comes back when the gate ends, and not a moment earlier:
    # the gate still waits for its person while the stop label comes off.
    world = happy_world()

    def stop_meanwhile(w: World) -> None:
        w.tracker.human_add(labels.STOP)

    marks: dict[str, int] = {}

    def off(w: World) -> None:
        w.tracker.human_remove(labels.STOP)
        marks["off"] = len(w.tracker.label_events)

    def decide(w: World) -> None:
        marks["decision"] = len(w.tracker.label_events)
        approve_review(w)

    world.humans["review"] = [stop_meanwhile]
    # The mode switch stops the run there; the resumed run waits for the same
    # label, and the person takes it off again.
    world.humans["stop"] = [stop, off]
    stopped_run(world)
    assert phase(world) == "review_gate"
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    world.humans["review"] = [decide]
    assert resume(world)["status"] == "merged"
    # The label came back when the gate ended.
    assert ("add", labels.WORKING) in world.tracker.label_events
    between = world.tracker.label_events[marks["off"] : marks["decision"]]
    assert ("add", labels.WORKING) not in between


def test_a_run_stopped_at_gate_1_and_resumed_puts_pixi_working_back_on_after_the_gate():
    # The same for Gate 1: the stop label comes off while the saved Gate 1
    # still waits, and the gate puts pixi-working back when it is approved.
    world = happy_world()

    def stop_meanwhile(w: World) -> None:
        w.tracker.human_add(labels.STOP)

    marks: dict[str, int] = {}

    def off(w: World) -> None:
        w.tracker.human_remove(labels.STOP)
        marks["off"] = len(w.tracker.label_events)

    def decide(w: World) -> None:
        marks["decision"] = len(w.tracker.label_events)
        approve_plan(w)

    world.humans["plan"] = [stop_meanwhile]
    world.humans["stop"] = [stop, off]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    world.humans["plan"] = [decide]
    assert resume(world)["status"] == "merged"
    assert ("add", labels.WORKING) in world.tracker.label_events
    between = world.tracker.label_events[marks["off"] : marks["decision"]]
    assert ("add", labels.WORKING) not in between


def test_a_help_request_inside_gate_1_leaves_the_label_and_slot_to_the_gate_after_a_resume():
    # A help request opened inside Gate 1 and a mode switch stopped the run
    # there; a person's pixi-stop is on the issue. The resumed run waits the
    # help request out and waits for the label: while the saved Gate 1 still
    # waits, neither the help request's own end nor the stop wait puts
    # pixi-working back or takes a slot. The decision does both.
    world = happy_world()
    world.gate_timeouts = 1  # Gate 1 gives its slot back after the grace
    failures = [0]
    get_issue = world.tracker.get_issue

    def flaky(issue_id: str):
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("tracker is down")
        return get_issue(issue_id)

    def after_release(w: World, name: str, correlation: str) -> None:
        if correlation.endswith(":plan-1") and w.wait_timeouts[-1][1] is None:
            failures[0] = 3
            w.before_wait = None
            w.ring({"kind": "linear_issue", "issue_id": w.tracker.issue.id})

    def stop_here(w: World) -> None:
        w.tracker.human_add(labels.STOP)
        raise Stopped()

    world.before_wait = after_release
    world.tracker.get_issue = flaky  # type: ignore[method-assign]
    world.humans["human"] = [stop_here]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    assert world.kv[KEY]["open_gate"]["kind"] == "human"
    assert labels.STOP in world.tracker.label_names
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    seen: list[tuple[bool, int, bool]] = []

    def decide(w: World) -> None:
        seen.append(
            (
                labels.WORKING in w.tracker.label_names,
                entries_for_me(w),
                ("add", labels.WORKING) in w.tracker.label_events,
            )
        )
        approve_plan(w)

    world.humans["human"] = [resolve_human()]
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    world.humans["plan"] = [decide]
    assert resume(world)["status"] == "merged"
    # No label and no slot entry while the saved Gate 1 waited; the gate put
    # both back when its decision completed.
    assert seen == [(False, 0, False)]
    assert ("add", labels.WORKING) in world.tracker.label_events


def test_a_help_request_inside_gate_1_after_a_resume_takes_no_slot_before_the_decision():
    # The same without a person's pixi-stop: Gate 1 gave its slot back after
    # the grace before the help request opened, so the resumed run waits the
    # help request out with no slot. Its end must not take one: the saved
    # Gate 1 still waits for its person, and its decision takes a slot back.
    world = happy_world()
    world.gate_timeouts = 1  # Gate 1 gives its slot back after the grace
    failures = [0]
    get_issue = world.tracker.get_issue

    def flaky(issue_id: str):
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("tracker is down")
        return get_issue(issue_id)

    def after_release(w: World, name: str, correlation: str) -> None:
        if correlation.endswith(":plan-1") and w.wait_timeouts[-1][1] is None:
            failures[0] = 3
            w.before_wait = None
            w.ring({"kind": "linear_issue", "issue_id": w.tracker.issue.id})

    world.before_wait = after_release
    world.tracker.get_issue = flaky  # type: ignore[method-assign]
    world.humans["human"] = [stop]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    assert world.kv[KEY]["open_gate"]["kind"] == "human"
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    marks: dict[str, int] = {}
    seen: list[tuple[bool, int, bool]] = []

    def helped(w: World) -> None:
        marks["help_end"] = len(w.tracker.label_events)
        resolve_human()(w)

    def decide(w: World) -> None:
        marks["decision"] = len(w.tracker.label_events)
        seen.append(
            (
                labels.WORKING in w.tracker.label_names,
                entries_for_me(w),
                ("add", labels.WORKING) in w.tracker.label_events,
            )
        )
        approve_plan(w)

    world.humans["human"] = [helped]
    world.humans["plan"] = [decide]
    assert resume(world)["status"] == "merged"
    # No label and no slot entry while the saved Gate 1 waited; the gate put
    # both back when its decision completed.
    assert seen == [(False, 0, False)]
    between = world.tracker.label_events[marks["help_end"] : marks["decision"]]
    assert ("add", labels.WORKING) not in between
    assert "Waiting for a free slot" not in bodies(world)
    assert ("add", labels.WORKING) in world.tracker.label_events


def test_a_help_request_inside_gate_2_after_a_resume_takes_no_slot_before_the_decision():
    # The same at Gate 2. Gate 2 gives its slot back after the grace, and a
    # failing read then opens a help request inside it: a mode switch stops
    # the run at that help request. Its heads stay where the review saw them,
    # so the resumed run asks the same Gate 2 again, and the help request's
    # own end must not take a slot before that decision.
    world = happy_world()
    failures = [0]
    get_issue = world.tracker.get_issue

    def flaky(issue_id: str):
        if failures[0] > 0:
            failures[0] -= 1
            raise RuntimeError("tracker is down")
        return get_issue(issue_id)

    def past_the_grace(w: World) -> None:
        w.now += 10**10  # the next look finds the grace period over

    def break_the_next_read(w: World) -> None:
        failures[0] = 3  # the next read fails, also after its retries

    world.tracker.get_issue = flaky  # type: ignore[method-assign]
    world.humans["review"] = [past_the_grace, break_the_next_read]
    world.humans["human"] = [stop]
    stopped_run(world)
    assert phase(world) == "review_gate"
    assert world.kv[KEY]["open_gate"]["kind"] == "human"
    assert slot_kind(world) == ""  # the gate gave its slot back
    assert labels.WORKING not in world.tracker.label_names
    world.tracker.label_events.clear()
    marks: dict[str, int] = {}
    seen: list[tuple[bool, int, bool]] = []

    def helped(w: World) -> None:
        marks["help_end"] = len(w.tracker.label_events)
        resolve_human()(w)

    def decide(w: World) -> None:
        marks["decision"] = len(w.tracker.label_events)
        seen.append(
            (
                labels.WORKING in w.tracker.label_names,
                entries_for_me(w),
                ("add", labels.WORKING) in w.tracker.label_events,
            )
        )
        approve_review(w)

    world.humans["human"] = [helped]
    world.humans["review"] = [decide]
    assert resume(world)["status"] == "merged"
    # No label and no slot entry while the saved Gate 2 waited; the gate put
    # both back when its decision completed.
    assert seen == [(False, 0, False)]
    between = world.tracker.label_events[marks["help_end"] : marks["decision"]]
    assert ("add", labels.WORKING) not in between
    assert "Waiting for a free slot" not in bodies(world)
    assert ("add", labels.WORKING) in world.tracker.label_events


def test_a_resumed_run_of_a_finished_issue_takes_the_stopped_runs_pixi_working_off():
    world = happy_world()
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    assert labels.WORKING in world.tracker.label_names
    world.tracker.issue = dataclasses.replace(
        world.tracker.issue, status_kind="canceled", status_name="Canceled"
    )
    assert resume(world)["reason"] == "finished"
    assert labels.WORKING not in world.tracker.label_names


def test_a_resumed_run_keeps_the_notes_for_the_reviewer():
    from test_mi_issue_forge_engine import noted_world

    world = noted_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    world.github.push("acme/api", BRANCH)  # a new loop and a new Gate 2
    assert resume(world)["status"] == "merged"
    gates = [b for b in world.tracker.bodies() if "Human code review needed" in b]
    assert len(gates) == 2
    assert "Deviation from the plan: kept the old helper" in gates[1]
    assert "From the plan check (minor): name the helper" in gates[1]


def test_a_help_answer_given_while_stopped_reaches_the_resumed_runs_turns():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        DEFAULTS["implement"],
    ]
    world.humans["human"] = [stop]
    stopped_run(world)
    world.tracker.human_comment("Change only the API; the web side is fine.")
    world.tracker.human_remove(labels.NEEDS_HUMAN)
    assert resume(world)["status"] == "merged"
    assert "Change only the API" in world.calls("review")[0]["text"]


def test_a_help_answer_survives_a_stop_after_the_help_request():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: change_answer([repo_entry(r, b, "") for r, b in scope_of(t)]),
        DEFAULTS["implement"],
    ]
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.human_comment("Only the API needs it."))
    ]
    world.responses["review"] = [stopper, DEFAULTS["review"]]
    stopped_run(world)
    assert resume(world)["status"] == "merged"
    assert "Only the API needs it." in world.calls("review")[-1]["text"]


def test_a_resumed_run_still_names_the_missing_ui_verification_at_gate_2():
    from _mi_issue_forge_fakes import recording, ui_verification
    from test_mi_issue_forge_engine import ui_world

    world = ui_world(
        verification=ui_verification(
            [recording("after")],
            missing=[{"what": "before", "reason": "the old page did not load"}],
        )
    )
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    world.github.push("acme/api", BRANCH)  # a new loop and a new Gate 2
    assert resume(world)["status"] == "merged"
    gates = [b for b in world.tracker.bodies() if "Human code review needed" in b]
    assert gates[-1].startswith(
        "⚠️ Missing UI verification: the before recording (the old page did not load)."
    )


def test_a_resumed_run_missing_working_label_asks_for_help():
    world = happy_world()
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {labels.WORKING}
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.WORKING))
    ]
    assert resume(world)["status"] == "merged"
    assert "The label `pixi-working` does not exist in team ENG." in bodies(world)


# ----------------------------------------------------------- resuming at gates


def test_resume_at_gate_2_takes_an_approval_given_while_stopped():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    assert phase(world) == "review_gate"
    world.tracker.human_add(labels.REVIEW_APPROVED)
    turns = len(world.agent_calls)

    result = resume(world)

    assert result["status"] == "merged"
    assert len(world.agent_calls) == turns  # no agent turn, no new gate
    assert review_gates(world) == 1
    assert len(world.github.pulls) == 1
    assert "Pixi is continuing this issue" in bodies(world)
    assert "mi-issue-forge-run:run-0002" in bodies(world)
    assert KEY not in world.kv


def test_resume_at_gate_2_waits_on_the_open_gate_without_posting_it_again():
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    result = resume(world)
    assert result["status"] == "merged"
    assert review_gates(world) == 1
    # The resumed run waits on the gate the first run posted.
    assert world.waits[-1] == "review-1"


def test_a_resumed_gate_without_a_seen_key_counts_a_later_comment_as_new():
    # An older saved gate has no "seen" key: the run did not record the
    # newest activity it handled. The resumed gate starts from the gate
    # comment's time, so a comment written after it is a new reaction: it
    # goes into the saved open gate (it takes no slot, only the decision does).
    world = happy_world()
    world.now = datetime(2026, 1, 1, 9, 40, tzinfo=UTC).timestamp()
    world.gate_timeouts = 1  # the grace period ends; the slot goes
    commented = [0]

    def at_timeout(w: World) -> None:
        commented[0] += 1
        if commented[0] == 1:
            w.tracker.human_comment("Looking at it now.")

    world.on_gate_timeout = at_timeout
    world.humans["plan"] = [stop]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    assert slot_kind(world) == ""
    # An older state kept no seen value in either copy of the open gate.
    del world.kv[KEY]["open_gate"]["seen"]
    del world.kv[KEY]["phase_data"]["decision_gate"]["seen"]

    comment = next(c for c in world.tracker.comments if not c.from_workflow)
    seen: list[tuple[str, str]] = []
    world.humans["plan"] = [
        lambda w: (
            seen.append((slot_kind(w), w.kv[KEY]["open_gate"].get("seen"))),
            approve_plan(w),
        )
    ]
    assert resume(world)["status"] == "merged"
    assert seen == [("", comment.created_at)]  # counted as a new reaction
    assert "Waiting for a free slot" not in bodies(world)


def test_a_push_while_stopped_sends_the_resumed_run_through_ci_and_review_again():
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    world.github.push("acme/api", BRANCH)  # somebody pushed while nothing ran
    world.tracker.human_add(labels.REVIEW_APPROVED)
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    assert [c["role"] for c in world.agent_calls[turns:]] == ["review", "risk"]
    assert review_gates(world) == 1
    assert "mi-issue-forge-gate:task0002efgh:review-1" in bodies(world)


def test_a_push_while_stopped_takes_the_review_ready_label_off_before_ci():
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    assert labels.REVIEW_READY in world.tracker.label_names
    world.github.push("acme/api", BRANCH)  # somebody pushed while nothing ran
    seen: list[bool] = []
    check_runs = world.github.check_runs

    def watched(repo, sha):
        seen.append(labels.REVIEW_READY in world.tracker.label_names)
        return check_runs(repo, sha)

    world.github.check_runs = watched  # type: ignore[method-assign]

    assert resume(world)["status"] == "merged"

    # The resumed run goes back to CI: no Gate 2 waits now.
    assert seen and seen[0] is False


def test_a_resumed_gate_2_whose_head_moved_puts_pixi_working_on_before_ci():
    # A push while the run waited at Gate 2 sends the resumed run back to the
    # loop. The saved Gate 2 is over, so the label goes on before the CI
    # phase, not only at the next agent turn.
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    assert phase(world) == "review_gate"
    # Another run found the stopped run inactive and freed its place.
    del world.kv["slots:linear"]["holders"][world.tracker.issue.id]
    assert slot_kind(world) == ""
    assert labels.WORKING not in world.tracker.label_names
    world.github.push("acme/api", BRANCH)  # somebody pushed while nothing ran
    seen: list[bool] = []
    check_runs = world.github.check_runs

    def watched(repo, sha):
        seen.append(labels.WORKING in world.tracker.label_names)
        return check_runs(repo, sha)

    world.github.check_runs = watched  # type: ignore[method-assign]

    assert resume(world)["status"] == "merged"

    assert seen and seen[0] is True


def test_a_resumed_gate_2_whose_head_moved_puts_pixi_working_on_before_ci_after_a_stop():
    # The same when every slot is taken: the run queues for one, a person's
    # pixi-stop arrives and comes off again. The label goes back on when it
    # comes off (the saved Gate 2 is over), not only at the next agent turn.
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    assert phase(world) == "review_gate"
    # Another run found the stopped run inactive and freed its place.
    del world.kv["slots:linear"]["holders"][world.tracker.issue.id]
    assert slot_kind(world) == ""
    world.github.push("acme/api", BRANCH)  # somebody pushed while nothing ran
    world.kv["slots:linear"] = {
        "holders": {
            "a": _slot_holder("a"),
            "b": _slot_holder("b"),
            "c": _slot_holder("c", "extra"),
        },
        "queue": [],
    }
    from test_mi_issue_forge_concurrency import register_holders

    register_holders(world, "a", "b", "c")
    waits = [0]

    def at_slot_wait(w: World, name: str) -> None:
        if "slot.wait." not in name:
            return
        waits[0] += 1
        if waits[0] == 1:
            w.tracker.human_add(labels.STOP)
        elif waits[0] == 2:
            del w.kv["slots:linear"]["holders"]["a"]  # a slot frees up

    world.on_sleep = at_slot_wait
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    seen: list[bool] = []
    check_runs = world.github.check_runs

    def watched(repo, sha):
        seen.append(labels.WORKING in world.tracker.label_names)
        return check_runs(repo, sha)

    world.github.check_runs = watched  # type: ignore[method-assign]

    assert resume(world)["status"] == "merged"

    assert seen and seen[0] is True


def test_changes_asked_while_stopped_are_made_by_the_resumed_run():
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    world.tracker.human_comment("Use the new icon.")
    world.tracker.human_add(labels.REVIEW_CHANGES)
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    assert world.agent_calls[turns]["role"] == "fix"
    assert "Use the new icon." in world.calls("fix")[0]["text"]


def test_resume_at_gate_1_takes_an_approval_given_while_stopped():
    world = happy_world()
    world.humans["plan"] = [stop]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    world.tracker.human_add(labels.PLAN_APPROVED)
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    roles = [c["role"] for c in world.agent_calls[turns:]]
    assert roles[0] == "implement"
    assert "planner" not in roles and "plan_check" not in roles
    assert NEW_BRANCH in world.calls("implement")[0]["text"]


def test_an_open_question_is_settled_first_and_planning_starts_again():
    world = happy_world()
    asks = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which browsers?"],
    }
    world.responses["planner"] = [asks, lambda w, t, k: default_plan(["acme/api"])]
    world.humans["input"] = [stop]
    stopped_run(world)
    assert phase(world) == "planning"
    assert world.kv[KEY]["open_gate"]["kind"] == "input"
    answer("Safari and Chrome.")(world)
    world.humans["plan"] = [approve_plan]

    assert resume(world)["status"] == "merged"

    assert sum("Which browsers?" in b for b in bodies(world).split("\n\n")) == 1
    assert "Safari and Chrome." in world.calls("planner")[-1]["text"]


def test_a_resumed_question_without_a_comment_asks_for_one_and_waits():
    # The person removed pixi-needs-input while nothing ran, without a
    # comment: the resumed run does not start the step again and ask the same
    # question twice; it asks for the answer in a comment, puts the label
    # back and waits.
    world = happy_world()
    asks = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Which browsers?"],
    }
    world.responses["planner"] = [asks, lambda w, t, k: default_plan(["acme/api"])]
    world.humans["input"] = [stop]
    stopped_run(world)
    world.tracker.human_remove(labels.NEEDS_INPUT)
    label_back: list[bool] = []

    def write_and_remove(w: World) -> None:
        label_back.append(labels.NEEDS_INPUT in w.tracker.label_names)
        w.tracker.human_comment("Safari and Chrome.")
        w.tracker.human_remove(labels.NEEDS_INPUT)

    world.humans["input"] = [write_and_remove]
    world.humans["plan"] = [approve_plan]

    assert resume(world)["status"] == "merged"

    assert label_back == [True]
    assert bodies(world).count(M.answer_request("x").split("\n")[0]) == 1
    assert bodies(world).count("❓ **I need input before I continue:**") == 1
    assert world.roles().count("planner") == 2
    assert "Safari and Chrome." in world.calls("planner")[-1]["text"]


def test_a_resumed_run_does_not_post_an_app_label_comment_again():
    # An app added pixi-stop during the first run, which said why it keeps
    # going. The label is still on when the run resumes, and it is the same
    # addition: the saved notice stops a second comment.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def stop_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.bot_add(labels.STOP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [stop_meanwhile]
    world.humans["review"] = [stop]
    stopped_run(world)
    notice = M.stop_added_by_app(labels.STOP)
    assert bodies(world).count(notice) == 1
    assert labels.STOP in world.tracker.label_names
    world.humans["review"] = [approve_review]

    assert resume(world)["status"] == "merged"

    assert bodies(world).count(notice) == 1


# ------------------------------------------------------- resuming between gates


def test_resume_during_the_implementation_drops_the_stopped_runs_branch():
    world = happy_world()

    def partial(w: World, text: str, kwargs: dict) -> dict:
        w.github.push("acme/api", BRANCH)
        raise Stopped()

    world.responses["implement"] = [partial, DEFAULTS["implement"]]
    stopped_run(world)
    assert phase(world) == "implementing"
    world.humans["review"] = [approve_review]

    assert resume(world)["status"] == "merged"

    assert ("acme/api", BRANCH) in world.github.deleted
    assert [p.branch for p in world.github.pulls.values()] == [NEW_BRANCH]


def test_resume_during_the_implementation_closes_a_pull_request_of_the_stopped_run():
    from _mi_issue_forge_fakes import FakePull

    world = happy_world()

    def partial(w: World, text: str, kwargs: dict) -> dict:
        w.github.push("acme/api", BRANCH)
        w.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, BRANCH, "main")
        raise Stopped()

    world.responses["implement"] = [partial, DEFAULTS["implement"]]
    stopped_run(world)
    world.humans["review"] = [approve_review]

    assert resume(world)["status"] == "merged"

    assert ("acme/api", 1) in world.github.closed
    assert ("acme/api", BRANCH) in world.github.deleted


def test_a_resumed_run_keeps_the_stopped_branch_while_a_person_stops_it():
    # A person's pixi-stop is on the issue when the run resumes: the stopped
    # run's branch and pull request stay until the label is off, and the place
    # the run took over from its predecessor goes with the stop.
    world = happy_world()
    _stopped_with_an_open_pull_request(world)
    assert phase(world) == "implementing"
    world.tracker.human_add(labels.STOP)
    world.humans["review"] = [approve_review]
    seen: list[tuple[list, list]] = []
    held: list[bool] = []
    slot: list[str] = []
    implement = DEFAULTS["implement"]

    def go_on(w: World) -> None:
        held.append(entries_for_me(w) > 0)
        seen.append((list(w.github.closed), list(w.github.deleted)))
        w.tracker.human_remove(labels.STOP)

    def going_on(w: World, text: str, kwargs: dict) -> dict:
        slot.append(slot_kind(w))
        return implement(w, text, kwargs)

    world.responses["implement"] = [going_on]
    world.humans["stop"] = [go_on]
    assert resume(world)["status"] == "merged"
    # Nothing of the stopped run went while the label was on, and the run held
    # no place for the issue; it takes one and goes on after the label.
    assert seen == [([], [])]
    assert held == [False]
    assert slot == ["regular"]
    assert ("acme/api", 1) in world.github.closed
    assert ("acme/api", BRANCH) in world.github.deleted


def test_a_resumed_start_keeps_the_dead_runs_pull_request_while_a_person_stops_it():
    from _mi_issue_forge_fakes import FakePull

    # No saved state: the run starts fresh, and its clean-up (the old labels,
    # the pull requests of earlier runs) waits for the label to come off. The
    # stopped run's own place goes with the stop, before the start takes one.
    world = happy_world()
    world.tracker.set_status(world.tracker.issue, "In Progress")
    world.tracker.bot_add(labels.PLAN_READY)  # an earlier run left it on
    world.tracker.comment(world.tracker.issue, "https://github.com/acme/api/pull/1")
    world.github.branches[("acme/api", BRANCH)] = "sha-old"
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, BRANCH, "main")
    world.tracker.human_add(labels.STOP)
    world.kv["slots:linear"] = {
        "holders": {
            "a": _slot_holder("a"),
            "b": _slot_holder("b"),
            "issue-uuid-1": {
                "kind": "regular",
                "key": "ENG-1",
                "owner": "task-0001-abcd",
                "since": 0,
            },
        },
        "queue": [],
    }
    from test_mi_issue_forge_concurrency import register_holders

    register_holders(world, "a", "b")
    seen: list[tuple[list, list, bool]] = []
    held: list[bool] = []
    marker: list[str] = []
    slot: list[str] = []
    plan = DEFAULTS["planner"]

    def go_on(w: World) -> None:
        record = w.kv["slots:linear"]
        held.append(entries_for_me(w) > 0)
        marker.append(str((record.get("continuing") or {}).get("issue-uuid-1")))
        seen.append(
            (
                list(w.github.closed),
                list(w.github.deleted),
                labels.PLAN_READY in w.tracker.label_names,
            )
        )
        w.tracker.human_remove(labels.STOP)
        del record["holders"]["a"]  # a slot frees up

    def going_on(w: World, text: str, kwargs: dict) -> dict:
        slot.append(slot_kind(w))
        return plan(w, text, kwargs)

    world.responses["planner"] = [going_on]
    world.humans["stop"] = [go_on]
    assert resume(world)["status"] == "merged"
    # Neither the predecessor's nor this run's entry held a place during the
    # wait; the continuing marker stayed, the run is alive.
    assert held == [False]
    assert marker == ["task-0002-efgh"]
    assert seen == [([], [], True)]  # nothing was cleaned up before the wait
    assert slot == ["regular"]  # the run takes a slot and goes on
    assert ("acme/api", 1) in world.github.closed
    assert ("acme/api", BRANCH) in world.github.deleted
    assert labels.PLAN_READY not in world.tracker.label_names


def test_resume_in_the_review_loop_reviews_the_open_pull_requests_again():
    world = happy_world()
    world.responses["review"] = [stopper, DEFAULTS["review"]]
    stopped_run(world)
    assert phase(world) == "loop"
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    assert [c["role"] for c in world.agent_calls[turns:]] == ["review", "risk"]
    assert len(world.github.pulls) == 1


def test_resume_while_merging_merges_without_a_new_gate():
    world = happy_world()

    def stop_merge(full_name, number, **kwargs):
        raise Stopped()

    world.github.merge_pull, merge = stop_merge, world.github.merge_pull
    stopped_run(world)
    assert phase(world) == "merging"
    world.github.merge_pull = merge
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    assert len(world.agent_calls) == turns
    assert review_gates(world) == 1
    assert len(world.github.merges) == 1


def test_resume_while_merging_automatically():
    world = happy_world()

    def stop_merge(full_name, number, **kwargs):
        raise Stopped()

    world.github.merge_pull, merge = stop_merge, world.github.merge_pull
    stopped_run(world, AUTO)
    assert phase(world) == "merging"
    assert world.kv[KEY]["phase_data"]["auto"] is True
    world.github.merge_pull = merge

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is True


# ---------------------------------------------------------- what the issue says


def test_an_issue_done_while_stopped_is_not_resumed():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    world.tracker.set_status(world.tracker.issue, "Done")

    result = resume(world)

    assert result == {
        "status": "skipped",
        "reason": "finished",
        "issue_id": "issue-uuid-1",
    }
    assert KEY not in world.kv


def test_pixi_skip_set_while_stopped_waits_and_goes_on_when_it_comes_off():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    world.tracker.human_add(labels.SKIP)
    world.humans["review"] = [approve_review]
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.SKIP)]

    assert resume(world)["status"] == "merged"
    assert "⏹️ Stopped because of the `pixi-skip` label." in bodies(world)


def test_started_issue_in_triage_resumes_saved_phase():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    world.tracker.human_status("Triage")
    world.humans["plan"] = [approve_plan]
    world.humans["review"] = [approve_review]
    turns = len(world.agent_calls)

    assert resume(world)["status"] == "merged"

    assert all(call["role"] != "planner" for call in world.agent_calls[turns:])
    assert bodies(world).index("Pixi is continuing this issue") < bodies(world).index(
        M.triage_restored("In Progress")
    )
    assert sum(s.endswith(":grace.wait") for s in world.sleeps) == 1


def test_without_saved_state_the_run_starts_without_the_grace_period():
    world = happy_world()
    world.tracker.set_status(world.tracker.issue, "In Progress")

    assert resume(world)["status"] == "merged"

    assert not any(":grace" in s for s in world.sleeps)
    assert world.agent_calls[0]["role"] == "planner"


def test_a_resumed_run_without_a_stop_label_reads_the_issue_once_before_its_start():
    # The wait for a person's stop label runs on the issue the resume already
    # read: a run without a label adds no read step of its own before the
    # start's own read.
    world = happy_world()
    world.tracker.set_status(world.tracker.issue, "In Progress")
    ctx = ResumeContext(world)

    assert resume(world, ctx=ctx)["status"] == "merged"

    steps = [name for name in ctx.step_names if not name.startswith("slot.")]
    assert steps[:6] == [
        "0001:issue.read",
        "0002:state.load",
        "0003:issue.read",
        "bell.subscribe.0001",
        "0004:issue.read",
        "0005:status.in_progress",
    ]


def test_a_saved_state_resume_without_a_stop_label_reads_the_issue_once_before_its_phase():
    # The wait for a person's stop label runs on the issue the resume already
    # read: with saved state it adds no read step of its own after the state
    # load, before the saved phase's first step.
    world = happy_world()
    world.responses["implement"] = [stopper, DEFAULTS["implement"]]
    stopped_run(world)
    assert phase(world) == "implementing"
    ctx = ResumeContext(world)

    assert resume(world, ctx=ctx)["status"] == "merged"

    names = [
        name.split(":", 1)[1] for name in ctx.step_names if name.split(":")[0].isdigit()
    ]
    assert names.index("state.load") == 1
    # The saved phase starts where the stopped run's branch goes, and the only
    # read before it is the resume's own.
    first = names.index("github.branch.stopped.acme/api")
    assert names[:first].count("issue.read") == 1


def test_a_resumed_start_takes_the_pixi_working_of_a_dead_run_off_when_it_is_stopped():
    # A mode-resume run finds no state to take over, so it starts fresh and
    # waits for a slot. A person stops it while it waits: the pixi-working a
    # dead run left on comes off, and the run goes on with it back on.
    world = happy_world()
    world.tracker.set_status(world.tracker.issue, "In Progress")
    world.tracker.bot_add(labels.WORKING)  # a dead run left it on
    world.tracker.human_add(labels.STOP)  # a person stops the run
    world.kv["slots:linear"] = {
        "holders": {
            "a": _slot_holder("a"),
            "b": _slot_holder("b"),
            "c": _slot_holder("c", "extra"),
        },
        "queue": [],
    }
    from test_mi_issue_forge_concurrency import register_holders

    register_holders(world, "a", "b", "c")
    stopped: list[bool] = []

    def go_on(w: World) -> None:
        stopped.append(labels.WORKING in w.tracker.label_names)
        w.tracker.human_remove(labels.STOP)
        del w.kv["slots:linear"]["holders"]["a"]  # a slot frees up

    world.humans["stop"] = [go_on]
    seen = watch_working(world)
    assert resume(world)["status"] == "merged"
    # While the run waits for the person, the label of the dead run is off.
    assert stopped == [False]
    # The run goes on with pixi-working back on.
    assert seen[0] == ("plan", True)


def test_a_failed_load_asks_a_person_and_tries_again():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    world.tracker.human_add(labels.REVIEW_APPROVED)
    world.kv_failures = 3  # the load and both in-process retries
    world.humans["human"] = [resolve_human()]

    assert resume(world)["status"] == "merged"
    assert "kv store unavailable" in bodies(world)


def test_pull_requests_merged_by_hand_while_stopped_end_the_issue():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    pull = world.github.pulls[("acme/api", 1)]
    pull.merged, pull.merged_by = True, "grace"
    turns = len(world.agent_calls)

    result = resume(world)

    assert result["status"] == "merged"
    assert len(world.agent_calls) == turns
    assert "was merged outside the workflow by @grace" in bodies(world)


def _stopped_with_an_open_pull_request(world: World) -> None:
    from _mi_issue_forge_fakes import FakePull

    def partial(w: World, text: str, kwargs: dict) -> dict:
        w.github.push("acme/api", BRANCH)
        w.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, BRANCH, "main")
        raise Stopped()

    world.responses["implement"] = [partial, DEFAULTS["implement"]]
    stopped_run(world)


def _fails_first(world: World, method: str, times: int) -> dict:
    from workflows.mi_issue_forge.github import GitHubError

    original = getattr(world.github, method)
    state = {"left": times}

    def failing(*args, **kwargs):
        if state["left"] > 0:
            state["left"] -= 1
            raise GitHubError(500, "boom")
        return original(*args, **kwargs)

    setattr(world.github, method, failing)
    return state


@pytest.mark.parametrize("method", ["find_open_pull", "close_pull", "delete_branch"])
def test_a_failed_cleanup_of_the_stopped_branch_is_retried(method):
    world = happy_world()
    _stopped_with_an_open_pull_request(world)
    failures = _fails_first(world, method, 2)
    world.humans["review"] = [approve_review]

    assert resume(world)["status"] == "merged"

    assert failures["left"] == 0
    assert ("acme/api", 1) in world.github.closed
    assert ("acme/api", BRANCH) in world.github.deleted
    assert "pixi-needs-human" not in bodies(world)


@pytest.mark.parametrize("method", ["find_open_pull", "close_pull", "delete_branch"])
def test_a_cleanup_of_the_stopped_branch_that_keeps_failing_asks_a_person(method):
    world = happy_world()
    _stopped_with_an_open_pull_request(world)
    failures = _fails_first(world, method, 3)
    world.humans["human"] = [resolve_human()]
    world.humans["review"] = [approve_review]

    assert resume(world)["status"] == "merged"

    assert failures["left"] == 0
    assert "github.branch.stopped.acme/api" in bodies(world)
    assert ("acme/api", 1) in world.github.closed
    assert ("acme/api", BRANCH) in world.github.deleted


def test_a_merge_the_stopped_run_asked_for_counts_as_its_own():
    world = happy_world()
    merge = world.github.merge_pull

    def merge_then_stop(full_name, number, **kwargs):
        merge(full_name, number, **kwargs)
        raise Stopped()

    world.github.merge_pull = merge_then_stop
    stopped_run(world, AUTO)
    assert world.kv[KEY]["phase_data"]["merging_pr"] == ["acme/api", 1]
    world.github.merge_pull = merge

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is True
    assert "merged outside the workflow" not in bodies(world)
    assert ("acme/api", BRANCH) in world.github.deleted


def test_state_and_working_steps_leave_the_numbers_of_the_other_steps_alone():
    """Runs started before state saving or pixi-working existed replay with the
    same step names."""
    world = happy_world()
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    numbers = [
        int(name.split(":", 1)[0])
        for name in ctx.step_names
        if not name.startswith(
            ("state.", "working.", "slot.", "priority.", "stop.", "thread.", "bell.")
        )
        and not name.endswith(":wait")
    ]
    assert numbers == list(range(1, len(numbers) + 1))
    assert any(name.startswith("state.save.") for name in ctx.step_names)
    assert any(name.startswith("working.run.add.") for name in ctx.step_names)


def test_reading_the_answers_to_a_help_request_shifts_no_step_name():
    """A run in flight that had a help request before this version replays
    with the step names it checkpointed."""

    def names(read_help: bool) -> list[str]:
        world = happy_world()
        world.github.ci_by_repo = {"acme/api": [RED]}
        stuck = lambda w, t, k: {
            **change_answer(
                [
                    repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS))
                    for r, b in scope_of(t)
                ]
            ),
            "status": "blocked",
            "questions": ["the date test fails only in CI"],
        }
        world.responses["ci_fix"] = [
            stuck,
            lambda w, t, k: change_answer(push_all(w, t, diagnosis=dict(DIAGNOSIS))),
        ]
        world.humans["human"] = [resolve_human(lambda w: w.tracker.human_comment("TZ"))]
        ctx = FakeContext(world)
        engine = make_engine(world, CFG, ctx)
        if not read_help:

            async def nothing() -> list:
                return []

            engine._read_help_comments = nothing  # type: ignore[method-assign]
        assert asyncio.run(engine.run())["status"] == "merged"
        if read_help:
            assert "TZ" in world.calls("ci_fix")[1]["text"]
            assert any(n.startswith("help.comments.") for n in ctx.step_names)
        return [
            n
            for n in ctx.step_names
            if not n.startswith(("state.", "working.", "help."))
        ]

    assert names(True) == names(False)


def test_state_saved_by_another_run_is_not_resumed():
    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world)
    world.humans["plan"] = [approve_plan]
    world.humans["review"] = [approve_review]
    turns = len(world.agent_calls)

    # The switch stopped a different run (one that had saved nothing yet).
    assert resume(world, stopped="task-0009-zzzz")["status"] == "merged"

    assert world.agent_calls[turns]["role"] == "planner"
    assert "Pixi is continuing this issue" not in bodies(world)


def test_a_merge_by_hand_after_a_refused_merge_is_not_counted_as_the_workflows():
    world = happy_world()
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": "not allowed"}
    ]
    world.humans["human"] = [stop]
    stopped_run(world, AUTO)
    assert "merging_pr" not in world.kv[KEY]["phase_data"]
    pull = world.github.pulls[("acme/api", 1)]
    pull.merged, pull.merged_by = True, "grace"
    world.tracker.human_remove(labels.NEEDS_HUMAN)

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert "was merged outside the workflow by @grace" in bodies(world)


def test_a_stop_while_dropping_the_stopped_branch_drops_it_on_the_next_resume():
    world = happy_world()

    def partial(w: World, text: str, kwargs: dict) -> dict:
        w.github.push("acme/api", BRANCH)
        raise Stopped()

    world.responses["implement"] = [partial, DEFAULTS["implement"]]
    stopped_run(world)
    delete = world.github.delete_branch

    def stop_delete(repo, branch):
        raise Stopped()

    world.github.delete_branch = stop_delete
    with pytest.raises(Stopped):
        resume(world)
    world.github.delete_branch = delete
    world.humans["review"] = [approve_review]

    assert (
        resume(world, stopped="task-0002-efgh", ctx=ThirdContext(world))["status"]
        == "merged"
    )
    assert ("acme/api", BRANCH) in world.github.deleted


# ------------------------------------------------- facts only the run knows


def stop_after_conflict_push(world: World, owner: object, name: str) -> None:
    """The conflict agent resolves the conflict and pushes; the run is stopped
    at the next `name` call of `owner`."""
    original = getattr(owner, name)
    pushed = {"yes": False}

    def conflict(w: World, text: str, kwargs: dict) -> dict:
        w.github.mergeable_states.clear()
        pushed["yes"] = True
        return DEFAULTS["conflict"](w, text, kwargs)

    def wrapped(*args, **kwargs):
        if pushed["yes"]:
            pushed["yes"] = False
            raise Stopped()
        return original(*args, **kwargs)

    world.responses["conflict"] = [conflict]
    setattr(owner, name, wrapped)


@pytest.mark.parametrize(
    "owner, name",
    [
        ("github", "branch_head"),
        ("github", "compare"),
        ("tracker", "comment"),
        ("tracker", "get_issue"),
    ],
)
def test_a_conflict_resolved_before_a_stop_still_blocks_the_auto_merge(owner, name):
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty"]
    stop_after_conflict_push(world, getattr(world, owner), name)
    stopped_run(world, AUTO)
    assert phase(world) == "merging"
    world.humans["review"] = [approve_review]

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert "mi-issue-forge-gate:task0002efgh:review-1" in bodies(world)
    assert "an agent resolved merge conflicts" in bodies(world)


def test_findings_recorded_before_a_stop_still_block_the_auto_merge():
    world = happy_world()

    def pushes_and_skips(w: World, text: str, kwargs: dict) -> dict:
        check_runs = w.github.check_runs

        def stop_in_ci(repo, sha):
            w.github.check_runs = check_runs
            raise Stopped()

        w.github.check_runs = stop_in_ci
        return review_answer(
            [
                review_entry(
                    r,
                    b,
                    w.github.push(r, b),
                    code=[_skipped_cache_finding()],
                )
                for r, b in scope_of(text)
            ]
        )

    world.responses["review"] = [pushes_and_skips, _earlier("still_present")]
    stopped_run(world, AUTO)
    assert phase(world) == "loop"
    world.humans["review"] = [approve_review]

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert "# Earlier skipped findings" in world.calls("review")[-1]["text"]
    risk = next(b for b in world.tracker.bodies() if b.startswith("⚖️"))
    assert "a correctness finding was skipped: acme/api:src/cache.ts" in risk


def test_a_gate_answered_before_a_mid_phase_save_is_not_waited_out_again():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED, GREEN, RED]}
    world.responses["ci_fix"] = [
        _asks("Is the new timeout acceptable?", diagnosis=dict(DIAGNOSIS)),
        DEFAULTS["ci_fix"],
        DEFAULTS["ci_fix"],
    ]
    world.humans["input"] = [answer("Yes, 30 seconds is fine.")]

    def pushes_and_stops_in_ci(w: World, text: str, kwargs: dict) -> dict:
        check_runs = w.github.check_runs

        def stop_in_ci(repo, sha):
            w.github.check_runs = check_runs
            raise Stopped()

        w.github.check_runs = stop_in_ci
        return review_answer(
            [review_entry(r, b, w.github.push(r, b)) for r, b in scope_of(text)]
        )

    world.responses["review"] = [pushes_and_stops_in_ci, DEFAULTS["review"]]
    stopped_run(world)
    assert phase(world) == "loop"
    assert world.kv[KEY]["open_gate"] is None

    assert resume(world)["status"] == "merged"

    assert world.roles().count("ci_fix") == 3
    assert "Yes, 30 seconds is fine." not in world.calls("ci_fix")[2]["text"]


def test_a_resume_run_stopped_before_it_took_the_state_over_leaves_it_to_the_next():
    world = happy_world()
    world.humans["review"] = [stop, approve_review]
    stopped_run(world)
    comment = world.tracker.comment

    def stop_resumed_comment(issue, body):
        raise Stopped()

    world.tracker.comment = stop_resumed_comment
    with pytest.raises(Stopped):
        resume(world)
    world.tracker.comment = comment
    assert world.kv[KEY]["owner"] == "task-0001-abcd"
    world.humans["plan"] = [approve_plan]
    turns = len(world.agent_calls)

    result = resume(
        world,
        stopped="task-0002-efgh",
        ctx=ThirdContext(world),
        owners=["task-0002-efgh", "task-0001-abcd"],
    )

    assert result["status"] == "merged"
    assert len(world.agent_calls) == turns  # the saved review gate, not a new plan
    assert "mi-issue-forge-gate:task0001abcd:review-1" in bodies(world)
    assert "Pixi is continuing this issue" in bodies(world)


def _asks(question: str, **repo_extra):
    def ask(w: World, text: str, kwargs: dict) -> dict:
        return {
            **change_answer(
                [repo_entry(r, b, "", **repo_extra) for r, b in scope_of(text)]
            ),
            "status": "question",
            "questions": [question],
        }

    return ask


def test_an_answer_given_while_stopped_reaches_the_ci_fixer():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.responses["ci_fix"] = [
        _asks("Is the new timeout acceptable?", diagnosis=dict(DIAGNOSIS)),
        DEFAULTS["ci_fix"],
    ]
    world.humans["input"] = [stop]
    stopped_run(world)
    assert phase(world) == "loop"
    assert world.kv[KEY]["open_gate"]["kind"] == "input"
    answer("Yes, 30 seconds is fine.")(world)

    assert resume(world)["status"] == "merged"

    assert world.roles().count("ci_fix") == 2
    assert "Ada: Yes, 30 seconds is fine." in world.calls("ci_fix")[1]["text"]


def test_an_answer_given_while_stopped_reaches_the_conflict_fixer():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["dirty"]
    world.humans["review"] = [approve_review, approve_review]
    solved = DEFAULTS["conflict"]

    def resolves(w: World, text: str, kwargs: dict) -> dict:
        w.github.mergeable_states.clear()
        return solved(w, text, kwargs)

    world.responses["conflict"] = [
        _asks("Keep the old handler?", resolutions=[]),
        resolves,
    ]
    world.humans["input"] = [stop]
    stopped_run(world)
    assert phase(world) == "merging"
    answer("Keep both.")(world)

    assert resume(world)["status"] == "merged"

    assert world.roles().count("conflict") == 2
    assert "Ada: Keep both." in world.calls("conflict")[1]["text"]


def test_a_merge_by_hand_after_a_failed_merge_request_is_not_counted_as_the_workflows():
    from workflows.mi_issue_forge.github import GitHubError

    world = happy_world()

    def refused(full_name, number, **kwargs):
        raise GitHubError(403, "Resource not accessible by integration")

    world.github.merge_pull = refused
    world.humans["human"] = [stop]
    stopped_run(world, AUTO)
    assert phase(world) == "merging"
    assert "merging_pr" not in world.kv[KEY]["phase_data"]
    pull = world.github.pulls[("acme/api", 1)]
    pull.merged, pull.merged_by = True, "grace"
    world.tracker.human_remove(labels.NEEDS_HUMAN)

    result = resume(world, AUTO)

    assert result["status"] == "merged"
    assert result["auto_merged"] is False
    assert "was merged outside the workflow by @grace" in bodies(world)
    assert labels.AUTO_MERGED not in world.tracker.label_names


def test_the_answer_to_a_replanner_question_is_not_a_change_request_after_a_resume():
    world = happy_world()
    asks = lambda w, t, k: {
        **default_plan([]),
        "status": "question",
        "questions": ["Keep the v1 endpoint?"],
        "responses": [],
    }
    world.responses["re_planner"] = [asks, DEFAULTS["re_planner"]]
    world.humans["plan"] = [
        request_changes(labels.PLAN_CHANGES, "Split the migration."),
        approve_plan,
    ]
    world.humans["input"] = [stop]
    stopped_run(world)
    assert phase(world) == "plan_gate"
    answer("Yes, keep it.")(world)

    assert resume(world)["status"] == "merged"

    prompt = world.calls("re_planner")[1]["text"]
    assert "- H1: Ada: Split the migration." in prompt
    assert "H2" not in prompt
    assert (
        "Answers from people to your earlier questions:\n- Ada: Yes, keep it." in prompt
    )


def test_the_answer_to_a_fixer_question_is_not_a_change_request_after_a_resume():
    world = happy_world()
    asks = lambda w, t, k: change_answer(
        [repo_entry(r, b, "") for r, b in scope_of(t)],
        status="question",
        questions=["Rename the column too?"],
    )
    world.responses["fix"] = [asks, DEFAULTS["fix"]]
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Use a shorter label."),
        approve_review,
    ]
    world.humans["input"] = [stop]
    stopped_run(world)
    assert phase(world) == "review_gate"
    answer("No, keep the column.")(world)

    assert resume(world)["status"] == "merged"

    prompt = world.calls("fix")[1]["text"]
    assert "Ada: Use a shorter label." in prompt
    assert ids_of(prompt, "R") == ["R1"]
    assert (
        "Answers from people to your earlier questions:\n- Ada: No, keep the column."
        in prompt
    )


@pytest.mark.parametrize(
    "owner, name, nth",
    [
        ("tracker", "add_label", 1),
        ("tracker", "add_label", 2),
        ("tracker", "comment", 1),
        ("tracker", "set_status", 1),
        ("ctx", "kv_delete", 1),
    ],
)
def test_a_stop_while_finishing_loses_no_label_and_no_comment(owner, name, nth):
    cfg = dataclasses.replace(AUTO, sample_rate=1.0)
    world = happy_world()
    ctx = FakeContext(world)
    target = ctx if owner == "ctx" else world.tracker
    original = getattr(target, name)
    merge = world.github.merge_pull
    merged = {"yes": False, "calls": 0}

    def merge_then_arm(*args, **kwargs):
        result = merge(*args, **kwargs)
        merged["yes"] = True
        return result

    def stop_at_nth(*args, **kwargs):
        if merged["yes"]:
            merged["calls"] += 1
            if merged["calls"] == nth:
                raise Stopped()
        return original(*args, **kwargs)

    world.github.merge_pull = merge_then_arm
    setattr(target, name, stop_at_nth)
    with pytest.raises(Stopped):
        run(world, cfg, ctx)
    setattr(target, name, original)

    resume(world, cfg)

    assert labels.AUTO_MERGED in world.tracker.label_names
    assert labels.SAMPLED in world.tracker.label_names
    assert sum(M.is_done(b) for b in world.tracker.bodies()) == 1
    assert world.tracker.statuses[-1] == "done"
    assert KEY not in world.kv


def test_the_done_comment_of_an_earlier_delivery_does_not_count():
    world = happy_world()
    world.tracker.comment(None, f"{M.DONE_HEAD}\n\nAn earlier delivery.")

    assert run(world)["status"] == "merged"

    done = [b for b in world.tracker.bodies() if M.is_done(b)]
    assert len(done) == 2
