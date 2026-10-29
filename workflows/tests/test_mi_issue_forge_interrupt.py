"""A person's stop interrupts every kind of turn without losing its task."""

import asyncio

import pytest
from _mi_issue_forge_fakes import DEFAULTS, FakeContext, TurnError, resolve_human
from pydantic import BaseModel
from test_mi_issue_forge_engine import bodies, happy_world, make_engine, run
from test_mi_issue_forge_resume import KEY, ResumeContext, Stopped, resume, stopped_run
from test_mi_issue_forge_stop import _remove

from workflows.mi_issue_forge import labels, prompts
from workflows.mi_issue_forge.events import EVENT_TYPE


class Answer(BaseModel):
    value: int


def interrupted(w, text, kwargs):
    return TurnError("stopped", reason="turn_interrupted")


@pytest.mark.parametrize("exists", [True, False])
@pytest.mark.parametrize("kind", ["first", "retry", "repair", "provider"])
def test_each_interrupted_turn_keeps_its_own_task(exists, kind):
    world = happy_world()
    ctx = FakeContext(world)
    ctx.thread_status_script = [exists]
    engine = make_engine(world, ctx=ctx)
    engine._state_ready = True
    engine._phase = "loop"
    task = "The complete task and its schema."
    invalid = "not json"
    repair = prompts.repair_prompt(
        ["the answer has no JSON object (a fenced ```json block)"], invalid
    )
    expected = task + "\n\n" + repair if kind == "repair" else task
    seen = []

    def stop_now(w, text, kwargs):
        w.tracker.human_add(labels.STOP)
        return interrupted(w, text, kwargs)

    def after(w, text, kwargs):
        seen.append(w.kv.get(KEY, {}).get("stopped_turn"))
        return {"value": 1}

    sequence = [stop_now, after]
    if kind == "retry":
        sequence.insert(0, lambda w, t, k: RuntimeError("failed"))
    elif kind == "provider":
        sequence.insert(
            0,
            lambda w, t, k: TurnError(
                "529 overloaded", status="session.execution_failed"
            ),
        )
    elif kind == "repair":
        world.responses["planner"] = [lambda w, t, k: invalid]
    world.responses["planner.repair" if kind == "repair" else "planner"] = sequence
    saved = []

    def unstop(w):
        saved.append(dict(w.kv.get(KEY, {}).get("stopped_turn") or {}))
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [unstop]
    result = asyncio.run(
        engine._turn_with_repair("planner", "task", task, Answer, None)
    )
    assert result == {"value": 1}
    first, again = world.agent_calls[-2:]
    assert ctx.thread_status_calls == [first["kwargs"]["thread_key"]]
    assert again["step"].endswith(".restart1")
    assert again["text"] == (
        prompts.continue_after_stop_prompt(expected) if exists else expected
    )
    assert (again["kwargs"]["thread_key"] == first["kwargs"]["thread_key"]) == exists
    assert saved == [
        {"role": "planner", "label": "task", "thread": first["kwargs"]["thread_key"]}
    ]
    assert seen == [None]
    assert world.kv[KEY]["stopped_turn"] is None
    for call in world.agent_calls:
        assert call["kwargs"]["interrupt_on"] == {
            "event_type": EVENT_TYPE,
            "correlation_prefix": f"mi-issue-forge:linear:{world.tracker.issue.id}:stop:",
        }


def test_a_second_no_label_interrupt_is_a_failed_turn():
    world = happy_world()
    world.responses["implement"] = [interrupted, interrupted, DEFAULTS["implement"]]
    assert run(world)["status"] == "merged"
    assert [c["step"] for c in world.calls("implement")] == [
        "impl",
        "impl.restart1",
        "impl.retry",
    ]
    assert "Stopped" not in bodies(world)


