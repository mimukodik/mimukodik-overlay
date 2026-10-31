"""A person's stop interrupts every kind of turn without losing its task."""

import asyncio

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    GREEN,
    RED,
    FakeContext,
    TurnError,
    approve_review,
    request_changes,
    resolve_human,
)
from pydantic import BaseModel
from test_mi_issue_forge_engine import (
    BRANCH,
    CFG,
    bodies,
    happy_world,
    make_engine,
    run,
)
from test_mi_issue_forge_resume import (
    KEY,
    ResumeContext,
    Stopped,
    ThirdContext,
    resume,
    stopped_run,
)
from test_mi_issue_forge_stop import _remove

from workflows.mi_issue_forge import labels, prompts
from workflows.mi_issue_forge.events import EVENT_TYPE


class Answer(BaseModel):
    value: int


def interrupted(w, text, kwargs):
    return TurnError("stopped", reason="turn_interrupted")


def stop_now(w, text, kwargs):
    """The turn is interrupted by a person's stop."""
    w.tracker.human_add(labels.STOP)
    return interrupted(w, text, kwargs)


def cancel(w):
    raise Stopped()


def resolve_and_clear(w, text, kwargs):
    """The conflict agent resolves the conflict and pushes."""
    w.github.mergeable_states.clear()
    return DEFAULTS["conflict"](w, text, kwargs)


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
    # The restarted turn itself still finds the key: it goes when the turn
    # returns, so a stop inside it leaves the key for the continuation.
    assert seen == [saved[0]]
    assert world.kv[KEY]["stopped_turn"] is None
    for call in world.agent_calls:
        assert call["kwargs"]["interrupt_on"] == {
            "event_type": EVENT_TYPE,
            "correlation_prefix": f"mi-issue-forge:linear:{world.tracker.issue.id}:stop:",
        }


def test_two_no_label_interrupts_restart_at_once():
    world = happy_world()
    world.responses["implement"] = [interrupted, interrupted, DEFAULTS["implement"]]
    assert run(world)["status"] == "merged"
    assert [c["step"] for c in world.calls("implement")] == [
        "impl",
        "impl.restart1",
        "impl.restart2",
    ]
    assert "Stopped" not in bodies(world)


@pytest.mark.parametrize("exists,failures", [(True, 1), (False, 1), (True, 2)])
def test_thread_status_failure_asks_again_and_replays(exists, failures):
    world = happy_world()
    world.responses["implement"] = [interrupted, DEFAULTS["implement"]]
    world.humans["human"] = [resolve_human() for _ in range(failures)]
    ctx = FakeContext(world)
    ctx.thread_status_script = [RuntimeError("unavailable")] * (3 * failures) + [exists]
    first_result = run(world, ctx=ctx)
    assert first_result["status"] == "merged"
    first, again = world.calls("implement")
    assert len(ctx.thread_status_calls) == 3 * failures + 1
    assert (again["kwargs"]["thread_key"] == first["kwargs"]["thread_key"]) == exists
    assert again["text"] == (
        prompts.continue_after_stop_prompt(first["text"]) if exists else first["text"]
    )
    notice = "The sandbox is gone, so work will continue in a new sandbox."
    assert bodies(world).count(notice) == (0 if exists else 1)
    before = bodies(world)
    replay = FakeContext(world, memo=dict(ctx.memo))
    assert run(world, CFG, replay) == first_result
    assert replay.thread_status_calls == []
    assert bodies(world) == before


def test_the_thread_status_failure_is_logged_once_inside_its_step():
    # The log belongs to the step: a replay reads the step's answer from its
    # checkpoints and must not write the log again.
    world = happy_world()
    world.responses["implement"] = [interrupted, DEFAULTS["implement"]]
    world.humans["human"] = [resolve_human()]
    ctx = FakeContext(world)
    ctx.thread_status_script = [RuntimeError("unavailable")] * 3
    first = run(world, ctx=ctx)
    assert first["status"] == "merged"
    failures = [
        e for e in ctx.logs if e["event"] == "mi_issue_forge_thread_status_failed"
    ]
    assert len(failures) == 1

    replay = FakeContext(world, memo=dict(ctx.memo))
    assert run(world, CFG, replay) == first
    assert not any(
        e["event"] == "mi_issue_forge_thread_status_failed" for e in replay.logs
    )


