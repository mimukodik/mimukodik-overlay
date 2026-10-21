"""BER-980 D-61 (user decisions 37, 38, 39; Claude derivation TECH-38): the comment that goes with the removal of
``pixi-awaiting-approval`` (R14a) or ``pixi-needs-human`` (R14b) when a person took the issue out of Triage."""

from __future__ import annotations

import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    LABELS,
    OTHER_HUMAN_ID,
    PROGRAM_ID,
    TEAM,
    XLABEL_ID,
    Store,
    at,
    comment,
    hist,
    install,
    make_cfg,
    run_schedule,
    snap,
)
from _support import FakeContext

from mi_issue_forge.clients import LinearInputError, TransportError

import mi_issue_forge.logic as logic
import mi_issue_forge.prompts as prompts
from mi_issue_forge.logic import Decision

AW, NH = LABELS.awaiting, LABELS.needs_human
EXE = XLABEL_ID["pixi-execute"]
LABELS_X = dataclasses.replace(LABELS, execute=EXE)
QUIET = 300
EN = make_cfg(execute_enabled=False)
ON = make_cfg(execute_enabled=True)
HU = dataclasses.replace(ON, language="hu")

# The state names of the fixture team (tests/mi_issue_forge/fixtures/baseline_team.json): the first state of
# each type is the one the fakes use.
STATE_OF = {"unstarted": "Todo", "backlog": "Backlog", "started": "Ongoing"}


def decide(s, cfg=ON, labels=LABELS_X, quiet_now=None) -> Decision:
    return logic.decide_in_progress(s, labels, TEAM, [], cfg, logic.MISSING, None, quiet_now)


def asked_in_triage(state: str) -> list:
    """The history of Pixi's elaboration question: the program put pixi-needs-human on in Triage, then a person moved the issue."""
    return [hist(10, PROGRAM_ID, add=[NH]), hist(20, OTHER_HUMAN_ID, to_state=state, from_state="triage")]


def text_of(d: Decision, cfg=ON) -> str:
    assert d.program_comment is not None
    return prompts.program_text(d.program_comment, cfg.language, **dict(d.comment_params))


# --- the five texts, word for word (plan 8.3), both languages -------------------------------------------


