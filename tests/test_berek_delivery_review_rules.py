"""The berek-delivery skill keeps three rules: a claim in an issue is a hypothesis until it is traced, the independent
reviewer runs at high effort, and the reviewer gets whole functions and command output and proves what a comment
claims.

Each test pins a rule that a later edit of the skill could lose without any other test noticing. The skill files are
plain Markdown, so the checks read them as text with the line wrapping squeezed out.
"""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery"


def squeezed(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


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


def reviewer(model_file: str, model: str) -> tuple[str, list[str]]:
    lines = (SKILL / "references" / model_file).read_text(encoding="utf-8").splitlines()
    orders = [line for line in lines if line.startswith("- independent code review:")]
    assert len(orders) == 1
    entries = [entry.strip() for entry in orders[0].split(":", 1)[1].split(",")]
    assert all(entry.endswith("[high]") for entry in entries), entries
    first = entries[0]
    rows = [
        line
        for line in lines
        if line.startswith(f"| `{model}` |") and "independent code review" in line
    ]
    assert len(rows) == 1
    cells = [c.strip() for c in rows[0].strip().strip("|").split("|")]
    assert len(cells) == 7
    return first, cells


def test_independent_reviewer_runs_at_high_effort() -> None:
    first, (_model, call, effort, *_rest) = reviewer("models-codex.md", "gpt-6.1-sol")
    assert first == "gpt-6.1-sol[high]"
    assert "`spawn_agent`, fresh context" in call and effort == "high"
    first, (_model, call, effort, *_rest) = reviewer("models-claude.md", "claude-opus-5-5")
    assert first == "opus[high]"
    assert "`Agent` general-purpose, `model: opus`, fresh context" in call
    assert "`code-review` skill at high effort" in call and effort == "high"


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
