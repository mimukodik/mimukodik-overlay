"""The user story: one invented issue that goes through the whole
mi-issue-forge flow. The golden tests store every prompt and every tracker
comment of this run, and the documentation shows exactly these texts.

The invented issue touches two repositories: acme/shop-api (with CI) and
acme/shop-web (no CI). On the way: a planner question, a plan-check objection
and a re-plan, an implementer answer that fails the schema check and is
repaired, red CI and a CI fix, a review that fixes a bug and finds an XSS, a
security fix, a second review, a medium risk and a human review.
"""

from __future__ import annotations

import asyncio
from typing import Any

from _mi_issue_forge_fakes import (
    GREEN,
    RED,
    STATUS_FIELDS,
    Clock,
    FakeContext,
    FakeTracker,
    World,
    answer,
    approve_plan,
    approve_review,
    change_answer,
    code_finding,
    repo_entry,
    review_answer,
    review_entry,
    risk_answer,
    scope_of,
    security_finding,
)

from workflows.mi_issue_forge import prompts as P
from workflows.mi_issue_forge.config import ForgeConfig
from workflows.mi_issue_forge.engine import ForgeEngine
from workflows.mi_issue_forge.tracker import TrackerComment, TrackerIssue

API, WEB = "acme/shop-api", "acme/shop-web"
CFG = ForgeConfig(
    **STATUS_FIELDS, grace_seconds=600, ci_poll_seconds=60, no_ci_grace_seconds=120
)

ISSUE = TrackerIssue(
    id="7f3c2a10-5d4e-4b8a-9c61-2e0f1a9b7c55",
    key="BER-1042",
    title="Show the delivery estimate on the order page",
    description=(
        "Customers keep asking support when their parcel arrives. Show the carrier's "
        "delivery estimate on the order page and return it from the order API.\n\n"
        "The order page shows “Arrives <date>” when the carrier gave an estimate, and "
        "nothing when it did not."
    ),
    url="https://linear.app/berek/issue/BER-1042",
    team_id="team-berek",
    team_key="BER",
    status_kind="triage",
    status_name="Triage",
    triage_entered_at="2026-10-20T08:00:00.000Z",
    attachments=(
        {"title": "Figma: order page", "url": "https://figma.example/order-page"},
    ),
)

PLAN: dict[str, Any] = {
    "status": "plan",
    "questions": [],
    "summary": (
        "Return the carrier's delivery estimate from the order API as `delivery_estimate` "
        "and show it as “Arrives <date>” on the order page, using the customer's locale."
    ),
    "context": (
        "Customers ask support when their parcel arrives, although the carrier already "
        "sends an estimate that we store in `carrier_payload.eta`. Showing it on the "
        "order page answers the question without support."
    ),
    "repositories": [
        {
            "repo": API,
            "reason": "the order API reads the stored carrier payload",
            "changes": [
                "add `delivery_estimate` (ISO date or null) to the order response",
                "read it from `carrier_payload.eta`, never compute it",
            ],
            "files": ["src/orders/serialize.ts", "src/orders/serialize.test.ts"],
        },
        {
            "repo": WEB,
            "reason": "the order page renders the order response",
            "changes": [
                "show “Arrives <date>” when `delivery_estimate` is set, in the customer's locale",
                "render nothing when it is null",
            ],
            "files": [
                "src/pages/order/OrderSummary.tsx",
                "src/pages/order/OrderSummary.test.tsx",
            ],
        },
    ],
    "approach": [
        "shop-api: map `carrier_payload.eta` to `delivery_estimate` in the serializer",
        "shop-api: unit tests for an order with and without an estimate",
        "shop-web: render the estimate with the existing `formatDate` helper",
        "shop-web: component tests for both cases",
    ],
    "acceptance_criteria": [
        "GET /orders/:id returns `delivery_estimate` with the carrier's date, or null",
        "the order page shows “Arrives <date>” in the customer's locale when there is an estimate",
        "the order page shows nothing about delivery when there is no estimate",
    ],
    "test_plan": [
        "shop-api: serializer tests with an estimate, without one, and with an empty payload",
        "shop-web: OrderSummary tests with an estimate and with null",
    ],
    "risks": ["older orders have no `carrier_payload`; the field must then be null"],
    "reuse": [{"what": "formatDate(date, locale)", "path": "src/lib/formatDate.ts"}],
    "out_of_scope": [
        "estimates for orders that are not shipped yet",
        "email notifications",
    ],
    "ui": {
        "touches_ui": True,
        "kind": "static",
        "before_recording": False,
        "reason": (
            "The order page gets a new “Arrives <date>” line; nothing that exists "
            "changes, so there is nothing to record before."
        ),
    },
}

