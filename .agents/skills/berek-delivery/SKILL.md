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
   are; never disable a check to get green. In a sandbox, a heavy check may
   wait for a memory lease before it starts (the persona's
   `[Sandbox resources]`); run one at a time in the foreground until it exits,
   and leave heavy commands to the main session, not subagents.
   When the brief names the stop-rule guard, source `"$BD/run-guard"` (`BD`
   as set under Opening the PR) with the brief's `G` and `SCRATCH`, call
   `chk <step>` before each heavy step, and end with
   `kill "$GUARD"; psi_summary`. A `STOPPED-BEFORE` line ends the run; report
   it as the brief's stop rules say.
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
   Before opening the PR, obtain the independent review the execution policy
   requires: a fresh-context reviewer given the contract, diff and evidence. Start it
   after your own checks have exited. Your own reading of the diff is not
   it. The review also checks the diff against the `engineering-principles`
   skill, as its `references/review.md` says.
   If a check cannot run here, read its skip gate and setup code before
   wiring it into CI. Record the missing prerequisites; scope environment
   variables to the check that needs them. A skipped check is not a pass.
6. Commit: one conventional commit per unit, the `git-commit` skill's shape
   (`<type>: <subject> (PX-NNN)`, why-first body). Commit only intentional
   files; never commit a scratch PR body.
7. Push the branch. A `BLOCKED by the pre-push hook` refusal is final.
8. Open the PR with `"$BD/pr-open"` (below). Never `gh stack submit`: it
   writes a placeholder body and Linear keeps the body it saw at creation.

## Opening the PR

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

```
"$BD/pr-open" --repo mimukodik/<repo> --issue PX-NNN \
  --title "<type>: <subject>" \
  --why-file /tmp/why.md --verification-file /tmp/verify.md \
  --requester "<actual delegator>, delegating PX-NNN from Linear" \
  --expected-actor "<verified GitHub login>" \
  --agent Pixi --draft
```

It refuses a branch whose name lacks the identifier, writes the body to a
temporary file outside the repository, and runs `gh pr create` against the
repository's default branch unless `--base` is supplied. Dhamma PRs require
`--stage`, `--base`, `--github-issue` and `--requester`; see `portal-delivery`.
The helper accepts any Linear issue identifier (`PX-*`, `BER-*`, `MIM-*`,
`BOLT-*`, `PORTAL-*`, ...). The body it produces:

```
Part of PX-NNN

## Why
<your why>

## Verification
<each command with its last lines>

Prompted by: <requester>
```

Open PRs as drafts with `"$BD/pr-open" --draft`; the issue stays In Progress.
Then wait for CI on each PR's head in the same turn, one bounded watch per PR,
except the continuation for unfinished workflows below (side by side when
the task has several), never a fixed sleep or repeated polling:

```
"$BD/ci-wait" --repo mimukodik/<repo> <N> >/tmp/ci-<N>.log 2>&1; echo "exit=$?"; tail -n 40 /tmp/ci-<N>.log
```

Use `ci-wait`, not `gh pr checks`, `gh run view` or the GraphQL check
status: a fine-grained personal access token cannot read checks (GitHub
offers the Checks permission to GitHub Apps only) and those three answer
"Resource not accessible by personal access token". `ci-wait` reads the head
commit's GitHub Actions runs, which need only the token's repository
permission Actions: Read-only. It polls every 30 s inside the one command,
keeps the newest run of each workflow, prints one line per workflow (name,
status, conclusion, run URL), and waits at most 30 minutes (`--timeout
SECONDS`), which covers porta's slowest CI run. Wait for the command to exit
before ending the turn, even when the harness moves it to the background.
Exit codes:

- 0: every workflow completed and passed (`success`, `neutral`, `skipped`).
- 1: a workflow failed or was cancelled; the failed job ids are printed.
- 2: wrong arguments.
- 3: no Actions run for the head after two minutes. CI may not have started:
  run it once more. If it is still 3, the change triggers no workflow;
  say so in the report instead of calling it green.
