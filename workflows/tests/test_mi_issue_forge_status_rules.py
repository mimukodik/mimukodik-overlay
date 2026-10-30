"""Status changes during an active forge run."""

import dataclasses

from _mi_issue_forge_fakes import DEFAULTS
from test_mi_issue_forge_engine import CFG, happy_world, run


def test_backlog_during_implementation_is_restored():
    world = happy_world()

    def change_status(w, thread, kwargs):
        w.tracker.issue = dataclasses.replace(
            w.tracker.issue, status_name="Backlog", status_kind="backlog"
        )
        return DEFAULTS["implement"](w, thread, kwargs)

    world.responses["implement"] = [change_status]
    result = run(world, dataclasses.replace(CFG))
    assert result["status"] == "merged"
    assert world.roles().count("implement") == 1
    assert not any(".restart" in call["step"] for call in world.agent_calls)
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]
    assert (
        sum("Status set back to In Progress" in b for b in world.tracker.bodies()) == 1
    )


def test_started_status_names_are_enforced_exactly():
    import asyncio

    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import messages as M

    for name in ("Backlog", "In Review", "Duplicate", "Done"):
        world = happy_world()
        world.tracker.human_status(name)
        engine = make_engine(world, dataclasses.replace(CFG))
        engine._started = True
        asyncio.run(engine.guard())
        assert world.tracker.issue.status_name == "In Progress"
        assert world.tracker.bodies() == [
            M.status_restored(name, "In Progress", "Canceled")
        ]


def test_triage_restores_previous_status_and_then_enforces_the_rule():
    import asyncio

    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.tracker.human_status("Backlog")
    world.tracker.human_status("Triage")
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    asyncio.run(engine.guard())
    assert world.tracker.statuses == ["Backlog", "in_progress"]
    assert world.tracker.bodies() == [
        M.triage_restored("Backlog"),
        M.status_restored("Backlog", "In Progress", "Canceled"),
    ]


def test_linear_status_history_resolves_names_and_sorts():
    from test_mi_issue_forge_units import ISSUE, FakeGraphQL

    from workflows.mi_issue_forge.linear_tracker import LinearTracker

    gql = FakeGraphQL(
        {
            "ForgeHumanHistory": {
                "issue": {
                    "history": {
                        "nodes": [
                            {
                                "createdAt": "2",
                                "fromStateId": "missing",
                                "toStateId": "b",
                            },
                            {"createdAt": "0", "addedLabelIds": ["label"]},
                            {"createdAt": "1", "fromStateId": "a", "toStateId": "b"},
                        ]
                    }
                }
            },
            "ForgeTeamStates": {
                "team": {
                    "states": {
                        "nodes": [
                            {"id": "a", "name": "Triage"},
                            {"id": "b", "name": "In Progress"},
                        ]
                    }
                }
            },
        }
    )
    assert LinearTracker(gql).status_history(ISSUE) == [
        {"from": "Triage", "to": "In Progress", "at": "1"},
        {"from": "", "to": "In Progress", "at": "2"},
    ]


def test_resume_restores_triage_then_continues_saved_phase():
    from _mi_issue_forge_fakes import approve_review
    from test_mi_issue_forge_resume import resume, stop, stopped_run

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world, dataclasses.replace(CFG))
    world.tracker.human_status("Triage")
    calls = len(world.agent_calls)
    world.humans["review"] = [approve_review]
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    comments = world.tracker.bodies()
    assert next(
        i for i, b in enumerate(comments) if "Pixi is continuing" in b
    ) < comments.index(M.triage_restored("In Progress"))
    assert all(c["role"] != "planner" for c in world.agent_calls[calls:])


def test_resume_restores_canceled_from_triage_and_deletes_state():
    from test_mi_issue_forge_resume import KEY, resume, stop, stopped_run

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world, dataclasses.replace(CFG))
    world.tracker.human_status("Canceled")
    world.tracker.human_status("Triage")
    result = resume(world, dataclasses.replace(CFG))
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert M.triage_restored("Canceled") in world.tracker.bodies()
    assert KEY not in world.kv


def test_resume_triage_without_state_uses_history():
    from test_mi_issue_forge_resume import resume

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.tracker.human_status("In Progress")
    world.tracker.human_status("Triage")
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    comments = world.tracker.bodies()
    assert comments.index(M.triage_restored("In Progress")) < next(
        i for i, b in enumerate(comments) if "mi-issue-forge-run:" in b
    )
    assert world.roles().count("planner") == 1
    assert not any(s.endswith(":grace.wait") for s in world.sleeps)


