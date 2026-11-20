"""Pin the delivery decisions that stalled the first Pixi pilot."""

from pathlib import Path
import re

import pytest


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/berek-delivery"


def skill_text() -> str:
    return " ".join((SKILL / "SKILL.md").read_text().split())


def test_baseline_uses_merge_base_and_gate_command() -> None:
    text = skill_text()
    assert "head's merge-base with the default branch" in text
    assert "not the default branch's current tip" in text
    assert "gate's own command at that base" in text
    assert "after its own install" in text
    preflight = text.split("## Implementation preflight")[1].split("## Per repository")[0]
    assert "red-baseline rule in step 5" in preflight


def test_targeted_baseline_is_exact_and_escalates() -> None:
    text = skill_text()
    assert "exactly the head's failing test names" in text
    assert "same runner, flags and environment" in text
    assert "If any head failure does not fail on the base, run the full gate command on the base" in text


def test_pre_existing_failures_allow_publication_with_receipts() -> None:
    text = skill_text()
    assert "every head failure also fails on the base, and nothing new fails" in text
    assert "pre-existing: push and open the PR" in text
    assert "each baseline-red failure with both run receipts: command, sha and output lines" in text
    assert "Do not call the result green or fix or rerun for those failures" in text
    assert "ready only after review accepts it, under the usual policy" in text


def test_flaky_and_environment_failures_are_named() -> None:
    text = skill_text()
    assert "one side only that passes on a rerun is flaky only after one rerun on each side" in text
    assert "Name it in the PR" in text
    assert "environment on both sides" in text
    assert "missing browser or the image's tools leaking into a test" in text
    assert "environment limit, never passed silently" in text


def test_baseline_git_environment_is_clean() -> None:
    text = skill_text()
    assert "`GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and `GIT_PREFIX` unset" in text
    assert "never from inside a rebase or exec hook" in text


def test_scripts_resolve_from_checkout_in_both_modes() -> None:
    text = skill_text()
    assert "`scripts/` means the directory beside this SKILL.md" in text
    assert "BD=/home/agent/github/mimukodik/mimukodik-overlay/.agents/skills/berek-delivery/scripts" in text
    assert "BD=~/.agents/skills/berek-delivery/scripts" in text
    assert "No PATH change" in text
    raw = (SKILL / "SKILL.md").read_text()
    examples = re.findall(r'`[^`\n]*(?:pr-open|ci-wait)[^`\n]*`|```[\s\S]*?```', raw)
    commands = [example for example in examples if re.search(r'(?:pr-open|ci-wait)"?\s+--', example)]
    assert commands
    for example in commands:
        for command in re.findall(r'[^\n]*(?:pr-open|ci-wait)"?\s+--[^\n]*', example):
            assert re.search(r'"\$BD/(?:pr-open|ci-wait)"\s+--', command), command
    assert '"$BD/ci-wait" --repo' in raw
    assert '"$BD/pr-open" --repo' in raw
    assert "`scripts/pr-open`" not in raw
    assert "scripts/ci-wait --" not in raw


def test_baseline_is_outside_checkout_and_removed() -> None:
    text = skill_text()
    assert "outside the checkout, beside the clone" in text
    assert "git -C <checkout> worktree add --detach ~/branches/<org>/<repo>-<slug>-base <merge-base-sha>" in text
    assert "relative to `~/branches`, even if the checkout is under `~/work/<repo>`" in text
    assert "Locally too, never inside the checkout or under its `.tmp/`" in text
    assert "Remove it with `git worktree remove` at the end" in text
    assert "use the path it prints" in text
    assert "prints a writable path under" not in text


def test_mounted_baseline_keeps_its_virtual_store_on_the_work_mount() -> None:
    baseline = skill_text().split("For a red baseline:", 1)[1].split("After checks, commit", 1)[0]
    create = '`baseline_store=$(mktemp -d "$checkout/node_modules/.berek-red-baseline.XXXXXX")`'
    configure = '`export pnpm_config_virtual_store_dir="$baseline_store"`'
    remove = '`git -C "$checkout" clean -fdx -- "$baseline_store"`'
    assert "mounted agent-native checkout at `~/work/agent-native`" in baseline
    assert "same mount as the shared pnpm store" in baseline
    assert baseline.index(create) < baseline.index(configure) < baseline.index(remove)
    assert "keep it set for the gate" in baseline
    assert f"After removing the worktree, remove that exact temporary directory with {remove}, including on failure." in baseline