@pytest.mark.rule("D-61")
@pytest.mark.parametrize(
    ("awaiting", "state", "execute", "code", "en", "hu"),
    [
        (
            True, "unstarted", False, "R14A_TODO_NO_EXECUTE",
            "mi-issue-forge: You moved this issue to Todo, but it has no pixi-execute label. If Pixi should do it, "
            "add the pixi-execute label. If you do it by hand, there is nothing to do.",
            "mi-issue-forge: Todo-ba tetted, de nincs rajta pixi-execute. Ha Pixi csinálja meg, tedd fel a "
            "pixi-execute címkét. Ha kézzel csinálod, nincs teendőd.",
        ),
        (
            True, "backlog", False, "R14A_OTHER_NO_EXECUTE",
            "mi-issue-forge: You moved this issue to Backlog, so I removed the approval label. Pixi only starts from "
            "Todo: if Pixi should do it, move it to Todo and add the pixi-execute label. If you do it by hand, "
            "there is nothing to do.",
            "mi-issue-forge: Backlog-ba tetted, ezért levettem a jóváhagyási címkét. Pixi csak Todo-ból indul: "
            "ha Pixi csinálja meg, tedd Todo-ba, és tedd fel a pixi-execute címkét. Ha kézzel csinálod, nincs teendőd.",
        ),
        (
            True, "started", True, "R14A_OTHER_EXECUTE",
            "mi-issue-forge: You moved this issue to Ongoing, so I removed the approval label. Pixi only starts from "
            "Todo: if Pixi should do it, move it to Todo (pixi-execute is already on it). If you do it by hand, "
            "there is nothing to do.",
            "mi-issue-forge: Ongoing-be tetted, ezért levettem a jóváhagyási címkét. Pixi csak Todo-ból indul: "
            "ha Pixi csinálja meg, tedd Todo-ba (a pixi-execute már rajta van). Ha kézzel csinálod, nincs teendőd.",
        ),
        (
            False, "unstarted", False, "R14B_TODO",
            "mi-issue-forge: You moved this issue to Todo, so I removed the pixi-needs-human label. Pixi's question "
            "is still unanswered. If Pixi should do it, add the pixi-execute label. If you want to answer Pixi "
            "first, move it back to Triage and write the answer in a new comment: the elaboration starts again. "
            "If you do it by hand, there is nothing to do.",
            "mi-issue-forge: Todo-ba tetted, ezért levettem a pixi-needs-human címkét. Pixi kérdése válasz nélkül "
            "maradt. Ha Pixi csinálja meg, tedd fel a pixi-execute címkét. Ha előbb válaszolsz Pixinek, tedd "
            "vissza Triage-be, és írd meg a választ egy új kommentben: a kidolgozás újraindul. "
            "Ha kézzel csinálod, nincs teendőd.",
        ),
        (
            False, "backlog", False, "R14B_OTHER",
            "mi-issue-forge: You moved this issue to Backlog, so I removed the pixi-needs-human label. Pixi's "
            "question is still unanswered. If Pixi should do it, move it to Todo and add the pixi-execute label. "
            "If you want to answer Pixi first, move it back to Triage and write the answer in a new comment: "
            "the elaboration starts again. If you do it by hand, there is nothing to do.",
            "mi-issue-forge: Backlog-ba tetted, ezért levettem a pixi-needs-human címkét. Pixi kérdése válasz "
            "nélkül maradt. Ha Pixi csinálja meg: tedd Todo-ba, és tedd fel a pixi-execute címkét. Ha előbb "
            "válaszolsz Pixinek, tedd vissza Triage-be, és írd meg a választ egy új kommentben: a kidolgozás "
            "újraindul. Ha kézzel csinálod, nincs teendőd.",
        ),
    ],
)
def test_the_five_comments_in_both_languages(awaiting, state, execute, code, en, hu) -> None:
    labels = [AW if awaiting else NH] + ([EXE] if execute else [])
    d = decide(snap(labels, state=state, history=[] if awaiting else asked_in_triage(state)))
    assert d.program_comment == code
    assert d.remove == frozenset({AW if awaiting else NH}) and d.row == "14"
    assert text_of(d, ON) == en
    assert text_of(d, HU) == hu


@pytest.mark.rule("D-61")
def test_the_comment_names_the_real_status_of_the_issue() -> None:
    """Decision 38: the real status name, not the type: the fixture team has "Ongoing" first among the started ones."""
    d = decide(snap([AW], state="started"))
    assert "moved this issue to Ongoing" in text_of(d)
    d = decide(snap([AW], state="started"), cfg=HU)
    assert text_of(d, HU).startswith("mi-issue-forge: Ongoing-be tetted")


@pytest.mark.rule("D-61")
def test_the_status_name_comes_from_the_team_and_falls_back_to_the_type() -> None:
    bare = dataclasses.replace(TEAM, states={})
    s = snap([AW], state="started")
    d = logic.decide_in_progress(s, LABELS_X, bare, [], ON, logic.MISSING, None, None)
    assert "moved this issue to In Progress," in text_of(d)  # no name known: the default name of the type
    renamed = dataclasses.replace(TEAM, states={**TEAM.states, s.state_id: ("Doing", "started")})
    d = logic.decide_in_progress(s, LABELS_X, renamed, [], ON, logic.MISSING, None, None)
    assert "moved this issue to Doing," in text_of(d)


# --- where no comment is due ------------------------------------------------------------------------


@pytest.mark.rule("D-61")
@pytest.mark.parametrize("state", ["completed", "canceled", "duplicate"])
def test_a_closed_state_removes_the_label_without_a_comment(state: str) -> None:
    for label in (AW, NH):
        d = decide(snap([label], state=state))
        assert d.remove == frozenset({label}) and d.program_comment is None and d.comment_params == {}


@pytest.mark.rule("D-61", "D-2")
def test_todo_with_execute_that_stage_2_does_not_take_over_gets_no_comment() -> None:
    """TECH-38 (1): the switch is off, or the issue is not on the trial list. The label goes, nothing is written."""
    todo = snap([AW, EXE], state="unstarted")
    off = decide(todo, cfg=EN)
    assert off.remove == frozenset({AW}) and off.program_comment is None
    elsewhere = make_cfg(execute_enabled=True, execute_only_issue_ids=frozenset({"issue-other"}))
    assert decide(todo, cfg=elsewhere).program_comment is None
    # stage 2 takes it over (E1 swaps the label): not row 14 at all
    assert decide(todo, cfg=ON).row == "case13"


