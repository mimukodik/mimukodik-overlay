---
name: berek-delivery
description: >-
  Deliver a change to any mimukodik repository from a berek sandbox or local
  checkout: verify the task and setup, read the repository's guide, make one
  conventional commit, open one PR per repository with pr-open, report in the
  thread. Use whenever a task asks to change any mimukodik repository.
---

# Berek delivery

The drill for work on the mimukodik repositories, shared by Pixi sandboxes
and local Codex/Claude agents. Use the tools available in the current
environment; local agents need not acquire sandbox-only tools.

## Efficient execution defaults

Read [references/efficient-execution.md](references/efficient-execution.md)
once when starting or resuming delivery. It governs model selection,
delegation and evidence reuse; task-specific acceptance and permissions remain
in force. Other delivery skills use the same policy.

## Before you start

- For issue-backed work, read the current Linear issue and relevant discussion
  first. Retrieve its linked plans through the Plan MCP and any linked
  Docmost pages through the Docs MCP. Search more broadly only when needed
  context is missing. Keep the issue about execution; put substantial design
  or planning in a plan in the Plan app, never in Docmost. An existing Docmost
  Work plan is history: continue in a Plan-app plan that links it.
- Before declaring Plan unavailable, discover deferred Plan tools through the
  harness's tool search and check the relevant connection. Create a new plan
  when the requester asks for one. Update an existing plan only when the
  requester explicitly targets it for update; a selected Plan side-panel
  document can supply that target for an update request, while a request for a
  new plan still creates a new artifact. Link an authorized plan write and its
  issue both ways, then point the requester to the plan and any choices needing
  discussion. Straightforward changes need no plan.
- State the recommendation and evidence; keep proposed choices distinct from
  accepted decisions. Complete authorized work without repeated confirmation.
  Ask only when a material unresolved choice blocks the dependent work.
- Recover the task from the prompt or the identified Linear issue. Ask in
  the thread only if neither provides the task needed to proceed.
- If the repository is not named, locate it before asking: search the
  organization's repositories for the task's identifiers, filenames, symbols,
  and routes with `gh search code`, then use `rg` in the repository cache when
  useful. When one repository and path clearly match, state that evidence in
  one sentence and proceed there.
- For a reported product behavior, establish the actual application/surface
  from the issue's URL, screenshots or linked context, then connect it to the
  repository and path. A similarly named editor or matching symbol alone is
  not enough. Verify the intended surface; checks for another application
  do not establish that the reported problem was fixed.
- Ask only when the repository search is empty or ambiguous. List the
  candidates you found with their matching paths; do not suggest or default to
  any repository.
- Treat a human's repository answer as a claim to check against the search
  evidence. If it contradicts that evidence, cite the mismatch and ask for
  confirmation before switching. Never reinterpret the task to fit the named
  repository.
- When writing an issue that will be delegated and its repositories are known,
  include a `Repositories:` line; it may name more than one repository.
  Use `issue-to-records` to check delegation readiness before handing it off.
- Before expanding implementation beyond the named repositories, say which
  repository is needed and why in the thread. Prefer the smallest coherent
  fix; avoid an extra dependency when a compatible fallback meets the request.
  Each changed repository gets its own clone, commit and PR.
- Your git identity is provided. Never set, look up or change `user.name` or
  `user.email`.

## Implementation preflight

After reading the task and repository guide, before substantial edits:

- Load the `engineering-principles` skill, read the principles your change
  touches, and design the change by them. Name the ids a choice rests on in
  the PR's Why section.
- Check that the brief's premise, named paths and intended surface match the
  current checkout. For an integration/fork gap, inspect relevant upstream
  behavior and configuration if the brief has not already established them.
  Reuse verified findings; do not repeat a broad investigation without cause.
  An issue's file:line evidence, mapping or root cause counts as verified only
  after you traced it yourself along the path your change rests on (the test
  or user path); until then it is a hypothesis. If your trace differs only in
  a fact (a wrong name or line) and the goal and scope stay the same, work by
  the code and report the difference in the PR and in your reply; if it
  changes the scope or the root cause, change nothing and stop with the
  question (in mi-issue-forge prompts: Needs human).
