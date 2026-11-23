"""Unit tests for the mi-issue-forge schemas, messages, prompts and clients."""

from __future__ import annotations

import dataclasses
import re
import sys
import types
from pathlib import Path

import httpx
import pytest
from _mi_issue_forge_fakes import (
    STATUS_FIELDS,
    change_answer,
    code_finding,
    default_plan,
    finder,
    repo_entry,
    review_answer,
    review_entry,
    security_finding,
)
from pydantic import ValidationError

from workflows.mi_issue_forge import events
from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge import prompts as P
from workflows.mi_issue_forge import schemas as S
from workflows.mi_issue_forge.ci import evaluate_ci
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.engine import (
    ForgeEngine,
    human_requests_followed,
    responses_check,
)
from workflows.mi_issue_forge.github import GitHubClient, GitHubError
from workflows.mi_issue_forge.linear_tracker import (
    LinearHttpClient,
    LinearTracker,
    LinearTrackerError,
)
from workflows.mi_issue_forge.tracker import MissingLabelError, TrackerIssue

ISSUE = TrackerIssue(
    id="i1",
    key="ENG-1",
    title="t",
    description="",
    url="",
    team_id="team-1",
    team_key="ENG",
    status_kind="triage",
    status_name="Triage",
)


def test_replanner_response_ids_in_prompt():
    prompt = P.re_planner_prompt(ISSUE, [], {}, ids=["O1", "O2", "H1"])
    assert "Answer exactly these ids in `responses`, each once: O1, O2, H1." in prompt
    assert '"request": "one of: O1, O2, H1"' in prompt
    empty = P.re_planner_prompt(ISSUE, [], {}, ids=[])
    assert "\n\nLeave `responses` empty: there is nothing to answer in this round." in empty
    assert '"responses": []' in empty


@pytest.mark.parametrize(
    ("got", "expected"),
    [
        ([], "no response for K1"),
        (["K1", "K2"], "unknown ids K2"),
        (["K1", "K1"], "more than one response for K1"),
        (["K2", "K2"], "unknown ids K2"),
    ],
)
def test_response_id_errors_list_valid_ids(got, expected):
    check = responses_check("finding", ["K1"], key="earlier_skipped")
    errors = check({"status": "done", "earlier_skipped": [{"finding": i} for i in got]})
    assert f"earlier_skipped: {expected}" in errors
    assert errors.count("earlier_skipped: the valid ids are K1") == 1


def test_response_id_errors_list_no_valid_ids():
    assert responses_check("request", [], when_done=False)(
        {"responses": [{"request": "H1"}]}
    ) == [
        "responses: unknown ids H1",
        "responses: the valid ids are none; leave `responses` empty",
    ]


def test_unknown_human_id_is_not_a_request_of_people():
    check = human_requests_followed(["O1"])
    assert check(
        {
            "status": "plan",
            "responses": [
                {"request": "O1", "outcome": "changed"},
                {"request": "H2", "outcome": "no_change_needed"},
            ],
        }
    ) == []


def test_replanner_schema_error_with_no_ids():
    data, errors = ForgeEngine._validate(
        '{"responses": []}', S.RePlan, None, replan_ids=[]
    )
    assert data is None
    assert errors.count("responses: the valid ids are none; leave `responses` empty") == 1


def errors(model, data) -> str:
    with pytest.raises(ValidationError) as exc:
        model.model_validate(data)
    return "\n".join(S.format_errors(exc.value))


# --------------------------------------------------------------------- schemas


def test_plan_schema_rules():
    assert S.Plan.model_validate(default_plan(["acme/api"]))
    empty = {**default_plan(["acme/api"]), "acceptance_criteria": [], "context": ""}
    assert "status plan needs non-empty context, acceptance_criteria" in errors(
        S.Plan, empty
    )
    twice = default_plan(["acme/api", "acme/api"])
    assert "each repository may appear only once" in errors(S.Plan, twice)
    question = {**default_plan([]), "status": "question", "questions": []}
    assert "status question needs at least one question" in errors(S.Plan, question)
    assert "Extra inputs are not permitted" in errors(
        S.Plan, {**default_plan([]), "x": 1}
    )
    bad_repo = default_plan(["not a repo"])
    assert "repositories.0.repo" in errors(S.Plan, bad_repo)


def test_plan_check_verdict_must_match_the_objections():
    # The verdict is derived from the severities; a mismatch is not an error.
    major = {
        "verdict": "pass",
        "summary": "s",
        "objections": [{"severity": "major", "text": "t", "evidence": "e"}],
    }
    assert S.PlanCheck.model_validate(major).verdict == "fail"
    minor = {
        "verdict": "fail",
        "summary": "s",
        "objections": [{"severity": "minor", "text": "t", "evidence": "e"}],
    }
    assert S.PlanCheck.model_validate(minor).verdict == "pass"


def test_change_schemas():
    pushed_without_sha = change_answer([repo_entry("acme/api", "b", "")])
    pushed_without_sha["repositories"][0]["status"] = "pushed"
    assert "a pushed repository needs head_sha and commits" in errors(
        S.Implementation, pushed_without_sha
    )
    question = {**change_answer([repo_entry("acme/api", "b", "")]), "status": "blocked"}
    assert "status blocked needs at least one question" in errors(
        S.Implementation, question
    )
    twice = change_answer(
        [repo_entry("acme/api", "b", ""), repo_entry("acme/api", "b", "")]
    )
    assert "each repository may appear only once" in errors(S.Implementation, twice)
    assert "repositories.0.diagnosis" in errors(
        S.CiFix, change_answer([repo_entry("acme/api", "b", "")])
    )


