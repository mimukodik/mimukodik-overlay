"""The forge's system prompt is the main one without the delivery skill.

The forge's agent turns run with the delivery skill switched off, so their
system prompt is services/sandbox/SYSTEM_PROMPT.md with the text that points
at that skill taken out or reworded. The forge brings its own procedure, so
the line pointing at the engineering-principles skill is taken out too. The
replacements below, including the main-only memory guidance from BER-2028,
are the whole
difference between the two files: when the main prompt changes, the forge
prompt has to change the same way, and this test says which file to update.
"""

from __future__ import annotations

from pathlib import Path

SANDBOX = Path(__file__).resolve().parents[1] / "services" / "sandbox"
MAIN_PROMPT = SANDBOX / "SYSTEM_PROMPT.md"
FORGE_PROMPT = SANDBOX / "SYSTEM_PROMPT.forge.md"

REPLACEMENTS: tuple[tuple[str, str], ...] = (
    # BER-2028 changes the main guidance only; the Forge prompt stays unchanged.
    (
        (
            "as `heavy -- <command>`. `--mem <GiB>` is optional: leave it out unless "
            "an exit-75 message asks for a smaller lease or the command is known "
            "to need more than the default."
        ),
        "as `heavy --mem <GiB> -- <command>`.",
    ),
    (
        "is quoted verbatim where the delivery procedure asks for it;",
        "is quoted verbatim where the task uses it;",
    ),
    (
        " Use `berek-delivery` for the delivery procedure.",
        "",
    ),
    (
        (
            "|Follow `berek-delivery` for repository discovery, preflight, checks, "
            "commits, pull requests, and reporting. Use one issue-named branch"
        ),
        "|Use one issue-named branch",
    ),
    (
        (
            "|Read the shared efficient-execution policy from "
            "`berek-delivery/references/efficient-execution.md` once per task or "
            "resumption. Use only helpers"
        ),
        "|Use only helpers",
    ),
    (
        ", reading files and logs, `berek-delivery/scripts/ci-wait`) take no lease.",
        ", reading files and logs) take no lease.",
    ),
    (
        (
            "Subagents do not start heavy commands; the rule for them is in "
            "`berek-delivery/references/efficient-execution.md`."
        ),
        "Subagents do not start heavy commands.",
    ),
    (
        (
            "|Before writing, planning or reviewing code in a mimukodik repository, "
            "load the `engineering-principles` skill and follow it.\n"
        ),
        "",
    ),
)


def test_forge_prompt_is_the_main_prompt_without_the_delivery_skill() -> None:
    text = MAIN_PROMPT.read_text(encoding="utf-8")
    for old, new in REPLACEMENTS:
        assert text.count(old) == 1, (
            "the main system prompt no longer holds this text once; update "
            "services/sandbox/SYSTEM_PROMPT.forge.md the same way: " + old
        )
        text = text.replace(old, new)
    assert text == FORGE_PROMPT.read_text(encoding="utf-8"), (
        "the forge system prompt is not the main one with the replacements "
        "applied; update services/sandbox/SYSTEM_PROMPT.forge.md the same way"
    )


def test_forge_prompt_names_no_delivery_skill() -> None:
    assert "berek-delivery" not in FORGE_PROMPT.read_text(encoding="utf-8")
