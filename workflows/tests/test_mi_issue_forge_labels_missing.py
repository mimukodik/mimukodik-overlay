"""Missing labels are reported after checking the issue's scopes again."""

import pytest
from test_mi_issue_forge_units import ISSUE, FakeGraphQL

from workflows.mi_issue_forge.linear_tracker import LinearTracker


def test_missing_label_is_refreshed_before_add():
    reads = []

    def labels(_variables):
        reads.append(1)
        nodes = (
            []
            if len(reads) == 1
            else [{"id": "new", "name": "pixi-working", "team": {"id": "team-1"}}]
        )
        return {"issueLabels": {"nodes": nodes}}

    gql = FakeGraphQL(
        {"ForgeLabels": labels, "ForgeAddLabel": {"issueAddLabel": {"success": True}}}
    )
    LinearTracker(gql).add_label(ISSUE, "pixi-working")
    assert len(reads) == 2
    assert gql.calls[-1][1]["labelId"] == "new"


def test_remove_missing_label_raises_named_error():
    from workflows.mi_issue_forge.tracker import MissingLabelError

    gql = FakeGraphQL({"ForgeLabels": {"issueLabels": {"nodes": []}}})
    with pytest.raises(MissingLabelError, match="does not exist in team ENG") as exc:
        LinearTracker(gql).remove_label(ISSUE, "pixi-working")
    assert (exc.value.team, exc.value.label) == ("ENG", "pixi-working")
    assert len(gql.calls) == 2


def test_other_team_does_not_hide_missing_issue_team():
    from workflows.mi_issue_forge.tracker import MissingLabelError

    reads = []

    def labels(_variables):
        reads.append(1)
        team = "team-1" if len(reads) >= 3 else "team-2"
        return {
            "issueLabels": {
                "nodes": [{"id": team, "name": "pixi-working", "team": {"id": team}}]
            }
        }

    gql = FakeGraphQL(
        {"ForgeLabels": labels, "ForgeAddLabel": {"issueAddLabel": {"success": True}}}
    )
    tracker = LinearTracker(gql)
    with pytest.raises(MissingLabelError):
        tracker.add_label(ISSUE, "pixi-working")
    tracker.add_label(ISSUE, "pixi-working")
    assert gql.calls[-1][1]["labelId"] == "team-1"


def test_mutation_failure_checks_whether_label_was_deleted():
    from workflows.mi_issue_forge.linear_tracker import LinearTrackerError
    from workflows.mi_issue_forge.tracker import MissingLabelError

    for deleted in (True, False):
        reads = []

        def labels(_variables, reads=reads, deleted=deleted):
            reads.append(1)
            nodes = (
                []
                if deleted and len(reads) > 1
                else [{"id": "old", "name": "pixi-working", "team": {"id": "team-1"}}]
            )
            return {"issueLabels": {"nodes": nodes}}

        gql = FakeGraphQL(
            {
                "ForgeLabels": labels,
                "ForgeAddLabel": {"issueAddLabel": {"success": False}},
            }
        )
        with pytest.raises(MissingLabelError if deleted else LinearTrackerError):
            LinearTracker(gql).add_label(ISSUE, "pixi-working")
        assert len(reads) == 2


def test_label_actor_refreshes_missing_scopes():
    gql = FakeGraphQL({"ForgeLabels": {"issueLabels": {"nodes": []}}})
    actor = LinearTracker(gql).label_actor(ISSUE, "pixi-needs-human", removed=True)
    assert not actor.added and not actor.by_human
    assert len(gql.calls) == 2


def test_missing_working_label_asks_then_retries():
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {labels.WORKING}

    def fix(w):
        assert labels.NEEDS_HUMAN in w.tracker.label_names
        w.tracker.create_label(labels.WORKING)

    world.humans["human"] = [resolve_human(fix)]
    assert run(world)["status"] == "merged"
    assert ("add", labels.WORKING) in world.tracker.label_events
    comments = [
        body for body in world.tracker.bodies() if "does not exist in team ENG" in body
    ]
    assert len(comments) == 1
    assert (
        "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name"
        in comments[0]
    )


def test_missing_help_label_requires_a_later_human_removal():
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {
        labels.WORKING,
        labels.NEEDS_HUMAN,
    }

    def fix(w):
        w.tracker.create_label(labels.WORKING)
        w.tracker.create_label(labels.NEEDS_HUMAN)
        w.tracker.human_add(labels.NEEDS_HUMAN)
        w.clock.now()
        w.tracker.human_remove(labels.NEEDS_HUMAN)

    world.humans["human"] = [fix]
    assert run(world)["status"] == "merged"
    assert any(
        "I could not add the `pixi-needs-human` label" in body
        for body in world.tracker.bodies()
    )


