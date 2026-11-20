# Bounds and implementation obligations

## What TLC explored

One lane and one observed reservation, with an optional predecessor finishing a refusal and a successor at the reaper boundary. P4 follows the identity of the original reservation. A refresh may free it and reserve its successor in one CAS. The scan considers four distinct heads in FIFO tie order. The foreign holder starts with three. Each PR has one immutable head and one concluded head CI verdict. PR 2 is red in the scan workload. The build, recovery and dead-owner workloads use green heads. The deferral workload starts with PR 1 as the sole green head in a one-member train.

The environment interleaves a tick with a land task, another task's release, a periodic refresh, or a recovery tick. The scheduler can interrupt an invocation between modeled steps, including after each modeled durable write. The lane, GitHub state and per-task checkpoint cache survive. A rollout switches the handler on re-entry. The build workloads allow one additional interruption after the initial restart, including during cleanup and recovery. The deferral workload follows one fresh admission tick after release. Other workloads end at dispatch of the next independent tick or retirement of the observed reservation.

| Workload or schedule | Initial conditions and permitted orders |
|---|---|
| `scan` | The previous job has a legitimate refusal and input receipt for PR 1. The current tick can scan before, during or after release. Both green and red integrated CI are possible. |
| `deferral` | Four fixed PR/head identities. The author may add and remove a hold on PR 1 independently of the worker. Once the lane is free, the author may also edit its title. All other digest inputs stay fixed. A fresh tick checkpoints the clock at age zero or exactly 21,600 seconds relative to the holder snapshot. All three H-5 configs explore the same edit and interruption schedules. |
| `reserve`, `manual` | A free lane or a stopped inactive holder with no uncertain async effects. `BeforeBackstop`, when present, puts the foreground tick before the next expiry scan. `SavedWindowOnly` puts the interruption after saving the CAS answer and before dispatch. |
| `build` | Four clean heads against the original main. PR 4 conflicts when combined with earlier members. Attempt 0 and attempt 1 have different ref names. `VerifiedPrefixCut` places the rollout after a verified but partial landing, as in H-1. The code still has to produce both attempts, advance main, misclassify the merge, and publish a deferral. |
| `recover` | Three members and a versionless or older holder. One transient storage failure and one independent status-write failure are possible. `ForeignEffectsCut` places the rollout after a stored diagnostic and a GitHub squash still awaiting verification. No error, applied effect or refused member is seeded into that initial record. |
| `dead` | The owner may permanently end. A periodic tick detects it. An operator action would be needed for release, and this workload supplies none. |

A generation limit keeps the checker on one reservation. Stable order lets sets of members stand for ascending lists. The attempt bound is two of the implementation's three. The time model represents the first refresh after the strict `> 600` second age test. It makes no wall-clock service guarantee. The production backstop runs every 30 minutes, so expiry can take longer. See base logic.py 494–509 and README.md 12–17.

Weak fairness schedules continuously enabled foreground work, dispatch delivery, claim, expiry, dead-owner detection and repeated recovery ticks. A permanent stream of worker crashes, outages or CAS losers is outside the bound. Stuttering after every runnable obligation has disappeared is a real counterexample. A recovery cycle must continue to service enabled workers. The model assumes neither that a dispatch appears from nowhere nor that a human will release a stopped holder.

## Meaning of the checks

- **P1** compares the actual squashed prefix with green CI on an integrated tree that contains it. A PR-head run and a train-tip run have different identities. CI on the integrated tree is recorded independently of which result the queue asks for. The CI service has one fixed verdict per integrated-tree workload. The mutation reaches a squash with zero green integrated trees. Initial train CI, outer precheck and the inner merge check share the same tip binding, so this experiment does not establish that removing an individual re-read is sufficient to break P1.
- **P2** compares the caller's operation/subject with the provenance of the selected answer. The lane snapshot is deliberately fresh in every replay. That exercises the permission in C2. The unsafe reuse violates C1.
- **P3** matches land start, follow-up tick and completion release to the single transition of that kind under observation. A later unrelated queue event cannot pay an earlier dispatch debt. Delivery is idempotent in this bound. Distinct identities for arbitrarily many reservations require an implementation-level check.
- **P4** holds in the starting-reservation workload with fair expiry and a live land task. A permanently dead running task reaches stopped on base. A historical diagnostic can block every foreign-train release on BER-2299.
- **P5** checks the two unchanged, eligible suffix heads in the H-1 fixture. It observes their actual deferral at release. A verified prefix alone does not settle their disposition.

- **P6** checks a bounded response at the admission CAS. PR 1 is the only green head, the lane is available, and the fresh tick has seen the hold removed and computed a clear-input digest for the deferred head. The author can check whether the resulting reservation includes it. This measures a missed admission during a finite deferral window. Infinite starvation and a guarantee of when the scheduler fires are outside this check.

## Where the code still needs evidence

The model omits configuration and review-policy changes, moving PR heads, unrelated pushes to main, GitHub eventual consistency, multiple lanes, arbitrary retry counts, and timeouts other than the reaper and the H-5 deferral boundary. It fixes FIFO order and omits pagination, bisect, long-running CI, reruns, timers, image windows, version-specific admission filters and deployment coordination. It represents a combined tree by its base and members, and assumes the returned Git commit has the expected parents and content. Byte-for-byte Git tree validation and authorization of a squash remain implementation obligations.

The CAS actions project successful atomic commits and equal-record returns. An expected-value mismatch retries against a fresh record in Python. The model omits contention exhaustion and serialization errors. A member's fixed pull, settings, runs and commits reads become one snapshot checkpoint. Status fan-out, individual intent bookkeeping writes, opening and closing train PRs, and multiple fields of squash verification are grouped. The tick's admission positions through `mq:5:runs` are literal. Land-task sequence numbers are relative to its projected operations. Arbitrary interruption inside a grouped implementation action, legacy record shapes, hash serialization, async merge uncertainty, actual scheduler durability and GitHub idempotency still need Python and integration tests.

The source comparison uses the three named Git revisions. The four original Python reproductions were not executed. For H-5, a local probe ran the base Python queue with its repository test transport and checked the hold, replay, title-edit and six-hour cases. The comparisons in [COUNTEREXAMPLES.md](COUNTEREXAMPLES.md) identify the directly inspected test and distinguish the review stories supplied in the brief.

## Reproduce

Install the pinned jars beside [tools/VERSIONS.md](tools/VERSIONS.md). From this directory run `python3 run.py` for the whole matrix, or `python3 run.py Base-Replay.cfg` for one check. Use `--graph` to retain the explored state graph, or `--timeout 120` to set a per-run limit. A runner lock serializes local invocations.

Each invocation writes its copied inputs, TLC log and any JSON counterexample under ignored `out/`. Exit 0 means the search completed with the configured rule satisfied, 12 denotes an invariant counterexample, and 13 denotes a temporal counterexample. A multi-config invocation runs all requested searches and returns its first nonzero exit. [cost.log](cost.log) records every TLC run, including preliminary tool or specification errors. The final matrix uses module SHA-256 `21206ab775d93f9bdefb13df4621a9a06a0058b5ff46419ec391a8208f5fb707`.

## Step 2b qualification

The results above refer to the historical model hashes. The strengthened P1 observes the actual applied parent, the ordered prefix tree and the CI verdict for the exact train tip. Current and redesign workloads now include an independent target advance during landing. Both can violate P1 with ordinary head-pinned provider semantics. The full configuration matrix and the status of later priorities are in the [Step 2b results](STEP-2B.md).
