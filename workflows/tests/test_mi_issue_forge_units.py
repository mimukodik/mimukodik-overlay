"""Unit tests for the mi-issue-forge building blocks."""

from __future__ import annotations

import json

import httpx
import pytest
from _mi_issue_forge_fakes import STATUS_ENV

from workflows.mi_issue_forge import events, labels
from workflows.mi_issue_forge import messages as M
from workflows.mi_issue_forge import workflow as forge_workflow
from workflows.mi_issue_forge.agent_output import extract_json_object, final_json_kind
from workflows.mi_issue_forge.ci import evaluate_ci
from workflows.mi_issue_forge.config import (
    DEFAULT_HIGH_RISK_PATTERNS,
    ConfigError,
    ForgeConfig,
    load_config,
)
from workflows.mi_issue_forge.github import GitHubClient, GitHubError, split_repo
from workflows.mi_issue_forge.labels import LABEL_SPECS
from workflows.mi_issue_forge.linear_tracker import (
    LinearHttpClient,
    LinearTracker,
    LinearTrackerError,
)
from workflows.mi_issue_forge.prompts import MAX_REPAIR_ANSWER_CHARS, repair_prompt
from workflows.mi_issue_forge.risk import (
    decide,
    hard_rule_reasons,
    is_sampled,
    max_level,
)
from workflows.mi_issue_forge.tracker import MissingLabelError, TrackerIssue

# ----------------------------------------------------------------------------- CI


def run(name, status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion}


def test_ci_success_failure_pending_and_none():
    assert evaluate_ci([run("a"), run("b")], []).state == "success"
    failed = evaluate_ci([run("a"), run("b", conclusion="failure")], [])
    assert failed.state == "failure" and failed.failing == ("b",)
    pending = evaluate_ci([run("a", status="queued", conclusion="")], [])
    assert pending.state == "pending" and pending.pending == ("a",)
    assert evaluate_ci([], []).state == "none"


def test_ci_waits_for_every_check_before_failing():
    result = evaluate_ci(
        [run("a", conclusion="failure"), run("b", status="in_progress")], []
    )
    assert result.state == "pending"
    assert result.failing == ("a",)


def test_ci_counts_commit_statuses_and_ignores_skip_marked_checks():
    assert (
        evaluate_ci([], [{"context": "ci/lint", "state": "error"}]).state == "failure"
    )
    assert (
        evaluate_ci([], [{"context": "ci/lint", "state": "pending"}]).state == "pending"
    )
    only_skipped = evaluate_ci([run("rules (centaur-skip)", conclusion="failure")], [])
    assert only_skipped.state == "none"
    assert (
        evaluate_ci(
            [run("a", conclusion="neutral"), run("b", conclusion="skipped")], []
        ).state
        == "success"
    )


def test_ci_result_round_trips():
    result = evaluate_ci([run("b", conclusion="timed_out")], [])
    assert type(result).from_dict(json.loads(json.dumps(result.to_dict()))) == result


# --------------------------------------------------------------------------- risk


def files(*paths, lines=2):
    return [
        {"repo": "acme/api", "filename": p, "additions": lines, "deletions": 0}
        for p in paths
    ]


@pytest.mark.parametrize(
    "path",
    [
        "src/auth/session.ts",
        "billing/invoice.py",
        "db/migrations/0042_users.sql",
        "infra/main.tf",
        "deploy/helm/values.yaml",
        "Dockerfile",
        ".github/workflows/ci.yml",
        "package.json",
        "web/package.json",
        "pnpm-lock.yaml",
        "services/api/pyproject.toml",
        "Cargo.lock",
        "go.mod",
        "config/.env.production",
    ],
)
def test_sensitive_paths_are_high_risk(path):
    reasons = hard_rule_reasons(
        files(path),
        patterns=DEFAULT_HIGH_RISK_PATTERNS,
        max_changed_lines=400,
        max_changed_files=15,
    )
    assert reasons and path in reasons[0]


@pytest.mark.parametrize(
    "path", ["src/components/button.tsx", "README.md", "src/clock.ts", "docs/blocks.md"]
)
def test_ordinary_paths_are_not_high_risk(path):
    assert not hard_rule_reasons(
        files(path),
        patterns=DEFAULT_HIGH_RISK_PATTERNS,
        max_changed_lines=400,
        max_changed_files=15,
    )


def test_size_limits_force_high_risk():
    big = hard_rule_reasons(
        files("a.ts", lines=401),
        patterns=(),
        max_changed_lines=400,
        max_changed_files=15,
    )
    assert "401 changed lines" in big[0]
    many = hard_rule_reasons(
        files(*[f"f{i}.ts" for i in range(16)]),
        patterns=(),
        max_changed_lines=400,
        max_changed_files=15,
    )
    assert "16 changed files" in many[0]


def test_renamed_file_is_checked_by_its_old_path():
    rows = [
        {
            "filename": "src/x.ts",
            "previous_filename": "src/auth/x.ts",
            "additions": 1,
            "deletions": 1,
        }
    ]
    assert hard_rule_reasons(
        rows,
        patterns=DEFAULT_HIGH_RISK_PATTERNS,
        max_changed_lines=400,
        max_changed_files=15,
    )


def _classifier(level="low", confidence=9, category="local_fix", files=None):
    files = files if files is not None else [("acme/api", "src/button.ts")]
    return {
        "level": level,
        "confidence": confidence,
        "changes": [
            {"repo": r, "file": f, "category": category, "reason": "small"}
            for r, f in files
        ],
        "risk_signals": [],
        "reasons": ["tiny local change"],
    }


def _decide(**overrides):
    args = {
        "hard_reasons": [],
        "classifier": _classifier(),
        "changed_files": [("acme/api", "src/button.ts")],
        "previous_level": None,
        "skipped_correctness": [],
        "conflict_resolved": False,
        "human_review_requested": False,
        "auto_merge_enabled": True,
    }
    args.update(overrides)
    return decide(**args)


def test_decide_classifier_can_only_raise_the_level():
    d = _decide(hard_reasons=["sensitive"])
    assert (d.level, d.route) == ("high", "human")
    d = _decide(classifier=_classifier("medium"))
    assert (d.level, d.route) == ("medium", "human")


def test_decide_low_routes_auto_only_when_enabled_and_eligible():
    assert _decide().route == "auto"
    shadow = _decide(auto_merge_enabled=False)
    assert (shadow.route, shadow.shadow) == ("human", True)
    forced = _decide(human_review_requested=True)
    assert (forced.route, forced.shadow) == ("human", False)
    assert forced.reasons[-1] == "human review requested with pixi-human-review"


