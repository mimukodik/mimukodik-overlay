# Counterexamples

TLC found the five Step 1 failures and the sixth failure under a concurrent target write. The traces below count model actions, excluding the initial state. Safety traces use single-worker breadth-first search. For H-2 and H-a, shortest paths were checked on the exported state graphs. H-2 ends in a fair stutter. H-a repeats a six-action cycle that continues to run recovery workers.

## H-b · another PR's green answer · P2 · emergent

1. The tick lists four PRs. PR 2 is red. The fourth CI read saves PR 4's green result at `mq:5:runs`.
2. The tick is interrupted. The preceding land task releases its legitimate refusal of PR 1. The restarted tick reads the updated lane.
3. The replay reads PR 1's settings and digest at positions 3 and 4. It asks for PR 2 at position 5 and gets PR 4's answer.
4. The remaining reads and lane CAS reserve a train containing **2, 3, 4**. PR 1's deferral is respected.

`Base-Replay.cfg` first violates P2 in 15 actions. `Base-Admission.cfg` reaches the reservation in 19. The printed shortest P2 trace puts release immediately before the crash. The exported graph also contains the 19-action admission path in the Python order, with release between crash and resume. The BER-2306 Python regression checks precisely this change to PR 2's admission. [test_merge_queue_checkpoints.py at e0e8b5f4, lines 11–36](https://github.com/mimukodik/mimukodik-overlay/blob/e0e8b5f4/workflows/tests/test_merge_queue_checkpoints.py#L11)

`Base-GreenLand.cfg` passes P1 across the same admission workload. A new land task checks member heads and its integration tip. In the P1 mutation, the train contains PRs 3 and 4, its tip is red, all three train gates use PR 4's green head run, and PR 3 lands without a green integrated tree. This witnesses the independent landing check even without a replay collision.

## H-2 · the lane changed and its dispatch disappeared · P3 · emergent

1. A tick selects its train and commits the starting holder. It crashes before the outer CAS step saves the decision to start a land task.
2. The replay scans again. The holder is already starting. The CAS returns no start and the tick finishes.
3. A later refresh expires that reservation. The original land task was never sent, and no enabled action can send it now.

`Base-Dispatch.cfg` reaches fair stuttering in 20 actions. The reaper can reserve the same members again under a new identity. That ends P4's reservation while the original P3 dispatch is still missing.

For manual release the shortest path takes five actions before stuttering. The operator's task clears the stopped holder, crashes, restarts, finds the stopped holder gone and finishes with the saved refusal. Its follow-up tick is lost. This path raises a refusal in `release_stop`. The ordinary reservation path returns an empty start decision. On unchanged base, saving the CAS result before the crash rescues both dispatches. The same interruption across the BER-2306 namespace change loses both. `Base-Manual`, `Base-SavedDispatch`, `Base-SavedManual`, `Keys2306-Dispatch` and `Keys2306-Manual` exercise those distinctions. These outcomes match both dispatch stories in the brief.

## H-1 · unchanged suffix refused after a verified landing · P5 · emergent

1. In attempt 0, members 1–3 merge into the working ref. Member 4 conflicts. The build exits before it returns a train, leaving ref 0 behind.
2. Attempt 1 builds and tests members 1–3. PR 1 squashes, main advances, and the journal verifies the landing. The invocation is interrupted.
3. Under BER-2306 the old positional answers miss. Replay begins with attempt 0, sees PR 1 merged, and reads the advanced main. Its ref-create receipt already exists. A new merge for PR 2 encounters ref 0's old parents.
4. The persisted train is on ref 1. The branch comparison for retry fails. Completion keeps PR 1's verified landing and PR 4's earlier retry, then the release CAS **defers PRs 2 and 3 as refused**.

