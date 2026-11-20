# Merge queue v2: natural batching

`merge_queue.py` registers one principal workflow, `workflow-merge-queue`.
An input without members (or a legacy PR) is a tick. When the lane is free,
the tick reserves the eligible FIFO entries, up to `TRAIN_CAP = 4`, before
starting a land run. A lone eligible PR starts immediately; there is no
minimum count or batching timer. PRs admitted during a train wait for the
next train. Each train pays for one combined CI run. Three things start a tick:

- the `merge-queue` webhook, on a GitHub event that can admit a PR (below);
- a land run, after release when any member retired its head (landed, red
  alone, merged outside), the bisect state changed, or landing was partial;
  a `release_stop` run, after a person releases a dead-holder STOP;
- the UTC `*/30 * * * *` schedule, the backstop for missed deliveries, a dead
  holder and an expired reservation. A PR that a missed delivery should
  have admitted waits at most 30 minutes, and a dead holder's STOP status
  or an unclaimed reservation's reap waits for the same tick.

There is no opt-in label. Nothing in this implementation writes labels or
pushes main. `merge-train.ts` remains the manual fallback.

## Entry events

The webhook's edge filter, `ENTRY_EVENTS` in `merge_queue.py`, wakes the
queue for these events on `mimukodik/agent-native`:

- `workflow_run` `completed` with conclusion `success`, `neutral` or
  `skipped`, for a workflow in `ENTRY_WORKFLOWS` (`logic.py`, today only
  `.github/workflows/ci.yml`), started by a `pull_request` event;
- `pull_request` `unlabeled` with the label `hold`;
- `pull_request` `edited` with a base change.

A body-only fix, such as adding an accepted verdict to an already-green
head, waits for the 30-minute schedule (or another entry tick). `edited`
without a base change stays out of `ENTRY_EVENTS`: `pr-open --update` edits
the body on every push, and waking on those edits would restore the no-op
ticks BER-1733 removed.

`ready_for_review` is dropped: drafts run CI's light plan, and marking a PR
ready starts full `ci.yml`; that run's completion wakes the queue.
`workflow_dispatch` completions are also dropped. In the 24 hours to
2026-11-09 06:26Z, all 22 ready events and all 4 dispatched CI completions
(2 on main, 2 on PR branches) started nothing. The same window had 48 no-op
PR CI completions, 33 train CI completions and 9 hold removals; PR CI and
hold removal also started 14 and 16 lands respectively, so those entry
classes stay. Done-when 4 is "no avoidable no-op ticks": `entry_missed` is 0,
and every no-op class the receiver can identify from the payload is dropped,
subject to the named filter limit below. The `*/30` schedule stays as the
backstop.

`ENTRY_WORKFLOWS` names the workflows whose completion can make a PR head
green, and `ENTRY_EVENTS` is built from it. Only `ci.yml` is in it because
it is the run that finishes last: on all 27 heads the queue landed from
2026-11-07 05:37Z to 2026-11-08 05:37Z, the last run to finish before the
head went green was `ci.yml`. Where `plan-preview.yml` looked last (7
heads), it was a skipped teardown created 2 to 14 s before the land, next to
the real trigger, and `ci.yml` had finished 1 to 150 minutes earlier. The
side workflows (`plan-preview.yml`, `chat-template-e2e.yml`,
`changeset-check.yml`) and main's `push` runs of `deploy-images.yml` used to
pass the filter and started about 280 of the window's 381 webhook ticks; 2
of those started a land, both teardowns of the kind above.

`NON_GATING_WORKFLOWS` (`logic.py`, today only `plan-preview.yml`) names the
workflows that don't guard main. `latest_runs` drops their runs, so they
never decide a verdict, gate coverage or `green_completed`. Removing `hold`
starts both a tick and a plan-preview teardown that runs for about 12 s;
while the teardown counted, the tick read the head as `pending`, and nothing
re-ticked when it finished (BER-1894). Any other workflow gates admission
until it is added to `NON_GATING_WORKFLOWS`.