def test_publication_uses_verdict_and_one_open_readiness_choice() -> None:
    text = skill_text()
    assert "review-and-verdict.md" in text
    assert "accepted commit other than the selected head" in text
    assert 'Open with `"$BD/pr-open"` (below), which pushes once at publication.' in text
    assert "Checkpoint pushes store commits on the issue branch without opening a PR." in text
    assert "A draft opens before the review with **Review: pending**" in text
    assert "--update <N>" in text
    assert "A ready PR has no refresh step or separate `gh pr ready` step" in text
    assert "runs `gh pr ready <N>` only after this update carries the accepting verdict" in text
    assert "A refusal means stop and ask in the thread; never publish another way" in text
    reference = " ".join((SKILL / "references/efficient-execution.md").read_text().split())
    assert "SKILL.md step 5's red-baseline rule" in reference
    assert "new verdict on its new head" in reference
    assert "review-and-verdict.md" in reference


def test_review_reference_covers_eight_steps_and_exact_proof_instruction() -> None:
    text = (SKILL / "references/review-and-verdict.md").read_text()
    assert re.findall(r"^## (\d+)\.", text, re.MULTILINE) == [str(n) for n in range(1, 9)]
    proof = ("Give irrefutable proof, proportional to the risk. Tie it to the exact commit. "
             "Show what fails without the change, or say why nothing can. Run it on the real path, "
             "or name the gap. Make it repeatable by someone else. Cover each done-when item.")
    assert proof in text
    for field in ("Claim", "Command", "Without", "With", "Where", "Limits"):
        assert field + ":" in text
    flat = " ".join(text.split())
    assert "any other check left to CI for one of two reasons only" in flat
    assert "says the check never runs in this environment" in flat
    assert "still missing after the repository's setup and a re-check" in flat
    assert "A workflow's shape (`services:`, `container:`) is not a reason on its own" in flat
    for copied in ("Docker daemon", "Toolkit stories", "PostgreSQL service smokes", "ci-fingerprint", "check:changed"):
        assert copied not in text, copied
    assert "open the PR without asking first" in flat
    assert "never recorded as local passes" in text
    assert "`Left to CI:` line" in flat
    assert "about 80% ASD-STE100" in " ".join(text.split())
    assert "Is the proof enough for the risk" in text
    assert "Does either brief claim more than the receipts show" in text
    assert "Does a Missing gap matter for this risk" in text
    assert "acceptance comment maps each done-when item to its proof" in " ".join(text.split())


METHOD_FILES = ("SKILL.md", "references/efficient-execution.md", "references/review-and-verdict.md")
SANDBOX_FACTS = (r"GiB", r"MiB", r"--mem", r"(?<!-)\bheavy\b", r"\bleases?\b", r"run-guard", r"STOPPED-BEFORE",
                 r"\bPSI\b", r"one bash script", r"one at a time")


@pytest.mark.parametrize("name", METHOD_FILES)
def test_skill_holds_method_not_sandbox_mechanics(name: str) -> None:
    text = (SKILL / name).read_text()
    for fact in SANDBOX_FACTS:
        assert not re.search(fact, text), (name, fact)


def test_missing_tool_rule_has_three_cases_in_order_and_ends_a_run_only_when_the_change_is_blocked() -> None:
    flat = " ".join(skill_text().split())
    rule = flat.split("A missing tool for a check or build is an environment gap", 1)[1].split("- Surface a material", 1)[0]
    steps = (
        "never a reason to stop with a question (BER-1803)",
        "Check each tool with its own check command before the step that needs it",
        "the persona's artifact rule applies",
        "A check the repository lists as never run in this environment is left to CI, and the PR opens",
        "run the repository's documented setup for it, then check again",
        "post one comment naming the tool, the command and its error",
        "list that check as left to CI",
        "its verification says `image gap: <tool>` for that check, never a pass",
        "A missing tool that blocks the change itself, so there is nothing to verify or push",
        "post that comment and end the run",
        "This is the only missing-tool case that ends a run",
    )
    at = 0
    for step in steps:
        found = rule.find(step, at)
        assert found >= 0, step
        at = found + len(step)