def test_resume_triage_without_start_history_keeps_grace():
    from test_mi_issue_forge_resume import resume

    world = happy_world()
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    assert sum(s.endswith(":grace.wait") for s in world.sleeps) == 1


def test_triage_reread_already_restored_does_not_write_or_comment():
    import asyncio

    from test_mi_issue_forge_engine import make_engine

    world = happy_world()
    world.tracker.human_status("In Progress")
    world.tracker.human_status("Triage")
    issue = world.tracker.issue
    world.tracker.human_status("In Progress")
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    asyncio.run(engine._keep_in_progress(issue))
    assert world.tracker.statuses == []
    assert world.tracker.bodies() == []


def test_pending_restore_comment_survives_switch_after_write():
    import pytest
    from test_mi_issue_forge_resume import Stopped, resume

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    original = world.tracker.set_status

    def switch_after_write(issue, name):
        result = original(issue, name)
        if name == "In Progress" and len(world.tracker.statuses) == 2:
            raise Stopped()
        return result

    def change(w, thread, kwargs):
        w.tracker.human_status("Backlog")
        return DEFAULTS["implement"](w, thread, kwargs)

    world.tracker.set_status = switch_after_write
    world.responses["implement"] = [change]
    with pytest.raises(Stopped):
        run(world, dataclasses.replace(CFG))
    world.tracker.set_status = original
    world.responses["implement"] = []
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    assert (
        world.tracker.bodies().count(
            M.status_restored("Backlog", "In Progress", "Canceled")
        )
        == 1
    )


def test_pending_restore_comment_is_not_duplicated_after_switch():
    import pytest
    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_resume import Stopped, resume

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    body = M.status_restored("Backlog", "In Progress", "Canceled")

    class SwitchContext(FakeContext):
        async def kv_put(self, key, value, **kwargs):
            if (
                key.startswith("linear:")
                and body in world.tracker.bodies()
                and not value.get("status_note")
            ):
                raise Stopped()
            return await super().kv_put(key, value, **kwargs)

    def change(w, thread, kwargs):
        w.tracker.human_status("Backlog")
        return DEFAULTS["implement"](w, thread, kwargs)

    world.responses["implement"] = [change]
    with pytest.raises(Stopped):
        run(world, dataclasses.replace(CFG), SwitchContext(world))
    world.responses["implement"] = []
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    assert world.tracker.bodies().count(body) == 1


def test_stop_wait_defers_backlog_restoration_until_label_removed():
    import asyncio

    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.tracker.human_status("In Progress")
    world.tracker.human_add(labels.STOP)
    observed = []

    def change(w):
        w.tracker.human_status("Backlog")
        observed.append((list(w.tracker.statuses), list(w.tracker.bodies())))

    def remove(w):
        observed.append((list(w.tracker.statuses), list(w.tracker.bodies())))
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [change]
    world.on_sleep = lambda w, name: remove(w) if name.endswith(":stop.wait") else None
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    asyncio.run(engine.guard())
    body = M.status_restored("Backlog", "In Progress", "Canceled")
    assert all(not statuses and body not in comments for statuses, comments in observed)
    assert world.tracker.statuses == ["in_progress"]
    assert world.tracker.bodies().count(body) == 1


def test_stop_wait_defers_cancellation_until_label_removed():
    import asyncio

    import pytest
    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge.engine import StopRun

    world = happy_world()
    world.tracker.human_status("In Progress")
    world.tracker.human_add(labels.STOP)
    looks = []

    def cancel(w):
        w.tracker.human_status("Canceled")
        looks.append("canceled")

    def remove(w):
        looks.append(w.tracker.issue.status_name)
        w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [cancel]
    world.on_sleep = lambda w, name: remove(w) if name.endswith(":stop.wait") else None
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    with pytest.raises(StopRun) as stopped:
        asyncio.run(engine.guard())
    assert stopped.value.reason == "finished"
    assert looks == ["canceled", "Canceled"]


def test_unreadable_triage_history_asks_for_help_without_guessing():
    import asyncio

    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import make_engine

    for moves, detail in (
        ([], "the Linear history has no move into Triage"),
        (
            [{"from": "", "to": "Triage", "at": "1"}],
            "the newest move into Triage in the Linear history has no previous status",
        ),
    ):
        world = happy_world()
        world.tracker.moves = moves
        world.humans["human"] = [
            resolve_human(lambda w: w.tracker.human_status("In Progress"))
        ]
        engine = make_engine(world, dataclasses.replace(CFG))
        engine._started = True
        asyncio.run(engine.guard())
        comments = world.tracker.bodies()
        assert (
            sum(
                "I could not read the status this issue had before Triage." in b
                for b in comments
            )
            == 1
        )
        assert any(f"ENG-1: {detail}" in b for b in comments)
        assert world.tracker.statuses == []