def test_plan_ui_rules():
    plan = default_plan(["acme/api"])
    S.Plan.model_validate(plan)
    for bad, error in (
        ({"touches_ui": False, "kind": "static"}, "a plan that does not touch the UI"),
        (
            {"touches_ui": False, "before_recording": True},
            "a plan that does not touch the UI",
        ),
        ({"touches_ui": True, "kind": "none"}, "a plan that touches the UI needs kind"),
    ):
        assert error in errors(S.Plan, {**plan, "ui": {**plan["ui"], **bad}})
    assert "status plan needs ui" in errors(S.Plan, {**plan, "ui": None})
    S.Plan.model_validate(
        {
            **plan,
            "status": "question",
            "questions": ["which form?"],
            "repositories": [],
            "ui": None,
        }
    )


def test_ui_verification_rules():
    entry = repo_entry("acme/api", "b", "sha1")
    base = change_answer([entry])
    S.Implementation.model_validate(base)
    good = {
        "browser_test": "done",
        "summary": "s",
        "recordings": [
            {
                "moment": "after",
                "kind": "video",
                "url": "https://uploads.linear.app/x/a.webm",
                "shows": "s",
            }
        ],
        "missing": [{"what": "before", "reason": "r"}],
    }
    S.Implementation.model_validate({**base, "ui_verification": good})
    assert "url" in errors(
        S.Implementation,
        {
            **base,
            "ui_verification": {
                **good,
                "recordings": [{**good["recordings"][0], "url": "x"}],
            },
        },
    )
    assert "what" in errors(
        S.Implementation,
        {
            **base,
            "ui_verification": {**good, "missing": [{"what": "x", "reason": "r"}]},
        },
    )


def test_ui_check_waits_for_the_finished_answer():
    from workflows.mi_issue_forge.engine import ui_check

    check = ui_check(
        {"touches_ui": True, "kind": "static", "before_recording": True}, ""
    )
    assert check({"status": "question"}) == []
    assert check({"status": "done", "ui_verification": None}) != []


def test_existing_video_links():
    from workflows.mi_issue_forge.engine import existing_video

    def issue(description: str = "", attachments=()) -> TrackerIssue:
        return dataclasses.replace(
            ISSUE, description=description, attachments=attachments
        )

    assert existing_video(issue()) == ""
    assert existing_video(issue("see [the bug](https://x.example/a/b.MOV)")) == (
        "https://x.example/a/b.MOV"
    )
    assert existing_video(issue("clip: https://x.example/c.webm, then")) == (
        "https://x.example/c.webm"
    )
    assert existing_video(issue("image https://x.example/c.png only")) == ""
    assert existing_video(
        issue("", ({"title": "", "url": "https://x.example/v.m4v"},))
    ) == ("https://x.example/v.m4v")
    assert (
        existing_video(
            issue(
                "https://x.example/d.mp4",
                ({"title": "rec.mkv", "url": "https://u.example/1"},),
            )
        )
        == "https://u.example/1"
    )
    assert (
        existing_video(
            issue("", ({"title": "Figma", "url": "https://figma.example/x"},))
        )
        == ""
    )


def test_review_schema_rules():
    skipped = review_answer(
        [
            review_entry(
                "acme/api", "b", code=[code_finding(outcome="skipped", skip_reason=" ")]
            )
        ]
    )
    assert "a skipped finding needs skip_reason" in errors(S.Review, skipped)
    blocked = {**review_answer([review_entry("acme/api", "b")]), "status": "blocked"}
    assert "status blocked needs at least one blocker" in errors(S.Review, blocked)
    twice = review_answer(
        [review_entry("acme/api", "b"), review_entry("acme/api", "b")]
    )
    assert "each repository may appear only once" in errors(S.Review, twice)
    weak = review_answer(
        [review_entry("acme/api", "b", security=[security_finding(confidence=11)])]
    )
    assert "confidence" in errors(S.Review, weak)
    assert "level" in errors(
        S.Review,
        {
            **review_answer([review_entry("acme/api", "b")]),
            "repositories": [
                {
                    **review_entry("acme/api", "b"),
                    "code_review": {"level": "low", "finders": [], "findings": []},
                }
            ],
        },
    )


def test_review_schema_needs_every_finder_with_a_result():
    def code_review(finders: list[dict] | None) -> dict:
        entry = review_entry("acme/api", "b")
        if finders is None:
            del entry["code_review"]["finders"]
        else:
            entry["code_review"]["finders"] = finders
        return review_answer([entry])

    S.Review.model_validate(code_review([finder("correctness")]))
    assert "code_review.finders" in errors(S.Review, code_review(None))
    assert "list every finder subagent you started" in errors(S.Review, code_review([]))
    twice = code_review([finder("correctness"), finder("correctness")])
    assert "each finder may appear only once" in errors(S.Review, twice)
    silent = code_review([finder("correctness"), finder("security", "not_reported")])
    assert (
        "finder security did not report: the code review is not finished; collect "
        "its result (wait for it, or run it again) and answer again with the result "
        "of every finder"
    ) in errors(S.Review, silent)
    assert "result" in errors(
        S.Review, code_review([finder("x") | {"result": "maybe"}])
    )


