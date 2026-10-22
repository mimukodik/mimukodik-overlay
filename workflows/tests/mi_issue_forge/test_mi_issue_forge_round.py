"""End-to-end schedule rounds against ``FakeLinear`` (write order, guards, limits, chaining)."""

from __future__ import annotations

import pytest
import _mi_issue_forge_fakes as fakes
from _mi_issue_forge_fakes import (
    FIXTURES,
    TEAM_BUG_LABEL_ID,
    TEAM_FEATURE_LABEL_ID,
    TEAM_IMPROVEMENT_LABEL_ID,
    WORKSPACE_BUG_LABEL_ID,
    OTHER_HUMAN_ID,
    LABELS,
    MIM_TEAM,
    PROGRAM_ID,
    RUN_LIMIT_BODY,
    TEAM,
    Store,
    install,
    j_dup,
    j_type,
    j_verdict,
    run_schedule,
)
from _support import FakeContext

import mi_issue_forge.config as config_module
import mi_issue_forge.workflow as entry
import mi_issue_forge.clients as http
import mi_issue_forge.prompts as prompts
import mi_issue_forge.run as run_module

EL, PR, NH, AW = LABELS.elaborating, LABELS.plan_review, LABELS.needs_human, LABELS.awaiting
BUG, FEATURE = LABELS.types["Bug"], LABELS.types["Feature"]
FIXED = j_verdict("Fixed")


def golden(kind: str, lang: str = "en", type_: str | None = None) -> bytes:
    name = f"{kind}.{lang}" + (f".{type_}" if type_ else "") + ".md"
    return (FIXTURES / "golden" / name).read_bytes()


def start(store: Store, ident: str, body: str, age: int = 3600, label: str = EL, team: str = "BER"):
    """A Triage issue the program already started: label by the program, finished prompt."""
    issue = store.add_issue(ident, age_seconds=age, team=team)
    store.human_change(issue, add=[label], actor=PROGRAM_ID)
    prompt = store.add_prompt(
        issue, "elaborate", status="complete", terminal_kind="response", terminal_body=body
    )
    return issue, prompt


def run(monkeypatch, store, ctx=None, porta=None, **overrides):
    install(monkeypatch, store, porta, **overrides)
    ctx = ctx or FakeContext()
    return run_schedule(ctx), ctx


def ops(store: Store) -> list[str]:
    return [op for op, _args in store.calls]


# --- the switch and the credentials -------------------------------------------------------


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_disabled_does_no_io(monkeypatch) -> None:
    def forbidden(cfg):
        raise AssertionError("clients must not be created while disabled")

    monkeypatch.setattr(run_module, "_make_clients", forbidden)
    ctx = FakeContext()
    monkeypatch.setattr(entry, "ENABLED", False)
    assert run_schedule(ctx) == {"version": 1, "skipped": "disabled"}
    assert fakes.run_webhook_body(ctx, {"type": "Issue"}) == {"version": 1, "skipped": "disabled"}
    assert ctx.steps == [] and ctx.logs == []


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_label_before_comment_order(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    run(monkeypatch, store)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]
    # A row 11: the label first, then the program comment with the app credential.
    store = Store()
    start(store, "BER-2", "no keyword at all")
    run(monkeypatch, store)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_everything_is_written_as_the_app(monkeypatch) -> None:
    store = Store(coalesce=True)
    start(store, "BER-1", j_type("Bug"))
    start(store, "BER-2", "no keyword", age=7200)
    store.add_issue("BER-3", age_seconds=100)
    run(monkeypatch, store)
    seen = store.mutations()
    assert "CreatePromptComment" in seen and "CreateComment" in seen
    assert not hasattr(fakes.make_clients(store), "user")  # no second, personal credential
    authors = {c.user_id for i in store.issues.values() for c in i.comments}
    assert authors == {PROGRAM_ID}  # every prompt and program comment is the app's


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_every_step_name_is_unique_and_semantic(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Bug"))
    _result, ctx = run(monkeypatch, store)
    assert len(ctx.steps) == len(set(ctx.steps))
    assert any(s.startswith("labels:BER-1:3:") for s in ctx.steps)
    assert any(s.startswith("prompt:BER-1:review:Bug:") for s in ctx.steps)


# --- the probe allowlist ---------------------------------------------------------------------------


@pytest.mark.no_rule("probe allowlist (ONLY_ISSUE_IDS): a switch, not a row")
def test_allowlist_limits_new_issues_to_the_listed_one(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", age_seconds=5000)  # the oldest comes first without a limit
    store.add_issue("BER-2", age_seconds=4000)
    result, ctx = run(monkeypatch, store, MAX_RUNNING=10, ONLY_ISSUE_IDS=frozenset({"issue-BER-2"}))
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-BER-2"]
    assert [i["issue"] for i in result["issues"]] == ["BER-2"]
    assert result["only_issues"] == ["issue-BER-2"]
    (start_log,) = [f for event, f in ctx.logs if event == "mi_issue_forge_round_start"]
    assert start_log["only_issues"] == 1
    assert "issue-BER-1" not in [a.get("id") for _op, a in store.calls]


@pytest.mark.no_rule("probe allowlist (ONLY_ISSUE_IDS): a switch, not a row")
def test_without_an_allowlist_both_new_issues_are_handled(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", age_seconds=5000)
    store.add_issue("BER-2", age_seconds=4000)
    result, ctx = run(monkeypatch, store, MAX_RUNNING=10)
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-BER-1", "issue-BER-2"]
    assert result["only_issues"] is None
    (start_log,) = [f for event, f in ctx.logs if event == "mi_issue_forge_round_start"]
    assert start_log["only_issues"] is None


@pytest.mark.no_rule("probe allowlist (ONLY_ISSUE_IDS): a switch, not a row")
def test_allowlist_does_not_count_other_running_issues(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Bug"), age=9000)  # running, but not on the list
    start(store, "BER-2", j_type("Bug"), age=8000)  # running, not on the list
    # D-52: a new Triage issue starts only after 5 quiet minutes, so BER-3 is older than that (it was 100 s).
    store.add_issue("BER-3", age_seconds=400)
    result, _ = run(monkeypatch, store, ONLY_ISSUE_IDS=frozenset({"issue-BER-3"}))
    # The two other running issues hold no slot (MAX_RUNNING=2), so BER-3 may start.
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-BER-3"]
    assert result["running"] == 1


@pytest.mark.no_rule("probe allowlist (ONLY_ISSUE_IDS): a switch, not a row")
def test_allowlist_limits_the_in_progress_list(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Bug"), age=9000)
    start(store, "BER-2", j_type("Feature"), age=8000)
    result, _ = run(monkeypatch, store, ONLY_ISSUE_IDS=frozenset({"issue-BER-2"}))
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-BER-2"]
    assert {i["issue"] for i in result["issues"]} == {"BER-2"}  # row 3 and the chained row 5
    assert result["running"] == 1
    # The same state without a limit moves both running issues.
    store = Store()
    start(store, "BER-1", j_type("Bug"), age=9000)
    start(store, "BER-2", j_type("Feature"), age=8000)
    run(monkeypatch, store)
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-BER-1", "issue-BER-2"]


@pytest.mark.no_rule("probe allowlist (ONLY_ISSUE_IDS): a switch, not a row")
def test_an_empty_allowlist_touches_nothing(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Bug"))
    store.add_issue("BER-2")
    result, _ = run(monkeypatch, store, ONLY_ISSUE_IDS=frozenset())
    assert store.calls == [] and result["issues"] == [] and result["running"] == 0


# --- the posted prompt ----------------------------------------------------------------------


def scenario_row1(store):
    store.add_issue("BER-1")


def scenario_row5(store):
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL])  # a person sets plan-review afterwards


def scenario_row7(store):
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)


def scenario_row10(store):
    issue = store.add_issue("BER-1")
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "elaborate", status="error", terminal_kind="error", terminal_body="boom")


@pytest.mark.no_rule("golden bytes of the posted prompt")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    ("scenario", "kind", "type_"),
    [
        (scenario_row1, "elaborate", None),
        (scenario_row5, "review", "Bug"),
        (scenario_row7, "review", "Bug"),
        (scenario_row10, "elaborate", None),
    ],
    ids=["row1", "row5", "row7", "row10"],
)
def test_posted_prompt_bytes_equal_golden(monkeypatch, scenario, kind, type_, lang) -> None:
    store = Store()
    scenario(store)
    run(monkeypatch, store, LANGUAGE=lang)
    posted = [a["body"] for op, a in store.calls if op == "CreatePromptComment"]
    assert len(posted) == 1
    assert posted[0].encode("utf-8") == golden(kind, lang, type_)


# --- guards ---------------------------------------------------------------------------------


@pytest.mark.rule("S1-1")
def test_reread_mismatch_aborts_issue(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1")
    reads = {"n": 0}

    def hook(s, args):
        reads["n"] += 1
        if reads["n"] == 2:  # the re-read right before the write
            s.human_change(issue, add=[LABELS.skip])

    store.hooks["IssueCore"] = hook
    result, ctx = run(monkeypatch, store)
    assert store.calls == []
    assert result["issues"][0]["applied"] is False
    assert ("mi_issue_forge_issue_changed_skip", {"issue": "BER-1", "row": "1"}) in ctx.logs


@pytest.mark.rule("S1-1")
def test_reread_state_change_aborts_issue(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1")
    reads = {"n": 0}

    def hook(s, args):
        reads["n"] += 1
        if reads["n"] == 2:  # a person moves the status right before the write
            s.human_change(issue, to_state="unstarted")

    store.hooks["IssueCore"] = hook
    result, ctx = run(monkeypatch, store)
    assert store.calls == []
    assert result["issues"][0]["applied"] is False
    assert ("mi_issue_forge_issue_changed_skip", {"issue": "BER-1", "row": "1"}) in ctx.logs


@pytest.mark.rule("S1-8")
def test_older_stopped_review_session_is_not_a_round(monkeypatch) -> None:
    # The orchestrator must read the terminal activity of the older review sessions too:
    # four finished rounds and one stopped session is not the fifth round (row 8).
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "review", "Bug", "complete", "response", "Stopped on request.")
    for _ in range(4):
        store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)
    result, _ctx = run(monkeypatch, store)
    assert result["issues"][0]["row"] == "7"
    assert result["issues"][0]["applied"] is True


@pytest.mark.rule("S1-8")
def test_earlier_error_session_with_good_first_answer_counts_as_round(monkeypatch) -> None:
    # A human's later run left the raw status at error, but the program's own answer was
    # "Verdict": "Fixed": that is a finished round, so with four more it is the fifth (row 8).
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "review", "Bug", "error", terminal=("complete", "response", FIXED))
    for _ in range(4):
        store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)
    result, _ctx = run(monkeypatch, store)
    assert store.reads.count("SessionTerminal") == 5  # the errored review session is read too
    assert result["issues"][0]["row"] == "8"


