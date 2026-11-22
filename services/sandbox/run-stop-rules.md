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

The rules in this section apply to light runs too.

Every execution brief states its budget on one line, outside any fenced
code block, sized by the coordinator for that issue:

```markdown
Budget: 60 min, 30M tokens
```

[brief-format.md](brief-format.md) gives the exact form the program parses.
The coordinator sets the token figure to the measured median of earlier
runs of the same kind. Name the measurement source on its own line after
the budget line so the parser can still read `Budget:`.

A brief without a valid line falls back to 120 minutes and 60M tokens. The
budget covers one turn, summed over the main thread and every subagent,
including cached input tokens.

Waiting is not free: every status check while queued for a lease, CI or
another run is a full-context call that counts against the budget. Wait in
one call: in Codex, the loop in the persona's wait line; never one status
check per call.

Run `run-budget` before a heavy step and before starting a new review round.
It prints `used N of M tokens, T of U minutes`, using the turn's start and
budget that the monitor leaves in the sandbox when it reads the turn. Early
in a turn, before that first read, it can fail with "no budget context" or
still show the previous turn's figures, which count from an earlier start;
check again later. A failed read means unknown usage; report it in the
thread and do not treat it as zero. The program posts or edits an alarm at either limit; it never
stops the run. Follow an explicit stop instruction in the issue when it
reaches its limit; otherwise push a checkpoint, post the state, and ask for
the coordinator's decision before starting another work or review round.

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
