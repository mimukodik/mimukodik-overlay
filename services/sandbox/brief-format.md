# Execution brief budget

Every execution brief states its per-turn budget on one line. The
coordinator who writes the brief sizes it for that issue's remaining work.
Follow the [run stop rules](run-stop-rules.md#turn-budget-and-pushed-checkpoints)
to set the token figure and cite its measurement source.
The fallback, 120 minutes and 60M tokens, applies only when a brief has no
valid line; it is not a recommended size.

## The line

Put the line on its own, usually under a `## Budget` heading, with any
explanation on the lines after it:

```markdown
## Budget

Budget: 60 min, 30M tokens

Per turn, sized for what is left (review, one publish and CI).
```

A program reads it, so the form is exact. After trimming surrounding
spaces, the whole line must match:

```text
^Budget: [0-9]+ min, [0-9]+M? tokens$
```

- `Budget: ` is case-sensitive, with one space after the colon and after
  the comma.
- Minutes are a whole number from 1 to 525600.
- Tokens are a whole number above zero and at most 9007199254740991,
  either in full (`30000000 tokens`) or in whole millions with an
  uppercase `M` (`30M tokens`).
- A line inside a fenced code block (opened by three backticks or three
  tildes) does not count; the example above is fenced for that reason. An
  indented code block is not recognised, so a budget line indented there
  still counts.

These do not parse, and the turn then gets the fallback:

- bold or italics: `**Budget: 60 min, 30M tokens**`;
- a list item: `- Budget: 60 min, 30M tokens`;
- trailing text: `Budget: 60 min, 30M tokens per turn`;
- a heading: `## Budget: 60 min, 30M tokens`;
- a lowercase `m`, a decimal (`1.5M`) or a budget in prose.

If a brief has several valid lines, the last one wins. Keep one line in
the issue description. Linearbot carries the issue's line into compact
follow-up turns and ahead of truncated context, so those turns keep the
issue's budget.

## What is counted

Time starts when the execution starts. Tokens are the turn's own usage,
summed over the main thread and every subagent thread in the sandbox,
including cached input tokens; usage from earlier turns in the same sandbox
is subtracted per transcript.

Waiting is not free. A run that polls while it is queued (for a heavy-command
lease, CI or another run) spends a full-context model call on each status
check, and those calls count against the budget like any other work. Wait
with the loop in the persona's wait line. For a 30-minute berek gate, start
the Codex loop with `// @exec: {"yield_time_ms": 1200000}` and pass
`yield_time_ms: 1200000` to `wait` if the same cell is still running. Cap
each call at 20 minutes to leave time before the 30-minute execution silence
timeout. Codex 0.170.0 clamps the outer yield only if the host sets
`max_yield_time_ms`. Do not check or report status between polls inside the
loop.

## The alarm

The execution monitor checks each open Linear turn every minute. At 100% of
either limit it posts one alarm in the execution's issue thread and edits
that comment in place on repeats. The alarm gives time used, tokens used,
both limits and the last known push.

A failed usage read is posted there too, without waiting for a limit. It
says usage is unknown, never zero. A failure in the first 10 minutes of a turn, before
the sandbox and its first usage record exist, is not reported.

The alarm reaches the people watching the thread, not the running turn: a
turn reads the thread only after it ends. It does not cancel or restart the
run. Whether to continue, stop or restart with a narrower brief is the
coordinator's or a person's decision.

## Reading it from the run

The sandbox command `run-budget` prints
`used N of M tokens, T of U minutes` for the current turn. Each monitor
read leaves the turn's start and budget in the sandbox, and a bare
`run-budget` uses the latest one. Early in a turn, before the monitor's
first read, a bare call fails with "no budget context" or still shows the
previous turn's figures, which count from an earlier start; check again
later. Someone who knows the turn's start (for example from pixi-watch) can
pass it: `run-budget --started-at <RFC3339> --minutes <N> --tokens <N>`.
It exits non-zero when it cannot produce a total. The command exists only
in sandbox images built with porta #299 or later; on an older image, treat
it as unavailable usage.

A brief may also say to stop at its limit. Keep that instruction separate
from the budget line, name the declared finish (for example, green CI and an
exact-head accepting independent review), and stop there. Follow
[run-stop-rules.md](run-stop-rules.md), including pushed checkpoints at
least every 30 minutes and no new review round past a stop limit.
