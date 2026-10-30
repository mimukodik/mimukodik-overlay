# Efficient execution defaults

Apply these defaults unless the user or task requires otherwise. Required
acceptance gates stay in force.

## Contents

- [Harness check](#harness-check)
- [Roles and delegation](#roles-and-delegation)
- [Finish and verify](#finish-and-verify)
- [Waiting and handoff](#waiting-and-handoff)

## Harness check

Run this once and read only the model file it prints,
[models-codex.md](models-codex.md) or [models-claude.md](models-claude.md):

```sh
if [ -n "${CODEX_THREAD_ID:-}" ]; then echo models-codex.md; elif [ "${CLAUDECODE:-}" = 1 ]; then echo models-claude.md; else echo models-codex.md; fi
```

Both CLIs are in berek, and a Codex started from Claude Code inherits
`CLAUDECODE=1`, so the Codex marker comes first (known limit: a Claude Code
started from Codex may inherit `CODEX_THREAD_ID` and read models-codex.md).
The model file names models, calls, effort, limits and order per task type.

## Roles and delegation

- The session that receives the task is the coordinator. Do not spawn a
  second coordinator or an orchestrator that only relays progress. A small
  direct task needs no worker. Wait for workers with the harness's completion
  signal, never a sleep loop.
- Escalate only for a consequential authorization/security or architecture
  question, or debugging still unresolved after a bounded attempt. Before an
  escalation spawn, name that unresolved decision or failed attempt in the
  parent trace; if neither exists, stay on the default order. Ordinary
  reviews need no escalation. In unattended work, escalate a technical
  impasse and continue other eligible work; stop only when the next dependent
  action needs a concrete user decision.
- Route by unresolved decisions, not issue size, repository count or issue
  keywords. Schedule escalation before implementation only when the task must
  define or change an unresolved authorization boundary, durable
  ordering/retry/cancellation contract, or migration and rollback behavior
  under concurrent writes. A bug fix that implements settled acceptance stays
  on the default order even when it touches those topics. Prefer a bounded
  design review when the decision can be isolated; recommend a coordinator
  from the model file's escalation order at launch only when several coupled
  decisions run through the whole work.
- Default to one implementation worker followed by one independent reviewer.
  Keep required independent review. Add a second implementation worker only
  when work divides across clear contracts or files, independent review
  remains available, and the coordinator and machine can integrate both.
- Give each worker a fresh-context packet: outcome, owned paths, acceptance
  checks, evidence paths and stopping conditions. A rework round goes to the
  same worker while it is open. Give the independent reviewer, in a fresh
  context, the accepted contract, the final diff, the whole functions and
  tests the change touches (not three-line hunks), and the evidence as
  command output rather than summary sentences, without priming it with the
  implementer's reasoning or conclusions. Ask it to check the riskiest claims
  independently of the contract's own evidence; for a change to comments or
  docs only, to prove with temporary logging, removed afterwards, that each
  function a comment names runs on the path it describes. The coordinator
  checks findings and integration; the coordinator's own reading of its diff
  is not the independent review.
- Workers, reviewers and lookup agents do not start heavy commands (test,
  typecheck, lint, build, dev server, browser fixture). The coordinator runs
  each, one at a time, and agents read its log file; a reviewer needing one
  for a probe asks the coordinator. Sandboxes share one node's memory, and
  duplicates queued by parallel agents block every command behind them (the
  persona's `[Sandbox resources]`).
- Verify a worker's "pre-existing failure" claim on a clean install of the
  base branch before accepting it; a dirty worktree (missing `node_modules`,
  stale cache) mimics a real regression (BER-150). Ask
  the independent reviewer for a probe (the changed path on the pushed head,
  run against the inputs the change claims to handle or reject) and to quote
  the tail of its output. At BER-150 reading alone passed two defects that
  the first probe caught.

## Finish and verify

- When delivery is split, the requested whole outcome stays the parent goal;
  finishing a slice or pilot does not finish it. After a slice merges,
  reconcile the parent acceptance inventory and continue with the next
  eligible work. Finish a reviewable change through its delivery gates before
  opening more slices; when CI blocks acceptance, fix the shared blocker
  rather than piling up branches that cannot land.
- Review changed behavior and its dependency closure: production callers,
  routes, exports, registration, configuration and schema. Reuse evidence
  only while source, dependencies, configuration and environment assumptions
  still hold; hashes prove unchanged bytes, not unchanged runtime behavior.
- Before handing evidence to a reviewer, apply the scoped
  [receipt preflight](receipt-preflight.md). Use the repository's checked
  runtime entry point for proof commands and their lifecycle subprocesses.
  After a repair, recheck the invalidated evidence plus the required
  final-head checks.
- For a guard a test claims to cover, break the guard once in a scratch copy
  and see that test fail. Changed persistence, authority, shared or
  application behavior needs the closest practical real boundary, such as a
  real SQL operation, request or application flow. For UI work, inspect
  console/page errors and capture AND visually inspect screenshots.
- After a rollout that changes what the browser loads or from where
  (client code, origin, mount path or routing), load each affected app's
  main page in a real browser: HTTP-only proofs (harness smoke checks,
  container health) miss client-side breakage. Check that no framework
  request carries an unexpected path prefix or leaves the origin, the
  session check answers, and a signed-out visit lands on sign-in. With no
  browser, report an unperformed check, not a verified rollout (BER-150:
  Factory's main page stayed broken in production for 36 hours after an
  origin cutover while every HTTP-only check passed).
- Before completing an issue or phase, reconcile the original acceptance
  inventory, including accepted changes recorded in the owning issue, against
  current evidence, and put the unresolved count and pointers in the handoff.
  Work delivered across several slices needs an independent phase review;
  rerun only the checks for changed or unresolved behavior, and do not
  repeatedly run the whole suite without new evidence.
- Reconcile acceptance ownership at accepted boundaries; a reconciliation
  does not inherently need another PR. Keep provenance checks and independent
  acceptance. Narrower CI needs a tested path classifier, conservative
  fallback and an explicit full-check path.
- Before deferring or removing a whole group of work, resolve its dependency
  chain and distinguish existing callers from behavior the retained product
  must support. Include in-scope source adaptation needed for a coherent
  migration when it fits the requested outcome; this grants no authority
  to deploy.

## Waiting and handoff

- Record each active operation's ID, completion signal and inspection
  deadline. Unchanged status alone does not justify another inventory,
  investigation or restart. Keep one concise current checkpoint (next
  action, refs, evidence paths, blockers, active operations) while working,
  not only before compaction or handoff. Before compaction or handoff, add
  active worker IDs and the exact commands to inspect or resume them; a
  continuation prompt supplies task state and scope, not this policy again.
- After a representative completed change, compare elapsed time, retries,
  model choices and usage against accepted output, and adjust routing from
  observed misses and rework. Do not claim equal model quality from a green
  test suite.
- Label usage with its source and scope: tell a goal counter from the full
  session, include elapsed time, and separate cached from uncached tokens
  when available. Say when remote or child-agent usage is unavailable; never
  present a partial counter as total cost.