FIRST_PLAN = {
    **PLAN,
    "test_plan": [
        "shop-api: serializer test with an estimate",
        "shop-web: OrderSummary test with an estimate",
    ],
}

OBJECTION = {
    "severity": "major",
    "text": (
        "The test plan does not cover an order without an estimate, although the issue "
        "asks for nothing to be shown then."
    ),
    "evidence": "issue: “and nothing when it did not”",
}


def _push(w: World, repo: str, branch: str, subject: str) -> str:
    sha = w.github.push(repo, branch)
    w.github.commit_subjects[sha] = subject
    return sha


def _answers() -> dict[str, list]:
    def ask(w, t, k):
        return {
            **PLAN,
            "status": "question",
            "questions": [
                "Should the order page show only the date, or also the time of day?"
            ],
            "repositories": [],
            "acceptance_criteria": [],
            "test_plan": [],
        }

    def plan(w, t, k):
        return dict(FIRST_PLAN)

    def reject(w, t, k):
        return {
            "verdict": "fail",
            "summary": "The plan solves the issue but misses the empty case in its tests.",
            "objections": [dict(OBJECTION)],
        }

    def accept(w, t, k):
        return {
            "verdict": "pass",
            "summary": "The plan covers the issue, both repositories and both cases.",
            "objections": [
                {
                    "severity": "minor",
                    "text": "The test plan could also cover an estimate in the past.",
                    "evidence": "web/src/components/OrderSummary.tsx:41",
                }
            ],
        }

    def replan(w, t, k):
        return {
            **PLAN,
            "responses": [
                {
                    "request": "O1",
                    "outcome": "changed",
                    "response": "Added tests without an estimate and with an empty payload.",
                }
            ],
        }

    def implement_incomplete(w, t, k):
        answer = implement(w, t, k)
        del answer["repositories"][1]["checks"]
        return answer

    def implement(w, t, k):
        entries = []
        subjects = {
            API: "feat(orders): return the delivery estimate",
            WEB: "feat(order): show the delivery estimate",
        }
        for repo, branch in scope_of(t):
            sha = w.github.branches.get((repo, branch)) or _push(
                w, repo, branch, subjects[repo]
            )
            entry = repo_entry(repo, branch, sha)
            if repo == API:
                entry["commits"] = [subjects[API]]
                entry["checks"] = [{"command": "npm test", "result": "pass"}]
                entry["summary"] = (
                    "The order response has `delivery_estimate` from `carrier_payload.eta`."
                )
            else:
                entry["commits"] = [subjects[WEB]]
                entry["checks"] = [{"command": "npm test", "result": "pass"}]
                entry["summary"] = (
                    "OrderSummary shows “Arrives <date>” with formatDate."
                )
            entries.append(entry)
        return change_answer(
            entries,
            ui_verification={
                "browser_test": "done",
                "summary": (
                    "Opened order 1042 in the browser: the summary shows “Arrives "
                    "24 October”; an order without an estimate shows no delivery line."
                ),
                "recordings": [
                    {
                        "moment": "after",
                        "kind": "screenshot",
                        "url": "https://uploads.linear.app/3f1c/order-1042-after.png",
                        "shows": "the order summary with “Arrives 24 October”",
                    }
                ],
                "missing": [],
            },
            deviations=[
                (
                    "OrderSummary hides the line when the estimate is in the past; the "
                    "plan did not say what to show then."
                )
            ],
        )

    def ci_fix(w, t, k):
        ((repo, branch),) = scope_of(t)
        subject = "test(orders): expect the ISO date string"
        sha = _push(w, repo, branch, subject)
        entry = repo_entry(
            repo,
            branch,
            sha,
            diagnosis={
                "failure_type": "test",
                "root_cause": "the serializer test expected a Date object, the API returns an ISO string",
                "attempted": ["compare against the ISO string in the test fixture"],
                "log_excerpt": 'Expected: 2026-10-24T00:00:00.000Z  Received: "2026-10-24"',
            },
        )
        entry["commits"] = [subject]
        entry["summary"] = (
            "Fixed the fixture; the API returns a plain ISO date as planned."
        )
        return change_answer([entry])

    def review_first(w, t, k):
        entries = []
        for repo, branch in scope_of(t):
            if repo == API:
                subject = "fix(orders): null estimate without a carrier payload"
                sha = _push(w, repo, branch, subject)
                entries.append(
                    review_entry(
                        repo,
                        branch,
                        sha,
                        code=[
                            code_finding(
                                file="src/orders/serialize.ts",
                                line=41,
                                summary="An order without `carrier_payload` throws instead of returning null",
                                failure_scenario="GET /orders/:id for an order created before 2024 returns 500",
                                category="correctness",
                                outcome="fixed",
                            )
                        ],
                    )
                )
                entries[-1]["commits"] = [subject]
                entries[-1]["summary"] = "Fixed one correctness finding."
            else:
                entries.append(
                    review_entry(
                        repo,
                        branch,
                        code=[
                            code_finding(
                                file="src/pages/order/OrderSummary.tsx",
                                line=18,
                                summary="The date formatting duplicates formatDate's locale fallback",
                                failure_scenario="two places to change when the fallback locale changes",
                                category="simplification",
                                outcome="skipped",
                                skip_reason="the verifier concluded CONFIRMED, but it is not fixed here because the duplicate is outside the reviewed diff, and the duplication existed before this change",
                            )
                        ],
                        security=[
                            security_finding(
                                file="src/pages/order/OrderSummary.tsx",
                                line=24,
                                severity="medium",
                                category="xss",
                                description="The estimate label is set with dangerouslySetInnerHTML",
                                exploit_scenario=(
                                    "a carrier payload with `<img onerror=…>` in eta runs script "
                                    "in the customer's browser"
                                ),
                                recommendation="render the label as text",
                                confidence=8,
                            )
                        ],
                    )
                )
        return review_answer(entries)

    def security_fix(w, t, k):
        ((repo, branch),) = scope_of(t)
        subject = "fix(order): render the estimate as text"
        sha = _push(w, repo, branch, subject)
        entry = repo_entry(repo, branch, sha)
        entry["commits"] = [subject]
        entry["summary"] = (
            "The label is plain text now; a test feeds markup and checks it is shown as text."
        )
        return change_answer(
            [entry],
            responses=[
                {
                    "finding": "S1",
                    "outcome": "fixed",
                    "response": "Rendered the label as text instead of HTML.",
                    "test": "OrderSummary.test.tsx: shows markup in eta as text",
                }
            ],
        )

    def review_clean(w, t, k):
        return review_answer([review_entry(r, b) for r, b in scope_of(t)])

    def risk(w, t, k):
        answer = risk_answer(t, level="medium", confidence=8)
        for change in answer["changes"]:
            if change["file"].endswith(".test.ts") or change["file"].endswith(
                ".test.tsx"
            ):
                change["category"] = "test_addition"
                change["reason"] = "tests only"
            else:
                change["category"] = "other"
                change["reason"] = (
                    "new field in the public order API"
                    if change["repo"] == API
                    else "customer-visible text"
                )
        answer["risk_signals"] = ["adds a field to a public API response"]
        answer["reasons"] = ["user-visible behaviour and a public API contract change"]
        return answer

    return {
        "planner": [ask, plan],
        "plan_check": [reject, accept],
        "re_planner": [replan],
        "implement": [implement_incomplete, implement],
        "implement.repair": [implement],
        "ci_fix": [ci_fix],
        "review": [review_first, review_clean],
        "security_fix": [security_fix],
        "risk": [risk],
    }