def test_provider_failures_follow_the_run_failure_card():
    from workflows.mi_issue_forge.provider_errors import provider_failure

    def kind(error: str = "", **extra) -> str | None:
        detail = {"status": "session.execution_failed", "error": error, **extra}
        failure = provider_failure(detail, 0.0)
        return failure.kind if failure else None

    assert kind(error_code="serverOverloaded") == "capacity"
    assert kind(error_code="usageLimitExceeded") == "usage_limit"
    assert kind(error_code="internalServerError") == "server_error"
    assert kind(error_code="httpConnectionFailed") == "stream_dropped"
    assert kind(
        'API Error: 529 {"type":"error","error":{"type":"overloaded_error"}}'
    ) == ("capacity")
    assert kind(
        'API Error: 429 {"type":"error","error":{"type":"rate_limit_error"}}'
    ) == ("usage_limit")
    assert kind('API Error: 500 {"type":"error","error":{"type":"api_error"}}') == (
        "server_error"
    )
    assert kind('{"error":{"type":"timeout_error","message":"x"}}') == "timeout"
    assert kind("The model is at capacity") == "capacity"
    assert kind("API Error: 503 Service Unavailable") == "capacity"
    assert kind("usage limit reached") == "usage_limit"
    assert kind('{"type":"error","error":{"message":"slow down"},"status":429}') == (
        "usage_limit"
    )
    assert kind("Reconnecting... 5/5: stream disconnected") == "stream_dropped"
    assert kind("API Error: Request timed out.") == "timeout"
    assert kind('{"error":{"message":"upstream failure"},"status":502} : {x}') == (
        "server_error"
    )
    assert kind("API Error: 504 gateway") == "server_error"
    assert kind('{"error":"busy","status":503}') == "capacity"
    # Not the provider's fault: the turn starts over in a new sandbox.
    assert kind("exceeds the context window of this model") is None
    assert kind('{"type":"error","error":{"message":"bad"},"status":400}') is None
    assert kind("the sandbox ran out of memory and was killed") is None
    assert kind("sandbox exited with code 137") is None
    assert kind("{not json} still not") is None
    assert kind("[1, 2]") is None
    assert kind("overloaded", reason="max_duration") is None
    assert provider_failure({"status": "session.execution_cancelled"}, 0.0) is None
    assert provider_failure({}, 0.0) is None
    assert provider_failure(None, 0.0) is None


def test_provider_failure_reset_times():
    from workflows.mi_issue_forge.provider_errors import provider_failure

    def failure_of(error: str, now: float = 1_780_000_000.0):
        detail = {"status": "session.execution_failed", "error": error}
        failure = provider_failure(detail, now)
        assert failure is not None
        return failure

    def reset(error: str, now: float = 1_780_000_000.0) -> float | None:
        failure = failure_of(error, now)
        if failure.reset_in is not None:
            assert failure.reset_at == now + failure.reset_in
            assert not failure.reset_passed
        return failure.reset_in

    assert reset("Claude AI usage limit reached|1780000600") == 600
    past = failure_of("Claude AI usage limit reached|1779999000")
    assert (past.reset_in, past.reset_at, past.reset_passed) == (None, 1779999000, True)
    none = failure_of("usage limit reached")
    assert (none.reset_in, none.reset_at, none.reset_passed) == (None, None, False)
    assert reset("Rate limit reached. Please try again in 20s.") == 20
    assert reset("rate limit: try again in 1m30s") == 90
    assert reset("rate limit: retry after 2 hours") == 7200
    assert reset("rate limit: try again in 1 minute 5 seconds") == 65
    assert reset("rate limit: try again in 250ms") == 0.25
    assert reset("rate limit: try again in 3 mins") == 180
    assert (
        reset("usage limit reached; try again in 2 days 3 hours")
        == 2 * 86400 + 3 * 3600
    )
    assert reset("usage limit reached; try again in 1d") == 86400
    assert reset("API Error: 429 Retry-After: 45") == 45
    assert reset("usage limit, resets at 2026-05-28T20:36:40Z") == 600
    assert reset("usage limit, resets 2026-05-28T22:36:40+02:00") == 600
    assert reset("usage limit, resets at 2026-05-28T00:00:00Z") is None
    assert reset("usage limit reached") is None


def test_provider_failure_messages():
    assert (
        M.provider_failure_title("cifix") == "The model provider stopped step “cifix”."
    )
    assert M.provider_failure_reason("the model is at capacity", None) == (
        "The model is at capacity. The error gave no reset time, and Pixi waited "
        "15 minutes in vain."
    )
    assert M.provider_failure_reason("the usage limit was reached", 1_780_000_000) == (
        "The usage limit was reached. It resets at 2026-05-28 20:26 UTC."
    )
    assert M.provider_failure_reason(
        "the usage limit was reached", 1_780_000_000, passed=True
    ) == (
        "The usage limit was reached. The reset time the error gave (2026-05-28 20:26 "
        "UTC) has already passed, and Pixi waited 15 minutes in vain."
    )


def test_waiting_for_slot_message():
    assert "at most 1 issue at a time, and every slot is taken" in M.waiting_for_slot(
        1, 0
    )
    assert "at most 2 issues at a time, plus 1 extra slot for issues" in (
        M.waiting_for_slot(2, 1)
    )
    assert "plus 2 extra slots" in M.waiting_for_slot(2, 2)


def test_format_errors_names_the_root():
    with pytest.raises(ValidationError) as exc:
        S.Risk.model_validate("not an object")
    assert S.format_errors(exc.value)[0].startswith("(root): ")


# -------------------------------------------------------------------- messages


def test_waiting_names_each_gate_condition():
    assert M.still_waiting("t:plan-2", "plan") == (
        "⏳ Still waiting for your decision (I saw a label change, but the condition is not met).\n\n"
        "Waiting for `pixi-plan-approved` or `pixi-plan-changes`.\n\n"
        "`mi-issue-forge-gate:t:plan-2`"
    )
    assert M.still_waiting("t:review-2", "review") == (
        "⏳ Still waiting for your decision (I saw a label change, but the condition is not met).\n\n"
        "Waiting for `pixi-review-approved` or `pixi-review-changes`.\n\n"
        "`mi-issue-forge-gate:t:review-2`"
    )


def test_change_summary_includes_reported_checks():
    pushes = [{"repo": "a/b", "branch": "x", "moved": False}]
    checks = {
        "a/b": [
            {"command": "test\nverbose", "result": "fail"},
            {"command": "lint", "result": "pass"},
        ]
    }
    assert M.change_summary("T", pushes, {"a/b": "nothing"}, checks=checks) == (
        "🛠️ **T**\n\n**a/b** \u2014 `x`\nno new commits on GitHub\nPixi: nothing\n\n"
        "Check (fail):\n```\ntest\nverbose\n```\nCheck (pass): lint"
    )


def test_no_changes_includes_summaries_and_reported_checks():
    repos = [
        {
            "repo": "a/b",
            "summary": "nothing",
            "checks": [{"command": "test", "result": "fail"}],
        }
    ]
    assert M.no_changes_anywhere(repos) == [
        "Implementation found nothing to change in any repository. Please clarify the task or the plan in a comment.",
        "**a/b**\nPixi: nothing\nCheck (fail): test",
    ]


