# Step 2c · whole-train publication and queue rules

Historical results at `b4993ad`. The [Step 2e results](STEP-2E.md) supersede the overlapping migration, ideal notice receiver and REST freshness assumptions.

**Corrected expectation.** The brief was wrong to predict rejection after every independent advance of main. The accepted contract is fast-forward ancestry. A queue move must publish the tested tip, preserve main's earlier history and land exactly the tested member trees. Both commit forms pass. The two traces below are allowed behavior. Exact equality to the build base is a diagnostic comparison outside P1–P8. [Design and API contract](DESIGN.md)

| Step in each nine-action trace | Squash chain | Merge chain |
|---|---|---|
| Build three members on M = 0 and push the private ref | First-parent chain 0, 11, 12, 13 | Same chain. Commit 11 also has PR head 1 as a parent |
| Record green CI for tip 13 and submit the ref update | main = 0 | main = 0 |
| Independent fast-forward before provider application | main advances to 11 | main advances to 1 |
| Apply the submitted update | 11 is an ancestor of 13. Main advances to 13 | 1 is an ancestor of 13. Main advances to 13 |

By contrast, independent commit 4 descends from 0 on a separate branch. It is absent from the ancestry of 13. In the recovery witness the provider rejects the original update, the queue observes main 4, builds commits 21–23 on it and obtains new push CI for 23. The second update succeeds and its reply is lost. The worker observes 23 on main, records the landed plan with three member intents, obtains their receipts and acknowledges all three. The 27-action trace ends in Done.

## What the checker reads

| Actions or predicate | State and evidence |
|---|---|
| BuildOne, PushTrain | The fixture starts after admission with three pinned heads and a fixed FIFO. The plan fixes parent order, commit names, ref and attempt. The object database gains one immutable labelled commit at a time. An ordered sequence represents a tree. |
| CIConcludes, ObserveGreen, Submit | The CI service observes the pushed ref and records its terminal green on the repository, ref, tip and attempt. The lane persists the publication intent. Submission makes a provider request pending. This fixture assumes that each pushed attempt eventually gets a successful verdict which stays green. |
| IndependentUpdate, ApplyPatch | An independent writer can fast-forward once during testing or landing, including between submission and application. It may choose any reachable object in the bounded database. ApplyPatch evaluates the live parent graph at application. Audit records each actual queue move of main. |
| P1, WholeTip, PreservesMain | Read the landed objects, their actual parents and trees and qualifying CI available when main moved. Compare to the manifest for every published member. Also check the destination and number of members, and reachability of the previous main from the new tip. External writes supply the environment for this queue guarantee. |
| ExpectedOldMain | Compare the observed pre-update main with the base of the tested plan for each effective queue ref move. An already-current ref produces no move. |
| Reconcile, ClosePR, AckPR, Finish | The model separates apply, possible loss of its reply, observation, member receipt and lane acknowledgement. Reconciliation records the landed manifest and the whole set of member obligations atomically. Settlement assumes definitive provider outcomes, idempotent semantic receipts and weak fairness of productive work. |

The bound is one repository, one admitted generation, three members, at most two build attempts, one outside write and one lost reply. The squash mutation gives the submitting client a final parent check. The other writer advances main after that check and before the provider creates the first member commit. This single applied member suffices to violate P1. The force mutation publishes the prebuilt tip over divergent commit 4 and violates preservation of main history. Conflating these two properties would obscure which mutation the P1 oracle detects.

The Step 2b module is preserved byte-for-byte in [step2b/Design.tla](step2b/Design.tla). The [runner](run.py) selects that module for the historical Spec and WitnessNext configs. The former Design-TargetAdvance input remains available as Design-TargetAdvance-Step2b. The whole-tip configurations select RefSpec. The continuation uses focused specs in [Design.tla](Design.tla) and [Queue.tla](Queue.tla). Each run records hashes of its module, config and imported model files. [Step 2b results](STEP-2B.md)