def test_working_deleted_before_gate_is_removed_after_help():
    from _mi_issue_forge_fakes import FakeContext, default_plan, resolve_human
    from test_mi_issue_forge_engine import CFG, happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)

    def plan(w, _text, _kwargs):
        w.tracker.delete_label(labels.WORKING)
        return default_plan(["acme/api"])

    world.responses["planner"] = [plan]
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.WORKING))
    ]
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    removes = [n for n in ctx.step_names if n.startswith("working.run.remove.")]
    assert len(removes) >= 2 and removes[0] != removes[1]
    assert (
        sum(
            "The label `pixi-working` does not exist in team ENG." in b
            for b in world.tracker.bodies()
        )
        == 1
    )
    assert sum("📝 **Plan**" in b for b in world.tracker.bodies()) == 1


def test_stale_label_deleted_before_removal_is_retried():
    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)
    world.tracker.human_add(labels.PLAN_READY)
    world.tracker.delete_label(labels.PLAN_READY)
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.PLAN_READY))
    ]
    assert run(world)["status"] == "merged"
    assert (
        sum(
            "The label `pixi-plan-ready` does not exist" in b
            for b in world.tracker.bodies()
        )
        == 1
    )
    assert ("remove", labels.PLAN_READY) in world.tracker.label_events


def test_known_labels_run_without_creation():
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)
    assert not hasattr(world.tracker, "ensure_" + "labels")
    assert run(world)["status"] == "merged"


def test_missing_help_label_rejects_absence_app_and_old_removal():
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {
        labels.WORKING,
        labels.NEEDS_HUMAN,
    }
    world.tracker.human_remove(labels.NEEDS_HUMAN)
    world.clock.now()
    observations = []

    def absent(w):
        observations.append("absent")

    def app_removal(w):
        observations.append("app")
        w.tracker.bot_remove(labels.NEEDS_HUMAN)

    def old_removal(w):
        observations.append("old")
        w.tracker.removed_by[labels.NEEDS_HUMAN] = True
        w.tracker.removed_at[labels.NEEDS_HUMAN] = "2000-01-01T00:00:00Z"

    def fix(w):
        observations.append("fix")
        w.tracker.create_label(labels.WORKING)
        w.tracker.create_label(labels.NEEDS_HUMAN)
        w.tracker.human_add(labels.NEEDS_HUMAN)
        w.clock.now()
        w.tracker.human_remove(labels.NEEDS_HUMAN)

    world.humans["human"] = [absent, app_removal, old_removal, fix]
    assert run(world)["status"] == "merged"
    assert observations == ["absent", "app", "old", "fix"]
    assert (
        sum(
            "I could not add the `pixi-needs-human` label" in b
            for b in world.tracker.bodies()
        )
        == 1
    )
    assert not any("could not verify" in b.lower() for b in world.tracker.bodies())


def test_missing_help_gate_survives_mode_switch():
    from test_mi_issue_forge_engine import happy_world
    from test_mi_issue_forge_resume import KEY, resume, stop, stopped_run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    from _mi_issue_forge_fakes import default_plan

    world.tracker.known_labels = set(labels.LABEL_SPECS) - {labels.NEEDS_HUMAN}

    def plan(w, _text, _kwargs):
        w.tracker.delete_label(labels.WORKING)
        w.tracker.bot_remove(labels.WORKING)
        return default_plan(["acme/api"])

    world.responses["planner"] = [plan]
    world.humans["human"] = [stop]
    stopped_run(world)
    assert world.kv[KEY]["open_gate"]["label_missing"] == "ENG"
    seen = []

    def absent(w):
        seen.append("waited")

    def fix(w):
        w.tracker.create_label(labels.WORKING)
        w.tracker.create_label(labels.NEEDS_HUMAN)
        w.tracker.human_add(labels.NEEDS_HUMAN)
        w.clock.now()
        w.tracker.human_remove(labels.NEEDS_HUMAN)

    world.humans["human"] = [absent, fix]
    assert resume(world)["status"] == "merged"
    assert seen == ["waited"]
    assert (
        sum(
            "I could not add the `pixi-needs-human` label" in b
            for b in world.tracker.bodies()
        )
        == 1
    )


def test_missing_label_replay_reuses_step_and_comment():
    from _mi_issue_forge_fakes import FakeContext, resolve_human
    from test_mi_issue_forge_engine import CFG, happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {labels.WORKING}
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.WORKING))
    ]
    ctx = FakeContext(world)
    assert run(world, CFG, ctx)["status"] == "merged"
    missing = {
        k: v
        for k, v in ctx.memo.items()
        if isinstance(v, dict)
        and isinstance(v.get("value"), dict)
        and v["value"].get("missing")
    }
    assert missing
    before = list(world.tracker.bodies())
    replay = FakeContext(world, memo=ctx.memo)
    assert run(world, CFG, replay)["status"] == "merged"
    assert world.tracker.bodies() == before
    assert all(replay.memo[k] == v for k, v in missing.items())