def test_decide_low_needs_safe_categories_and_confidence_8():
    unsure = _decide(classifier=_classifier(confidence=7))
    assert unsure.level == "medium"
    assert "classifier confidence 7/10 is below 8 for low" in unsure.reasons
    other = _decide(classifier=_classifier(category="other"))
    assert other.level == "medium"
    assert "acme/api:src/button.ts is not in a safe category (other)" in other.reasons
    missing = _decide(
        changed_files=[("acme/api", "src/button.ts"), ("acme/api", "x.ts")]
    )
    assert missing.level == "medium"
    assert "acme/api:x.ts has no category" in missing.reasons
    assert _decide(classifier=_classifier(confidence=8)).level == "low"


def test_decide_level_never_goes_down_during_a_run():
    d = _decide(previous_level="medium")
    assert (d.level, d.route) == ("medium", "human")
    assert (
        "the risk level cannot go down during a run (it was medium before)" in d.reasons
    )
    assert _decide(previous_level="low").level == "low"


def test_decide_skipped_correctness_and_conflicts_rule_out_auto_merge():
    skipped = _decide(skipped_correctness=["acme/api:a.ts off by one (out of diff)"])
    assert (skipped.level, skipped.route, skipped.shadow) == ("low", "human", False)
    assert (
        "a correctness finding was skipped: acme/api:a.ts off by one (out of diff)"
        in (skipped.reasons)
    )
    conflict = _decide(conflict_resolved=True)
    assert (conflict.level, conflict.route) == ("low", "human")


def test_decide_without_classifier_answer_is_high():
    d = _decide(classifier=None)
    assert d.level == "high"
    assert "risk classifier gave no usable answer" in d.reasons


def test_decide_lists_risk_signals():
    c = _classifier("medium")
    c["risk_signals"] = ["touches the session cookie"]
    assert "risk signal: touches the session cookie" in _decide(classifier=c).reasons


def test_sampling_is_deterministic_and_respects_the_rate():
    assert is_sampled("x", 1.0) and not is_sampled("x", 0.0)
    assert is_sampled("issue-7", 0.1) == is_sampled("issue-7", 0.1)
    hits = sum(is_sampled(f"issue-{i}", 0.1) for i in range(2000))
    assert 120 < hits < 280
    assert max_level("low", "high", "medium") == "high"


# ------------------------------------------------------------------- agent output


def test_extract_json_prefers_the_last_fenced_block():
    text = 'plan ```json\n{"a": 1}\n``` more ```json\n{"a": 2}\n```'
    assert extract_json_object(text) == {"a": 2}


def test_extract_json_falls_back_to_a_bare_object_and_rejects_garbage():
    assert extract_json_object('Result: {"level": "low", "reasons": []} thanks') == {
        "level": "low",
        "reasons": [],
    }
    assert extract_json_object("no json here") is None
    assert extract_json_object("```json\n[1, 2]\n```") is None
    assert extract_json_object("") is None
    assert extract_json_object('```json\n{broken\n```\nthen {"b": 1} and [2]') == {
        "b": 1
    }


def test_a_broken_final_array_still_counts_as_an_array():
    element = '{"file": "a.ts", "line": 3, "summary": "missing await"}'
    unclosed = f"Findings:\n```json\n[{element}, {{broken}}]\n"
    bad_element = f"Findings:\n```json\n[{element}, {{broken}}]\n```"
    assert final_json_kind(unclosed) == "array"
    assert final_json_kind(bad_element) == "array"
    # An unclosed block after a closed one decides, too.
    assert (
        final_json_kind(f'```json\n{{"a": 1}}\n```\nand\n```json\n[{element},')
        == "array"
    )
    # A broken final object still falls back to an earlier block that parses.
    assert final_json_kind("```json\n[1]\n```\n```json\n{broken\n```") == "array"


def test_a_broken_final_array_without_a_fence_counts_as_an_array():
    element = '{"file": "a.ts", "line": 3, "summary": "missing await"}'
    broken = f"Findings:\n[{element}, {{broken}}]"
    assert final_json_kind(broken) == "array"
    # A valid unfenced final array is still an array.
    assert final_json_kind(f"Findings:\n[{element}]") == "array"
    # A valid unfenced final object is still an object.
    assert final_json_kind('Findings:\n{"file": "a.ts"}') == "object"
    # Text after the closing bracket means the answer does not end with it.
    assert final_json_kind(f"Findings:\n[{element}] thanks") is None
    assert final_json_kind("Findings:\n[broken]\n\nthanks") is None


def test_a_bracketed_prose_line_at_the_end_is_not_a_broken_array():
    assert (
        final_json_kind("Done.\n[1] first reference\nSee also the notes [here]") is None
    )


def test_a_valid_object_before_a_bracketed_prose_line_is_still_an_object():
    text = '{"status":"ok"}\n[done]'
    assert final_json_kind(text) is None
    assert extract_json_object(text) == {"status": "ok"}


DEEP = '{"a": ' + "[" * 10000 + "]" * 10000 + "}"


def test_deeply_nested_json_is_no_answer_instead_of_an_exception():
    for text in (f"```json\n{DEEP}\n```", DEEP, f'{DEEP} and {{"b": 1}}'):
        assert final_json_kind(text) is None
    # Brackets that close again count only while open.
    assert final_json_kind("]]] " + "[1] " * 200 + '{"b": 1}') == "object"
    assert extract_json_object(f"```json\n{DEEP}\n```") is None
    assert extract_json_object(DEEP) is None
    assert extract_json_object(f'{DEEP} then {{"b": 1}}') == {"b": 1}
    # The skipped structure ends at its own closing bracket, not at one in a string.
    tricky = '{"s": "x \\" ] }", "a": ' + "[" * 10000 + "]" * 10000 + "}"
    assert extract_json_object(f'{tricky} then {{"b": 1}}') == {"b": 1}
    assert extract_json_object('{"a": ' + "[" * 10000) is None


def test_final_json_kind_reports_what_the_answer_ends_with():
    assert final_json_kind('Findings:\n```json\n[{"file": "a.py"}]\n```') == "array"
    assert final_json_kind('Findings:\n[{"file": "a.py"}, {"file": "b.py"}]') == "array"
    assert (
        final_json_kind('```json\n[1]\n```\nthen\n```json\n{"a": 1}\n```') == "object"
    )
    assert final_json_kind('[1, 2] and then {"a": 1}') == "object"
    assert final_json_kind('```json\n{"a": 1}\n```\n```json\n{broken\n```') == "object"
    assert final_json_kind("no json here") is None
    assert final_json_kind("see {broken") is None
    assert final_json_kind('{"a": 1} and some words after it') is None
    assert final_json_kind("") is None


