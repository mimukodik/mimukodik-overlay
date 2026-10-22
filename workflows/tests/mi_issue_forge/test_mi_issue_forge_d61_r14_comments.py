"""BER-980 D-61 (user decisions 37, 38, 39; Claude derivation TECH-38): the comment that goes with the removal of
``pixi-awaiting-approval`` (R14a) or ``pixi-needs-human`` (R14b) when a person took the issue out of Triage."""

from __future__ import annotations

import dataclasses

import pytest
from _mi_issue_forge_fakes import (
    LABELS,
    OTHER_HUMAN_ID,
    PROGRAM_ID,
    RUN_LIMIT_BODY,
    TEAM,
    XLABEL_ID,
    Store,
    at,
    comment,
    hist,
    install,
    j_dup,
    j_human,
    j_type,
    j_verdict,
    make_cfg,
    prompt_comment,
    run_schedule,
    session,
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


def decide(s, cfg=ON, labels=LABELS_X, quiet_now=None, prompts=()) -> Decision:
    return logic.decide_in_progress(s, labels, TEAM, list(prompts), cfg, logic.MISSING, None, quiet_now)


def stopped_in_triage(state: str, code: str | None, lang: str = "en", **params: str) -> dict:
    """history + comments: the program put pixi-needs-human on in Triage (second 10) with the ``code`` comment (second 11;
    None: no comment), then a person moved the issue to ``state`` (second 20). Use as ``snap(..., **stopped_in_triage(...))``."""
    comments = [] if code is None else [comment("stop", at(11), PROGRAM_ID, prompts.program_text(code, lang, **params))]
    history = [hist(10, PROGRAM_ID, add=[NH]), hist(20, OTHER_HUMAN_ID, to_state=state, from_state="triage")]
    return {"history": history, "comments": comments}


def asked_in_triage(state: str) -> dict:
    """Pixi's session question (R11_QUESTION), the stop that gets the R14b comment, then the person's move."""
    return stopped_in_triage(state, "R11_QUESTION")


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
    d = decide(snap(labels, state=state, **({} if awaiting else asked_in_triage(state))))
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
    cases = [(AW, {}, A_CODE_NO_EXECUTE[state]), (NH, asked_in_triage(state), B_CODE[state])]
    if state != "unstarted":  # in Todo with pixi-execute the label is stage 2's (or, off, K1a's no-comment case above)
        cases.append((AW, {}, "R14A_OTHER_EXECUTE"))
    for label, extra, code in cases:
        s = snap([label] + ([EXE] if code == "R14A_OTHER_EXECUTE" else []), state=state, **extra)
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
    question = comment("stop", at(11), PROGRAM_ID, prompts.program_text("R11_QUESTION", "en"))  # the NH cases: Pixi's question
    for label, state in ((AW, "unstarted"), (AW, "backlog"), (NH, "unstarted"), (NH, "started")):
        moved = hist(1000, OTHER_HUMAN_ID, to_state=state, from_state="triage")
        s = snap([label], state=state, history=[hist(10, PROGRAM_ID, add=[label]), moved], comments=[question])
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
    asked = snap([NH], state="unstarted", **stopped_in_triage("unstarted", "R11_QUESTION"))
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
    assert not logic.needs_human_is_a_stage_1_question(unknown, LABELS_X, ON, [])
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


# --- BER-980 D-61, D-42 (away decision 5 reversed by the owner, 2026-10-21): the comment only after Pixi's question ----------

STOP_PARAMS = {
    "R8_ROUNDS": {"rounds": "5"},
    "R11_THIRD_ERROR": {"runs": "3"},
    "R11_WRONG_STEP": {"expected": "Verdict"},
    "R11_BAD_DUPLICATE": {"target": "BER-0"},
    "R_HEADINGS": {"type": "Bug", "detail": "missing: ## Proof"},
    "R_TYPE_LABEL": {"n": "0"},
    "R_REPLY_FORMAT_UNREADABLE": {"step": "review", "path": "en/reply-review.md", "detail": "a key the program does not read: X"},
}


def pr(kind: str, when: float, sess, type_: str | None = None, cid: str = "p1") -> logic.Prompt:
    """A stage-1 prompt the program wrote at second ``when``."""
    return logic.Prompt(prompt_comment(cid, kind, when, sess, type_), kind)


def answered(kind: str, when: float, body: str, cid: str = "p1") -> logic.Prompt:
    return pr(kind, when, session("complete", body=body), "Bug" if kind == "review" else None, cid)


NEEDS_HUMAN_ANSWER = j_human("which API should it use?")


@pytest.mark.rule("D-61", "D-42", "S1-11")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    "code",
    # each stop also carries the stage-1 row of its own (the rule registry reads these literals from the source): the
    # round and heading stops row 8, the type label row 6, the duplicate row 2; the other stops row 11 (the marker above)
    [
        pytest.param("R11_BAD_DUPLICATE", marks=pytest.mark.rule("S1-2")),
        "R11_PIXI_MOVED",
        "R11_QUESTION",
        "R11_RUN_LIMIT",
        "R11_STOPPED",
        "R11_TAKEOVER",
        "R11_THIRD_ERROR",
        "R11_UNREADABLE",
        "R11_WRONG_STEP",
        pytest.param("R8_ROUNDS", marks=pytest.mark.rule("S1-8")),
        pytest.param("R_HEADINGS", marks=pytest.mark.rule("S1-8")),
        "R_TEMPLATES_UNREADABLE",
        "R_REPLY_FORMAT_UNREADABLE",
        pytest.param("R_TYPE_LABEL", marks=pytest.mark.rule("S1-6")),
    ],
)
def test_each_stop_code_in_both_languages_decides_the_comment(code: str, lang: str) -> None:
    """Only R11_QUESTION gets the "Pixi's question is still unanswered" comment; every other stop gets the removal alone. The
    stop is read back from the comment written with the label, in either language (cfg stays English), and it wins over the
    reply: a "Needs human" answer before an R11_PIXI_MOVED stop is no question."""
    for state, comment_code in (("backlog", "R14B_OTHER"), ("unstarted", "R14B_TODO")):
        s = snap([NH], state=state, **stopped_in_triage(state, code, lang, **STOP_PARAMS.get(code, {})))
        d = decide(s, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)])
        if code == "R11_QUESTION":
            assert d.program_comment == comment_code
        else:
            assert (d.row, d.remove, d.program_comment, d.comment_params) == ("14", frozenset({NH}), None, {})


