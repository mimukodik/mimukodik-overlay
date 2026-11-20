# Checking the redesigned lane

Step 2c's `ReviewNext` composes the REST reader, the persisted green intent, submission, provider application and refusal settlement. `DeliverySpec` checks reservations and concurrent workers. The FIFO, head, expiry and notice projections exercise the transition that makes each author-visible decision. [State map, controls and receipts](STEP-2C.md)

The tables below describe Step 2 at `6daddc9`. Step 2b splits T6 submission from provider application, models an independent target write, and finds a P1 counterexample. [Updated model and receipts](STEP-2B.md)

The [preserved Step 2b module](step2b/Design.tla) implements the transitions in the [historical design](https://github.com/mimukodik/mimukodik-overlay/blob/6c5dab10f793dfdccde81da6a7b38ae9cc3c41a3/workflows/merge_queue/model/DESIGN.md). All passing configs check P1–P6 and the decision and shape invariants. Only the five reachability configs select the order-restricted `WitnessNext`.

## State and transition map

`lane.phase` is a tagged record. `Box` projects the wake, start, push, squash or remaining-work field belonging to its current tag. Testing has no outgoing effect field. Stopped wraps the interrupted phase and its actual pending work. `PhaseWork`, `WithWork` and `Install` construct phase and journal in a single assignment. `TypedLane` checks the tag's permitted payload, green build, ordered prefix and legal work head in every reachable state.

`scan` is the resumable admission invocation. `memo` holds its per-observation saved answers and their provenance. A terminal scan drops its private memo from the search once no step can read it again. `world` contains provider receipts, live refs, concluded builds, green runs and the actual changes to main. `env` supplies independent lifecycle, code and input events. `reader` is a second caller's outstanding handle. `unsaved` holds the volatile tail only in split-write mutations. `audit` observes debts, releases, actual refusal inputs and decisions. No transition consults an audit verdict to authorize work.

| Model action | Design row | Effect |
|---|---|---|
| BeginScan, CIRead, DeferralRead | T1, T14 | Take a fresh deferral snapshot. Read four head CI subjects. For a deferred green candidate, read settings and inputs. A cache hit checks the operation and subject actually requested |
| Reserve | T1, T14 | Revalidate live gates and current deferrals. A winning CAS installs the selected pins and start together. An empty choice completes the observation |
| Borrow, Deliver / Send, DuplicateStart, DropHandle | T1–T3, T5–T8, T10–T13 | A delayed caller and a fresh ticker can observe the same work. A provider write precedes acknowledgement. Duplicate start submissions use the same receiver key. A stale handle can be discarded |
| StartBuild, AckPush | T2, T3 | Consume the start receipt, persist the plan and push intent, then acknowledge the visible ref. Local conflict analysis can set aside member 4 for retry |
| FinishCI, AcceptCI | T4 | A push produces a terminal CI result independently of the queue. Only a green run on the current attempt and base permits Landing |
| MoveBase, Rebuild | T5 | Main advances before landing. Save a new base and attempt in the same CAS as its push obligation. Keep the first ref for cleanup |
| Authorize, AckSquash | T6, T7 | Choose the persisted build and next unverified member. The provider records its actual prefix. A later CAS verifies the applied squash and advances the prefix |
| RedCI, DeclineMember, DeclineUnsent, FinishLand | T8 | Freeze statuses and ref cleanup followed by release. Only a live negative member observation creates a decline. A superseded, definitively unsent squash can be canceled here in the same CAS as the new outcome. Start, status, release and wake always require their own receipts |
| OwnerDies, DetectDead, TimeoutCI, ReleaseStopped | T9, T8 | Inactivity and the ticker detecting it are distinct events. A checking worker records Stop on inactivity or elapsed CI deadline, reconciles outstanding work, and constructs release outcomes |
| AckOutput, Release, AckWake | T10–T12 | Consume provider receipts one at a time. The release CAS replaces per-member deferrals and appends the wake. Its later acknowledgement clears the wake |
| Crash, Rollout, Adopt, Diagnostic | T13 | Drop volatile work, restart an in-progress scan, change the code digest, adopt durable pins or record a resolved transient observation. Paid and outstanding effect identities survive |
| NextTick, EditHold, EditReview, AfterReleaseInput | T1, T6, T14 | A new observation after release has its own memo. Hold, latest decisions and pending user/team requests can change independently. A title edit or the six-hour boundary can invalidate a deferral |
| PublishTail, EarlyPush | Mutations of T1/T2/T8/T11 | Exercise the gap when a worker has to append work later, or the provider receives its branch push before the lane has a build plan |

`BeginRelease`, `Reject` and `ReleaseWork` are shared transition bodies. The case constructs outcomes for every original member, including any set aside during assembly. `Release` consumes only that generation's outcomes.

## Bounds and progress

One symbolic repository lane, one active reservation, four immutable PR/head identities, ascending member order, and up to two build attempts. A build identity includes its reservation generation and attempt. Its base and ordered heads stand for the pinned tree and tip. Two reservations can publish identical contents under different refs. Each needs CI evidence for its own push. One predecessor can release during a four-head scan. H-5 follows an independent admission after release. The remaining workloads end after the observed reservation and its wake. The review fixture requires one approval and generates a second reviewer's approval, changes requested, reapproval or dismissal and independent pending-request states. The overlap fixture combines a three-member train, mutable review and hold, red/green CI, dead owner, crash and rollout.

One crash is possible between any two modeled actions, including immediately after a step save, lane CAS or provider write. A rollout can occur in any phase. One further crash is allowed after rollout. Either a live task or the replacement ticker can take the next guarded record action. The admission scan can interleave with the previous reservation's release. The delayed reader can hold an effect key across another caller's delivery, receipt CAS, or release. Reads on private stacks and losing expected-record CASes have no shared effect and project to stutters. The winner must use the current phase and generation. Apart from the explicit duplicate workflow start, repeats of a pinned GitHub effect project to its existing semantic receipt. This reduction assumes linearizable CAS and distinct task-observation namespaces.

The sole fairness assumption is `WF_vars(Drive)`. When productive queue work remains continuously available, some reader eventually performs a productive step. The UTC `*/30` schedule supplies that reader after a land task dies. A bounded number of edits, crashes, builds and reservations leaves finite work ahead of each outstanding effect. A specific task, webhook, owner-death event, rollout, review edit or CI conclusion gets no fairness. With no CI result, `TimeoutCI` represents the first productive visit past the persisted one-hour deadline. The `no-ci` workload disables CI completion entirely. Removing the deadline there tests precisely which progress depends on it.

Provider delivery presumes the dispatcher and GitHub eventually accept a valid request or return definitive reconciliation evidence. A transient failed call is a stutter. Both a permanently inaccessible service and an async merge whose outcome remains unknowable forever fall outside this progress result. A tick period supplies an opportunity to run. It does not bound release latency in a real outage.

P1 compares actual landed contents with independently green integrated builds. A push to a train ref is the only modeled train CI trigger. The Python guard must observe the outbound calls to detect accidental train PR creation. P2 checks the origin of saved answers. In the version fixture the same head of PR 2 passes under the old interpretation of CI and fails under the new one. P3 independently records every effect a committed change owes and matches its identity to a provider receipt, release CAS or justified cancellation of an unsent squash. With finitely many identities, eventual coverage of all debts is equivalent to eventual settlement of each. P4 follows each reservation generation to Idle or its retirement. P5 matches a published deferral to an observed refusal on that generation, member and head. P6 inspects the actual membership of the next otherwise-ready admission after a hold is lifted.

The extra invariants check current-version reads, green head CI at admission under the deployed policy, review at admission and land, current-attempt binding, a planned owner for each live ref, one logical land start per key, and valid phase data. The fixtures inspect operation provenance independently of its cache key, review state independently of the mutant gate, and provider contents independently of a workflow's receipts.

## What the five scenarios establish

| Hole | Passing workload and reached schedule |
|---|---|
| H-a | Three members. A resolved storage diagnostic is present when member 2's squash has reached GitHub and its verification CAS is still pending. Crash, change reader version and lose the owner. The replacement reconciles two applied squashes, removes the ref, releases and dispatches the wake with the diagnostic still present |
| H-b | The first scan saved all four CI answers before the crash. A predecessor then defers PR 1. The resumed scan executes the extra settings and digest reads. It reserves only 3 and 4. The two versions of PR 2's positional slot cannot transfer a green answer |
| H-1 | Four reserved pins, PR 4 set aside on local assembly, two published attempts, PR 1 verified on attempt 1, then crash and rollout. PRs 2 and 3 land and both refs are cleaned. In this design the second legitimate artifact is produced by a base change. The historical engine produced its first stale ref by partially assembling a conflicting batch on GitHub |
| H-2 | Crash after the reservation CAS and before the land start reaches the service. A reader finds the start, lands or disposes the train, releases and delivers the wake. The separate wake mutation covers the release-CAS boundary, including the stopped-holder release path |
| H-5 | The sole eligible head is admitted with clear inputs, then held at land. Crash in Releasing while the rejecting status is still due. After release, remove the hold at the same head before expiry with no title edit. The next fresh tick reserves PR 1 and the prior refusal carries the held digest |

The five `Design-*-Witness.cfg` searches use `WitnessNext = Next ∧ WitnessOrder` with mutation disabled and check the negation of the specified completion. The order applies while generating successors, so the final action of the counterexample must also obey it. A safety counterexample to `NoHoleWitness` is a path to that completion. The ordinary passing configs admit other orders, including cuts during reconciliation.

The finite search abstracts Git tree bytes, API pagination, task-service key retention, schema decoding, CAS contention exhaustion and deployment compatibility across more than two digests. The base may move once before landing in the retry fixture. FIFO is fixed, and per-step read values use a common finite tuple representation. A fresh admission CAS rechecks mutable deferrals and review inputs. Later external main pushes, moving PR heads, in-flight provider failures and branch-protection races require separate implementation evidence. Live gate validation and a successful new provider submission share a model action. A real intervening review edit is subject to GitHub's own protection at merge. Rollout replaces the active reader on re-entry. The proof assumes the storage adapter fences obsolete writers, including a process still alive on another deployment. Cross-repository isolation is a design and Python fixture obligation because each TLC search has one lane. [PROPERTY-TEST.md](PROPERTY-TEST.md) specifies the complementary guard.

## Reproduce and inspect the results

From this directory run `python3 run.py Design-H5.cfg` for the ordinary hold schedule, or `python3 run.py Design-H5-Witness.cfg` for its ordered trace. `python3 run.py Design-*.cfg` runs the entire design suite serially. Negative controls and reachability searches intentionally give a nonzero exit. The runner retains the exact inputs, log and counterexample under ignored `out/`. Each JSON line in [cost.log](cost.log) includes the module and config hashes.

The following runs used module SHA-256 `0cd40f0a511285ccd2b8c6c4d4b6c8214e582dfcd8649ab7e00f6bc9ddcef978`. States are generated / distinct. The positive configs all check P1–P6 and the auxiliary invariants. The first column identifies the reason for the fixture.

| Rule or decision | Passing config | Exit | States | Seconds |
|---|---|---:|---:|---:|
| P3, P4 · foreign recovery | `Design-Ha.cfg` | 0 | 24,086 / 6,317 | 3.816 |
| P2 · scan replay | `Design-Hb.cfg` | 0 | 48,657 / 14,008 | 5.234 |
| P4, P5 · attempt replay | `Design-H1.cfg` | 0 | 39,237 / 9,229 | 6.074 |
| P3 · dispatch | `Design-H2.cfg` | 0 | 10,206 / 2,698 | 2.001 |
| P6 · lifted hold | `Design-H5.cfg` | 0 | 1,066,975 / 234,899 | 141.179 |
| P4 · inactive holder | `Design-Dead.cfg` | 0 | 15,932 / 4,156 | 2.599 |
| P5 · refusal attribution | `Design-Member.cfg` | 0 | 35,222 / 7,769 | 5.061 |
| P4 · missing CI | `Design-NoCI.cfg` | 0 | 1,969 / 529 | 0.819 |
| P1–P6 · combined hazards | `Design-Overlap.cfg` | 0 | 713,002 / 127,737 | 88.515 |
| GitHub review gate | `Design-Review.cfg` | 0 | 151,288 / 31,383 | 20.602 |
| P1 · integrated tree | `Design-TrainCI.cfg` | 0 | 9,595 / 2,380 | 2.024 |
| P2 and admission CI | `Design-Version.cfg` | 0 | 14,286 / 3,736 | 2.688 |

| Removed mechanism or change | Mutation config | Rule violated | Exit |
|---|---|---|---:|
| Append newly owed work after the phase CAS | `Design-Atomic-Mutation.cfg` | `P3` | 13 |
| Append the wake after release | `Design-Wake-Mutation.cfg` | `P3` | 13 |
| Address a read by position | `Design-Subject-Mutation.cfg` | `P2` | 12 |
| Omit the operation from the read key | `Design-Operation-Mutation.cfg` | `P2` | 12 |
| Reuse a read across code digests | `Design-Version-Mutation.cfg` | `AdmissionCI` | 12 |
| Select the oldest artifact on cold replay | `Design-Attempt-Mutation.cfg` | `P4` | 13 |
| Keep an inactive stopped train reserved | `Design-Dead-Mutation.cfg` | `P4` | 13 |
| Skip the live land review gate | `Design-Review-Mutation.cfg` | `ReviewGateObserved` | 12 |
| Skip the admission review gate | `Design-Admission-Mutation.cfg` | `ReviewGateObserved` | 12 |
| Block release on a resolved diagnostic | `Design-Historical-Mutation.cfg` | `P4` | 13 |
| Copy one refusal to its eligible suffix | `Design-Member-Mutation.cfg` | `P5` | 12 |
| Release with the admission snapshot after restart | `Design-Digest-Mutation.cfg` | `P6` | 12 |
| Treat a red concluded train run as green | `Design-TrainCI-Mutation.cfg` | `P1` | 12 |
| Reuse green push CI from a previous reservation | `Design-BuildIdentity-Mutation.cfg` | `PushCIForAttempt` | 12 |
| Publish the ref before the build plan | `Design-Push-Mutation.cfg` | `PushPlanned` | 12 |
| Accept a concurrent duplicate land start | `Design-Idempotency-Mutation.cfg` | `SingleStart` | 12 |
| Wait forever for missing CI | `Design-Deadline-Mutation.cfg` | `P4` | 13 |

| Reached schedule | Witness config | Exit | Trace actions |
|---|---|---:|---:|
| P3, P4 · foreign recovery | `Design-Ha-Witness.cfg` | 12 | 29 |
| P2 · scan replay | `Design-Hb-Witness.cfg` | 12 | 17 |
| P4, P5 · attempt replay | `Design-H1-Witness.cfg` | 12 | 37 |
| P3 · dispatch | `Design-H2-Witness.cfg` | 12 | 38 |
| P6 · lifted hold | `Design-H5-Witness.cfg` | 12 | 32 |

Every tested removal has a counterexample. The stale-attempt mutation strands an owed squash after one verified landing, breaking P4. In this design the member-specific refusal still protects P5. P6 requires the snapshot that actually rejected the member. The version mutation admits a head whose CI the current policy rejects, and the land-review mutation reaches a real squash while a review blocks it. The CI-identity mutation enters Landing on generation 2 with green evidence only for generation 1. No fairness on a particular worker or on CI completion was needed.

The run history includes two exploratory TLC value-comparison errors. Normalizing cached values to one tuple shape resolved both. The final witness relation checks the ordering guard on every edge, including the last one.
