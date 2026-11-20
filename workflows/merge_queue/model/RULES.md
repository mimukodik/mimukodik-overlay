# Rules a PR author can check

| Rule | What I can check |
|---|---|
| P1 | My landed commit has the planned parents and exactly my prefix tree from the train whose specific tip passed CI. The queue's update preserves all history then reachable from main. |
| P2 | The evidence for admitting or landing my change belongs to the requested check on my PR at its pinned head. |
| P3 | Once services recover, the queue services my reservation once and moves on to check for more work. A redelivery cannot lose or duplicate that work. |
| P4 | Once dependencies recover and scheduled checks run, my reservation releases even if its worker died. If an operator must intervene, I can see the reservation, reason, evidence and who can resume it. |
| P5 | Every still-eligible, unfinished head in my train stays runnable in FIFO and can be selected again, or receives a disposition justified by evidence for that head. |
| P6 | Once the queue observes my hold removed, the old hold cannot exclude my otherwise eligible head from selection. Lane availability, capacity and FIFO still apply. |
| P7 | The queue publishes my pinned head only if the evidence it observed for me clears its review policy. Once my train is approved and remains otherwise eligible, fair processing publishes the tested tip. Only GitHub-side required reviews can make the review condition a fact about GitHub at publication. |
| P8 | If the queue declines my PR, I can read the head and actual reason on its marker comment. After racing writes settle, the next successful queue tick leaves one marker on that PR. If I push a new head after the build, the queue never closes it claiming that head landed. |

For P1 and P2, retain the prefix manifest and links to the exact qualifying runs, head revisions and resulting commits. P1 measures the queue's effective update of main. Whether a run remains the qualifying result until that instant is a separate provider premise. P3 and P4 assume fair service, recovery of dependencies and eventually definitive external outcomes. For a manual STOP the authorized operator must act. Exposing those receipts and the recovery contact is an implementation obligation.

P5 needs the recorded FIFO, pinned heads and per-head dispositions. P6 applies at the next otherwise eligible decision after observation. A six-hour deferral is fresh before age 21,600 seconds and expired at that age.

**P7 is observation-based.** With complete, linearizable REST reads (`FreshReads = TRUE`) and append-only decisive rows apart from irreversible dismissals, equal review collections establish what held at each member's middle details read. The exposure window begins immediately after that read and ends at the effective ref move. Stale pages or stale details can hide a blocker already present at the middle read. Keep the per-member evidence and effective publication receipt. [Review controls and counterexamples](STEP-2E.md)

**P8 counts visible records.** One marker can show several heads and several reasons for the same head. A temporary duplicate is observable after concurrent creation or a lost response. Notification delivery and read receipts are outside the guarantee. The marker distinguishes conflict, blocking review, unstable review evidence, missing accepted verdict and hold. [PR text and update timing](DESIGN.md#what-the-pr-author-sees)