@pytest.mark.rule("D-61", "D-42")
@pytest.mark.parametrize("state", ["unstarted", "started", "backlog"])
def test_the_comments_are_written_only_when_stage_2_would_take_the_issue(state: str) -> None:
    """BER-980 away decision 3 (TECH-38 (1), D-42): with stage 2 off, or for an issue off the trial list, a comment would tell the
    person to add pixi-execute, which starts nothing. The label goes without a comment (A1, A2, A3, B1, B2), in every open state."""
    elsewhere = make_cfg(execute_enabled=True, execute_only_issue_ids=frozenset({"issue-other"}))
    listed = make_cfg(execute_enabled=True, execute_only_issue_ids=frozenset({"id-BER-1"}))
    cases = [(AW, [], A_CODE_NO_EXECUTE[state]), (NH, asked_in_triage(state), B_CODE[state])]
    if state != "unstarted":  # in Todo with pixi-execute the label is stage 2's (or, off, K1a's no-comment case above)
        cases.append((AW, [], "R14A_OTHER_EXECUTE"))
    for label, history, code in cases:
        s = snap([label] + ([EXE] if code == "R14A_OTHER_EXECUTE" else []), state=state, history=history)
        for cfg in (EN, elsewhere):
            d = decide(s, cfg=cfg)
            assert (d.row, d.remove, d.program_comment, d.comment_params) == ("14", frozenset({label}), None, {})
        assert decide(s, cfg=ON).program_comment == code  # no allowlist: every issue
        assert decide(s, cfg=listed).program_comment == code  # on the trial list


A_CODE_NO_EXECUTE = {"unstarted": "R14A_TODO_NO_EXECUTE", "started": "R14A_OTHER_NO_EXECUTE", "backlog": "R14A_OTHER_NO_EXECUTE"}
B_CODE = {"unstarted": "R14B_TODO", "started": "R14B_OTHER", "backlog": "R14B_OTHER"}


@pytest.mark.rule("D-61", "D-42")
def test_round_no_comment_when_stage_2_is_off_or_the_issue_is_not_on_the_trial_list(monkeypatch) -> None:
    """The same in a whole round: only the label comes off, nothing is written."""
    for overrides in ({"EXECUTE_ENABLED": False}, {"EXECUTE_ENABLED": True, "EXECUTE_ONLY_ISSUE_IDS": ["issue-other"]}):
        store = Store()
        issue = store.add_issue("BER-1", labels_=[AW], age_seconds=100_000)
        store.human_change(issue, to_state="unstarted")
        store.advance(QUIET)
        install(monkeypatch, store, **overrides)
        run_schedule(FakeContext())
        assert store.mutations() == ["UpdateLabels"] and issue.label_ids == set()
        assert [c for c in issue.comments if c.user_id == PROGRAM_ID] == []


@pytest.mark.rule("D-61", "D-18")
def test_needs_human_with_execute_or_from_a_duplicate_closing_is_not_touched() -> None:
    assert decide(snap([NH, EXE], state="unstarted")).row == "case13"
    closed = snap(
        [NH],
        state="duplicate",
        history=[hist(10, PROGRAM_ID, add=[NH]), hist(11, None, to_state="duplicate")],
    )
    assert decide(closed).row == "case13"


@pytest.mark.rule("D-61", "D-42")
def test_an_ambiguous_execute_label_removes_the_awaiting_label_without_a_comment() -> None:
    """Not decided by D-61: the text would state "no pixi-execute" or "already on it" without knowing, so the
    removal stays as it was (open point)."""
    ambiguous = dataclasses.replace(LABELS_X, execute=None, execute_ambiguous=True)
    d = decide(snap([AW], state="unstarted"), labels=ambiguous)
    assert d.remove == frozenset({AW}) and d.program_comment is None


