"""Stopping a run with pixi-stop or pixi-skip, and going on when the label
comes off.

A label a person added stops the run: pixi-stop at once (the host interrupts
a running agent turn, and the run handles the interrupted turn), pixi-skip
before the next step. Only `pixi-working` comes off, the slot is freed, and
the run waits; when the label is gone it takes a slot again and goes on from
where it stopped. A label an app added, or one whose author cannot be read,
does not stop the run: it writes why once per addition and goes on.
"""

from __future__ import annotations

import asyncio
from typing import Any

from _mi_issue_forge_fakes import (
    DEFAULTS,
    FakeContext,
    TurnError,
    World,
    approve_plan,
    approve_review,
    change_answer,
    push_all,
    resolve_human,
)
from test_mi_issue_forge_concurrency import SLOTS, SlotRecordingContext, mine
from test_mi_issue_forge_engine import AUTO, bodies, happy_world, make_engine, run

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
APP_TEXT = (
    "⚠️ The `pixi-stop` label was added by an app, not a person, so I keep "
    "going. To stop the run, a person has to add it."
)
UNREADABLE_BASE = (
    "⚠️ I could not read who added the `pixi-stop` label, so I keep going and "
    "check again at my next step."
)

UNREADABLE_TEXT = UNREADABLE_BASE + "\n\nError: RuntimeError: Linear is down"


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
    assert M.stop_added_by_app(labels.STOP) == APP_TEXT
    assert (
        M.stop_author_unreadable(labels.STOP, "RuntimeError: Linear is down")
        == UNREADABLE_TEXT
    )
    assert M.stop_added_by_app(labels.SKIP) == APP_TEXT.replace(
        "`pixi-stop`", "`pixi-skip`"
    )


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


def test_a_stop_label_whose_adder_cannot_be_read_does_not_stop_the_run():
    # When Linear's label history cannot be read, the run cannot tell an
    # app's label from a person's: it says so once, keeps going and looks
    # again at its next check.
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]
    actor = world.tracker.label_actor
    reads = [0]

    def unreadable(issue, name, **kwargs):
        if name == labels.SKIP:
            reads[0] += 1
            raise RuntimeError("Linear is down")
        return actor(issue, name, **kwargs)

    world.tracker.label_actor = unreadable  # type: ignore[method-assign]
    assert run(world)["status"] == "merged"
    # One comment per addition, not one per check; the label stayed on.
    assert (
        bodies(world).count(
            "⚠️ I could not read who added the `pixi-skip` label, so I keep going and check again at my next step.\n\nError: RuntimeError: Linear is down"
        )
        == 1
    )
    assert SKIP_TEXT not in bodies(world)
    assert not [t for t in world.waits if t.startswith("stop-")]
    assert reads[0] > 1  # asked again at its next check


def test_a_stop_label_an_app_added_does_not_stop_the_run():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def stop_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.bot_add(labels.STOP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [stop_meanwhile]
    assert run(world)["status"] == "merged"
    assert bodies(world).count(APP_TEXT) == 1
    assert STOP_TEXT not in bodies(world)
    assert not [t for t in world.waits if t.startswith("stop-")]


def test_each_app_label_has_its_own_comment():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def stop_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.bot_add(labels.STOP)
        w.tracker.bot_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [stop_meanwhile]
    assert run(world)["status"] == "merged"
    text = bodies(world)
    assert text.count(APP_TEXT) == 1
    assert text.count(M.stop_added_by_app(labels.SKIP)) == 1


def test_a_stop_label_without_a_history_entry_gets_the_unreadable_comment():
    # The tracker shows the label but has no change to read an author from.
    world = World()
    world.tracker.label_names.append(labels.STOP)
    engine = make_engine(world)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)
    assert asyncio.run(engine._stop_label(engine.issue)) == ""
    assert world.tracker.bodies() == [
        "⚠️ The label history holds no addition of the `pixi-stop` label, so I keep going and check again at my next step."
    ]


def test_an_app_label_gets_a_new_comment_when_it_comes_back():
    # One comment per addition: the same label, added again after coming
    # off, is a new addition.
    world = World()
    world.tracker.bot_add(labels.STOP)
    engine = make_engine(world)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)

    def check() -> str:
        engine.issue = world.tracker.get_issue(world.tracker.issue.id)
        return asyncio.run(engine._stop_label(engine.issue))

    assert check() == ""
    assert check() == ""  # the same addition: no second comment
    assert world.tracker.bodies().count(APP_TEXT) == 1
    # A newer addition, seen while the label stayed on, is a new one.
    world.tracker.added_at[labels.STOP] = "2026-01-01T05:00:00.000Z"
    assert check() == ""
    assert world.tracker.bodies().count(APP_TEXT) == 2
    # Coming off and going on again is a new addition too.
    world.tracker.bot_remove(labels.STOP)
    assert check() == ""
    world.tracker.bot_add(labels.STOP)
    assert check() == ""
    assert world.tracker.bodies().count(APP_TEXT) == 3


def test_an_unreadable_label_gets_a_new_comment_when_it_comes_back():
    # The author of the label cannot be read: its comment key is the same for
    # every addition, so only the label coming off lets the next addition have
    # its own comment.
    world = World()
    world.tracker.human_add(labels.STOP)
    engine = make_engine(world)

    def label_actor(issue, name, **kwargs):
        raise RuntimeError("Linear is down")

    world.tracker.label_actor = label_actor  # type: ignore[method-assign]

    def check() -> str:
        engine.issue = world.tracker.get_issue(world.tracker.issue.id)
        return asyncio.run(engine._stop_label(engine.issue))

    assert check() == ""
    assert check() == ""  # the same addition: no second comment
    assert world.tracker.bodies() == [UNREADABLE_TEXT]
    world.tracker.human_remove(labels.STOP)
    assert check() == ""
    world.tracker.human_add(labels.STOP)
    assert check() == ""
    assert world.tracker.bodies() == [UNREADABLE_TEXT, UNREADABLE_TEXT]