## What the continued checks establish

All intended design controls passed within the bounds below. No P1–P8 design stop was reached. The current-queue failures and the intentional mutation and reachability results are identified in the matrix.

| Rule | Mechanism checked | What exposes its absence |
|---|---|---|
| P2 | On replay, bind the run observation to the PR and its head. The moving-head fixture includes an unchanged green head and a replacement red head. The current-queue check calls its actual modeled checkpoint lookup and provenance audit. | A positional read and the design's omitted-head mutation reuse the old answer. Binding the subject passes on both sides. |
| P3, P4 | Two successive reservations for one PR each owe their own start, release and wake. Two workers read a key and revision, send independently, observe acceptance and later see a receipt. The lane compares the revision and exact owed key when acknowledging. The receiver deduplicates repeated requests. | Volatile dispatch can disappear before send. Duplicate acceptance creates two logical jobs. A kind-only stale acknowledgement clears a successor's unpaid start. The normal race witness reaches delivery of all four keys after loss, duplicate acceptance, a stale acknowledgement and a CAS loser. |
| P5 | Release records a head-specific retry or decline for every held member, keeps eligible heads in order, and services the actual surviving FIFO ahead of a later arrival. The selection check enumerates 125 assignments of the four decline reasons and eligibility over three held heads. | Dropping an eligible head or borrowing the first member's reason fails. In the original queue replay, skipping the rest of the attempt after one verified landing is reachable. Both eligible suffix heads can still be selected after release. Removing them from the actual FIFO fails that progress check. |
| P6 | The scan checks the saved head, digest and age. It exercises all 12 combinations of matching/changed head, matching/changed digest, and ages 21,599, 21,600 and 21,601 seconds. | Making expiry inclusive excludes the otherwise eligible matching head at exactly 21,600. Step 1's lifted-hold replay remains a distinct check. |
| P3, P4 across rollout | A newer reader reconstructs the start for an old reserved record lacking the new owed field. The known predecessor retains a stable reservation identity. A legacy worker can retain an old receipt, read the successor at its current revision and propose its old record shape. The storage write must enforce the schema fence as well as the revision. | Allowing a legacy rewrite loses pending work. Omitting the reconstructed start strands the old reservation. Permitting an old worker's kind-only acknowledgement credits an unpaid successor. The positive witness reaches all acknowledgements after an old stale acknowledgement and a denied legacy write attempt. |
| P7 | Record the ref intent, then read each pinned member. Collect all review pages, read requests, collect all pages again, compare complete records and retry or refuse on disagreement. Only approved gates can submit the tested tip. Inspect the independent gate oracle when the provider actually moves main. | Omitting the second collection can publish with a blocking snapshot. Comparing only IDs fails exact collection coherence. Reading before the intent allows already stale gate evidence. Reversible in-place review changes also break the snapshot guarantee. |
| P8 | A decline CAS persists a typed notice for (PR, head, reason). Confirmation follows visible publication. Repeated observations and one lost receipt exercise replay against the same logical notice. A later head and a changed reason have their own notices. | Dropping the intent leaves a decline unexplained. Omitting the head aliases successive declines. An append-only receiver can expose two copies after a lost receipt. The integrated review refusal also fails P8 when its notice is dropped. |

### Where the P7 window starts and ends

For each PR, the snapshot time is its **middle details read**. For any row, the readings that produced the two equal collections bracket that instant. With stable ordering, complete pagination and append-only reviews apart from irreversible dismissals, the sampled row agrees with its state then. Requests come from that same details read. A mismatch causes a second attempt, then refusal for the tick if it persists. A refused train cannot submit its ref intent. The model atomically saves the decline and notice, keeps the other members in FIFO, and releases after observing publication. The unstable-read witness reaches that release.