@pytest.mark.rule("D-61", "D-52")
def test_nothing_is_written_while_the_quiet_time_runs() -> None:
    """The comment comes with the removal, after the five minutes (R14_WAIT_QUIET writes neither)."""
    for label, state in ((AW, "unstarted"), (AW, "backlog"), (NH, "unstarted"), (NH, "started")):
        moved = hist(1000, OTHER_HUMAN_ID, to_state=state, from_state="triage")
        s = snap([label], state=state, history=[hist(10, PROGRAM_ID, add=[label]), moved])
        waiting = decide(s, quiet_now=at(1000 + QUIET - 1))
        assert waiting == Decision(row="wait", reason="R14_WAIT_QUIET")
        assert decide(s, quiet_now=at(1000 + QUIET)).program_comment is not None


# --- once only --------------------------------------------------------------------------------------


@pytest.mark.rule("D-61")
def test_an_earlier_own_comment_since_the_label_was_put_on_is_not_written_again() -> None:
    """The comment went out but the label removal failed: the next round removes the label, no second comment."""
    base = snap([AW], state="unstarted", history=[hist(10, PROGRAM_ID, add=[AW])])
    first = decide(base)
    assert first.program_comment == "R14A_TODO_NO_EXECUTE"
    written = comment("c1", at(500), PROGRAM_ID, text_of(first))
    again = decide(dataclasses.replace(base, comments=(written,)))
    assert again == dataclasses.replace(first, program_comment=None, comment_params={})
    # a person's comment with the same words, or a reply, is not the program's comment
    by_person = comment("c2", at(500), OTHER_HUMAN_ID, text_of(first))
    assert decide(dataclasses.replace(base, comments=(by_person,))).program_comment is not None
    # the label put on again later (a new cycle) gets a new comment
    relabelled = dataclasses.replace(base, history=(*base.history, hist(900, OTHER_HUMAN_ID, add=[AW])), comments=(written,))
    assert decide(relabelled).program_comment == "R14A_TODO_NO_EXECUTE"


# --- the Hungarian suffix ---------------------------------------------------------------------------


@pytest.mark.rule("D-61")
def test_the_hungarian_suffix_follows_the_last_vowel_of_the_name() -> None:
    """TECH-38 (4): a, á, o, ó, u, ú take -ba / -ból; every other vowel -be / -ből; joined with a hyphen."""
    assert [prompts.hu_to(n) for n in ("Todo", "Backlog", "In Progress", "In Review")] == [
        "Todo-ba", "Backlog-ba", "In Progress-be", "In Review-be",
    ]
    assert [prompts.hu_from(n) for n in ("Todo", "In Progress")] == ["Todo-ból", "In Progress-ből"]
    assert prompts.hu_to("Kész") == "Kész-be" and prompts.hu_to("Folyamatban") == "Folyamatban-ba"
    assert prompts.hu_to("Duplikátum") == "Duplikátum-ba" and prompts.hu_to("Wait / Blocked") == "Wait / Blocked-be"
    assert prompts.hu_to("Üzem") == "Üzem-be" and prompts.hu_to("Új") == "Új-ba"


# --- the round: the comment first, then the label, then nothing more ----------------------------------------


@pytest.mark.rule("D-61", "D-52")
def test_round_one_comment_then_the_label_comes_off_and_the_next_round_is_silent(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[AW], age_seconds=100_000)
    store.human_change(issue, to_state="unstarted")  # the person moves it to Todo without pixi-execute
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    run_schedule(FakeContext())
    assert store.mutations() == []  # the quiet time: nothing written, no comment
    store.advance(QUIET)
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment", "UpdateLabels"]  # the comment goes first (below: why)
    assert issue.label_ids == set()
    (written,) = [c for c in issue.comments if c.user_id == PROGRAM_ID]
    assert written.body.startswith("mi-issue-forge: You moved this issue to Todo, but it has no pixi-execute label.")
    store.calls.clear()
    run_schedule(FakeContext())
    assert store.mutations() == []  # the label is off: the row does not run again


def _fail_once(store, op: str, error: Exception) -> None:
    """The first write ``op`` of the round raises ``error`` (the hook runs before the write is recorded)."""
    def hook(_store, _args) -> None:
        del store.hooks[op]
        raise error
    store.hooks[op] = hook


