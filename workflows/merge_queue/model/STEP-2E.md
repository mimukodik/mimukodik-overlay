# Step 2e · limits of the queue guarantee

The redesign can promise a tested whole-tip update, an auditable review observation, and a PR marker that converges after competing writes. The rollout requires a drained legacy lane. GitHub enforcement, push-trigger behavior and the comment proxy grant are deployment dependencies. The historical rejection of `b4993ad` is preserved verbatim in [the independent review](REVIEW-2.md). The current contract is in the [author rules](RULES.md), [design](DESIGN.md) and [bounds](BOUNDS.md).

## What the counterexamples show

| Paired checks | Observed outcome |
|---|---|
| Fresh and stale REST | With fresh reads, the applied ref update has a clear middle observation for each pinned member and a complete matching receipt. With stale reads, the queue can still follow exactly the evidence it saw. Returning old second-pass contents, or an empty request set while a request exists, permits publication despite a blocker at the middle read. In the stale-page trace both passes show only approval while a second row requests changes at the middle read. In the details trace both passes correctly show approval while the still-pending request is returned as empty. |
| Head binding and progress | A later approval on a different commit cannot supersede a changes request on the pinned head. Ignoring the row head can clear that blocker. Under fair submission and provider application, approval produces a real update of main. Disabling submission leaves an approved train unpublished. Refusal progress remains checked separately. |
| Marker and explanation | Independent provider facts record a conflict while the broken classifier writes “hold” on the PR. The visible-body assertion fails. In one creation trace two workers hold replies for comment IDs 1 and 2 with no loss. In another, only one worker has sent anything and its lost reply leads to the same two IDs. A successful repair retains the original ID and the exact set of observed head/reason entries. Disabling cleanup leaves a permanent duplicate. The historical append config now checks immediate uniqueness, which even the intact receiver can violate. The no-cleanup mutation is the causal check for convergence. |
| Moved member | PR 1's landed commit is 11 and its pinned head is 1. Seeing live head 101 gives “keep open and recheck”. The unsafe close can read head 1, then claim the PR landed after the live head has become 101. The control acknowledges only a pinned SHA and checks both the earlier observation and the live head at settlement. |
| Cutover | The positive graph contains Reserve → Start → SendMerge → Accept → Freeze → Terminal(applied) → Reconcile → ConsumeWake → TakeLane. The early-start mutation gives the new queue the lane while the legacy holder is running and its accepted merge can still apply. The freeze alone cannot establish quiescence. |
| Two repositories | Both lanes use PR 1, head 1, generation 1 and branch `merge-train/1/1`. Removing repository from the delivery key lets B finish with only A's start receipt. Removing it from the notice key lets B finish with its comment missing. Isolation checks actual receiver records, repository refs and visible comments. |
| Whole-tip lifecycle | One fair execution can lose its worker with the ref request pending, reconcile its actual outcome, settle all members, clean up, retire the reservation and deliver its wake. Another loses its worker in Testing, gets no green CI, reaches the persisted deadline and still wakes the queue. CI completion has no fairness assumption here. |
| Deleted train branch | After deletion during Testing the control can rebuild, repush attempt 2, obtain its own green, publish and release. Recreating the deleted name records two pushes of attempt 1. The invariant detects name reuse even if the old and replacement contents happen to match. |

## Disposition of the independent findings