# ------------------------------------------------------------------------- config


def test_config_defaults_match_the_agreed_setup():
    cfg = load_config(STATUS_ENV)
    assert (cfg.harness, cfg.model) == ("codex", "gpt-6.1-sol")
    assert {
        r: cfg.effort(r) for r in ("planner", "plan_check", "implement", "review")
    } == {
        "planner": "high",
        "plan_check": "high",
        "implement": "high",
        "review": "high",
    }
    assert {r: cfg.effort(r) for r in ("ci_fix", "conflict", "risk")} == {
        "ci_fix": "medium",
        "conflict": "medium",
        "risk": "medium",
    }
    assert cfg.auto_merge_enabled is False
    assert cfg.merge_method == "merge"
    assert (
        cfg.agent_committer_email
        == "347982630+mi-issue-forge[bot]@users.noreply.github.com"
    )
    assert cfg.branch_prefix == "mi-issue-forge/"
    assert cfg.grace_seconds == 600 and cfg.plan_max_rounds == 2
    assert cfg.plan_max_gates == 3
    assert cfg.sample_rate == pytest.approx(0.10)
    assert (cfg.max_changed_lines, cfg.max_changed_files) == (400, 15)
    assert cfg.security_fix_max_rounds == 2
    assert cfg.effort("re_planner") == "high" and cfg.effort("security_fix") == "high"
    assert cfg.effort("unknown-role") == "medium"
    assert (cfg.regular_slots, cfg.extra_slots) == (2, 1)


def test_config_slot_settings():
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_REGULAR_SLOTS": "4",
            "MI_ISSUE_FORGE_EXTRA_SLOTS": "0",
        }
    )
    assert (cfg.regular_slots, cfg.extra_slots) == (4, 0)
    for name, value in (("MI_ISSUE_FORGE_REGULAR_SLOTS", "0"),):
        with pytest.raises(ConfigError):
            load_config({**STATUS_ENV, name: value})


@pytest.mark.parametrize("value", [1, 2])
def test_config_plan_gate_limit(value):
    cfg = load_config({**STATUS_ENV, "MI_ISSUE_FORGE_PLAN_MAX_GATES": str(value)})
    assert cfg.plan_max_gates == value
    with pytest.raises(ConfigError):
        load_config({**STATUS_ENV, "MI_ISSUE_FORGE_PLAN_MAX_GATES": "0"})


def test_config_overrides_and_validation():
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_EFFORT_RISK": "high",
            "MI_ISSUE_FORGE_EXTRA_HIGH_RISK_PATTERNS": "*/payments-v2/*",
            "MI_ISSUE_FORGE_SAMPLE_RATE": "0.5",
            "MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "yes",
            "MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL": "Bot@Example.com",
        }
    )
    assert cfg.agent_committer_email == "bot@example.com"
    assert cfg.auto_merge_enabled and cfg.effort("risk") == "high"
    assert cfg.sample_rate == pytest.approx(0.5)
    assert (
        load_config(
            {**STATUS_ENV, "MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "off"}
        ).auto_merge_enabled
        is False
    )
    assert "*/payments-v2/*" in cfg.high_risk_patterns
    assert load_config(
        {**STATUS_ENV, "MI_ISSUE_FORGE_HIGH_RISK_PATTERNS": "a/*,B/*"}
    ).high_risk_patterns == (
        "a/*",
        "b/*",
    )
    for env, message in (
        (
            {"MI_ISSUE_FORGE_SAMPLE_RATE": "2"},
            "invalid MI_ISSUE_FORGE_SAMPLE_RATE: '2' is not between 0 and 1",
        ),
        (
            {"MI_ISSUE_FORGE_MERGE_METHOD": "fast"},
            "invalid MI_ISSUE_FORGE_MERGE_METHOD: 'fast' is not merge, squash or rebase",
        ),
        (
            {"MI_ISSUE_FORGE_GRACE_SECONDS": "x"},
            "invalid MI_ISSUE_FORGE_GRACE_SECONDS: 'x' is not an integer",
        ),
        (
            {"MI_ISSUE_FORGE_AUTO_MERGE_ENABLED": "maybe"},
            "invalid MI_ISSUE_FORGE_AUTO_MERGE_ENABLED: 'maybe' is not a boolean",
        ),
        (
            {"MI_ISSUE_FORGE_SAMPLE_RATE": "lots"},
            "invalid MI_ISSUE_FORGE_SAMPLE_RATE: 'lots' is not a number",
        ),
        (
            {"MI_ISSUE_FORGE_PLAN_MAX_ROUNDS": "0"},
            "invalid MI_ISSUE_FORGE_PLAN_MAX_ROUNDS: '0' is less than 1",
        ),
    ):
        with pytest.raises(ConfigError) as exc:
            load_config({**STATUS_ENV, **env})
        assert str(exc.value) == message
        ((name, value),) = env.items()
        assert (exc.value.setting, exc.value.value) == (name, value)
        assert isinstance(exc.value, ValueError)


def test_config_skill_and_system_prompt_settings():
    cfg = load_config(STATUS_ENV)
    assert cfg.skills_off == ()
    assert cfg.skills_mode == "merge"
    assert cfg.system_prompt_paths == ()
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_HARNESS": "claudecode",
            "MI_ISSUE_FORGE_SKILLS_OFF": " berek-delivery , , ux-verification ",
            "MI_ISSUE_FORGE_SKILLS_MODE": "replace",
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "/srv/sandbox/prompt.md",
        }
    )
    assert cfg.skills_off == ("berek-delivery", "ux-verification")
    assert cfg.skills_mode == "replace"
    assert cfg.system_prompt_paths == ("/srv/sandbox/prompt.md",)
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_HARNESS": "claudecode",
            "MI_ISSUE_FORGE_SKILLS_OFF": "a,b",
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "/a.md, /b.md",
        }
    )
    assert cfg.skills_off == ("a", "b")
    assert cfg.system_prompt_paths == ("/a.md", "/b.md")


