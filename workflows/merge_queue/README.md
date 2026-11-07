# Merge queue v1

`merge_queue.py` registers one principal workflow, `workflow-merge-queue`.
An input without a PR is a tick; the tick reserves the FIFO head before
starting a land run. Three things start a tick:

- the `merge-queue` webhook, on a GitHub event that can admit a PR (below);
- a land run, as soon as it releases the lane after its head landed, went
  red or was merged outside the queue, so the next PR in the FIFO starts
  without waiting; a `release_stop` run, after a person releases a STOP;
- the UTC `*/30 * * * *` schedule, the backstop for missed deliveries, a dead
  holder and an expired reservation. A PR that a missed delivery should
  have admitted waits at most 30 minutes, and a dead holder's STOP status
  or an unclaimed reservation's reap waits for the same tick.

There is no opt-in label. Nothing in this implementation writes labels or
pushes main. `merge-train.ts` remains the manual fallback.

## Entry events

A PR newly qualifies when a workflow run on its head completes, when it is
marked ready, when `hold` comes off, or when its base changes to main. The
webhook's edge filter, `ENTRY_EVENTS` in `merge_queue.py`, matches those
events for `mimukodik/agent-native`:

- `workflow_run` `completed` with conclusion `success`, `neutral` or
  `skipped`, whatever event started the run: the member verdict reads every
  run on the head and passes all three (a failed run cannot admit anything);
- `pull_request` `ready_for_review` (it also starts `ci.yml`, but a head
  already green from a full run needs no new run);
- `pull_request` `unlabeled` with the label `hold`;
- `pull_request` `edited` with a base change.

Opening, reopening or pushing to a head that is already green, with no new
run, is left to the schedule. The filter is a coarse wake: it also admits
completions on train heads, on PRs that are still pending elsewhere, and on
main. The tick reads the current state and does nothing when nothing
qualifies.

api-rs evaluates the filter in-process after the signature check and answers
other deliveries with `200 filtered` without creating a run, so they start
no sandbox.

Only a land run whose head can no longer be chosen unchanged starts the
next tick: a landed or merged PR is no longer open, and a red head's SHA is
held in `finished` until the PR's head changes. A withdrawn or refused head
stays eligible, so its release starts nothing, or the tick would choose it
again at once and loop. With fresh reads and no change to the candidates, a
release chain therefore ends at the first release that does not retire its
head. A tick that replays an older `/pulls` checkpoint can choose a PR that
has landed since; its land run finds it merged outside the queue,
releases and requests a fresh tick, which cannot choose the closed PR again
but may advance another eligible PR.

Events on `merge-train/*` branches pass the filter, because the filter has
no negation, but the handler drops them before any read: the land run waits
for its own train's CI, so a train event never admits anything. Letting it
in would close a loop, as a late train completion after a refused squash
would choose the unchanged refused head again and build the next train.
`X-GitHub-Delivery` is the idempotency key, so a redelivery does not start
a second tick. Concurrent ticks are safe: the lane
record changes only by compare-and-swap and a land start has its own
idempotency key.

Each tick checkpoints only the candidate PRs, projected to the fields the
entry rule reads, not the whole `GET /pulls` answer (93 KB for 3 open PRs on
2026-11-07). The entry rule still runs on the checkpoint, so a checkpoint in
the old full format replays correctly.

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

## Webhook setup (admin-owned; not performed by this build)

The webhook is `POST https://hq.berek.dev/api/webhooks/merge-queue`. api-rs
verifies `X-Hub-Signature-256` with its environment variable
`MERGE_QUEUE_WEBHOOK_SECRET`. These steps are required, in this order:

1. Run berek's `scripts/mint-merge-queue-webhook-secret`. It creates the
   1Password item `MERGE_QUEUE_WEBHOOK_SECRET` and puts the value on the
   clipboard. On the `mimukodik-merge-queue` App, set the webhook URL above,
   paste the secret, and subscribe to Pull request and Workflow run.
2. Merge the berek change that adds an Exact path for that URL to api-rs in
   the `berek-centaur-workflow-webhooks` Ingress and maps the item into
   `centaur-infra-env`. Then force-sync that ExternalSecret and restart
   api-rs, which reads the variable only at start.
3. Check a real delivery: the App's recent deliveries show `202` for an
   admitted event, and a tick run with webhook input exists.

Before step 2 is live, a delivery gets `404` (no route), then `500` (signed
but no variable) or `401` (unsigned). Nothing is admitted through the
webhook, and the schedule still admits PRs.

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

One record, `slots:agent-native`, contains `fifo`, `holder`, `finished`,
`terminal` and separate `errors`. All mutations use compare-and-swap with
`notify_slot="agent-native"`. A terminal value has one tag and its text/URL,
associated with the task ID: landed, red, refused, withdrawn, merged-outside,
uncertain or stop. Success and status text are derived from that value;
there is no second result/disposition or completion receipt. Known terminal
facts cannot be downgraded by storage/reporting errors. A terminal CAS error
is reconciled by a read before retry; diagnostics remain separate.