def test_plan_message_without_optional_parts():
    plan = {
        **default_plan([]),
        "context": "",
        "reuse": [],
        "ui": None,  # a plan saved before the UI field existed
        "repositories": [{"repo": "a/b", "reason": "", "changes": [], "files": []}],
    }
    text = M.plan(
        plan,
        {
            "summary": "fine",
            "objections": [{"severity": "minor", "text": "x", "evidence": "y"}],
        },
        check_failed=False,
        token="t:plan-1",
        rounds=2,
    )
    assert "**Context**" not in text and "**Reuses**" not in text
    assert "**a/b**" in text
    assert "✅ **Automatic plan check:** fine" in text and "[minor] x (y)" in text


def test_change_summary_and_ci_results():
    text = M.change_summary(
        "T",
        [{"repo": "a/b", "branch": "x", "head_sha": "", "moved": False, "commits": []}],
        {},
    )
    assert "no new commits on GitHub" in text and "Pixi:" not in text
    rows = [
        {
            "repo": "a/b",
            "number": 1,
            "head_sha": "abc1234",
            "state": "none",
            "checks": [],
            "reran": [],
        },
        {
            "repo": "a/c",
            "number": 2,
            "head_sha": "def5678",
            "state": "success",
            "checks": [("lint", "success")],
            "reran": ["lint"],
        },
    ]
    text = M.ci_results(rows)
    assert "this repo has no CI." in text and "- lint: success" in text
    assert "CI passed only after re-running: lint" in text


def test_diagnosis_lines_without_a_log():
    lines = M.diagnosis_lines(
        "a/b",
        {"failure_type": "lint", "root_cause": "r", "attempted": [], "log_excerpt": ""},
    )
    assert lines == ["a/b: lint — r"]


def test_diagnosis_lines_keep_the_log_excerpt_in_full():
    log = "line one; line two; " + "x" * 350
    lines = M.diagnosis_lines(
        "a/b",
        {
            "failure_type": "lint",
            "root_cause": "r",
            "attempted": [],
            "log_excerpt": log,
        },
    )
    # Only the first line is not asserted here; the log line is this test's claim.
    assert [line for line in lines if line.startswith("a/b: log: ")] == [
        f"a/b: log: {log}"
    ]


def test_a_multi_line_log_excerpt_never_ends_a_comment_as_a_marker():
    excerpt = "\n".join(
        [
            "x" * 400,
            "mi-issue-forge-gate:run0001:human-1",
            "mi-issue-forge-run:run-0001",
        ]
    )
    body = M.change_summary(
        "t",
        [],
        {},
        details=M.diagnosis_lines(
            "a/b",
            {
                "failure_type": "lint",
                "root_cause": "r",
                "attempted": [],
                "log_excerpt": excerpt,
            },
        ),
    )
    assert events.run_marker(body) is None
    assert events.gate_marker(body) is None
    assert excerpt in body


@pytest.mark.parametrize(
    ("field", "sep", "lead"),
    [
        ("root_cause", "\r", "x" * 50),
        ("root_cause", " ", "x" * 50),
        ("root_cause", "\x85", "x" * 50),
        ("attempted", "\r", "x" * 50),
        ("attempted", " ", "x" * 50),
        ("attempted", "\x85", "x" * 50),
        ("log_excerpt", "\r", "x" * 50),
        ("log_excerpt", " ", "x" * 50),
        ("log_excerpt", "\x85", "x" * 50),
        ("root_cause", "\r", ""),
        ("root_cause", " ", ""),
        ("root_cause", "\x85", ""),
        ("attempted", "\r", ""),
        ("attempted", " ", ""),
        ("attempted", "\x85", ""),
        ("log_excerpt", "\r", ""),
        ("log_excerpt", " ", ""),
        ("log_excerpt", "\x85", ""),
    ],
)
def test_no_diagnosis_value_ends_a_comment_as_a_marker(field, sep, lead):
    value = lead + sep + "mi-issue-forge-run:run-0001"
    diagnosis = {
        "failure_type": "lint",
        "root_cause": "r",
        "attempted": [],
        "log_excerpt": "",
    }
    if field == "root_cause":
        diagnosis["root_cause"] = value
    elif field == "attempted":
        diagnosis["attempted"] = [value]
    else:
        diagnosis["log_excerpt"] = value
    body = M.change_summary("t", [], {}, details=M.diagnosis_lines("a/b", diagnosis))
    assert events.run_marker(body) is None
    assert events.gate_marker(body) is None


def test_review_summary_without_findings_and_without_lines():
    repo = review_entry("a/b", "x", security=[security_finding(line=None)])
    text = M.review_summary([repo], [])
    assert "Code review: no findings." in text
    assert "[security high] src/button.ts (xss)" in text
    clean = review_entry(
        "a/b", "x", code=[code_finding(line=None, outcome="no_change_needed")]
    )
    text = M.review_summary([clean], [])
    assert "Security review: no vulnerabilities." in text
    assert "[no_change_needed] src/button.ts (correctness)" in text


def test_done_message_names_the_approver():
    text = M.done(
        [], summary="", level="medium", approved_by="", auto_merged=False, sampled=False
    )
    assert "Approved: a person." in text


# --------------------------------------------------------------------- prompts


def test_prompts_without_attachments_or_comments():
    text = P.planner_prompt(ISSUE, [])
    assert "Attachments" not in text and "Discussion by people" not in text
    assert "Description:\n(empty)" in text


def test_finder_budget_matches_claude_code():
    assert [P.finder_budget(n) for n in (0, 100, 151, 600, 5000)] == [2, 2, 2, 4, 8]


def test_working_copies_without_an_issue_key():
    assert "`git-branch a/b pixi`" in P._working_copies(
        [{"repo": "a/b", "branch": "x", "base": "main"}], ""
    )
    assert "`git-branch a/b pixi-review`" in P._review_copies(
        [{"repo": "a/b", "branch": "x", "head_sha": "s"}], ""
    )