@pytest.mark.parametrize("stop_label", ["pixi-stop", "pixi-skip"])
def test_stop_with_missing_working_posts_notice_then_asks_after_stop(stop_label):
    from _mi_issue_forge_fakes import default_plan, resolve_human
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)

    def plan(w, _text, _kwargs):
        w.tracker.delete_label(labels.WORKING)
        w.tracker.human_add(stop_label)
        return default_plan(["acme/api"])

    def continue_run(w):
        notices = [
            b
            for b in w.tracker.bodies()
            if "I could not take it off while stopping." in b
        ]
        assert len(notices) == 1
        assert (
            "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name"
            in notices[0]
        )
        assert labels.NEEDS_HUMAN not in w.tracker.label_names
        w.tracker.human_remove(stop_label)

    world.responses["planner"] = [plan]
    world.humans["stop"] = [continue_run]
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.WORKING))
    ]
    assert run(world)["status"] == "merged"
    assert (
        sum(
            "🛑 **The label `pixi-working` does not exist" in b
            for b in world.tracker.bodies()
        )
        == 1
    )


def test_missing_add_restores_outer_gate_and_flags():
    import asyncio

    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import happy_world, make_engine

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS) - {labels.PLAN_READY}
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.PLAN_READY))
    ]
    engine = make_engine(world)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)
    engine._state_ready = True
    engine._open_gate = {"kind": "plan", "token": "outer"}
    engine._escalating = True
    engine._slot_help = True
    asyncio.run(engine.add_label(labels.PLAN_READY))
    assert engine._open_gate == {"kind": "plan", "token": "outer"}
    assert engine._escalating and engine._slot_help
    assert ("add", labels.PLAN_READY) in world.tracker.label_events


def test_label_actor_handles_empty_entries_after_resolution(monkeypatch):
    gql = FakeGraphQL({"ForgeLabels": {"issueLabels": {"nodes": []}}})
    tracker = LinearTracker(gql)
    monkeypatch.setattr(tracker, "_resolve_label", lambda *args, **kwargs: "id")
    actor = tracker.label_actor(ISSUE, "pixi-needs-human", removed=True)
    assert not actor.added and not actor.by_human


@pytest.mark.parametrize("resumed", [False, True])
def test_closed_issue_missing_working_posts_notice(resumed):
    from _mi_issue_forge_fakes import default_plan
    from test_mi_issue_forge_engine import happy_world, run
    from test_mi_issue_forge_resume import resume

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)

    if resumed:
        world.tracker.human_add(labels.WORKING)
        world.tracker.delete_label(labels.WORKING)
        world.tracker.human_status("Canceled")
        result = resume(world)
    else:

        def plan(w, _text, _kwargs):
            w.tracker.delete_label(labels.WORKING)
            w.tracker.human_status("Canceled")
            return default_plan(["acme/api"])

        world.responses["planner"] = [plan]
        result = run(world)
    assert result["reason"] == "finished"
    notices = [
        b
        for b in world.tracker.bodies()
        if "I could not take it off while stopping." in b
    ]
    assert len(notices) == 1
    assert (
        "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name"
        in notices[0]
    )
    assert labels.NEEDS_HUMAN not in world.tracker.label_names


@pytest.mark.parametrize("resumed", [False, True])
def test_missing_help_gate_uses_each_latched_token_once(monkeypatch, resumed):
    from _mi_issue_forge_fakes import FakeContext

    waits = []
    original = FakeContext.wait_for_event

    async def latched(self, name, event_type, correlation_id, *, timeout=None):
        if ":human-" in correlation_id:
            repeated = correlation_id in waits
            waits.append(correlation_id)
            if len(waits) > 8:
                pytest.fail("spins on a latched event")
            if repeated:
                return {"label": correlation_id}
        return await original(self, name, event_type, correlation_id, timeout=timeout)

    monkeypatch.setattr(FakeContext, "wait_for_event", latched)
    if resumed:
        test_missing_help_gate_survives_mode_switch()
    else:
        test_missing_help_label_rejects_absence_app_and_old_removal()
    assert len(waits) >= 2
    assert len(waits) == len(set(waits))


def test_stop_retries_missing_working_before_returning():
    import asyncio

    from _mi_issue_forge_fakes import resolve_human
    from test_mi_issue_forge_engine import happy_world, make_engine

    from workflows.mi_issue_forge import labels

    world = happy_world()
    world.tracker.known_labels = set(labels.LABEL_SPECS)
    world.tracker.human_add(labels.WORKING)
    world.tracker.delete_label(labels.WORKING)
    world.tracker.human_add(labels.STOP)
    world.tracker.human_status("In Progress")
    world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
    world.humans["human"] = [
        resolve_human(lambda w: w.tracker.create_label(labels.WORKING))
    ]
    engine = make_engine(world)
    engine.issue = world.tracker.get_issue(world.tracker.issue.id)
    engine._started = True
    asyncio.run(engine._stop_wait(labels.STOP, engine.issue))
    assert any(
        "🛑 **The label `pixi-working` does not exist" in b
        for b in world.tracker.bodies()
    )
    assert ("add", labels.WORKING) in world.tracker.label_events
