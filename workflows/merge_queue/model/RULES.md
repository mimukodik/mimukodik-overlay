# Rules a PR author can check

| Rule | What the author can check |
|---|---|
| P1 | My landed commit has the planned parents and exactly my prefix tree from the train whose specific tip passed CI. |
| P2 | The evidence used to admit or land my change belongs to the requested check on my PR at its exact head revision. |
| P3 | Once services recover, my reservation gets its own land job, its completion releases that reservation, and the release gets its own follow-up queue check. Duplicate deliveries have one logical effect. |
| P4 | Once dependencies recover and scheduled checks run, my particular reservation releases. An intentional manual stop must show the reason, preserve its evidence and identify who can release it. The redesign promises automatic release of a dead holder. |
| P5 | Every still-eligible, unfinished head in my train stays runnable in FIFO and can be selected again, or receives a disposition justified by current evidence for that head. |
| P6 | Once the queue observes my hold removed, the old hold cannot exclude my otherwise eligible head from selection. Lane availability, capacity and FIFO still apply. |
| P7 | A PR with a blocking GitHub review does not land, subject to the explicitly stated observation window. |
| P8 | When the queue declines my PR, I receive one notice for that head and reason. The notice tells me whether my PR conflicts with main, a review blocks it, my head lacks an accepted verdict, or my PR is on hold. |

P1 applies when the provider updates the target. A later diagnosis of an untested commit is observable independently of whether the queue reports success. The new CI workloads allow a rerun to replace a green verdict between the outer and inner checks. Verdicts for a different tip do not qualify.

The operational requirement behind P2 is to retain the operation and subject of every saved answer, including the head for CI. P3 and P4 assume a functioning periodic reader and eventually definitive external outcomes. Manual recovery additionally requires an authorized operator to act. P6's six-hour deferral is fresh before age 21,600 seconds and expired at that age.

The requested redesign bound for P7 is a blocking change between each member’s last coherent snapshot and application of the ref update. The REST double collection has a candidate snapshot instant at the **middle details read**. Equality of the review lists can establish consistency at that instant under the stated review-history assumption. Request changes are a separate input. The exact final-read bound remains open.

The [Step 2b results](STEP-2B.md) identify the priority-1 design stop. The pre-existing P2–P6 predicates and their Step 1/2 bounds still apply to their historical configs. The stronger author-facing contracts above describe the acceptance target. The standalone snapshot check covers read consistency only.

Step 2c checks P1 for whole-tip fast-forward publication. P8 specifies a logical notice per (PR, head, reason). The P7 landing window and P8 notice mutations remain unverified at the design stop. [Step 2c results](STEP-2C.md)
