---
name: portal-delivery
description: >-
  Execute Portal Linear assignments and Dhamma GitHub work with explicit
  exploratory or upstreaming stages, human PR review, and aligned outcome
  tracking. Use for the Portal project and its Dhamma repositories; other
  mimukodik work uses berek-delivery.
---

# Portal delivery

GitHub owns team outcomes, decisions and acceptance. A Linear mirror tracks
that same outcome internally; it is not an independently closable copy.
Linear Upstreaming batches are separate assignments for extracting focused
PRs into maintained branches. Keep mirrors in their functional milestones.
One batch can deliver several outcomes; one outcome can require several PRs.

Read the shared [efficient execution defaults](../berek-delivery/references/efficient-execution.md)
once when starting or resuming work; retain this skill's acceptance and
permission boundaries.

## Resolve the assignment

Read the Linear issue and current delegation instructions, then its canonical
GitHub issue and relevant discussion. Follow linked plans available to this
principal. Dhamma repositories are not in the public repository cache: use
the session's authorized repository access, never broaden cache credentials.

Assignment to Pixi is sufficient when the issue contains this execution block:

```text
Execution stage: exploratory
Repositories: dhammaorg/portal-v2
PR target: vis
Requested finish: tested PR ready for human review
GitHub outcome: https://github.com/dhammaorg/portal-v2-issues/issues/145
Upstream destination: <linked batch or explicitly awaiting batch planning>
Outcome closure: keep GitHub outcome and Linear mirror open
```

A specific instruction in the current delegation overrides an older block
for that assignment. Resolve stage, repository, target and requested finish
before editing. Inspect linked context first; ask only about material
remaining ambiguity. Never infer stage from status, milestone, a missing file
on main, or successful exploratory work. State the resolved stage, base and
finish in the first progress update. The authenticated requester is the
actual delegator; do not substitute the issue owner or hard-code Greg.

A normal feature-mirror assignment executes its exploratory brief. Later,
the human delegates its linked Upstreaming batch, whose brief names the
maintained target and required units. Do not automatically start upstreaming,
reset the feature's stage, or reassign ownership after exploratory completion.
The human remains accountable; Pixi is the delegate. An assignment requests
work, not permission to merge, deploy or close the overall outcome.

## Branch and PR contract

Known exploratory deployment branches (verify refs against the current brief):

| Repository | Exploratory target |
| --- | --- |
| dhammaorg/portal-v2 | vis |
| dhammaorg/identity-server | berek-hosting |
| dhammaorg/DO-Portal-Legacy | berek-hosting |
| dhammaorg/DO-Resources | vis-integration-explore |

Use the issue's explicit target for other repositories. Maintained targets
and stacked-PR bases must be named in upstream batch briefs; do not guess.

Use `berek-delivery` for implementation preflight, checks, commits and PR
publication, with this Portal-specific repository/stage contract taking
precedence. Create an issue-named working branch from the intended base;
check what `git-branch` actually checked out before editing. Preserve others'
changes; never reset an existing dirty branch to fix its base.

Use the shared helper with an explicit stage and base:

```sh
.agents/skills/berek-delivery/scripts/pr-open \
  --repo dhammaorg/portal-v2 --issue PORTAL-95 \
  --stage exploratory --base vis \
  --github-issue https://github.com/dhammaorg/portal-v2-issues/issues/145 \
  --title 'feat: expose home centre' \
  --why-file /tmp/why.md --verification-file /tmp/verify.md \
  --requester '<actual delegator>, delegating PORTAL-95 from Linear' \
  --expected-actor '<verified GitHub login>' --agent Pixi
```

Exploratory PRs use `Part of PORTAL-N` and a non-closing GitHub reference.
Never put closing references to outcomes in their titles, bodies or commits.
Upstream PRs default to non-closing references too; use closure only when
explicitly authorized and the merge satisfies all remaining acceptance.
Stacked PRs may need several PRs per repository; follow the batch's units.
The umbrella exploratory PR is a reading window, not the merge vehicle.

