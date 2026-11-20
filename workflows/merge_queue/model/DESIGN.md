# Repository merge lane

Each repository has one durable lane for its configured target branch. Every reader decodes the same tagged record and advances it with an expected-record CAS. A tick, a land task and a replacement worker use the same transition function. The running task supplies compute. The record owns the work.

## The record

| Field | Type | Meaning |
|---|---|---|
| lane key | (installation, immutable repository ID) | One active reservation across the repository. Namespace every cache entry and effect by this lane |
| target | configured full ref | Pin this ref in each train and its GitHub effects. Every target uses the same repository lane key |
| format, writer | schema ID, workflow code digest | Select a decoder and fence writes by an obsolete worker |
| revision, generation | CAS token, monotonically assigned reservation ID | Compare the complete observed record. A new reservation cannot be mistaken for its predecessor |
| queue | ordered unique (PR, head SHA, green time), deferrals keyed by PR/head | Keep eligible order. Each deferral contains the digest and time of its own rejecting observation |
| phase | `Idle / Reserved / Building / Testing / Landing / Stopped / Releasing` | Exactly one of the cases below. The case owns its work, journal and allowed intent payloads |
| owned attempts | immutable build plans for this generation | Keep each published or planned ref until its cleanup is acknowledged. The active phase names the current attempt |
| diagnostics | bounded, deduplicated observations | Report previous failures and their resolutions. Current unresolved effects are represented in the phase |
| completed generation | release receipt and any pending wake | Allows a released caller and an independent tick to recognize the same release |

| Phase payload | Constructor contract |
|---|---|
| `Idle(wake?)` | No current train. A previous release may still owe its idempotent tick |
| `Reserved(trainId, ordered pins, admission snapshots, start)` | Start intent is required. Pins include repository, target, member PRs and accepted head SHAs |
| `Building(buildPlan, push)` | The plan pins base, attempt, private train ref, ordered heads, expected tip and prefix tree IDs. Record members set aside for retry. Persist the complete plan and a reproducible commit before publishing the tip |
| `Testing(build)` | The branch push was observed at its pinned SHA. Await terminal push CI for precisely this repository, ref and tip. Carry forward the absolute CI deadline for this attempt |
| `Landing(greenBuild, verifiedPrefix, next)` | A persisted successful build and contiguous verified prefix determine the next member. The next case is ready to check, awaiting one pinned squash, or finished. The prefix cannot exceed the member list |
| `Stopped(cause, interruptedPhase)` | Fence the inactive owner. Retain the actual build, verified prefix and outstanding intents. Workers can settle those intents and release the train |
| `Releasing(outcomes, cleanup, release)` | Freeze a member-specific disposition for every member, the remaining publication/cleanup work and the release intent. A declined outcome carries the exact rejecting snapshot |

Use closed constructors for these cases and validate invariants on decode. A landing constructor requires a green build receipt. An outcome names exactly one pinned member. A record whose format cannot be decoded requires a compatible reader before this protocol can make progress. This follows `model-the-domain-in-one-structure`. The journal is part of the lane CAS, including when a phase changes.

## Transitions

| ID | From | Event and guard | To | Intents in that CAS | Reconciler |
|---|---|---|---|---|---|
| T1 | Idle, or a scan overlapping the preceding release | Read candidates, head CI and current GitHub reviews. At the CAS the lane is available, the scanned generation still matches and at least one head is eligible | Reserved | Start land | Any reader looks up or starts the workflow by reservation key |
| T2 | Reserved | Start receipt for this reservation and pinned deterministic build plan | Building | Push train tip | Worker or ticker compares the exact immutable ref and expected commit |
| T3 | Building | Matching push is visible | Testing | Clear push | The next reader polls or consumes push CI |
| T4 | Testing | Terminal required push CI is green for the published tip and the target base still matches | Landing with empty verified prefix | None | Worker resumes from this receipt even across a rollout |
| T5 | Testing | Target advanced before landing began and rebuild budget remains | Building on the new base, next attempt | Push new attempt | Preserve old attempts in the journal for cleanup |
| T6 | Landing, next member ready | Re-read head, hold, review requests, latest decisions, target parent and tested prefix. Member is eligible | Landing awaiting squash | Squash this member | Read GitHub before resend. Recheck mutable gates before a new submission |
| T7 | Landing awaiting squash | Actual merged head, commit parent and tree verify against this intent | Landing with prefix advanced by one | Clear squash | A competing reader gets the same verification, even after the sender dies |
| T8 | Testing, Landing or Stopped | Red train, declined member, finished prefix, or settled dead owner | Releasing | Member statuses, cleanup of all planned attempt refs, release | Readers drain publication and cleanup, then execute release |
| T9 | Building, Testing or Landing | Owner is definitively inactive, or a testing attempt has passed its absolute CI deadline without a verdict | Stopped wrapping the interrupted case | Preserve every outstanding intent | Periodic ticker reconciles the applied effects, including a squash lacking its acknowledgement, then takes T8 |
| T10 | Releasing | Status or cleanup is proven complete | Releasing with remaining intents | Clear only the acknowledged intent | Any reader, using the latest revision |
| T11 | Releasing | Only release remains, and all possibly applied squashes are resolved | Idle | Release receipt and follow-up tick together | The CAS itself performs release. Any reader can deliver the tick |
| T12 | Idle with wake | Workflow service confirms the exact follow-up tick key | Idle | Clear wake | Same receipt on duplicate delivery |
| T13 | Any recognized phase | Restart, concurrent observation, or different writer digest | Same phase, or its lossless schema translation | Keep effect identities and observed results | A new reader CAS-adopts the record. An obsolete writer re-reads on conflict. Historical errors stay diagnostic |
| T14 | Idle during admission | No eligible member after applying deferrals and review gates | Idle | None | A later event or scheduled tick takes fresh inputs |

