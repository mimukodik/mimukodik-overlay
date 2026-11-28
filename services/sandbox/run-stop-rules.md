# Run stop rules

These rules apply to every run that runs a heavy step.
The persona's [Sandbox resources] rules still apply.

## Stop conditions

`run-guard` defines and enforces the numeric limits. Read it for the values.
The guard stops on these conditions:

- sustained memory PSI full pressure in the run's own cgroup;
- a new cgroup `memory.events` max, oom or oom_kill event;
- low node MemAvailable;
- any swap in use;
- low free space on the work disk;
- an external stop file at `$HOME/state/guard.stop`.

The node-wide OOM kill counter includes kills in unrelated cgroups.
The guard uses the run's cgroup events and memory pressure to detect threats
to the run during a node OOM.

The sandbox lane writes that external file to stop a run from the host.
Node memory and I/O PSI are capacity data. They do not stop the run by
themselves. The host watcher can use node pressure to write the stop file.
Follow the persona's guard-stop rule when `chk` prints a stop.

## Turn budget and pushed checkpoints

The turn budget and housekeeping rules apply to light runs too.

Use the brief's `Line: $<amount>` as the dollar limit for the turn and the
minutes in `Budget: <minutes> min, <tokens> tokens` as its time box.
[The brief format](brief-format.md) gives both lines. The execution monitor
still alarms on time and tokens, including cached input. A dollar line on
its own leaves the monitor at its fallback of 120 minutes and 60M tokens.

Waiting is not free: every status check while queued for a lease, CI or
another run is a full-context call that counts against the budget. Wait in
one call: in Codex, the loop in the persona's wait line; never one status
check per call.

Before each heavy step and before each review, run
`run-budget --usd --line <amount> --next-step <estimate>`. Pass both values
in USD without dollar signs. The helper adds this turn's estimated spend
and the estimate for the next step, then prints the comparison.

- Exit 0 means the step fits within the dollar line. Proceed if the time box
  and guard also allow it.
- Exit 2 means the arguments are invalid. Correct them and check again.
- Exit 3 means the step exceeds the dollar line. Stop, push a checkpoint
  where the stop rules allow it, and report the comparison.
- Exit 4 means usage is incomplete or unreadable. Hold the step, report the
  reason, and check again once the current turn's usage is readable. Ask the
  coordinator if usage stays unavailable.

Early in the turn the monitor may have supplied no context or left the
previous turn's context in place. Wait for the current turn's context before
using the figure. The monitor alarm reaches people watching the issue.
Follow any stop instruction in the brief when the time box or another
declared limit is reached. Push a checkpoint where allowed and report the
state before asking to continue.

After each rejected review or other review with findings, record the
reviewed commit and the classified findings on the issue before starting
a fix round. Use the issue's review history and any reviews linked from
it to compare findings across turns.
If a finding repeats a class from an earlier review on the same issue, park
the run before starting a fix round. Push a checkpoint, post both findings
and their shared class on the issue, and ask the coordinator for a design turn.

Commit and push intentional work at least every 30 minutes while making code
changes.
After every completed set or checkpoint commit, push the issue branch with
`git push -u origin <branch>` as described in `berek-delivery`. A checkpoint
push needs no PR, review or verdict. Push promptly because a paused sandbox
and its state volume are deleted once the pause exceeds the configured idle
retention (berek `apiRs.sandboxIdleRetentionSecs`), or immediately when the
issue goes Done or Canceled. Fix rounds commit on top. Never amend or rebase
a pushed checkpoint.

Name the pushed SHA in the turn-end report. If commits remain unpushed,
say so in the first line. Follow the pre-push refusal and guard-stop rules.
Do not start another review round after a brief's stop limit. Stop at its
declared acceptance boundary without polishing rounds.

End every turn-end report on the issue with the `total:` line from
`run-budget --usd`. If the total is unreadable, end with the reason instead.
Keep the incomplete marker on a partial total. If a budget check earlier in
the turn could not read complete usage, say so even if the final read works.

## Run housekeeping

- Leave work in place. Never run `git stash`.
- Never run `rm` with a variable, glob, or command substitution (`$(...)`).
- Kill only PIDs that this run started.
- Take timestamps for reports and receipts from `date -u`.
- Quote the tool's summary line when reporting the result. If it printed no
  summary, quote the diagnostic. A bare exit code is insufficient.
- Investigate CI failures and fix their cause. Never rerun CI until it turns green.

## Writes and scratch cap

Use one scratch directory per run: `SCRATCH=/tmp/<issue-id>-scratch`.
Put all temp directories, `RUNNER_TEMP`, moved-aside output and bulky logs
under `$SCRATCH`. Reuse one temp directory per job kind instead of creating
a new one per job. Do not run delete commands on scratch yourself; the
sandbox's command review refuses `rm -rf`. Cleanup that a repo's own tools or
`run-guard` do is fine.

Keep everything the run needs after a stop in `$HOME/state/<issue-id>/`, with
the identifier as Linear prints it (`$HOME/state/BER-1981/`). That covers the
PR files (both briefs, evidence, verdict, the left-to-CI list, the CI log),
review probes and receipts. It is the `<artifacts>` directory that
berek-delivery names. A sandbox restart, such as after a turn is stopped,
keeps `$HOME/state` and the workspace but empties `/tmp`, so a file kept only
under `$SCRATCH` is gone afterwards. Keep bulky output that a rerun can
regenerate in `$SCRATCH`, so the state volume does not fill.

Before a heavy step, `chk` stops the run if scratch is over `SCRATCH_CAP_GIB`.
The default cap lives in `run-guard`.

## Start, check and end

Source the guard before the first heavy step. Use bash:

```bash
BD=/home/agent/github/mimukodik/mimukodik-overlay/.agents/skills/berek-delivery/scripts
SCRATCH=/tmp/<issue-id>-scratch
mkdir -p "$SCRATCH" "$HOME/state/<issue-id>"
G=$HOME/state/<issue-id>-guard
. "$BD/run-guard"
```

Run the steps in the same shell that sourced the guard.
`chk` and `GUARD` exist only in that shell. Call `chk <step-name>` before each
heavy step (install, each gate job and each browser run).
End with `kill "$GUARD"; psi_summary`. Put the summary line in your reply.
Start that reply line with `guard-summary:`.

## Leases and tool preflight

Call `pnpm`, `npm` and `cargo` directly. Their shims take a lease per command.
For other heavy commands, use `heavy -- <command>`. `--mem <GiB>` is optional:
leave it out unless an exit-75 message asks for a smaller lease or the command
is known to need more than the default.
`heavy` wraps one command, never a shell or a multi-step script.
Do not wrap a `pnpm`, `npm` or `cargo` call in `heavy`.
`bash scripts/with-node.sh node <one script>` counts as one command.

A helper's refusal is not automatically a stop. When the refusal names an
allowed form, switch to that form and carry on: `heavy` refusing
`node --test` and saying to call `pnpm` directly is an instruction, not a
blocker. Stop and reply with the refusal's output only when it names no
alternative. A brief that says to stop on any helper refusal is qualified by
this rule.

Set an expected result for each tool check. Before a step needs a tool,
follow berek-delivery's tool preflight and Left-to-CI rules in `SKILL.md`, under "Implementation preflight".
That procedure covers the check command, the repo's setup and re-check,
the image-gap comment, and checks left to CI.
Route the image-gap comment to the platform lane.
Only a missing tool that blocks the implementation itself ends the run.