Prefer PR creation as the actual human delegator, following `berek-delivery`'s
attribution rule. Verify the account with `--expected-actor`; never hard-code
Greg for a team. If requester mapping or credentials are unavailable, Pixi
may open the PR using its authorized credential with `--expected-actor
pixi-mimukodik --fallback-reason '<specific reason>'`. Report this fallback
in the PR and originating thread. Never borrow another person's credential
or substitute the issue assignee. If neither account has authorized access,
retain the prepared work. Credit Pixi with `--agent Pixi` and commit metadata.
Do not automatically request the delegator as reviewer in either mode.
For an authorized replacement, verify the new PR's head/base, actor and links
before closing the old PR; preserve discussion links and old CI evidence.
Replacement CI and preview acceptance must be checked for the replacement.

On a PX-641-enabled sandbox, the runtime supplies the actual delegator's
verified GitHub identity as author and Pixi as committer; the commit hook adds
Pixi co-author credit and the execution ID. Leave those defaults and trailers
to the runtime. Never substitute the issue owner or override author variables.
Verify the stored commit and GitHub account mapping before reporting readiness.
Unknown requesters and automation fall back to Pixi; report an unexpected
fallback so the operator can add the verified identity mapping.

On older sandboxes or desktop runs without runtime attribution, use the
verified actual delegator and commit-scoped variables as authorized by the
request; never change shared git configuration or guess an email. PX-774 owns
requester credentials and audit behavior. Do not fabricate model or execution
trailers. Correct published
commits only when the user authorizes it; preserve the old heads, verify
unchanged trees for metadata-only corrections, and push with explicit leases.
Human PR authors cannot approve their own PR; this tradeoff is accepted.
Pixi PR fallback does not change known human commit authorship.

## Progress and completion

GitHub project 31 has an `Exploratory` field. Linear mirrors use one child of
the `Exploratory` label group, with identical names:

- `Not started`: execution has not begun.
- `In progress`: exploratory implementation is underway.
- `In review`: the exploratory PR is open for human review.
- `Merged`: all required exploratory changes merged; Berek acceptance pending.
- `Verified on Berek`: deployed revisions and the issue's live checks recorded.
- `Not applicable`: explicitly no exploratory stage, such as direct upstream work.

Blank means not yet assessed, never assume it means verified or not started.
Overall statuses map GitHub `Ready` to Linear `Todo`, `In progress` to
`In Progress`, `In review` to `In Review`, and `Backlog`/`Done` to like names.
Exploratory PR-open and merge keep the outcome `In progress` / `In Progress`.
Use overall `In review` for final outcome/upstream acceptance. A review-only
or Berek-only issue follows its explicit scope; do not add upstream work.
Canceled/duplicate outcomes need their explicit disposition preserved.

After an authorized work update, read both trackers, preserve unrelated
content and labels, update the canonical GitHub issue/project first, then its
Linear mirror. Remove only the previous Exploratory child label. Keep team
conversation and acceptance on GitHub, with a concise linked Linear summary.
Do not rely on automatic GitHub issue synchronization unless verified enabled.
If one write fails, report the drift and repair by ID; never duplicate issues
or declare both synchronized. Technical review stays on the PR.

Record PR URLs, merged SHAs, deployed revisions, live checks and limitations
separately. Tests, CI, a preview and a merge are different evidence. Updating
an issue does not authorize production interaction. Evidence comments go in
top-level issue comments without a Pixi mention; replies to agent sessions
are instructions that can start another turn.

Exploratory completion leaves the outcome open with its linked upstream
batch and remaining acceptance. Update the lane ledger at batch boundaries,
including fixes added after the initial split and intentional sandbox-only
exclusions. Close the outcome and mirror only after maintained-code delivery
and stated acceptance, with human closure unless explicitly delegated.
Production rollout remains separate unless included in that outcome.

Check PR attachment and Linear Reviews visibility separately. Posting a URL
is not proof of native review integration. Review access needs the repository
GitHub integration and code access; if unavailable, report the GitHub review
URL. On exploratory targets, PR merge automation must not mark outcomes Done;
prefer no-action branch rules and retain non-closing references.