The event check excludes `ci.yml`'s daily `schedule` run on main and every
trigger other than `pull_request`; `ci.yml` has no `push` trigger, so main's
push runs are excluded by the path. A head greened by a side workflow or a
dispatched `ci.yml` run gets no entry tick from that completion. The next
tick of any kind can admit it, at worst the `*/30` backstop, so a miss costs
up to 30 minutes of entry latency and never leaves a PR stuck.

When a tick starts a land, it reads the run that made each member's head
green (the latest-finishing selected run, the one `green_completed` reads).
If that run's `path` is outside `ENTRY_WORKFLOWS` **or its `event` is not
`pull_request`**, and the land starts more than 120 s after the run's
`updated_at`, the tick logs `merge_queue_entry_workflow_missed` and adds
`{pr, head_sha, path, run_event, waited_s}` to `entry_workflow_missed` in its
output (always present, `[]` when nothing missed). This includes a head
made green by dispatched `ci.yml`. The existing Actions runs read already
returns `event`; `admission_run` retains it in the tick checkpoint, with no
new GitHub read. Old checkpoints missing `path` or `event` count
conservatively when the remaining fields do not prove an entry completion;
the unknown fields are `null` in the record (`run_event` stores the run's
`event`).

The output lands in
`absurd.t_centaur_workflows.completed_payload->'output'`, where the 24-hour
count reads it. The 120 s keeps out a side run that finishes just before
the land; plan-preview teardowns never reach this check, because
`latest_runs` drops them. `waited_s` uses the tick's checkpointed clock, so
replay records the same value. The record may over-count: it is taken per
land start, so a head that waited behind a busy lane, or that a retry or
bisect starts again, can count, with lane wait included in `waited_s`.

An already full-green head marked ready is an **unmeasured case** bounded
by the 30-minute backstop. The tick reads current PR state and CI runs,
which do not identify when a ready/draft transition happened; PR
`updated_at` also changes for unrelated edits. We add no transition-history
read. This is rare because drafts normally have only a light plan, and
ready starts full CI. The case to watch is a green head converted to draft
and back without a push. Opening, reopening or pushing an already-green
head with no new run is also left to the schedule. A zero miss record does
not prove these unmeasured transitions never waited. The filter remains a
coarse wake: it admits PR CI completions while other gates are pending and
hold removals while a PR is otherwise ineligible. The tick reads current
state and does nothing when nothing qualifies.

api-rs evaluates the filter in-process after the signature check and answers
other deliveries with `200 filtered` without creating a run, so they start
no sandbox.

A release requests an idempotent tick only when any member retired its
head, any bisect change (including withdrawal/refusal pruning), or a partial
landing. Withdrawn and refused trains with none of these changes request nothing, so unchanged inputs do
not form a release loop. Replays request the same tick key. A stale tick
checkpoint can still reserve an already merged PR; the land run marks it
merged outside, releases, and requests a fresh tick.

**Named filter limit:** completions on `merge-train/*` branches pass the
filter, because Porta's filter grammar has no negation (`any`/`all` with
`equals`, `contains`, `prefix`, `in`, `exists`). No Porta edit belongs to
this change. The handler drops train events before any read: the land run
waits for its own train's CI, so a train event never admits anything.
Letting it admit would close a loop, as a late train completion after a
refused squash would choose the unchanged refused head and build another
train. BER-1895 step 6 restructures `ci.yml`; if train runs then complete
under a distinct workflow, a positive workflow-path filter can drop them
without a Porta edit.
`X-GitHub-Delivery` is the idempotency key, so a redelivery does not start
a second tick. Concurrent ticks are safe: the lane
record changes only by compare-and-swap and a land start has its own
idempotency key.