@pytest.mark.rule("D-61", "D-42", "S1-11")
def test_the_stop_code_cases_list_every_stage_1_stop() -> None:
    """The cases above are literals (the rule registry reads their row markers from the source); a new stop code must
    be added there, or this fails."""
    (cases,) = [m.args[1] for m in test_each_stop_code_in_both_languages_decides_the_comment.pytestmark
                if m.name == "parametrize" and m.args[0] == "code"]
    listed = {c.values[0] if hasattr(c, "values") else c for c in cases}
    assert listed == set(prompts.STAGE1_STOP_CODES)


@pytest.mark.rule("D-61", "D-42", "S1-11")
def test_the_stop_comment_wins_in_todo_too() -> None:
    stopped = snap([NH], state="unstarted", **stopped_in_triage("unstarted", "R11_STOPPED"))
    assert decide(stopped).program_comment is None
    asked = snap([NH], state="unstarted", **stopped_in_triage("unstarted", "R11_QUESTION"))
    assert decide(asked).program_comment == "R14B_TODO"


@pytest.mark.rule("D-61", "D-42", "S1-11")
@pytest.mark.parametrize(
    ("name", "make_prompt"),
    # the stop of each case also carries its own stage-1 row (see the stop-code test above)
    [
        pytest.param("R11_STOPPED", lambda: pr("elaborate", 5, session("complete", body=logic.STOPPED_TEXT)), id="R11_STOPPED"),
        pytest.param("R11_PIXI_MOVED", lambda: pr("elaborate", 5, session("awaitingInput")), id="R11_PIXI_MOVED"),
        pytest.param("R11_TAKEOVER", lambda: answered("elaborate", 5, j_type("Bug")), id="R11_TAKEOVER"),
        pytest.param("R11_THIRD_ERROR", lambda: pr("elaborate", 5, logic.NO_SESSION_ERROR), id="R11_THIRD_ERROR"),
        pytest.param("R11_RUN_LIMIT", lambda: pr("elaborate", 5, session("error", body=RUN_LIMIT_BODY)), id="R11_RUN_LIMIT"),
        pytest.param("R11_UNREADABLE", lambda: answered("elaborate", 5, "I think it is a bug"), id="R11_UNREADABLE"),
        pytest.param("R11_WRONG_STEP", lambda: answered("elaborate", 5, j_verdict("Ready")), id="R11_WRONG_STEP"),
        pytest.param("R8_ROUNDS", lambda: answered("review", 5, j_verdict("Fixed")), id="R8_ROUNDS", marks=pytest.mark.rule("S1-8")),
        pytest.param("R_HEADINGS", lambda: answered("review", 5, j_verdict("Fixed")), id="R_HEADINGS", marks=pytest.mark.rule("S1-8")),
        pytest.param("R_TYPE_LABEL", lambda: answered("review", 5, j_verdict("Fixed")), id="R_TYPE_LABEL", marks=pytest.mark.rule("S1-6")),
        pytest.param("R_TEMPLATES_UNREADABLE", lambda: answered("elaborate", 5, j_type("Bug")), id="R_TEMPLATES_UNREADABLE"),
        pytest.param("no prompt at all", lambda: None, id="no prompt at all"),
    ],
)
def test_the_lost_comment_of_a_non_question_stop_gives_no_comment(name: str, make_prompt) -> None:
    """The stop comment is gone (written after the label, the write failed): without positive evidence of a "Needs human"
    answer the label counts as no question, so only the removal (D-42, conservative)."""
    prompt = make_prompt()
    s = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    d = decide(s, prompts=[] if prompt is None else [prompt])
    assert (d.row, d.remove, d.program_comment, d.comment_params) == ("14", frozenset({NH}), None, {})