def test_config_rejects_invalid_skill_and_system_prompt_settings():
    for env, message in (
        (
            {"MI_ISSUE_FORGE_SKILLS_MODE": "off"},
            "invalid MI_ISSUE_FORGE_SKILLS_MODE: 'off' is not merge or replace",
        ),
        (
            {"MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "sandbox/prompt.md"},
            (
                "invalid MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS: "
                "'sandbox/prompt.md' is not an absolute path"
            ),
        ),
        # The platform rejects these entries in every agent turn, so the
        # config step must already fail on them.
        (
            {"MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "/srv/../etc/prompt.md"},
            (
                "invalid MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS: "
                '\'/srv/../etc/prompt.md\' contains ".." or ":"'
            ),
        ),
        (
            {"MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "/srv/a.md:/srv/b.md"},
            (
                "invalid MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS: "
                '\'/srv/a.md:/srv/b.md\' contains ".." or ":"'
            ),
        ),
    ):
        with pytest.raises(ConfigError) as exc:
            load_config({**STATUS_ENV, **env})
        assert str(exc.value) == message
        ((name, value),) = env.items()
        assert (exc.value.setting, exc.value.value) == (name, value)
        assert isinstance(exc.value, ValueError)


def test_config_rejects_settings_over_the_platforms_sandbox_limits():
    # The platform (api-rs) takes at most 256 disabled skills, a skill name of
    # at most 128 bytes, at most 32 system prompt paths and a path of at most
    # 1024 bytes; a setting over one fails the configuration step, so no
    # agent turn ever starts with it.
    long_name = "a" * 129
    long_path = "/" + "a" * 1024
    for env, setting, value, reason in (
        (
            {"MI_ISSUE_FORGE_SKILLS_OFF": ",".join(f"s{i}" for i in range(257))},
            "MI_ISSUE_FORGE_SKILLS_OFF",
            "257",
            "is more than the platform's 256 skills",
        ),
        (
            {"MI_ISSUE_FORGE_SKILLS_OFF": long_name},
            "MI_ISSUE_FORGE_SKILLS_OFF",
            long_name,
            "has a name longer than the platform's 128 bytes",
        ),
        (
            {
                "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": ",".join(
                    f"/p{i}.md" for i in range(33)
                )
            },
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
            "33",
            "is more than the platform's 32 paths",
        ),
        (
            {"MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": long_path},
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS",
            long_path,
            "has a path longer than the platform's 1024 bytes",
        ),
    ):
        with pytest.raises(ConfigError) as exc:
            load_config({**STATUS_ENV, **env})
        assert str(exc.value) == f"invalid {setting}: {value!r} {reason}"
        assert (exc.value.setting, exc.value.value) == (setting, value)


def test_config_counts_each_disabled_skill_once():
    # The engine sends the skills as a map by name, so a name listed twice is
    # one skill for the platform's limit.
    names = [f"s{i}" for i in range(256)]
    cfg = load_config(
        {**STATUS_ENV, "MI_ISSUE_FORGE_SKILLS_OFF": ",".join(names + names[:60])}
    )
    assert len(cfg.skills_off) == 316
    assert set(cfg.skills_off) == set(names)
    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                **STATUS_ENV,
                "MI_ISSUE_FORGE_SKILLS_OFF": ",".join(names + ["s256"] + names[:60]),
            }
        )
    assert exc.value.value == "257"


def test_config_accepts_settings_at_the_platforms_sandbox_limits():
    at_most = "/" + "a" * 1023
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_SKILLS_OFF": ",".join(f"s{i}" for i in range(256)),
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": ",".join([at_most] * 32),
        }
    )
    assert len(cfg.skills_off) == 256
    assert (cfg.skills_off[0], cfg.skills_off[-1]) == ("s0", "s255")
    assert len(cfg.system_prompt_paths) == 32
    assert len(cfg.system_prompt_paths[0].encode()) == 1024
    cfg = load_config({**STATUS_ENV, "MI_ISSUE_FORGE_SKILLS_OFF": "a" * 128})
    assert cfg.skills_off == ("a" * 128,)


def test_config_takes_skills_off_with_every_harness():
    # The platform applies skills switched off to every harness: Claude Code
    # through its skill overrides, the others by leaving the skill folders out
    # of the sandbox.
    for harness in ("", "codex", "amp", "claudecode"):
        env = {"MI_ISSUE_FORGE_SKILLS_OFF": "berek-delivery, ux-verification"}
        if harness:
            env["MI_ISSUE_FORGE_HARNESS"] = harness
        cfg = load_config({**STATUS_ENV, **env})
        assert (cfg.harness, cfg.skills_off) == (
            harness or "codex",
            ("berek-delivery", "ux-verification"),
        )
    cfg = load_config({**STATUS_ENV, "MI_ISSUE_FORGE_SKILLS_MODE": "replace"})
    assert (cfg.harness, cfg.skills_off) == ("codex", ())


# ------------------------------------------------------------------------- events


def test_marker_and_correlation_formats():
    token = events.gate_token(events.run_tag("Task-0001-ABCD-ffff"), "plan", 3)
    assert token == "task0001abcd:plan-3"
    assert events.token_kind(token) == "plan"
    assert events.marker_line(token) == "`mi-issue-forge-gate:task0001abcd:plan-3`"
    assert (
        events.correlation_id("linear", "uuid", token)
        == "mi-issue-forge:linear:uuid:task0001abcd:plan-3"
    )
    assert (
        events.latest_marker(
            [
                "plan\n\n`mi-issue-forge-gate:r1:plan-1`",
                "hello",
                "body\n\n`mi-issue-forge-gate:r1:review-2`\n",
            ]
        )
        == "r1:review-2"
    )
    # A quoted or mid-text marker does not count.
    assert (
        events.latest_marker(
            [
                "`mi-issue-forge-gate:r1:plan-1`",
                "> `mi-issue-forge-gate:r0:input-9`",
                "x `mi-issue-forge-gate:r0:x-1` y",
            ]
        )
        == "r1:plan-1"
    )
    assert events.latest_marker(["nothing"]) is None
    assert events.latest_run(
        ["a\n\n`mi-issue-forge-run:run-1`", "b", "c\n`mi-issue-forge-run:run-2`"]
    ) == ("run-2")
    assert events.latest_run(["> `mi-issue-forge-run:run-9`"]) is None
    with pytest.raises(ValueError):
        events.gate_token("r1", "other", 1)


def test_transition_rules_match_the_gates():
    assert events.transition_opens_gate("plan", {labels.PLAN_APPROVED}, set())
    assert not events.transition_opens_gate("plan", {labels.REVIEW_APPROVED}, set())
    assert events.transition_opens_gate("review", {labels.REVIEW_CHANGES}, set())
    assert events.transition_opens_gate("input", set(), {labels.NEEDS_INPUT})
    assert not events.transition_opens_gate("input", {labels.NEEDS_INPUT}, set())
    assert events.transition_opens_gate("human", set(), {labels.NEEDS_HUMAN})
    assert events.transition_opens_gate("review", {labels.SKIP}, set())
    assert not events.transition_opens_gate("comment", {labels.PLAN_APPROVED}, set())
    assert events.transition_opens_gate("comment", {labels.SKIP}, set())
    # Adding pixi-stop opens every gate kind, so a waiting gate notices it at
    # once; removing either stop label opens the stop gate.
    for kind in ("plan", "review", "input", "human", "comment", "stop"):
        assert events.transition_opens_gate(kind, {labels.STOP}, set())
    assert events.transition_opens_gate("stop", set(), {labels.STOP})
    assert events.transition_opens_gate("stop", set(), {labels.SKIP})
    assert not events.transition_opens_gate("plan", set(), {labels.STOP})


