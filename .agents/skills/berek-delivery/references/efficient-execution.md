# Efficient execution defaults

Apply these defaults unless the user or task requires otherwise. Preserve
all required acceptance gates and keep uncertain work for review.

## Models and delegation

- Prefer Sol / medium for the coordinator, ordinary implementation and a
  separate independent reviewer. For explicitly mechanical work, use tools
  directly; use Luna for bounded lookup, extraction or drafting when a model
  helps. Keep consequential scope, acceptance and integration decisions with
  the lead. Judge delegation by expected rework and coordination as well as
  model price; a small direct task needs no worker.
- The session that receives the task is the coordinator. Do not spawn a
  second coordinator or an orchestrator that only relays progress; spawn
  workers for bounded work and wait for them with the harness's blocking
  wait (`wait_agent` in Codex), not a sleep loop.
- Select the model and effort explicitly when the harness exposes them; do
  not accidentally inherit an expensive parent. Verify that required models
  and tools are actually available before planning work around them; prompt
  text, documentation or an interface label is not runtime capability. Use
  supported runtime IDs (for example `gpt-5.6-sol`, `gpt-5.6-luna`,
  `gpt-6-astra` in Codex).
  Prompt text does not switch the active model or configure deployed routing.
  If the requested model is unavailable or the parent cannot switch, report
  that once and state the actual model or uncertainty; never claim a switch.
- Reserve Astra for consequential authorization/security or architecture
  questions, or debugging that remains unresolved after a bounded attempt.
  State the concrete reason and give it only the necessary context. Ordinary
  reviews do not automatically need Astra. Do not repeat failed approaches
  indefinitely on a cheaper model. During unattended work, escalate a
  technical impasse to Astra and continue other eligible work. Stop only when
  the next dependent action requires a concrete decision from the user.
- Default to one implementation worker followed by one independent reviewer.
  Add a second implementation worker only when work divides across clear
  contracts or files, independent review remains available, and the
  coordinator and machine can integrate both results. Simple tasks need no
  subagents.
- Delegate only an independently useful task. Give each worker a compact,
  fresh-context packet with its outcome, owned paths, acceptance checks,
  relevant evidence paths and stopping conditions. Give the independent
  reviewer the accepted contract, final diff and evidence, without priming it
  with the implementer's reasoning or conclusions. Avoid full-history forks.

## Finish and verify

- Keep the requested whole outcome as the parent goal when delivery is split.
  Give each slice its own finish condition; finishing a child task or first-wave
  pilot does not finish the parent goal. After a slice merges, reconcile the
  parent acceptance inventory and continue with the next eligible work.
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
- Before handing evidence to a reviewer, apply the scoped
  [receipt preflight](receipt-preflight.md). Use the repository's checked
  runtime entry point for proof commands and their lifecycle subprocesses.
  Exercise fragile proof mechanics early; final integrated acceptance still
  belongs to the final candidate. After a repair, identify which evidence was
  invalidated and recheck that scope plus required final-head checks.
- Keep required final checks, explicit negative controls and reproducible
  findings. Scale proof to the change: focused tests can suffice for pure or
  local logic; changed persistence, authority, shared or application behavior
  needs the closest practical real boundary, such as a real SQL operation,
  request or application flow. For applicable UI work, inspect console/page
  errors and capture AND visually inspect screenshots. Report evidence limits
  and untested paths honestly. Add fixtures or diagnostics for a specific
  unresolved behavior or finding; prefer simple comparisons with explicit
  exceptions over general frameworks or exhaustive unrelated sweeps.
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

- Batch independent reads, filter structured output, and keep full logs in
  files. Read failure excerpts and relevant source rather than whole logs.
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
