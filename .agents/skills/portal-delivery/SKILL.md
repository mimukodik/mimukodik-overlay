---
name: portal-delivery
description: >-
  Deliver dhamma.org work (VIS, Portal V2, Legacy, DO-Resources, mobile)
  through its exploratory and upstreaming stages, with the current repository plans
  as the source of truth, GitHub issues as outcomes, a coordinator that
  delegates to builder and independent reviewer subagents, and human review
  of maintained-line PRs. Use for the dhamma.org repositories; mimukodik
  repositories use berek-delivery.
---

# Portal delivery

## Where the work is defined

- **UA V1 plans:** portal-v2's `docs/v2-user-accounts/` on its current
  maintained line (`portal/` locally). Read `00-start-here.md`, then the
  assigned `ua-v1/` workstream. Decisions live in
  `01-standards-and-decision-register.md`, the journal in `worklog.md`, and
  ledgers in `reference/`. `portal-vis`, Plan 20 and the archived Berek
  material are historical; do not brief new work from them. Verify the
  checkout/ref before reading: Greg's human checkout may intentionally lag.
- **Outcomes** are GitHub issues in `dhammaorg/portal-v2-issues`, on project
  31 (VIS rollout) and project 26 (V2 product). Technical review happens on
  each repository's PRs.
- **Retired 2026-09-27:** the Linear Portal project and Pixi delegation. Do
  not create Linear mirrors or expect execution blocks.
- **Verify the brief first,** against the spec and against the running system
  (portal-v2 `CLAUDE.md`, guideline 0). The spec wins over the brief; report
  a contradiction instead of building around it.

## Stages and branches

**UA V1's current environments:** dev proves exploratory builds; test and
staging follow maintained lines with disarmed data. Berek is retired. Read
`ua-v1/06-routing-and-envs.md` for deployment and data boundaries. Production
activation and the later hosting move are different releases.

| Repository | Maintained line | Exploratory build |
| --- | --- | --- |
| identity-server (VIS) | `master` | `vis-dev`; confirm the pinned revision |
| portal-v2 | `main` | `main` plus unit branches |
| DO-Portal-Legacy | UA V1 on `main`; `production` receives reviewed dark chunks after V1 QA | `main` plus unit branches |

DO-Resources and mobile follow their own current workstream and maintained
line. Do not infer their topology from the historical Berek branches.

**Working mode on exploratory branches.** Every change is a
feature branch and a PR into the exploratory branch. The coordinator merges it
itself once the independent review has nothing open and the checks are green.
Deployment follows the environment's current GitOps source. Chart and pin
changes live in `do-portal-platform`; verify its current guide and authority.
Never force-push. To bring a maintained line in, merge it into the exploratory
branch; do not rebase it.

**Keep the exploratory branch legible.** It receives only
three kinds of change:

1. merges of the maintained line;
2. merges of unit branches;
3. clearly labelled deploy-only work that never goes upstream.

Each unit is born as its own branch off the maintained line, in upstream
shape. Merge it into the exploratory branch to prove it on dev with
everything else; once proven, that same branch is the upstream PR, so nothing
is ever extracted later. When an upstream PR gets review follow-ups, merge its
branch again straight away, so its squash into the maintained line later
lands as a no-op. `git log --first-parent <maintained>..<exploratory>` then
lists exactly the units and deploy-only changes. If the branch knots anyway,
rebuild it on the maintained line and land the result with `git merge -s ours`
of the old tip: a fast-forward, with no force-push.

**Scratch probes** that merge or reset start with `set -euo pipefail`, create
their directory first, and check that they are inside the scratch worktree
before the first git command that changes state. Never put a destructive git
step after a `;`: a failed setup step does not stop it.

**Upstream** work goes to the maintained line through capability-shaped PRs:
identity-server `master`, portal-v2 `main`, UA V1 Legacy `main`, DO-Resources
`main`, and the mobile team's integration branch.

- One PR per independently deployable unit, stacked with gh-stack.
- VIS conventions: `reference/vis-maintainer-conventions.md`.
- A unit that goes upstream next anyway may be built upstream-first on the
  maintained line, then merged into the exploratory branch.
- These PRs are opened as drafts. The maintainers and Greg review and merge
  them; a coordinator merges into a maintained line only with explicit
  task/session authorization. Production-facing work still has its own gate.

**Rules for both stages.**

- Never upstream what exists only for an exploratory deployment: charts, images, Jobs,
  personas, the client reconciler, config seams.
- Never infer the stage from an issue's status or from what is on `main`.
  State the stage, base and finish in the first update.
- An umbrella exploratory PR is a reading window, never the merge vehicle.

## Execution: coordinator and subagents

Read berek-delivery's
[efficient execution defaults](../berek-delivery/references/efficient-execution.md)
once when starting. For dhamma.org work the model column below overrides
that table's.

| Role | Claude Code (Claude 5 family) |
| --- | --- |
| Coordinator | The session that received the task: Opus 5.5, effort `medium`; high for a named unresolved cross-system decision |
| Builder | The `builder` agent (Opus 5.5, effort `medium`). A judgement-heavy unit may use high explicitly; do not silently inherit xhigh |
| Lookup, log triage | `Explore` with `model: haiku` |
| Independent reviewer | The `reviewer` agent (Opus 5.5, effort `high`, no edit tools), fresh context |
| Escalation | `model: fable`, one bounded decision with compact context |