def test_a_new_run_keeps_the_labels_a_person_put_on():
    # A new run removes what an earlier run left, never a person's labels.
    from workflows.mi_issue_forge.engine import STALE_LABELS

    for name in (labels.SKIP, labels.STOP, labels.PRIORITY, labels.HUMAN_REVIEW):
        assert name not in STALE_LABELS
    assert labels.WORKING in STALE_LABELS


def test_every_label_has_a_spec_and_a_pixi_prefix():
    assert set(LABEL_SPECS) == labels.HUMAN_LABELS | labels.BOT_LABELS
    assert all(name.startswith("pixi-") for name in LABEL_SPECS)


# --------------------------------------------------------------------- Linear adapter


class FakeGraphQL:
    def __init__(self, handlers):
        self.handlers = handlers
        self.calls = []

    def execute(self, query, variables=None):
        op = query.split("(")[0].split()[-1]
        self.calls.append((op, variables))
        handler = self.handlers[op]
        return handler(variables) if callable(handler) else handler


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
LABELS = {
    "issueLabels": {
        "nodes": [
            {"id": "ws-skip", "name": "pixi-skip", "team": None},
            {"id": "team-ready", "name": "pixi-plan-ready", "team": {"id": "team-1"}},
            {"id": "other-ready", "name": "pixi-plan-ready", "team": {"id": "team-2"}},
            {"id": "ws-ready", "name": "pixi-plan-ready", "team": None},
        ]
    }
}
OK = {"success": True}


def test_linear_get_issue_maps_state_type_and_labels():
    gql = FakeGraphQL(
        {
            "ForgeIssue": {
                "issue": {
                    "id": "i1",
                    "identifier": "ENG-1",
                    "title": "T",
                    "description": "D",
                    "url": "u",
                    "team": {"id": "team-1", "key": "ENG"},
                    "state": {"id": "s", "name": "Triage", "type": "triage"},
                    "labels": {"nodes": [{"id": "l", "name": "pixi-skip"}]},
                }
            }
        }
    )
    issue = LinearTracker(gql).get_issue("i1")
    assert (issue.key, issue.status_kind, issue.labels) == (
        "ENG-1",
        "triage",
        ("pixi-skip",),
    )
    with pytest.raises(LinearTrackerError):
        LinearTracker(FakeGraphQL({"ForgeIssue": {"issue": None}})).get_issue("x")


def test_linear_labels_prefer_team_scope_then_workspace():
    gql = FakeGraphQL({"ForgeLabels": LABELS, "ForgeAddLabel": {"issueAddLabel": OK}})
    tracker = LinearTracker(gql)
    tracker.add_label(ISSUE, "pixi-plan-ready")
    tracker.add_label(ISSUE, "pixi-skip")
    assert [v["labelId"] for op, v in gql.calls if op == "ForgeAddLabel"] == [
        "team-ready",
        "ws-skip",
    ]
    with pytest.raises(MissingLabelError):
        tracker.add_label(ISSUE, "pixi-unknown")


def test_linear_remove_missing_label_refreshes_then_raises():
    gql = FakeGraphQL({"ForgeLabels": {"issueLabels": {"nodes": []}}})
    with pytest.raises(MissingLabelError):
        LinearTracker(gql).remove_label(ISSUE, "pixi-plan-ready")
    assert [op for op, _ in gql.calls] == ["ForgeLabels", "ForgeLabels"]


def test_linear_set_status_uses_exact_named_state():
    states = {
        "team": {
            "states": {
                "nodes": [
                    {
                        "id": "s-review",
                        "name": "In Review",
                        "type": "started",
                        "position": 4,
                    },
                    {
                        "id": "s-prog",
                        "name": "In Progress",
                        "type": "started",
                        "position": 3,
                    },
                    {
                        "id": "s-done",
                        "name": "Done",
                        "type": "completed",
                        "position": 6,
                    },
                ]
            }
        }
    }
    gql = FakeGraphQL(
        {"ForgeTeamStates": states, "ForgeIssueState": {"issueUpdate": OK}}
    )
    tracker = LinearTracker(gql)
    assert tracker.set_status(ISSUE, "In Progress") == "In Progress"
    assert tracker.set_status(ISSUE, "Done") == "Done"
    assert [v["stateId"] for op, v in gql.calls if op == "ForgeIssueState"] == [
        "s-prog",
        "s-done",
    ]


def history(*nodes):
    return {"viewer": {"id": "me"}, "issue": {"history": {"nodes": list(nodes)}}}


@pytest.mark.parametrize(
    "node,human",
    [
        (
            {
                "createdAt": "2",
                "addedLabelIds": ["team-ready"],
                "actor": {"id": "u1", "name": "Ada"},
            },
            True,
        ),
        (
            {
                "createdAt": "2",
                "addedLabelIds": ["team-ready"],
                "actor": {"id": "me", "name": "Pixi"},
            },
            False,
        ),
        (
            {
                "createdAt": "2",
                "addedLabelIds": ["team-ready"],
                "actor": {"id": "u2", "app": True},
            },
            False,
        ),
        (
            {
                "createdAt": "2",
                "addedLabelIds": ["team-ready"],
                "actor": None,
                "botActor": {"name": "x"},
            },
            False,
        ),
    ],
)
def test_linear_label_actor_distinguishes_people_from_integrations(node, human):
    gql = FakeGraphQL({"ForgeLabels": LABELS, "ForgeLabelHistory": history(node)})
    actor = LinearTracker(gql).label_actor(ISSUE, "pixi-plan-ready")
    assert actor.added and actor.by_human is human


def test_linear_label_actor_uses_the_newest_addition():
    gql = FakeGraphQL(
        {
            "ForgeLabels": LABELS,
            "ForgeLabelHistory": history(
                {
                    "createdAt": "2026-01-02",
                    "addedLabelIds": ["team-ready"],
                    "actor": {"id": "me"},
                },
                {
                    "createdAt": "2026-01-01",
                    "addedLabelIds": ["team-ready"],
                    "actor": {"id": "u1", "name": "Ada"},
                },
            ),
        }
    )
    assert LinearTracker(gql).label_actor(ISSUE, "pixi-plan-ready").by_human is False


