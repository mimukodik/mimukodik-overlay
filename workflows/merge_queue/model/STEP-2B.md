# Step 2b stopped at exact-parent landing

**P1 fails in both the current queue and the decided redesign when the target has another writer.** The redesign still has a green run for the exact train tip. In the counterexample, the first member should have parent `[0]` and prefix tree `[0,1]`. The applied commit has parent `[0,5]` and tree `[0,5,1]`. The extra symbol is one independent target commit. This is a safety violation at provider application, before acknowledgement. The ordinary design workload has `Mutation = "none"`. These are TLC results on symbolic commits, with no real repository updates.

A lane CAS protects the shared workflow record. The real handler reads the target, constructs pinned metadata, submits a merge that pins the PR head, and verifies the resulting commit's parent and tree. GitHub exposes a head-SHA precondition on the direct pull-request merge. An independent target advance can therefore invalidate the local check. The queue already documents this outcome for synchronous and asynchronous squashes. [Handler](../engine.py#L697) · [Request pins](../effects.py#L490) · [Verification](../effects.py#L249) · [Documented limit](../README.md#L266) · [GitHub merge parameters](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request)

Closing this race requires publishing the tested prefix conditional on the expected target parent at application, or repository enforcement that serializes **all** target writers through the lane. With serialization, applying the pinned squash must also produce the tested prefix tree. The model assumes an independently writable target as requested by the review. We did not verify deployed repository protection or adopt a new write mechanism. Another client-side preflight or a post-write STOP cannot provide that guarantee.

## What changed in the check

| Check | Independent evidence |
|---|---|
| Actual commit | `Queue.Squash` records the target parent, applies the member content to the provider's current tree and records the qualifying train-tip CI results. `Design.Send` submits the pinned request. `ApplySquash` records the parent, tree and CI on application. A queued request survives a worker restart. P1 compares the observed values with the intended train prefix in each module. |
| Wrong-base witness | The queried run is green for the same members on a different base. Both modules reach a real model landing and reject its CI evidence. This catches the review probe the original member-containment predicate missed. |
| Changing CI | The bounded provider can supersede a green verdict between the outer and inner gate. The final check consults the current verdict. Removing just that check reaches a landing whose exact tip no longer qualifies. These configs check P1 only. They exercise a changed verdict before submission. Progress after a superseded verdict is outside this result. |
| Independent writer | The environment can change the target while the train is landing. No start, cache, review or CI mutation is enabled. The current model records applied squashes immediately. The redesign separates submission from provider application. |
| Bounds | One repository lane, four fixed PR/head identities and at most two attempts. Commit IDs, ordered tree contents and tested tips are symbolic. P1 is a safety invariant with no fairness prerequisite. The inherited P3/P4 configs keep their earlier fairness assumptions. |

## Scope of the stop

Priorities 2–4 and the current/redesign landing checks for P7 remain open. The existing intent and mixed-version controls retain their Step 1/2 scope. Separating squash submission from application for P1 does not establish two-reservation dispatch reconciliation or the stronger suffix-progress obligation. [Author rules](RULES.md) · [Independent review at 9da1cfe](REVIEW-1.md)

The separately requested [snapshot assumption check](ReviewSnapshot.tla) models the REST double collection in isolation. The bound is two review rows with one row per page. Each collection reads through its final page in order and compares the fields `id`, `state`, `commit_id`, `user` and `submitted_at` for equality. Stable row ordering and linearizable individual page reads are assumptions. A mismatch restarts the collection, with refusal on the second unsuccessful collection. The details read supplies the requests and records an independent oracle for the reviews then present.

With `AppendOnlyReviews = TRUE`, a record may be appended or irreversibly dismissed. With it false, a row may be edited in place back to its earlier state. The property checks whether identical outer collections equal the reviews at the **middle details read**. Even an intact monotone review history cannot certify that the requested users or teams are still current at the final review read. The lemma does not authorize a squash or prove the proposed P7 landing bound.

## Mechanisms and negative controls

| Mechanism | Configs that distinguish its removal |
|---|---|
| Exact tip, parent and prefix tree | `Base-OtherBaseCI` and `Design-OtherBaseCI` give CI for another base. The two `TargetAdvance` searches exercise ordinary concurrent target writes with unchanged CI and queue guards |
| Current CI at the inner check | Each `ChangedCI` config passes P1. Its `ChangedCI-Mutation` counterpart skips only the inner verdict condition |
| Review stream monotonicity | The two `ReviewSnapshot` configs have identical reads and equality logic. Only `AppendOnlyReviews` differs |
| Existing current-queue controls | Green train CI, reservation expiry, saved start/wake, atomic dispatch/wake, current recovery errors, current attempt, subject key and preserved rejecting digest retain the separately named Step 1 mutations in the matrix |
| Existing redesigned controls | Atomic work and wake, operation and subject keys, code digest, active attempt, dead/timeout release, admission and land review, current errors, member attribution, rejecting digest, train CI identity, planned push and logical start idempotency retain the Step 2 mutations. Their previously published limits still apply |

