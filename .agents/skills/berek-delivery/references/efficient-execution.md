# Efficient execution defaults

Apply these defaults unless the user or task requires otherwise. Preserve
all required acceptance gates and keep uncertain work for review.

## Models and delegation

The same roles hold in Codex and Claude Code; only the runtime names differ.
Select the model explicitly wherever the harness exposes it.

| Role | Codex | Claude Code |
| --- | --- | --- |
| Coordinator | the session that received the task, Sol / medium | the session that received the task, Sonnet / medium (project-specific model overrides may apply) |
| Implementation worker | `spawn_agent` Sol / medium, fresh context | `Agent` general-purpose, `model: sonnet`, fresh context; `opus` for a judgment-heavy slice |
| Bounded lookup, log triage | `spawn_agent` Luna | `Agent` Explore with `model: haiku`; Explore inherits the session model unless told otherwise |
| Independent reviewer | `spawn_agent` Sol / medium, fresh context | `Agent` general-purpose, `model: opus`, fresh context, or the `code-review` skill at high effort |
| Escalation | Astra, one bounded task | Fable, one fresh `Agent` call with compact context |
| Rework round | `followup_task` to the same worker | `SendMessage` to the same agent |
| Waiting | `wait_agent` | completion notifications; `Monitor` for external state |

- Runtime IDs: `gpt-6.1-sol`, `gpt-5.6-luna`, `gpt-6-astra` in Codex;
  `sonnet`, `opus`, `haiku`, `fable` in Claude Code. In Claude Code the
  `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` setting is the floor for a worker
  spawned without a model; pass `haiku` or `opus` explicitly. Verify that
  the required models and tools are actually available before planning work
  around them; prompt text, documentation or an interface label is not
  runtime capability. Prompt text does not switch the active model or
  configure deployed routing: in berek the coordinator harness and model
  come from the sandbox values and the bot flags (`--sonnet`, `--opus`,
  `--haiku`, `--fable` select Claude Code for a turn; the default is Codex).
  If the requested model is unavailable or the parent cannot switch, report
  that once and state the actual model or uncertainty; never claim a switch.
- The session that receives the whole outcome is the coordinator. A separately
  opened session assigned a bounded implementation lane remains a worker;
  it does not need another coordinator merely because it is a top-level session.
  It can implement directly and obtain the required independent review.
  Do not spawn a
  second coordinator or an orchestrator that only relays progress; spawn
  workers for bounded work and wait for them with the harness's blocking
  wait or completion notification, never a sleep loop. Judge delegation by
  expected rework and coordination as well as model price; a small direct
  task needs no worker, and explicitly mechanical work uses tools directly.
- Reserve the escalation model for consequential authorization/security or
  architecture questions, or debugging that remains unresolved after a
  bounded attempt. State the concrete reason and give it only the necessary
  context. Before an escalation spawn, name the unresolved decision or failed
  bounded attempt in the parent trace; if neither exists, use the default
  tier. Ordinary reviews do not automatically need escalation. Do not repeat
  failed approaches indefinitely on a cheaper model. During unattended work,
  escalate a technical impasse and continue other eligible work. Stop only
  when the next dependent action requires a concrete decision from the user.
- Route by unresolved decisions, not issue size or repository count. Keep the
  default coordinator when the contract is settled, even for substantial
  implementation. Schedule escalation before implementation only when the task
  must define or change an unresolved authorization boundary, durable
  ordering/retry/cancellation contract, or migration and rollback behavior
  under concurrent writes; do not wait for failed implementation attempts to
  review those decisions. A bug fix that implements settled acceptance stays
  on the default tier even when it touches those topics. Do not escalate from
  issue keywords alone.
- Prefer a bounded design review when the consequential decision can be
  isolated. Recommend an escalation-tier coordinator at task launch only when
  several consequential, coupled decisions must be resolved throughout the
  work. Once contracts are stable, delegate implementation and verification to
  the default tier. This recommendation does not switch the active model.
- Default to one implementation worker followed by one independent reviewer.
  Add a second implementation worker only when work divides across clear
  contracts or files, independent review remains available, and the
  coordinator and machine can integrate both results. Simple tasks need no
  subagents.
- Coordinate capacity across the whole delivery, including other harnesses
  and sessions on the same machine. A lane is an ownership boundary, not an
  allowance for another unrestricted builder/reviewer pool. Finish review,
  repair and integration before opening more dependent units. Change a
  concurrency limit from observed queues and accepted output, not a desire
  to exhaust a subscription window. Per-session limits are not global limits.
