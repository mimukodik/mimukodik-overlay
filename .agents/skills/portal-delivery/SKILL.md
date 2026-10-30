---
name: portal-delivery
description: >-
  Deliver dhamma.org work (VIS, Portal V2, Legacy, DO-Resources, mobile)
  through its exploratory and upstreaming stages, with the portal-vis plans
  as the source of truth, GitHub issues as outcomes, a coordinator that
  delegates to builder and independent reviewer subagents, and human review
  of maintained-line PRs. Use for the dhamma.org repositories; mimukodik
  repositories use berek-delivery.
---

# Portal delivery

## Where the work is defined

- **The plans:** `portal-vis/docs/v2-user-accounts/`. Read Plan 20 first:
  direction, work board, sequence. Each plan owns its detail; Plan 01 owns
  decisions; the upstream ledgers are in `reference/`; the journal is
  `in-progress/worklog-post-c.md`.
- **Outcomes** are GitHub issues in `dhammaorg/portal-v2-issues`, on project
  31 (VIS rollout) and project 26 (V2 product). Technical review happens on
  each repository's PRs.
- **Retired 2026-09-27:** the Linear Portal project and Pixi delegation. Do
  not create Linear mirrors or expect execution blocks.
- **Verify the brief first,** against the spec and against the running system
  (portal-vis `CLAUDE.md`, guideline 0). The spec wins over the brief; report
  a contradiction instead of building around it.

## Stages and branches

**Exploratory** work is proven together on Berek, the synthetic-only sandbox.

| Repository | Exploratory branch |
| --- | --- |
| dhammaorg/identity-server (VIS) | `vis-integration-explore` (from the 2026-09-27 rebuild; `berek-hosting` before it) |
| dhammaorg/portal-v2 | `vis` |
| dhammaorg/DO-Portal-Legacy | `berek-hosting` |
| dhammaorg/DO-Resources | `vis-integration-explore` |
| dhammaorg/DO-Dhamma-UX-Flutter | `vis-integration-explore` |

**Working mode on exploratory branches (Greg, 2026-09-27).** Every change is a
feature branch and a PR into the exploratory branch. The coordinator merges it
itself once the independent review has nothing open and the checks are green.
Berek then deploys it: images auto-advance, and chart or pin changes are PRs
into berek's `main` for the dhamma apps, which the coordinator also merges.
Never force-push. To bring a maintained line in, merge it into the exploratory
branch; do not rebase it.

**Keep the exploratory branch legible (Greg, 2026-10-03).** It receives only
three kinds of change:

1. merges of the maintained line;
2. merges of unit branches;
3. commits labelled `Berek:` (deploy-only work that never goes upstream).

Each unit is born as its own branch off the maintained line, in upstream
shape. Merge it into the exploratory branch to prove it on Berek with
everything else; once proven, that same branch is the upstream PR, so nothing
is ever extracted later. When an upstream PR gets review follow-ups, merge its
branch again straight away, so its squash into the maintained line later
lands as a no-op. `git log --first-parent <maintained>..<exploratory>` then
lists exactly the units and the Berek block. If the branch knots anyway,
rebuild it on the maintained line and land the result with `git merge -s ours`
of the old tip: a fast-forward, with no force-push.

**Scratch probes** that merge or reset start with `set -euo pipefail`, create
their directory first, and check that they are inside the scratch worktree
before the first git command that changes state. Never put a destructive git
step after a `;`: a failed setup step does not stop it.

**Upstream** work goes to the maintained line through capability-shaped PRs:
identity-server `master`, portal-v2 `main`, Legacy `production`, DO-Resources
`main`, and the mobile team's integration branch.

- One PR per independently deployable unit, stacked with gh-stack.
- VIS conventions: `reference/vis-maintainer-conventions.md`.
- A unit that goes upstream next anyway may be built upstream-first on the
  maintained line, then merged into the exploratory branch.
- These PRs are opened as drafts. The maintainers and Greg review and merge
  them; never merge into a maintained line.

**Rules for both stages.**

- Never upstream what exists only to deploy onto Berek: charts, images, Jobs,
  personas, the client reconciler, config seams.
- Never infer the stage from an issue's status or from what is on `main`.
  State the stage, base and finish in the first update.
- An umbrella exploratory PR is a reading window, never the merge vehicle.

## Execution: coordinator and subagents

Read berek-delivery's
[efficient execution defaults](../berek-delivery/references/efficient-execution.md)
once when starting. For dhamma.org work the model column below overrides
the Claude model file's table and orders.

| Role | Claude Code (Claude 5 family) |
| --- | --- |
| Coordinator | The session that received the task: Opus 5.5 at the session's effort |
| Builder | The `builder` agent (Opus 5.5, effort `medium`). For a judgement-heavy unit, `general-purpose` with `model: opus`, which runs at the session's effort |
| Lookup, log triage | `Explore` with `model: haiku` |
| Independent reviewer | The `reviewer` agent (Opus 5.5, effort `high`, no edit tools), fresh context |
| Escalation | `model: fable`, one bounded decision with compact context |

The agents are defined in `~/dev/dhamma.org/.claude/agents/`.

**Why this routing.** Anthropic's Opus 5.5 guidance (2026-09-22):

- at `medium` it matches Opus 5 at `high` on coding, with fewer tokens;
- reserve `xhigh` and `max` for measured gains;
- it is stronger at long runs with parallel subagents, and at code review.

Effort is the cost lever: adjust it from observed rework, not by switching
models.

**Coordinator**

- Keep your own context small: delegate reading-heavy work and building.
- Read every builder's full diff yourself; the summary is not the diff.
- Commit it yourself.

**Builder briefs**

- A brief states the outcome, the worktree and branch, the owned paths, the
  design, the exact test cells, the acceptance checks and the stop conditions.
- Exploratory SHAs are inspiration only.
- Builders never run git writes. Coordinate migration version stamps across
  parallel builders before they start.
- Use `SendMessage` to the same builder for fix rounds. A messaged agent owns
  its worktree until it replies.

**Independent review**

- Give the reviewer the contract, the final diff and the evidence, never the
  builder's reasoning.
- It probes: it runs the changed path against the inputs the change claims to
  handle or reject, and quotes the output tail.
- Your own reading is not the independent review.
- A phase delivered across several units gets its own phase review.

**Machine limits** (Greg's laptop)

- One Docker rig and one test suite at a time. Never run RuboCop beside a
  suite.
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

- At the end of every working session, update Plan 20's board, the affected
  ledger and the worklog, together, in one portal-vis commit.
- Evidence on outcome issues goes in top-level comments.
- Project 31's `Exploratory` field takes one of: `Not started`,
  `In progress`, `In review`, `Merged`, `Verified on Berek`,
  `Not applicable`. Blank means not assessed.
- Record PR URLs, merged SHAs, deployed revisions, live checks and limitations
  separately. Tests, CI, a preview and a merge are different evidence.
- Close an outcome only after maintained-code delivery and its stated
  acceptance, with human closure unless it was delegated. Production rollout
  is separate.