- Identify the narrowest useful checks and inspect their setup/skip gates.
  Run a cheap baseline when it materially distinguishes an existing failure;
  follow the red-baseline rule in step 5. Do not require a full suite before
  every edit. Confirm the needed tools and fixtures exist, and separate
  missing local prerequisites from rollout access.
- A missing tool for a check or build is an environment gap, not a scope
  question, and never a reason to stop with a question (BER-1803). Check
  each tool with its own check command before the step that needs it. (An
  unavailable Plan or docs connector is not this case: the persona's
  artifact rule applies.)
  - A check the repository lists as never run in this environment is left
    to CI, and the PR opens.
  - Any other tool missing for one check: run the repository's documented
    setup for it, then check again. If it is still missing, post one
    comment naming the tool, the command and its error (in the run's
    thread, or on the issue for a local run), and list that check as left
    to CI. The PR still opens; its verification says `image gap: <tool>`
    for that check, never a pass.
  - A missing tool that blocks the change itself, so there is nothing to
    verify or push: post that comment and end the run. This is the only
    missing-tool case that ends a run.
- Surface a material contradiction or unavailable check early, with the
  evidence and a recommended next step. Resolve routine setup and proceed
  within scope; pause only work that depends on an unresolved owner decision.
  Do not blindly implement a stale prescription or turn preflight into an
  approval ceremony. Confirm the requested deliverable and its proof boundary.
- When an exit criterion asserts that an existing path keeps working — a port,
  a cutover, a migration — run that path once on the source system before
  accepting the criterion, and report what you saw. If it cannot run there,
  say so and get the criterion changed rather than unblocking it a third time
  (BER-150: the criterion was "an agent write through the app's MCP"; a
  read-only query showed 0 of the donor's 15 documents were agent-written —
  the path had never worked there).

## Per repository

1. In a sandbox, run `git-branch mimukodik/<repo> px-NNN-<slug>`;
   use the path it prints, with branch `pixi/px-NNN-<slug>-<ts>` checked out
   at the remote default head (porta: `deploy`; all others: `main`). The slug
   must start with the issue identifier; Linear links the PR by it. Locally, use the intended checkout or an isolated worktree;
   verify its branch/base and preserve unrelated changes. Use an issue-named
   branch when delivering a PR. Do not clone just to imitate the sandbox.
2. If it says "already exists — reusing", run `git status` first: an
   interrupted earlier turn can leave that clone on a detached HEAD.
3. Read the repository's `AGENTS.md` or `CLAUDE.md` before planning or
   editing; berek's and compass's point at their `README.md`. A sandbox does
   not load a cloned repository's own skills: list the `.agents/skills` and
   `.claude/skills` nearest the paths you change and read the SKILL.md files
   whose description matches the task. The repository guide's skill routing,
   this drill and the persona take precedence; skip skills the guide says not
   to follow. Complete the implementation preflight above.