def test_ci_fix_prompt_without_run_links():
    text = P.ci_fix_prompt(
        ISSUE,
        {},
        [
            {
                "repo": "a/b",
                "number": 1,
                "branch": "x",
                "base": "main",
                "head_sha": "s",
                "failing": [],
                "run_urls": [],
            }
        ],
        attempt=1,
        max_attempts=3,
    )
    assert "failing checks: ?; runs: (no run links)" in text


def test_review_prompt_names_the_confidence_scale_of_the_final_json():
    pr = {
        "repo": "a/b",
        "number": 1,
        "branch": "x",
        "base": "main",
        "head_sha": "s",
        "url": "https://github.com/a/b/pull/1",
        "changed_lines": 10,
    }
    text = P.review_prompt(ISSUE, [pr], {}, {"a/b": []})
    sentence = "Use the confidence from the false-positive filtering step: an integer from 1 to 10."
    assert text.count(sentence) == 1
    # After the embedded security review, in the final-JSON paragraph.
    assert text.index("# Security review") < text.index(sentence)
    assert text.index(sentence) < text.index('"security_review"')


@pytest.mark.parametrize("empty", [False, True])
def test_review_prompt_renders_reported_checks_and_ci_in_pr_order(empty):
    prs = [
        {
            "repo": repo,
            "number": number,
            "branch": "x",
            "base": "main",
            "head_sha": f"sha{number}",
            "url": f"https://github.com/{repo}/pull/{number}",
            "changed_lines": 10,
        }
        for number, repo in enumerate(["acme/api", "acme/web"], 1)
    ]
    reported = {
        "acme/web": [{"command": "npm test", "result": "skipped"}],
        "acme/api": [
            {"command": "pytest", "result": "pass"},
            {"command": "e2e", "result": "fail"},
        ],
    }
    ci = {"acme/web": [], "acme/api": [("build", "success"), ("lint", "queued")]}
    if empty:
        reported = {"acme/api": [], "acme/web": []}
        ci["acme/api"] = []
    text = P.review_prompt(ISSUE, prs, reported, ci)
    checks = (
        "- none\n"
        if empty
        else "- acme/api: pytest: pass\n- acme/api: e2e: fail\n- acme/web: npm test: skipped\n"
    )
    api_ci = "- none\n" if empty else "- build: success\n- lint: queued\n"
    expected = (
        "Review target (acme/web, PR #2): `origin/main...HEAD`\n"
        "Checks the implementer reported:\n"
        + checks
        + "Latest CI results on the pull request head sha1:\n"
        + api_ci
        + "Latest CI results on the pull request head sha2:\n"
        "- none\n"
        "These ran before your review; treat them as evidence to check, not as proof.\n\n"
        "Repository acme/api (PR #1):"
    )
    assert expected in text


def test_anthropic_texts_carry_only_the_agreed_changes():
    from workflows.mi_issue_forge import anthropic_texts as A

    assert "via subagents. Each" in A.CODE_REVIEW_HIGH_FIX
    assert "via a subagent:" in A.CODE_REVIEW_HIGH_FIX
    assert "Agent tool" not in A.CODE_REVIEW_HIGH_FIX
    assert "CLAUDE" not in A.CODE_REVIEW_HIGH_FIX
    assert "### Conventions (AGENTS.md)" in A.CODE_REVIEW_HIGH_FIX
    assert A.SECURITY_REVIEW.startswith("You are a senior security engineer")
    assert A.SECURITY_REVIEW.rstrip().endswith(
        "Your final reply must contain the markdown report and nothing else."
    )
    # No tool names and no !`command` blocks: both are Claude-specific.
    assert "If you cannot start subagents, do not error" in A.CODE_REVIEW_HIGH_FIX
    assert "Do not report the\nfindings any other way" in A.CODE_REVIEW_HIGH_FIX
    assert "```\n<output of `git diff origin/HEAD...`>\n```" in A.SECURITY_REVIEW
    assert "read its output" not in A.SECURITY_REVIEW
    assert "(search the files)" in A.SECURITY_REVIEW
    assert "Do not run shell commands or write to any files." in A.SECURITY_REVIEW
    assert "Explore the repository to understand" in A.SECURITY_REVIEW
    assert A.READ_ONLY_TOOLS == "Do not edit files."
    assert "use the connected services" in A.PLAN_WRITING
    assert "using the standard libraries\nand commands available" in A.GENERAL_SOLUTIONS
    assert "command output, the file as it now reads" in A.REPORTING_OUTCOMES
    texts = [v for k, v in vars(A).items() if k.isupper() and isinstance(v, str)]
    for text in texts:
        assert not re.search(r"\btools?\b", text), text[:80]
        assert "!`" not in text


def test_no_prompt_names_a_tool_or_has_a_command_block():
    golden = Path(__file__).parent / "golden" / "mi_issue_forge"
    prompts = [*golden.glob("prompts/*.txt"), *golden.glob("story/*-prompt-*.txt")]
    assert prompts
    for path in prompts:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\btools?\b", text, re.IGNORECASE), path.name
        assert "!`" not in text, path.name


# ------------------------------------------------------------------- config/CI


def test_config_from_partial_snapshot():
    cfg = ForgeConfig.from_dict({**STATUS_FIELDS, "grace_seconds": 5, "unknown": 1})
    assert cfg.grace_seconds == 5 and cfg.harness == "codex"


def test_ci_statuses_pending_failure_and_skip():
    result = evaluate_ci([], [{"context": "deploy", "state": "pending"}])
    assert result.state == "pending" and result.checks == (("deploy", "pending"),)
    result = evaluate_ci(
        [],
        [
            {"context": "lint", "state": "error"},
            {"context": "x centaur-skip", "state": "error"},
        ],
    )
    assert result.state == "failure" and result.failing == ("lint",)
    result = evaluate_ci([], [{"context": "ok", "state": "success"}])
    assert result.state == "success"