def test_thread_status_failure_asks_then_starts_a_new_thread():
    world = happy_world()
    world.responses["implement"] = [interrupted, DEFAULTS["implement"]]
    world.humans["human"] = [resolve_human()]
    ctx = FakeContext(world)
    ctx.thread_status_script = [RuntimeError("unavailable")] * 3
    assert run(world, ctx=ctx)["status"] == "merged"
    first, again = world.calls("implement")
    assert len(ctx.thread_status_calls) == 3
    assert "human-1" in world.waits
    assert again["text"] == first["text"]
    assert again["kwargs"]["thread_key"] != first["kwargs"]["thread_key"]
    assert any(e["event"] == "mi_issue_forge_thread_status_failed" for e in ctx.logs)


def test_stop_right_before_a_turn_prevents_it_starting():
    world = happy_world()
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    world.tracker.human_add(labels.STOP)
    seen = []
    world.humans["stop"] = [_remove(labels.STOP, seen)]
    world.responses["planner"] = [lambda w, t, k: {"value": 1}]
    assert asyncio.run(
        engine._turn_with_repair("planner", "task", "task", Answer, None)
    ) == {"value": 1}
    assert seen == [(False, "", [labels.STOP])]
    assert len(world.agent_calls) == 1
    assert (
        world.tracker.log.index(
            next(e for e in world.tracker.log if e.get("kind") == "prompt")
        )
        > 0
    )


@pytest.mark.parametrize(
    "phase,role", [("loop", "review"), ("implementing", "implement")]
)
@pytest.mark.parametrize("exists", [True, False])
def test_mode_resume_uses_a_saved_thread_once_only_where_the_branch_survives(
    phase, role, exists
):
    world = happy_world()

    def stop_now(w, text, kwargs):
        w.tracker.human_add(labels.STOP)
        return interrupted(w, text, kwargs)

    def cancel(w):
        raise Stopped()

    world.responses[role] = [stop_now, DEFAULTS[role]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    saved = world.kv[KEY].get("stopped_turn")
    assert saved and world.kv[KEY]["phase"] == phase
    world.tracker.human_remove(labels.STOP)
    ctx = ResumeContext(world)
    ctx.thread_status_script = [exists]
    assert resume(world, ctx=ctx)["status"] == "merged"
    calls = world.calls(role)
    if phase == "loop":
        assert ctx.thread_status_calls == [saved["thread"]]
        assert (calls[-1]["kwargs"]["thread_key"] == saved["thread"]) == exists
        assert calls[-1]["text"].startswith("A person stopped") == exists
        assert calls[-1]["step"].endswith(".restart1")
    else:
        assert ctx.thread_status_calls == []
        assert calls[-1]["kwargs"]["thread_key"] != saved["thread"]
        assert not calls[-1]["text"].startswith("A person stopped")


@pytest.mark.parametrize(
    "ui,video,sentence",
    [
        (
            {"before_recording": True},
            "",
            "- When the fix works, make the same recording again (moment `after`).",
        ),
        (
            {"before_recording": True},
            "https://example.test/issue.mp4",
            "- When the fix works, record the steps the issue's video shows (moment `after`); if you cannot watch the video, use the steps the issue describes.",
        ),
        (
            {"before_recording": False},
            "",
            "- When the change works, record the new or changed UI (moment `after`).",
        ),
    ],
)
def test_ui_after_sentence_follows_the_before_state(ui, video, sentence):
    assert sentence in prompts._ui_verification(ui, video)


def test_a_failed_read_right_before_a_turn_asks_before_starting():
    world = happy_world()
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    get = world.tracker.get_issue
    failures = [3]

    def read(issue_id):
        if failures[0]:
            failures[0] -= 1
            raise RuntimeError("issue read unavailable")
        return get(issue_id)

    world.tracker.get_issue = read
    world.responses["planner"] = [lambda w, t, k: {"value": 1}]
    seen = []
    world.humans["human"] = [resolve_human(lambda w: seen.append(len(w.agent_calls)))]
    assert asyncio.run(
        engine._turn_with_repair("planner", "task", "task", Answer, None)
    ) == {"value": 1}
    assert seen == [0]
    assert len(world.agent_calls) == 1