4. Make the smallest coherent change that satisfies the request.
5. Verify with that repository's own checks: `references/checks.md` lists
   them per repository, with what is known not to run in a sandbox. Keep
   each command and its last lines for the PR body. Report failures as they
   are; never disable a check to get green.
   Before the first push, run the gate the repository's guide names: its
   lint, format and guard checks as CI selects them. A narrow config over
   the new files is not the gate. For a red baseline:
   - The base is the head's merge-base with the default branch, not the default
     branch's current tip. Run the gate's own command at that base in its own
     baseline worktree, after its own install.
   - Put it outside the checkout, beside the clone. In a sandbox:
     `git -C <checkout> worktree add --detach ~/branches/<org>/<repo>-<slug>-base <merge-base-sha>`.
     This is relative to `~/branches`, even if the checkout is under `~/work/<repo>`.
     Locally too, never inside the checkout or under its `.tmp/`.
     Remove it with `git worktree remove` at the end.
   - For the mounted agent-native checkout at `~/work/agent-native`, put the
     baseline's pnpm virtual store on the same mount as the shared pnpm store.
     Set `checkout` to the absolute path from `git-branch` and create a fresh
     directory with `baseline_store=$(mktemp -d "$checkout/node_modules/.berek-red-baseline.XXXXXX")`.
     In the baseline subshell, `export pnpm_config_virtual_store_dir="$baseline_store"`
     before its frozen install and keep it set for the gate. This gives the
     baseline its own workspace links and keeps package files on the work mount.
     After removing the worktree, remove that exact temporary directory with
     `git -C "$checkout" clean -fdx -- "$baseline_store"`, including on failure.
   - Run baseline commands with `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`
     and `GIT_PREFIX` unset, never from inside a rebase or exec hook; fixture
     tests otherwise write into the shared repository config.
   - A targeted rerun counts: run exactly the head's failing test names with the
     same runner, flags and environment. If any head failure does not fail on
     the base, run the full gate command on the base. This can only get stricter.
   - When every head failure also fails on the base, and nothing new fails, they
     are pre-existing: push and open the PR. List each baseline-red failure with
     both run receipts: command, sha and output lines in the PR body. Do not call
     the result green or fix or rerun for those failures. The PR is ready only
     after review accepts it, under the usual policy below.
   - A failure on one side only that passes on a rerun is flaky only after one
     rerun on each side. Name it in the PR.
   - A failure caused by the environment on both sides (a missing browser or the
     image's tools leaking into a test) is an environment limit, never passed
     silently.
   After checks, commit and prepare the review handoff in steps 6–7. The
   [review reference](references/review-and-verdict.md) gives the independent
   review procedure and exact-head verdict file. Start that review only after
   your own checks have exited and the candidate commit and briefs are ready.
   If a check cannot run here, read its skip gate and setup code before
   wiring it into CI. Record the missing prerequisites; scope environment
   variables to the check that needs them. A skipped check is not a pass.
6. Commit intentional files using `git-commit` and the task's commit rules.
   Keep scratch briefs, evidence and verdicts outside the commit. After every
   completed set or checkpoint commit, push the issue branch with
   `git push -u origin <branch>`. A checkpoint push needs no PR, review or
   verdict. Push promptly because a paused sandbox and its state volume are
   deleted once the pause exceeds the configured idle retention (berek
   `apiRs.sandboxIdleRetentionSecs`), or immediately when the issue goes Done
   or Canceled. Fix rounds commit on top. Never amend or rebase a pushed
   checkpoint, since the publication push is a plain, non-forced push.
7. Finish the evidence and both briefs, then get an accepting verdict on the
   exact commit to publish, as the review reference below describes. A task
   that opens a draft before its review publishes with `--draft` and gets
   that verdict before the PR is marked ready.
8. Open with `"$BD/pr-open"` (below), which pushes once at publication.
   Name the pushed SHA in the turn-end report. If commits remain unpushed,
   say so in the first line. A `BLOCKED by the pre-push hook` refusal is final.
   Never `gh stack submit`:
   it writes a placeholder body and Linear keeps the body it saw at creation.

## Opening the PR

Follow all eight steps in
[references/review-and-verdict.md](references/review-and-verdict.md): numbered
outcomes, evidence while working, the repository gate with its cached fill
and explicit Left-to-CI work, both finished briefs, independent review and
verdict, fix rounds, publication and CI, then acceptance after
merge. That reference defines the evidence
fields, writing rules and review handoff. The principles review stays in
`engineering-principles/references/review.md`.

When root `package.json` defines `ci:fill`, `pr-open` runs `pnpm ci:fill`
in the repository root before its one push, also on `--update`, only inside a
sandbox pod (the `KUBERNETES_SERVICE_HOST` name is present). On a laptop it
skips fill and leaves every Turbo task to CI. It streams
output and prints its last 40 lines unchanged on failure, then publishes with
failed task ids and their error lines in Verification's **Fill failures** list.
CI runs those cache misses. It merges the fill's `Left to CI:` jobs with
`--left-to-ci-file` without duplicates; if a failed fill prints no such line,
it adds `every Turbo task (fill failed)`. A wrong checkout head, missing pnpm
or unreadable package.json still refuses publication. Fill needs the sandbox's
`TURBO_API`, `TURBO_TEAM` and `TURBO_TOKEN` (names only), an install, and the branch committed.
Budget for fill as [checks](references/checks.md) describes. There is no skip
flag, and a repeat fill of the same head is not free: it replays hits only for
cacheable tasks, so any task fill runs that is `cache: false` costs its full
time again. `pr-open`'s fill is the only fill - never run `pnpm ci:fill`
yourself first.
`--dry-run` does not fill; repositories without `ci:fill` behave as before.

`scripts/` means the directory beside this SKILL.md, not the repository's own.
No PATH change is needed. Set `BD` once for this shell, choosing your mode:

```sh
# In a berek sandbox:
BD=/home/agent/github/mimukodik/mimukodik-overlay/.agents/skills/berek-delivery/scripts
```

```sh
# Locally, where the overlay is linked:
BD=~/.agents/skills/berek-delivery/scripts
```

The verdict format is defined by `Verdict` in `pr-open`: JSON with reviewer,
model, effort, full accepted_commit, verdict (`ACCEPT` or `REJECT`), scope
and findings (a list of strings). The review reference gives a writable
example for Pixi and local review panes. An absent or non-accepting verdict
and an accepted commit other than the selected head are the two review
refusals for a ready PR. See the [CI-only resolved-rejection rule](references/review-and-verdict.md#6-compose-push-once-open).
A draft opens before the review with
**Review: pending**; the update below with the accepting verdict replaces
that line, and only then is the draft marked ready. A refusal means stop and ask in the thread;
never publish another way. Missing body parts warn and appear in both languages and the
machine block. A long visible part only warns; about 120/250/400 words are
targets. The reviewer judges whether a gap matters for the risk.
`<artifacts>` is a directory outside tracked inputs; in a sandbox it is
`$HOME/state/<issue-id>/`, which a stop does not wipe
(`services/sandbox/run-stop-rules.md`).

```sh
"$BD/pr-open" --repo mimukodik/<repo> --issue BER-NNN \
  --title "<subject>" \
  --brief-file <artifacts>/brief.md --hungarian-file <artifacts>/hu.md \
  --evidence-file <artifacts>/evidence.md --verdict-file <artifacts>/verdict.json \
  --left-to-ci-file <artifacts>/left-to-ci \
  --requester "<actual delegator>, delegating BER-NNN from Linear" \
  --expected-actor "<verified GitHub login>" --agent Pixi
```

When the diff touches a CI workflow, gate script, guard or lint config
(`CI_GATE_FILES` in `pr-open`), `pr-open` puts a fixed **Your call** line at
the top of both languages, adds the `post-merge-review` label and requests a
review from `pixi-mimukodik` with the run's own credential, so reviewers
start from those files without the merge being blocked.

Add optional `--context-file` for technical context. Inspect the same command
with `--dry-run` before publishing. Add `--draft` when the task opens the
PR before its review; no `hold` label is required.

**On agent-native, open ready — not a draft.** The merge queue admits only
open, non-draft PRs, so a draft needs a later flip to ready, and **a run that
finishes without that flip leaves work that never lands.** That is the durable
reason and it does not depend on how CI plans a draft. A ready open needs its
accepting verdict, which is the ordinary order anyway: finish your checks, get
the verdict on the exact head, then publish. The verdict never waits on hosted
CI, because the review reads your local checks and the diff, and hosted CI
proves only what a sandbox cannot run. `--draft` is still the only way to
publish before a verdict, because `pr-open` refuses a ready PR without one, so
a task whose brief requires that opens a draft on agent-native too and reaches
ready by the sequence below.

The helper canonicalizes `[HOST/]OWNER/NAME` and case variants, checks the
verdict and actor, and binds origin's effective push URL to that repository.
Forks are not supported. At publication `pr-open` checks that the selected
local head matches the verdict's SHA for a ready PR, pushes once with plain
`git push -u origin <head>`, then verifies the named repository's published
branch head before opening the PR. Git exits successfully when the branch
is already up to date or when the push fast-forwards an earlier checkpoint.
Updates also check the named PR's head
repository/ref before push and its SHA afterwards, before editing the body.
These target checks are exact-head safety checks, not Missing gaps. A
post-push failure leaves the push recorded but creates/edits no PR.
Checkpoint pushes store commits on the issue branch without opening a PR.
The sandbox pre-push hook checks protected remotes and refs and allows
ordinary issue branch pushes without a verdict. Push-triggered workflows
for branches target `main` or `deploy`. A checkpoint before PR creation
therefore starts no CI, except when its paths match porta's
`validate-agent-plugin` trigger. A checkpoint on a branch with an open PR
can trigger that PR's CI.

`--base` overrides the default (`deploy` for porta, `main`
otherwise); `--head` selects a local branch. `--fixes` means merge is the
proof. `--partial` marks remaining acceptance in both briefs and keeps the
Linear link; it cannot combine with `--fixes`. After merge, verify the actual
Linear relationship and status. If authorized, restore an incomplete issue's
prior active status and record why; never change team settings or rename a
published branch as an automatic repair.

For UI work, run `ux-verification` before publication and human handoff.
`--preview-file` and `--visual-recap-file` retain previews and recap images;
mirror their links and captions in Hungarian. Follow
[references/visual-recap.md](references/visual-recap.md) for capture quality
and published rendering checks; the mimukodik body uses the new folds.

Then wait for CI, one bounded watch per PR. Wait for the command to exit even
if the harness backgrounds it. Keep the first line visible and save the output
with the other verification receipts.

```sh
"$BD/ci-wait" --repo mimukodik/<repo> <N>
```

The first line gives the repository's usual CI time from recent successful
Actions runs, or `unknown` when history is unavailable. If Codex returns a
running session, follow the line's `tools.write_stdin` instruction and loop the
poll inside the exec cell it describes until `exit_code` is present.

`ci-wait` uses Actions REST runs, not `gh pr checks`, `gh run view` or the
GraphQL check status: a fine-grained PAT needs **Actions: Read-only** and
cannot read Checks. It polls every 90 seconds (`--interval SECONDS`), keeps
the newest run of each workflow and waits at most 30 minutes
(`--timeout SECONDS`). Exit codes:

- 0: all selected workflows completed successfully (`success`, `neutral`,
  `skipped`); a skipped task is not local proof.
- 1: failed or cancelled workflow; failed job ids are printed.
- 2: wrong arguments.
- 3: no run after two minutes; watch once more, then report if no workflow
  is triggered. Do not call that green.
- 4: GitHub unreadable; report the cause and missing permission.
- 5: PR head changed; watch the new head.
- 124: timeout with unfinished workflows; report them.

`--workflow NAME` (repeatable) selects named workflows and excludes skipped
runs, so skipped-only selection exits 3. If a red result reports unfinished
workflows, continue one bounded watch per remaining workflow within the
original deadline and reassess each result. Report a timeout or unread CI
without calling it green. On red, inspect the log with its printed job id:
`gh api --allow-escape-sequences repos/mimukodik/<repo>/actions/jobs/<job-id>/logs | tail -n 100`.
Only when every failure is in a spec file and the set of failing spec paths
is disjoint from the paths in your diff, search Linear for each spec's filename.
If an open issue covers the failure, report red with that issue's title and id
as its named owner instead of calling that failure's baseline unproven; for
any failure with no matching open issue, report red and baseline unproven.
If any failure is in a changed file or outside a spec file, do not use this
lookup. A named flake is not a pass or permission to merge; do not rerun to green.
A review or CI finding on your own PR is part of this delivery, not new scope,
so fixing it needs no further permission; a brief that says to commit or push
once means one PR, not one round.
Fix new failures in a normal round: commit on top, push the checkpoint,
update evidence and both briefs, get a new accepting verdict on the new
head, then run the update below.
**A red your change did not cause is still a normal round, not a scope
question.** Do not stop to ask whether a second push is allowed.
Only agent-native has a merge queue, which tests a head merged with the
current default branch before it lands. In the other repositories PR CI tests
the merge with the default branch as it was when that CI run started, and
nothing re-tests it later. Before such a PR merges after the default branch
has moved, whoever merges re-runs its CI on the current base. Re-running the
old run reuses its old merge commit. Instead, read the PR's merge commit with
`gh api repos/<org>/<repo>/pulls/<N> --jq .merge_commit_sha`, and once that
commit has the new base as a parent, close and reopen the PR. GitHub rebuilds
the merge commit only after an event touches the PR, so the first reopen may
still run on the old base: check the parents again and reopen once more if
needed. Closing a PR can drop what hangs off it, such as a preview.

**The default branch moving triggers nothing by itself.** When another PR
lands, do not merge the default branch in, re-run the gate or take a new
verdict. Merge `origin/<default>` in, re-check, get a new verdict on the new
head and push again only when:

- GitHub reports the PR `CONFLICTING`;
- the merge queue rejects it (agent-native); or
- the PR's CI is red in a job that passes on the current default branch,
  so the failure comes from your change, alone or meeting the new base.

"Passes on the current default branch" needs proof at the tip itself: a run
of that job on the exact `origin/<default>` commit, or, since most of these
repositories do not run every job on each push to the default branch, the
job's own command run at `origin/<default>` in a baseline worktree as step 5
describes. The newest run on an older commit does not count. When the tip
fails the same way, the default branch itself is red: report the failure as
pre-existing with both receipts, as step 5 does for a red baseline, and do
not merge the default branch in to chase it. Otherwise merge it in and
continue as a normal round. Then:

```sh
"$BD/pr-open" --repo mimukodik/<repo> --issue BER-NNN --update <N> \
  --title "<subject>" \
  --brief-file <artifacts>/brief.md --hungarian-file <artifacts>/hu.md \
  --evidence-file <artifacts>/evidence.md --verdict-file <artifacts>/verdict.json \
  --left-to-ci-file <artifacts>/left-to-ci \
  --requester "<actual delegator>" --expected-actor "<verified GitHub login>"
```

The update checks the verdict and target identity, pushes, verifies the
published branch and PR head, then updates the body. A ready PR has no
refresh step or separate `gh pr ready` step. A draft opened before its
review runs `gh pr ready <N>` only after this update carries the accepting
verdict. Marking your own draft ready that way is the only readiness change
you make: never turn a PR back into a draft. On agent-native, do not open a
draft just to reach this path: publish ready, because a draft the queue will
not admit is a PR waiting on a flip somebody has to remember. The path itself
is unchanged for a draft that must open before its verdict, and for one already
open. A PR you find already ready was
made ready by its owner, not by a mistake for you to undo, and on agent-native
a ready PR carrying `hold` is ready by design, with the label as the guard;
leave the state alone and report anything that looks wrong instead. Move the
issue to In Review after publication, or when a no-PR result is posted;
never set Done without human acceptance. These instructions do not grant
permission to publish when the task is local-only.

Portal keeps its existing `--why-file`, `--verification-file`, stage rules,
caller-owned push and draft/readiness sequence in `portal-delivery`. Its PRs
require `--stage`, `--base`, `--github-issue` and `--requester`. The helper's
new verdict/body/push path applies only to mimukodik repositories.

## Delegator and execution attribution

For human-delegated work, prefer the actual delegator as both PR author and
commit author. This is per person, never a shared founder account. Use their
verified GitHub identity and authorized requester credential; pass their
login with `--expected-actor`. The helper checks the authenticated account.
For mimukodik work, `pr-open` defaults to `--agent Pixi`. A local lane may
name its actual execution path with `--agent "<lane name>"`; the final line
is `Prompted by: … · Execution: <Pixi or the lane name>`.
Record runtime model or location in technical receipts only when relevant
to reproducing the result. The persona and shared instructions do not grant
a GitHub credential identity:
the PR author is the actual authenticated actor verified by `--expected-actor`.
In PX-641-enabled Pixi runtimes, retain Pixi as commit committer/co-author.
Preserve actual execution receipts.

Attribution is not dispatch authorization. Do not set an issue's agent delegate,
mention an agent or reply in its session merely to credit completed local work:
those operations may launch execution. Use the existing attribution fields in
the PR/receipt; dispatch only when execution is requested and authorized.

Resolve the person from authenticated GitHub ingress or a verified mapping
for the current execution requester. Slack/Linear display names, email
similarity, issue ownership and previous commit authors are not mappings.
PX-641's identity map does not itself grant GitHub API access.

Pixi is an allowed fallback when the delegator cannot be mapped or their
credential is unavailable for the repository, or automation has no human
requester. Use an authorized Pixi credential, `--expected-actor pixi-mimukodik` and `--fallback-reason '<specific reason>'`. Record the gap in
the PR and originating thread. Never borrow another person's identity or
credential, expand access, or change bindings to make publication succeed.
If neither intended account is authorized, retain the prepared branch/body
and report the blocker. Never retry account mismatches silently.

PR fallback does not erase verified human commit credit: when the delegator
is known, keep them as commit author even if Pixi opens the PR. If their
commit identity is unknown, PX-641 uses Pixi there too; do not invent human
credit. Do not automatically request delegator review in either mode.
Request reviewers only when the task explicitly asks. A human PR author can
inspect/comment but cannot approve their own PR.

A GitHub App user access token can attribute a PR to the human with an app
badge. A human PAT can attribute the PR to that human but does not supply an
app badge. The execution attribution and permitted commit trailers are explicit
agent credit, not proof of GitHub App integration. PX-774 owns hosted
requester credential routing and its deployed acceptance.

## After the PR

- For UI changes, add or update a top-level visual recap comment using the
  same verified artifacts as the PR body. Check the rendered embeds in both
  places; local screenshots and successful uploads alone are insufficient.
  When a recap document is made (for a UI change, or on request), create it
  in the Plan app with `create-visual-recap` and link it from the PR; the PR
  body's Visual recap section and this comment stay as they are.
- Reply in the thread with the PR links and the verification summary. That
  reply is the report. When the issue has a plan, link it from the PR
  (`Spec: <url>`) and verify that the issue still links directly to it. Add
  the PR link to the plan only when the task authorizes changing that plan or
  created it; otherwise name the missing backlink in the report. Recaps live
  in the Plan app.
- With no originating thread (a local run), the report and any next-slice
  handoff go on the issue as one top-level comment without an agent mention,
  with the PR link. A receipt file in the tree is not the handoff.
- When reviewing a delegated PR, put merge/acceptance evidence in a top-level
  issue comment without an agent mention. Reserve session-thread replies for
  instructions or answers: a merge acknowledgement there starts another turn.
- Do not request a review and do not merge unless the task asks for it.
- Use the available Linear CLI or MCP for authorized issue updates and links.
  Attribute comments to the actual requester with `on behalf of <requester>`.
  A human closes the issue unless the task authorizes closure. Take every
  timestamp you write into Linear or a receipt from `date -u` in the same
  shell call, never from memory (BER-150: four wrong UTC times in one
  session).
- Report local checks, CI, deployment and live acceptance separately. Name
  unperformed checks and limitations; neither a merge nor a skip proves live
  behavior. Use cluster access only if it is actually available and authorized.
- Report authorization and action separately. Name the human who authorized a
  review or merge and the authenticated actor that performed it; an agent using
  an authorized human account is not a human review of the final head.
- Curate Records only when this work yields information useful beyond the
  issue. Use `issue-to-records`; ordinary changes need no architecture edit
  or numbered decision. Reviews remain in the issue and the PR.
- When authorized to close a task, or handling its human-confirmed closure,
  reconcile its current description with the final disposition and acceptance
  receipt. Include the full unresolved discovery inventory, including inherited
  follow-ups, with each item's owner or issue link. Preserve dated historical
  receipts, but do not leave prelaunch instructions as the current task summary.
  Read back the resulting state and links; closure must leave a usable next
  starting point.
- Update a plan's completion status only when the task explicitly authorizes
  that status change. Verify existing issue and PR links for any authorized
  plan update. Never infer acceptance or task closure from completed code or a
  merged PR.
- On a local Codex/Claude session, once your PR has merged, copy out any
  receipts or saved state you still need, then remove the worktree you
  created for it and delete its local branch: `git worktree remove <path>`,
  then `git branch -d <branch>` (if `-d` refuses because the local default
  branch is stale, confirm with `git merge-base --is-ancestor <branch>
  origin/<default>` before forcing). A worktree is disposable; nothing that
  must outlive the PR may live only inside one. Only remove a worktree or
  branch you created yourself; never touch the shared checkout's branch or
  a worktree another session is using. A sandbox's `~/branches/...` clone
  goes away with the sandbox and needs none of this (BER-150: six worktrees
  left on merged branches filled the disk and paused the run, and a verify
  harness's saved sessions were lost in the cleanup because they lived only
  inside a worktree).

## Repository facts that save a round

- porta is the platform repository; its default branch is `deploy` and a
  merge there is a release (see the `[Porta rollout]` rule in the persona).
  Changes that cannot roll out as one set declare a `Rollout` heading in
  the PR body and wait for a human merge.
- Check current repository guidance and available test prerequisites. The
  dated observations in `references/checks.md` are a fallback, not evidence
  that today's checkout is failing or that this sandbox lacks a capability.
- agent-native and muhely: `CLAUDE.md` is a symlink to `AGENTS.md`; edit
  `AGENTS.md` only, or the same file changes twice. porta ignores `.claude/`.
- mi-bolt: adding the `preview` label deploys the PR's preview:
  `gh pr edit <N> -R mimukodik/mi-bolt --add-label preview`. Then,
  from the mi-bolt clone, `python3 deploy/candidate/preview_wait.py <N>` follows
  the head's CI and the rollout. It exits 0 and prints
  `https://bolt-pr-<N>.mimukodik.hu` once that host serves the head, 1
  naming the failed jobs when the head's CI is red, 2 when the PR is
  closed, a fork or unlabelled, 3 after 45 minutes with the likely cause,
  and 4 when GitHub cannot be read. Each push deploys a new preview on an
  empty database, so run it again after one. The label is the only
  switch: on means a preview, off means none, and merging or closing the
  PR removes it. Nothing expires; eight run at a time, so remove the label
  when one is no longer needed. A recording of what main already does
  needs no PR: the stable demo, `https://bolt.mimukodik.hu`, runs main.
- legroom: the commit-msg hook refuses conventional prefixes (plain
  imperative titles), pre-commit runs taplo, cargo fmt and typos, and a
  fresh worktree needs `mise trust` before any hook runs.
- agent-native is legroom's inverse, and the two rules apply to different
  places. The sandbox's commit-msg hook requires a conventional subject on
  the branch commit; the PR title carries no prefix. Satisfy both, and do
  not ask which to obey. The split is safe because the repository's
  `squash_merge_commit_title` is `PR_TITLE`, so a squash merge — which is how
  the merge queue lands every PR there — takes the PR title as main's commit
  title whatever the branch commits say. The prefixed subject can still reach
  main's commit *body*, since `squash_merge_commit_message` is
  `COMMIT_MESSAGES` — seen on multi-commit PRs, where each subject lands as a
  body bullet; the rule is about titles. Before relying on the
  same split in another repository, check two things in order: **how that
  repository merges**, and only then its title setting. porta is merged with
  `gh pr merge --merge`, so no squash setting applies there and the branch
  commit lands in the deploy history verbatim, prefix and all; and under
  `COMMIT_OR_PR_TITLE` a single-commit PR lands its commit subject rather
  than the PR title.