def test_linear_label_actor_reads_removals_separately():
    gql = FakeGraphQL(
        {
            "ForgeLabels": LABELS,
            "ForgeLabelHistory": history(
                {
                    "createdAt": "2026-01-03",
                    "removedLabelIds": ["team-ready"],
                    "actor": {"id": "u1", "name": "Ada"},
                },
                {
                    "createdAt": "2026-01-02",
                    "addedLabelIds": ["team-ready"],
                    "actor": {"id": "me"},
                },
                {
                    "createdAt": "2026-01-01",
                    "removedLabelIds": ["team-ready"],
                    "actor": {"id": "me"},
                },
            ),
        }
    )
    tracker = LinearTracker(gql)
    removal = tracker.label_actor(ISSUE, "pixi-plan-ready", removed=True)
    assert (removal.added, removal.by_human, removal.actor_name) == (True, True, "Ada")
    assert tracker.label_actor(ISSUE, "pixi-plan-ready").by_human is False


def test_linear_comments_are_sorted_and_flag_workflow_authors():
    gql = FakeGraphQL(
        {
            "ForgeComments": {
                "viewer": {"id": "me"},
                "issue": {
                    "comments": {
                        "nodes": [
                            {
                                "id": "2",
                                "body": "b",
                                "createdAt": "2026-01-02",
                                "user": {"id": "u1", "name": "Ada"},
                            },
                            {
                                "id": "1",
                                "body": "a",
                                "createdAt": "2026-01-01",
                                "user": {"id": "me", "name": "Pixi"},
                            },
                            {
                                "id": "3",
                                "body": "c",
                                "createdAt": "2026-01-03",
                                "user": None,
                                "botActor": {"name": "GitHub"},
                            },
                        ]
                    }
                },
            }
        }
    )
    comments = LinearTracker(gql).list_comments(ISSUE)
    assert [(c.id, c.from_workflow) for c in comments] == [
        ("1", True),
        ("2", False),
        ("3", True),
    ]


# ----------------------------------------------------------------------- GitHub client


def github(handler):
    return GitHubClient(
        token="t",
        http_client=httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(handler)
        ),
    )


def test_github_create_pull_reuses_an_open_pull_request():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 7,
                        "html_url": "u",
                        "head": {"ref": "pixi/eng-1", "sha": "s"},
                        "base": {"ref": "main"},
                    }
                ],
            )
        raise AssertionError("must not create")

    pr = github(handler).create_pull(
        "acme/api", head="pixi/eng-1", base="main", title="t", body="b"
    )
    assert pr["number"] == 7 and seen == [("GET", "/repos/acme/api/pulls")]


def test_github_any_pull_exists_asks_for_every_state():
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        head = request.url.params["head"]
        if head.endswith(":none"):
            return httpx.Response(200, json=[])
        if head.endswith(":odd"):
            return httpx.Response(200, json={"message": "unexpected"})
        return httpx.Response(200, json=[{"number": 7}])

    client = github(handler)
    assert client.any_pull_exists("acme/api", "pixi/eng-1-abc") is True
    assert client.any_pull_exists("acme/api", "none") is False
    assert client.any_pull_exists("acme/api", "odd") is False
    assert seen[0] == {
        "head": "acme:pixi/eng-1-abc",
        "state": "all",
        "per_page": "1",
    }


def test_github_merge_handles_moved_head_and_not_mergeable():
    def handler(request):
        body = json.loads(request.content)
        assert body["merge_method"] == "merge" and body["sha"] == "abc"
        return httpx.Response(409, json={"message": "Head branch was modified"})

    result = github(handler).merge_pull(
        "acme/api", 3, sha="abc", method="merge", title="t", message="m"
    )
    assert result["merged"] is False and result["status"] == 409


def test_github_branch_head_and_errors():
    def handler(request):
        if request.url.path.endswith("/git/ref/heads/pixi/eng-1"):
            return httpx.Response(200, json={"object": {"sha": "abc"}})
        return httpx.Response(404, json={"message": "Not Found"})

    client = github(handler)
    assert client.branch_head("acme/api", "pixi/eng-1") == "abc"
    assert client.branch_head("acme/api", "missing") is None
    with pytest.raises(GitHubError) as exc:
        client.repo("acme/none")
    assert exc.value.status == 404
    with pytest.raises(ValueError):
        split_repo("not-a-repo")


def test_github_check_runs_paginate():
    def handler(request):
        page = int(request.url.params["page"])
        count = 100 if page == 1 else 3
        assert request.url.params["filter"] == "latest"
        return httpx.Response(
            200,
            json={
                "check_runs": [
                    {
                        "name": f"c{page}-{i}",
                        "status": "completed",
                        "conclusion": "success",
                    }
                    for i in range(count)
                ]
            },
        )

    assert len(github(handler).check_runs("acme/api", "abc")) == 103


# ------------------------------------------------------------------- workflow module


def test_workflow_metadata_and_input_parsing():
    assert forge_workflow.WORKFLOW_NAME == "mi_issue_forge"
    assert forge_workflow.WORKFLOW_PRINCIPAL is True
    assert forge_workflow.WORKFLOW_STARTERS == {"ingress", "console", "admin"}
    assert forge_workflow.parse_input({"issue_id": " abc ", "issue_key": "ENG-1"}) == {
        "tracker": "linear",
        "issue_id": "abc",
        "issue_key": "ENG-1",
        "trigger": "",
        "triage_key": "",
        "resume_task": "",
        "resume_owners": [],
        "resume_stopped": [],
    }
    assert (
        forge_workflow.parse_input(
            {"issue_id": "abc", "trigger": "mode-resume", "resume_task": " task-1 "}
        )["resume_task"]
        == "task-1"
    )
    owners = forge_workflow.parse_input(
        {"issue_id": "abc", "resume_owners": [" task-2 ", "task-1"]}
    )["resume_owners"]
    assert owners == ["task-2", "task-1"]
    for bad_owners in ("task-1", ["task-1", ""], ["task-1", 2], [" "], {"a": 1}, None):
        assert (
            forge_workflow.parse_input(
                {"issue_id": "abc", "resume_owners": bad_owners}
            )["resume_owners"]
            == []
        )
    stopped = forge_workflow.parse_input(
        {"issue_id": "abc", "resume_stopped": [" task-3 ", "task-4"]}
    )["resume_stopped"]
    assert stopped == ["task-3", "task-4"]
    for bad_stopped in ("task-3", ["task-3", ""], [" "], {"a": 1}, None):
        assert (
            forge_workflow.parse_input(
                {"issue_id": "abc", "resume_stopped": bad_stopped}
            )["resume_stopped"]
            == []
        )
    for bad in (None, {}, {"issue_id": "x", "tracker": "jira"}):
        with pytest.raises((TypeError, ValueError)):
            forge_workflow.parse_input(bad)