| Finding and probes in REVIEW-2 | Disposition and evidence limit |
|---|---|
| Replacing an outstanding wake in the reservation CAS, recording only the first member at settlement | Retain accumulated obligations and all pinned member intents. The original independent mutations broke P3Delivery and AllAcknowledged. The current settlement control checks all member receipts. Delivery-only success still groups start acknowledgement and release. |
| Lossy canonical subjects, aliased operations, retagged code digest and truncated input digest | Retain independent P2 provenance, compatible-read and P6 evidence checks. The author needs the exact check and head plus the reason for skipping a head. Cache serialization and digest collision resistance need implementation tests. |
| Reusing the attempt on divergent rebuild, resetting it after a crash, failing to reap a dead CI watcher | Retain the persisted attempt and earlier replay controls. Lifecycle now composes an admitted whole-tip train, optional CI, owner death, deadline, cleanup and wake. A lost worker may leave an accepted remote effect. Retirement waits for reconciliation. |
| Comparing ancestry to the submission-time main | Keep the live, non-forced fast-forward check and both Git parent paths. Earlier accepted-prefix and accepted-second-parent witnesses remain valid. Main moves only to the tested tip on a queue publication. |
| Symbolic Git objects, valid fast-forward rejected by policy, hand push or bypass | Stated limits. Validate actual modes, trees and retry metadata. A policy denial ends automatic work in a reasoned STOP. Manual and bypass writes require enforced GitHub-side restrictions on this private Team repository. |
| Push credentials, wrong run identity, no CI, superseding CI during a pending update | Missing CI now expires and releases in the whole-tip model. Check the actual App-generated push and qualifying workflow/run attempts on the target repository. A superseding run between the last observation and provider application is a stated P1 limit. |
| Stale second page and stale request details, ordering across pages, reversible or pending rows, head binding | FreshReads isolates each stale probe. Full row equality and per-user decisions on the pinned commit are checked. Append-only decisive rows, irreversible dismissals and stable ordering are independent premises. The reversible-edit config still fails. Incomplete pages, shared rate limits and GitHub role-specific protection remain limits. |
| Vacuous approval when submission is disabled, missing fairness | ApprovedLands observes the provider move. The intact publication check requires both refusal and approval progress. The disabled-submit config fails the latter. Earlier-member, second-read and in-flight witnesses retain their per-PR time bounds. |
| Shared classifier and expectation, ambiguous unstable review, head resolved at send, missing PR or reason in key | Raw observations predate classification. AccurateNotice checks the rendered body against them. The ledger preserves the original repository, PR, head and reason. The fixture includes a second reason on one head, a later head, and a second PR sharing the first head and reason. An unstable collection gets its own line even if a later observation confirms a blocking review. |
| Issue-comment POST race and lost reply | Two independent reads and creates, lost response and replay produce real distinct IDs. A fair, complete repair tick updates the oldest and deletes each duplicate. The surviving ID and body are checked. Receiver access and eventual visibility remain external premises. |
| Close without a head precondition and misleading merged flags | Read the live head and reconcile exact landed SHA. Acknowledge the pin or keep open and recheck. Model and design issue no unconditional close. The REST endpoint lacks a documented expected-head field. |
| Author auditability P1–P4 | Expose the prefix manifest and qualifying run links, decision subject, reservation and release receipts, and STOP reason and recovery contact. P3 now states service and advancement in author terms. Models check the receipts and fair recovery in their bounds. The author-facing UI and a real operator's ability to resume are implementation obligations. |
| Author auditability P5–P8 | The standalone FIFO run selects the justified suffix. Integrated refusal checks its retained order at release. P6 uses the observed input and strict six-hour boundary. P7 promises observed evidence with per-member timing. P8 promises a visible, head-specific record after reconciliation. Subscriber notifications are outside that guarantee. |
| Historical overlap, synthetic old actor and old task IDs, old squash or async merge, limited Python replay | Both old overlap workloads and the mocked replay remain historical evidence. The active rollout freezes old admission and drains the old actors under their own identities. The accepted-before-freeze path is reachable. Early acquisition fails. Discovering and reconciling real legacy tasks, train PRs, operator stops and remote writes is a deployment obligation. |
| Separate workloads missed compound failures and multiple repository lanes | The whole-tip lifecycle shares the real build, run, ref, settlement and cleanup states across worker death, timeout, deletion, divergence and wake. The two-repository shared-receiver workload catches both key collisions. The product with sibling head changes, multi-member review churn, repeated external writes and shared rate-limit pressure remains outside the bound. |
| Missing or retargeted train ref | One confirmed Testing deletion and fresh-attempt recovery are checked, including the possibility that CI already concluded before the worker observes the deletion. Stale 404, wrong-SHA remote races, deletion after entering Landing and safe real-provider deletion remain stated limits. |

## TLC results

GPT-6.2 Astra, high effort. One serialized run of each of the 150 committed configs on the final model inputs took 612.700 seconds summed across TLC invocations. 46 checks completed (exit 0), 73 found an invariant counterexample or reachability witness (exit 12), and 31 found a temporal counterexample (exit 13). The cutover configs initially encountered a shared syntax error, corrected in one round. The ledger retains those preliminary runs and the final input hashes. [Run ledger](cost.log)

States are generated / distinct. For passing rows, the rule column lists the configured checks. For a counterexample it names the first violated check reported by TLC. A negated reachability predicate deliberately exits 12 when its schedule exists.

### Step 2e controls, mutations and witnesses