def test_stop_right_before_a_turn_prevents_it_starting():
    world = happy_world()
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    world.tracker.human_add(labels.STOP)
    seen = []
    seen_calls = []

    def remove(w):
        seen_calls.append(len(w.agent_calls))
        _remove(labels.STOP, seen)(w)

    world.humans["stop"] = [remove]
    world.responses["planner"] = [lambda w, t, k: {"value": 1}]
    assert asyncio.run(
        engine._turn_with_repair("planner", "task", "task", Answer, None)
    ) == {"value": 1}
    assert seen_calls == [0]
    assert seen == [(False, "", [labels.STOP])]
    assert len(world.agent_calls) == 1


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
        assert ctx.thread_status_calls == [saved["thread"]]
        assert (calls[-1]["kwargs"]["thread_key"] == saved["thread"]) == exists
        assert calls[-1]["text"].startswith("A person stopped") == exists
        if exists:
            assert calls[-1]["step"].endswith(".restart1")
        else:
            assert calls[-1]["text"] == calls[-2]["text"].replace(
                BRANCH, "mi-issue-forge/eng-1-task0002"
            )
            assert (
                "The sandbox is gone, so the implementation starts again in a new sandbox on a new branch."
                in bodies(world)
            )


def test_a_resumed_restart_stopped_in_its_turn_keeps_the_saved_thread():
    # The mode switch stops the resumed run after the restarted turn is due,
    # inside the platform call, so the saved key must stay with the state; a
    # later resume asks the platform about the saved thread again.
    world = happy_world()

    def cancel_turn(w, text, kwargs):
        raise Stopped()

    world.responses["review"] = [stop_now, DEFAULTS["review"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    saved = world.kv[KEY]["stopped_turn"]
    assert saved and (saved["role"], saved["label"]) == ("review", "review")
    world.responses["review"] = [cancel_turn, DEFAULTS["review"]]
    ctx = ResumeContext(world)
    ctx.thread_status_script = [True]
    with pytest.raises(Stopped):
        resume(world, ctx=ctx)
    assert world.kv[KEY]["stopped_turn"] == saved

    third = ThirdContext(world)
    third.thread_status_script = [True]
    assert resume(world, ctx=third, stopped="task-0002-efgh")["status"] == "merged"
    assert third.thread_status_calls == [saved["thread"]]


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


def test_a_resumed_gate_that_goes_back_to_the_loop_forgets_the_saved_thread():
    world = happy_world()
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Use the new icon.")
    ]
    world.responses["fix"] = [stop_now, DEFAULTS["fix"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    assert world.kv[KEY]["phase"] == "review_gate"
    saved = world.kv[KEY]["stopped_turn"]
    assert saved and (saved["role"], saved["label"]) == ("fix", "changes")
    # A push while nothing runs: the branch the saved key was for is gone.
    world.github.push("acme/api", BRANCH)
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Use a shorter label."),
        approve_review,
    ]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == []
    again = world.calls("fix")[-1]
    assert "restart" not in again["step"]
    assert not again["text"].startswith("A person stopped")


def test_a_resumed_loop_forgets_a_saved_thread_its_first_pass_does_not_use():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.responses["ci_fix"] = [stop_now, DEFAULTS["ci_fix"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    assert world.kv[KEY]["phase"] == "loop"
    saved = world.kv[KEY]["stopped_turn"]
    assert saved and (saved["role"], saved["label"]) == ("ci_fix", "cifix")
    # The failed check passes when it is read again: the first pass needs no
    # CI fix turn, so no turn of it uses the saved key.
    world.github.ci[world.kv[KEY]["prs"][0]["head_sha"]] = [list(GREEN)]
    # The fix turn at Gate 2 pushes a head whose checks fail: the next round
    # has a CI fix turn with the saved role and base label.
    world.github.ci_by_repo["acme/api"] = [RED]
    world.humans["review"] = [
        request_changes(labels.REVIEW_CHANGES, "Use the new icon."),
        approve_review,
    ]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == []
    cifix = world.calls("ci_fix")[-1]
    assert "restart" not in cifix["step"]
    assert not cifix["text"].startswith("A person stopped")


def test_a_resumed_loop_forgets_a_saved_thread_when_the_merge_changes_it():
    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.responses["ci_fix"] = [stop_now, DEFAULTS["ci_fix"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    assert world.kv[KEY]["phase"] == "loop"
    saved = world.kv[KEY]["stopped_turn"]
    assert saved and (saved["role"], saved["label"]) == ("ci_fix", "cifix")
    # The failed check passes when it is read again: the first pass needs no
    # CI fix turn, so no turn of it uses the saved key.
    world.github.ci[world.kv[KEY]["prs"][0]["head_sha"]] = [list(GREEN)]
    # Gate 2 is approved, but the base moved: the merge updates the branch
    # and the new head fails CI, so the next round has a CI fix turn with the
    # saved role and base label. The key is not for that round.
    world.github.ci_by_repo["acme/api"] = [RED]
    world.github.mergeable_states["acme/api"] = ["behind"]
    update = world.github.update_branch

    def update_and_advance(full_name, number, sha):
        world.github.advance_mergeable(full_name)
        return update(full_name, number, sha)

    world.github.update_branch = update_and_advance
    world.humans["review"] = [approve_review, approve_review]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == []
    cifix = world.calls("ci_fix")[-1]
    assert "restart" not in cifix["step"]


def test_a_restart_without_a_label_keeps_another_turns_saved_thread():
    world = happy_world()
    world.responses["review"] = [stop_now, DEFAULTS["review"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    saved = world.kv[KEY]["stopped_turn"]
    assert saved and (saved["role"], saved["label"]) == ("review", "review")
    # After the stop the head's checks fail: the resumed run's first pass has
    # a CI fix turn. Its stop label is gone already, so it restarts at once,
    # and that restart must not clear the review turn's key.
    world.github.ci[world.kv[KEY]["prs"][0]["head_sha"]] = [list(RED)]
    world.responses["ci_fix"] = [interrupted, DEFAULTS["ci_fix"]]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert world.calls("ci_fix")[-1]["step"].endswith("cifix.restart1")
    assert ctx.thread_status_calls.count(saved["thread"]) == 1
    review = world.calls("review")[-1]
    assert review["step"].endswith(".restart1")
    assert review["text"].startswith("A person stopped")
    assert review["kwargs"]["thread_key"] == saved["thread"]


@pytest.mark.parametrize("where", ["gate", "merge"])
def test_mode_resume_uses_a_saved_thread_in_the_gate_and_merge_turns(where):
    world = happy_world()
    if where == "gate":
        world.humans["review"] = [
            request_changes(labels.REVIEW_CHANGES, "Use the new icon.")
        ]
        world.responses["fix"] = [stop_now, DEFAULTS["fix"]]
    else:
        world.github.mergeable_states["acme/api"] = ["dirty"]
        world.responses["conflict"] = [stop_now, resolve_and_clear]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    world.tracker.human_remove(labels.STOP)
    assert world.kv[KEY]["phase"] == ("review_gate" if where == "gate" else "merging")
    saved = world.kv[KEY]["stopped_turn"]
    role, label = ("fix", "changes") if where == "gate" else ("conflict", "conflict")
    assert saved and (saved["role"], saved["label"]) == (role, label)
    world.humans["review"] = [approve_review]
    ctx = ResumeContext(world)
    ctx.thread_status_script = [True]
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == [saved["thread"]]
    turn = world.calls(role)[-1]
    assert turn["step"].endswith(".restart1")
    assert turn["text"].startswith("A person stopped")
    assert turn["kwargs"]["thread_key"] == saved["thread"]
