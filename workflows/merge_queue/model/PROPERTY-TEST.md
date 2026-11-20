# Crash-injection guard for the Python queue

Run the real tick and land entry points against the existing in-memory store, workflow dispatcher and HTTP transport. Keep an independent record of what the provider accepted, what CI actually tested and which member inputs the fixture presented. A test succeeds when the durable effects and subsequent admissions satisfy the author rules across every enumerated cut.

## Fixture and write boundaries

Start with `setup(monkeypatch, count=3 or 4)` in [test_merge_queue_batch.py](../../tests/test_merge_queue_batch.py). It supplies a context, a transport with distinct heads and Git commit contents, and land parameters for an existing reservation. For admission, initialize the redesigned Idle record and invoke the ordinary tick with empty parameters. For recovery, build the preceding train through those entry points. Run the same examples with two distinct repository IDs and a shared fake KV/dispatcher. Each repository owns a separate lane and separate refs, including when its PR numbers, task inputs and head SHAs equal the other repository's.

| Observer | Hook and cut |
|---|---|
| Workflow checkpoint | Use `Context.step` and `ctx.crash = lambda name: cuts.after_save(actor, name)`. `step` has already JSON-round-tripped the value into `ctx.memo` when it raises `Crash(BaseException)`. Observe hits separately, with the requested operation, canonical subject and saved provenance |
| Lane CAS | Wrap `ctx.kv_put`. Await the original. If it returns true, copy the before/after records into the oracle and raise at the cut **before returning true to the caller**. A false CAS commits nothing. Exercise stale expected records by pausing one caller before compare and letting the other win |
| GitHub write | Wrap the mock transport handler around the original response. After the fake has applied each POST, PUT, PATCH or DELETE, record the provider-side receipt and offer a cut before returning the HTTP response. Include ref push, squash acceptance, eventual async completion, status and delete. The existing `t.hook` runs before mutation and cannot implement this boundary alone |
| Workflow dispatch | Wrap `ctx.start_workflow` around a shared receiver keyed by the real idempotency key. Record every attempt and the distinct accepted task IDs. Offer a cut after acceptance and before returning the receipt for both start and tick |
| External inputs | Give the fake separate requested-user/team lists and paginated, chronological review events. Emit a train CI run only for a published train-branch push, carrying repo, ref, SHA, event, covered gates and conclusion. Keep the Git-object contents independent of what the handler calls green. Reserve the same unchanged heads a second time under a new ref and withhold its run. Advance the fake clock through the persisted deadline |

The existing fixture generates CI while assembling some batch merges. Change that behavior in the redesigned fixture so opening a PR or merging a head into a local build cannot satisfy the push-CI oracle. Capture the triggering ref in the provider log. Extend the base fixture's single hard-coded KV key and dispatch assertion to understand the repo namespace and the new record constructors. Guard code belongs in tests.

## Schedule

1. Run each scenario without interruption to enumerate **occurrences** of writes, including identical names that occur more than once. Identify a cut by actor, kind, operation, subject and ordinal. Save the exact initial seed, review history, clock and event schedule.
2. Recreate the fixture for each cut. In the first order, crash A, run one independent tick B, then replay A. In the second, park A with its reply outstanding, run B, resume A and retry if its CAS lost. Also exercise A's immediate same-task replay before B. Give B a fresh task ID and empty memo. Recreate A's handler and stack with its original task ID and durable memo. Both see the same lane, GitHub and dispatch service. A rollout changes A's code digest on re-entry. Also retain an old parked writer while B adopts the record and assert that the old CAS cannot downgrade its format.
3. Instrument the recovery and competing tick as well. Discover previously unseen write occurrences on their paths, rerun their shortest schedule prefixes, and put each newly discovered cut on the worklist. Bound each example to two actors and one interruption, plus one more interruption after rollout for the selected recovery paths. Include cuts between a provider receipt and verification and during release itself. Retain the emitted event sequence and seed for deterministic replay.
4. Run assertions after each write and cache hit. Then drain accepted workflows and deliver independent thirty-minute ticks with virtual time, including the one-hour CI boundary and deferral ages 0, 21,599 and 21,600 seconds. A repeated quiescent state with unpaid work fails P3/P4. Compare canonical lane, receiver receipts, unresolved obligations and the *next relevant timer*, so an advancing clock cannot hide a stuck train. Cap the drain and fail with the outstanding key if the cap is exceeded. Give successful runs a receipt for every enumerated cut and each required recovery schedule.

A synchronous barrier in the mock HTTP handler can pause the actor or raise `Crash` after applying a write. Use a cooperative driver or two event loops with a deterministic barrier for the parked-caller order. Calling `asyncio.run` inside an already running event loop would miss that order.

## Executable oracles

