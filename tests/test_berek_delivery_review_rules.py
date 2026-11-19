"""The berek-delivery skill keeps these rules: a claim in an issue is a hypothesis until it is traced, the independent
reviewer runs at high effort, and the reviewer gets whole functions and command output and proves what a comment
claims. A CI-only Pixi rejection can be resolved under the named conditions and record.

Each test pins a rule that a later edit of the skill could lose without any other test noticing. The skill files are
plain Markdown, so the checks read them as text with the line wrapping squeezed out.
"""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery"


def squeezed(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_ci_only_resolved_rejection_rule() -> None:
    text = squeezed(SKILL / "references" / "review-and-verdict.md")
    assert (
        "A Pixi `CHANGES_REQUESTED` counts as resolved only if every finding is red CI, with no code finding; "
        "the failed job has a named cause; and CI is green on the same sha after one rerun."
    ) in text
    assert (
        "Record it on the PR in one comment carrying the job, the cause, the green run id, "
        "and Pixi's own words that the code is fine."
    ) in text
    assert "Any code finding still needs a new head and a new review." in text
    assert "No empty commits as an answer to a flake." in text
    assert (
        "[CI-only resolved-rejection rule](references/review-and-verdict.md#6-compose-push-once-open)"
    ) in squeezed(SKILL / "SKILL.md")


def test_skill_traces_before_trusting_issue_evidence() -> None:
    text = squeezed(SKILL / "SKILL.md")
    assert (
        "An issue's file:line evidence, mapping or root cause counts as verified only after you traced it yourself "
        "along the path your change rests on (the test or user path); until then it is a hypothesis."
    ) in text
    # a difference in a fact only: work by the code and say so; a change of scope or root cause: stop with the question
    assert "work by the code and report the difference in the PR and in your reply" in text
    assert (
        "if it changes the scope or the root cause, change nothing and stop with the question "
        "(in mi-issue-forge prompts: Needs human)"
    ) in text


def test_independent_reviewer_follows_implementer_provider() -> None:
    raw = (SKILL / "references" / "efficient-execution.md").read_text()
    text = " ".join(raw.split())
    assert "The independent reviewer comes from the implementer's provider" in text
    assert (
        "| Anthropic (Claude) | Claude: `Agent` general-purpose, `model: opus`, high effort, fresh context; "
        "or the `code-review` skill with Opus at high effort |"
    ) in text
    assert (
        "| OpenAI (Codex or Pixi) | Codex: `spawn_agent` with `model: gpt-6.2-sol` and "
        "`reasoning_effort: high`, fresh context |"
    ) in text
    # A spawn without a model takes the subagent default (Sol at medium), so the reviewer names both.
    assert "The Codex reviewer names its model and effort because a spawn without them" in text
    assert "Runtime IDs: `gpt-6.2-sol` (Sol) and `gpt-6-luna` (Luna) in Codex" in text
    rows = [row for row in raw.splitlines() if row.startswith("|")]
    assert len(rows) == 4
    assert rows[0] == "| Implementer's provider | Independent fresh-context reviewer |"
    assert not any("exception" in row.lower() for row in rows)
    assert "Implementation includes the implementation itself, its independent fresh-context review, " in text
    assert "and working through that review's fixes. The implementer owns all of it" in text
    assert "By default the coordinator leaves review to the implementer and adds none" in text
    assert (
        "When the coordinator judges that risk and complexity call for it, it may ask for another review"
    ) in text


def test_claude_workers_have_model_floor_and_runtime_ids() -> None:
    text = squeezed(SKILL / "references" / "efficient-execution.md")
    assert "`CLAUDE_CODE_SUBAGENT_MODEL=sonnet` setting is the floor for a worker spawned without a model" in text
    assert "`sonnet`, `opus`, `haiku`, `fable` in Claude Code" in text
    assert "pass `haiku` or `opus` explicitly" in text


def test_shared_policy_omits_local_execution_rules() -> None:
    text = squeezed(SKILL / "references" / "efficient-execution.md")
    for term in ("pane", "quota", "Astra", "advisor", "the work waits"):
        assert term not in text
    readme = squeezed(SKILL.parents[2] / "README.md")
    defaults = readme.split("## Execution defaults", 1)[1].split("A kickoff", 1)[0]
    assert "Claude implementations get a Claude reviewer" in defaults
    assert "Codex or Pixi implementations get a Codex reviewer" in defaults
    assert "The implementer owns review and fixes" in defaults
    assert "adds no review by default" in defaults
    assert "may request another when risk and complexity call for it" in defaults
    for term in ("pane", "quota", "Astra", "advisor", "the work waits"):
        assert term not in defaults


def test_reviewer_packet_has_whole_functions_and_temporary_logging() -> None:
    text = squeezed(SKILL / "references" / "efficient-execution.md")
    assert "the whole functions and tests the change touches (not three-line hunks)" in text
    assert "the evidence as command output rather than summary sentences" in text
    assert "without priming it with the implementer's reasoning or conclusions" in text
    assert (
        "for a change to comments or docs only, to prove with temporary logging, removed afterwards, "
        "that each function a comment names runs on the path it describes"
    ) in text
    assert "the coordinator's own reading of its diff is not the independent review" in text
