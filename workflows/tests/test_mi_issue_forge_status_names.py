"""Configured exact status names at configuration, tracker and entry boundaries."""

import asyncio
import dataclasses

import pytest
from _mi_issue_forge_fakes import STATUS_ENV, STATUS_FIELDS
from test_mi_issue_forge_engine import World, happy_world, make_engine, run
from test_mi_issue_forge_units import ISSUE, OK, FakeGraphQL

from workflows.mi_issue_forge.config import ConfigError, ForgeConfig, load_config
from workflows.mi_issue_forge.linear_tracker import LinearTracker, LinearTrackerError


@pytest.mark.parametrize("field", ["triage", "in_progress", "done", "canceled"])
def test_status_settings(field):
    setting = "MI_ISSUE_FORGE_STATUS_" + field.upper()
    without = {key: value for key, value in STATUS_ENV.items() if key != setting}
    with pytest.raises(ConfigError) as exc:
        load_config(without)
    assert (exc.value.setting, exc.value.value) == (setting, "")
    assert str(exc.value) == f"invalid {setting}: '' is required"
    assert (
        getattr(load_config({**STATUS_ENV, setting: "Custom name"}), "status_" + field)
        == "Custom name"
    )
    for value in ("", "   "):
        with pytest.raises(ConfigError, match=setting):
            load_config({**STATUS_ENV, setting: value})


def test_snapshot_without_a_status_name_raises():
    data = load_config(STATUS_ENV).to_dict()
    for name in STATUS_FIELDS:
        without = {key: value for key, value in data.items() if key != name}
        with pytest.raises(TypeError):
            ForgeConfig.from_dict(without)


@pytest.mark.parametrize(
    "name,kind", [("Building", "started"), ("Shipped", "completed")]
)
def test_linear_writes_exact_configured_name(name, kind):
    gql = FakeGraphQL(
        {
            "ForgeTeamStates": {
                "team": {
                    "states": {
                        "nodes": [
                            {"id": "other", "name": "Other", "type": kind},
                            {"id": "chosen", "name": name, "type": kind},
                        ]
                    }
                }
            },
            "ForgeIssueState": {"issueUpdate": OK},
        }
    )
    assert LinearTracker(gql).set_status(ISSUE, name) == name
    assert gql.calls[-1][1]["stateId"] == "chosen"


@pytest.mark.parametrize(
    "states",
    [
        [],
        [{"id": "other", "name": "Coding", "type": "started"}],
        [{"id": "other", "name": "building", "type": "started"}],
        [{"id": "other", "name": " Building ", "type": "started"}],
    ],
)
def test_linear_missing_exact_name_never_uses_kind(states):
    gql = FakeGraphQL({"ForgeTeamStates": {"team": {"states": {"nodes": states}}}})
    with pytest.raises(LinearTrackerError, match="ENG.*Building"):
        LinearTracker(gql).set_status(ISSUE, "Building")
    assert len(gql.calls) == 1


@pytest.mark.parametrize("name,accepted", [("Inbox", True), ("Other triage", False)])
def test_start_and_slot_wait_compare_custom_triage_name(name, accepted):
    world = happy_world()
    world.tracker.issue = dataclasses.replace(world.tracker.issue, status_name=name)
    cfg = ForgeConfig(**{**STATUS_FIELDS, "status_triage": "Inbox"})
    engine = make_engine(world, cfg)
    assert asyncio.run(engine._still_in_triage()) == (
        "" if accepted else "not_in_triage"
    )
    result = run(world, cfg)
    assert result["status"] == ("merged" if accepted else "skipped")


@pytest.mark.parametrize(
    "name,phase", [("Inbox", "start"), ("Other triage", "start_resumed")]
)
def test_resume_compares_custom_triage_name(name, phase):
    world = World()
    world.tracker.issue = dataclasses.replace(world.tracker.issue, status_name=name)
    engine = make_engine(
        world, ForgeConfig(**{**STATUS_FIELDS, "status_triage": "Inbox"})
    )
    assert asyncio.run(engine.resume()) == (phase, "")


def test_engine_passes_configured_write_names():
    world = happy_world()
    world.tracker.status_kinds = {"Building": "started", "Shipped": "completed"}
    result = run(
        world,
        ForgeConfig(
            **{
                **STATUS_FIELDS,
                "status_in_progress": "Building",
                "status_done": "Shipped",
            }
        ),
    )
    assert result["status"] == "merged"
    assert world.tracker.issue.status_name == "Shipped"
    assert world.tracker.issue.status_kind == "completed"


def test_fake_writes_status_name_and_kind_together():
    world = World()
    world.tracker.status_kinds = {"Building": "started", "Shipped": "completed"}
    for name, kind in world.tracker.status_kinds.items():
        assert world.tracker.set_status(world.tracker.issue, name) == name
        assert (world.tracker.issue.status_name, world.tracker.issue.status_kind) == (
            name,
            kind,
        )