def test_failed_restore_asks_once_then_retries_without_recursion():
    import asyncio

    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.tracker.human_status("Backlog")
    original = world.tracker.set_status
    attempts = []

    def flaky(issue, name):
        attempts.append(name)
        if len(attempts) <= 3:
            raise RuntimeError("write failed")
        return original(issue, name)

    world.tracker.set_status = flaky
    world.humans["human"] = [resolve_human()]
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    asyncio.run(engine.guard())
    assert len(attempts) == 4
    assert (
        sum(
            "status.restore" in b and "write failed" in b
            for b in world.tracker.bodies()
        )
        == 1
    )
    assert (
        world.tracker.bodies().count(
            M.status_restored("Backlog", "In Progress", "Canceled")
        )
        == 1
    )


def test_in_review_at_plan_gate_is_restored_before_approval():
    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.gate_timeouts = 1
    world.on_gate_timeout = lambda w: w.tracker.human_status("In Review")
    assert run(world, dataclasses.replace(CFG))["status"] == "merged"
    assert (
        world.tracker.bodies().count(
            M.status_restored("In Review", "In Progress", "Canceled")
        )
        == 1
    )
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]


def test_done_during_review_is_restored_before_merge():
    from workflows.mi_issue_forge import messages as M

    world = happy_world()

    def change(w, thread, kwargs):
        w.tracker.human_status("Done")
        return DEFAULTS["review"](w, thread, kwargs)

    world.responses["review"] = [change]
    assert run(world, dataclasses.replace(CFG))["status"] == "merged"
    assert (
        world.tracker.bodies().count(
            M.status_restored("Done", "In Progress", "Canceled")
        )
        == 1
    )
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]


def test_triage_during_review_gate_is_restored_and_merge_continues():
    from _mi_issue_forge_fakes import approve_review

    from workflows.mi_issue_forge import messages as M

    world = happy_world()

    def move_then_approve(w):
        w.tracker.human_status("Triage")
        approve_review(w)

    world.humans["review"] = [move_then_approve]
    assert run(world, dataclasses.replace(CFG))["status"] == "merged"
    assert world.tracker.bodies().count(M.triage_restored("In Progress")) == 1
    assert not any("Status set back" in body for body in world.tracker.bodies())
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]


def test_stop_wait_restores_triage_to_backlog_then_in_progress():
    import asyncio

    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.tracker.human_status("In Progress")
    world.tracker.human_add(labels.STOP)
    observed = []

    def change(w):
        w.tracker.human_status("Backlog")
        w.tracker.human_status("Triage")
        observed.append(list(w.tracker.statuses))

    def remove(w, name):
        if name.endswith(":stop.wait"):
            observed.append(list(w.tracker.statuses))
            w.tracker.human_remove(labels.STOP)

    world.humans["stop"] = [change]
    world.on_sleep = remove
    engine = make_engine(world, dataclasses.replace(CFG))
    engine._started = True
    asyncio.run(engine.guard())
    assert observed == [[], []]
    assert world.tracker.statuses == ["Backlog", "in_progress"]
    comments = world.tracker.bodies()
    assert comments.index(M.triage_restored("Backlog")) < comments.index(
        M.status_restored("Backlog", "In Progress", "Canceled")
    )


def test_before_start_done_ends_and_triage_is_untouched():
    import asyncio

    import pytest
    from test_mi_issue_forge_engine import make_engine

    from workflows.mi_issue_forge.engine import StopRun

    world = happy_world()
    engine = make_engine(world, dataclasses.replace(CFG))
    asyncio.run(engine.guard())
    assert world.tracker.statuses == []
    assert world.tracker.bodies() == []
    world.tracker.human_status("Done")
    with pytest.raises(StopRun) as stopped:
        asyncio.run(engine.guard())
    assert stopped.value.reason == "finished"


def test_duplicate_during_implementation_is_restored_and_run_continues():
    from workflows.mi_issue_forge import messages as M

    world = happy_world()

    def change(w, thread, kwargs):
        w.tracker.human_status("Duplicate")
        return DEFAULTS["implement"](w, thread, kwargs)

    world.responses["implement"] = [change]
    assert run(world, dataclasses.replace(CFG))["status"] == "merged"
    assert (
        world.tracker.bodies().count(
            M.status_restored("Duplicate", "In Progress", "Canceled")
        )
        == 1
    )
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]