The test-side helpers below operate on fixture events. Derive expected work from the **transition that committed**, including start on reservation and wake on release. Reading only the implementation's list of outstanding intents would make a lost intent invisible.

| Rule | Assertion |
|---|---|
| P1 | On each applied squash, `assert any(run.green and run.event == "push" and run.repo == repo and run.sha == build.tip and contains_prefix(run.tree, actual_parent, actual_tree, pinned_heads) for run in observed_runs)`. Compute contents and parent from the transport's commit graph. Assert no train PR was opened and the member head branches stayed at their pins |
| P2 | On every checkpoint hit, `assert saved.operation == asked.operation and saved.subject == asked.subject and saved.code_digest == reader_digest`. For CI compare the actual requested repository, head SHA and gate set. Instrument the call's intended subject independently of the generated key |
| P3 | After fair drain, `assert owed <= accepted_keys.union(release_receipts, verified_unsent_cancellations)`. Only an explicitly superseded, definitively unsent squash can be canceled. Demand exactly one logical workflow ID per start/wake key, the intended status contents, and removal of owned attempt refs |
| P4 | For each observed reservation, `assert reservation_id in released_generations` after the drain. Run with its land owner permanently inactive, and separately with CI permanently silent. No operator action is part of the driver |
| P5 | For each published refusal, `assert (train_id, pr, head) in observed_member_refusals`. After PR 1's verified landing on attempt 1, inspect the actual dispositions and persisted deferrals for unchanged PRs 2 and 3. The fixture records its own hold/review/CI inputs for each member |
| P6 | After placing and removing the hold without changing the head, run the next independent ready tick at age zero. `assert pr in members_of_its_reservation`. Repeat at 21,599 seconds, at expiry, and with only the title changed. Inspect the deferral's stored digest against the rejecting observation |
| Decision and phase evidence | On admission and new squash submission, independently fold the fixture's latest decisive review per reviewer and inspect outstanding requests. Assert no blocked head is selected or submitted, including an approval followed by a request for changes. Assert a later approval/dismissal and cleared requests can unblock it. Assert every provider push already has a reproducible matching plan and every squash refers to the persisted green attempt and its next prefix |

## Historical calibration

| Fixture | Revision where the guard should go red | Observation |
|---|---|---|
| H-b | Base `83a44cf` | A finishes PR 4's CI read, B releases PR 1 with a deferral, A resumes. PR 2 gets PR 4's green provenance |
| H-2 | Base `83a44cf` | Crash after the reservation or manual release CAS and before the outer step save. The drain finds the missing start or wake by its original generation. On `e0e8b5f4` also place the rollout **after** that step save |
| H-5 | Base `83a44cf` | Add hold after initial check, crash after the rejecting precheck save, replay and release, then remove hold. The next fresh tick skips the eligible head. Step 1 exercised this case in the actual base harness |
| H-1 | `e0e8b5f4` | Let PR 4 conflict, leave attempt 0's ref, verify PR 1 on attempt 1, change reader version and replay. Inspect suffix deferrals at release |
| H-a | `01d326b7` | Inject one transient storage error, let the retry succeed, then cut after another member's squash and before its receipt. A replacement reader reconciles the foreign train. Historical diagnostics alone strand it |
| Dead running holder | Base `83a44cf` | Mark the running owner permanently inactive and pump scheduled ticks. The stopped holder requires a person |

Base has different rollover and recovery paths from the two rejected heads. H-1 and H-a require those revisions' behavior. The table identifies expected sensitivity of the proposed guard. The current step ran the model and timed a base happy path. The redesigned handler and its guard are future implementation work.

## Size, runtime and limits

Estimate 250–350 new or changed test lines, roughly 80–110 for write observers, shared providers and barriers, 70–100 for the schedule/drain driver, and 100–140 for fixtures and independent assertions. Seven local in-process runs of the existing three-member happy path had a median of 74 ms including fixture setup. One run produced 37 checkpoint saves, 55 successful CASes, 13 GitHub writes and one wake, or 106 cut positions. At three orders per cut that is roughly 24 seconds of happy-path-equivalent work for one seed before draining or exploring new paths. Budget **3–8 minutes** for the bounded multi-scenario suite initially. Record actual cut counts and elapsed time in CI before setting its budget.

TLC explores all interleavings of its bounded actions, including indefinite stuttering and fair cycles. The Python guard explores named schedules, bounded cut depth and a finite drain. A passing drain cannot prove liveness over every schedule. Python can expose missing crash hooks, incorrect endpoint/ref/event selection, wrong key serialization, lost CAS replies, malformed legacy records and mismatched Git parents or tree bytes that the formal model represents by single values. Both use simulated services. Provider idempotency retention, real branch protection, actual push workflow registration and eventual visibility still need integration evidence.