The three boundary witnesses reach a real modeled ref move with a blocking change during the second review collection, while a later train member is being read, and after submission but before provider application. In the earlier-member witness, PR 1's evidence changes while PR 3 still has its details read pending. The in-flight witness changes the observed input after submission. Both finish at ApplyPatch. The design makes a per-member assertion through the instant main moves. The first member's window can be longer than the last member's. [Review reader](ReviewGate.tla) · [Publication and refusal](Design.tla)

For the details-first current gate specified in the brief, TLC verifies the first-read bound when the inputs stay stable. That reader can also combine individually valid observations with no common clear instant. The current-gate fixture models the supplied two-read contract and the common application boundary for an approved submission. The checkout's Python handler contains the accepted-verdict check and does not supply that integrated GitHub-review gate. The Python compatibility run below concerns pending effects.

### Scope, fairness and implementation evidence

The checks are bounded projections. The dispatch workload covers two generations for one PR, two workers, one lost reply, and eventual receipt publication. Fair workers and stable dependencies are required for progress. Release abstracts completion of the land job in this workload. The separate dead-holder configs check recovery when that completion never arrives. The service counts accepted logical writes independently of the journal. Reserve, release, remote publication and both workers have separate fairness obligations. The overlap fixture permits one attempted legacy rewrite after migration. A known old holder supplies its reservation identity. Migration of an ambiguous record requires independent recovery evidence.

The suffix workload drains one head at a time on an available lane with stable inputs and finite arrivals. The current-queue notice fixture represents a silent admission decline. Other current-queue paths publish statuses for terminal outcomes. The design notice workload checks both PR choices, two heads, all four reasons, repetition on the same head, a change of reason and one lost receipt. Each key must name a single author-visible object. An implementation needs an atomic upsert or the equivalent at that receiver. An ordinary append followed by a best-effort search cannot establish P8. Generation fencing at the storage writer and receiver-side idempotency are design obligations.

The review workload follows three FIFO members. One arbitrarily chosen member has mutable inputs, and the other two have clear, stable inputs. There are at most two review rows, one row per page, with one or two reviewers and two collection attempts per member. The latest decisive row for each reviewer governs its objection. A dismissal clears that decision. The request flag represents a nonempty set of requested users or teams, with one independent addition. External edits are permitted up to provider application. The tests cover each PR's window and include an earlier member becoming blocked. They do not establish simultaneous train-wide authorization. The fixed CI/target slice isolates review timing. The independent target-writer and changing-CI configs retain their own bounds. [Author rules](RULES.md)

The mixed-version Python replay loads the unmodified v1 handler at `50af23fc9e774bd8e6a854ff0d3e16899dbabad7` and the handler in this checkout. They share a mock Git transport and a compare-and-swap store, with independent task checkpoints. The v1 invocation has already written its train merge when its acknowledgement pauses. The newer invocation reads the v1 wire record without a members field and with an unresolved intent, reconciles the applied effect and releases. The old acknowledgement loses its CAS. The test checks that the released record survives and that the mock receives exactly one train merge and one member merge. This exercises a real compatibility boundary of the current handler. The redesigned handlers and storage fence exist only in the model. [Executable replay](test_rollout_replay.py)

The Python replay and all current merge-queue handler tests passed, 504 tests in 22.76 seconds. A separate call to the current handler’s `deferred()` agreed with the model in all 12 head, digest and expiry combinations. The replay fixture uses HTTPX MockTransport. Run `python -m pytest -q workflows/merge_queue/model/test_rollout_replay.py workflows/tests/test_merge_queue*.py` from the repository root with the test dependencies and the pinned Git object available.

## Run matrix

All 127 configs ran serially. The 83 configurations present at `354c91d` retained their exit, violated rule and generated/distinct counts, including the six current-queue counterexamples. The tables give the latest run on the committed inputs. Exit 0 means the checks passed, 12 records an invariant counterexample or a deliberate reachability witness, and 13 records a temporal counterexample. Module, dependency and config hashes and intermediate setup failures are retained in [cost.log](cost.log). For the initial continuation runs, the TLC specification embedding required two setup corrections and the eligibility module required one syntax correction. A boundary witness was tightened to require the other member's snapshot still to be in progress.