- Use medium effort for settled coordination, status reconciliation, briefing
  and mechanical integration. Use high for a named unresolved cross-system
  decision; return to the default after it is resolved. Reserve xhigh/max for
  a bounded problem with evidence that the extra effort helps. General-purpose
  children can inherit effort: choose it explicitly or use a defined worker.
  Configuring a future default does not change an already-running session.
  After a requested switch, verify the next actual turn's model/effort through
  runtime metadata when available; a picker/footer alone is insufficient.
  If an active turn retains the old effort, save its live operation handles,
  finish at a safe boundary and resume the same session with explicit settings.
  Do not interrupt or restart running checks just to change effort.
- Delegate only an independently useful task. Give each worker a compact,
  fresh-context packet with its outcome, owned paths, acceptance checks,
  relevant evidence paths and stopping conditions. Give the independent
  reviewer the accepted contract, final diff and evidence, without priming it
  with the implementer's reasoning or conclusions. Avoid full-history forks;
  the coordinator's own reading of its diff is not the independent review.
- Verify a worker's "pre-existing failure" claim on a clean install of the
  base branch before accepting it; a dirty worktree (missing `node_modules`,
  stale cache) produces the same symptom as a real regression (BER-150). Ask
  the independent reviewer to probe — check out the pushed head and run the
  changed path against the inputs the change claims to handle or reject —
  and to quote the tail of its output; at BER-150 reading alone passed two
  defects that the first probe caught.

## Shared ownership and contracts

These rules cap how much runs in parallel. They do not add steps to each
unit: a unit with one owner needs no lease, acknowledgement or freeze ritual.

- Before parallel implementation, record each unit's owner, branch and owned
  paths as one line in the existing checkpoint or worklog. Do not create
  another tracker. Every shared file and pending decision has one owner.
- A consumer that finds a dependency defect sends the finding to that owner;
  it does not patch the shared module concurrently. Agree the shared
  interface before dependants build on it; recheck affected consumers when
  it changes. Do not restart reviews merely because a base SHA changed.
- To hand a unit over, the old worker stops and names its branch head; the
  new owner continues from it. A hold names its decision owner. Another lane
  must not independently build a replacement.
- The commit SHA identifies a candidate. Do not freeze diffs by hash or file
  mode, issue leases, or write receipt files beyond the unit's report and PR.
- When several workers share a worktree, check tracked, staged and untracked
  paths against each unit's declared scope before committing. The portable
  helper works in Codex and Claude Code:
  `python3 <berek-delivery>/scripts/execution-guard.py --worktree <root> --allow 'owned/path/**' --allow 'other/file'`.
  It catches file-level spillover; review still checks function-level ownership
  and changes inherited from a stacked base. Use the correct unit base or
  inspect inherited differences separately; do not widen ownership to hide one.

## Finish and verify

- Keep the requested whole outcome as the parent goal when delivery is split.
  Give each slice its own finish condition; finishing a child task or first-wave
  pilot does not finish the parent goal. After a slice merges, reconcile the
  parent acceptance inventory and continue with the next eligible work.
  At each lane completion or changed blocker, the coordinator assigns the next
  eligible bounded task or records the exact prerequisite, its owner and the
  event that resumes work. Reassess independent work before leaving a lane idle;
  do not manufacture work, duplicate checks or poll an unchanged blocker.
- A worker that owns a unit branch commits, pushes it and opens the PR itself
  when it has git access. The coordinator reads the diff, routes review and
  merges; it does not perform every lane's git. A reviewed, checked patch is
  committed, not held back.
- Prefer finishing a reviewable change through its authorized delivery gates
  before opening more slices. When CI blocks acceptance, bound additional
  work in progress and address the shared blocker instead of accumulating
  branches that cannot land. Continue useful authorized work without routine
  permission requests.
- Keep required independent review. Review changed behavior and affected
  dependency closure: trace production callers, routes, exports, registration,
  configuration and schema where applicable, and remove or adapt obsolete
  dependencies within scope. The coordinator checks findings and integration
  without repeating the whole investigation. Reuse evidence only while source,
  dependencies, configuration and environment assumptions remain applicable.
  Hashes prove unchanged bytes, not unchanged runtime behavior.
- Keep one accountable final independent review per unit, with finding/delta
  addenda when needed. A design review does not replace it. Extra reviews
  need a distinct unresolved risk or an explicit task requirement; ordinary
  documentation and mechanical checks do not automatically need escalation.
  Preserve project-specific security reviews and pre-merge guards.
- Size review to risk. Docs, config and test-only changes: green CI and one
  quick review. Fix-round re-checks run at medium effort, with one final at
  the unit's review effort. A project may move specialist review after the
  merge for code that is switched off; then a finding is an immediate
  follow-up PR, and switching the code on becomes the hard gate.
- Before handing evidence to a reviewer, apply the scoped
  [receipt preflight](receipt-preflight.md). Use the repository's checked
  runtime entry point for proof commands and their lifecycle subprocesses.
  Exercise fragile proof mechanics early; final integrated acceptance still
  belongs to the final candidate. After a repair, identify which evidence was
  invalidated and recheck that scope plus required final-head checks.