@pytest.mark.rule("D-61", "D-52")
def test_round_a_failed_comment_is_retried_because_the_label_is_still_on(monkeypatch) -> None:
    """The comment is the person's only notice of the removal, and the row never runs again once the label is off. So it goes out
    first: if it fails, the label stays and the next round tries again, instead of removing the label and losing the notice."""
    store = Store()
    issue = store.add_issue("BER-1", labels_=[AW], age_seconds=100_000)
    store.human_change(issue, to_state="unstarted")
    store.advance(QUIET)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    _fail_once(store, "CreateComment", TransportError("timeout"))
    result = run_schedule(FakeContext())
    assert issue.label_ids == {AW} and store.mutations() == []  # nothing was removed, nothing was written
    assert [e["error"] for e in result["errors"]] == ["TransportError"]
    store.advance(180)
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment", "UpdateLabels"] and issue.label_ids == set()
    assert len([c for c in issue.comments if c.user_id == PROGRAM_ID]) == 1


@pytest.mark.rule("D-61", "D-52")
def test_round_a_failed_label_removal_does_not_write_a_second_comment(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[AW], age_seconds=100_000)
    store.human_change(issue, to_state="unstarted")
    store.advance(QUIET)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    _fail_once(store, "UpdateLabels", LinearInputError("rejected"))
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment"] and issue.label_ids == {AW}
    store.advance(180)
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment", "UpdateLabels"] and issue.label_ids == set()
    assert len([c for c in issue.comments if c.user_id == PROGRAM_ID]) == 1


@pytest.mark.rule("D-61")
def test_round_a_closed_issue_loses_the_label_without_a_comment(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[NH], age_seconds=100_000)
    store.human_change(issue, to_state="completed")
    store.advance(QUIET)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels"] and issue.label_ids == set()


# --- whose pixi-needs-human it is (D-42) -------------------------------------------------------------------


@pytest.mark.rule("D-61", "D-42")
def test_only_pixis_elaboration_question_gets_the_comment_not_a_stage_2_stop_or_a_person_s_label() -> None:
    """Decision 39 is about Pixi's question of the elaboration (put on in Triage by the program). A pixi-needs-human the program
    put on outside Triage is stage 2's, and one a person put on is no question: both leave without a comment."""
    # put on in Triage by the program, then the person moved the issue to Todo: Pixi's question
    asked = snap([NH], state="unstarted", history=[hist(10, PROGRAM_ID, add=[NH]), hist(20, OTHER_HUMAN_ID, to_state="unstarted", from_state="triage")])
    assert decide(asked).program_comment == "R14B_TODO"
    # the state never changed and the issue is outside Triage: the program wrote it for stage 2 (E2)
    stage2 = snap([NH], state="unstarted", history=[hist(10, PROGRAM_ID, add=[NH])])
    d = decide(stage2)
    assert (d.row, d.remove, d.program_comment) == ("14", frozenset({NH}), None)
    # put on after the issue left Triage (E5, E12, ...), and then pixi-execute went
    later = snap([NH], state="started", history=[hist(20, OTHER_HUMAN_ID, to_state="started", from_state="triage"), hist(30, PROGRAM_ID, add=[NH])])
    assert decide(later).program_comment is None
    # BER-980 away decision 4 (D-61 decision 39, D-42): no entry that put the label on, the origin is unknown: only the removal
    unknown = snap([NH], state="unstarted", history=[hist(20, OTHER_HUMAN_ID, to_state="unstarted", from_state="triage")])
    assert not logic.needs_human_is_a_stage_1_question(unknown, LABELS_X, ON)
    d = decide(unknown)
    assert (d.row, d.remove, d.program_comment) == ("14", frozenset({NH}), None)
    assert decide(snap([NH], state="started")).program_comment is None
    # a person put it on
    person = snap([NH], state="unstarted", history=[hist(10, OTHER_HUMAN_ID, add=[NH])])
    assert decide(person).program_comment is None
    # the newest put-on counts: stage 2's stop after Pixi's old question was answered
    again = snap([NH], state="started", history=[
        hist(10, PROGRAM_ID, add=[NH]), hist(15, OTHER_HUMAN_ID, to_state="started", from_state="triage"),
        hist(20, OTHER_HUMAN_ID, remove=[NH]), hist(30, PROGRAM_ID, add=[NH]),
    ])
    assert decide(again).program_comment is None
