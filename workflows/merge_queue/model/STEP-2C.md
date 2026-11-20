# Step 2c stopped at the expected old SHA

**P1 passes for both commit forms.** The queue can publish the exact tested tip while preserving all history on main. A stronger landing condition in the brief requires any independent advance from the build base M to reject that publication. The provider's fast-forward check cannot enforce this condition. Both counterexamples involve a real change of the target by each writer. [Design and API contract](DESIGN.md)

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

The Step 2b module is preserved byte-for-byte in [step2b/Design.tla](step2b/Design.tla). The [runner](run.py) selects that module for the historical Spec and WitnessNext configs. The former Design-TargetAdvance input remains available as Design-TargetAdvance-Step2b. The Step 2c configurations select RefSpec in [Design.tla](Design.tla). Each run records the SHA-256 hashes of its actual module and config. [Step 2b results](STEP-2B.md)

## Run receipts

State counts are generated / distinct. Exit 12 is the requested outcome for counterexamples and reachability witnesses. All runs used one TLC worker and the shared run lock. The first invocation of each of the eight RefSpec configs exited 150 before exploration because a name collided with an operator in Sequences. One source correction round produced the completed searches below. All eight setup errors and their durations are retained in [cost.log](cost.log).

| Config | Exit | States | Seconds | Rule |
|---|---:|---:|---:|---|
| `Base-TargetAdvance.cfg` | 12 | 530 / 409 | 0.593 | P1 |
| `Design-TargetAdvance.cfg` | 0 | 1,049 / 576 | 0.526 | P1, WholeTip, PreservesMain, AllAcknowledged, Settles |
| `Design-TargetAdvance-Merge.cfg` | 0 | 989 / 519 | 0.417 | P1, WholeTip, PreservesMain, AllAcknowledged, Settles |
| `Design-TargetAdvance-LateSquash-Mutation.cfg` | 12 | 17 / 15 | 0.368 | P1 |
| `Design-TargetAdvance-Force-Mutation.cfg` | 12 | 19 / 16 | 0.352 | PreservesMain |
| `Design-TargetAdvance-DivergentCAS.cfg` | 0 | 263 / 147 | 0.358 | ExpectedOldMain |
| `Design-TargetAdvance-PrefixCAS.cfg` | 12 | 26 / 20 | 0.361 | ExpectedOldMain |
| `Design-TargetAdvance-HeadCAS.cfg` | 12 | 33 / 24 | 0.372 | ExpectedOldMain |
| `Design-TargetAdvance-Rebuild-Witness.cfg` | 12 | 263 / 147 | 0.370 | NoRecoveredRebuild |
| `Design-TargetAdvance-Step2b.cfg` | 12 | 837 / 284 | 0.524 | P1 |
| `Design-Ha-Witness.cfg` | 12 | 857 / 324 | 0.429 | NoHoleWitness |

## Decision and remaining checks

Accepting fast-forward publication would preserve bounded P1. Requiring the original main SHA at application would require a different provider-side precondition. The stop leaves the two-reservation/two-reconciler checks, suffix and moving-head checks, expiry-boundary checks, overlapping rollout, integrated P7 window, and P8 notice controls pending. Earlier config results and the isolated REST snapshot lemma retain their published bounds. [Author rules](RULES.md) · [Sixth current-queue counterexample](COUNTEREXAMPLES.md#6--main-changes-after-the-final-parent-check--p1--emergent-bounded)