- Keep required final checks, explicit negative controls and reproducible
  findings. For a guard a test claims to cover, break the guard once in a
  scratch copy and see that test fail; a test that stays green there proves
  nothing. Scale proof to the change: focused tests can suffice for pure or
  local logic; changed persistence, authority, shared or application behavior
  needs the closest practical real boundary, such as a real SQL operation,
  request or application flow. For applicable UI work, inspect console/page
  errors and capture AND visually inspect screenshots. Report evidence limits
  and untested paths honestly. Add fixtures or diagnostics for a specific
  unresolved behavior or finding; prefer simple comparisons with explicit
  exceptions over general frameworks or exhaustive unrelated sweeps.
- After a rollout that changes what the browser loads or where it loads it
  from — client code, origin, mount path or routing — load each affected
  app's main page in a real browser when browser access is available:
  HTTP-only proofs (harness smoke checks, container health) are blind to
  client-side breakage. Check that no framework request carries an
  unexpected path prefix or leaves the origin, the session check answers,
  and a signed-out visit lands on sign-in. With no browser here, name it as
  an unperformed check; do not report the rollout verified (BER-150:
  Factory's main page stayed broken in production for a day and a half
  after an origin cutover while every HTTP-only check stayed green).
- Before completing an issue or phase, reconcile the original acceptance
  inventory against current evidence. Closure requires evidence for that
  original outcome, including accepted changes recorded in the owning issue,
  rather than a finished pilot. Put the unresolved count and pointers in the
  compact handoff; evidence for one slice does not close the remainder.
- For work delivered across multiple slices, require an independent phase
  review before calling the phase complete. Reuse applicable receipts and run
  only checks needed for changed or unresolved behavior; do not repeatedly run
  the whole suite without new evidence.
- Reconcile acceptance ownership at accepted boundaries. Generate mechanical
  accounting with existing tools; batch its publication when recoverability
  and traceability permit. A reconciliation does not inherently need another
  PR. Keep provenance checks and independent acceptance; narrower CI needs a
  tested path classifier, conservative fallback and an explicit full-check path.
- Before deferring or removing a whole group of work, resolve its dependency
  chain and distinguish existing callers from behavior the intended retained
  product must support. Include source adaptation needed for a coherent
  migration when it fits the requested outcome; this does not expand authority
  to deploy. Escalate only a concrete, unavoidable product or scope choice.

## Tools, waiting and handoff

- Filter structured output and keep full logs in files. Read failure excerpts
  and relevant source rather than whole logs.
- Search within the checkout or the named installed dependency; never scan
  the whole disk or home directory to locate a dependency. Do not loop whole
  suites to hunt flakes: isolate the failing file, make a bounded reproduction,
  then run the required final suite once. Share a heavy-job queue across all
  sessions/harnesses on a constrained machine; do not give each lane a lock.
- Record each active operation's ID, completion signal and inspection deadline.
  Use completion notifications or supported blocking waits. Poll only where
  signals are unavailable, with an interval appropriate to the operation and
  harness limits. Inspect on completion, failure or deadline; unchanged status
  alone does not justify another inventory, investigation or restart. If only
  waiting remains, preserve a checkpoint and use supported continuation
  facilities or clearly hand back pending work. Progress updates can use known
  state without querying every operation again.
- Keep one concise current checkpoint with next action, refs, evidence paths,
  blockers and active operations. Before compaction or handoff, record active
  worker IDs and the exact commands needed to inspect or resume them. Link
  detailed receipts instead of copying them into every handoff or tracker
  update. A continuation prompt supplies task state and scope, not another
  copy of this policy.
- Write briefs in plain sentences: outcome, owned paths, the check that proves
  done, stop conditions. Keep standing authority (allowed, forbidden,
  environment rules) in one file the brief links; do not restate it, or list
  everything not authorised, in each brief.
- Compact at a completed-unit boundary after saving that checkpoint rather
  than carrying hundreds of thousands of tokens of obsolete logs into every
  turn. Resume the same worker for relevant fix rounds; start fresh for an
  unrelated unit. Long-running Claude Code children can lose five-minute
  caches during tests/waits: read [local Claude controls](claude-code-local.md)
  when configuring that runtime. This is not permission to edit configuration
  during an ordinary delivery task.
- After a representative completed change, compare elapsed time, retries,
  model choices and available usage against accepted output. Do not equate
  shorter replies with low cost, invent subscription savings, or claim equal
  model quality from a green test suite. Adjust routing from observed misses
  and rework; do not build an analytics project as a prerequisite to delivery.
- Label usage with its source and scope: distinguish a goal counter from the
  full session, include elapsed time, and separate cached from uncached tokens
  when available. State when remote or child-agent usage is unavailable rather
  than presenting a partial counter as total cost.
