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

Configure `MERGE_QUEUE_RUN_URL_TEMPLATE` on the workflow host with the
installation's HTTPS run-detail URL, containing `{task_id}`. Land inputs
fail before taking the lane if no HTTPS URL is configured. A configured
template without the literal `{task_id}` placeholder is rejected. Commit statuses
link to this URL. Tick inputs do not need the URL. The client uses literal
`Bearer GITHUB_TOKEN`, replaced by the proxy; no real token is loaded here.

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

Steps checkpoint reads and writes. Before repeating an uncheckpointed
create, status or squash write, the queue reconciles GitHub state. At the
uncheckpointed squash boundary it first reconciles an existing landing;
otherwise it reads ownership, main/member/train pins, eligibility, CI,
coverage, squash text and the image window fresh. Rebuild and wait results
return to checkpointed control flow without consuming a merge attempt.
The post-landing parent/tree checks remain required.
Cleanup closes train PRs, removes train refs and releases the holder even
when status reporting fails; cleanup errors are logged and fail the run.
A landed parent/tree mismatch produces `STOP: main <sha> untested`, an
error log and failure status. No automatic revert is attempted.

## Proof boundary

The tests use a fake context and httpx MockTransport only. They exercise
checkpoint replay, interrupted writes, CAS conflicts and overlapping ticks.
They do not prove database transactions, live bell delivery, proxy grants,
App-triggered CI, deployment or a real landing. The first authorized steel
thread must establish those, including a bell wake and the App's ability
to open draft train PRs and write commit statuses. No grant or App setup,
deployment, real GitHub mutation or steel thread belongs to this build.