`holder=null` releases the lane without deleting FIFO/finished/terminal data.
A new claim resets the prior task's terminal/errors. Only RED consumes a head
in `finished`. An unclaimed starting reservation expires after ten minutes.
A live holder is waited on through the slot bell and its 60 second timeout.

**V1 has no automatic dead-holder recovery.** A tick marks a dead holder's
lane stopped, logs its full task ID at error level and posts a failure status:
`STOP: queue run <task_id> died, needs a human`. It preserves the holder,
known terminal (including RED), train PR, refs and intents, and starts no new
run. Later ticks keep STOP and reconcile only the STOP status. No build
reconstruction, takeover or cleanup occurs. The stopped-lane journal permits
only a status mutation. Human intervention is required as described below.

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
before up to six attempts with backoff. The image window, from 20 minutes before to 5 minutes after the berek CI maintenance timer (05, 11, 17 and 23 UTC),
uses `sleep_until` and then rechecks the member and tested tree.

All GitHub mutations use one typed intent journal in the holder. Ref create,
train merge, draft PR create, rerun, squash, status, PR close and ref delete
record the method, path, payload, pins, unresolved state and dispatch count
by notified CAS before transport. There is no second write path. Replay of the same task reads the intent and reconciles GitHub state first. Positive absence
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
intent for same-task replay or human inspection; no further squash, cleanup
or release discards it.

Red and landed facts are published before cleanup through the single terminal
writer. Same-task replay of an already terminal run goes directly to completion;
it never reconstructs abandoned build intents. Ordinary completion isolates
status and individual close/delete errors, attempts remaining cleanup, then
releases by CAS. Release atomically preserves RED suppression and the terminal;
errors fail loudly without replacing the terminal. Replay after release reads
that same terminal, not an extra completion receipt.

A member already merged with no squash intent of this run ends as
`merged-outside`: status says the queue did not verify it. Own train resources
are cleaned and the lane releases. This never fabricates a tested tree or a
pending verification. An own unresolved squash instead remains `uncertain`,
retaining pins, holder and evidence until same-task replay can verify it or a
dead-task STOP requires a human. No automatic revert is attempted.

## Human release of a STOPped lane

The Console at `/console/workflows/merge_queue` lists runs and can force-start
the configured schedule input. Its button cannot supply custom release input:
`Console::WorkflowsController#force_start` passes the stored schedule input,
not request parameters. Use the existing api-rs workflows API instead; it accepts
an object input and an authenticated caller authorized to start `merge_queue`.
With this workflow version installed, the operator needs no further code,
grant change or new secret for this path.

1. Inspect the dead task and logs in the internal Console, and the member,
   train draft PR and refs in GitHub. The train body contains the full task ID.
   Do not assume that a stopped run either landed or did not land. Verify any
   possible squash's parent/tree against the saved train evidence.
2. Hold the member or keep it in draft while deciding what may re-enter. In
   particular, hold a red or unverified head before releasing: manual release
   preserves `finished` exactly and does not infer a dead run's result. Manually
   close the train PR(s) and remove the deterministic train refs after inspection.
   The release action never removes these resources for you.
3. With the existing installation API URL and authorized operator token, start
   a new run with the exact dead task ID (not a run attempt ID):

   ```sh
   curl --fail-with-body "$CENTAUR_API_URL/api/workflows/runs" \
     -H "Authorization: Bearer $CENTAUR_API_TOKEN" \
     -H "Content-Type: application/json" \
     --data '{"workflow_name":"merge_queue","input":{"release_stop":"<dead task_id>"}}'
   ```

The handler refuses a different current holder, a non-STOPped holder or a still
active task. Correct input releases only that holder by CAS, preserves FIFO,
`finished`, terminal and errors, and performs no GitHub write. It then
requests one idempotent tick for the next eligible FIFO member; if that start
fails, the schedule picks it up. If the holder
changed while the request ran, the CAS rereads before deciding; it cannot clear
a successor. Wrong/retried input is a refused workflow run, not blanket unlock.

Source evidence at Porta `origin/deploy`: Console routes :49–53 and controller
:83–93; `centaur-workflows/src/lib.rs` CreateWorkflowRunRequest :354–365 and
create_run/create_button_run :851–887 preserve input; api-rs
`centaur-api-server/src/routes.rs:3935–3950` authenticates/authorizes the named
workflow before creating the run. The existing workflows-v2 documentation
:365–374 demonstrates this API with JSON input. No live API request was made.

## Proof boundary

The tests use a fake context and httpx MockTransport only. They exercise
checkpoint replay, interrupted writes, CAS conflicts and overlapping ticks.
They do not prove database transactions, live bell delivery, proxy grants,
App-triggered CI, the operator API path in a live installation, deployment or
a real landing. The first authorized steel
thread must establish those, including a bell wake and the App's ability
to open draft train PRs and write commit statuses. No grant or App setup,
deployment, real GitHub mutation or steel thread belongs to this build.