def test_an_app_label_without_a_time_still_gets_its_comment_after_an_unreadable_one():
    # The unreadable check and an app addition with no createdAt must not
    # share a dedupe key: the reason changed, so its comment comes too.
    world = World()
    world.tracker.bot_add(labels.STOP)
    del world.tracker.added_at[labels.STOP]
    engine = make_engine(world)
    actor = world.tracker.label_actor
    down = [True]

    def label_actor(issue, name, **kwargs):
        if down[0]:
            raise RuntimeError("Linear is down")
        return actor(issue, name, **kwargs)

    world.tracker.label_actor = label_actor  # type: ignore[method-assign]

    def check() -> str:
        engine.issue = world.tracker.get_issue(world.tracker.issue.id)
        return asyncio.run(engine._stop_label(engine.issue))

    assert check() == ""
    assert world.tracker.bodies() == [UNREADABLE_TEXT]
    down[0] = False
    assert check() == ""
    assert world.tracker.bodies() == [UNREADABLE_TEXT, APP_TEXT]


def test_a_person_still_stops_the_run_after_an_app_label():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def stop_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.bot_add(labels.STOP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [stop_meanwhile]

    def person_stops(w: World) -> None:
        w.tracker.bot_remove(labels.STOP)
        w.tracker.human_add(labels.STOP)

    world.humans["review"] = [person_stops, approve_review]
    world.humans["stop"] = [_remove(labels.STOP)]
    assert run(world)["status"] == "merged"
    assert APP_TEXT in bodies(world)
    assert STOP_TEXT in bodies(world)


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


def test_an_interrupted_turn_waits_and_continues_in_its_sandbox():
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
    from workflows.mi_issue_forge.prompts import continue_after_stop_prompt

    assert again["text"] == continue_after_stop_prompt(first["text"])
    assert again["kwargs"]["thread_key"] == first["kwargs"]["thread_key"]
    assert len(world.calls("implement")) == 2  # not counted as a failed try
    assert "Technical failure" not in bodies(world)
    assert labels.NEEDS_HUMAN not in world.tracker.label_names
    assert seen == [(False, "", [labels.PLAN_APPROVED, labels.STOP])]
    assert STOP_TEXT in bodies(world)


def test_an_interrupted_turn_without_pixi_stop_restarts_at_once():
    world = happy_world()
    world.responses["implement"] = [
        lambda w, t, k: TurnError(
            "", status="session.execution_cancelled", reason="turn_interrupted"
        ),
        DEFAULTS["implement"],
    ]
    assert run(world)["status"] == "merged"
    assert world.calls("implement")[1]["step"] == "impl.restart1"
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
    # A wake with the label still present causes one more observation.
    looks: list[str] = []

    def still_stopped(w: World) -> None:
        w.tracker.human_remove(labels.SKIP)
        w.tracker.human_add(labels.SKIP)
        looks.append("still stopped")

    def removed_later(w: World) -> None:
        looks.append("removed")
        w.tracker.human_remove(labels.SKIP)

    world.humans["stop"] = [still_stopped, removed_later]
    assert run(world)["status"] == "merged"
    assert len(looks) == 2


def test_closing_a_stopped_issue_ends_the_run():
    world = happy_world()
    implement = DEFAULTS["implement"]

    def skip_meanwhile(w: World, text: str, kwargs: dict) -> dict:
        w.tracker.human_add(labels.SKIP)
        return implement(w, text, kwargs)

    world.responses["implement"] = [skip_meanwhile]

    def close_and_remove(w):
        w.tracker.human_status("Canceled")
        w.tracker.human_remove(labels.SKIP)

    world.humans["stop"] = [close_and_remove]
    result = run(world)
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert (world.kv.get(SLOTS) or {}).get("holders", {}) == {}


def test_a_done_issue_in_the_merge_window_goes_on_when_the_stop_label_comes_off():
    # A merge GitHub refuses with 409 keeps the merge window open and the
    # loop runs again. Done set in that window does not end the run (it
    # merges the rest), so a person's pixi-stop waits, and the run merges
    # when the label is off.
    world = World()
    world.humans = {"plan": [approve_plan]}
    world.github.merge_results = [
        {"merged": False, "status": 409, "message": "head moved"}
    ]
    merge = world.github.merge_pull
    check_runs = world.github.check_runs
    armed = [False]

    def merge_once(full_name, number, **kwargs):
        result = merge(full_name, number, **kwargs)
        armed[0] = result.get("status") == 409
        return result

    def done_and_stopped(repo: str, sha: str) -> list:
        if armed[0]:
            armed[0] = False
            world.tracker.set_status(world.tracker.issue, "Done")
            world.tracker.human_add(labels.STOP)
        return check_runs(repo, sha)

    world.github.merge_pull = merge_once  # type: ignore[method-assign]
    world.github.check_runs = done_and_stopped  # type: ignore[method-assign]
    waited: list[str] = []

    def remove(w: World) -> None:
        waited.append(w.tracker.issue.status_kind)
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [remove]
    assert run(world, AUTO)["status"] == "merged"
    # The person removed the label while the issue was Done.
    assert waited == ["completed"]
    assert STOP_TEXT in bodies(world)
    assert len(world.github.merges) == 1
    assert "Still merging" in bodies(world)
    assert world.tracker.statuses.count("in_progress") == 2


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

    world.humans["stop"] = [look_fails, _remove(labels.SKIP)]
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
