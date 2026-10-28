"""Stopping a run with pixi-stop or pixi-skip, and going on when the label
comes off.

A label a person added stops the run: pixi-stop at once (the host interrupts
a running agent turn, and the run handles the interrupted turn), pixi-skip
before the next step. Only `pixi-working` comes off, the slot is freed, and
the run waits; when the label is gone it takes a slot again and goes on from
where it stopped. A label an app added does not count.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from _mi_issue_forge_fakes import (
    DEFAULTS,
    FakeContext,
    TurnError,
    World,
    approve_plan,
    change_answer,
    push_all,
    resolve_human,
)
from test_mi_issue_forge_concurrency import SLOTS, SlotRecordingContext, mine
from test_mi_issue_forge_engine import bodies, happy_world, run

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge import messages as M

STOP_TEXT = (
    "⏹️ Stopped at once because of the `pixi-stop` label. Remove the label to "
    "continue from here."
)
SKIP_TEXT = (
    "⏹️ Stopped because of the `pixi-skip` label. Remove the label to continue "
    "from here."
)


def _remove(label: str, seen: list | None = None):
    def act(w: World) -> None:
        if seen is not None:
            seen.append(
                (
                    labels.WORKING in w.tracker.label_names,
                    mine(w),
                    sorted(n for n in w.tracker.label_names if n != labels.WORKING),
                )
            )
        w.tracker.human_remove(label)

    return act


class WorkingAtSlotContext(SlotRecordingContext):
    """Records pixi-working on the issue at every slot record write."""

    def __init__(self, world: World) -> None:
        super().__init__(world)
        self.working: list[bool] = []

    async def kv_put(self, key: str, value: Any, **kwargs: Any) -> bool:
        stored = await super().kv_put(key, value, **kwargs)
        if key == SLOTS:
            self.working.append(labels.WORKING in self.world.tracker.label_names)
        return stored


def test_the_stop_comments_say_how_to_go_on():
    assert M.stopped_by_skip() == SKIP_TEXT
    assert M.stopped_by_stop() == STOP_TEXT


def test_pixi_skip_stops_before_the_next_step_and_the_run_goes_on_without_it():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    seen: list = []
    world.humans["stop"] = [_remove(labels.SKIP, seen)]
    result = run(world)
    assert result["status"] == "merged"  # went on from where it stopped
    assert SKIP_TEXT in bodies(world)
    # While stopped: no pixi-working, no slot, the other labels untouched.
    assert seen == [(False, "", [labels.PLAN_APPROVED, labels.SKIP])]
    # The implementation was not repeated: the pull request opened once.
    assert len(world.calls("implement")) == 1
    assert len(world.github.pulls) == 1


def test_a_stop_label_whose_adder_cannot_be_read_stops_the_run():
    # When Linear's label history cannot be read, the run cannot tell an
    # app's label from a person's; it stops, the safer side.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    actor = world.tracker.label_actor

    def unreadable(issue, name, **kwargs):
        if name == labels.SKIP:
            raise RuntimeError("Linear is down")
        return actor(issue, name, **kwargs)

    world.tracker.label_actor = unreadable  # type: ignore[method-assign]
    seen: list = []
    world.humans["stop"] = [_remove(labels.SKIP, seen)]
    assert run(world)["status"] == "merged"
    assert SKIP_TEXT in bodies(world)
    assert len(seen) == 1


def test_pixi_stop_at_a_gate_waits_and_the_gate_goes_on():
    world = happy_world()
    seen: list = []

    def stop_at_the_plan(w: World) -> None:
        w.tracker.human_add(labels.STOP)

    world.humans["plan"] = [stop_at_the_plan, approve_plan]
    world.humans["stop"] = [_remove(labels.STOP, seen)]
    assert run(world)["status"] == "merged"
    assert STOP_TEXT in bodies(world)
    # The plan-ready label stays while stopped.
    assert seen == [(False, "", [labels.PLAN_READY, labels.STOP])]


def test_an_interrupted_turn_waits_and_starts_again_in_a_new_sandbox():
    # The host interrupted the implementer's turn when pixi-stop was added.
    world = happy_world()
    interrupted = [False]

    def stop_now(w: World, text: str, kwargs: dict):
        if not interrupted[0]:
            interrupted[0] = True
            w.tracker.human_add(labels.STOP)
            return TurnError(
                "", status="session.execution_cancelled", reason="turn_interrupted"
            )
        return change_answer(push_all(w, text))

    world.responses["implement"] = [stop_now]
    seen: list = []
    world.humans["stop"] = [_remove(labels.STOP, seen)]
    assert run(world)["status"] == "merged"
    first, again = world.calls("implement")[:2]
    assert again["text"] == first["text"]  # the same prompt, from the start
    assert again["kwargs"]["thread_key"] != first["kwargs"]["thread_key"]
    assert len(world.calls("implement")) == 2  # not counted as a failed try
    assert "Technical failure" not in bodies(world)
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    assert seen == [(False, "", [labels.PLAN_APPROVED, labels.STOP])]
    assert STOP_TEXT in bodies(world)


def test_an_interrupted_turn_without_pixi_stop_is_a_failed_turn():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: TurnError(
            "", status="session.execution_cancelled", reason="turn_interrupted"
        ),
        DEFAULTS["implement"],
    ]
    assert run(world)["status"] == "merged"
    assert world.calls("implement")[1]["step"] == "impl.retry"
    assert "Stopped" not in bodies(world)


def test_a_pixi_stop_noticed_in_the_ci_wait_puts_pixi_working_back_on():
    # The run waits for CI, so no agent works on the issue; a person stops it
    # there. pixi-working is off while it is stopped and back on when the
    # label is gone, so the rest of the run works with it again.
    world = happy_world()
    reads = {"n": 0}
    ci = world.github.check_runs
    stopped: list[bool] = []
    after_stop: list[bool] = []

    def still_running(repo: str, sha: str) -> list:
        reads["n"] += 1
        if reads["n"] == 2:
            world.tracker.human_add(labels.STOP)
        if reads["n"] == 4:
            # The stop label is gone and no agent turn has started yet, so
            # the label must be back on: the run put it back when it went on.
            after_stop.append(labels.WORKING in world.tracker.label_names)
        if reads["n"] <= 3:
            return [{"name": "test", "status": "in_progress", "conclusion": ""}]
        return ci(repo, sha)

    world.github.check_runs = still_running  # type: ignore[method-assign]
    world.ci_events = False  # the CI wait times out and polls

    def go_on(w: World) -> None:
        stopped.append(labels.WORKING in w.tracker.label_names)
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [go_on]
    assert run(world)["status"] == "merged"
    assert STOP_TEXT in bodies(world)
    assert stopped == [False]  # off while the run waits for the person
    assert after_stop == [True]  # back on when the label is gone


def test_a_stopped_run_puts_pixi_working_back_on_before_it_takes_a_slot_again():
    # The run waits for CI, a person stops it there and takes the stop label
    # off again. The run had started, so it carries pixi-working from there
    # on: the label is back on before the run takes its slot again.
    world = happy_world()
    reads = {"n": 0}
    ci = world.github.check_runs
    ctx = WorkingAtSlotContext(world)
    writes_at_stop: list[int] = []

    def still_running(repo: str, sha: str) -> list:
        reads["n"] += 1
        if reads["n"] == 2:
            world.tracker.human_add(labels.STOP)
        if reads["n"] <= 3:
            return [{"name": "test", "status": "in_progress", "conclusion": ""}]
        return ci(repo, sha)

    world.github.check_runs = still_running  # type: ignore[method-assign]
    world.ci_events = False  # the CI wait times out and polls

    def go_on(w: World) -> None:
        writes_at_stop.append(len(ctx.working))
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [go_on]
    assert run(world, ctx=ctx)["status"] == "merged"
    assert writes_at_stop  # the run waited for the person
    assert len(ctx.working) > writes_at_stop[0]  # and took its slot back
    # The label was on the issue when the run took its slot back.
    assert ctx.working[writes_at_stop[0]] is True


def test_a_pixi_skip_an_app_added_does_not_stop_the_run():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def app_skip(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.bot_add(labels.SKIP)
        w.tracker.bot_add(labels.STOP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [app_skip]
    assert run(world)["status"] == "merged"
    assert "Stopped" not in bodies(world)


def test_a_stopped_run_that_hears_the_doorbell_with_the_label_back_does_not_spin():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    # The label comes off and goes back on before the run looks: the
    # doorbell rang, but the run is still stopped; it then looks again only
    # after the re-check interval.
    world.humans["stop"] = [lambda w: None]
    looks: list[str] = []

    def removed_later(w: World, name: str) -> None:
        if ":stop.wait" in name:
            looks.append(name)
            if len(looks) == 2:
                w.tracker.human_remove(labels.SKIP)

    world.on_sleep = removed_later
    assert run(world)["status"] == "merged"
    assert len(looks) == 2


def test_closing_a_stopped_issue_ends_the_run():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    world.humans["stop"] = [
        lambda w: setattr(
            w.tracker,
            "issue",
            dataclasses.replace(w.tracker.issue, status_kind="canceled"),
        )
    ]
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert (world.kv.get(SLOTS) or {}).get("holders", {}) == {}


def test_a_newer_run_ends_a_stopped_run():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]

    def newer(w: World) -> None:
        w.tracker.comments.append(
            w.tracker.comments[0].__class__(
                id="c-newer",
                body="🤖 started\n\n`mi-issue-forge-run:run-newer`",
                author="",
                from_workflow=True,
                created_at=w.clock.now(),
            )
        )

    world.humans["stop"] = [newer]
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "superseded")


def test_a_help_request_while_stopped_is_not_needed():
    # The stop wait itself asks nobody: no pixi-needs-human, no help gate.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    world.humans["stop"] = [_remove(labels.SKIP)]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "human-1" not in world.waits


def test_a_help_request_while_stopped_opens_no_second_stop():
    # A tracker read fails three times while the run is stopped: the help
    # request's gate checks the issue, which still has pixi-skip, and must
    # not stop the run a second time inside the first stop.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    read = world.tracker.get_issue
    failures = [0]

    def flaky(issue_id: str):
        if failures[0] and failures[0] <= 3:
            failures[0] += 1
            raise RuntimeError("Linear is down")
        return read(issue_id)

    world.tracker.get_issue = flaky  # type: ignore[method-assign]

    def look_fails(w: World) -> None:
        failures[0] = 1  # the next three reads fail

    world.humans["stop"] = [look_fails]

    def removed_at_the_next_look(w: World, name: str) -> None:
        if ":stop.wait" in name:
            w.tracker.human_remove(labels.SKIP)

    world.on_sleep = removed_at_the_next_look
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert bodies(world).count("⏹️ Stopped because of the") == 1
    assert "human-1" in world.waits


def test_a_failed_pixi_working_removal_at_a_stop_is_logged_not_asked():
    world = happy_world()
    interrupted = [False]

    def stop_now(w: World, text: str, kwargs: dict):
        if not interrupted[0]:
            interrupted[0] = True
            w.tracker.human_add(labels.STOP)
            return TurnError(
                "", status="session.execution_cancelled", reason="turn_interrupted"
            )
        return change_answer(push_all(w, text))

    world.responses["implement"] = [stop_now]
    remove = world.tracker.remove_label
    broken = [3]  # the call and both in-process retries

    def remove_label(issue, name):
        stopped = labels.STOP in world.tracker.label_names
        if name == labels.WORKING and stopped and broken[0]:
            broken[0] -= 1
            raise RuntimeError("Linear refused")
        return remove(issue, name)

    world.tracker.remove_label = remove_label  # type: ignore[method-assign]
    world.humans["stop"] = [_remove(labels.STOP)]
    ctx = FakeContext(world)
    assert run(world, ctx=ctx)["status"] == "merged"
    assert any(e["event"] == "mi_issue_forge_label_failed" for e in ctx.logs)
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