# ---------------------------------------------------------------------- events


def test_events_helpers():
    assert events.gate_marker("") is None
    assert events.latest_run(["no marker"]) is None
    assert events.transition_opens_gate("unknown", {"pixi-x"}, set()) is False
    assert events.transition_opens_gate("plan", {"pixi-skip"}, set()) is True


# ----------------------------------------------------------------- GitHub client


def github(handler):
    return GitHubClient(
        token="t",
        http_client=httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(handler)
        ),
    )


def test_github_token_comes_from_the_sdk_by_default(monkeypatch):
    sdk = types.ModuleType("centaur_sdk")
    sdk.secret = lambda name, default: f"placeholder-{name}"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "centaur_sdk", sdk)
    client = GitHubClient()
    assert client._http.headers["authorization"] == "Bearer placeholder-GITHUB_TOKEN"


def test_github_errors_keep_plain_text_bodies():
    client = github(lambda r: httpx.Response(500, text="gateway down"))
    with pytest.raises(GitHubError, match="gateway down"):
        client.repo("acme/api")
    client = github(lambda r: httpx.Response(502, json=["not", "a", "dict"]))
    with pytest.raises(GitHubError):
        client.repo("acme/api")


def test_github_errors_give_the_response_body_in_full():
    body = "gateway replied: " + "g" * 600
    client = github(lambda r: httpx.Response(500, text=body))
    with pytest.raises(GitHubError) as exc:
        client.repo("acme/api")
    assert body in str(exc.value)


def test_github_repo_branch_and_delete():
    def handler(request):
        path = request.url.path
        if path == "/repos/acme/api":
            return httpx.Response(
                200,
                json={
                    "full_name": "acme/api",
                    "default_branch": "deploy",
                    "permissions": {"push": False},
                },
            )
        if path.endswith("/git/ref/heads/missing"):
            return httpx.Response(404, json={"message": "Not Found"})
        if path.endswith("/git/ref/heads/broken"):
            return httpx.Response(500, json={"message": "boom"})
        if path.endswith("/git/ref/heads/x"):
            return httpx.Response(200, json={"object": {"sha": "abc"}})
        if request.method == "DELETE" and path.endswith("/gone"):
            return httpx.Response(422, json={"message": "Reference does not exist"})
        if request.method == "DELETE" and path.endswith("/locked"):
            return httpx.Response(500, json={"message": "boom"})
        if request.method == "DELETE":
            return httpx.Response(204)
        raise AssertionError(path)

    client = github(handler)
    assert client.repo("acme/api") == {
        "full_name": "acme/api",
        "default_branch": "deploy",
        "private": False,
        "can_push": False,
    }
    assert client.branch_head("acme/api", "x") == "abc"
    assert client.branch_head("acme/api", "missing") is None
    with pytest.raises(GitHubError):
        client.branch_head("acme/api", "broken")
    assert client.delete_branch("acme/api", "x") is True
    assert client.delete_branch("acme/api", "gone") is False
    with pytest.raises(GitHubError):
        client.delete_branch("acme/api", "locked")


def test_github_create_pull_when_none_is_open():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(
            201,
            json={
                "number": 3,
                "html_url": "u",
                "head": {"ref": "b", "sha": "s"},
                "base": {"ref": "main"},
                "additions": 4,
                "deletions": 2,
            },
        )

    created = github(handler).create_pull(
        "acme/api", head="b", base="main", title="t", body="x"
    )
    assert (created["number"], created["changed_lines"]) == (3, 6)


def test_github_pull_files_compare_and_update_branch():
    def handler(request):
        path = request.url.path
        if path.endswith("/pulls/1/files"):
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "a.ts",
                        "status": "modified",
                        "additions": 1,
                        "deletions": 0,
                    }
                ],
            )
        if "/compare/" in path:
            assert path.endswith("/compare/main...abc")
            return httpx.Response(
                200,
                json={
                    "commits": [
                        {
                            "sha": "abc",
                            "commit": {
                                "message": "fix: x\n\nbody",
                                "committer": {"email": "pixi@mimukodik.hu"},
                            },
                        },
                        {"sha": "def", "commit": {"message": "chore: y"}},
                    ]
                },
            )
        if path.endswith("/pulls/1/update-branch"):
            return httpx.Response(202, json={})
        if path.endswith("/pulls/2/update-branch"):
            return httpx.Response(422, json={"message": "merge conflict"})
        if path.endswith("/pulls/3/update-branch"):
            return httpx.Response(403, json={"message": "forbidden"})
        raise AssertionError(path)

    client = github(handler)
    assert client.pull_files("acme/api", 1)[0]["filename"] == "a.ts"
    assert client.compare("acme/api", "main", "abc") == [
        {"sha": "abc", "subject": "fix: x", "committer_email": "pixi@mimukodik.hu"},
        {"sha": "def", "subject": "chore: y", "committer_email": ""},
    ]
    assert client.update_branch("acme/api", 1, "s") is True
    assert client.update_branch("acme/api", 2, "s") is False
    with pytest.raises(GitHubError):
        client.update_branch("acme/api", 3, "s")


def test_github_merge_raises_unexpected_errors():
    client = github(lambda r: httpx.Response(500, json={"message": "boom"}))
    with pytest.raises(GitHubError):
        client.merge_pull(
            "acme/api", 1, sha="s", method="merge", title="t", message="m"
        )


def test_github_check_runs_reraise_other_errors_and_paging_stops_on_non_lists():
    client = github(lambda r: httpx.Response(500, json={"message": "boom"}))
    with pytest.raises(GitHubError):
        client.check_runs("acme/api", "s")
    client = github(lambda r: httpx.Response(200, json={"check_runs": {"oops": 1}}))
    assert client.check_runs("acme/api", "s") == []