## Reading the matrix

Exit 0 means the configured checks completed. Exit 12 is a safety counterexample, including deliberate reachability checks whose invariant negates the desired endpoint. Exit 13 is a temporal counterexample. States are generated and distinct. Each row uses the current model and config hashes recorded in [cost.log](cost.log).

| Config | Exit | Generated / distinct | Seconds | Rule checked or violated |
|---|---:|---:|---:|---|
| `Base-Admission.cfg` | 12 | 1,312 / 921 | 0.556 | Admission |
| `Base-ChangedCI-Mutation.cfg` | 12 | 494 / 383 | 0.425 | P1 |
| `Base-ChangedCI.cfg` | 0 | 8,766 / 4,471 | 0.820 | P1 |
| `Base-DeadHolder.cfg` | 13 | 12,573 / 8,093 | 1.769 | P4 |
| `Base-Deferral.cfg` | 12 | 26,868 / 11,839 | 1.089 | P6 |
| `Base-Dispatch.cfg` | 13 | 5,940 / 3,574 | 1.905 | P3 |
| `Base-GreenLand-Mutation.cfg` | 12 | 5,513 / 3,563 | 0.594 | P1 |
| `Base-GreenLand.cfg` | 0 | 12,708 / 7,799 | 0.795 | P1 |
| `Base-Manual.cfg` | 13 | 34 / 30 | 0.418 | P3 |
| `Base-OtherBaseCI.cfg` | 12 | 446 / 346 | 0.424 | P1 |
| `Base-Reaper-Mutation.cfg` | 13 | 5,864 / 3,568 | 1.257 | P4 |
| `Base-Reaper.cfg` | 0 | 6,018 / 3,644 | 1.378 | P4 |
| `Base-Replay.cfg` | 12 | 718 / 524 | 0.433 | P2 |
| `Base-SavedDispatch-Mutation.cfg` | 13 | 330 / 241 | 0.569 | P3 |
| `Base-SavedDispatch.cfg` | 0 | 588 / 434 | 0.718 | P3 |
| `Base-SavedManual-Mutation.cfg` | 13 | 16 / 16 | 0.407 | P3 |
| `Base-SavedManual.cfg` | 0 | 16 / 16 | 0.378 | P3 |
| `Base-TargetAdvance.cfg` | 12 | 530 / 409 | 0.431 | P1 |
| `CurrentErrors-Recovery-Mutation.cfg` | 13 | 1,759 / 773 | 0.700 | P4 |
| `CurrentErrors-Recovery.cfg` | 0 | 1,560 / 706 | 0.645 | P4 |
| `InitialCheck-Deferral-Mutation.cfg` | 12 | 26,868 / 11,839 | 0.991 | P6 |
| `InitialCheck-Deferral.cfg` | 0 | 27,625 / 12,260 | 1.087 | P6 |
| `Intent-Dispatch-Mutation.cfg` | 13 | 5,940 / 3,574 | 2.141 | P3 |
| `Intent-Dispatch.cfg` | 0 | 24,627 / 11,355 | 4.909 | P3 |
| `Intent-Manual-Mutation.cfg` | 13 | 34 / 30 | 0.421 | P3 |
| `Intent-Manual.cfg` | 0 | 82 / 54 | 0.422 | P3 |
| `Keys2306-Dispatch.cfg` | 13 | 330 / 241 | 0.765 | P3 |
| `Keys2306-Manual.cfg` | 13 | 16 / 16 | 1.762 | P3 |
| `Keys2306-Rollout.cfg` | 12 | 1,857 / 1,051 | 1.615 | P5 |
| `Recovery2299-Release.cfg` | 13 | 1,759 / 773 | 0.988 | P3 |
| `Recovery2299.cfg` | 13 | 1,759 / 773 | 0.654 | P4 |
| `Resume-Rollout-Mutation.cfg` | 12 | 1,857 / 1,051 | 0.492 | P5 |
| `Resume-Rollout.cfg` | 0 | 3,229 / 1,613 | 0.521 | P5 |
| `Subject-Replay-Mutation.cfg` | 12 | 718 / 524 | 0.440 | P2 |
| `Subject-Replay.cfg` | 0 | 11,995 / 7,183 | 0.750 | P2 |
| `Design-Admission-Mutation.cfg` | 12 | 582 / 243 | 0.426 | ReviewGateObserved |
| `Design-Atomic-Mutation.cfg` | 13 | 12,372 / 3,229 | 1.421 | P3 |
| `Design-Attempt-Mutation.cfg` | 13 | 65,020 / 16,074 | 8.879 | P4 |
| `Design-BuildIdentity-Mutation.cfg` | 12 | 179,674 / 41,161 | 3.016 | PushCIForAttempt |
| `Design-ChangedCI-Mutation.cfg` | 12 | 841 / 284 | 0.426 | P1 |
| `Design-ChangedCI.cfg` | 0 | 11,449 / 2,860 | 0.793 | P1 |
| `Design-Dead-Mutation.cfg` | 13 | 12,592 / 3,205 | 1.864 | P4 |
| `Design-Dead.cfg` | 0 | 16,574 / 4,318 | 3.075 | P1–P6 + decision checks |
| `Design-Deadline-Mutation.cfg` | 13 | 259 / 80 | 0.417 | P4 |
| `Design-Digest-Mutation.cfg` | 12 | 300,269 / 71,479 | 4.667 | P6 |
| `Design-H1-Witness.cfg` | 12 | 11,255 / 4,030 | 0.862 | NoHoleWitness |
| `Design-H1.cfg` | 0 | 54,499 / 13,064 | 9.669 | P1–P6 + decision checks |
| `Design-H2-Witness.cfg` | 12 | 2,546 / 891 | 0.598 | NoHoleWitness |
| `Design-H2.cfg` | 0 | 10,664 / 2,820 | 2.437 | P1–P6 + decision checks |
| `Design-H5-Witness.cfg` | 12 | 6,816 / 2,147 | 0.712 | NoHoleWitness |
| `Design-H5.cfg` | 0 | 1,070,472 / 235,730 | 147.371 | P1–P6 + decision checks |
| `Design-Ha-Witness.cfg` | 12 | 857 / 324 | 0.438 | NoHoleWitness |
| `Design-Ha.cfg` | 0 | 25,182 / 6,592 | 4.340 | P1–P6 + decision checks |
| `Design-Hb-Witness.cfg` | 12 | 198 / 85 | 0.422 | NoHoleWitness |
| `Design-Hb.cfg` | 0 | 49,179 / 14,150 | 6.219 | P1–P6 + decision checks |
| `Design-Historical-Mutation.cfg` | 13 | 24,498 / 6,430 | 3.729 | P4 |
| `Design-Idempotency-Mutation.cfg` | 12 | 32 / 20 | 0.414 | SingleStart |
| `Design-Member-Mutation.cfg` | 12 | 19,026 / 4,546 | 0.875 | P5 |
| `Design-Member.cfg` | 0 | 36,326 / 8,021 | 5.993 | P1–P6 + decision checks |
| `Design-NoCI.cfg` | 0 | 1,969 / 529 | 0.864 | P1–P6 + decision checks |
| `Design-Operation-Mutation.cfg` | 12 | 268 / 134 | 0.435 | P2 |
| `Design-OtherBaseCI.cfg` | 12 | 554 / 199 | 0.427 | P1 |
| `Design-Overlap.cfg` | 0 | 729,904 / 130,653 | 100.584 | P1–P6 + decision checks |
| `Design-Push-Mutation.cfg` | 12 | 6 / 6 | 0.486 | PushPlanned |
| `Design-Review-Mutation.cfg` | 12 | 8,673 / 2,773 | 0.808 | ReviewGateObserved |
| `Design-Review.cfg` | 0 | 156,786 / 32,535 | 24.962 | P1–P6 + decision checks |
| `Design-Subject-Mutation.cfg` | 12 | 6,457 / 2,414 | 0.539 | P2 |
| `Design-TargetAdvance.cfg` | 12 | 837 / 284 | 0.424 | P1 |
| `Design-TrainCI-Mutation.cfg` | 12 | 769 / 276 | 0.417 | P1 |
| `Design-TrainCI.cfg` | 0 | 9,907 / 2,464 | 2.122 | P1–P6 + decision checks |
| `Design-Version-Mutation.cfg` | 12 | 431 / 238 | 0.417 | AdmissionCI |
| `Design-Version.cfg` | 0 | 14,906 / 3,903 | 2.983 | P1–P6 + decision checks |
| `Design-Wake-Mutation.cfg` | 13 | 18,121 / 4,684 | 1.585 | P3 |
| `ReviewSnapshot-AppendOnly.cfg` | 0 | 5,035 / 2,060 | 0.357 | CoherentAtDetails |
| `ReviewSnapshot-ReversibleEdit.cfg` | 12 | 1,601 / 613 | 0.361 | CoherentAtDetails |

All **31 Step 1** and **34 Step 2** configs reproduced their previous exit and rule. H-b, H-2, H-1, H-a, H-5 and dead-owner results retain their prior classifications. The positive fixed-target P1 checks still pass within their workloads. The new wrong-base and target-advance results invalidate a general P1 claim for either protocol. A controlled inner-check removal now also fails P1 on a verdict change. The original full matrix and traces were retained.

The snapshot assumption comparison changes exactly one constant. Its counterexample has equal first and last collections and a different row state at the details read. It establishes the limit of the read-consistency argument independently of the P1 stop.

Module SHA-256 fingerprints are `Queue.tla` `d8cc1b71ae0e6a7989d3e2a7749b4419475e93c42e315668751a99ae8e52828a`, `Design.tla` `75f9f22bb69d7923bc16f76075cd809132c1bcce59e1e40e431167af4ce47ce2`, `ReviewSnapshot.tla` `29bcff380e48c7e98e6d752b10a32941a35f3376b77f8e22735a18caf456929d`.