@pytest.mark.rule("S1-8")
def test_earlier_error_session_without_a_good_answer_is_not_a_round(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "review", "Bug", "error", "error", "boom")
    for _ in range(4):
        store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)
    result, _ctx = run(monkeypatch, store)
    assert result["issues"][0]["row"] == "7"


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_exclusive_label_error_skips_issue(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1")

    def hook(s, args):  # a person adds another flow label right before the update lands
        s.human_change(issue, add=[NH])

    store.hooks["UpdateLabels"] = hook
    result, _ctx = run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels"]  # attempted, rejected, nothing else written
    assert result["issues"][0]["applied"] is False
    assert issue.label_ids == {NH}


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_newer_prompt_guard_prevents_double_post(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1")
    reads = {"n": 0}

    def hook(s, args):
        reads["n"] += 1
        if reads["n"] == 2:  # another round posted its prompt between our snapshot and our post
            s.add_prompt(issue, "elaborate", status="active")

    store.hooks["IssueComments"] = hook
    result, _ctx = run(monkeypatch, store)
    assert "CreatePromptComment" not in ops(store)
    assert len([c for c in issue.comments]) == 1
    assert result["issues"][0]["applied"] is False


# --- limits -----------------------------------------------------------------------------------


@pytest.mark.rule("S1-1")
def test_new_issues_start_oldest_first_up_to_the_limit(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-3", age_seconds=100)
    store.add_issue("BER-1", age_seconds=5000)
    store.add_issue("BER-2", age_seconds=900)
    result, _ = run(monkeypatch, store)
    started = [a["id"] for op, a in store.calls if op == "UpdateLabels"]
    assert started == ["issue-BER-1", "issue-BER-2"]
    assert result["running"] == 2


@pytest.mark.rule("S1-1")
def test_running_limit_counts_unlabelled_unfinished(monkeypatch) -> None:
    store = Store()
    running_issue = store.add_issue("BER-1", age_seconds=9000)
    store.human_change(running_issue, add=[EL], actor=PROGRAM_ID)
    store.add_prompt(running_issue, "elaborate", status="active")
    stuck = store.add_issue("BER-2", age_seconds=5000)  # no label, prompt still unfinished
    store.add_prompt(stuck, "elaborate", status="pending")
    store.add_issue("BER-3", age_seconds=100)
    result, _ = run(monkeypatch, store)
    assert store.calls == []
    assert result["running"] == 2


@pytest.mark.rule("S1-1")
def test_limit_lowered_does_not_stop_running(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Bug"), age=9000)
    start(store, "BER-2", j_type("Feature"), age=8000)
    store.add_issue("BER-3", age_seconds=100)
    result, _ = run(monkeypatch, store, MAX_RUNNING=1)
    labelled = [a["id"] for op, a in store.calls if op == "UpdateLabels"]
    assert labelled == ["issue-BER-1", "issue-BER-2"]  # both running issues move on
    assert "issue-BER-3" not in labelled  # nothing new starts above the limit
    assert result["running"] == 2


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_comment_budget_stops_round(monkeypatch) -> None:
    store = Store()
    for n in range(4):
        store.add_issue(f"BER-{n + 1}", age_seconds=5000 - n)
    result, ctx = run(monkeypatch, store, MAX_RUNNING=10, MAX_COMMENTS_PER_ROUND=2)
    assert ops(store).count("CreatePromptComment") == 2
    assert ops(store).count("UpdateLabels") == 2
    assert any(event == "mi_issue_forge_comment_budget_exhausted" for event, _ in ctx.logs)
    assert result["running"] == 2


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_time_budget_stops_starting_new_issues(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1", age_seconds=5000)
    store.add_issue("BER-2", age_seconds=4000)
    readings = [0.0, 0.0]  # round start, first check; every later reading is past the budget
    monkeypatch.setattr(run_module, "_monotonic", lambda: readings.pop(0) if readings else 1000.0)
    _result, ctx = run(monkeypatch, store, MAX_RUNNING=10)
    started = [a["id"] for op, a in store.calls if op == "UpdateLabels"]
    assert started == ["issue-BER-1"]
    assert any(event == "mi_issue_forge_budget_exhausted" for event, _ in ctx.logs)


# --- chaining -------------------------------------------------------------------------------------


@pytest.mark.rule("S1-3", "S1-5")
def test_chain_row3_then_row5_same_round(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Feature"))
    result, _ = run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=True)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]
    assert [i["row"] for i in result["issues"]] == ["3", "5"]
    body = [a["body"] for op, a in store.calls if op == "CreatePromptComment"][0]
    assert body.encode() == golden("review", "en", "Feature")


@pytest.mark.rule("S1-3", "S1-5")
def test_chain_off_waits_for_the_next_round(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Feature"))
    result, _ = run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    assert store.mutations() == ["UpdateLabels"]
    assert [i["row"] for i in result["issues"]] == ["3"]
    store.advance(600)
    result, _ = run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]
    assert [i["row"] for i in result["issues"]] == ["5"]
    assert issue.label_ids == {PR, FEATURE}


# --- failures ----------------------------------------------------------------------------------------


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_missing_app_credential_writes_nothing(monkeypatch) -> None:
    store = Store()
    store.credential_present = False
    store.add_issue("BER-1")
    result, _ = run(monkeypatch, store)
    assert store.calls == []  # not even the label
    assert result["errors"][0]["issue"] == "BER-1"
    assert result["errors"][0]["error"] == "CredentialMissing"


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_prompt_files_unreadable_writes_nothing(monkeypatch, tmp_path) -> None:
    store = Store()
    store.add_issue("BER-1")
    monkeypatch.setattr(config_module, "DATA_DIR", tmp_path / "no-data")
    result, ctx = run(monkeypatch, store)
    assert result["error"] == "prompt_files_unreadable"
    assert store.calls == [] and store.reads == []
    assert ctx.logs[0][0] == "mi_issue_forge_error"


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_label_mismatch_returns_error_and_writes_nothing(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    missing = [i for i in fakes.LABEL_INFOS if i.name != "pixi-skip"]
    monkeypatch.setattr(fakes, "LABEL_INFOS", missing)
    result, _ = run(monkeypatch, store)
    assert result["error"] == "label_mismatch"
    assert store.calls == []


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_team_id_mismatch_skips_the_team(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    result, _ = run(monkeypatch, store, TEAM_IDS={"BER": "00000000-0000-4000-8000-000000000000"})
    assert store.calls == []
    assert result["errors"] == [{"team": "BER", "error": "team_mismatch"}]


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_never_raises_on_linear_error(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")

    def boom(s, args):
        raise http.LinearError(500, "upstream unavailable")

    store.hooks["Teams"] = boom
    result, ctx = run(monkeypatch, store)
    assert result["error"] == "LinearError" and result["version"] == 1
    assert "upstream unavailable" in result["detail"]
    assert ctx.logs[-1][0] == "mi_issue_forge_error"


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_one_failing_issue_does_not_stop_the_others(monkeypatch) -> None:
    store = Store()
    bad = store.add_issue("BER-1", age_seconds=5000)
    store.add_issue("BER-2", age_seconds=4000)

    def boom(s, args):
        if args["id"] == bad.id:
            raise http.LinearError(502, "bad gateway")

    store.hooks["IssueHistory"] = boom
    result, _ = run(monkeypatch, store)
    assert [e["issue"] for e in result["errors"]] == ["BER-1"]
    started = [a["id"] for op, a in store.calls if op == "UpdateLabels"]
    assert started == ["issue-BER-2"]


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_prompt_written_by_someone_else_is_reported(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1")
    store.comment_author = OTHER_HUMAN_ID  # a wrong credential: not the program's app user
    first, _ = run(monkeypatch, store)
    assert first["errors"] == [{"issue": "BER-1", "error": "prompt_author_mismatch"}]
    assert len(issue.comments) == 1 and issue.comments[0].session is None
    assert ops(store) == ["UpdateLabels", "CreatePromptComment"]


# --- no agent session: wait 14 minutes, error at 15 (audit F1) -----------------------------------------


def start_without_session(store: Store, ident: str):
    """A Triage issue the program started whose prompt comment never got a session."""
    issue = store.add_issue(ident, age_seconds=3600)
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    prompt = store.add_prompt(issue, "elaborate", status=None)
    return issue, prompt


@pytest.mark.rule("S1-10")
def test_no_session_at_14_minutes_waits(monkeypatch) -> None:
    store = Store()
    issue, prompt = start_without_session(store, "BER-1")
    store.advance(14 * 60)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["wait"]
    assert store.calls == [] and len(issue.comments) == 1


@pytest.mark.rule("S1-10")
def test_no_session_at_15_minutes_reposts_the_prompt(monkeypatch) -> None:
    store = Store()
    issue, prompt = start_without_session(store, "BER-1")
    store.advance(15 * 60)
    result, _ = run(monkeypatch, store)
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("10", "R10_RETRY")]
    assert ops(store) == ["CreatePromptComment"]  # row 10 changes no label
    assert len(issue.comments) == 2 and issue.comments[1].user_id == PROGRAM_ID
    # The repost got a session (Linearbot opens it), so the next round waits.
    store.advance(600)
    again, _ = run(monkeypatch, store)
    assert [i["row"] for i in again["issues"]] == ["wait"]


@pytest.mark.rule("S1-10", "S1-11")
def test_third_missing_session_goes_to_needs_human_with_the_third_error_text(monkeypatch) -> None:
    store = Store()
    issue, _ = start_without_session(store, "BER-1")
    store.auto_session_status = None  # Linearbot never opens a session
    for _round in range(2):
        store.advance(15 * 60)
        result, _ = run(monkeypatch, store)
        assert [i["row"] for i in result["issues"]] == ["10"]
    assert len(issue.comments) == 3
    store.advance(15 * 60)
    result, _ = run(monkeypatch, store)
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("11", "R11_THIRD_ERROR")]
    assert issue.label_ids == {NH}
    assert ops(store)[-2:] == ["UpdateLabels", "CreateComment"]
    assert issue.comments[-1].body == prompts.program_text("R11_THIRD_ERROR", "en", runs="3")


@pytest.mark.rule("S1-10")
def test_a_session_that_appears_later_is_used(monkeypatch) -> None:
    store = Store()
    issue, prompt = start_without_session(store, "BER-1")
    store.advance(20 * 60)
    prompt.session = fakes.Session("session-late", "complete", "response", j_type("Bug"))
    result, _ = run(monkeypatch, store)
    # The reply is read as usual (row 3, chained to the row 5 review prompt), not reposted as row 10.
    assert [i["row"] for i in result["issues"]] == ["3", "5"]
    assert issue.label_ids == {PR, BUG}


@pytest.mark.rule("S1-10", "S1-11")
def test_run_limit_detection_is_unaffected_by_the_no_session_rule(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", RUN_LIMIT_BODY)
    store.comment(issue.comments[-1].id).session = fakes.Session(
        "session-limit", "error", "error", RUN_LIMIT_BODY
    )
    store.advance(3 * 3600)
    result, _ = run(monkeypatch, store)
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("11", "R11_RUN_LIMIT")]


# --- dry run and no-ops ---------------------------------------------------------------------------------


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_dry_run_writes_nothing_logs_intents(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    start(store, "BER-2", "no keyword", age=7000)
    result, ctx = run(monkeypatch, store, DRY_RUN=True)
    assert store.calls == []
    assert result["dry_run"] is True
    assert all(i["applied"] for i in result["issues"] if i["row"] in ("1", "11"))
    intents = [fields for event, fields in ctx.logs if event == "mi_issue_forge_would_write"]
    assert {f["row"] for f in intents} == {"1", "11"}
    assert ctx.steps == []


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_gate_and_waiting_issues_are_not_written(monkeypatch) -> None:
    store = Store()
    gate = store.add_issue("BER-1", labels_=[NH])
    waiting = store.add_issue("BER-2", labels_=[AW], age_seconds=100)
    result, _ = run(monkeypatch, store)
    assert store.calls == []
    assert {i["reason"] for i in result["issues"]} == {"case13_gate"}
    assert gate.label_ids == {NH} and waiting.label_ids == {AW}


@pytest.mark.no_rule("round plumbing: budgets, guards and logging; no row of its own")
def test_round_log_carries_prompt_file_hashes_and_no_prompt_text(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    _result, ctx = run(monkeypatch, store)
    start_event = next(f for e, f in ctx.logs if e == "mi_issue_forge_round_start")
    assert set(start_event["files"]) == set(prompts.expected_paths())
    for _event, fields in ctx.logs:
        assert "Elaborate this issue" not in repr(fields)


# --- duplicate (probe 12) and row 11 --------------------------------------------------------------------------


def duplicate_scenario(store):
    store.add_issue("BER-5", state="backlog", age_seconds=99999)
    issue, _ = start(store, "BER-1", j_dup("BER-5"))
    return issue


@pytest.mark.rule("S1-2")
def test_row2_duplicate_relation_moves_the_state(monkeypatch) -> None:
    store = Store()
    issue = duplicate_scenario(store)
    run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels", "CreateRelation"]  # the relation moved the state by itself
    assert issue.label_ids == {NH}
    assert issue.state_type == "duplicate" and issue.duplicate_of == ["issue-BER-5"]


@pytest.mark.rule("S1-14b", "D-18")
def test_a_the_needs_human_of_the_programs_own_duplicate_close_survives_the_next_round(monkeypatch) -> None:
    """BER-980 (a): K1b must not take off the pixi-needs-human that row 2 put on when it closed the issue as a
    duplicate; it stays until a person removes it. The same label on a person's duplicate close is removed."""
    for coalesce in (False, True):
        store = Store(coalesce=coalesce)
        issue = duplicate_scenario(store)
        run(monkeypatch, store)
        assert issue.state_type == "duplicate" and issue.label_ids == {NH}
        store.calls.clear()
        run(monkeypatch, store)  # the next round: K1 looks at it again
        assert issue.label_ids == {NH} and "UpdateLabels" not in ops(store)
    # a person closed another issue as a duplicate after the program had put needs-human on it
    store = Store()
    other = store.add_issue("BER-7", age_seconds=99999)
    store.human_change(other, add=[NH], actor=PROGRAM_ID)
    store.human_change(other, to_state="duplicate")
    # D-52 + K3: the removal waits for 5 quiet minutes after the person's move (it was immediate before).
    run(monkeypatch, store)
    assert other.label_ids == {NH}
    store.advance(300)
    run(monkeypatch, store)
    assert other.label_ids == set()


@pytest.mark.rule("S1-2")
def test_row2_sets_the_state_when_the_relation_did_not(monkeypatch) -> None:
    store = Store()
    store.relation_sets_state = False
    issue = duplicate_scenario(store)
    run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels", "CreateRelation", "SetState"]
    assert issue.state_type == "duplicate"


@pytest.mark.no_rule("test double check (the fake Linear)")
def test_fake_rejects_duplicate_state_without_relation() -> None:
    store = Store()
    issue = store.add_issue("BER-1")
    client = fakes.FakeLinear(store)
    import asyncio

    with pytest.raises(http.LinearInputError, match="duplicate issue relation"):
        asyncio.run(client.set_state(issue.id, fakes.TEAM.duplicate_id))


@pytest.mark.rule("S1-2")
def test_row2_invalid_original_goes_to_needs_human_with_a_comment(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-5", state="completed", age_seconds=99999)
    issue, _ = start(store, "BER-1", j_dup("BER-5"))
    run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels", "CreateComment"]
    assert issue.state_type == "triage"
    text = issue.comments[-1].body
    assert text == prompts.program_text("R11_BAD_DUPLICATE", "en", target="BER-5")
    assert "@" not in text


@pytest.mark.rule("S1-2")
def test_a_duplicate_original_that_does_not_exist_is_invalid(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_dup("BER-77"))
    run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels", "CreateComment"]
    assert issue.label_ids == {NH}


@pytest.mark.rule("S1-14")
def test_row14_removes_the_label_outside_triage(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, to_state="unstarted")
    run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels"]
    assert issue.label_ids == set()


# --- the whole path ---------------------------------------------------------------------------------------------------


@pytest.mark.rule("S1-1", "S1-3", "S1-6")
def test_full_happy_path(monkeypatch) -> None:
    store = Store(coalesce=True)  # probe 6: the program's own history entries merge
    issue = store.add_issue("BER-1")

    def finish_latest(body: str) -> None:
        latest = [c for c in issue.comments if c.session is not None][-1]
        store.finish_session(latest.id, "complete", "response", body)

    # Round 1: row 1.
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["1"]
    assert issue.label_ids == {EL}
    assert prompts.prompt_kind(issue.comments[-1].body, fakes.heads()) == "elaborate"

    # While the session runs, the next round only waits.
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["wait"]

    # Round 2: Type Feature -> row 3, chained into row 5 (the review prompt).
    finish_latest(j_type("Feature"))
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["3", "5"]
    assert issue.label_ids == {PR, FEATURE}

    # Round 3: Fixed -> row 7, a second review round.
    finish_latest(j_verdict("Fixed"))
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["7"]
    assert issue.label_ids == {PR, FEATURE}

    # Round 4: Ready -> row 6.
    finish_latest(j_verdict("Ready"))
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["6"]
    assert issue.label_ids == {AW, FEATURE}

    # Round 5: the human gate, nothing to do.
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["case13"]
    assert ops(store) == [
        "UpdateLabels", "CreatePromptComment",  # round 1
        "UpdateLabels", "CreatePromptComment",  # round 2, rows 3 and 5
        "CreatePromptComment",                  # round 3, row 7
        "UpdateLabels",                         # round 4, row 6
    ]
    assert all(c.user_id == PROGRAM_ID for c in issue.comments)


# --- identity guard (review of 21d385c, F1) ---------------------------------------------------------------


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_wrong_viewer_writes_nothing_and_ends_the_round_with_identity_mismatch(monkeypatch) -> None:
    store = Store()
    store.viewer = fakes.FORMER_KEY_OWNER_ID  # a personal token was injected by mistake
    issue = store.add_issue("BER-1")
    result, ctx = run(monkeypatch, store)
    assert result["error"] == "identity_mismatch" and result["version"] == 1
    assert store.calls == [] and issue.comments == [] and issue.label_ids == set()
    assert "ListNew" not in store.reads and "IssueCore" not in store.reads  # nothing after the guard
    assert ctx.logs[-1][0] == "mi_issue_forge_error"
    assert ctx.logs[-1][1]["error"] == "identity_mismatch"


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_failing_viewer_query_ends_the_round_the_same_way(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")

    def boom(s, args):
        raise http.LinearError(401, "bad credential")

    store.hooks["Viewer"] = boom
    result, ctx = run(monkeypatch, store)
    assert result["error"] == "identity_mismatch"
    assert store.calls == []
    assert ctx.logs[-1][1]["error"] == "identity_mismatch"


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_right_viewer_runs_a_normal_round_and_asks_once_per_round(monkeypatch) -> None:
    store = Store()
    store.add_issue("BER-1")
    result, _ = run(monkeypatch, store)
    assert "error" not in result and ops(store) == ["UpdateLabels", "CreatePromptComment"]
    assert store.reads.count("Viewer") == 1
    assert store.reads.index("Viewer") > store.reads.index("Labels")
    store.advance(600)
    run(monkeypatch, store)
    assert store.reads.count("Viewer") == 2  # asked again, never cached across rounds


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_viewer_guard_runs_in_a_dry_run_too(monkeypatch) -> None:
    store = Store()
    store.viewer = OTHER_HUMAN_ID
    store.add_issue("BER-1")
    result, _ = run(monkeypatch, store, DRY_RUN=True)
    assert result["error"] == "identity_mismatch" and store.calls == []
    store.viewer = PROGRAM_ID
    result, _ = run(monkeypatch, store, DRY_RUN=True)
    assert "error" not in result and store.calls == [] and "Viewer" in store.reads


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_viewer_guard_handles_the_real_client_answer() -> None:
    import asyncio

    from _mi_issue_forge_fakes import FakeTransport, make_cfg

    transport = FakeTransport()
    transport.script("POST", http_url(), (200, {"data": {"viewer": {"id": PROGRAM_ID}}}))
    client = http.LinearClient(transport, make_cfg())
    assert asyncio.run(client.viewer_id()) == PROGRAM_ID
    assert transport.requests[0]["json"]["operationName"] == "Viewer"
    transport.script("POST", http_url(), (200, {"data": {"viewer": None}}))
    with pytest.raises(http.LinearError):
        asyncio.run(client.viewer_id())


def http_url() -> str:
    return "https://api.linear.app/graphql"


# --- halt after a prompt written under the wrong identity (F1) -----------------------------------------------------


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_author_mismatch_stops_every_further_write_in_the_round(monkeypatch) -> None:
    store = Store()
    first = store.add_issue("BER-1", age_seconds=5000)
    second = store.add_issue("BER-2", age_seconds=4000)
    store.comment_author = OTHER_HUMAN_ID  # the first prompt comes out as someone else
    result, ctx = run(monkeypatch, store, MAX_RUNNING=10)
    assert ops(store) == ["UpdateLabels", "CreatePromptComment"]  # only BER-1; BER-2 is never touched
    assert result["errors"] == [{"issue": "BER-1", "error": "prompt_author_mismatch"}]
    assert first.label_ids == {EL} and second.label_ids == set() and second.comments == []
    assert any(event == "mi_issue_forge_round_halted" for event, _ in ctx.logs)
    notes = [fields.get("note") for event, fields in ctx.logs if event == "mi_issue_forge_issue" and fields.get("issue") == "BER-1"]
    assert notes == ["prompt_author_mismatch"]  # logged once: step 6 is not reached


@pytest.mark.no_rule("identity guard (viewer and author) of the round")
def test_author_mismatch_halts_the_in_progress_issues_after_it(monkeypatch) -> None:
    store = Store()
    a, _ = start(store, "BER-1", j_type("Feature"), age=9000)  # row 3, chained to a review prompt
    b, _ = start(store, "BER-2", "no keyword", age=8000)  # would be row 11
    store.comment_author = OTHER_HUMAN_ID
    result, _ = run(monkeypatch, store)
    assert ops(store) == ["UpdateLabels", "CreatePromptComment"]
    assert b.label_ids == {EL}  # untouched, no needs-human label and no comment
    assert [(i["issue"], i["row"], i["applied"]) for i in result["issues"]] == [
        ("BER-1", "3", True),
        ("BER-1", "5", True),
        ("BER-2", "11", False),  # decided, but not written: the round is halted
    ]


# --- late session (F2) -------------------------------------------------------------------------------------


@pytest.mark.rule("S1-10")
def test_session_that_appears_before_the_repost_skips_it(monkeypatch) -> None:
    store = Store()
    issue, prompt = start_without_session(store, "BER-1")
    store.advance(15 * 60)

    def hook(s, args):  # Linearbot opens the session between our snapshot and the repost
        if not getattr(hook, "done", False) and len([r for r in s.reads if r == "IssueComments"]) == 2:
            hook.done = True
            prompt.session = fakes.Session("session-late", "active")

    store.hooks["IssueComments"] = hook
    result, ctx = run(monkeypatch, store)
    assert hook.done
    assert "CreatePromptComment" not in ops(store) and len(issue.comments) == 1
    assert [(i["row"], i["applied"]) for i in result["issues"]] == [("10", False)]
    assert any(event == "mi_issue_forge_late_session_skip" for event, _ in ctx.logs)


@pytest.mark.rule("S1-10", "S1-11")
def test_session_that_appears_before_the_third_error_comment_skips_it(monkeypatch) -> None:
    store = Store()
    issue, _first = start_without_session(store, "BER-1")
    store.auto_session_status = None
    for _round in range(2):
        store.advance(15 * 60)
        run(monkeypatch, store)
    last = issue.comments[-1]  # the second repost, still without a session
    assert len(issue.comments) == 3 and last.session is None
    store.advance(15 * 60)
    calls_before = len(store.calls)
    base = len([r for r in store.reads if r == "IssueComments"])

    def hook(s, args):  # Linearbot opens the session between our snapshot and the decision write
        if not getattr(hook, "done", False) and len([r for r in s.reads if r == "IssueComments"]) == base + 2:
            hook.done = True
            last.session = fakes.Session("session-late", "active")

    store.hooks["IssueComments"] = hook
    result, ctx = run(monkeypatch, store)
    assert hook.done
    assert len(store.calls) == calls_before and issue.label_ids == {EL}
    assert [(i["row"], i["reason"], i["applied"]) for i in result["issues"]] == [("11", "R11_THIRD_ERROR", False)]
    assert any(event == "mi_issue_forge_late_session_skip" for event, _ in ctx.logs)
    # The next round sees the real session and waits.
    again, _ = run(monkeypatch, store)
    assert [i["row"] for i in again["issues"]] == ["wait"]


@pytest.mark.rule("S1-10")
def test_late_session_skip_is_only_for_the_repost_and_the_third_error(monkeypatch) -> None:
    # Row 5: the stand-in prompt is older than the label, so a session on it is irrelevant and the
    # new step's prompt is still posted.
    store = Store()
    issue = store.add_issue("BER-1", age_seconds=3600)
    old = store.add_prompt(issue, "elaborate", status=None)
    store.advance(10)
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    store.advance(15 * 60)

    def hook(s, args):
        if not getattr(hook, "done", False) and len([r for r in s.reads if r == "IssueComments"]) == 2:
            hook.done = True
            old.session = fakes.Session("session-late", "active")

    store.hooks["IssueComments"] = hook
    result, ctx = run(monkeypatch, store)
    assert hook.done
    assert [(i["row"], i["reason"], i["applied"]) for i in result["issues"]] == [("5", "R5_NO_PROMPT_SINCE_LABEL", True)]
    assert "CreatePromptComment" in ops(store)
    assert not any(event == "mi_issue_forge_late_session_skip" for event, _ in ctx.logs)


@pytest.mark.rule("S1-10")
def test_row10_without_a_late_session_still_reposts(monkeypatch) -> None:
    store = Store()
    issue, _prompt = start_without_session(store, "BER-1")
    store.advance(15 * 60)
    run(monkeypatch, store)
    assert ops(store) == ["CreatePromptComment"] and len(issue.comments) == 2


# --- the round's clock reaches running_count and row 1 (F3) ------------------------------------------------------


@pytest.mark.rule("S1-1")
def test_unlabelled_issue_with_an_expired_prompt_starts_again_and_is_not_counted(monkeypatch) -> None:
    store = Store(coalesce=True)
    stuck = store.add_issue("BER-1", age_seconds=9000)  # Triage, no label, prompt without a session
    store.add_prompt(stuck, "elaborate", status=None)
    store.advance(15 * 60)  # 900 s without a session: the prompt is an error stand-in now
    result, _ = run(monkeypatch, store)
    # Row 1 starts again (it would be R1_UNFINISHED_PROMPT without the round's clock) ...
    assert [(i["row"], i["applied"]) for i in result["issues"]] == [("1", True)]
    assert ops(store) == ["UpdateLabels", "CreatePromptComment"]
    # ... and the issue counts once (the new label), not twice (label and old prompt).
    assert result["running"] == 1


@pytest.mark.rule("S1-1")
def test_expired_prompt_on_a_gate_issue_does_not_count_toward_the_limit(monkeypatch) -> None:
    store = Store()
    for ident, label in (("BER-1", NH), ("BER-2", AW)):
        issue = store.add_issue(ident, age_seconds=9000)
        store.human_change(issue, add=[label], actor=PROGRAM_ID)
        store.add_prompt(issue, "elaborate", status=None)
    store.add_issue("BER-3", age_seconds=100)
    store.advance(15 * 60)
    result, _ = run(monkeypatch, store)
    # Without the clock both gate issues hold a slot (2 of MAX_RUNNING=2) and BER-3 never starts.
    started = [a["id"] for op, a in store.calls if op == "UpdateLabels"]
    assert started == ["issue-BER-3"]
    assert result["running"] == 1


# --- the team's conflicting type labels go at row 3 (audit F4) ------------------------------------------------------


def start_with_team_labels(store: Store, reply: str, team_labels):
    issue, prompt = start(store, "BER-1", reply)
    store.human_change(issue, add=list(team_labels), actor=OTHER_HUMAN_ID)
    store.advance(1)
    return issue, prompt


@pytest.mark.rule("S1-3")
def test_row3_removes_the_conflicting_team_label_in_the_same_update(monkeypatch) -> None:
    store = Store(coalesce=True)
    issue, _ = start_with_team_labels(
        store, j_type("Feature"), [TEAM_BUG_LABEL_ID, TEAM_FEATURE_LABEL_ID]
    )
    run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    updates = [a for op, a in store.calls if op == "UpdateLabels"]
    assert len(updates) == 1  # one label write: pixi labels and the team label together
    assert TEAM_BUG_LABEL_ID in updates[0]["remove"] and TEAM_FEATURE_LABEL_ID not in updates[0]["remove"]
    assert TEAM_FEATURE_LABEL_ID not in updates[0]["add"]  # the program never adds a team label
    assert issue.label_ids == {PR, FEATURE, TEAM_FEATURE_LABEL_ID}


@pytest.mark.rule("S1-3")
def test_row3_research_clears_every_team_type_label(monkeypatch) -> None:
    store = Store(coalesce=True)
    issue, _ = start_with_team_labels(
        store, j_type("Research"), [TEAM_BUG_LABEL_ID, WORKSPACE_BUG_LABEL_ID, TEAM_IMPROVEMENT_LABEL_ID]
    )
    run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    assert issue.label_ids == {PR, LABELS.types["Research"]}


@pytest.mark.rule("S1-3")
def test_row3_without_a_team_label_removes_nothing_extra(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    (update,) = [a for op, a in store.calls if op == "UpdateLabels"]
    assert update["remove"] == [EL]


@pytest.mark.rule("S1-3", "S1-13")
def test_the_team_label_removal_is_not_a_takeover_and_a_later_re_add_is_left_alone(monkeypatch) -> None:
    store = Store(coalesce=True)
    issue, _ = start_with_team_labels(store, j_type("Feature"), [TEAM_BUG_LABEL_ID])
    result, _ = run(monkeypatch, store)  # row 3, chained to the row 5 review prompt
    assert [i["row"] for i in result["issues"]] == ["3", "5"]
    assert issue.label_ids == {PR, FEATURE}
    calls_before = len(store.calls)
    # A person adds the label back: the program does not remove it again, and it is no takeover.
    store.advance(60)
    store.human_change(issue, add=[TEAM_BUG_LABEL_ID], actor=OTHER_HUMAN_ID)
    store.advance(60)
    again, _ = run(monkeypatch, store)
    assert [i["row"] for i in again["issues"]] == ["wait"]
    assert len(store.calls) == calls_before and TEAM_BUG_LABEL_ID in issue.label_ids
    # The review finishes; the next round reads it (row 6) and still leaves the label alone.
    comment = [c for c in issue.comments if c.session is not None][-1]
    store.finish_session(comment.id, "complete", "response", j_verdict("Ready"))
    store.advance(60)
    last, _ = run(monkeypatch, store)
    assert [i["row"] for i in last["issues"]] == ["6"]
    assert TEAM_BUG_LABEL_ID in issue.label_ids


# --- the description heading check (BER-973) -------------------------------------------------------------

NO_PROOF = fakes.ALL_SECTIONS["en"].replace("## Proof\n", "")
FIX_LINE = 'Fix this first: the saved description does not follow the {} template (missing "## Proof").'


def prompt_bodies(store: Store) -> list[str]:
    return [a["body"] for op, a in store.calls if op == "CreatePromptComment"]


@pytest.mark.rule("S1-3")
def test_elaboration_with_a_failing_description_posts_the_fix_round(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Feature"))
    issue.description = NO_PROOF
    result, _ = run(monkeypatch, store)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]
    assert [i["row"] for i in result["issues"]] == ["3"]  # no chained re-snapshot
    assert issue.label_ids == {PR, FEATURE}
    (body,) = prompt_bodies(store)
    assert body.encode("utf-8") == golden("review", "en", "Feature")[:-1] + b"\n\n" + FIX_LINE.format("Feature").encode() + b"\n"
    assert prompts.prompt_kind(body, fakes.heads()) == "review"
    # The next round waits for Pixi's session.
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["wait"]


@pytest.mark.rule("S1-3")
def test_elaboration_with_a_failing_description_and_chaining_off(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    issue.description = NO_PROOF
    run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=False)
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]  # labels first, then the prompt
    assert issue.label_ids == {PR, BUG}


@pytest.mark.rule("S1-3")
def test_elaboration_with_a_passing_description_posts_the_plain_prompt(monkeypatch) -> None:
    store = Store()
    start(store, "BER-1", j_type("Feature"))  # the default description has every heading
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["3", "5"]
    assert prompt_bodies(store)[0].encode() == golden("review", "en", "Feature")


@pytest.mark.rule("S1-3", "S1-11")
def test_unreadable_templates_stop_the_issue_at_the_check(monkeypatch, tmp_path) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Feature"))
    install(monkeypatch, store)
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", tmp_path / "missing")
    ctx = FakeContext()
    result = run_schedule(ctx)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]
    assert issue.label_ids == {NH, FEATURE}  # stopped, with the type label
    assert issue.comments[-1].body == (
        "mi-issue-forge: I could not read the template files to check the description, "
        "so I stopped. A person decides next."
    )
    assert [i["row"] for i in result["issues"]] == ["11"]
    assert any(f.get("error") == "templates_unreadable" for event, f in ctx.logs if event == "mi_issue_forge_error")


@pytest.mark.rule("S1-3")
def test_unreadable_templates_do_not_stop_a_round_with_nothing_to_check(monkeypatch, tmp_path) -> None:
    store = Store()
    store.add_issue("BER-1")
    install(monkeypatch, store)
    # the template files are unreadable; the reply format files, which every prompt needs, are there
    for lang in ("en", "hu"):
        (tmp_path / lang).mkdir()
        for step in ("elaborate", "review"):
            name = f"{lang}/reply-{step}.md"
            (tmp_path / name).write_bytes((FIXTURES / "templates" / name).read_bytes())
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", tmp_path)
    result = run_schedule(FakeContext())
    assert store.mutations() == ["UpdateLabels", "CreatePromptComment"]
    assert [i["row"] for i in result["issues"]] == ["1"]


@pytest.mark.rule("S1-6", "S1-7")
def test_review_ready_with_a_failing_description_is_a_fix_round(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "review", "Bug", "complete", "response", j_verdict("Ready"))
    issue.description = NO_PROOF
    result, _ = run(monkeypatch, store)
    assert store.mutations() == ["CreatePromptComment"]  # no awaiting-approval label
    assert issue.label_ids == {PR, BUG}
    assert prompt_bodies(store)[0].endswith("\n\n" + FIX_LINE.format("Bug") + "\n")
    assert [i["row"] for i in result["issues"]] == ["7"]


@pytest.mark.rule("S1-7", "S1-8")
def test_the_fix_loop_runs_three_rounds_then_goes_to_a_person(monkeypatch) -> None:
    store = Store(coalesce=True)
    issue, _ = start(store, "BER-1", j_type("Feature"))
    issue.description = NO_PROOF

    def finish_latest(body: str) -> None:
        latest = [c for c in issue.comments if c.session is not None][-1]
        store.finish_session(latest.id, "complete", "response", body)

    run(monkeypatch, store)  # fix round 1, with the type swap
    for _ in range(2):  # fix rounds 2 and 3 after "Fixed"
        finish_latest(FIXED)
        store.advance(600)
        run(monkeypatch, store)
    assert len(prompt_bodies(store)) == 3
    assert all(b.endswith("\n\n" + FIX_LINE.format("Feature") + "\n") for b in prompt_bodies(store))
    finish_latest(FIXED)  # the 4th failure
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert len(prompt_bodies(store)) == 3
    assert issue.label_ids == {NH, FEATURE}
    assert issue.comments[-1].body == (
        'mi-issue-forge: the saved description does not follow the Feature template (missing "## Proof"), '
        "so I stopped. A person decides next."
    )
    assert [i["row"] for i in result["issues"]] == ["8"]


@pytest.mark.rule("S1-7", "S1-8")
def test_the_fix_loop_ends_when_pixi_repairs_the_description(monkeypatch) -> None:
    store = Store(coalesce=True)
    issue, _ = start(store, "BER-1", j_type("Bug"))
    issue.description = NO_PROOF
    run(monkeypatch, store)
    latest = [c for c in issue.comments if c.session is not None][-1]
    issue.description = fakes.ALL_SECTIONS["en"]  # Pixi fixed it
    store.finish_session(latest.id, "complete", "response", j_verdict("Ready"))
    store.advance(600)
    result, _ = run(monkeypatch, store)
    assert [i["row"] for i in result["issues"]] == ["6"]
    assert issue.label_ids == {AW, BUG}


@pytest.mark.rule("S1-7", "S1-8")
def test_the_five_round_cap_wins_over_the_fix_cap(monkeypatch) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL], actor=PROGRAM_ID)
    for _ in range(4):
        store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)
    store.add_prompt(issue, "review", "Bug", "complete", "response", FIXED)
    issue.description = NO_PROOF
    run(monkeypatch, store)
    assert store.mutations() == ["UpdateLabels", "CreateComment"]
    assert issue.label_ids == {NH, BUG}
    assert "after 5 review rounds" in issue.comments[-1].body


# --- two teams (BER-974): MAX_RUNNING and the start order are global -----------------------------------------


def two_teams() -> Store:
    return Store(team_keys=("BER", "MIM"))


def running_on(store: Store, ident: str, team: str, age: int = 9000):
    """An issue whose Pixi session is still running (nothing to write for it)."""
    issue = store.add_issue(ident, age_seconds=age, team=team)
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    store.add_prompt(issue, "elaborate", status="active")
    return issue


@pytest.mark.rule("S1-1")
def test_a_round_over_two_teams_decides_one_issue_of_each(monkeypatch) -> None:
    store = two_teams()
    store.add_issue("BER-1", age_seconds=2000)
    store.add_issue("MIM-1", age_seconds=1000, team="MIM")
    result, _ = run(monkeypatch, store, DRY_RUN=True)
    assert sorted(i["issue"] for i in result["issues"]) == ["BER-1", "MIM-1"]
    assert all(i["row"] == "1" and i["applied"] for i in result["issues"])
    assert result["errors"] == []
    for op in ("ListNew", "ListInProgress"):
        assert [a["team_id"] for o, a in store.read_args if o == op] == [TEAM.id, MIM_TEAM.id]


@pytest.mark.rule("S1-1")
def test_the_running_limit_counts_every_team_before_a_new_issue_starts(monkeypatch) -> None:
    store = two_teams()
    running_on(store, "MIM-1", "MIM")
    running_on(store, "MIM-2", "MIM")
    store.add_issue("BER-1", age_seconds=500)
    store.add_issue("BER-2", age_seconds=400)
    result, _ = run(monkeypatch, store)
    assert store.calls == []  # BER starts nothing: MIM already fills MAX_RUNNING = 2
    assert result["running"] == 2
    assert [i["issue"] for i in result["issues"] if i["row"] == "1"] == []


@pytest.mark.rule("S1-1")
def test_the_global_limit_in_a_dry_run_logs_no_start(monkeypatch) -> None:
    store = two_teams()
    running_on(store, "MIM-1", "MIM")
    running_on(store, "MIM-2", "MIM")
    store.add_issue("BER-1", age_seconds=500)
    _, ctx = run(monkeypatch, store, DRY_RUN=True)
    assert [f for event, f in ctx.logs if event == "mi_issue_forge_would_write"] == []


@pytest.mark.rule("S1-1")
def test_the_oldest_new_issue_starts_first_across_teams(monkeypatch) -> None:
    store = two_teams()
    store.add_issue("BER-1", age_seconds=100)  # newer, and BER is listed first
    store.add_issue("MIM-1", age_seconds=5000, team="MIM")
    result, _ = run(monkeypatch, store, MAX_RUNNING=1)
    assert [a["id"] for op, a in store.calls if op == "UpdateLabels"] == ["issue-MIM-1"]
    assert result["running"] == 1


@pytest.mark.rule("S1-2")
def test_row2_duplicate_on_a_second_team_uses_that_teams_duplicate_state(monkeypatch) -> None:
    store = two_teams()
    store.relation_sets_state = False
    store.add_issue("MIM-5", state="backlog", age_seconds=99999, team="MIM")
    issue, _ = start(store, "MIM-1", j_dup("MIM-5"), team="MIM")
    run(monkeypatch, store)
    assert [a["state_id"] for op, a in store.calls if op == "SetState"] == [MIM_TEAM.duplicate_id]
    assert issue.state_id == MIM_TEAM.duplicate_id != TEAM.duplicate_id
    assert issue.state_type == "duplicate"


# --- BER-980 D-52: the 5 quiet minutes in stage 1 ---------------------------------------------------------------------


@pytest.mark.no_rule("S4 D-52: stage 1 quiet time (rule markers come with the S7 slice)")
def test_a_new_triage_issue_starts_only_after_five_quiet_minutes(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", age_seconds=100)  # a person created it 100 s ago
    result, _ = run(monkeypatch, store)
    assert ops(store) == []  # nothing is written while it waits
    assert issue.label_ids == set() and result["running"] == 0
    store.advance(200)  # 300 s after the creation
    run(monkeypatch, store)
    assert issue.label_ids == {EL}


@pytest.mark.no_rule("S4 D-52 + K3: the approval part of row 14 waits, the stops do not")
def test_row14_leftover_awaiting_label_is_removed_only_after_five_quiet_minutes(monkeypatch) -> None:
    store = Store()
    issue = store.add_issue("BER-1", labels_=[AW], age_seconds=100_000)
    store.human_change(issue, to_state="unstarted")  # the person moves it to Todo
    run(monkeypatch, store)
    assert issue.label_ids == {AW} and "UpdateLabels" not in ops(store)
    store.advance(300)
    run(monkeypatch, store)
    assert issue.label_ids == set()


@pytest.mark.no_rule("the one setting GITHUB_OWNER decides every path and text that names the owner (task #124)")
def test_the_posted_stage_1_prompt_names_the_prompts_repository_of_the_configured_owner(monkeypatch) -> None:
    """BER-985 task #124: the owner of the prompts repository comes from GITHUB_OWNER, through the whole round."""
    store = Store()
    start(store, "BER-1", j_type("Feature"))
    run(monkeypatch, store, CHAIN_AFTER_LABEL_ONLY=True, GITHUB_OWNER="example-org")
    (body,) = [a["body"] for op, a in store.calls if op == "CreatePromptComment"]
    assert "~/github/example-org/mi-issue-forge-prompts" in body and "mimukodik" not in body
    assert body.replace("example-org", "mimukodik").encode() == golden("review", "en", "Feature")


# --- BER-980 D-96 (temporary): the stage-1 prompts of a repository on GUIDES_REPOS, end to end ---------------------------------

LISTED = ["mimukodik/agent-native"]


def guide_golden(kind: str, lang: str, type_: str | None, suffix: str) -> bytes:
    name = f"{kind}.{lang}" + (f".{type_}" if type_ else "") + f".{suffix}.md"
    return (FIXTURES / "golden" / name).read_bytes()


def posted_prompt(store: Store) -> str:
    (body,) = [a["body"] for op, a in store.calls if op == "CreatePromptComment"]
    return body


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_first_elaboration_gets_the_conditional_sentence_while_the_list_is_not_empty(monkeypatch, lang) -> None:
    store = Store()
    scenario_row1(store)
    run(monkeypatch, store, LANGUAGE=lang, GUIDES_REPOS=LISTED)
    assert posted_prompt(store).encode("utf-8") == guide_golden("elaborate", lang, None, "guides-if")


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    ("repo_line", "suffix"),
    [
        ("- Repository: mimukodik/agent-native", "guides"),  # listed: the direct sentence
        ("- Repository: mimukodik/mi-bolt", None),  # not listed: the prompt of today
        ("- Repository: <owner/repo>", "guides-if"),  # unreadable: the conditional sentence
    ],
    ids=["listed", "not_listed", "unreadable"],
)
def test_the_description_review_reads_the_repository_line(monkeypatch, lang, repo_line, suffix) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL])
    issue.description = f"{fakes.ALL_SECTIONS[lang]}\n{repo_line}\n"
    run(monkeypatch, store, LANGUAGE=lang, GUIDES_REPOS=LISTED)
    expected = golden("review", lang, "Bug") if suffix is None else guide_golden("review", lang, "Bug", suffix)
    assert posted_prompt(store).encode("utf-8") == expected


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_an_empty_list_posts_the_prompts_of_today_for_a_listed_looking_description(monkeypatch, lang) -> None:
    store = Store()
    issue, _ = start(store, "BER-1", j_type("Bug"))
    store.human_change(issue, add=[PR, BUG], remove=[EL])
    issue.description = f"{fakes.ALL_SECTIONS[lang]}\n- Repository: mimukodik/agent-native\n"
    run(monkeypatch, store, LANGUAGE=lang, GUIDES_REPOS=[])
    assert posted_prompt(store).encode("utf-8") == golden("review", lang, "Bug")


# --- the reply format file of the two stage-1 steps -------------------------------------------------------------------------


def _templates_with(tmp_path, **files):
    """A copy of the templates fixture where the named reply format files (``elaborate``, ``review``) are replaced by the
    given text, or removed when it is None."""
    import shutil

    root = tmp_path / "prompts-repo"
    shutil.copytree(FIXTURES / "templates", root)
    for step, text in files.items():
        target = root / "en" / f"reply-{step}.md"
        if text is None:
            target.unlink()
        else:
            target.write_text(text, encoding="utf-8")
    return root


def _run_with(monkeypatch, store, root, **overrides):
    """One round with the prompts repository's checkout at ``root`` (``install`` first: it resets the setting)."""
    install(monkeypatch, store, **overrides)
    monkeypatch.setattr(config_module, "TEMPLATES_DIR", root)
    ctx = FakeContext()
    return run_schedule(ctx), ctx


def _comments(issue):
    """The program's stop comments on the issue (its prompts are not among them)."""
    return [c for c in issue.comments if c.user_id == PROGRAM_ID and prompts.stop_comment_code(c.body)]


@pytest.mark.rule("D-101")
def test_the_round_start_logs_the_reply_format_hashes(monkeypatch) -> None:
    import hashlib

    store = Store()
    store.add_issue("BER-1")
    _result, ctx = run(monkeypatch, store)
    (start_log,) = [f for event, f in ctx.logs if event == "mi_issue_forge_round_start"]
    for step in ("elaborate", "review"):
        raw = (FIXTURES / "templates" / "en" / f"reply-{step}.md").read_bytes()
        assert start_log["reply_formats"][step] == {"path": f"en/reply-{step}.md", "sha256": hashlib.sha256(raw).hexdigest()}


@pytest.mark.rule("D-101", "S1-1", "S1-11")
def test_the_elaboration_is_not_posted_while_its_reply_format_file_is_missing(monkeypatch, tmp_path) -> None:
    """Row 1 with a missing elaborate format file: no prompt, pixi-needs-human instead of pixi-elaborating, one comment
    that says what is wrong with the file; the error is logged and the review's file is still logged as read."""
    store = Store()
    issue = store.add_issue("BER-1", age_seconds=5000)
    second = store.add_issue("BER-2", age_seconds=4000)
    # a start that became a stop holds no running slot: with room for one, the second issue is stopped in the same round
    result, ctx = _run_with(monkeypatch, store, _templates_with(tmp_path, elaborate=None), MAX_RUNNING=1)
    assert store.mutations() == ["UpdateLabels", "CreateComment"] * 2
    assert issue.label_ids == {NH} and second.label_ids == {NH}
    (comment,) = _comments(issue)
    assert prompts.stop_comment_code(comment.body) == "R_REPLY_FORMAT_UNREADABLE"
    assert "en/reply-elaborate.md" in comment.body and "elaborate step" in comment.body
    assert "cannot be read (FileNotFoundError)" in comment.body
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("11", "R_REPLY_FORMAT_UNREADABLE")] * 2
    (error,) = [f for e, f in ctx.logs if e == "mi_issue_forge_error" and f.get("error") == "reply_format_unreadable"]
    assert error["kind"] == "elaborate" and error["detail"].startswith("en/reply-elaborate.md: cannot be read")
    (start_log,) = [f for event, f in ctx.logs if event == "mi_issue_forge_round_start"]
    assert sorted(start_log["reply_formats"]) == ["review"]


@pytest.mark.rule("D-101", "S1-3", "S1-11")
def test_the_review_is_not_posted_while_its_reply_format_file_has_another_key(monkeypatch, tmp_path) -> None:
    """Row 3 would post the description review. Its file names a key the program does not read, so the review is not posted:
    the type label the reply set stays, the elaboration label goes, pixi-needs-human comes, and the comment names the key."""
    text = (FIXTURES / "templates" / "en" / "reply-review.md").read_text(encoding="utf-8").replace('"Unresolved"', '"Open items"')
    store = Store()
    issue, _prompt = start(store, "BER-1", j_type("Bug"))
    result, _ctx = _run_with(monkeypatch, store, _templates_with(tmp_path, review=text))
    assert issue.label_ids == {BUG, NH}
    assert prompt_bodies(store) == []
    (comment,) = _comments(issue)
    assert prompts.stop_comment_code(comment.body) == "R_REPLY_FORMAT_UNREADABLE"
    assert "a key the program does not read: Open items" in comment.body
    assert "en/reply-review.md" in comment.body and "review step" in comment.body
    # the reply is read (row 3: the labels), then the review that would follow (row 5) is the stop
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("3", "R3_TYPE"), ("11", "R_REPLY_FORMAT_UNREADABLE")]


@pytest.mark.rule("D-101", "S1-7", "S1-11")
def test_a_second_review_round_is_not_posted_either_while_the_file_is_unusable(monkeypatch, tmp_path) -> None:
    """Row 7 (Fixed) posts the review again under the label the issue already holds: that label comes off with the stop."""
    store = Store()
    scenario_row7(store)
    issue = store.issues["issue-BER-1"]
    before = len(issue.comments)
    result, _ctx = _run_with(monkeypatch, store, _templates_with(tmp_path, review="no format here\n"))
    assert issue.label_ids == {BUG, NH}
    assert prompt_bodies(store) == []
    assert len(issue.comments) == before + 1  # the program comment only
    assert [(i["row"], i["reason"]) for i in result["issues"]] == [("11", "R_REPLY_FORMAT_UNREADABLE")]