Each tick checkpoints only the candidate PRs, projected to the fields the
entry rule reads, not the whole `GET /pulls` answer (93 KB for 3 open PRs on
2026-11-07). Inside that read step, `accepted_review` checks the body and
`entrant` stores only its small `review` result, never the body. Legacy full
checkpoints are checked on replay; old projections without a review result
fail closed.

An open PR enters when it is ready (not draft), targets main, is not on a
`merge-train/*` branch, has no `hold` label, its current head has a green
full CI verdict, and its body's first fenced `json` block is an object with
`verdict == "ACCEPT"` and `accepted_commit` equal to the current full
40-character head SHA. Latest-run selection, light-plan handling, skip markers
and gate coverage follow `scripts/merge-train.ts`. Success, neutral and
skipped conclusions pass; a skipped workflow does not cover a gate that
actually ran on the member. Green completion order uses the selected
runs' latest `updated_at`, the completion timestamp available on Actions
workflow-run responses. Equal times are ordered by PR number.

The body-verdict rule fails closed. A missing or
null body or absent `json` fence returns `no-block`; an unclosed fence,
unparsable JSON (including non-JSON `NaN`/`Infinity` constants) or a
non-object returns `malformed`; a missing verdict or
any verdict other than `ACCEPT` returns `not-accepted`; a missing
`accepted_commit`, abbreviated SHA or different commit returns `other-commit`.
Only the first triple-backtick `json` block counts, including Markdown
fences indented by up to three spaces, even if a later block accepts the head.
Literal JSON examples inside other fenced code blocks do not count as review
blocks.
The queue also checks the paginated GitHub reviews and pending user and
team review requests. A reviewer's latest decision of CHANGES_REQUESTED
blocks admission, even on an older head. Approval or dismissal clears the
objection. Commented and unpublished reviews leave the last decision in
place. The queue reads reviews again at squash dispatch, including before
the asynchronous fallback for stacked PRs. The `post-merge-review` label
tracks human follow-up.

