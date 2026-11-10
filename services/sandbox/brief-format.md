# Execution brief budget

Put one canonical line in every execution brief, outside a code block:

Budget: 120 min, 60M tokens

The line is case-sensitive. Minutes are positive whole numbers, up to 525600.
Tokens are positive whole numbers, optionally suffixed with uppercase `M`
for millions; for example `Budget: 45 min, 10000000 tokens`.
Use one line, not several competing budgets. An absent or invalid line gives
the default of 120 minutes and 60000000 tokens for the turn.

The same line belongs in the issue description and the execution brief.
Linearbot carries it into compact follow-up turns and ahead of truncated
context, so those turns retain the issue budget. If the supplied brief has no
canonical line, the default applies. Do not rely on a local coordinator table.

Time starts when the execution starts. Tokens include the main thread and
all sandbox subagent threads, including cached input tokens; usage before
this turn's start is subtracted per transcript. The sandbox `run-budget`
command uses the context last supplied by the monitor, or explicit
`--started-at`, `--minutes` and `--tokens` arguments. It reads the native
harness files and fails explicitly when those cannot provide a total.

The monitor posts one alarm in the execution's issue thread at 100% of
either limit and edits it in place on repeats. The alarm gives time used,
tokens used, both budgets and the last known push, or says when the probe
or push record is unavailable. An alarm does not cancel or restart a run.
The person or coordinator owns that decision.

A brief may explicitly require stopping at its limit. Keep that instruction
separate from the budget line. Include the declared finish (for example,
green CI and an exact-head accepting independent review), then stop there.
Follow [run-stop-rules.md](run-stop-rules.md), including pushed checkpoints
at least every 30 minutes and no new review round past a stop limit.