`Keys2306-Rollout.cfg` takes 61 actions. Neither the stale ref nor the refusal is an initial condition. P1–P4 permit this ending, which is why [RULES.md](RULES.md) adds P5. The result matches the review reproduction described in the brief. The committed Python test at the rejected head covers the neighboring case in which the persisted branch matches and the suffix receives retry. [test_merge_queue_checkpoints.py at e0e8b5f4, lines 81–126](https://github.com/mimukodik/mimukodik-overlay/blob/e0e8b5f4/workflows/tests/test_merge_queue_checkpoints.py#L81)

## H-a · historical error prevents foreign-train release · P4 and P3 · shallow

1. A three-member train reaches landing. A storage read fails once while recording PR 1's verification. The retry succeeds and persists the diagnostic. GitHub then applies PR 2's squash before its verification saves.
2. The land task is interrupted. A new tick takes the inactive foreign holder, reconciles PR 2, publishes the outcomes and deletes the remaining ref.
3. Release reads the historical diagnostic, raises before the CAS and ends the invocation. The next tick takes ownership, completes reconciliation and publishes status again. Release sees the same diagnostic on every pass.

The shortest fair lasso has 34 actions leading to cleaned resources and a repeating cycle of 6 actions. The worker readies release and hits the guard. The next tick takes over, completes and publishes statuses, returning to the same state. `Recovery2299.cfg` violates P4. On the same graph, `Recovery2299-Release.cfg` violates P3's owed release. The guard in BER-2299 engine.py 970–972 directly explains the permanent reservation once a past diagnostic has been saved. The order in which the diagnostic, applied effect, takeover and cleanup arise is explored. This matches the supplied Python reproduction's recovery outcome.

## H-5 · a lifted hold still blocks admission · P6 · emergent

1. PR 1 passes its initial check. The land task records its clear-input digest and builds a green train. The author adds a hold without changing the head.
2. Precheck sees the hold, writes the held-input digest and saves the `withdrawn` result. The task crashes before publishing that member outcome.
3. Replay reads the original passing snapshot and writes its clear-input digest over the held one. It then hits the saved precheck result. The precheck body never runs again. Release copies the clear digest into the deferral.
4. The author removes the hold. A fresh tick finds PR 1 green and computes the same clear digest. The deferral is still fresh, so the reservation CAS leaves the lane free.

`Base-Deferral.cfg` reaches that skipped admission in **42 actions** under breadth-first search (exit 12, 26,868 generated / 11,839 distinct states, 1.354 seconds). Both cached results belong to the correct operation, PR and head. P6 exposes the cost to the author. The model generates the two different observations, journal writes, crash, cache hit and digest comparison separately. It starts with an empty cache and no deferral.

`InitialCheck-Deferral.cfg` places the initial digest write inside its own checkpoint. Replaying the initial check now leaves the held-input digest intact, so removing the hold permits immediate admission. The control graph contains the same schedule with one additional initial-check save. Action 43 reserves PR 1. Its mutation removes only that checkpoint and reproduces the 42-action failure. The control uses the mechanism of [the earlier BER-2299 change](https://github.com/mimukodik/mimukodik-overlay/commit/eee1304a17b91d57dee1d1ba9c418dd602cf8670).

A local reproduction exercised the actual `83a44cf` Python handler with the repository's mock GitHub transport. It interrupted immediately after `mq:16:precheck`, confirmed the held digest in the holder and the original clear digest after release, and observed zero squash requests. With the hold removed, fresh ticks skipped the PR at ages 0 and 21,599 seconds. A tick started it at 21,600 seconds. Editing only its title also started it at age zero. This confirms the addendum's hold case. Base classifies it as `withdrawn`. Release uses the same deferral branch for both withdrawn and refused members.

## 6 · main changes after the final parent check · P1 · emergent (bounded)

PRs 1, 2 and 3 build and pass CI together on main 0. The queue checks the merge. Another writer adds commit 5 to main before the provider squashes PR 1. PR 1 actually lands on parent 5 with tree `[0,5,1]`. Its tested first prefix had parent 0 and tree `[0,1]`. The green run still belongs to the right train. Verification can detect the difference only after the write.

`Base-TargetAdvance.cfg` reaches this result in 23 actions with the ordinary queue guards. TLC explores the interleaving of the independent write, intent and squash. The commits and trees are symbolic, and the run exercises no live provider. The current queue's P1 depends on main staying stable between the last parent check and the actual squash. [Current queue's documented limit](../README.md#L266) · [Run and redesign controls](STEP-2C.md)

## A further base P4 result

`Base-Reaper.cfg` passes for an unclaimed starting reservation. Disabling expiry leaves that reservation held forever after H-2. The unrestricted author rule also covers a running owner that dies. `Base-DeadHolder.cfg` reaches fair stuttering in two actions. The owner ends and a tick marks the holder stopped. Future ticks can leave it stopped forever. The reaper tests specifically for starting. Base documents operator release for this state.

## Controls and run receipts

The passing rollout control reaches a free lane with PRs 1, 2 and 3 verified and no deferrals. The passing recovery control reaches a free lane with PRs 1 and 2 verified while the historical diagnostic is still present. Both end states were checked in the exported control graphs.

Every passing check has a separately run, one-setting mutation. The original nine pairs retain their first-step timings. The 31-config addendum sweep reproduced every earlier exit, rule and generated/distinct count on the extended module. The H-5 row uses that sweep. State counts are generated / distinct. Exit 12 is an invariant violation, 13 is a temporal violation. The full run history is in [cost.log](cost.log). [STATES.md](STATES.md) maps each action to code and [BOUNDS.md](BOUNDS.md) lists the assumptions.

| Passing config | Rule | Exit | States | Seconds | Mutation config | Exit | States | Seconds |
|---|---|---:|---:|---:|---|---:|---:|---:|
| Base-GreenLand | P1 | 0 | 12,708 / 7,799 | 0.826 | Base-GreenLand-Mutation | 12 | 5,513 / 3,563 | 0.561 |
| Base-Reaper | P4 | 0 | 6,018 / 3,644 | 1.354 | Base-Reaper-Mutation | 13 | 5,864 / 3,568 | 1.255 |
| Base-SavedDispatch | P3 | 0 | 588 / 434 | 0.665 | Base-SavedDispatch-Mutation | 13 | 330 / 241 | 0.498 |
| Base-SavedManual | P3 | 0 | 16 / 16 | 0.349 | Base-SavedManual-Mutation | 13 | 16 / 16 | 0.345 |
| CurrentErrors-Recovery | P4 | 0 | 1,560 / 706 | 0.509 | CurrentErrors-Recovery-Mutation | 13 | 1,759 / 773 | 0.560 |
| Intent-Dispatch | P3 | 0 | 24,627 / 11,355 | 4.143 | Intent-Dispatch-Mutation | 13 | 5,940 / 3,574 | 1.561 |
| Intent-Manual | P3 | 0 | 82 / 54 | 0.347 | Intent-Manual-Mutation | 13 | 34 / 30 | 0.341 |
| Resume-Rollout | P5 | 0 | 3,229 / 1,613 | 0.448 | Resume-Rollout-Mutation | 12 | 1,857 / 1,051 | 0.451 |
| Subject-Replay | P2 | 0 | 11,995 / 7,183 | 0.813 | Subject-Replay-Mutation | 12 | 718 / 524 | 0.340 |
| InitialCheck-Deferral | P6 | 0 | 27,625 / 12,260 | 0.980 | InitialCheck-Deferral-Mutation | 12 | 26,868 / 11,839 | 0.935 |