The agents are defined in `~/dev/dhamma.org/.claude/agents/`.
Codex uses the shared policy's Sol/medium coordinator and builders, with the
required independent reviewer and Astra for scoped escalation. Explicit UA V1
security-review requirements still apply in both harnesses. A config default
does not switch an existing session's active model or effort.

Adjust effort from observed misses and rework. Routine tracking, documentation
and merge bookkeeping stay at medium; xhigh/max need a bounded reason.

**Coordinator**

- Keep your own context small: delegate reading-heavy work and building.
- Read every builder's full diff yourself; the summary is not the diff.
- Commit a subagent builder's unit yourself: the `builder` agent has no git.
  A separately opened lane session commits, pushes and opens its own PR.
- Own capacity across all lanes, including Codex. One implementation worker
  and one reviewer per lane is a ceiling to start from, not a target to fill.
  Do not open another dependent build while its contract is changing in review.
- Use one integration coordinator across separately opened lane sessions.
  A lane assigned implementation can build directly; it need not add another
  relay layer. At unit completion or a changed blocker, assign its next eligible
  unit or name the prerequisite, owner and resumption signal. Keep evidence
  in the PR and the unit's report, not in repeated checkpoint prose.

**Builder briefs**

- A brief states the outcome, the worktree and branch, the owned paths, the
  design, the exact test cells, the acceptance checks and the stop conditions.
- Exploratory SHAs are inspiration only.
- Builders never run git writes. Coordinate migration version stamps across
  parallel builders before they start.
- Use `SendMessage` to the same builder for fix rounds. A messaged agent owns
  its worktree until it replies.
- Follow the shared policy's ownership/check-scope gate before committing.
  A consumer reports a defect in another unit's helper instead of fixing it
  concurrently. PR replacement and decision holds also need one named owner.

**Independent review**

- Give the reviewer the contract, the final diff and the evidence, never the
  builder's reasoning.
- It probes: it runs the changed path against the inputs the change claims to
  handle or reject, and quotes the output tail.
- Your own reading is not the independent review.
- A phase delivered across several units gets its own phase review.
- Keep a required final security review distinct from a design review. Follow
  up findings and changed scope with the same reviewer; do not repeat whole
  reviews for unchanged code. Preserve any explicitly required merge guard.
- UA V1 speed rules (Greg, 2026-10-22). Code that is switched off merges after
  one fresh independent review, green CI and the Format job. The Astra (Codex)
  or Fable (Claude) security review then runs on the merge commit; a finding
  is an immediate follow-up PR. Review before merge stays for anything live on
  dev/test/staging: a changed default, a served route, or a migration that
  rewrites data. Lanes may build the next unit on an unmerged branch.
- Switching a flag on is the hard gate: the user journeys pass in a real
  browser on dev first, with the evidence linked.

**Machine limits** (Greg's laptop)

- One heavy job at a time across Claude and Codex, using the run's same
  absolute `heavy.lock` path; never create a per-lane or per-harness substitute.
  Heavy means suites, build/install jobs and repeated reproduction runs. Cheap
  reads, type checks and focused tests can proceed when they do not contend.
- Never run RuboCop beside a suite. Reproduce a flake in its focused file;
  whole-suite loops and whole-disk/home dependency searches are refused by
  the optional local execution hook. After changing this rule, inspect and
  stop only the run's known noncompliant jobs; changing prose does not stop them.
- State the cost in one line before a suite run.
- If Docker or OrbStack stops mid-run, stop everything and ask. Do not
  restart it.

**Unattended runs**

- Keep going. Put status notes in the same message as the next tool call.
- Never end a turn by announcing the next step instead of taking it.
- Stop only when nothing can move without Greg, or when the next action is
  protected: a force-push, a merge into a maintained line, a production-facing
  step, or a destructive database step beyond the brief.

## Git, commits and PRs

- **Pushes.** Push feature and PR branches freely. The git shim blocks pushes
  to `main`/`master`/`deploy`/`upstream`, tags and force-pushes; a block is
  final. Never route around it.
- **Commits.** Descriptive titles without conventional prefixes, a why-first
  body, and no AI attribution (Greg's global `CLAUDE.md`). The body repeats
  the why, because it survives a squash.
- **Messages generally.** Why, what is easy to miss, what is risky. Keep them
  proportional and skimmable, and never restate the diff.
- **PR bodies** add staging checks and the blast radius.
- **`pr-open`** requires a Linear identifier, so for dhamma.org use
  `gh pr create` with the same body shape.
- **References.** Exploratory PRs use non-closing references to outcome
  issues. Upstream PRs use `Closes` only when the merge satisfies the issue.
- **Maintainers' repositories.** Request no reviewers unless asked. Comments
  on the maintainers' issues and PRs are drafted for Greg unless he said to
  post.

## Tracking and completion

- Reconcile the affected workstream, ledger and worklog in portal-v2 at an
  accepted unit or merge-wave boundary. With parallel sessions, assign one
  writer per plan file; other lanes submit concise pending notes. Do not
  rewrite the whole plan after every poll.
- Evidence on outcome issues goes in top-level comments.
- Project 31's `Exploratory` field takes one of: `Not started`,
  `In progress`, `In review`, `Merged`, `Verified on Berek` (historical),
  `Not applicable`. Blank means not assessed.
- Record PR URLs, merged SHAs, deployed revisions, live checks and limitations
  separately. Tests, CI, a preview and a merge are different evidence.
- Close an outcome only after maintained-code delivery and its stated
  acceptance, with human closure unless it was delegated. Production rollout
  is separate.