# ------------------------------------------------------------------ added coverage


def test_config_snapshot_round_trips():
    cfg = load_config(
        {
            **STATUS_ENV,
            "MI_ISSUE_FORGE_EFFORT_RISK": "high",
            "MI_ISSUE_FORGE_EXTRA_HIGH_RISK_PATTERNS": "*vault*",
            "MI_ISSUE_FORGE_CI_POLL_SECONDS": "90",
            "MI_ISSUE_FORGE_HARNESS": "claudecode",
            "MI_ISSUE_FORGE_SKILLS_OFF": "berek-delivery",
            "MI_ISSUE_FORGE_SKILLS_MODE": "replace",
            "MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS": "/srv/sandbox/prompt.md",
        }
    )
    data = json.loads(json.dumps(cfg.to_dict()))
    assert ForgeConfig.from_dict(data) == cfg
    assert ForgeConfig.from_dict({**data, "unknown_future_key": 1}) == cfg
    assert cfg.ci_poll_seconds == 90
    assert cfg.skills_off == ("berek-delivery",)


def test_linear_issue_reads_triage_time():
    gql = FakeGraphQL(
        {
            "ForgeIssue": {
                "issue": {
                    "id": "i1",
                    "identifier": "ENG-1",
                    "startedTriageAt": "2026-10-24T10:00:00.000Z",
                    "team": {"id": "team-1", "key": "ENG"},
                    "state": {"id": "s", "name": "Triage", "type": "triage"},
                    "labels": {"nodes": []},
                }
            }
        }
    )
    assert LinearTracker(gql).get_issue("i1").triage_entered_at == (
        "2026-10-24T10:00:00.000Z"
    )


def test_linear_comments_read_every_page():
    def page(variables):
        after = variables.get("after")
        if after is None:
            nodes = [{"id": "c1", "body": "one", "createdAt": "2026-01-01T00:00:01Z"}]
            info = {"hasNextPage": True, "endCursor": "cur-1"}
        else:
            assert after == "cur-1"
            nodes = [{"id": "c2", "body": "two", "createdAt": "2026-01-01T00:00:02Z"}]
            info = {"hasNextPage": False, "endCursor": "cur-2"}
        return {
            "viewer": {"id": "me"},
            "issue": {"comments": {"pageInfo": info, "nodes": nodes}},
        }

    gql = FakeGraphQL({"ForgeComments": page})
    comments = LinearTracker(gql).list_comments(ISSUE)
    assert [c.body for c in comments] == ["one", "two"]
    assert [c[1]["after"] for c in gql.calls] == [None, "cur-1"]


def test_github_close_pull_patches_state_without_commenting():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.content))
        return httpx.Response(
            200,
            json={
                "number": 7,
                "state": "closed",
                "html_url": "https://github.com/acme/api/pull/7",
                "head": {"ref": "pixi/eng-1-abc", "sha": "s"},
                "base": {"ref": "main"},
            },
        )

    result = github(handler).close_pull("acme/api", 7)
    assert result["state"] == "closed"
    assert seen == [("PATCH", "/repos/acme/api/pulls/7", b'{"state":"closed"}')]


def test_linear_http_client_posts_queries_and_raises_on_errors():
    seen = []

    def handler(request):
        seen.append((request.headers["authorization"], json.loads(request.content)))
        body = json.loads(request.content)
        if body["query"] == "bad":
            return httpx.Response(200, json={"errors": [{"message": "nope"}]})
        return httpx.Response(200, json={"data": {"viewer": {"id": "me"}}})

    client = LinearHttpClient(
        "key-placeholder",
        http_client=httpx.Client(
            base_url="https://api.linear.app/graphql",
            headers={"Authorization": "key-placeholder"},
            transport=httpx.MockTransport(handler),
        ),
    )
    assert client.execute("query { viewer { id } }") == {"viewer": {"id": "me"}}
    with pytest.raises(LinearTrackerError, match="nope"):
        client.execute("bad")
    assert seen[0][0] == "key-placeholder"
    with pytest.raises(LinearTrackerError):
        LinearHttpClient("")


def test_github_ci_falls_back_to_actions_runs_without_checks_permission():
    def handler(request):
        if request.url.path.endswith("/check-runs"):
            return httpx.Response(
                403,
                json={"message": "Resource not accessible by personal access token"},
            )
        assert request.url.path == "/repos/acme/api/actions/runs"
        assert request.url.params["head_sha"] == "abc"
        return httpx.Response(
            200,
            json={
                "workflow_runs": [
                    {
                        "workflow_id": 1,
                        "name": "ci",
                        "run_number": 7,
                        "run_attempt": 1,
                        "status": "completed",
                        "conclusion": "failure",
                    },
                    {
                        "workflow_id": 1,
                        "name": "ci",
                        "run_number": 7,
                        "run_attempt": 2,
                        "status": "completed",
                        "conclusion": "success",
                    },
                    {
                        "workflow_id": 2,
                        "name": "lint",
                        "run_number": 3,
                        "run_attempt": 1,
                        "status": "in_progress",
                        "conclusion": None,
                    },
                ]
            },
        )

    runs = github(handler).check_runs("acme/api", "abc")
    assert sorted((r["name"], r["status"], r["conclusion"]) for r in runs) == [
        ("ci", "completed", "success"),
        ("lint", "in_progress", ""),
    ]
    assert evaluate_ci(runs, []).state == "pending"


def test_linear_issue_reads_attachments():
    gql = FakeGraphQL(
        {
            "ForgeIssue": {
                "issue": {
                    "id": "i1",
                    "identifier": "ENG-1",
                    "team": {"id": "team-1", "key": "ENG"},
                    "state": {"id": "s", "name": "Triage", "type": "triage"},
                    "labels": {"nodes": []},
                    "attachments": {
                        "nodes": [
                            {
                                "title": "Sentry error",
                                "url": "https://sentry.example/1",
                            },
                            {"title": "no url", "url": ""},
                        ]
                    },
                }
            }
        }
    )
    issue = LinearTracker(gql).get_issue("i1")
    assert issue.attachments == (
        {"title": "Sentry error", "url": "https://sentry.example/1"},
    )
    data = json.loads(json.dumps(issue.to_dict()))
    assert TrackerIssue.from_dict(data) == issue