- 4: GitHub cannot be read; the likely cause is printed, with the HTTP status when GitHub gave one
  (usually the token lacks Actions: Read-only on this repository).
- 5: the head changed during the wait (a new push): run it again.
- 124: the timeout passed with runs still going.

`--workflow NAME` (repeatable) waits for the named workflow only, and ignores
its runs that were skipped (a gate such as a missing label skips a run that
deployed nothing): with only skipped runs the exit is 3, meaning no deploy ran.

If `ci-wait` exits 1 with only proven baseline failures but reports workflows
still running, keep the PR draft. Continue with one bounded
`"$BD/ci-wait" --repo mimukodik/<repo> --workflow "<remaining-workflow>" --timeout <remaining-seconds> <N>`
watch per remaining workflow, sharing the original deadline, and reassess every
result. A timeout or unread result leaves the PR draft.

Only after all current-head CI workflows have completed and the internal independent
review has passed, mark the PR ready if CI is green or every failure meets step 5's
red-baseline rule: `gh pr ready <N> --repo mimukodik/<repo>`. Then move the issue to In Review.
On red, read the failed job's log with the job id `ci-wait` printed:
`gh api --allow-escape-sequences repos/mimukodik/<repo>/actions/jobs/<job-id>/logs | tail -n 100`.
Fix new failures, push and watch again, or report them and keep the draft.
End the turn with CI still running only when the watch times out, and say in the
report that the PR stays a draft until all current-head CI workflows have completed
and CI passes or meets step 5's red-baseline rule. If CI cannot be read (exit 4),
report it, name the missing "Actions: Read-only" permission, and leave the PR
as a draft; unread CI is not green.
For work with no PR, move to In Review when the result is posted. Never set
Done; human acceptance owns it.

For a UI change, run `ux-verification` against the running app (the preview,
or a local server) before `gh pr ready` and before asking a person to test it:
fresh-context reviewers use the app in a browser, and you reproduce, fix and
re-check what they report.

Use `--fixes` only when the merge itself is the proof (docs, tooling,
verify-only changes). `--dry-run` prints the command and the body without
creating anything.

Use `--partial` for a PR that delivers one bounded slice while acceptance
remains. It writes `Related to PX-NNN` plus an explicit partial-outcome line;
it cannot be combined with `--fixes`. Wording alone does not guarantee Linear
behavior. After creating and merging the PR, verify its actual Linear
relationship and issue status. If automation closed an incomplete issue and
issue status updates are within the task's authority, restore its prior active
status and record why. Do not change team settings or rename a published branch
as an automatic repair, and do not describe the whole outcome as complete.

For UI changes, preserve the visual PR format in
[references/visual-recap.md](references/visual-recap.md): issue line,
preview links, concise Why, Visual recap, Verification, requester.
Read it when preparing or repairing screenshots, previews, or visual recaps.
`--preview-file` adds Markdown links after the issue line;
`--visual-recap-file` adds the Visual recap subsection inside Why.
Both are optional; the existing nonvisual PR format stays unchanged.

## Delegator and execution attribution

For human-delegated work, prefer the actual delegator as both PR author and
commit author. This is per person, never a shared founder account. Use their
verified GitHub identity and authorized requester credential; pass their
login with `--expected-actor`. The helper checks the authenticated account.
For mimukodik work, use `--agent Pixi` regardless of execution location.
The agent attribution is simply Pixi; no local/remote suffix is needed.
`pr-open` defaults to Pixi for mimukodik repositories and refuses any
other label there.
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
app badge. The `Execution agent: Pixi` line and commit trailers are explicit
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
  left on merged branches filled the disk to under 1 GiB and paused the
  run, and a verify harness's saved sessions were lost in the cleanup
  because they lived only inside a worktree).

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
  from the clone, `python3 deploy/candidate/preview_wait.py <N>` follows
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
