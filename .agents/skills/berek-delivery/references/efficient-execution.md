# Efficient execution defaults

Apply these defaults unless the user or task requires otherwise. Preserve
all required acceptance gates and keep uncertain work for review.

## Models and delegation

- Prefer Sol / medium for the coordinator, ordinary implementation and a
  separate independent reviewer. For explicitly mechanical work, use tools
  directly; use Luna / low only when interpretation warrants a model.
- Select the model and effort explicitly when the harness exposes them; do
  not accidentally inherit an expensive parent. Use supported runtime IDs
  (for example `gpt-5.6-sol`, `gpt-5.6-luna`, `gpt-6-astra` in Codex).
  Prompt text does not switch the active model or configure deployed routing.
  If the requested model is unavailable or the parent cannot switch, report
  that once and state the actual model or uncertainty; never claim a switch.
- Reserve Astra for consequential authorization/security or architecture
  questions, or debugging that remains unresolved after a bounded attempt.
  State the concrete reason and give it only the necessary context. Ordinary
  reviews do not automatically need Astra. Do not repeat failed approaches
  indefinitely on a cheaper model.
- Delegate only an independently useful task. Normally keep at most two
  workers active, excluding the coordinator; add more only when independent
  work and integration capacity justify it. Simple tasks need no subagents.
  Give each worker an outcome, owned paths, acceptance checks, relevant
  evidence paths and stopping conditions. Avoid full-history forks.

## Finish and verify

- Prefer finishing a reviewable change through its authorized delivery gates
  before opening more slices. When CI blocks acceptance, bound additional
  work in progress and address the shared blocker instead of accumulating
  branches that cannot land. Continue useful authorized work without routine
  permission requests.
- Keep required independent review. Review changed behavior and affected
  callers; the coordinator checks findings and integration without repeating
  the whole investigation. Reuse evidence only while source, dependencies,
  configuration and environment assumptions remain applicable. Hashes prove
  unchanged bytes, not unchanged runtime behavior.
- Keep required final checks, explicit negative controls and reproducible
  findings. For applicable browser verification, inspect console/page errors
  and capture AND visually inspect screenshots. Report untested paths honestly.
  Add fixtures or diagnostics for a specific unresolved behavior or finding;
  prefer simple comparisons with explicit exceptions over general frameworks.
- Before completing an issue or phase, reconcile the original acceptance
  inventory against current evidence. Put the unresolved count and pointers
  in the compact handoff; evidence for one slice does not close the remainder.
- For work delivered across multiple slices, require an independent phase
  review before calling the phase complete. Reuse applicable receipts and run
  only checks needed for changed or unresolved behavior; do not repeatedly run
  the whole suite without new evidence.

## Tools, waiting and handoff

- Batch independent reads, filter structured output, and keep full logs in
  files. Read failure excerpts and relevant source rather than whole logs.
- Use CI completion signals or a bounded tool wait when available. Avoid
  repeated model turns for unchanged status; do not restart CI without new
  evidence. If only waiting remains, preserve a checkpoint and use supported
  continuation facilities or clearly hand back pending work.
- Keep one concise current checkpoint with next action, refs, evidence paths,
  blockers and active operations. Link detailed receipts instead of copying
  them into every handoff or tracker update. A continuation prompt supplies
  task state and scope, not another copy of this policy.
- After a representative completed change, compare elapsed time, retries,
  model choices and available usage against accepted output. Do not equate
  shorter replies with low cost, invent subscription savings, or claim equal
  model quality from a green test suite. Adjust routing from observed misses
  and rework; do not build an analytics project as a prerequisite to delivery.
