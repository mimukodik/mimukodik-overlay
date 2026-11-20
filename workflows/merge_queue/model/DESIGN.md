# Repository merge lane

**Decision needed.** Publishing a prebuilt train tip by fast-forward preserves the tested member commits and the history already on main. The REST ref update accepts an advance from *any ancestor* of that tip. If the lane must also prove that main still equals the specific SHA it read, the operation needs an expected-old-SHA condition at the provider. GitHub documents a new SHA and a force flag for this endpoint. [GitHub ref update](https://docs.github.com/en/rest/git/refs#update-a-reference)

TLC found a nine-action trace for each commit form. The queue submits its update on base 0. Before the provider applies it, another writer fast-forwards main. In the squash trace, main moves to member commit 11. In the merge trace, it moves to PR head 1, reachable through a second parent. The provider then fast-forwards main to the green tip 13 in both cases. A divergent advance to commit 4 is rejected. The design stop is the requirement that **every independent advance rejects the original publication**. P1 passes in both bounded searches. [Configs and run receipts](STEP-2C.md)

## The lane and the train

One durable lane per installation and repository owns the configured target. Every reader uses the same tagged record and compares its observed revision on write. The lane carries its format, writer digest, reservation generation, ordered queue and head-specific deferrals. A reservation owns its attempts and their outstanding effects until release. A CAS on this record cannot impose a condition on a different service's ref update.

| Phase | Durable data and transition |
|---|---|
| Idle and Reserved | Admission pins the target, ordered PRs, head SHAs and eligibility evidence. The reservation CAS creates the start intent. An empty scan leaves the lane available. |
| Building | Persist the expected main SHA M, ordered member pins, tree and commit IDs, commit metadata, generation, attempt and owned train ref. Use the Git data API to assemble the objects. A replacement worker can publish precisely the same tip. |
| Testing | Observe that the owned ref points to the planned tip. Store the required push-CI receipt for this attempt and keep its absolute CI deadline across restarts. |
| Landing | The lane CAS records the green build and the intent to publish its whole tip. After recording the intent, collect the per-member review snapshots and check pinned heads and other mutable gates before submission. A refusal prevents submission. The P7 timing bound across these reads is still open. |
| Settling | After the provider outcome is definitive and the exact tested tip is reachable from main, one lane CAS records the landed plan and all member close or acknowledgement intents. Each intent identifies the repository, PR and its landed commit SHA. |
| Stopped and Releasing | Preserve uncertain effects for reconciliation. Freeze head-specific outcomes, clean every owned attempt ref, release the generation and create its follow-up tick in the release CAS. |

For each member in FIFO order, create its integrated prefix tree. For `LandingForm = "squash"`, create a commit with the previous commit as its only parent. For `"merge"`, use that same first parent and the member's pinned PR head as the second parent. The first member's first parent is M. Commit identities pin their parent lists, tree and metadata.

**The queue publishes only the whole tested tip.** One green tip run supplies evidence for that integrated train. Publishing an intermediate commit on its own would require a qualifying green run for that commit. If a member becomes ineligible before submission, abandon that publication and test a new train for the remaining members.

## Push CI and publication

Use the Actions `push` event with `on.push.branches` matching `merge-train/**`. Each reservation and attempt gets an immutable branch, for example `merge-train/1/2`. Push the planned tip to that branch without opening a train PR. The model represents the attempt ref as a tuple. Production should validate repository identity, push event, full ref, head SHA, reservation/attempt encoded in the ref, and terminal success of each required workflow. Record the workflow run IDs and run attempts that supplied those conclusions. The model abstracts the required workflow set as one terminal verdict. [Existing train prefix](../logic.py) · [GitHub workflow branch filters](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onpushbranchestagsbranches-ignoretags-ignore)

Submit the tested tip using `PATCH git/refs/heads/main` with `force: false`. At application the provider follows both parent edges from the proposed tip. A reachable current main permits a fast-forward. Divergence rejects the request. Following a lost response, keep the intent until the old request is settled. Observe inclusion of the tested tip on main. If the update was rejected and the tip is absent, read the new main, allocate a fresh attempt, rebuild, push and requalify the new tip. Exhausting the retry budget leaves a retry disposition. A negative read while a request could still apply cannot settle that request. The model assumes a terminal outcome eventually becomes observable. A real implementation needs evidence for that boundary.

The landing acknowledgement stores the whole plan together with every member intent. Settle each intent against its own PR, pinned head and landed SHA. Reconcile an already closed or merged PR against the landed record. A PR that has acquired a new head needs a head-specific disposition before changing its state. A squash may require explicitly closing the PR. Acknowledge a matching receipt with the latest lane revision. The local lane update and the earlier remote ref move are separate operations.

## App rights

At Berek `origin/main` revision `23ae5f76a22426d340bdb44ed3017a4e9b118af9`, the merge-queue App is documented as installed on `mimukodik/agent-native` only. Its listed permissions are Contents write, Pull requests write, Actions write, Workflows write, Commit statuses write, Checks read and Metadata read. The token's proxy policy permits PATCH on `api.github.com/repos/mimukodik/agent-native/git/*`. The proposed ref update uses the existing Contents write permission and the existing route grant. Repository rules and branch protection can still reject the operation. The check inspected the pinned policy read-only. Live installation and branch-policy behavior were outside the check. [Berek policy](https://github.com/mimukodik/berek/blob/23ae5f76a22426d340bdb44ed3017a4e9b118af9/centaur/perms.json#L275-L286) · [GitHub permission requirements](https://docs.github.com/en/rest/git/refs#update-a-reference)

## Remaining design obligations

Read keys include the code digest, lane identity, observation ID, operation and canonical subject. Persisted effect keys survive compatible code changes. A new reader must decode a recognized record and CAS-adopt its revision. Release must retain each member's justified disposition, carry eligible unfinished heads in FIFO, and record the wake intent. Duplicate sends, stale acknowledgements and losing reconcilers require checks across distinct reservations.

The accepted REST snapshot protocol collects every page of reviews, reads PR details including requested users and teams, then collects every review page again. Compare id, state, commit_id, user and submitted_at across both complete collections. On mismatch retry within the bound, then refuse the tick. Subject to the append/dismiss assumption, the candidate snapshot time for each PR is its middle details read. A train can have several such times. The integrated P7 check through provider publication remains open. A decline must create a notice for that PR, head and typed reason in the disposition CAS. Its delivery and deduplication remain open under P8. [Snapshot model](ReviewSnapshot.tla) · [Author rules](RULES.md)

The Step 2c model starts with an admitted reservation. The earlier admission, crash recovery, release, rollout and cache checks still run against the preserved Step 2b module. They establish the scope recorded for that version. [Step 2b design](https://github.com/mimukodik/mimukodik-overlay/blob/6c5dab10f793dfdccde81da6a7b38ae9cc3c41a3/workflows/merge_queue/model/DESIGN.md) · [State and transition maps](DESIGN-STATES.md)