def test_github_failed_runs_and_rerun():
    posted = []

    def handler(request):
        if request.method == "POST":
            posted.append(request.url.path)
            return httpx.Response(201)
        return httpx.Response(
            200,
            json={
                "workflow_runs": [
                    {
                        "id": 1,
                        "workflow_id": 10,
                        "name": "test",
                        "run_number": 5,
                        "run_attempt": 1,
                        "conclusion": "failure",
                        "html_url": "u1",
                    },
                    {
                        "id": 2,
                        "workflow_id": 11,
                        "name": "lint",
                        "run_number": 5,
                        "run_attempt": 1,
                        "conclusion": "success",
                        "html_url": "u2",
                    },
                    {
                        "id": 0,
                        "workflow_id": 10,
                        "name": "test",
                        "run_number": 4,
                        "run_attempt": 1,
                        "conclusion": "success",
                    },
                ]
            },
        )

    client = github(handler)
    assert client.failed_runs("acme/api", "s") == [
        {"id": 1, "name": "test", "url": "u1"}
    ]
    assert client.rerun_failed_jobs("acme/api", "s") == ["test"]
    assert posted == ["/repos/acme/api/actions/runs/1/rerun-failed-jobs"]


# ---------------------------------------------------------------- Linear adapter


class FakeGraphQL:
    def __init__(self, handlers):
        self.handlers = handlers

    def execute(self, query, variables=None):
        op = query.split("(")[0].split()[-1]
        handler = self.handlers[op]
        return handler(variables) if callable(handler) else handler


def test_linear_http_client_reads_the_key_from_the_sdk(monkeypatch):
    sdk = types.ModuleType("centaur_sdk")
    sdk.secret = lambda name, default: "linear-placeholder"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "centaur_sdk", sdk)
    client = LinearHttpClient()
    assert client._http.headers["authorization"] == "linear-placeholder"


def test_linear_last_human_activity_takes_comments_labels_and_status_by_people():
    person = {"id": "u1", "name": "Ada", "app": False}
    history = [
        {"createdAt": "2026-01-01T09:00:00Z", "addedLabelIds": ["l1"], "actor": person},
        {
            "createdAt": "2026-01-01T09:30:00Z",
            "toStateId": "s2",
            "fromStateId": "s1",
            "actor": person,
        },
        # Not people: the workflow's own key, an app, a bot; and a title edit.
        {
            "createdAt": "2026-01-01T11:00:00Z",
            "addedLabelIds": ["l1"],
            "actor": {"id": "me"},
        },
        {
            "createdAt": "2026-01-01T11:01:00Z",
            "removedLabelIds": ["l1"],
            "actor": {"id": "a1", "app": True},
        },
        {
            "createdAt": "2026-01-01T11:02:00Z",
            "toStateId": "s3",
            "botActor": {"name": "GitHub"},
        },
        {"createdAt": "2026-01-01T11:03:00Z", "actor": person},
    ]
    comments = [
        {"id": "c1", "body": "ok", "createdAt": "2026-01-01T09:45:00Z", "user": person},
        {
            "id": "c2",
            "body": "bot",
            "createdAt": "2026-01-01T12:00:00Z",
            "user": {"id": "me"},
        },
    ]

    def gql(history_nodes, comment_nodes):
        return FakeGraphQL(
            {
                "ForgeHumanHistory": {
                    "viewer": {"id": "me"},
                    "issue": {"history": {"nodes": history_nodes}},
                },
                "ForgeComments": {
                    "viewer": {"id": "me"},
                    "issue": {"comments": {"nodes": comment_nodes}},
                },
            }
        )

    assert LinearTracker(gql(history, comments)).last_human_activity(ISSUE) == (
        "2026-01-01T09:45:00Z"
    )
    assert LinearTracker(gql(history, comments[1:])).last_human_activity(ISSUE) == (
        "2026-01-01T09:30:00Z"
    )
    assert (
        LinearTracker(gql(history[2:], comments[1:])).last_human_activity(ISSUE) == ""
    )


def test_linear_last_human_activity_takes_a_persons_label_removal():
    person = {"id": "u1", "name": "Ada", "app": False}
    history = [
        {
            "createdAt": "2026-01-01T10:00:00Z",
            "removedLabelIds": ["l1"],
            "actor": person,
        },
        # Newer, but an app removed the label, so it does not count.
        {
            "createdAt": "2026-01-01T10:05:00Z",
            "removedLabelIds": ["l2"],
            "actor": {"id": "a1", "app": True},
        },
    ]
    graphql = FakeGraphQL(
        {
            "ForgeHumanHistory": {
                "viewer": {"id": "me"},
                "issue": {"history": {"nodes": history}},
            },
            "ForgeComments": {
                "viewer": {"id": "me"},
                "issue": {"comments": {"nodes": []}},
            },
        }
    )
    assert LinearTracker(graphql).last_human_activity(ISSUE) == "2026-01-01T10:00:00Z"