def test_done_during_first_slot_help_ends_before_start():
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_concurrency import busy

    world = happy_world()
    busy(world, "a", "b")

    def outage(w, name):
        if name.endswith(":grace.wait"):
            w.slot_store_down = True

    def close(w):
        assert w.tracker.issue.status_name == "Triage"
        assert w.tracker.statuses == []
        w.slot_store_down = False
        w.tracker.human_status("Done")

    world.on_sleep = outage
    world.humans["human"] = [resolve_human(close)]
    result = run(world, dataclasses.replace(CFG))
    assert (result["status"], result["reason"]) == ("stopped", "finished")
    assert world.tracker.statuses == []


def test_pending_restore_replays_write_after_switch_before_write():
    import pytest
    from test_mi_issue_forge_resume import Stopped, resume

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    original = world.tracker.set_status

    def switch(issue, name):
        if name == "In Progress" and issue.status_name == "Backlog":
            raise Stopped()
        return original(issue, name)

    def change(w, thread, kwargs):
        w.tracker.human_status("Backlog")
        return DEFAULTS["implement"](w, thread, kwargs)

    world.tracker.set_status = switch
    world.responses["implement"] = [change]
    with pytest.raises(Stopped):
        run(world, dataclasses.replace(CFG))
    world.tracker.set_status = original
    world.responses["implement"] = []
    assert resume(world, dataclasses.replace(CFG))["status"] == "merged"
    assert world.tracker.statuses == ["in_progress", "in_progress", "done"]
    assert (
        world.tracker.bodies().count(
            M.status_restored("Backlog", "In Progress", "Canceled")
        )
        == 1
    )


def test_terminal_triage_restore_notification_survives_switch():
    import pytest
    from test_mi_issue_forge_resume import KEY, Stopped, resume, stop, stopped_run

    from workflows.mi_issue_forge import messages as M

    for terminal in ("Canceled", "Done"):
        world = happy_world()
        world.humans["review"] = [stop]
        stopped_run(world, dataclasses.replace(CFG))
        world.tracker.human_status(terminal)
        world.tracker.human_status("Triage")
        original = world.tracker.comment
        body = M.triage_restored(terminal)

        def switch(issue, text, *args, body=body, original=original, **kwargs):
            if text == body:
                raise Stopped()
            return original(issue, text, *args, **kwargs)

        world.tracker.comment = switch
        with pytest.raises(Stopped):
            resume(world, dataclasses.replace(CFG))
        world.tracker.comment = original
        result = resume(world, dataclasses.replace(CFG), stopped="task-0002-efgh")
        assert (result["status"], result["reason"]) == ("skipped", "finished")
        assert world.tracker.bodies().count(body) == 1
        assert KEY not in world.kv


def test_resume_merge_help_restores_status_with_remaining_pull_request():
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import AUTO
    from test_mi_issue_forge_resume import resume, stop, stopped_run

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.plan_repos = ["acme/api", "acme/web"]
    original = world.github.merge_pull

    def fail_second(repo, number, **kwargs):
        if repo == "acme/web":
            raise RuntimeError("merge unavailable")
        return original(repo, number, **kwargs)

    world.github.merge_pull = fail_second
    world.humans["human"] = [stop]
    stopped_run(world, dataclasses.replace(AUTO))
    world.github.merge_pull = original
    world.tracker.human_status("Backlog")
    world.humans["human"] = [resolve_human()]
    assert resume(world, dataclasses.replace(AUTO))["status"] == "merged"
    comments = world.tracker.bodies()
    expected = M.still_merging(
        [
            {
                "repo": "acme/web",
                "number": 2,
                "url": "https://github.com/acme/web/pull/2",
            }
        ],
        "Backlog",
        "In Progress",
        "Canceled",
    )
    assert comments.count(expected) == 1
    assert M.status_restored("Backlog", "In Progress", "Canceled") not in comments


def test_finished_resume_does_not_replay_pending_status_write():
    import pytest
    from test_mi_issue_forge_resume import Stopped, resume

    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    original = world.tracker.set_status

    def switch(issue, name):
        if issue.status_name == "Done" and name == "In Progress":
            raise Stopped()
        return original(issue, name)

    def change(w, thread, kwargs):
        w.tracker.human_status("Done")
        return DEFAULTS["implement"](w, thread, kwargs)

    world.tracker.set_status = switch
    world.responses["implement"] = [change]
    with pytest.raises(Stopped):
        run(world, dataclasses.replace(CFG))
    world.tracker.set_status = original
    result = resume(world, dataclasses.replace(CFG))
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert world.tracker.issue.status_name == "Done"
    assert world.tracker.statuses == ["in_progress"]
    assert (
        world.tracker.bodies().count(
            M.status_restored("Done", "In Progress", "Canceled")
        )
        == 1
    )


