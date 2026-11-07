# Efficient execution defaults

Apply these defaults unless the user or task requires otherwise. Preserve
all required acceptance gates and keep uncertain work for review.

## Models and delegation

The same roles hold in Codex and Claude Code; only the runtime names differ.
Select the model explicitly wherever the harness exposes it.

| Role | Codex | Claude Code |
| --- | --- | --- |
| Coordinator | the session that received the task, Sol / medium | the session that received the task, Sonnet |
| Implementation worker | `spawn_agent` Sol / medium, fresh context | `Agent` general-purpose, `model: sonnet`, fresh context; `opus` for a judgment-heavy slice |
| Bounded lookup, log triage | `spawn_agent` Luna | `Agent` Explore with `model: haiku`; Explore inherits the session model unless told otherwise |
| Independent reviewer | `spawn_agent` Sol / high, fresh context | `Agent` general-purpose, `model: opus`, fresh context, or the `code-review` skill at high effort |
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
- The session that receives the task is the coordinator. Do not spawn a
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
- Delegate only an independently useful task. Give each worker a compact,
  fresh-context packet with its outcome, owned paths, acceptance checks,
  relevant evidence paths and stopping conditions. Give the independent
  reviewer the accepted contract, the final diff, the whole functions and
  tests the change touches (not three-line hunks), the evidence as command
  output rather than summary sentences, and both finished briefs. Have it write the exact-head verdict file described in
  [review-and-verdict.md](review-and-verdict.md), without priming it with the
  implementer's reasoning or conclusions. Ask it to check the riskiest claims
  of the change independently of the contract's own evidence; for a change to
  comments or docs only, to prove with temporary logging, removed afterwards,
  that each function a comment names runs on the path it describes (when the
  proof needs a heavy command, the reviewer names it and the coordinator runs
  it, as the next point says). Avoid
  full-history forks; the coordinator's own reading of its diff is not the
  independent review. Each fix round needs a new verdict on its new head.
  The reviewer writes no fixes: it does not change the
  code under review, commit or push. Fixing the findings is someone else's
  work, and the fix gets a fresh review.
- A worker, reviewer or lookup agent does not start a heavy command (test,
  typecheck, lint, build, a dev server or a browser fixture). The coordinator
  starts each one, one at a time, and the agents read its output from the
  log file; a reviewer's probe that needs one asks the coordinator to run it.
  Sandboxes share one node's memory, and queued duplicates from
  parallel agents hold up every command behind them (the persona's
  `[Sandbox resources]`).
- Verify a worker's "pre-existing failure" claim under SKILL.md step 5's
  red-baseline rule before accepting it; a dirty worktree (missing `node_modules`,
  stale cache) produces the same symptom as a real regression (BER-150). Ask
  the independent reviewer for a probe — the changed path on the pushed head,
  run against the inputs the change claims to handle or reject — and to
  quote the tail of its output. If the probe is a heavy command, the reviewer
  names it, the coordinator runs it, and the reviewer reads its log. At BER-150
  reading alone passed two defects that the first probe caught.

## Finish and verify

- Keep the requested whole outcome as the parent goal when delivery is split.
  Give each slice its own finish condition; finishing a child task or first-wave
  pilot does not finish the parent goal. After a slice merges, reconcile the
  parent acceptance inventory and continue with the next eligible work.
- Prefer finishing a reviewable change through its authorized delivery gates
  before opening more slices. When a new CI failure blocks acceptance, bound
  additional work in progress and address the shared blocker instead of accumulating
  branches that cannot land. Continue useful authorized work without routine
  permission requests.
- Keep required independent review and its verdict file (reviewer, model,
  effort, full accepted commit, verdict, scope and findings). Review changed behavior and affected
  dependency closure: trace production callers, routes, exports, registration,
  configuration and schema where applicable, and remove or adapt obsolete
  dependencies within scope. The coordinator checks findings and integration
  without repeating the whole investigation. Reuse evidence only while source,
  dependencies, configuration and environment assumptions remain applicable.
  Hashes prove unchanged bytes, not unchanged runtime behavior.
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
- After a representative completed change, compare elapsed time, retries,
  model choices and available usage against accepted output. Do not equate
  shorter replies with low cost, invent subscription savings, or claim equal
  model quality from a green test suite. Adjust routing from observed misses
  and rework; do not build an analytics project as a prerequisite to delivery.
- Label usage with its source and scope: distinguish a goal counter from the
  full session, include elapsed time, and separate cached from uncached tokens
  when available. State when remote or child-agent usage is unavailable rather
  than presenting a partial counter as total cost.