def test_repair_prompt_quotes_the_previous_answer_and_cuts_a_long_start():
    short = repair_prompt(["x: Field required"], '  ```json\n{"a": 1}\n```  ')
    assert (
        '-----BEGIN PREVIOUS ANSWER-----\n\n```json\n{"a": 1}\n```\n\n-----END' in short
    )
    assert "(the answer was empty)" in repair_prompt(["x: Field required"], "  ")
    long = "a" * 5 + "b" * MAX_REPAIR_ANSWER_CHARS
    cut = repair_prompt(["x: Field required"], long)
    assert (
        "[the first 5 characters are left out]\n\n" + "b" * MAX_REPAIR_ANSWER_CHARS
        in cut
    )
    quoted = cut.split("left out]")[1].split("-----END PREVIOUS ANSWER-----")[0]
    assert "a" not in quoted


def test_status_kind_is_one_of_the_neutral_kinds():
    data = TrackerIssue.from_dict({"status_kind": "started"}).to_dict()
    assert data["status_kind"] == "started"
    assert TrackerIssue.from_dict({"status_kind": "archived"}).status_kind == "unknown"
    assert TrackerIssue.from_dict({}).status_kind == "unknown"


@pytest.mark.parametrize("removed", [False, True])
def test_bot_label_history_names_actor_in_comment(removed):
    field = "removedLabelIds" if removed else "addedLabelIds"
    node = {
        "createdAt": "2026-01-03",
        field: ["team-ready"],
        "actor": None,
        "botActor": {"name": "Build bot"},
    }
    tracker = LinearTracker(
        FakeGraphQL({"ForgeLabels": LABELS, "ForgeLabelHistory": history(node)})
    )
    actor = tracker.label_actor(ISSUE, "pixi-plan-ready", removed=removed)
    assert (actor.added, actor.by_human, actor.actor_name, actor.added_at) == (
        True,
        False,
        "Build bot",
        "2026-01-03",
    )
    render = M.unverified_removal if removed else M.unverified_label
    verb = "removed" if removed else "added"
    consequence = (
        "so I put it back. Remove it yourself when you are done."
        if removed
        else "so I do not accept it. Please add it again yourself."
    )
    assert render("pixi-plan-ready", "run:gate-1", actor) == (
        f"⚠️ The `pixi-plan-ready` label was not {verb} by a person (actor: Build bot; time: 2026-01-03), {consequence}\n\n"
        "`mi-issue-forge-gate:run:gate-1`"
    )


@pytest.mark.parametrize("removed", [False, True])
def test_missing_label_history_comment(removed):
    tracker = LinearTracker(
        FakeGraphQL({"ForgeLabels": LABELS, "ForgeLabelHistory": history()})
    )
    actor = tracker.label_actor(ISSUE, "pixi-plan-ready", removed=removed)
    render = M.unverified_removal if removed else M.unverified_label
    noun = "removal" if removed else "addition"
    consequence = (
        "so I put it back. Remove it yourself when you are done."
        if removed
        else "so I do not accept it. Please add it again yourself."
    )
    assert render("pixi-plan-ready", "run:gate-1", actor) == (
        f"⚠️ The label history holds no {noun} of the `pixi-plan-ready` label, {consequence}\n\n"
        "`mi-issue-forge-gate:run:gate-1`"
    )


@pytest.mark.parametrize(
    "name,time,detail",
    [
        ("", "", ""),
        ("Build bot", "", " (actor: Build bot)"),
        ("", "2026-01-03", " (time: 2026-01-03)"),
    ],
)
def test_nonhuman_label_comment_omits_only_missing_details(name, time, detail):
    from workflows.mi_issue_forge.tracker import LabelActor

    assert M.unverified_label(
        "ready", "run:gate-1", LabelActor(True, False, name, time)
    ) == (
        f"⚠️ The `ready` label was not added by a person{detail}, so I do not accept it. Please add it again yourself.\n\n"
        "`mi-issue-forge-gate:run:gate-1`"
    )


def test_multiline_label_actor_is_in_a_code_block():
    from workflows.mi_issue_forge.tracker import LabelActor

    assert M.unverified_removal(
        "ready", "run:gate-1", LabelActor(True, False, "first\nsecond", "")
    ) == (
        "⚠️ The `ready` label was not removed by a person, so I put it back. Remove it yourself when you are done.\n\n"
        "actor:\n```\nfirst\nsecond\n```\n\n`mi-issue-forge-gate:run:gate-1`"
    )


def test_github_error_keeps_complete_response():
    body = '{"message":"Validation Failed","errors":[{"field":"title"}],"documentation_url":"https://example.com"}'
    client = github(lambda request: httpx.Response(422, text=body))
    with pytest.raises(GitHubError) as caught:
        client._request("GET", "/")
    assert caught.value.status == 422
    assert str(caught.value) == f"GitHub API 422: Validation Failed\n{body}"


def test_linear_http_error_keeps_response_and_original_context():
    body = '{"error":"unavailable","detail":"retry later"}'
    client = LinearHttpClient(
        "key",
        http_client=httpx.Client(
            base_url="https://api.linear.app/graphql",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, text=body)
            ),
        ),
    )
    with pytest.raises(httpx.HTTPStatusError) as caught:
        client.execute("query")
    response = caught.value.response
    with pytest.raises(httpx.HTTPStatusError) as original:
        response.raise_for_status()
    assert caught.value.request is response.request
    assert str(caught.value) == f"{original.value}\n{body}"


@pytest.mark.parametrize(
    "first,second,returns",
    [
        ("permission denied", "Label not on issue", False),
        ("Label not on issue", "permission denied", True),
    ],
)
def test_linear_graphql_errors_keep_all_details_and_first_controls_removal(
    first, second, returns
):
    errors = [
        {
            "message": first,
            "extensions": {"code": "FAIL"},
            "path": ["issue"],
            "locations": [{"line": 1, "column": 2}],
        },
        {"message": second, "extensions": {"detail": "complete"}},
    ]
    client = LinearHttpClient(
        "key",
        http_client=httpx.Client(
            base_url="https://api.linear.app/graphql",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"errors": errors})
            ),
        ),
    )
    with pytest.raises(LinearTrackerError) as caught:
        client.execute("query")
    assert (
        str(caught.value)
        == f"Linear API error: {first}\n{json.dumps(errors, ensure_ascii=False)}"
    )
    tracker = LinearTracker(client)
    tracker._resolve_label = lambda *args, **kwargs: "label-id"
    if returns:
        assert tracker.remove_label(ISSUE, "label") is None
    else:
        with pytest.raises(LinearTrackerError) as removal:
            tracker.remove_label(ISSUE, "label")
        assert str(removal.value) == str(caught.value)