@pytest.mark.rule("D-61", "D-42", "S1-4")
def test_r4_needs_human_gets_the_comment() -> None:
    """Row 4 writes no comment with its pixi-needs-human, so the answer "Needs human:" of the elaboration is the evidence."""
    s = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    d = decide(s, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)])
    assert d.program_comment == "R14B_OTHER"
    assert text_of(d, ON).startswith("mi-issue-forge: You moved this issue to Backlog, so I removed the pixi-needs-human")
    d = decide(s, cfg=HU, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)])
    assert text_of(d, HU).startswith("mi-issue-forge: Backlog-ba tetted, ezért levettem a pixi-needs-human")


@pytest.mark.rule("D-61", "D-42", "S1-9")
def test_r9_needs_human_gets_the_comment() -> None:
    s = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    assert decide(s, prompts=[answered("review", 5, j_verdict("Needs human"))]).program_comment == "R14B_OTHER"
    assert decide(s, prompts=[answered("review", 5, j_verdict("Ready"))]).program_comment is None


@pytest.mark.rule("D-61", "D-42", "S1-11")
def test_r11_question_with_its_comment_lost_gets_no_comment() -> None:
    """Conservative (D-42): an awaitingInput session alone cannot tell R11_QUESTION from R11_PIXI_MOVED or R11_TAKEOVER, so a
    question stop whose comment was lost is treated as no question: the label goes, nothing is written."""
    s = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    d = decide(s, prompts=[pr("elaborate", 5, session("awaitingInput"))])
    assert (d.row, d.remove, d.program_comment) == ("14", frozenset({NH}), None)


@pytest.mark.rule("D-61", "D-42", "S1-4")
def test_only_the_last_prompt_before_the_write_counts() -> None:
    s = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    older = [answered("elaborate", 3, NEEDS_HUMAN_ANSWER, "p1"), answered("elaborate", 5, j_type("Bug"), "p2")]
    assert decide(s, prompts=older).program_comment is None
    # a prompt written after the label write is not the one that stopped
    later = [answered("elaborate", 5, j_type("Bug"), "p1"), answered("elaborate", 30, NEEDS_HUMAN_ANSWER, "p2")]
    assert decide(s, prompts=later).program_comment is None
    assert decide(s, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)]).program_comment == "R14B_OTHER"


