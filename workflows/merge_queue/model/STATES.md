# From queue code to model actions

The Step 1 mapping below describes `9da1cfe`. Step 2b adds a provider commit/tree observation, an independent target update and a changing CI verdict to the P1 workloads. [Updated model and receipts](STEP-2B.md)

Step 2c calls the original checkpoint lookup and provenance audit in `HeadReplaySpec`. The suffix replay interposes a completion on the original `LandEntry`, then drains the FIFO saved by the actual modeled release. Dispatch, schema overlap, author notice and review timing use separate bounded projections. [Continued checks and limits](STEP-2C.md#what-the-continued-checks-establish)

Paths below are relative to `workflows/merge_queue/`. Each row names the source revision. For example, `git show e0e8b5f4:workflows/merge_queue/effects.py | nl -ba` displays the exact lines for the retry classifier.

| Revision | Checkpoint lookup | Land replay |
|---|---|---|
| Base `83a44cf` | Task, sequence number, label | Start the attempt loop again, consuming saved positional answers |
| BER-2306 `e0e8b5f4` | Task, operation, inputs | Legacy keys miss. Reconcile a stale merge against the persisted branch, base and partial landing |
| BER-2299 `01d326b7` | Version-prefixed positional keys, separate prefix for recovery | Reconcile and release a foreign holder before admission |

## State and cut points

`tick` and `land` hold volatile invocation state. Their program counters separate committing a change, saving its return value, and sending its follow-up. `cache` survives a crash and remains scoped to the task. `lane` is the durable record. `gh` holds independently visible refs, merged PRs, statuses and green CI runs. `env` bounds interruptions and temporary failures. `history` observes dispatch, landing and answer provenance. A land task can claim only after its start was sent.

| Actions | Source | Projection |
|---|---|---|
| `Key`, `Lookup`, `Answer`, `Remember` | Base engine.py 63–111. BER-2306 engine.py 59–64, 81–109, 180–193. BER-2299 engine.py 68–99, 350–359 | A hit returns the stored value. Its original subject is a witness for P2. The positional implementation never consults that witness. A rollout changes lookup and preserves the old entries. |
| `ListPulls`, `ReadLane`, `ReadRuns`, `DeferredRead`, `ClockRead` | Base engine.py 157–215, logic.py 199–208, 276–297, 335–342, github.py 79–87 | The scan considers PRs 1 through 4. In the deferral workload the saved list excludes held and merged PRs. The lane read is outside the checkpoint. A matching deferral adds a settings read once and a digest read for that PR. The tick saves the digest it actually reads and compares it with the released record in the lane CAS. The positions through the first scan's fourth CI read are literal. |
| `RefusedInputs`, `FinishOld` | Base engine.py 447–457, 873–883, logic.py 406–421, 445–456 | The second task starts immediately before a normal release, with a recorded refusal and input snapshot for PR 1. Release derives the deferral from those records and can interleave anywhere. |
| `ChangeLane`, `ReturnCas` | Base engine.py 142–155, 216–232, 291–316, logic.py 357–373, 467–509 | One action represents a successful expected-value CAS or its equal-record return. A separate action saves or consumes the decision. Reservation needs a changed holder. Manual release needs the specified stopped, inactive holder. |
| `Send`, `SaveStart`, `Wake`, `Claim` | Base engine.py 260–272, 315–331, 362–395, 816–825, 876–883, logic.py 459–464 | Sending the idempotent start precedes its step save. Manual release calls the follow-up tick directly. Claim starts the land task and resets the prior terminal/errors. Each dispatch identity occurs at most once in the observed reservation. |
| `Expire`, `OwnerEnds`, `MarkStopped` | Base logic.py 494–509, engine.py 218–229, 286–289, 913–918, README.md 371–383 | A later refresh retires an unclaimed starting holder older than 600 seconds. Eligible heads can receive a replacement in the same CAS. A tick observing an inactive running task marks its holder stopped. |
| `CrashTick`, `CrashLand`, `ResumeTick`, `ResumeLand`, `LandEntry` | Base engine.py 63–71, 893–949. BER-2306 engine.py 978–1024. BER-2299 engine.py 1012–1046 | A process interruption discards the local program counter and sequence number. Replay enters through the handler. Existing GitHub writes, checkpoints, the holder and its journal survive. |
| `OtherTick` | Base engine.py 157–178, 216–232, logic.py 467–494 | A concurrent tick can refresh the FIFO while the land task runs. In the all-green workload its visible change is removal of merged heads. The owner's member list stays pinned. |
| `CheckMember`, `RecordInputs`, `ReadMain` | Base engine.py 447–487, 503–505. BER-2306 engine.py 510–536, 552–556, 1003–1021, logic.py 300–322 | Fixed member reads become one cached snapshot, followed by the input journal update. An already merged member drops out of the build. The main read is a separate checkpoint. |
| `CreateRef`, `ConfirmRef`, `MergeHead`, `ConfirmMerge`, `MemberConflict`, `PublishTrain` | Base engine.py 503–571, 946–960. BER-2306 engine.py 552–603, 621–627, 1018–1033, effects.py 166–188, 412–431, 478–479, 522–529 | GitHub refs and journal receipts have separate writes. A ref receipt is keyed by branch. A merge receipt also pins the head and parent. The fourth PR in the build workload conflicts with an earlier member. This rejects an incomplete build before assignment to the local train variable. The next attempt uses the remaining PRs. |
| `ExistingMerge` | BER-2306 effects.py 33–35, 173–188, 297–309, engine.py 1036–1042, logic.py 541–555, domain.py 76–79 | Compare the existing ref's parent chain with the requested merge. A mismatch raises the typed exception. The retry classification then compares the branch and base and inspects partial, verified effects. The default Stop disposition is refused. |
| `TrainGate`, `MergeCheck`, `PriorSquash` | Base engine.py 489–501, 589–637, 672–704, 756–792, github.py 79–87 | Observe the train tip, precheck the chosen train, then re-read the tip in an uncached merge attempt. A prior verified squash or saved step answer is reusable. Compare main with the expected prefix parent. |
| `PlanSquash`, `Squash`, `Verify`, `SaveSquash`, `ReconcileSquash` | Base engine.py 705–726, 827–843, effects.py 249–274, 376–405, 443–480. BER-2306 effects.py 259–284, 400–431, 467–499 | The intent, GitHub write, verification and outer step save are separate. Completion reconciles applied intents from GitHub before terminal publication. The model identifies a clean integration by its base and ordered members. |
| `StorageFailure`, `RetryFinish`, `Complete` | BER-2299 effects.py 80–120, engine.py 914–942. BER-2306 effects.py 89–120 | A transient terminal-storage error can be followed by a successful journal CAS that also saves its diagnostic. Existing per-member outcomes survive terminal completion. |
| `ForeignTick`, `Takeover`, `RecoveryTick` | BER-2299 engine.py 174–176, 329–363, 1015–1022 | A new tick may take an inactive foreign owner, or the same owner can resume into recovery. Takeover changes ownership and keeps the original version. A failed recovery ends that invocation, so a later tick can try again. |
| `PostStatus`, `StatusError`, `CleanRef`, `ReadyRelease`, `Release` | Base engine.py 848–883, logic.py 406–456. BER-2299 engine.py 937–983, logic.py 500–518, 598–602 | Publish statuses and remove refs before release. Ordinary release persists member deferrals. Version release checks errors first, then removes held heads for fresh admission and requests a tick. A new status failure and an old stored diagnostic have separate state. |

## H-5 on base 83a44cf

| Actions | Source | Projection |
|---|---|---|
| `EditHold`, `EditTitle`, `ListPulls`, `SkipUnlisted` | logic.py 110–118, 167–177, 199–204, 276–295. engine.py 157–175 | The author can add and remove the hold at any point. Labels and title participate in the digest. A fresh list omits a held PR. The model uses equality of the varying fields for one fixed head. |
| `CheckMember`, `RecordInputs` | engine.py 447–487 | The four step-backed reads supply the snapshot. On every handler entry the initial check writes its digest and timestamp to the holder, including when every read hits its cache. |
| `PrecheckMember`, `ReturnPrecheck`, `FinishChangedMember` | engine.py 82–100, 467–475, 756–775, 954–958. logic.py 298–322. effects.py 79–105 | The fresh precheck writes the held snapshot before raising MemberChanged. Its enclosing step saves the member and disposition. A hit re-raises that outcome and skips the body. For the one-member train the catch publishes the complete per-member outcome. An interruption before this publication re-enters the attempt loop under engine.py 919–939. |
| `Release`, `ScheduledTick`, `DeferredRead`, `ClockRead`, `ReachExpiry`, `Selected`, `ChangeLane` | engine.py 194–219, 873–883. logic.py 266, 335–342, 357–373, 414–421, 494–509 | Release copies the holder's last input digest into the deferral for the withdrawn head. A fresh tick reads its own digest and time, applies the head/digest/age test, then reserves the selected heads. P6 observes that reservation decision. |

## Counterfactuals

Each control changes one mechanism in the same module and workload. The matching `-Mutation.cfg` reverses that single setting. This implements the engineering principle `every-guardrail-names-its-failure`.

| Setting | Change |
|---|---|
| `Keys = "subject"` | Look up results by operation and subject, including the PR/head pair for CI, from the first tick. |
| `DurableDispatch` | Write the dispatch identity in the committing CAS. An independent fair delivery action can send that identity after caller failure. |
| `ResumeTrain` | On re-entry with an existing squash intent, use the persisted build and reconcile its members from the verified prefix. |
| `CurrentErrors` | Block version release on a failure in the current recovery pass. A stored diagnostic survives for reporting. |
| `BoundTrainCI` | All three train gates get CI for the integration tip. The mutation removes that common subject binding and queries a different, genuinely green head. |
| `Reap` | A periodic refresh can expire the original starting reservation. |
| `CheckpointInitial` | Put the initial decision and its journal write inside a separately saved check. The write and checkpoint remain interruptible. A completed check suppresses the repeat write on replay, preserving the later precheck snapshot. The control follows the mechanism in BER-2299 commit `eee1304`, engine.py 490–509. |