def story_world() -> World:
    world = World(tracker=None, clock=Clock(day="2026-10-20", hour=9))
    world.tracker = FakeTracker(world.clock, key="BER-1042")
    world.tracker.issue = ISSUE
    world.tracker.comments.append(
        TrackerComment(
            id="c0",
            body=(
                "The estimate must come from the carrier payload we already store "
                "(`carrier_payload.eta`); do not compute it."
            ),
            author="Ada",
            from_workflow=False,
            created_at="2026-10-20T07:55:00.000Z",
        )
    )
    world.github.repos = {
        API: {"default_branch": "main"},
        WEB: {"default_branch": "main"},
    }
    world.github.files = {
        API: [
            {
                "filename": "src/orders/serialize.ts",
                "status": "modified",
                "additions": 14,
                "deletions": 2,
            },
            {
                "filename": "src/orders/serialize.test.ts",
                "status": "modified",
                "additions": 38,
                "deletions": 0,
            },
        ],
        WEB: [
            {
                "filename": "src/pages/order/OrderSummary.tsx",
                "status": "modified",
                "additions": 9,
                "deletions": 1,
            },
            {
                "filename": "src/pages/order/OrderSummary.test.tsx",
                "status": "modified",
                "additions": 27,
                "deletions": 0,
            },
        ],
    }
    original = world.github.check_runs
    red_once = {"done": False}

    def check_runs(repo, sha):
        if repo == WEB:
            return []
        if repo == API and not red_once["done"]:
            red_once["done"] = True
            return list(RED)
        return original(repo, sha)

    world.github.check_runs = check_runs
    world.github.failed_runs = lambda repo, sha: [
        {"id": 41, "name": "test", "url": f"https://github.com/{repo}/actions/runs/41"}
    ]
    world.github.ci_default = GREEN
    world.responses = _answers()
    world.humans = {
        "input": [answer("Only the date, in the customer's locale.")],
        "plan": [approve_plan],
        "review": [approve_review],
    }
    return world