@pytest.mark.rule("D-61", "D-42", "S1-4")
def test_a_coalesced_program_entry_reads_the_prompt_before_its_last_change() -> None:
    """Probe 6: the program's start (R1) and its stop write merge into one entry created before the prompt; its ``at`` is the
    time of the stop write, so the prompt written between the two still counts."""
    history = [hist(10, PROGRAM_ID, add=[NH], created=1), hist(20, OTHER_HUMAN_ID, to_state="backlog", from_state="triage")]
    answer = [answered("elaborate", 5, NEEDS_HUMAN_ANSWER)]
    assert decide(snap([NH], state="backlog", history=history), prompts=answer).program_comment == "R14B_OTHER"
    stopped = comment("stop", at(11), PROGRAM_ID, prompts.program_text("R11_STOPPED", "en"))
    assert decide(snap([NH], state="backlog", history=history, comments=[stopped]), prompts=answer).program_comment is None


@pytest.mark.rule("D-61", "D-42", "S1-4", "S1-11")
def test_a_stop_comment_outside_the_window_does_not_count() -> None:
    question = comment("old", at(11), PROGRAM_ID, prompts.program_text("R11_QUESTION", "en"))
    # (a) an older cycle: the question stop of the first label, then the person removed it, then the program put it on again (R4)
    again = [
        hist(10, PROGRAM_ID, add=[NH]), hist(15, OTHER_HUMAN_ID, remove=[NH]), hist(30, PROGRAM_ID, add=[NH]),
        hist(40, OTHER_HUMAN_ID, to_state="backlog", from_state="triage"),
    ]
    s = snap([NH], state="backlog", history=again, comments=[question])
    assert decide(s, prompts=[answered("elaborate", 25, j_type("Bug"))]).program_comment is None  # not the old question
    assert decide(s, prompts=[answered("elaborate", 25, NEEDS_HUMAN_ANSWER)]).program_comment == "R14B_OTHER"  # the evidence decides
    # (b) a later one: a label change ends the window, so a question text written after it is not this write's
    after = comment("later", at(16), PROGRAM_ID, prompts.program_text("R11_QUESTION", "en"))
    history = [
        hist(10, PROGRAM_ID, add=[NH]), hist(15, OTHER_HUMAN_ID, add=[LABELS.types["Bug"]]),
        hist(20, OTHER_HUMAN_ID, to_state="backlog", from_state="triage"),
    ]
    s = snap([NH], state="backlog", history=history, comments=[after])
    assert decide(s, prompts=[answered("elaborate", 5, j_type("Bug"))]).program_comment is None


@pytest.mark.rule("D-61", "D-42", "S1-11")
def test_a_persons_copy_of_the_question_text_does_not_count() -> None:
    copy = comment("copy", at(11), OTHER_HUMAN_ID, prompts.program_text("R11_QUESTION", "en"))
    s = snap([NH], state="backlog", history=stopped_in_triage("backlog", None)["history"], comments=[copy])
    assert decide(s, prompts=[answered("elaborate", 5, j_type("Bug"))]).program_comment is None
    # the removal failed after the program's R14b comment: the R14b text is no stop code, and it is not written twice
    base = snap([NH], state="backlog", **stopped_in_triage("backlog", None))
    first = decide(base, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)])
    assert first.program_comment == "R14B_OTHER"
    written = comment("r14b", at(25), PROGRAM_ID, text_of(first))
    assert prompts.stop_comment_code(written.body) is None
    again = dataclasses.replace(base, comments=(written,))
    assert decide(again, prompts=[answered("elaborate", 5, NEEDS_HUMAN_ANSWER)]).program_comment is None


@pytest.mark.rule("D-61", "D-42", "S1-2")
def test_a_duplicate_reopened_by_a_person_gets_no_comment() -> None:
    """Row 2 puts pixi-needs-human on the duplicate it closes (no comment, reply "Duplicate of"). When a person later moves the
    issue from Duplicate to Backlog the last reply is not "Needs human": only the removal."""
    history = [
        hist(10, PROGRAM_ID, add=[NH]), hist(12, None, to_state="duplicate", from_state="triage"),
        hist(20, OTHER_HUMAN_ID, to_state="backlog", from_state="duplicate"),
    ]
    s = snap([NH], state="backlog", history=history)
    d = decide(s, prompts=[answered("elaborate", 5, j_dup("BER-0"))])
    assert (d.row, d.remove, d.program_comment) == ("14", frozenset({NH}), None)


