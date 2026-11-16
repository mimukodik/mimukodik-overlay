"""The forge's system prompt is the main one without the delivery skill.

The forge's agent turns run with the delivery skill switched off, so their
system prompt is services/sandbox/SYSTEM_PROMPT.md with the text that points
at that skill taken out or reworded. The forge brings its own procedure, so
the line pointing at the engineering-principles skill is taken out too. The
replacements below, including the main-only memory guidance from BER-2028 and
the main-only waiting line from BER-2086,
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
    # BER-2086 changes how the main prompt waits; the Forge prompt keeps
    # its own polling line until its owner moves it.
    (
        "nothing that is not yours. `berek-mem` shows",
        (
            "nothing that is not yours. In Codex, keep polling that same session "
            "(`write_stdin` with empty input) until it prints an exit code. "
            "`berek-mem` shows"
        ),
    ),
    (
        (
            '\n|Wait for a long command (a lease queue, a fill, a suite, a guard r'
            'egeneration) with one model call, not one a minute: every time a too'
            'l call returns to you, your whole context is read again, and polling'
            ' once a minute cost BER-1981 about 45M tokens of waiting. In Codex, '
            'start the command and wait for it in the same `exec` call, with the '
            'poll loop in its JavaScript: `// @exec: {"yield_time_ms": 1200000}` '
            'on the first line, start it with `tools.exec_command` (or type it in'
            'to your shell with `tools.write_stdin`) and take its `session_id` as'
            ' ID, then `let out = ""; for (;;) { const r = await tools.write_stdi'
            'n({session_id: ID, chars: "", yield_time_ms: 15000}); out = (out + r'
            '.output).slice(-4000); if (r.exit_code !== undefined || out.includes'
            '("<name> exit=")) break; } text(out);`. Use the end line your comman'
            'd prints, such as `<name> exit=`. The 15 s polls inside the call cos'
            "t no model call. A poll returns as soon as the session's process exi"
            'ts; in a long-lived shell, the end line stops the loop within 15 s. '
            "The 20-minute yield keeps you under the platform's 30-minute silence"
            ' limit. If the call yields `Script running with cell ID …`, the loop'
            ' is still running: call `wait` on that cell with `yield_time_ms` 120'
            '0000, and do not start a second loop. Do not wait with `sleep`, or w'
            'ith one poll per call.'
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
