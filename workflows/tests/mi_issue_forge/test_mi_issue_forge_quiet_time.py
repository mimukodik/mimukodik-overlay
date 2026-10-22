"""The three new settings and the quiet time of the E19 redesign (the base slice): ``HUMAN_QUIET_SECONDS``,
``MAX_TRIES_PER_STEP``, ``PIXI_GITHUB_LOGIN`` and ``logic.last_human_action_at`` / ``logic.human_quiet``.

The helper is final. The rule markers for these rules are not in ``rules.json`` yet (the last, rules slice adds them), so every
test here is a ``no_rule``.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from _mi_issue_forge_decision_comment import DECISION_LINE
from _mi_issue_forge_fakes import (
    LABELS,
    OTHER_HUMAN_ID,
    PIXI_ID,
    PROGRAM_ID,
    XLABEL_ID,
    at,
    comment,
    hist,
    make_cfg,
    snap,
)

import mi_issue_forge.logic as logic
import mi_issue_forge.workflow as entry
from mi_issue_forge.config import config_from_module


@pytest.mark.shipped_switches
@pytest.mark.no_rule("base slice: the new settings with their shipped values")
def test_the_new_settings_ship_with_the_planned_values_and_the_switches_do_not_change() -> None:
    cfg = config_from_module(entry)
    assert (cfg.human_quiet_seconds, cfg.max_tries_per_step, cfg.pixi_github_login) == (300.0, 3, "pixi-mimukodik")
    assert (entry.EXECUTE_ENABLED, entry.AUTO_MERGE, entry.AUTO_MERGE_SHADOW) == (True, False, True)
    lines = Path(entry.__file__).read_text(encoding="utf-8").splitlines()
    for name in ("HUMAN_QUIET_SECONDS", "MAX_TRIES_PER_STEP", "PIXI_GITHUB_LOGIN"):
        index = next(i for i, line in enumerate(lines) if line.startswith(f"{name} = "))
        assert lines[index - 1].startswith("#") or lines[index - 2].startswith("#"), name
        block = []
        j = index - 1
        while j >= 0 and lines[j].startswith("#"):
            block.append(lines[j])
            j -= 1
        assert any(DECISION_LINE.search(line) for line in block), name


# --- the quiet time (final) --------------------------------------------------------------------------------------


IMPL, CR, NH = XLABEL_ID["pixi-implementing"], XLABEL_ID["pixi-code-review"], LABELS.needs_human


def xcfg():
    return make_cfg(execute_enabled=True)


def human(when, add=(), remove=(), to_state=None, actor=OTHER_HUMAN_ID):
    return hist(when, actor, add=add, remove=remove, to_state=to_state)


def prog(when, add=(), remove=()):
    return hist(when, PROGRAM_ID, add=add, remove=remove)


def quiet_snap(history=(), comments=(), creator=None, created=-100_000):
    return snap([], state="started", history=history, comments=comments, creator=creator, created_at=at(created))


@pytest.mark.no_rule("base slice: the quiet-time helper (rule markers come with the last, rules slice)")
def test_last_human_action_is_the_newest_label_or_status_change_by_a_person() -> None:
    cfg = xcfg()
    s = quiet_snap(history=[human(10, add=[IMPL]), human(30, to_state="started"), prog(50, add=[CR])])
    assert logic.last_human_action_at(s, cfg) == at(30)
    assert logic.last_human_action_at(quiet_snap(), cfg) is None


@pytest.mark.no_rule("base slice: the quiet-time helper (rule markers come with the last, rules slice)")
def test_last_human_action_counts_a_top_level_comment_of_a_person_not_the_programs_or_pixis_or_an_unknown_authors() -> None:
    cfg = xcfg()
    s = quiet_snap(
        comments=[
            comment("a", at(20), user_id=OTHER_HUMAN_ID),
            comment("b", at(60), user_id=PROGRAM_ID),
            comment("c", at(70), user_id=PIXI_ID),
            comment("d", at(80), user_id=None),
            comment("e", at(90), user_id=OTHER_HUMAN_ID, parent_id="a"),  # a reply in a thread
        ]
    )
    assert logic.last_human_action_at(s, cfg) == at(20)


@pytest.mark.no_rule("base slice: the quiet-time helper (rule markers come with the last, rules slice)")
def test_last_human_action_ignores_an_entry_without_an_actor_but_the_takeover_rules_still_see_a_human() -> None:
    """The Linear automation and the GitHub integration's ``botActor`` change the status without an actor: not a
    person's action here (it must not restart the five minutes); ``classify_actor`` still reads it as human."""
    cfg = xcfg()
    actorless = human(40, to_state="started", actor=None)
    s = quiet_snap(history=[human(10, add=[IMPL]), actorless])
    assert logic.last_human_action_at(s, cfg) == at(10)
    assert logic.classify_actor(actorless.actor_id, actorless.bot_actor_id, cfg) == "human"
    # a pixi entry and a program entry are no person's action either
    assert logic.last_human_action_at(quiet_snap(history=[prog(5, add=[CR]), human(7, add=[NH], actor=PIXI_ID)]), cfg) is None


@pytest.mark.no_rule("base slice: the quiet-time helper (rule markers come with the last, rules slice)")
def test_last_human_action_counts_the_creation_of_the_issue_by_a_person() -> None:
    cfg = xcfg()
    assert logic.last_human_action_at(quiet_snap(creator=OTHER_HUMAN_ID, created=-50), cfg) == at(-50)
    assert logic.last_human_action_at(quiet_snap(creator=PROGRAM_ID, created=-50), cfg) is None
    assert logic.last_human_action_at(quiet_snap(creator=None, created=-50), cfg) is None
    assert logic.last_human_action_at(quiet_snap(creator=PIXI_ID, created=-50), cfg) is None


@pytest.mark.no_rule("base slice: the quiet-time helper (rule markers come with the last, rules slice)")
def test_human_quiet_is_true_from_five_quiet_minutes_on() -> None:
    cfg = xcfg()
    s = quiet_snap(history=[human(1000, remove=[NH])])
    assert logic.human_quiet(s, cfg, at(1000 + 299)) is False
    assert logic.human_quiet(s, cfg, at(1000 + 300)) is True
    assert logic.human_quiet(s, cfg, at(1000 + 301)) is True
    assert logic.human_quiet(quiet_snap(), cfg, at(0)) is True  # nothing a person did
    assert logic.human_quiet(s, dataclasses.replace(cfg, human_quiet_seconds=10), at(1011)) is True
