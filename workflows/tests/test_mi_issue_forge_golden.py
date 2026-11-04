"""Golden tests: every prompt and tracker comment of mi-issue-forge, byte for byte.

The texts come from the user story (_mi_issue_forge_story.py), plus every
role's prompt and the comment templates the story does not reach. After an
intentional text change, regenerate with

    UPDATE_GOLDEN=1 python -m pytest workflows/tests/test_mi_issue_forge_golden.py

and review the diff. CI never regenerates. The documentation pages are built
from these files (workflows/mi_issue_forge/docs/build_docs.py).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from _mi_issue_forge_story import story_entries, template_prompts

from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge.linear_tracker import file_comment
from workflows.mi_issue_forge.tracker import LabelActor

GOLDEN = Path(__file__).parent / "golden" / "mi_issue_forge"
UPDATE = os.environ.get("UPDATE_GOLDEN") == "1"
PRS = [
    {
        "repo": repo,
        "number": number,
        "url": f"https://github.com/{repo}/pull/{number}",
    }
    for number, repo in enumerate(
        ["acme/shop-api", "acme/shop-web", "acme/shop-docs"], 1
    )
]


def comment_templates() -> dict[str, str]:
    token = "task0001abcd:human-1"
    return {
        "file_comment": file_comment("📝 **Plan**", 3, "https://uploads.linear.app/workspace/file"),
        "plan_gate_limit": M.plan_gate_limit(3),
        "sandbox_missing": M.sandbox_missing(),
        "implementation_sandbox_missing": M.implementation_sandbox_missing(),
        "needs_human": M.needs_human(
            M.ci_stuck_title(3), ["acme/shop-api#1: test"], token
        ),
        "security_stuck": M.needs_human(
            M.security_stuck_title(1),
            [
                (
                    "acme/api:src/button.ts:9 [high] label is rendered as HTML\n"
                    "Exploit scenario: a crafted name runs script\nRecommendation: escape the label"
                )
            ],
            token,
        ),
        "risk_invalid": M.risk(
            "high",
            "human",
            False,
            [
                "risk classifier gave no usable answer",
                "Validation error: the answer has no JSON object (a fenced ```json block)",
            ],
        ),
        "technical_failure_multiline": M.needs_human(
            M.technical_failure_title("plan"),
            [M.value_line('request failed\n{"detail":"complete"}')],
            token,
        ),
        "question": M.question(
            ["Which locale should the date use?"], "task0001abcd:input-1"
        ),
        "priority_time_unreadable": M.needs_human(
            M.priority_time_unreadable_title(),
            [
                (
                    "ENG-1: pixi-priority was added by a person, but its time in "
                    'the Linear history is ""'
                )
            ],
            token,
        ),
        "still_waiting": M.still_waiting("task0001abcd:plan-2", "plan"),
        "still_waiting_review": M.still_waiting("task0001abcd:review-2", "review"),
        "no_changes_anywhere": M.needs_human(
            M.agent_blocked_title("impl"),
            M.no_changes_anywhere(
                [
                    {
                        "repo": "acme/shop-api",
                        "summary": "Nothing to change.",
                        "checks": [{"command": "pytest", "result": "fail"}],
                    }
                ]
            ),
            token,
        ),
        "waiting_for_slot": M.waiting_for_slot(2, 1),
        "unverified_label": M.unverified_label(
            "pixi-plan-approved",
            "task0001abcd:plan-2",
            LabelActor(True, False, "Build bot", "2026-01-03"),
        ),
        "unverified_label_missing": M.unverified_label(
            "pixi-plan-approved", "task0001abcd:plan-2", LabelActor(False, False)
        ),
        "unverified_removal": M.unverified_removal(
            "pixi-needs-human",
            "task0001abcd:human-2",
            LabelActor(True, False, "Build bot", "2026-01-03"),
        ),
        "unverified_removal_missing": M.unverified_removal(
            "pixi-needs-human", "task0001abcd:human-2", LabelActor(False, False)
        ),
        "unreachable_repos": M.question(
            M.unreachable_repos(
                [
                    ("acme/shop-cms", "GitHub API 404: Not Found"),
                    (
                        "acme/shop-legacy",
                        "GitHub API 403: Resource not accessible by integration",
                    ),
                ]
            ),
            "task0001abcd:input-1",
        ),
        "comment_request": M.comment_request(
            "pixi-review-changes", "task0001abcd:comment-1"
        ),
        "answer_request": M.answer_request("task0001abcd:comment-1"),
        "rerun_note": M.rerun_note(["acme/shop-api: test"]),
        "stopped_by_skip": M.stopped_by_skip(),
        "stopped_by_stop": M.stopped_by_stop(),
        "status_restored": M.status_restored("Backlog", "In Progress", "Canceled"),
        "still_merging": M.still_merging([PRS[1]], "Done", "In Progress", "Canceled"),
        "triage_restored": M.triage_restored("In Progress"),
        "stop_added_by_app": M.stop_added_by_app("pixi-stop"),
        "stop_author_unreadable": M.stop_author_unreadable(
            "pixi-skip", "RuntimeError: Linear is down"
        ),
        "stop_author_missing": M.stop_author_missing("pixi-skip"),
        "resumed": M.resumed("0190a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b"),
        "superseded_prs": M.superseded_prs(["https://github.com/acme/shop-api/pull/1"]),
        "human_review_switch": M.human_review_switch(),
        "outside_merge": M.outside_merge({**PRS[0], "merged_by_login": "grace"}),
        "merge_refused": M.needs_human(
            M.merge_stuck_title("acme/shop-web", 2, "clean"),
            ["Pull Request is not mergeable", M.merge_state_line(True, "clean")],
            token,
        ),
        "conflict_stuck": M.needs_human(
            M.conflict_stuck_title("acme/shop-api", 1, 3), [], token
        ),
        "changes_not_made": M.changes_not_made(),
        "foreign_push": M.foreign_push(PRS[0]),
        "ui_recordings_video": M.ui_recordings(
            "interaction",
            "https://uploads.linear.app/3f1c/issue-recording.mov",
            {
                "browser_test": "done",
                "summary": "Changed the delivery address in the checkout form and saved it.",
                "recordings": [
                    {
                        "moment": "after",
                        "kind": "video",
                        "url": "https://uploads.linear.app/3f1c/checkout-after.webm",
                        "shows": "the form keeps the new address after saving",
                    }
                ],
                "missing": [],
            },
        ),
        "review_gate_missing_ui": M.review_gate(
            [PRS[1]],
            "task0001abcd:review-1",
            missing_ui=[
                "the after recording (the recorder MCP did not start in the sandbox)"
            ],
        ),
        "review_gate_merged": M.review_gate(
            [PRS[1]], "task0001abcd:review-1", merged=[PRS[0]]
        ),
        "done_mixed": M.done(
            [
                {**PRS[0], "merged_by": "auto"},
                {**PRS[1], "merged_by": "human"},
                {**PRS[2], "merged_by": "outside", "merged_by_login": "lin"},
            ],
            summary="Show the delivery estimate on the order page.",
            level="low",
            approved_by="Ada",
            auto_merged=True,
            sampled=False,
        ),
        "provider_failure": M.needs_human(
            M.provider_failure_title("impl"),
            [
                M.provider_failure_reason("the usage limit was reached", 1_780_000_000),
                (
                    "ContextRequestError: agent turn e1 for thread t1 ended with "
                    "session.execution_failed: Claude AI usage limit reached|1780000000"
                ),
            ],
            token,
        ),
        "push_mismatch": M.needs_human(
            M.agent_blocked_title("impl"),
            [M.push_mismatch("acme/shop-api", "mi-issue-forge/ber-1042-task0001")],
            token,
        ),
        "label_missing": M.needs_human(
            M.label_missing_title("pixi-working", "ENG"),
            [
                "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name"
            ],
            token,
        ),
        "needs_human_label_missing": M.needs_human_label_missing(
            M.label_missing_title("pixi-working", "ENG"),
            [
                "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name"
            ],
            "ENG",
            token,
        ),
        "label_missing_notice": M.label_missing_notice(
            "pixi-working",
            "ENG",
            "MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name",
        ),
    }


def expected_files() -> dict[str, str]:
    files: dict[str, str] = {}
    index = []
    for n, entry in enumerate(story_entries(), 1):
        suffix = {"comment": "md", "prompt": "txt", "answer": "txt"}[entry["kind"]]
        name = (
            f"story/{n:02d}-{entry['kind']}-{entry['name'].replace('.', '-')}.{suffix}"
        )
        files[name] = entry["text"]
        index.append({"file": name, "kind": entry["kind"], "step": entry["name"]})
    files["story/index.json"] = json.dumps(index, indent=2) + "\n"
    for role, text in template_prompts().items():
        files[f"prompts/{role}.txt"] = text
    for name, text in comment_templates().items():
        files[f"comments/{name}.md"] = text
    return files


def test_golden_files_match_the_code():
    files = expected_files()
    if UPDATE:
        for old in GOLDEN.rglob("*"):
            if old.is_file():
                old.unlink()
        for name, text in files.items():
            path = GOLDEN / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    on_disk = {
        str(p.relative_to(GOLDEN)): p.read_text(encoding="utf-8")
        for p in GOLDEN.rglob("*")
        if p.is_file()
    }
    assert sorted(on_disk) == sorted(files), "golden files added or missing"
    for name, text in files.items():
        assert on_disk[name] == text, f"{name} changed; regenerate with UPDATE_GOLDEN=1"