The squash window starts with the PR-details read of `requested_reviewers` and `requested_teams`, then spans the reviews read, the journal’s compare-and-set (CAS), and the merge request. The regular path reads PR details at `workflows/merge_queue/effects.py:427`, writes the journal at line 428, and sends at line 430. The stacked fallback reads PR details at line 303, calls the review check at line 315, writes the journal at line 317, and sends at line 319. Both checks read the published reviews at `workflows/merge_queue/engine.py:142`. GitHub can finish the stacked merge in the background. Reading requests first can miss a request added before the reviews read. Reading reviews first can miss a `CHANGES_REQUESTED` published before the requests read because GitHub removes the [pending request on submission](https://docs.github.com/en/rest/pulls/review-requests#get-all-requested-reviewers-for-a-pull-request). The [merge API](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request) pins the head `sha` and has no review-state condition. Atomic enforcement requires GitHub-side required reviews through [branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule) or [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets), available for private organization repositories on GitHub Team and Enterprise. [BER-2312](https://linear.app/3px/issue/BER-2312/design-one-state-model-for-the-merge-queue-with-owed-dispatches-as) owns reading requests and reviews together in one GraphQL query and moving the intent write ahead of that read.

Each tick includes `review_refused` (always present, `[]` when empty).
For an otherwise candidate and green PR it reports `{pr, head_sha, reason}`
for a body verdict, or includes `reviewer` and `state` for a GitHub review
blocker. Admission refusals do not write to GitHub. `hold` remains a person's
"don't merge" marker; exact-head review acceptance is the queue's review
guard (`evidence-bound-to-the-exact-version`). Stacked PRs targeting another
branch stay out. A push removes the old FIFO entry until the new head is
full green and accepted, at which point it re-enters at the back. Existing
eligible FIFO entries keep their order; new entrants follow in
green-completion order.

## Build, test, bisect and land

The land input is `{repo, members: [{pr, head_sha}, ...], reservation}`. The
holder carries that same ordered members list. A SHA-256 idempotency key
covers every member, their order and the reservation (76 ASCII bytes).
`normalized()` reads a v1 holder with `pr`/`head_sha` as one member; a v1
land input also runs as a train of one. Legacy merge and squash intent keys
reconcile through the same journal rather than dispatching a second effect.

A build starts from current main and merges each pinned head onto one
`merge-train/*` branch, in FIFO order. Each merge records its prefix tree:
member k's tree includes members 1 through k. The final prefix is the train
tree. One draft train PR lists the member numbers in its title and each
pinned head, prefix tree and full workflow task ID in its body. A conflict
on the first member refuses it against main. A conflict on a later member
drops it from this train and leaves it queued; the others rebuild without
it. Conflicts, member changes and main movement share the three-build limit.

The CI poll, cancelled-run rerun and absolute
60-minute deadline test the train tip once, not each member separately.
A red train with more than one member lands nothing and posts pending
statuses, with no failure status or `finished` entry for those heads.
Release keeps them at the front in their original order and records
`bisect: {members: [{pr, head_sha}, ...], size: ceil(n/2)}`. While that
structure exists, selection takes only those members, at most `size`.
Green halves land and leave the rest; red halves halve again. With cap four,
there are at most two halving rounds, 4 to 2 to 1, after which the remaining
batch runs one PR per train. A red singleton gets failure and enters
`finished[pr] = head_sha`. A changed head or a member no longer eligible
leaves bisect. A terminal withdrawal or refusal also leaves bisect in the
same release CAS; its FIFO entry and deferral stay. If only deferred members
remain, bisect is resolved so it cannot fence out new arrivals. Other new
arrivals wait while a selectable bisect member remains.

Before the first squash, fresh reads check **every** member: not merged,
pinned head unchanged, still eligible (including the same review rule on
the fresh body), no squash skip markers and all gates
covered by train runs. They also check the train PR's pinned head, its green
verdict and the image window. A member failure rebuilds without it before
anything lands. A replay or image wake rechecks all members, even if the
earlier durable precheck has a cached result.

Members then squash in FIFO order. Main must equal the train base for the
first, and the previous verified squash commit for every later member. Each
member's intent pins `{pr, base: expected_parent, head: pinned_sha,
tree: prefix_tree}`; the existing verification path reads the landed commit
and checks its exact parent and tree. The six-intent limit applies separately
to each PR, across replay and rebuilds. After the last verification, main's
tree equals the train tree. If main moves outside the queue after a squash,
landing stops and the rest stay queued for a fresh train from current main.

### GitHub native stacks

When the synchronous merge endpoint refuses a native stack with
`Merging stacked PRs via this endpoint is not supported. Use the asynchronous merge endpoint instead.`,
the same journal intent uses `PUT /pulls/{pr}/merge-async`. Before dispatch,
a fresh PR read must still have the pinned head and
`pull.base.ref == pull.stack.base.ref == main`. GitHub defines this as the
lowest unmerged layer; the original stack position need not be 1. Upper
layers stay outside admission until GitHub moves their base to main, then
need green full CI and an accepted review for their current head as usual.

The request pins the head, selects `squash` and `direct_merge`, and leaves
rule bypass disabled. The queue App's existing Contents write permission
covers both asynchronous submission and result reads. The `/pulls` permission
family already covers these paths; no new permission is needed. See GitHub's
[asynchronous merge API](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request-asynchronously)
and [lowest unmerged layer definition](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/optimizing-ci-for-stacked-pull-requests).

An accepted request is not a landed PR. The journal records the attempt
before dispatch and saves its UUID before polling. A compatible 409 follows
the existing request instead of submitting another. Polling waits up to
five minutes. Every merged result passes the same exact parent and prefix
tree verification above, before the next member can land. An explicit failed
result is a refusal. Pending results, unreadable or expired results, an
unexpected `enqueued` result, or a lost response with no UUID keep the lane
held as uncertain; they never authorize another squash or train cleanup.
Replay reconciles the saved request or a freshly observed merged PR.

If the holder dies, `release_stop` also checks asynchronous intents. It
refuses release while an attempt remains pending or unknown. Once GitHub
reports failure, or a landed commit passes the pinned parent/tree proof,
release can proceed. If a response was lost before its UUID was saved and
the PR remains unmerged, an owner must investigate the outstanding operation;
an open PR or a 404 is not proof that it cannot still merge. Do not erase
the holder to bypass this check. GitHub retains result UUIDs for 24 hours
after their last update.

The API pins the head, not the target branch or stack topology. External
changes during execution can therefore cause the same wrong-parent/tree
STOP as a concurrent main update on the synchronous path. No success status
is published for such an untested landing.

A later refusal (4xx or exhausted per-member attempts) stops the batch;
the refused member is deferred and the remaining suffix stays queued.
A verified wrong-parent/tree STOP also ends landing, cleans resources and
releases as in v1. Earlier landings stay landed; a known applied squash is
never repeated. Dead-holder STOP holds the entire lane until human release.
Any partial landing requests the next tick; the remaining eligible members
build from current main.

Known limit: main can rest on an intermediate tree that was not tested as a
whole until the next train.

## Deferral (BER-1738)

Withdrawn and refused members stay queued but selection skips an unchanged
attempt recorded in `deferred[pr] = {head_sha, digest, at}`. The digest covers
title, body when squash settings use PR_BODY, labels, base ref/SHA, head
branch, draft/state/merged, the two squash-text settings and effective member
CI verdict/gate coverage, body-verdict result and GitHub review blockers.
The digest ignores `post-merge-review`. Repository metadata, run identities, attempts,
timestamps and superseded runs do not change that semantic digest. Commit
messages are pinned by the head. Each member check evaluates one snapshot
of pull, settings, runs and commits; the writer stores exactly its digest
without refetching. Tick reads full PRs only for deferred candidates and
settings lazily once per tick, checkpointing only digest/settings fields;
entry checkpoints remain the small projection above. Changes to the head or digest allow
admission again. Every deferral also expires after six hours: external
causes, such as repository configuration returning 405, must get a bounded
retry even without a PR edit. This interval limits repeated CI cost while
allowing recovery. Deferral alone never chains a release tick.

After an interrupted land run, a re-approved PR can wait up to six hours.
Editing the title lets the next tick reconsider it. Toggling `hold` preserves
the deferral because the labels return to their original values. Follow the
replay fix in [BER-2312](https://linear.app/3px/issue/BER-2312/design-one-state-model-for-the-merge-queue-with-owed-dispatches-as).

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
`deferred`, `bisect`, `terminal` and separate `errors`. All mutations use compare-and-swap with
`notify_slot="agent-native"`. A terminal value contains the task ID and ordered per-member dispositions:
landed, red, refused, withdrawn, merged-outside, bisect, retry, uncertain or
stop. Its top-level tag/text/URL is a derived run summary; member statuses
come from their own dispositions and pinned heads, linking the train PR.
There is no second completion receipt. Bisect and retry statuses are pending;
only landed is success. Known member facts cannot be overwritten by another
member's result. Known terminal
facts cannot be downgraded by storage/reporting errors. A terminal CAS error
is reconciled by a read before retry; diagnostics remain separate.

One release CAS sets `holder=null`, removes landed and merged-outside
members, suppresses red singleton heads in `finished`, records deferrals,
updates bisect and keeps the rest at the front in their order. It preserves
terminal data and concurrent FIFO additions. The terminal records one
release wake reason (`partial`, `head-retired`, `bisect-changed` or null), so
released replay requests the same next tick even when a bisect member left
without retiring its head.
A new claim resets the prior task's terminal/errors. Only RED consumes a head
in `finished`. An unclaimed starting reservation expires after ten minutes.
A live holder is waited on through the slot bell and the holder's `task_end`
bell, with a 15 minute fallback timeout. After subscribing, the queue reads the
holder's status once more, so a holder that ended before the subscription does
not leave it waiting.

**There is no automatic dead-holder recovery.** A tick marks a dead holder's
lane stopped, logs its full task ID at error level and posts a failure status:
`STOP: queue run <task_id> died, needs a human`. It preserves the holder,
known terminal (including RED), train PR, refs and intents, and starts no new
run. Later ticks keep STOP and reconcile only the STOP status. No build
reconstruction, takeover or cleanup occurs. The stopped-lane journal permits
only a status mutation. Human intervention is required as described below.

Train refs use the reservation's first member:
`merge-train/q-<pr>-<12-char head>-<attempt>` for attempts
0–2. Each has a draft PR to main for pull-request CI. While the train's CI
runs, the queue reads the train runs and then sleeps for 3 minutes, capped by
the time left before its absolute 60 minute deadline when the sleep starts; it
does not sleep once the deadline has passed. It does not subscribe to
`github_ci`. Every wake resumes the workflow in a new workflow-run sandbox, which
counts against the sandbox cap, and the forge receiver rings `github_ci` on
every check and job event. The verdict changes only when a workflow run
completes, so a timer costs about one sandbox per 3 minutes instead of one per
CI event. The slot wait uses `merge-queue-bell`, which belongs to the
subscriber's namespace, with one durable event wait that logs and checkpoints
`reason=bell` or `reason=timeout`. CI checks its deadline before accepting a
verdict after each wake. Cancelled runs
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

Squashes use separate PR-scoped numbered intents, at most six per member
across replay and rebuilds. Each intent retains base, head and tested tree. Image
waits and main-change decisions allocate none. An intent can consume budget
even if the process dies before transport, so the bound is conservative.
Reconciliation reads try at most three times per invocation, with durable
one/two second backoff. A known landing is verified against exact parents
and tree before its intent resolves. If reads stay unavailable, STOP reports
pending verification and retains the holder, train evidence and unresolved
intent for same-task replay or human inspection; no further squash, cleanup
or release discards it.

Red and landed facts are published before cleanup through the single terminal
writer. Same-task replay of a run with every member terminal goes directly to
completion; a partially landed train continues through its journal. It
never repeats an already verified squash. Ordinary completion isolates
status and individual close/delete errors, attempts remaining cleanup, then
releases by CAS. Release atomically preserves RED suppression, deferrals, bisect and terminal;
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
2. Hold the members or keep them in draft while deciding what may re-enter. In
   particular, hold a red or unverified head before releasing: manual release
   preserves `finished` exactly and does not infer a dead run's result. Manually
   close the train PR(s) and remove the deterministic train refs after inspection.
   The release action never removes these resources for you.
3. First check the Console's in-cluster API access with this harmless read:

   ```sh
   kubectl --context berek -n berek exec deploy/berek-centaur-console -c console -- bin/rails runner 'r = CentaurApiClient.new.get_workflow_run("01a1c064-e54f-7dab-8958-a03c56af1228"); puts r.dig("ok").inspect; puts r.dig("run","run_id").inspect; puts r.dig("run","workflow_name").inspect; puts r.dig("run","status").inspect'
   ```

   Then start a new run with the exact dead task ID (not a run attempt ID),
   replacing `<dead task_id>` in both the input and the idempotency key:

   ```sh
   kubectl --context berek -n berek exec deploy/berek-centaur-console -c console -- bin/rails runner 'r = CentaurApiClient.new.create_workflow_run(workflow_name: "merge_queue", input: {"release_stop" => "<dead task_id>"}, idempotency_key: "release-stop-<dead task_id>"); puts r.inspect'
   ```

   The create command prints one flat hash with `ok`, `run_id`,
   `initial_run_id`, `task_id`, `status` and `created` (Porta
   `services/api-rs/crates/centaur-workflows/src/lib.rs:367–374`). `created`
   is false when the same idempotency key is repeated; use the returned
   `run_id` to check the outcome, rather than treating creation as a release.
4. Confirm the new run through the same client, replacing the placeholder
   with the `run_id` from step 3:

   ```sh
   kubectl --context berek -n berek exec deploy/berek-centaur-console -c console -- bin/rails runner 'r = CentaurApiClient.new.get_workflow_run("<run_id from step 3>"); puts r.dig("run","status").inspect; puts r.dig("run","result","output").inspect'
   ```

   Expect status `"completed"` and an output hash containing `"released"`
   with the dead task ID. The output is nested under `run.result.output`,
   not `run.output` (`WorkflowRun.result`, Porta `lib.rs:376–390`, and the
   live read below). A missing key prints `nil`; it does not confirm a
   release. A refused input is a refused or failed run, not a release.

There is no curl path on this install: the admin key
(`services/api-rs/crates/centaur-api-server/src/auth.rs:150–158`) is absent
from the live `centaur-infra-env` secret (key-presence check only), and ingress
keys cannot start `merge_queue` (`auth.rs:451–546` permits only
`mi_issue_forge`). The public `hq.berek.dev` ingress has no general `/api`
route to api-rs (live ingress specs; Porta
`contrib/chart/templates/ingress.yaml:23–61`); the Console mints its own service
JWT (`services/console/lib/api_server/jwt.rb:40–52`) and is not subject to the
ingress workflow restriction (`routes.rs:4089–4091`).

The handler refuses a different current holder, a non-STOPped holder or a still
active task. Correct input releases only that holder by CAS, preserves FIFO,
`finished`, `deferred`, `bisect`, terminal and errors, and performs no GitHub write. It then
requests one idempotent tick for the next eligible FIFO member; if that start
fails, the schedule picks it up. If the holder
changed while the request ran, the CAS rereads before deciding; it cannot clear
a successor. Wrong/retried input is a refused workflow run, not blanket unlock.

Source evidence at Porta `origin/deploy` (`500acdc043ea43ac417b46760416712cc21dbdd5`):
`services/api-rs/crates/centaur-api-server/src/auth.rs:150–158,451–546`;
`services/api-rs/crates/centaur-api-server/src/routes.rs:4089–4091`;
`services/console/lib/api_server/jwt.rb:40–52`;
`services/console/app/services/centaur_api_client.rb:18–22,118–128` (read and
create methods preserve input and idempotency key);
`contrib/chart/templates/ingress.yaml:23–61`, plus the live `berek` namespace
ingress specs and `centaur-infra-env` key-presence check.
Both reads below ran through the Console pod with context `berek`, namespace
`berek`. Each UTC time was printed by `date -u` immediately before the command.
The harmless first read returned:

```text
2026-11-09T14:27:50Z
true
"01a1c064-e54f-7dab-8958-a03c56af1228"
"merge_queue"
"completed"
```

The confirmation command above, using run
`01a1c0ad-dc53-7dd2-a6e0-80d670a9ef23`, returned:

```text
2026-11-09T14:28:36Z
"completed"
{"released" => "01a1bffc-74b9-7fb7-a39b-c3c6dfe256be"}
```

A prior read at `2026-11-09T14:27:59Z` printed `"completed"` and `nil` for
`run.output`; inspecting the whole run located the output under `run.result`.
Only reads were executed in this fix round; no create/release command was run.

## Proof boundary

The tests use a fake context and httpx MockTransport only. They exercise
checkpoint replay, interrupted writes, CAS conflicts and overlapping ticks.
They do not prove database transactions, live bell delivery, proxy grants,
App-triggered CI, the operator API path in a live installation, deployment or
a real landing. The first authorized steel
thread must establish those, including a slot bell wake and the App's ability
to open draft train PRs and write commit statuses. No grant or App setup,
deployment, real GitHub mutation or steel thread belongs to this build.