A gate refusal binds member, head, normalized input digest, observation time and reason in the same CAS as its disposition. A previous passing read cannot write over that receipt. Release defers only the member named by a withdrawal/refusal. A failed build or a different member's refusal leaves the eligible suffix available for retry. The newest disposition replaces the previous one for that member. A fresh tick compares the current head and digest and applies the six-hour age test.

## Effect identities and receipts

Every key begins with lane identity and reservation generation. Bind immutable payload pins to the key. A duplicate key with a different payload is a conflict. Persist the intent in the transition, submit or reconcile it, then acknowledge the observed result in a separate CAS. A competing writer must re-read on conflict. The release CAS can both fulfill one intent and create the next.

| Kind | Remaining key material | Evidence used after interruption |
|---|---|---|
| Start land | start | Workflow service receipt or idempotent start for this reservation |
| Push train branch | push, attempt, ref, expected tip | Read the ref. Equality to the intended tip proves the write. Create an absent ref with the pinned commit. A conflicting ref requires reconciliation. Keep the commit bytes or all deterministic assembly inputs, including metadata, so another worker can publish the same SHA |
| Squash member | squash, attempt, PR, head, expected main parent and prefix tree | Read the PR and actual Git commit. Verify parent and tree before advancing the cursor. For async merges reconcile the request handle to a terminal result. A negative read during an outstanding request leaves the intent pending. Reapply only following definitive absence or failure with valid live gates |
| Publish status | status, member head, generation-specific context, outcome digest | Read matching context, state, description and target. Repeated identical publication has one logical result. GitHub can retain duplicate physical status rows |
| Delete train ref | cleanup, attempt, owned ref and expected tip | Absence settles cleanup. Delete only the owned attempt ref at its expected tip. Never reuse an old attempt name or delete somebody else's ref |
| Release | release | The matching completed generation is the receipt. Release and wake intent are in one lane CAS |
| Follow-up tick | after, released generation | Workflow receipt or idempotent start using that generation's wake key |

Local assembly can set a conflicting member aside for retry while preserving its disposition in the build plan. If main moves before landing, publish a new attempt on the new base. Exhausting the rebuild budget gives unlanded members a retry disposition and enters T8. Successful push CI has its own durable transition before any squash authorization. Build a commit locally, journal the intended push, then publish directly to the train ref. CI listens to pushes to that ref. A new reservation whose tree equals an earlier build still binds its CI evidence to its own published ref and tip. No train PR is opened and the member PRs retain their branches. The CI configuration change belongs to its repository.

## Reads, reviews and rollout

A replayable read key contains the code digest, lane identity, task/observation ID, operation and canonical subject. Pin CI to commit SHA, event and required gate set. A build subject includes reservation, attempt, base, ordered member heads and tip. Use typed canonical serialization or its collision-resistant digest. A new observation gets a new ID even for the same head. A rollout misses earlier read keys. Decode and reconcile persisted build pins, effect intents and verified results under the reader's schema contract. A reader may migrate only a recognized predecessor format using the observed revision. An old worker that encounters an unknown successor yields to a compatible worker. The digest identifies code and the schema contract determines the allowed migration direction. Effect identities survive the rollout. This is the boundary for `safe-to-repeat-compatible-across-versions`.

At admission and at each land authorization, fetch the PR's current requested users and teams and all pages of reviews. Fold decisive submitted events in chronological order per reviewer, including dismissal. Any outstanding review request or latest changes-requested decision blocks that head. A dismissed decision removes that reviewer's previous approval or objection. Apply the repository's required approval policy to the pinned head and keep the accepted-head and CI checks. Include normalized review decisions and pending requests in the member digest. Re-read gates before submitting a still-unapplied squash. A review read and GitHub's merge are distinct operations. Repository protection is the authority for a policy requiring GitHub to reject a change in the interval after the final read.

## Implementation boundary

Reuse `identity`, `gate_coverage`, `verdict`, `input_digest`, `combined_tree` and `landed_matches` from `logic.py`. Keep the typed dispositions and effect-plan pins from `domain.py`. Adapt `Journal.resolution`, `reconcile`, `squashes` and `verify` in `effects.py` to operate on the phase-owned journal. Parameterize the client and repository paths in `github.py`, add review pagination and push-run filtering. At `e0e8b5f4`, `engine.checkpoint_key(label, *inputs)`, `train_scope` and `landing_scope` bind a saved answer to the operation and its inputs. Keep those subjects, add the reader digest and observation ID, and keep the resulting read key separate from the cross-version effect key. The handler in `engine.py` dispatches on the persisted phase. Keep the one-hour bound from `Queue.test` as an absolute deadline in Testing. A restart keeps that deadline. FIFO selection, webhook entry and the `*/30` backstop use this same record.

## Step 2b decision required

Exact-parent landing is blocked under concurrent writes to the target. T6 checks the parent locally and T7 can detect an unexpected applied commit. The merge operation itself needs an atomic expected-target condition or an enforceable guarantee that every target writer is serialized through this lane. The existing design supplies neither guarantee for an independent writer. P1 applies to the commit already on main. [Step 2b results](STEP-2B.md)