| Config | Exit | States | Seconds | Rule |
|---|---:|---:|---:|---|
| `Cutover-AsyncWitness.cfg` | 12 | 35 / 29 | 0.302 | NoLateSettlement |
| `Cutover-Drain.cfg` | 0 | 36 / 30 | 0.317 | SafeCutover · CutoverFinishes |
| `Cutover-Early.cfg` | 12 | 19 / 16 | 0.321 | SafeCutover |
| `Design-HeadSettlement-Mutation.cfg` | 12 | 110 / 75 | 0.371 | SafeSettlement |
| `Design-HeadSettlement-Witness.cfg` | 12 | 153 / 95 | 0.372 | NoMovedSettlement |
| `Design-HeadSettlement.cfg` | 0 | 935 / 426 | 0.473 | SafeSettlement · AllAcknowledged · Settles |
| `Design-Notice-Append.cfg` | 12 | 86 / 79 | 0.417 | NoDuplicateMarkers |
| `Design-Notice-NoCleanup.cfg` | 13 | 740 / 550 | 0.487 | P8Notice |
| `Design-Notice-Race.cfg` | 12 | 89 / 82 | 0.378 | NoDuplicateMarkers |
| `Design-Notice-Timeout.cfg` | 12 | 82 / 77 | 0.375 | NoTimeoutDuplicate |
| `Design-Notice-WrongReason.cfg` | 12 | 37 / 33 | 0.366 | AccurateNotice |
| `Design-Notice.cfg` | 0 | 775 / 580 | 0.470 | AccurateNotice · P8Notice |
| `Design-Overlap-Actors.cfg` | 0 | 35,860 / 14,133 | 4.194 | ExactAck · OneJob · P3Delivery · P4Release |
| `Design-Review-DisableSubmit.cfg` | 13 | 240,218 / 139,175 | 6.379 | ApprovedLands |
| `Design-Review-Observed.cfg` | 0 | 452,438 / 268,457 | 13.867 | P7Observed · ApprovedLands |
| `Design-Review-Publication.cfg` | 0 | 250,040 / 145,763 | 11.860 | P1 · WholeTip · PreservesMain · P7Observed · P7Snapshot · P7Coherent · P7Ordered · P7ExactCollection · P5Review · P8Review · RefusalSettles · ApprovedLands |
| `Design-Review-StaleDetails.cfg` | 12 | 161,284 / 89,164 | 2.137 | P7Snapshot |
| `Design-Review-StalePage.cfg` | 12 | 178,378 / 97,471 | 2.353 | P7Snapshot |
| `Design-Review-WrongHead.cfg` | 12 | 168,097 / 93,250 | 2.236 | P7Snapshot |
| `Lanes-Delivery.cfg` | 12 | 34 / 25 | 0.370 | Isolated |
| `Lanes-Notice.cfg` | 12 | 38 / 25 | 0.364 | Isolated |
| `Lanes-Scoped.cfg` | 0 | 45 / 29 | 0.316 | Isolated · BothServed |
| `Lifecycle-MissingCI.cfg` | 12 | 530 / 332 | 0.429 | NoRecoveredTimeout |
| `Lifecycle-PendingOwner.cfg` | 12 | 7,807 / 3,588 | 0.556 | NoRecoveredPublication |
| `Lifecycle-Replacement.cfg` | 12 | 13,998 / 5,670 | 0.657 | NoReplacement |
| `Lifecycle-ReusedBranch.cfg` | 12 | 64 / 41 | 0.426 | UniqueRef |
| `Lifecycle-WholeTip.cfg` | 0 | 39,011 / 17,805 | 1.912 | P1 · WholeTip · PreservesMain · SafeSettlement · UniqueRef · ReleasedAndWoken |

### Earlier controls and regressions

