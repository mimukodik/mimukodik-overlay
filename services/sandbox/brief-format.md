# Execution brief budget

Every execution brief states a dollar line and a monitor budget. The
coordinator sizes both for the work left in the turn. The dollar line
bounds spend. The minutes in the monitor budget set the time box.

## The two lines

Put both lines on their own outside fenced code blocks, usually under a
`## Budget` heading. Put any explanation or source for the estimates below
the lines.

```markdown
## Budget

Line: $8
Budget: 60 min, 30M tokens

Per turn, sized for what is left (review, one publish and CI).
```

Use `Line: $<amount>` for the USD amount, such as `Line: $8` or
`Line: $8.50`. The run takes that amount from the brief. The monitor
still reads only `Budget:` and alarms on time and tokens. Without a valid
`Budget:` line it falls back to 120 minutes and 60M tokens, even if the
brief gives a dollar line. Size the token alarm from measured usage for
similar work when available.

The monitor requires this exact form for `Budget:` after trimming
surrounding spaces:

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

These forms do not parse:

- bold or italics: `**Budget: 60 min, 30M tokens**`;
- a list item: `- Budget: 60 min, 30M tokens`;
- trailing text: `Budget: 60 min, 30M tokens per turn`;
- a heading: `## Budget: 60 min, 30M tokens`;
- a lowercase `m`, a decimal (`1.5M`) or a budget in prose.

If a brief has several valid `Budget:` lines, the last one wins. Keep one
of each line in the issue description. Linearbot carries the `Budget:`
line into compact follow-up turns and ahead of truncated context.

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

## Checking from the run

Before each heavy step and before each review, use
`run-budget --usd --line <amount> --next-step <estimate>`, for example
`run-budget --usd --line 8 --next-step 2`. Pass USD amounts without dollar
signs. Exit 0 means the step fits. Exit 2 means correct the arguments and
check again. Exit 3 means stop because it exceeds the dollar line. Exit 4
means hold the step because usage is incomplete or unreadable. Follow the
[run stop rules](run-stop-rules.md) for checkpointing and reporting. End the
turn report with the total from `run-budget --usd` or the reason the total
could not be read.

To read the monitor's time and token usage, a bare `run-budget` prints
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

Name the declared finish, for example green CI and an accepting independent
review on the published commit. Put any additional stop instructions below
the two lines. Use “follow the run stop rules” for shared housekeeping.
