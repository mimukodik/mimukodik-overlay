"""Pin the delivery decisions that stalled the first Pixi pilot."""

from pathlib import Path
import re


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


def test_readiness_and_reference_follow_red_baseline_rule() -> None:
    text = skill_text()
    readiness = text.split("`--workflow NAME`")[1].split("For work with no PR")[0]
    assert "Only after all current-head CI workflows have completed and the internal independent review has passed" in readiness
    assert "mark the PR ready if CI is green or every failure meets step 5's red-baseline rule" in readiness
    assert "If `ci-wait` exits 1 with only proven baseline failures but reports workflows still running, keep the PR draft" in readiness
    assert 'Continue with one bounded `"$BD/ci-wait" --repo mimukodik/<repo> --workflow "<remaining-workflow>" --timeout <remaining-seconds> <N>` watch per remaining workflow' in readiness
    assert "sharing the original deadline, and reassess every result" in readiness
    assert "A timeout or unread result leaves the PR draft" in readiness
    assert "one bounded watch per PR, except the continuation for unfinished workflows below" in text
    assert "PR stays a draft until all current-head CI workflows have completed" in readiness
    assert "Fix new failures" in readiness
    assert "CI passes or meets step 5's red-baseline rule" in readiness
    reference = " ".join((SKILL / "references/efficient-execution.md").read_text().split())
    assert "SKILL.md step 5's red-baseline rule" in reference
    assert "clean install of the base branch" not in reference