### Continuation configs

| Config | Exit | States generated / distinct | Seconds | Rule |
|---|---:|---:|---:|---|
| [Base-Delivery-Durable](Base-Delivery-Durable.cfg) | 0 | 123,027 / 45,031 | 11.000 | ExactAck OneJob P3Delivery P4Release |
| [Base-Delivery](Base-Delivery.cfg) | 13 | 312,057 / 103,095 | 12.432 | P3Delivery |
| [Base-Expiry](Base-Expiry.cfg) | 0 | 24 / 24 | 0.428 | P6Boundary |
| [Base-MovingHead-Bound](Base-MovingHead-Bound.cfg) | 0 | 6 / 6 | 0.467 | P2 |
| [Base-MovingHead](Base-MovingHead.cfg) | 12 | 6 / 6 | 0.457 | P2 |
| [Base-Notice](Base-Notice.cfg) | 13 | 96 / 96 | 0.471 | P8Notice |
| [Base-Overlap-SplitWake](Base-Overlap-SplitWake.cfg) | 13 | 92,242 / 32,641 | 4.977 | P3Delivery |
| [Base-Review-Coherence](Base-Review-Coherence.cfg) | 12 | 6,379 / 3,659 | 0.479 | P7Coherent |
| [Base-Review](Base-Review.cfg) | 0 | 8,637 / 5,085 | 0.466 | P7FirstRead |
| [Base-Suffix-SkipWitness](Base-Suffix-SkipWitness.cfg) | 12 | 402 / 402 | 0.414 | NoOmission |
| [Base-Suffix](Base-Suffix.cfg) | 0 | 575 / 575 | 0.426 | P5Suffix |
| [Design-Delivery-Duplicate](Design-Delivery-Duplicate.cfg) | 12 | 58 / 36 | 0.372 | OneJob |
| [Design-Delivery-Race](Design-Delivery-Race.cfg) | 12 | 115,906 / 43,522 | 1.040 | NoDeliveryRace |
| [Design-Delivery-StaleAck](Design-Delivery-StaleAck.cfg) | 12 | 429 / 248 | 0.369 | ExactAck |
| [Design-Delivery](Design-Delivery.cfg) | 0 | 123,027 / 45,031 | 9.812 | ExactAck OneJob P3Delivery P4Release |
| [Design-Expiry-Mutation](Design-Expiry-Mutation.cfg) | 12 | 15 / 15 | 0.376 | P6Boundary |
| [Design-Expiry](Design-Expiry.cfg) | 0 | 24 / 24 | 0.347 | P6Boundary |
| [Design-MovingHead-Mutation](Design-MovingHead-Mutation.cfg) | 12 | 6 / 6 | 0.351 | P2Head |
| [Design-MovingHead](Design-MovingHead.cfg) | 0 | 6 / 6 | 0.377 | P2Head |
| [Design-Notice-Append](Design-Notice-Append.cfg) | 13 | 9,768 / 3,992 | 0.644 | P8Notice |
| [Design-Notice-Drop](Design-Notice-Drop.cfg) | 13 | 96 / 96 | 0.417 | P8Notice |
| [Design-Notice-Key](Design-Notice-Key.cfg) | 13 | 10,792 / 4,184 | 0.637 | P8Notice |
| [Design-Notice](Design-Notice.cfg) | 0 | 8,168 / 3,128 | 0.584 | P8Notice |
| [Design-Overlap-Actors](Design-Overlap-Actors.cfg) | 0 | 35,860 / 14,133 | 3.780 | ExactAck OneJob P3Delivery P4Release |
| [Design-Overlap-MissingSubject](Design-Overlap-MissingSubject.cfg) | 13 | 1,170 / 408 | 0.576 | P4Release |
| [Design-Overlap-OldWrite](Design-Overlap-OldWrite.cfg) | 13 | 168,825 / 63,406 | 8.035 | P3Delivery |
| [Design-Overlap-StaleAck](Design-Overlap-StaleAck.cfg) | 12 | 1,423 / 668 | 0.481 | ExactAck |
| [Design-Overlap-Witness](Design-Overlap-Witness.cfg) | 12 | 32,639 / 13,260 | 0.709 | NoOldReaderRace |
| [Design-Review-DropNotice](Design-Review-DropNotice.cfg) | 12 | 9,345 / 4,650 | 0.531 | P8Review |
| [Design-Review-EarlierMember](Design-Review-EarlierMember.cfg) | 12 | 73,039 / 39,916 | 1.239 | NoEarlierMemberChange |
| [Design-Review-Early](Design-Review-Early.cfg) | 12 | 152,531 / 64,609 | 1.640 | P7Ordered |
| [Design-Review-IDsOnly](Design-Review-IDsOnly.cfg) | 12 | 75,286 / 42,623 | 1.255 | P7ExactCollection |
| [Design-Review-InFlight](Design-Review-InFlight.cfg) | 12 | 72,976 / 39,896 | 1.238 | NoInFlightChange |
| [Design-Review-NoSecond](Design-Review-NoSecond.cfg) | 12 | 32,062 / 17,108 | 0.820 | P7Snapshot |
| [Design-Review-Publication](Design-Review-Publication.cfg) | 0 | 129,552 / 74,927 | 4.290 | P1 WholeTip PreservesMain P7Snapshot P7Coherent P7Ordered P7ExactCollection P5Review P8Review RefusalSettles |
| [Design-Review-Refusal](Design-Review-Refusal.cfg) | 12 | 77,699 / 42,638 | 1.248 | NoUnstableRefusal |
| [Design-Review-Reversible](Design-Review-Reversible.cfg) | 12 | 7,553,296 / 1,513,323 | 55.407 | P7Snapshot |
| [Design-Review-SecondRead](Design-Review-SecondRead.cfg) | 12 | 73,382 / 40,109 | 1.188 | NoSecondReadChange |
| [Design-Suffix-Attribution](Design-Suffix-Attribution.cfg) | 13 | 575 / 575 | 0.427 | P5Suffix |
| [Design-Suffix-Mutation](Design-Suffix-Mutation.cfg) | 13 | 550 / 550 | 0.418 | P5Suffix |
| [Design-Suffix](Design-Suffix.cfg) | 0 | 575 / 575 | 0.462 | P5Suffix |
| [Resume-Suffix-Drop](Resume-Suffix-Drop.cfg) | 13 | 811 / 472 | 0.593 | EventuallySelected |
| [Resume-Suffix-Retry](Resume-Suffix-Retry.cfg) | 0 | 932 / 538 | 0.524 | EventuallySelected |
| [Resume-Suffix-Witness](Resume-Suffix-Witness.cfg) | 12 | 293 / 205 | 0.528 | NoSkippedAttempt |