def test_terminal_note_failure_keeps_state_until_help_is_answered():
    import pytest
    from test_mi_issue_forge_resume import (
        KEY,
        Stopped,
        ThirdContext,
        entries_for_me,
        resume,
        stop,
        stopped_run,
    )

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge import messages as M

    world = happy_world()
    world.humans["review"] = [stop]
    stopped_run(world, dataclasses.replace(CFG))
    world.tracker.human_status("Canceled")
    world.tracker.human_status("Triage")
    original = world.tracker.comment
    body = M.triage_restored("Canceled")

    def switch(issue, text, *args, **kwargs):
        if text == body:
            raise Stopped()
        return original(issue, text, *args, **kwargs)

    world.tracker.comment = switch
    with pytest.raises(Stopped):
        resume(world, dataclasses.replace(CFG))

    attempts = []

    def fail(issue, text, *args, **kwargs):
        if text == body:
            attempts.append(text)
            raise RuntimeError("comment unavailable")
        return original(issue, text, *args, **kwargs)

    world.tracker.comment = fail
    world.humans["human"] = [stop]
    with pytest.raises(Stopped):
        resume(world, dataclasses.replace(CFG), stopped="task-0002-efgh")
    assert len(attempts) > 1
    assert world.kv[KEY]["status_note"]["body"] == body
    assert labels.NEEDS_HUMAN in world.tracker.label_names
    world.tracker.comment = original
    world.tracker.human_remove(labels.NEEDS_HUMAN)
    result = resume(
        world,
        dataclasses.replace(CFG),
        stopped="task-0002-efgh",
        ctx=ThirdContext(world),
    )
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert world.tracker.bodies().count(body) == 1
    assert KEY not in world.kv
    assert entries_for_me(world) == 0


def test_terminal_note_help_answered_without_another_switch_leaves_no_slot(monkeypatch):
    import pytest
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_resume import Stopped, ThirdContext, entries_for_me, resume

    from workflows.mi_issue_forge import messages as M
    from workflows.mi_issue_forge.engine import ForgeEngine

    world = happy_world()
    from test_mi_issue_forge_resume import stop, stopped_run

    acquisitions = []
    acquire = ForgeEngine.acquire_slot

    async def track_acquire(engine, *args, **kwargs):
        if engine._terminal_note_recovery:
            acquisitions.append(engine._owner)
        return await acquire(engine, *args, **kwargs)

    monkeypatch.setattr(ForgeEngine, "acquire_slot", track_acquire)
    world.humans["review"] = [stop]
    stopped_run(world, dataclasses.replace(CFG))
    world.tracker.human_status("Canceled")
    world.tracker.human_status("Triage")
    original = world.tracker.comment
    body = M.triage_restored("Canceled")

    def switch(issue, text, *args, **kwargs):
        if text == body:
            raise Stopped()
        return original(issue, text, *args, **kwargs)

    world.tracker.comment = switch
    with pytest.raises(Stopped):
        resume(world, dataclasses.replace(CFG))

    def fail_once_help(issue, text, *args, **kwargs):
        if text == body and not world.humans.get("answered"):
            raise RuntimeError("comment unavailable")
        return original(issue, text, *args, **kwargs)

    def answer_help(w):
        w.humans["answered"] = [True]
        resolve_human()(w)

    world.tracker.comment = fail_once_help
    world.humans["human"] = [answer_help]
    result = resume(
        world,
        dataclasses.replace(CFG),
        stopped="task-0002-efgh",
        ctx=ThirdContext(world),
    )
    assert (result["status"], result["reason"]) == ("skipped", "finished")
    assert world.tracker.bodies().count(body) == 1
    assert entries_for_me(world) == 0
    assert acquisitions == []


def test_finished_resume_releases_its_own_holder_and_queue_entry():
    from test_mi_issue_forge_resume import entries_for_me, resume

    for place in ("holders", "queue"):
        world = happy_world()
        world.tracker.human_status("Canceled")
        issue_id = world.tracker.issue.id
        entry = {"issue": issue_id, "owner": "task-0002-efgh", "kind": "regular"}
        world.kv["slots:linear"] = {
            "holders": {issue_id: entry} if place == "holders" else {},
            "queue": [entry] if place == "queue" else [],
        }
        assert entries_for_me(world) == 1
        result = resume(world, dataclasses.replace(CFG))
        assert (result["status"], result["reason"]) == ("skipped", "finished")
        assert entries_for_me(world) == 0
