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


def test_independent_reviewer_follows_implementation_runtime() -> None:
    text = squeezed(SKILL / "references" / "efficient-execution.md")
    assert "selected by the implementer's runtime, not the coordinator's runtime" in text
    assert "| Codex or Pixi | Codex worker: `spawn_agent` Sol / high, fresh context |" in text
    assert (
        "| Claude Code (exception) | May use `Agent` general-purpose, `model: opus`, fresh context, "
        "or the `code-review` skill at high effort |"
    ) in text
    rows = (SKILL / "references" / "efficient-execution.md").read_text().splitlines()
    assert not any(row.startswith("| Independent reviewer |") for row in rows)
    assert "A Codex worker's own fresh-context subagent review is the independent review and counts" in text
    assert "the coordinating lane adds no second review" in text


def test_claude_coordinator_defaults_to_codex_workers() -> None:
    text = squeezed(SKILL / "references" / "efficient-execution.md")
    assert "| Implementation worker | `spawn_agent` Sol / medium, fresh context | Codex worker by default:" in text
    assert "| Bounded lookup, log triage | `spawn_agent` Luna | Codex worker by default: Luna |" in text
    assert "CLAUDE_CODE_SUBAGENT_MODEL" not in text
    assert "When Codex is at its limit, the work waits" in text
    assert "There is no Claude fallback for a worker role" in text
    assert "`codex exec -m gpt-6-astra -s read-only`" in text
    assert "question, the evidence and the options, never the transcript" in text
    assert "running sessions must not call the `advisor` tool" in text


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