def test_linear_errors_and_missing_pieces():
    issue_missing = FakeGraphQL(
        {"ForgeComments": {"viewer": {"id": "me"}, "issue": None}}
    )
    with pytest.raises(LinearTrackerError, match="not found"):
        LinearTracker(issue_missing).list_comments(ISSUE)

    endless = FakeGraphQL(
        {
            "ForgeComments": {
                "viewer": {"id": "me"},
                "issue": {
                    "comments": {
                        "nodes": [],
                        "pageInfo": {"hasNextPage": True, "endCursor": "c"},
                    }
                },
            }
        }
    )
    with pytest.raises(LinearTrackerError, match="too many"):
        LinearTracker(endless).list_comments(ISSUE)

    no_labels = FakeGraphQL({"ForgeLabels": {"issueLabels": {"nodes": [{"name": ""}]}}})
    tracker = LinearTracker(no_labels)
    assert tracker.label_actor(ISSUE, "pixi-skip").added is False
    with pytest.raises(MissingLabelError):
        tracker.remove_label(ISSUE, "pixi-skip")

    labels = {
        "issueLabels": {"nodes": [{"id": "l1", "name": "pixi-skip", "team": None}]}
    }
    unrelated = FakeGraphQL(
        {
            "ForgeLabels": labels,
            "ForgeLabelHistory": {
                "viewer": {"id": "me"},
                "issue": {
                    "history": {
                        "nodes": [{"addedLabelIds": ["other"], "createdAt": "1"}]
                    }
                },
            },
        }
    )
    assert LinearTracker(unrelated).label_actor(ISSUE, "pixi-skip").added is False

    failed_comment = FakeGraphQL(
        {"ForgeComment": {"commentCreate": {"success": False}}}
    )
    with pytest.raises(LinearTrackerError, match="commentCreate failed"):
        LinearTracker(failed_comment).comment(ISSUE, "hi")
    ok_comment = FakeGraphQL(
        {
            "ForgeComment": {
                "commentCreate": {
                    "success": True,
                    "comment": {"id": "c1", "createdAt": "2026"},
                }
            }
        }
    )
    assert LinearTracker(ok_comment).comment(ISSUE, "hi").body == "hi"

    no_states = FakeGraphQL({"ForgeTeamStates": {"team": {"states": {"nodes": []}}}})
    with pytest.raises(LinearTrackerError, match="has no 'Done' state"):
        LinearTracker(no_states).set_status(ISSUE, "Done")

    failed_mutation = FakeGraphQL(
        {"ForgeLabels": labels, "ForgeAddLabel": {"issueAddLabel": {"success": False}}}
    )
    with pytest.raises(LinearTrackerError, match="issueAddLabel failed"):
        LinearTracker(failed_mutation).add_label(ISSUE, "pixi-skip")


def test_github_paging_stops_at_the_page_limit(monkeypatch):
    from workflows.mi_issue_forge import github as gh

    monkeypatch.setattr(gh, "MAX_PAGES", 2)
    pages = []

    def handler(request):
        pages.append(request.url.params["page"])
        return httpx.Response(200, json=[{"filename": f"f{i}"} for i in range(100)])

    assert len(github(handler).pull_files("acme/api", 1)) == 200
    assert pages == ["1", "2"]


def test_github_pull_merge_and_statuses():
    def handler(request):
        path = request.url.path
        if path.endswith("/pulls/4"):
            return httpx.Response(
                200,
                json={"number": 4, "merged": True, "head": {"sha": "s"}, "base": {}},
            )
        if path.endswith("/merge"):
            return httpx.Response(200, json={"merged": True, "sha": "m1"})
        if path.endswith("/status"):
            return httpx.Response(
                200, json={"statuses": [{"context": "ci/x", "state": "success"}]}
            )
        raise AssertionError(path)

    client = github(handler)
    assert client.pull("acme/api", 4)["merged"] is True
    assert client.merge_pull(
        "acme/api", 4, sha="s", method="merge", title="t", message="m"
    ) == {"merged": True, "sha": "m1"}
    assert client.statuses("acme/api", "s") == [{"context": "ci/x", "state": "success"}]


def test_github_pull_reports_who_merged_it():
    bodies = {
        "/pulls/4": {"number": 4, "merged": True, "merged_by": {"login": "grace"}},
        "/pulls/6": {"number": 6, "merged": False, "merged_by": None},
    }

    def handler(request):
        return httpx.Response(200, json=bodies["/pulls/" + request.url.path[-1]])

    client = github(handler)
    assert client.pull("acme/api", 4)["merged_by"] == "grace"
    # GitHub sends merged_by: null while the pull request is not merged.
    assert client.pull("acme/api", 6)["merged_by"] == ""


def test_linear_remove_existing_label():
    calls = []
    labels = {
        "issueLabels": {"nodes": [{"id": "l1", "name": "pixi-skip", "team": None}]}
    }
    gql = FakeGraphQL(
        {
            "ForgeLabels": labels,
            "ForgeRemoveLabel": lambda v: (
                calls.append(v),
                {"issueRemoveLabel": {"success": True}},
            )[1],
        }
    )
    LinearTracker(gql).remove_label(ISSUE, "pixi-skip")
    assert calls == [{"id": "i1", "labelId": "l1"}]


def test_linear_remove_a_label_a_person_removed_meanwhile_is_done():
    # A person took the label off between the issue read and the removal:
    # Linear answers "Label not on issue"; the label is where the workflow
    # wanted it, so the removal counts as done.
    labels = {
        "issueLabels": {"nodes": [{"id": "l1", "name": "pixi-skip", "team": None}]}
    }

    def gone(_variables):
        raise LinearTrackerError("Linear API error: Label not on issue")

    gql = FakeGraphQL({"ForgeLabels": labels, "ForgeRemoveLabel": gone})
    LinearTracker(gql).remove_label(ISSUE, "pixi-skip")

    def other(_variables):
        raise LinearTrackerError("Linear API error: not allowed to take action")

    gql = FakeGraphQL({"ForgeLabels": labels, "ForgeRemoveLabel": other})
    with pytest.raises(LinearTrackerError):
        LinearTracker(gql).remove_label(ISSUE, "pixi-skip")


def test_plan_message_without_repositories_and_marker_with_trailing_blank_lines():
    text = M.plan(
        {**default_plan([])},
        {"summary": "", "objections": []},
        check_failed=False,
        token="t:plan-1",
        rounds=2,
    )
    assert "**Repositories**" not in text
    assert (
        events.gate_marker("hello\n`mi-issue-forge-gate:abc:plan-1`\n\n  \n")
        == "abc:plan-1"
    )


def test_review_without_earlier_drops_only_earlier_skipped():
    with pytest.raises(ValidationError):
        S.ReviewWithoutEarlier.model_validate("not an object")
    review = S.ReviewWithoutEarlier.model_validate(
        {
            "status": "blocked",
            "repositories": [],
            "blockers": ["npm is down"],
            "earlier_skipped": [{"finding": "K1", "status": "still present"}],
        }
    )
    assert review.earlier_skipped == []
    with pytest.raises(ValidationError):
        S.ReviewWithoutEarlier.model_validate(
            {"status": "done", "repositories": [], "blockers": [], "extra": 1}
        )