def test_persona_reacts_to_a_guard_stop_and_copies_no_lease_size() -> None:
    root = Path(__file__).resolve().parents[1] / "services/sandbox"
    for name in ("SYSTEM_PROMPT.md", "SYSTEM_PROMPT.forge.md"):
        text = (root / name).read_text()
        assert not re.search(r"waiting for \d", text), name
        assert "A guard stop (a `STOPPED-BEFORE` line) ends the run: reply with its reason and stop work." in text
        assert text.count("STOPPED-BEFORE") == 1, name


def test_agent_native_checks_run_cached_tasks_through_fill():
    text = (SKILL / "references/checks.md").read_text()
    section = text.split("## agent-native\n", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "`pr-open` runs `pnpm ci:fill` in the repository root before its one push" in flat
    assert "including on `--update`" in flat
    assert "scripts/ci-plan.ts create" not in section
    assert "scripts/ci-fingerprint.ts fill" not in section
    assert "Node 26.13" in section and "pnpm 12.17" in section
    assert "Node 22" not in section and "pnpm 10" not in section
    assert "Don't run `pnpm test:fast`, `pnpm test`, `pnpm build` or the whole-tree `pnpm lint` yourself" in flat
    assert "`pnpm check:changed`" in section
    assert "last 40 output lines unchanged" in flat
    assert "publishes with a **Fill failures** list in Verification" in flat
    assert "each failed Turbo task id and its error line" in flat
    assert "`every Turbo task (fill failed)`" in flat
    assert "A failed fill is not Left-to-CI work" not in flat
    assert "the branch committed" in flat
    assert "`TURBO_API`, `TURBO_TEAM` and `TURBO_TOKEN`" in flat
    assert "Fill is heavy work (browser tests, PostgreSQL) under the sandbox's memory leases" in flat
    assert "without duplicates" in flat and "fixed list" in flat
    assert "`TaskFailed`" not in section


def test_opening_summary_does_not_promise_every_ci_task_locally():
    text = (SKILL / "SKILL.md").read_text()
    flat = " ".join(text.split())
    assert "all selected CI tasks locally" not in flat
    assert "the repository gate with its cached fill and explicit Left-to-CI work" in flat


SANDBOX = Path(__file__).resolve().parents[1] / "services/sandbox"
STOP_RULES_PATH = "/home/agent/github/mimukodik/mimukodik-overlay/services/sandbox/run-stop-rules.md"


def test_persona_routes_every_heavy_run_to_one_stop_rules_file() -> None:
    persona = (SANDBOX / "SYSTEM_PROMPT.md").read_text()
    resources = persona.split("[Sandbox resources]", 1)[1].split("[Porta rollout]", 1)[0]
    assert f"Every run that runs a heavy step must read `{STOP_RULES_PATH}` before that step." in resources
    rules = SANDBOX.parents[1] / STOP_RULES_PATH.removeprefix(
        "/home/agent/github/mimukodik/mimukodik-overlay/"
    )
    assert rules.is_file(), STOP_RULES_PATH
    text = " ".join(rules.read_text().split())
    for sentence in (
        "These rules apply to every run that runs a heavy step.",
        "Source the guard before the first heavy step.",
        "Call `chk <step-name>` before each heavy step",
        "Run the steps in the same shell that sourced the guard.",
        "`heavy` wraps one command, never a shell or a multi-step script.",
        'End with `kill "$GUARD"; psi_summary`.',
        "Put the summary line in your reply.",
        "Start that reply line with `guard-summary:`.",
        "Route the image-gap comment to the platform lane.",
        "Reuse one temp directory per job kind instead of creating a new one per job.",
        "Do not run delete commands on scratch yourself; the sandbox's command review refuses `rm -rf`.",
        "Cleanup that a repo's own tools or `run-guard` do is fine.",
    ):
        assert sentence in text, sentence
    assert '. "$BD/run-guard"' in text
    assert "Delete each job's temp directories" not in text
    assert "A guard stop (a `STOPPED-BEFORE` line) ends the run: reply with its reason and stop work." in resources


def test_stop_rules_leave_resource_numeric_limits_in_run_guard() -> None:
    text = (SANDBOX / "run-stop-rules.md").read_text()
    assert "`run-guard` defines and enforces the numeric limits" in text
    assert "SCRATCH_CAP_GIB" in text
    assert_no_guard_limit_declarations(text)


def assert_no_guard_limit_declarations(text: str) -> None:
    # Turn budgets are data owned by the monitor, and pushes are a human
    # checkpoint rule. Neither is a resource threshold owned by run-guard.
    text = re.sub(r"(?m)^Budget: [0-9]+ min, [0-9]+M? tokens$", "", text)
    text = re.sub(r"\b[0-9]+ minutes and [0-9]+M? tokens\b", "turn budget", text)
    text = re.sub(
        r"(?<=push intentional work at least every )[0-9]+ minutes\b",
        "checkpoint interval", text,
    )
    number = r"(?<![\w.-])\d+(?:\.\d+)?"
    units = r"(?:[KMGT]i?B|bytes?|s|seconds?|minutes?|hours?)\b|%"
    declaration = r"\b(?:defaults?|caps?|limits?|thresholds?|above|below|over|under|exceeds)\b|[<>]=?"
    assert not re.search(
        rf"(?:{number}\s*(?:{units})|(?:{declaration})[^\n.;]*{number}(?![\w-]|\.\d))",
        text,
        re.IGNORECASE,
    ), text
    limit_variable = r"SCRATCH_CAP_GIB"
    assert not re.search(
        rf"(?:\b{limit_variable}=\d+(?![\w.])|\$\{{{limit_variable}:[-=]\d+\}})",
        text,
    ), text


@pytest.mark.parametrize("text", (
    "The default scratch cap is 15 GiB.",
    "Stop when PSI full avg10 is above 20 for 60 s.",
    "Stop when node MemAvailable is below 3 GiB.",
    "The sample interval is 2 s.",
    "SCRATCH_CAP_GIB defaults to 15.",
    "Budget: 120 min, 60M tokens\nStop when node MemAvailable is below 3 GiB.",
))
def test_stop_rules_reject_copied_guard_limit_declarations(text: str) -> None:
    with pytest.raises(AssertionError):
        assert_no_guard_limit_declarations(text)


@pytest.mark.parametrize("text", (
    "See BER-1865 for the change request.",
    "The memory pressure metric is full avg10.",
    "Budget: 120 min, 60M tokens",
    "A brief without a budget uses 120 minutes and 60M tokens.",
    "Commit and push intentional work at least every 30 minutes.",
))
def test_stop_rules_allow_issue_ids_and_metric_names(text: str) -> None:
    assert_no_guard_limit_declarations(text)


@pytest.mark.parametrize("line", (
    "SCRATCH_CAP_GIB=15",
    "SCRATCH_CAP_GIB=${SCRATCH_CAP_GIB:-15}",
    "SCRATCH_CAP_GIB=${SCRATCH_CAP_GIB:=15}",
))
def test_main_threshold_pin_rejects_copied_shell_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str,
) -> None:
    text = (SANDBOX / "run-stop-rules.md").read_text()
    source_guard = '. "$BD/run-guard"'
    assert text.count(source_guard) == 1
    (tmp_path / "run-stop-rules.md").write_text(
        text.replace(source_guard, f"{line}\n{source_guard}")
    )
    monkeypatch.setitem(globals(), "SANDBOX", tmp_path)
    with pytest.raises(AssertionError):
        test_stop_rules_leave_resource_numeric_limits_in_run_guard()
