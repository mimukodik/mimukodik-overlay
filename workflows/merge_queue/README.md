# Merge queue v1

`merge_queue.py` registers one principal workflow, `workflow-merge-queue`.
Its UTC `*/2 * * * *` schedule polls every two minutes. An input without a
PR is a tick; the tick reserves the FIFO head before starting a land run.
There is no webhook or opt-in label. Nothing in this implementation writes
labels or pushes main. `merge-train.ts` remains the manual fallback.

An open PR enters when it is ready (not draft), targets main, is not on a
`merge-train/*` branch, has no `hold` label and its current head has a green
full CI verdict. Latest-run selection, light-plan handling, skip markers
and gate coverage follow `scripts/merge-train.ts`. Success, neutral and
skipped conclusions pass; a skipped workflow does not cover a gate that
actually ran on the member. Green completion order uses the selected
runs' latest `updated_at`, the completion timestamp available on Actions
workflow-run responses. Equal times are ordered by PR number.

The review gate is a convention: a PR marked ready by mistake lands once
it is green. `hold` and draft are the guards. Stacked PRs targeting another
branch stay out. A push removes the old FIFO entry until the new head is
full green, at which point it re-enters at the back. A red train does
not repeatedly rebuild the same member head: that head is retained in the
lane record until a different green head qualifies. Temporary hold, draft
or squash-text withdrawal releases the lane without consuming the head;
removing the hold, marking ready or fixing the text permits re-entry.

## Setup (admin-owned; not performed by this build)

Create Greg's second GitHub App and install it on agent-native only. Give
it Contents write, Pull requests write, Actions write, Workflows write,
Commit statuses write, Checks read and Metadata read. Create the Console
broker credential `merge-queue-github` with App ID, installation ID and PEM.
Do not put credentials in this repository.

In berek `centaur/perms.json`, define static secret
`workflow-merge-queue-github-token`, sourced from that token broker. Replace
`GITHUB_TOKEN` in the Authorization header. Permit api.github.com GET only on exact
`/repos/mimukodik/agent-native` (the settings read). Under that root, permit
GET, POST, PATCH, PUT and DELETE on exact `/merges`, and on the bare bases
and descendants of `/pulls`, `/git`, `/actions/runs`, `/commits`, `/statuses`
and `/compare`, matching segment boundaries (berek#289). No other routes
or methods are granted; `/merges/extra` and `/pullsx` are refused. Assign
only that secret through role `workflow-merge-queue` to the principal. An admin applies `centaur/scripts/apply-perms.sh`. Do not grant
a Porta key, Linear credential or webhook secret. Enable principal workflow
hosting (`apiRs.workflowHostSandbox=true`).

Commit statuses link to the train draft PR when one was opened, otherwise
to the failing Actions run named by the outcome when available. With neither,
the status omits `target_url`. Train PR bodies contain the full workflow task
ID for finding the run in the Console's workflow list. No per-run Console URL
or deployment setting is needed. The client uses literal `Bearer GITHUB_TOKEN`,
replaced by the proxy; no real token is loaded here.

## Durable execution

One record, `slots:agent-native`, contains `fifo`, `holder` and `finished`.
All mutations use compare-and-swap and `notify_slot="agent-native"`.
`holder=null` releases the lane while preserving queued entries and finished
heads. A holder records the PR, pinned head, reservation time and task ID.
An unclaimed `starting` reservation expires after ten minutes. A tick reserves
a fenced recovery for a dead holder, even with an empty FIFO: it reconciles
any landed commit and status, closes every train PR on all three possible
attempt refs, deletes those refs, then releases the holder while preserving
the FIFO. Recovery never builds or lands; a later tick may start the next
member. The holder saves tested train metadata and typed terminal results for
recovery, including red-head suppression. One bounded
`last_recovery` receipt permits replay after the release CAS. A live holder
waits on the slot bell with a 60 second timeout fallback. Only the FIFO head
may land. Only typed RED outcomes consume a head in `finished`.

Train refs are `merge-train/q-<pr>-<12-char head>-<attempt>` for attempts
0–2. Each has a draft PR to main for pull-request CI. The queue subscribes
to `github_ci` before reading train runs. `merge-queue-bell` belongs to the
subscriber's namespace; shared topic matching allows the forge receiver to
ring it. Each wait uses one durable event wait with a timeout of at most
60 seconds,
logging and checkpointing `reason=bell` or `reason=timeout`. This timeout is
the fallback wake; there is no second sleep or concurrent RPC. CI checks
its absolute 60 minute deadline before accepting a verdict after a wake,
and caps each wait by the remaining time. Cancelled runs
get one rerun; the run attempt must advance before another cancellation
counts. A notified CAS records rerun intent before dispatch. A restart or
unknown response reconciles and waits for positive attempt advancement;
unchanged `run_attempt` never authorizes another POST. If advancement
cannot be resolved by the deadline, the outcome is explicitly uncertain.
Main movement allows two rebuilds. Merge uncertainty is reread
before up to six attempts with backoff. The hour's :40–:05 image window
uses `sleep_until` and then rechecks the member and tested tree.

All GitHub mutations use one typed intent journal in the holder. Ref create,
train merge, draft PR create, rerun, squash, status, PR close and ref delete
record the method, path, payload, pins, unresolved state and dispatch count
by notified CAS before transport. There is no second write path. Replay and
recovery read the intent and reconcile GitHub state first. Positive absence
permits a bounded resend for ordinary resources (three dispatch reservations
per intent). A rerun with an unchanged attempt remains unknown and is never
resent. A closed matching train PR still proves that its create occurred.

Squashes use separate numbered intents, at most six per land run across
replay and rebuilds. Each intent retains base, head and tested tree. Image
waits and main-change decisions allocate none. An intent can consume budget
even if the process dies before transport, so the bound is conservative.
Reconciliation reads try at most three times per invocation, with durable
one/two second backoff. A known landing is verified against exact parents
and tree before its intent resolves. If reads stay unavailable, STOP reports
pending verification and retains the holder, train evidence and unresolved
intent for recovery; no further squash, cleanup or release discards it.

Observed red and landed dispositions are CAS-published before cleanup.
Recovery uses the disposition or reconstructs it from train CI and saved
intent/train metadata before removing evidence. Ordinary runs and recovery
share one error-collecting completion path. Each status, PR close and ref
delete is isolated: remaining cleanup is attempted after an error, release
is last and preserves FIFO/finished data, and aggregated errors fail loudly.
A bounded completion receipt preserves the journal for a release/checkpoint
replay. Terminal cleanup errors require operator follow-up; they do not
silently claim success. Pending verification is retained instead of being
misreported as a completed refusal. Parent/tree mismatch logs
`STOP: main <sha> untested`; no automatic revert is attempted.

## Proof boundary

The tests use a fake context and httpx MockTransport only. They exercise
checkpoint replay, interrupted writes, CAS conflicts and overlapping ticks.
They do not prove database transactions, live bell delivery, proxy grants,
App-triggered CI, deployment or a real landing. The first authorized steel
thread must establish those, including a bell wake and the App's ability
to open draft train PRs and write commit statuses. No grant or App setup,
deployment, real GitHub mutation or steel thread belongs to this build.