### Previous configs rerun on this tree

| Config | Exit | States generated / distinct | Seconds | Rule |
|---|---:|---:|---:|---|
| [Base-Admission](Base-Admission.cfg) | 12 | 1,312 / 921 | 0.839 | Admission |
| [Base-ChangedCI-Mutation](Base-ChangedCI-Mutation.cfg) | 12 | 494 / 383 | 0.703 | P1 |
| [Base-ChangedCI](Base-ChangedCI.cfg) | 0 | 8,766 / 4,471 | 0.730 | P1 |
| [Base-DeadHolder](Base-DeadHolder.cfg) | 13 | 12,573 / 8,093 | 2.355 | P4 |
| [Base-Deferral](Base-Deferral.cfg) | 12 | 26,868 / 11,839 | 1.415 | P6 |
| [Base-Dispatch](Base-Dispatch.cfg) | 13 | 5,940 / 3,574 | 1.772 | P3 |
| [Base-GreenLand-Mutation](Base-GreenLand-Mutation.cfg) | 12 | 5,513 / 3,563 | 0.801 | P1 |
| [Base-GreenLand](Base-GreenLand.cfg) | 0 | 12,708 / 7,799 | 1.022 | P1 |
| [Base-Manual](Base-Manual.cfg) | 13 | 34 / 30 | 0.475 | P3 |
| [Base-OtherBaseCI](Base-OtherBaseCI.cfg) | 12 | 446 / 346 | 0.582 | P1 |
| [Base-Reaper-Mutation](Base-Reaper-Mutation.cfg) | 13 | 5,864 / 3,568 | 1.634 | P4 |
| [Base-Reaper](Base-Reaper.cfg) | 0 | 6,018 / 3,644 | 1.302 | P4 |
| [Base-Replay](Base-Replay.cfg) | 12 | 718 / 524 | 0.468 | P2 |
| [Base-SavedDispatch-Mutation](Base-SavedDispatch-Mutation.cfg) | 13 | 330 / 241 | 0.597 | P3 |
| [Base-SavedDispatch](Base-SavedDispatch.cfg) | 0 | 588 / 434 | 0.650 | P3 |
| [Base-SavedManual-Mutation](Base-SavedManual-Mutation.cfg) | 13 | 16 / 16 | 0.426 | P3 |
| [Base-SavedManual](Base-SavedManual.cfg) | 0 | 16 / 16 | 0.423 | P3 |
| [Base-TargetAdvance](Base-TargetAdvance.cfg) | 12 | 530 / 409 | 0.464 | P1 |
| [CurrentErrors-Recovery-Mutation](CurrentErrors-Recovery-Mutation.cfg) | 13 | 1,759 / 773 | 0.607 | P4 |
| [CurrentErrors-Recovery](CurrentErrors-Recovery.cfg) | 0 | 1,560 / 706 | 0.601 | P4 |
| [Design-Admission-Mutation](Design-Admission-Mutation.cfg) | 12 | 582 / 243 | 0.417 | ReviewGateObserved |
| [Design-Atomic-Mutation](Design-Atomic-Mutation.cfg) | 13 | 12,372 / 3,229 | 1.499 | P3 |
| [Design-Attempt-Mutation](Design-Attempt-Mutation.cfg) | 13 | 65,020 / 16,074 | 9.166 | P4 |
| [Design-BuildIdentity-Mutation](Design-BuildIdentity-Mutation.cfg) | 12 | 179,674 / 41,161 | 4.547 | PushCIForAttempt |
| [Design-ChangedCI-Mutation](Design-ChangedCI-Mutation.cfg) | 12 | 841 / 284 | 0.704 | P1 |
| [Design-ChangedCI](Design-ChangedCI.cfg) | 0 | 11,449 / 2,860 | 1.224 | P1 |
| [Design-Dead-Mutation](Design-Dead-Mutation.cfg) | 13 | 12,592 / 3,205 | 2.890 | P4 |
| [Design-Dead](Design-Dead.cfg) | 0 | 16,574 / 4,318 | 3.743 | Step 2b P1–P6 and decision checks |
| [Design-Deadline-Mutation](Design-Deadline-Mutation.cfg) | 13 | 259 / 80 | 0.612 | P4 |
| [Design-Digest-Mutation](Design-Digest-Mutation.cfg) | 12 | 300,269 / 71,479 | 7.331 | P6 |
| [Design-H1-Witness](Design-H1-Witness.cfg) | 12 | 11,255 / 4,030 | 1.098 | NoHoleWitness |
| [Design-H1](Design-H1.cfg) | 0 | 54,499 / 13,064 | 10.405 | Step 2b P1–P6 and decision checks |
| [Design-H2-Witness](Design-H2-Witness.cfg) | 12 | 2,546 / 891 | 1.511 | NoHoleWitness |
| [Design-H2](Design-H2.cfg) | 0 | 10,664 / 2,820 | 3.171 | Step 2b P1–P6 and decision checks |
| [Design-H5-Witness](Design-H5-Witness.cfg) | 12 | 6,816 / 2,147 | 1.530 | NoHoleWitness |
| [Design-H5](Design-H5.cfg) | 0 | 1,070,472 / 235,730 | 157.451 | Step 2b P1–P6 and decision checks |
| [Design-Ha-Witness](Design-Ha-Witness.cfg) | 12 | 857 / 324 | 0.541 | NoHoleWitness |
| [Design-Ha](Design-Ha.cfg) | 0 | 25,182 / 6,592 | 4.473 | Step 2b P1–P6 and decision checks |
| [Design-Hb-Witness](Design-Hb-Witness.cfg) | 12 | 198 / 85 | 0.469 | NoHoleWitness |
| [Design-Hb](Design-Hb.cfg) | 0 | 49,179 / 14,150 | 5.713 | Step 2b P1–P6 and decision checks |
| [Design-Historical-Mutation](Design-Historical-Mutation.cfg) | 13 | 24,498 / 6,430 | 3.361 | P4 |
| [Design-Idempotency-Mutation](Design-Idempotency-Mutation.cfg) | 12 | 32 / 20 | 0.354 | SingleStart |
| [Design-Member-Mutation](Design-Member-Mutation.cfg) | 12 | 19,026 / 4,546 | 0.873 | P5 |
| [Design-Member](Design-Member.cfg) | 0 | 36,326 / 8,021 | 5.940 | Step 2b P1–P6 and decision checks |
| [Design-NoCI](Design-NoCI.cfg) | 0 | 1,969 / 529 | 0.884 | Step 2b P1–P6 and decision checks |
| [Design-Operation-Mutation](Design-Operation-Mutation.cfg) | 12 | 268 / 134 | 0.403 | P2 |
| [Design-OtherBaseCI](Design-OtherBaseCI.cfg) | 12 | 554 / 199 | 0.416 | P1 |
| [Design-Overlap](Design-Overlap.cfg) | 0 | 729,904 / 130,653 | 100.778 | Step 2b P1–P6 and decision checks |
| [Design-Push-Mutation](Design-Push-Mutation.cfg) | 12 | 6 / 6 | 0.374 | PushPlanned |
| [Design-Review-Mutation](Design-Review-Mutation.cfg) | 12 | 8,673 / 2,773 | 0.660 | ReviewGateObserved |
| [Design-Review](Design-Review.cfg) | 0 | 156,786 / 32,535 | 22.939 | Step 2b P1–P6 and decision checks |
| [Design-Subject-Mutation](Design-Subject-Mutation.cfg) | 12 | 6,457 / 2,414 | 0.543 | P2 |
| [Design-TargetAdvance-DivergentCAS](Design-TargetAdvance-DivergentCAS.cfg) | 0 | 263 / 147 | 0.369 | ExpectedOldMain |
| [Design-TargetAdvance-Force-Mutation](Design-TargetAdvance-Force-Mutation.cfg) | 12 | 19 / 16 | 0.413 | PreservesMain |
| [Design-TargetAdvance-HeadCAS](Design-TargetAdvance-HeadCAS.cfg) | 12 | 33 / 24 | 0.423 | ExpectedOldMain |
| [Design-TargetAdvance-LateSquash-Mutation](Design-TargetAdvance-LateSquash-Mutation.cfg) | 12 | 17 / 15 | 0.434 | P1 |
| [Design-TargetAdvance-Merge](Design-TargetAdvance-Merge.cfg) | 0 | 989 / 519 | 0.565 | P1 WholeTip PreservesMain AllAcknowledged Settles |
| [Design-TargetAdvance-PrefixCAS](Design-TargetAdvance-PrefixCAS.cfg) | 12 | 26 / 20 | 0.474 | ExpectedOldMain |
| [Design-TargetAdvance-Rebuild-Witness](Design-TargetAdvance-Rebuild-Witness.cfg) | 12 | 263 / 147 | 0.532 | NoRecoveredRebuild |
| [Design-TargetAdvance-Step2b](Design-TargetAdvance-Step2b.cfg) | 12 | 837 / 284 | 0.528 | P1 |
| [Design-TargetAdvance](Design-TargetAdvance.cfg) | 0 | 1,049 / 576 | 0.535 | P1 WholeTip PreservesMain AllAcknowledged Settles |
| [Design-TrainCI-Mutation](Design-TrainCI-Mutation.cfg) | 12 | 769 / 276 | 0.526 | P1 |
| [Design-TrainCI](Design-TrainCI.cfg) | 0 | 9,907 / 2,464 | 2.378 | Step 2b P1–P6 and decision checks |
| [Design-Version-Mutation](Design-Version-Mutation.cfg) | 12 | 431 / 238 | 0.477 | AdmissionCI |
| [Design-Version](Design-Version.cfg) | 0 | 14,906 / 3,903 | 2.973 | Step 2b P1–P6 and decision checks |
| [Design-Wake-Mutation](Design-Wake-Mutation.cfg) | 13 | 18,121 / 4,684 | 1.680 | P3 |
| [InitialCheck-Deferral-Mutation](InitialCheck-Deferral-Mutation.cfg) | 12 | 26,868 / 11,839 | 1.081 | P6 |
| [InitialCheck-Deferral](InitialCheck-Deferral.cfg) | 0 | 27,625 / 12,260 | 1.037 | P6 |
| [Intent-Dispatch-Mutation](Intent-Dispatch-Mutation.cfg) | 13 | 5,940 / 3,574 | 1.743 | P3 |
| [Intent-Dispatch](Intent-Dispatch.cfg) | 0 | 24,627 / 11,355 | 4.951 | P3 |
| [Intent-Manual-Mutation](Intent-Manual-Mutation.cfg) | 13 | 34 / 30 | 0.435 | P3 |
| [Intent-Manual](Intent-Manual.cfg) | 0 | 82 / 54 | 0.463 | P3 |
| [Keys2306-Dispatch](Keys2306-Dispatch.cfg) | 13 | 330 / 241 | 0.670 | P3 |
| [Keys2306-Manual](Keys2306-Manual.cfg) | 13 | 16 / 16 | 0.418 | P3 |
| [Keys2306-Rollout](Keys2306-Rollout.cfg) | 12 | 1,857 / 1,051 | 0.591 | P5 |
| [Recovery2299-Release](Recovery2299-Release.cfg) | 13 | 1,759 / 773 | 0.880 | P3 |
| [Recovery2299](Recovery2299.cfg) | 13 | 1,759 / 773 | 0.776 | P4 |
| [Resume-Rollout-Mutation](Resume-Rollout-Mutation.cfg) | 12 | 1,857 / 1,051 | 0.584 | P5 |
| [Resume-Rollout](Resume-Rollout.cfg) | 0 | 3,229 / 1,613 | 0.581 | P5 |
| [ReviewSnapshot-AppendOnly](ReviewSnapshot-AppendOnly.cfg) | 0 | 5,035 / 2,060 | 0.417 | CoherentAtDetails |
| [ReviewSnapshot-ReversibleEdit](ReviewSnapshot-ReversibleEdit.cfg) | 12 | 1,601 / 613 | 0.376 | CoherentAtDetails |
| [Subject-Replay-Mutation](Subject-Replay-Mutation.cfg) | 12 | 718 / 524 | 0.707 | P2 |
| [Subject-Replay](Subject-Replay.cfg) | 0 | 11,995 / 7,183 | 1.235 | P2 |