# --- the rounds ---------------------------------------------------------------------------------------


def _stop_in_triage(store: Store, session_kwargs: dict) -> object:
    """A Triage issue the program started (pixi-elaborating, by the program) whose finished prompt makes the next round stop."""
    issue = store.add_issue("BER-1", labels_=[], age_seconds=100_000)
    store.human_change(issue, add=[LABELS.elaborating], actor=PROGRAM_ID)
    store.add_prompt(issue, "elaborate", **session_kwargs)
    return issue


QUESTION_SESSION = {"status": "awaitingInput", "terminal_kind": "elicitation", "terminal_body": "Which API?"}
STOPPED_SESSION = {"status": "complete", "terminal_kind": "response", "terminal_body": logic.STOPPED_TEXT}
NEEDS_HUMAN_SESSION = {"status": "complete", "terminal_kind": "response", "terminal_body": NEEDS_HUMAN_ANSWER}


@pytest.mark.rule("D-61", "D-42", "S1-11")
@pytest.mark.parametrize("coalesce", [False, True])
def test_round_a_question_stop_then_a_move_out_of_triage_writes_the_r14b_comment(monkeypatch, coalesce: bool) -> None:
    store = Store(coalesce=coalesce)
    issue = _stop_in_triage(store, QUESTION_SESSION)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels", "CreateComment"] and issue.label_ids == {NH}
    assert issue.comments[-1].body == prompts.program_text("R11_QUESTION", "en")
    store.calls.clear()
    store.human_change(issue, to_state="backlog")
    store.advance(QUIET)
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment", "UpdateLabels"] and issue.label_ids == set()
    assert issue.comments[-1].body.startswith("mi-issue-forge: You moved this issue to Backlog, so I removed the pixi-needs-human")


@pytest.mark.rule("D-61", "D-42", "S1-11")
@pytest.mark.parametrize("coalesce", [False, True])
def test_round_a_non_question_stop_then_a_move_out_of_triage_only_removes_the_label(monkeypatch, coalesce: bool) -> None:
    store = Store(coalesce=coalesce)
    issue = _stop_in_triage(store, STOPPED_SESSION)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels", "CreateComment"] and issue.label_ids == {NH}
    assert issue.comments[-1].body == prompts.program_text("R11_STOPPED", "en")
    store.calls.clear()
    store.human_change(issue, to_state="backlog")
    store.advance(QUIET)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels"] and issue.label_ids == set()


@pytest.mark.rule("D-61", "D-42", "S1-4")
@pytest.mark.parametrize("coalesce", [False, True])
def test_round_r4_then_a_move_out_of_triage_writes_the_r14b_comment(monkeypatch, coalesce: bool) -> None:
    store = Store(coalesce=coalesce)
    issue = _stop_in_triage(store, NEEDS_HUMAN_SESSION)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels"] and issue.label_ids == {NH}  # row 4 writes no comment
    store.calls.clear()
    store.human_change(issue, to_state="backlog")
    store.advance(QUIET)
    run_schedule(FakeContext())
    assert store.mutations() == ["CreateComment", "UpdateLabels"] and issue.label_ids == set()
    assert issue.comments[-1].body.startswith("mi-issue-forge: You moved this issue to Backlog, so I removed the pixi-needs-human")


@pytest.mark.rule("D-61", "D-42", "S1-11")
@pytest.mark.parametrize("coalesce", [False, True])
def test_round_a_lost_stop_comment_gives_no_r14b_comment(monkeypatch, coalesce: bool) -> None:
    """The label is on but the stop comment was lost: no evidence of a question, so the later removal writes no comment."""
    store = Store(coalesce=coalesce)
    issue = _stop_in_triage(store, STOPPED_SESSION)
    install(monkeypatch, store, EXECUTE_ENABLED=True)
    _fail_once(store, "CreateComment", TransportError("timeout"))
    run_schedule(FakeContext())
    assert issue.label_ids == {NH} and [c for c in issue.comments if c.user_id == PROGRAM_ID and c.body.startswith("mi-issue-forge")] == []
    store.calls.clear()
    store.human_change(issue, to_state="backlog")
    store.advance(QUIET)
    run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels"] and issue.label_ids == set()