def run_story() -> tuple[World, dict[str, Any]]:
    world = story_world()
    engine = ForgeEngine(
        FakeContext(world),
        cfg=CFG,
        tracker=world.tracker,
        github=world.github,
        issue_id=ISSUE.id,
        triage_key=ISSUE.triage_entered_at,
    )
    engine.now_fn = lambda: world.now
    engine.retry_delays = (0.0, 0.0)
    result = asyncio.run(engine.run())
    return world, result


def story_entries() -> list[dict[str, str]]:
    """Every prompt and tracker comment of the story, in the order they happened."""
    world, result = run_story()
    assert result["status"] == "merged", result
    return list(world.tracker.log)


def template_prompts() -> dict[str, str]:
    """Every role's prompt with the story's issue, for the prompt reference page."""
    plan = dict(PLAN)
    pr_api = {
        "repo": API,
        "number": 1,
        "branch": "mi-issue-forge/ber-1042-task0001",
        "base": "main",
        "head_sha": "sha0001",
        "url": f"https://github.com/{API}/pull/1",
        "changed_lines": 52,
    }
    pr_web = {
        **pr_api,
        "repo": WEB,
        "number": 2,
        "head_sha": "sha0002",
        "url": f"https://github.com/{WEB}/pull/2",
        "changed_lines": 37,
    }
    comments = [
        TrackerComment(
            id="c0",
            body="The estimate must come from the carrier payload we already store (`carrier_payload.eta`); do not compute it.",
            author="Ada",
            from_workflow=False,
            created_at="2026-10-20T07:55:00.000Z",
        )
    ]
    templates = {
        "planner": P.planner_prompt(ISSUE, comments),
        "re_planner": P.re_planner_prompt(
            ISSUE,
            comments,
            FIRST_PLAN,
            ids=["O1", "H1"],
            objections=[OBJECTION],
            requests=["Ada: Also show the estimate in the order list."],
        ),
        "re_planner_empty": P.re_planner_prompt(ISSUE, comments, FIRST_PLAN, ids=[]),
        "plan_check": P.plan_check_prompt(ISSUE, comments, plan),
        "implementer": P.implement_prompt(
            ISSUE,
            comments,
            plan,
            [
                {
                    "repo": API,
                    "base": "main",
                    "branch": "mi-issue-forge/ber-1042-task0001",
                },
                {
                    "repo": WEB,
                    "base": "main",
                    "branch": "mi-issue-forge/ber-1042-task0001",
                },
            ],
        ),
        "ci_fixer": P.ci_fix_prompt(
            ISSUE,
            plan,
            [
                {
                    **pr_api,
                    "failing": ["test"],
                    "run_urls": [f"https://github.com/{API}/actions/runs/7"],
                }
            ],
            attempt=1,
            max_attempts=3,
            help_comments=[
                TrackerComment(
                    id="c9",
                    body="The serializer test needs TZ=UTC; set it in the test script, not in CI.",
                    author="Ada",
                    from_workflow=False,
                    created_at="2026-10-20T10:12:00.000Z",
                )
            ],
        ),
        "reviewer": P.review_prompt(
            ISSUE,
            [pr_api, pr_web],
            {},
            {API: [("test", "success")], WEB: []},
        ),
        "reviewer_earlier_skipped": P.earlier_skipped_block(
            [
                {
                    "repo": API,
                    "file": "src/orders/estimate.ts",
                    "line": 41,
                    "summary": "The estimate ignores the warehouse cut-off time",
                    "failure_scenario": "an order placed at 23:50 shows tomorrow's date",
                    "skip_reason": "the verifier concluded PLAUSIBLE, but it is not fixed here because it needs a product decision on the cut-off, and the problem existed before this change",
                }
            ]
        ),
        "security_fixer": P.security_fix_prompt(
            ISSUE,
            comments,
            plan,
            [pr_web],
            [
                {
                    "repo": WEB,
                    **security_finding(
                        file="src/pages/order/OrderSummary.tsx",
                        line=24,
                        severity="medium",
                        description="The estimate label is set with dangerouslySetInnerHTML",
                        exploit_scenario="a carrier payload with markup in eta runs script in the customer's browser",
                        recommendation="render the label as text",
                        confidence=8,
                    ),
                }
            ],
        ),
        "change_request_fixer": P.change_request_prompt(
            ISSUE,
            comments,
            plan,
            [pr_api, pr_web],
            ["Ada: Call the field `estimated_delivery`."],
        ),
        "conflict_fixer": P.conflict_prompt(ISSUE, plan, [pr_web]),
        "risk_classifier": P.risk_prompt(
            ISSUE,
            plan,
            [pr_api, pr_web],
            [
                {
                    "repo": API,
                    "filename": "src/orders/serialize.ts",
                    "status": "modified",
                    "additions": 14,
                    "deletions": 2,
                }
            ],
            [{"repo": API, **code_finding()}],
            ["an agent resolved merge conflicts in this run"],
        ),
        "repair": P.repair_prompt(
            ["repositories.1.checks: Field required"],
            'Done.\n\n```json\n{"repositories": [{"repo": "acme/shop-api"}]}\n```',
        ),
        "repair_empty_round": P.repair_prompt(
            [
                "responses: unknown ids H1",
                "responses: the valid ids are none; leave `responses` empty",
            ],
            '```json\n{"status": "plan", "responses": [{"request": "H1", '
            '"outcome": "changed", "response": "done"}]}\n```',
        ),
        "continue": P.continue_prompt("the model is at capacity"),
    }
    templates["continue_after_stop"] = P.continue_after_stop_prompt(
        templates["implementer"]
    )
    return templates