| Config | Exit | States | Seconds | Rule |
|---|---:|---:|---:|---|
| `Base-Admission.cfg` | 12 | 1,312 / 921 | 0.602 | Admission |
| `Base-ChangedCI-Mutation.cfg` | 12 | 494 / 383 | 0.488 | P1 |
| `Base-ChangedCI.cfg` | 0 | 8,766 / 4,471 | 0.697 | P1 |
| `Base-DeadHolder.cfg` | 13 | 12,573 / 8,093 | 2.168 | P4 |
| `Base-Deferral.cfg` | 12 | 26,868 / 11,839 | 1.087 | P6 |
| `Base-Delivery-Durable.cfg` | 0 | 123,027 / 45,031 | 12.350 | ExactAck · OneJob · P3Delivery · P4Release |
| `Base-Delivery.cfg` | 13 | 312,057 / 103,095 | 13.873 | P3Delivery |
| `Base-Dispatch.cfg` | 13 | 5,940 / 3,574 | 1.769 | P3 |
| `Base-Expiry.cfg` | 0 | 24 / 24 | 0.419 | P6Boundary |
| `Base-GreenLand-Mutation.cfg` | 12 | 5,513 / 3,563 | 0.715 | P1 |
| `Base-GreenLand.cfg` | 0 | 12,708 / 7,799 | 0.942 | P1 |
| `Base-Manual.cfg` | 13 | 34 / 30 | 0.425 | P3 |
| `Base-MovingHead-Bound.cfg` | 0 | 6 / 6 | 0.359 | P2 |
| `Base-MovingHead.cfg` | 12 | 6 / 6 | 0.375 | P2 |
| `Base-Notice.cfg` | 13 | 60 / 55 | 0.424 | P8Notice |
| `Base-OtherBaseCI.cfg` | 12 | 446 / 346 | 0.471 | P1 |
| `Base-Overlap-SplitWake.cfg` | 13 | 92,242 / 32,641 | 5.144 | P3Delivery |
| `Base-Reaper-Mutation.cfg` | 13 | 5,864 / 3,568 | 1.347 | P4 |
| `Base-Reaper.cfg` | 0 | 6,018 / 3,644 | 1.375 | P4 |
| `Base-Replay.cfg` | 12 | 718 / 524 | 0.473 | P2 |
| `Base-Review-Coherence.cfg` | 12 | 12,083 / 6,901 | 0.572 | P7Coherent |
| `Base-Review.cfg` | 0 | 16,781 / 9,899 | 0.596 | P7FirstRead |
| `Base-SavedDispatch-Mutation.cfg` | 13 | 330 / 241 | 0.555 | P3 |
| `Base-SavedDispatch.cfg` | 0 | 588 / 434 | 0.689 | P3 |
| `Base-SavedManual-Mutation.cfg` | 13 | 16 / 16 | 0.472 | P3 |
| `Base-SavedManual.cfg` | 0 | 16 / 16 | 0.423 | P3 |
| `Base-Suffix-SkipWitness.cfg` | 12 | 402 / 402 | 0.424 | NoOmission |
| `Base-Suffix.cfg` | 0 | 575 / 575 | 0.420 | P5Suffix |
| `Base-TargetAdvance.cfg` | 12 | 530 / 409 | 0.484 | P1 |
| `CurrentErrors-Recovery-Mutation.cfg` | 13 | 1,759 / 773 | 0.689 | P4 |
| `CurrentErrors-Recovery.cfg` | 0 | 1,560 / 706 | 0.671 | P4 |
| `Design-Admission-Mutation.cfg` | 12 | 582 / 243 | 0.421 | ReviewGateObserved |
| `Design-Atomic-Mutation.cfg` | 13 | 12,372 / 3,229 | 1.393 | P3 |
| `Design-Attempt-Mutation.cfg` | 13 | 65,020 / 16,074 | 8.664 | P4 |
| `Design-BuildIdentity-Mutation.cfg` | 12 | 179,674 / 41,161 | 2.940 | PushCIForAttempt |
| `Design-ChangedCI-Mutation.cfg` | 12 | 841 / 284 | 0.423 | P1 |
| `Design-ChangedCI.cfg` | 0 | 11,449 / 2,860 | 0.666 | P1 |
| `Design-Dead-Mutation.cfg` | 13 | 12,592 / 3,205 | 1.865 | P4 |
| `Design-Dead.cfg` | 0 | 16,574 / 4,318 | 3.056 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Deadline-Mutation.cfg` | 13 | 259 / 80 | 0.439 | P4 |
| `Design-Delivery-Duplicate.cfg` | 12 | 58 / 36 | 0.417 | OneJob |
| `Design-Delivery-Race.cfg` | 12 | 115,906 / 43,522 | 1.226 | NoDeliveryRace |
| `Design-Delivery-StaleAck.cfg` | 12 | 429 / 248 | 0.436 | ExactAck |
| `Design-Delivery.cfg` | 0 | 123,027 / 45,031 | 11.903 | ExactAck · OneJob · P3Delivery · P4Release |
| `Design-Digest-Mutation.cfg` | 12 | 300,269 / 71,479 | 4.637 | P6 |
| `Design-Expiry-Mutation.cfg` | 12 | 15 / 15 | 0.370 | P6Boundary |
| `Design-Expiry.cfg` | 0 | 24 / 24 | 0.357 | P6Boundary |
| `Design-H1-Witness.cfg` | 12 | 11,255 / 4,030 | 0.808 | NoHoleWitness |
| `Design-H1.cfg` | 0 | 54,499 / 13,064 | 9.322 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-H2-Witness.cfg` | 12 | 2,546 / 891 | 0.537 | NoHoleWitness |
| `Design-H2.cfg` | 0 | 10,664 / 2,820 | 2.361 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-H5-Witness.cfg` | 12 | 6,816 / 2,147 | 0.700 | NoHoleWitness |
| `Design-H5.cfg` | 0 | 1,070,472 / 235,730 | 147.047 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Ha-Witness.cfg` | 12 | 857 / 324 | 0.473 | NoHoleWitness |
| `Design-Ha.cfg` | 0 | 25,182 / 6,592 | 4.285 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Hb-Witness.cfg` | 12 | 198 / 85 | 0.405 | NoHoleWitness |
| `Design-Hb.cfg` | 0 | 49,179 / 14,150 | 5.644 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Historical-Mutation.cfg` | 13 | 24,498 / 6,430 | 3.237 | P4 |
| `Design-Idempotency-Mutation.cfg` | 12 | 32 / 20 | 0.359 | SingleStart |
| `Design-Member-Mutation.cfg` | 12 | 19,026 / 4,546 | 0.818 | P5 |
| `Design-Member.cfg` | 0 | 36,326 / 8,021 | 5.943 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-MovingHead-Mutation.cfg` | 12 | 6 / 6 | 0.373 | P2Head |
| `Design-MovingHead.cfg` | 0 | 6 / 6 | 0.352 | P2Head |
| `Design-NoCI.cfg` | 0 | 1,969 / 529 | 0.876 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Notice-Drop.cfg` | 13 | 60 / 55 | 0.372 | P8Notice |
| `Design-Notice-Key.cfg` | 13 | 775 / 580 | 0.525 | P8Notice |
| `Design-Operation-Mutation.cfg` | 12 | 268 / 134 | 0.378 | P2 |
| `Design-OtherBaseCI.cfg` | 12 | 554 / 199 | 0.373 | P1 |
| `Design-Overlap-MissingSubject.cfg` | 13 | 1,170 / 408 | 0.592 | P4Release |
| `Design-Overlap-OldWrite.cfg` | 13 | 168,825 / 63,406 | 9.377 | P3Delivery |
| `Design-Overlap-StaleAck.cfg` | 12 | 1,423 / 668 | 0.415 | ExactAck |
| `Design-Overlap-Witness.cfg` | 12 | 32,639 / 13,260 | 0.714 | NoOldReaderRace |
| `Design-Overlap.cfg` | 0 | 729,904 / 130,653 | 98.686 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Push-Mutation.cfg` | 12 | 6 / 6 | 0.362 | PushPlanned |
| `Design-Review-DropNotice.cfg` | 12 | 19,208 / 9,784 | 0.724 | P8Review |
| `Design-Review-EarlierMember.cfg` | 12 | 128,300 / 69,839 | 1.686 | NoEarlierMemberChange |
| `Design-Review-Early.cfg` | 12 | 286,095 / 121,965 | 2.618 | P7Ordered |
| `Design-Review-IDsOnly.cfg` | 12 | 138,428 / 78,507 | 1.882 | P7ExactCollection |
| `Design-Review-InFlight.cfg` | 12 | 128,209 / 69,809 | 1.685 | NoInFlightChange |
| `Design-Review-Mutation.cfg` | 12 | 8,673 / 2,773 | 0.591 | ReviewGateObserved |
| `Design-Review-NoSecond.cfg` | 12 | 57,494 / 31,103 | 0.994 | P7Snapshot |
| `Design-Review-Refusal.cfg` | 12 | 147,921 / 81,383 | 1.829 | NoUnstableRefusal |
| `Design-Review-Reversible.cfg` | 12 | 13,284,903 / 2,673,180 | 103.009 | P7Snapshot |
| `Design-Review-SecondRead.cfg` | 12 | 128,639 / 69,959 | 1.921 | NoSecondReadChange |
| `Design-Review.cfg` | 0 | 156,786 / 32,535 | 24.253 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Subject-Mutation.cfg` | 12 | 6,457 / 2,414 | 0.629 | P2 |
| `Design-Suffix-Attribution.cfg` | 13 | 575 / 575 | 0.478 | P5Suffix |
| `Design-Suffix-Mutation.cfg` | 13 | 550 / 550 | 0.553 | P5Suffix |
| `Design-Suffix.cfg` | 0 | 575 / 575 | 0.484 | P5Suffix |
| `Design-TargetAdvance-DivergentCAS.cfg` | 0 | 263 / 147 | 0.430 | ExpectedOldMain |
| `Design-TargetAdvance-Force-Mutation.cfg` | 12 | 19 / 16 | 0.478 | PreservesMain |
| `Design-TargetAdvance-HeadCAS.cfg` | 12 | 33 / 24 | 0.424 | ExpectedOldMain |
| `Design-TargetAdvance-LateSquash-Mutation.cfg` | 12 | 17 / 15 | 0.456 | P1 |
| `Design-TargetAdvance-Merge.cfg` | 0 | 989 / 519 | 0.585 | P1 · WholeTip · PreservesMain · AllAcknowledged · Settles |
| `Design-TargetAdvance-PrefixCAS.cfg` | 12 | 26 / 20 | 0.415 | ExpectedOldMain |
| `Design-TargetAdvance-Rebuild-Witness.cfg` | 12 | 263 / 147 | 0.478 | NoRecoveredRebuild |
| `Design-TargetAdvance-Step2b.cfg` | 12 | 837 / 284 | 0.460 | P1 |
| `Design-TargetAdvance.cfg` | 0 | 1,049 / 576 | 0.547 | P1 · WholeTip · PreservesMain · AllAcknowledged · Settles |
| `Design-TrainCI-Mutation.cfg` | 12 | 769 / 276 | 0.529 | P1 |
| `Design-TrainCI.cfg` | 0 | 9,907 / 2,464 | 2.089 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Version-Mutation.cfg` | 12 | 431 / 238 | 0.476 | AdmissionCI |
| `Design-Version.cfg` | 0 | 14,906 / 3,903 | 2.881 | P1 · P2 · P5 · P6 · CompatibleRead · CurrentAttempt · ReviewGateObserved · PushPlanned · AdmissionCI · SingleStart · TypedLane · P3 · P4 |
| `Design-Wake-Mutation.cfg` | 13 | 18,121 / 4,684 | 1.723 | P3 |
| `InitialCheck-Deferral-Mutation.cfg` | 12 | 26,868 / 11,839 | 0.929 | P6 |
| `InitialCheck-Deferral.cfg` | 0 | 27,625 / 12,260 | 1.009 | P6 |
| `Intent-Dispatch-Mutation.cfg` | 13 | 5,940 / 3,574 | 1.709 | P3 |
| `Intent-Dispatch.cfg` | 0 | 24,627 / 11,355 | 4.908 | P3 |
| `Intent-Manual-Mutation.cfg` | 13 | 34 / 30 | 0.418 | P3 |
| `Intent-Manual.cfg` | 0 | 82 / 54 | 0.476 | P3 |
| `Keys2306-Dispatch.cfg` | 13 | 330 / 241 | 0.784 | P3 |
| `Keys2306-Manual.cfg` | 13 | 16 / 16 | 0.480 | P3 |
| `Keys2306-Rollout.cfg` | 12 | 1,857 / 1,051 | 0.627 | P5 |
| `Recovery2299-Release.cfg` | 13 | 1,759 / 773 | 0.931 | P3 |
| `Recovery2299.cfg` | 13 | 1,759 / 773 | 0.721 | P4 |
| `Resume-Rollout-Mutation.cfg` | 12 | 1,857 / 1,051 | 0.592 | P5 |
| `Resume-Rollout.cfg` | 0 | 3,229 / 1,613 | 0.592 | P5 |
| `Resume-Suffix-Drop.cfg` | 13 | 811 / 472 | 0.657 | EventuallySelected |
| `Resume-Suffix-Retry.cfg` | 0 | 932 / 538 | 0.590 | EventuallySelected |
| `Resume-Suffix-Witness.cfg` | 12 | 293 / 205 | 0.578 | NoSkippedAttempt |
| `ReviewSnapshot-AppendOnly.cfg` | 0 | 5,035 / 2,060 | 0.360 | CoherentAtDetails |
| `ReviewSnapshot-ReversibleEdit.cfg` | 12 | 1,601 / 613 | 0.370 | CoherentAtDetails |
| `Subject-Replay-Mutation.cfg` | 12 | 718 / 524 | 0.713 | P2 |
| `Subject-Replay.cfg` | 0 | 11,995 / 7,183 | 1.199 | P2 |
