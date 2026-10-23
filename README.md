# mimukodik-overlay

The home of the berek development practices: the pixi persona every sandbox
runs with, the skills every sandbox and every desktop harness load, and a few
developer-only skills that stay on desktops. One copy of our practices,
referenced by the repositories. The third-party
Impeccable distribution is pinned here so desktops and sandboxes can use it.

- `services/sandbox/SYSTEM_PROMPT.md` — the company router selected by berek
  through `CENTAUR_SYSTEM_PROMPT_PATHS`, before optional persona and runtime
  restrictions. It carries stable identity, workspace, artifact-authority and
  delivery invariants; repository procedures stay in skills.
- `.agents/skills/` — copied into every sandbox workspace by the tool-shim
  installer (`.claude/skills` in the workspace is a symlink to it):
  - `berek-delivery` — the drill for a change to any mimukodik repository:
    clone with `git-branch`, read the repository's guide, run its checks
    (`references/checks.md`), one conventional commit, one PR per repository
    through `scripts/pr-open`, report in the thread.
  - `portal-delivery` — dhamma.org execution: the portal-vis plans as the
    source of truth, GitHub outcomes, exploratory PRs merged by the
    coordinator after independent review, draft PRs to maintained lines, and
    Claude 5-family routing to the `builder`/`reviewer` agents.
  - `git-commit` — the commit shape (conventional type, 50/72, why-first
    body, ticket id). Canonical copy; muhely's copy points here.
  - `docmost-authoring` — wiki-like Docmost pages (research, marketing, Records);
    code-related plans, HLDs and recaps live in the Plan app.
  - `issue-to-records` — delegation readiness, executable issue refinement
    and selective curation of high-signal, lasting knowledge; no automatic
    ADR or architecture edit.
  - `design-delegation` — one Pixi parent delegates bounded design advice to
    a native Codex role, then owns implementation and rendered verification.
    Impeccable supplies the design procedure; our short guide supplies project
    priorities. The parent owns setup, questions, writes and command orchestration.
  - `impeccable` — full Codex skill distribution **3.9.1**, matching the local
    site iterations: all references, scripts, detector and upstream agent files.
    `UPSTREAM.json` records provenance and per-file hashes; Apache-2.0 and the
    bundled modern-screenshot MIT license are included. Copying its agent files
    does not register them or change the one-active-child policy.

To update Impeccable, stage a complete Codex distribution in an isolated
directory, retain its license/provenance, regenerate `UPSTREAM.json` from that
distribution, and run the relocation/context/detector tests before review.
Do not hand-edit vendored instructions or refresh individual files piecemeal.
Pixi-specific adaptations belong in `design-delegation/references/impeccable.md`.
  - `execution-retro` — evidence-backed review of a defined execution cohort,
    separating inherited work, substantive findings and avoidable rework.
  - `bounded-research` — decision-focused investigation with bounded sources,
    delegation, primary-source verification and stopping conditions.
  - `ux-verification` — before a UI change reaches a person, fresh-context
    agents use the running app in a browser and report with evidence; the
    reviewer choice is calibrated (Sonnet by default, Opus with Sonnet when
    the UX is the deliverable, Haiku for re-checks only).
  - `app-plan` — writes plans and code-review recaps in the Plan app.
    Pinned copy of mi-skill-app-plan **0.6.4**, MIT, every file unchanged;
    `UPSTREAM.json` records provenance and per-file hashes.
  - `docmost-design` — the designed look of a Docmost page (callouts,
    glyph-led lines, numbered sections, tables, badges, diagrams). Pinned copy
    of mi-skill-docmost-design **0.5.2**, MIT; `UPSTREAM.json` records
    provenance and per-file hashes.
  - `chrome-devtools-screencast` — records a screencast of a browser session
    from a storyboard (intro, overlay, panels, trim). Pinned copy of
    mi-skill-chrome-devtools-screencast **0.11.1**, MIT; `UPSTREAM.json` records
    provenance and per-file hashes.
  - `mibolt-admin-frontend`, `mibolt-backend-code-standards`,
    `mibolt-commerce-backend`, `mibolt-cross-package-changes`,
    `mibolt-frontend-code-standards`, `mibolt-project-map`,
    `mibolt-shop-frontend`, `mibolt-verification`, `mibolt-workspace-ops` —
    MiBolt project skills, pinned copy from `mimukodik/mi-bolt`
    `.agents/skills` at the commit recorded in each `UPSTREAM.json`.
- `local-skills/` — developer-only skills. `scripts/link-skills` links them on
  desktops next to the shared ones; sandboxes never receive them, because the
  tool-shim installer copies only `.agents/skills/`.
  - `bolt-demo-reset` — returns mi-bolt and the stable Bolt demo to the
    demo's starting state after a run merged its feature: revert, wipe the
    stable database once the revert is live, retire the run's leftovers. Run
    by a developer (Greg or Gábor) with the `berek` kubectl context; Pixi
    does not do it. Ours, not a MiBolt copy: it encodes the berek
    environment, which mi-bolt stays independent of.

To update `app-plan`, `docmost-design`, `chrome-devtools-screencast` or a
`mibolt-*` skill, export
the source unchanged at a new tag or commit into an isolated directory,
replace the whole skill directory, regenerate its `UPSTREAM.json` and run its
distribution test (`tests/test_app_plan_distribution.py`,
`tests/test_docmost_design_distribution.py`,
`tests/test_chrome_devtools_screencast_distribution.py`,
`tests/test_mibolt_skills_distribution.py`); the commit pinned in the test
changes with the update. Do not hand-edit vendored files.

The whole overlay is distributed to every sandbox receiving its public cache
source. Keep only installation-wide material here. Private repositories still
use the session's authorized checkout path and do not become additional shared
cache sources.

Rules that hold on every turn live in the persona; procedures live in the
skills; anything that can be a script is one (`pr-open` composes the PR body
and refuses a branch without the issue identifier).

Linear is the entrypoint for execution, reviews and proof. Code-related
plans, HLDs and recaps live in the Plan app, linked both ways with the issue;
agents create them, or edit an explicitly targeted artifact, through the Plan
MCP. Docmost holds wiki-like
documents (research, marketing, Records) until a Plan-based solution replaces
it; an older Work plan is history and work continues in a Plan-app plan that
links it. Skills contain the agent procedures.

## On a desktop

One checkout per machine, linked into the harnesses' user-level skill
directories:

```sh
scripts/link-skills            # ~/.agents/skills, ~/.claude/skills, ~/.codex/skills
scripts/link-skills --update   # fast-forward first (clean checkout on main)
scripts/link-skills --unlink   # remove only the links this script made
```

An existing standalone Impeccable install is deliberately not overwritten by
`link-skills`. The delegation recipe resolves the bundled sibling skill
explicitly, so it does not silently use another installed version.

Repositories carry no copy: one pointer line in each repository's
`AGENTS.md` (read by Codex) and `CLAUDE.md` (read by Claude Code) names the
`berek-delivery` skill as the drill for changes. Both local Codex and Claude
use these linked skills; Pixi sandboxes receive the same `.agents/skills`
files, and never `local-skills/`.
`issue-to-records` prepares the handoff; the delivery skills check it against
the checkout before implementation. The sandbox persona routes to those
procedures, so their details are not duplicated in local agent prompts.

After merge, refresh the desktop checkout with `scripts/link-skills --update`
and verify repo-cache uptake for new sandboxes. Both track `main`, but an
existing session may retain already-loaded instructions; matching source
files alone does not prove that session reloaded them. Use a fresh session
when verifying changed guidance.

### Local Plan MCP

`link-skills` installs skills, not MCP registrations. For desktop Codex,
use Python 3.11+ from this checkout:

```sh
python3 scripts/setup-plan-mcp --dry-run
python3 scripts/setup-plan-mcp
python3 scripts/setup-plan-mcp --check
codex mcp login plan --scopes openid,profile,email,offline_access
```

Alternatively, `python3 scripts/setup-plan-mcp --login` configures and then
starts interactive login. Start a new Codex session afterwards and verify
`/mcp` shows `plan` connected. Configuration checks alone do not prove login
or permission to create plans; writes may still require client approval.
Do not disable approval controls to make a write test pass.

The public registration lives in `config/plan-mcp.codex.toml`. The installer
adds it to `$CODEX_HOME/config.toml` (default `~/.codex/config.toml`), preserving
unrelated settings and comments. An already matching registration is left
byte-for-byte unchanged. Conflicting settings, malformed TOML and symlinked
config files are refused instead of overwritten. `--config PATH` selects an
explicit regular config file for setup or inspection, not for `--login`;
login uses the active `CODEX_HOME`. The complete user
config is never replaced with a symlink to this repository.

Gábor and other users use the same public client ID, `plan-local-codex`, but
each signs in with their own account and grants consent. No client secret or
shared token is needed, and this installer never reads or copies credentials.
Account/team membership determines access; knowing a plan link does not grant
access. This uses Codex's [OAuth MCP configuration](https://developers.openai.com/codex/mcp).

This is a desktop helper, not a sandbox bootstrap step. Remote sandboxes keep
their existing execution-scoped Porta credentials; do not install a person's
desktop OAuth configuration or tokens into them.

## Execution defaults

The shared [efficient execution policy](.agents/skills/berek-delivery/references/efficient-execution.md)
is dual-mode: the same roles in Codex (Sol / medium coordination,
implementation and review, Luna lookups, Astra escalation) and in Claude
Code (Sonnet, Haiku lookups, Opus review, Fable escalation), with the
harness primitives named per column. The delivery skills and sandbox persona
route to that one policy. This is agent guidance, not a
change to harness or deployed model settings: berek sets the sandbox
default (Codex, medium) and the Claude subagent floor
(`CLAUDE_CODE_SUBAGENT_MODEL`); on a desktop the person launching sets the
coordinator model. Verify the actual model rather than relying on prompt
wording. Apply the normal post-merge
refresh above; existing sessions may retain older guidance.

A kickoff names the issue and plan links, the workspace, scope in and out
and the requested finish; it does not restate this policy or assign models
or an orchestration layout, because the session that receives it
coordinates. A continuation needs only the task and current checkpoint, for
example:

```text
Resume <task> from <checkpoint path>. Read current delivery guidance and
verify the recorded refs and state. Next outcome: <one concrete outcome>.
Preserve the recorded acceptance gates and authorization boundaries.
```

## Native design partner

Requires Codex **0.153.4** or a separately verified compatible version.
Codex 0.144.0 rejects `gpt-6-astra` even with the full model identifier.
The role lives at
`.agents/skills/design-delegation/agents/design_partner.toml`. Berek registers
that file directly from the overlay mount through `CODEX_CONFIG_OVERLAY`;
the skill-copy mechanism alone does not register native roles.

The parent loads Impeccable's context/register/command guidance and passes the
same absolute paths to Astra. Impeccable scripts use the upstream
`IMPECCABLE_NO_UPDATE_CHECK=1` opt-out in this managed flow; version changes
are reviewed overlay updates. The complete pinned distribution is available,
but each task reads only relevant references. Full critique runs independent
A and B helpers sequentially under the one-active-child cap; the report names
this scheduling adaptation. See the delegation skill's Impeccable integration
reference for setup and ownership details.

The supported Berek setup is one 6.1 Sol/medium parent (`gpt-6.1-sol`) with
6.1 Sol/medium child defaults and one concurrent child. The design_partner
role pins Astra/high in its role file. Codex applies role files after spawn
arguments, so a pinned role cannot be overridden at spawn time. The role inherits
the parent's permissions; its no-edit and no-recursion instructions are task
boundaries, not a separate security identity. Do not claim child isolation or
independent durable Porta execution from native delegation.

On a desktop, use the same role file in an explicit Codex configuration;
`link-skills` only links skills and does not silently change agent settings:

```toml
[agents]
enabled = true
max_concurrent_threads_per_session = 1
default_subagent_model = "gpt-6.1-sol"
default_subagent_reasoning_effort = "medium"

[agents.design_partner]
config_file = "/absolute/path/to/mimukodik-overlay/.agents/skills/design-delegation/agents/design_partner.toml"
```

Use the prompt examples in the skill. The 0.153.4 V2 spawn tool accepts
`task_name`, `agent_type` and `fork_turns: "none"`; it rejects `fork_context`.
If a receipt omits model/effort, consult actual child turn metadata rather than
inferring success from the requested values.

Roll out in order: merge this overlay and verify repo-cache's revision and
role file; deploy the Porta CLI upgrade and native-child stop handling with
delegation disabled; then merge the Berek opt-in and test in a fresh sandbox.
Keep merge, file uptake and a successful live delegation separate. Roll back
by disabling `[agents].enabled` in Berek and verifying a fresh sandbox before
reverting the CLI or removing the role. Already-running children require the
native interruption path.

After approval to test live, use a fresh Pixi session and a disposable page
fixture with accessible desktop/mobile screenshots. Ask Pixi to use
`design_partner` for one bounded clarity review, apply one useful change, and
verify the rendered result. Record the parent session, actual child role/model/
effort and completion, the change, and one Pixi recap on the issue. The child
must report Astra/high whatever the spawn asked for. Separately stop a
sleep-only helper and verify its turn stops before Pixi finishes the request.
Do not infer rollout from the image tag, role file or a successful local probe.

## Tests

For a real local model probe, configure an isolated Codex home with the role
above and existing authorized model access, then run:

```sh
python3 scripts/verify-native-design --workspace /tmp/design-fixture \
  --prompt /tmp/design-brief.txt --receipt /tmp/design-receipt.json
```

This is an explicit, metered test; it is not run by the unit suite. Use only a
disposable fixture and a brief that prohibits publishing/external messages.
The receipt verifies a completed parent, a completed native design child, and
actual child model/effort from local turn metadata. It does not by itself prove
design quality, image retrieval, browser checks or live Pixi delivery.

The probe validates the configured role against the bundled file and records
its SHA-256 before starting a metered run. Custom role contents require a
separately reviewed probe. The bundled role pins Astra/high, so `--child-model`
and `--child-effort` only change what the probe expects, not what Codex runs.
Metadata must belong to the requested thread and turn. This probe creates
fresh threads and requires one ordinary JSONL rollout per thread; missing,
ambiguous, reverted or compressed rollouts fail explicitly. It does not pick
an arbitrary newest file or claim support for resumed/reverted histories.

`--timeout` bounds the whole protocol run, including readback. On failure,
the receipt contains the last stage, observed metadata and a non-success
status; it must not be used as successful acceptance evidence. The CLI exits
nonzero with a stage-specific error. App-server shutdown has a separate
bounded terminate/kill fallback. This standalone probe does not guarantee
cleanup of detached tool processes; use a disposable container when testing
uncooperative tools. Live sandbox cleanup is verified through Porta's harness.

```sh
uv run --with pytest --with openai python -m pytest workflows/tests tests
```

`tests/` covers the skill scripts; `workflows/tests` covers the workflows.
The Impeccable distribution tests require Node (already in the sandbox image)
and run without package installation or version-check requests. They verify
relocated context loading, a real detector finding, and the distribution hashes.

Deployed by the repo-cache: this repo is a `visibility: public` overlays
source in `berek/apps/berek/values.yaml`, which places its clone under
`repos/public` so **every** sandbox principal — including the public-access
thread principals pult-delegated jobs run as — receives the overlay. That
placement is the whole reason this repo is separate from the platform repo:
nothing here is sensitive, while the platform repo must stay private-placed.

The repo itself stays GitHub-private; the repo-cache reads it with the
`REPO_CACHE_GITHUB_TOKEN` fine-grained PAT, so this repo must be on that
token's repository list.

## Workflows

The Centaur workflow host recursively discovers Python files below the
configured workflow directory. A runnable module exports a string
`WORKFLOW_NAME` and an async `handler(params, ctx)`. The four Műhely modules
also set `WORKFLOW_PRINCIPAL = True`, which gives each one its derived
`workflow-<slug>` principal. `workflows/muhely_small_tasks.py` has no workflow
name, so discovery ignores it while the runnable modules import it as their
shared helper. Before importing a file, the host skips filenames starting
with `_` and files without a top-level string `WORKFLOW_NAME`. That makes
`workflows/tests` safe under the recursive scan: support files start with `_`,
and test modules do not declare workflow names. The four Műhely workflows
are on-demand; none declares a webhook or schedule. `mi_issue_forge` is the
exception: it declares both (see below). It keeps every one of its files in
the folder `workflows/mi_issue_forge/`: the entry `workflow.py` declares the
name, and the helper modules next to it have no `WORKFLOW_NAME`, so discovery
ignores them. The host puts `workflows/` on `sys.path`, so the entry imports
the helpers as `mi_issue_forge.<name>`.

The available workflow names are:

- `muhely_transcript_cleanup`
- `muhely_recording_title`
- `muhely_recording_summary`
- `muhely_thread_title`

Each request uses contract version 1 and includes an `origin` object for
attribution:

```json
{
  "version": 1,
  "origin": {
    "app": "clips | plan | factory | pult",
    "resource": "<app>:<kind>:<id> | null",
    "requester": "user-<auth_user_id> | null",
    "owner_context": "team-<id> | user-<id> | null"
  },
  "transcript": "non-empty text, at most 200000 characters",
  "context": "optional rendered context",
  "language": "hu | en | null"
}
```

Thread-title requests replace `transcript`, `context`, and `language` with a
non-empty `message` of at most 500 characters. The four result shapes are:

- cleanup: `version`, `task: "cleanup"`, `cleanedText`, `model`, and `usage`
- title: `version`, `task: "title"`, `title` (at most 80 characters), `model`,
  and `usage`
- summary: `version`, `task: "summary"`, `summaryMd`, `bullets`,
  `actionItems`, `model`, and `usage`
- thread title: `version`, `task: "thread_title"`, `title` (normally 3–6
  words; longer output is trimmed to 6 and shorter output is accepted),
  `model`, and `usage`

`usage` contains integer `input_tokens` and `output_tokens`. Summary bullets
contain `text`; action items contain `text` and may contain `assigneeEmail`
and `dueDate`, which is accepted only in `YYYY-MM-DD` form. Provider errors
and invalid inputs raise so the workflow run is marked failed.

The default model is `gpt-5.6-luna`. Override it for all four workflows with
`MUHELY_SMALL_TASKS_MODEL`. The client reads its normal OpenAI environment;
the workflow code does not read or log credentials and does not set a custom
base URL.

### mi_issue_forge

`mi_issue_forge` (stage 1 of the issue forge) takes the Triage issues of the `TEAMS` teams (BER and MIM)
from "new" to "awaiting approval": it sets the single `pixi-flow` label, posts Pixi's
elaborate and review prompts, and reads Pixi's replies from the Linear agent
sessions (the status and the kind of the terminal activity) and, for a finished
answer, the exact text from Porta's execution-result route. The state machine is the spec package's `docs/02-allapotgep.md`
(transitions 1-14 and case 13).

- It declares `SCHEDULE` (every 600 seconds) and one Linear `WEBHOOKS` entry
  (slug `mi-issue-forge`, HMAC secret `MI_ISSUE_FORGE_LINEAR_WEBHOOK_SECRET`).
  Only the schedule round writes. The webhook run only stops a running Pixi
  session through Porta's interrupt route when a person takes the issue over,
  and it skips a webhook older than `WEBHOOK_MAX_AGE_SECONDS` (600) or dated
  before the program's latest prompt, so a replayed event cannot stop a newer session.
  Every skipped replay-guard case is logged as `mi_issue_forge_webhook_skipped`
  with its reason (`stale_webhook`, `future_webhook`, `no_webhook_timestamp`,
  `no_event_time`, `event_before_prompt`) and, where known, `age_s`.
  Every webhook run on an allowed issue of a configured team first logs one
  `mi_issue_forge_webhook_event` with the structure of the body (ids, key names,
  raw timestamps; never text values), so the real Linear body shape can be read.
- It first shipped **off**: `ENABLED = False` (the handler returns at once; the platform
  has no such switch, and a webhook registers as soon as the file syncs) and
  `SCHEDULE["enabled"] = False`. The values that depend on open decisions are
  module constants marked `# DECISION Qn:` on their line. `DRY_RUN = True` makes
  a round read and decide but write nothing.
- The prototype probes (2026-10-18 to 19) ran it **on** and writing
  (`DRY_RUN = False`) with a 180 s schedule, limited by `ONLY_ISSUE_IDS` to
  BER-964 (after a dry-run start on BER-963). For the BER-974 launch it is
  **on** for the BER and MIM teams with a 600 s schedule and `DRY_RUN = False`:
  it is live and writing from the first round, because the live probes already
  proved the writing path. Setting `DRY_RUN = True` would make a round log
  `mi_issue_forge_would_write` instead of writing.
  `DRY_RUN` does not gate the webhook run: a person's takeover can still
  interrupt a running session under a program prompt.
- `ONLY_ISSUE_IDS` is the probe limit: while it holds Linear issue ids (shipped:
  `None`, no limit), the schedule round and the webhook run read,
  write, chain and interrupt only those issues, and the round logs
  `only_issues`. `None` means every issue of `TEAMS` is handled.
- Prompts are byte copies of the spec package in
  `workflows/mi_issue_forge/data/` (no `.py` file in it). They are read at run
  time, and the round logs a sha256 per file. `data/.gitattributes` keeps them
  byte-exact.
- `GUIDES_REPOS` (BER-980 D-96, temporary) lists repositories as `owner/name`, shipped
  with one entry. For a repository on the list the prompts point the agent at the
  repository's own `.agents/guides/HOW_TO_DEVELOP.md`, `HOW_TO_REVIEW.md` and
  `HOW_TO_TEST.md`, and local verification as `HOW_TO_TEST.md` says replaces the preview
  (the reply's `Preview` value is `None: verified locally as HOW_TO_TEST says`); in the implement
  and fix prompts a missing `HOW_TO_TEST.md` or an app that does not start is a `Needs human`,
  and in stage 1 a Bug's reproduction is written as `Not reproduced: HOW_TO_TEST.md missing`. The program never checks that
  the files exist. The repository is read from the pull request (stages 2 review and fix)
  or, before there is one, from the `- Repository:` / `- Repó:` line of the saved
  description. The stage-1 first elaboration cannot know it, so while the list is not
  empty it gets a conditional sentence; the description review gets the direct sentence for
  a listed repository, nothing for another one, and the conditional sentence when the line
  cannot be read. An empty list, or any other repository, gets the prompts byte for byte
  as before. A bad entry (not `owner/name`) fails the configuration.
  The code-review prompt of a listed repository (BER-980) makes the reviewer put the whole
  `.agents/guides` folder back as it is on the pull request's base branch. It first checks
  that the base branch has the folder (`git ls-tree -d origin/<base branch> .agents/guides`
  must print a line, otherwise `Needs human`: `git restore` exits 0 and silently deletes the
  folder when the base branch lacks it), then runs
  `git restore --source=origin/<base branch> --staged --worktree .agents/guides` (a restore
  without overlay: files the pull request added to the folder are removed too; a failed
  restore also stops with `Needs human`, so the reviewer is never left on the pull request's
  copy) before any
  subagent reads or runs a file in it, because the HOW_TO files may point to other files and
  scripts in the folder that would otherwise come from the pull request's own checkout. The
  restore is not a change to the pull request and is not committed. It leaves the pull request's
  commits as they are, so every subagent reads the diff from the commits
  (`git diff origin/<base branch>...HEAD`): the pull request's own changes to the folder stay in
  it and are reviewed like any other change (a working-tree diff would hide them after the
  restore). At the end, whatever the verdict, the reviewer puts the pull request's copy back
  (`git restore --source=HEAD --staged --worktree .agents/guides`). Known limit: files
  outside `.agents/guides` that the guide's scripts call (package scripts, build entry points)
  still come from the pull request, as any code under review does; and the repository's own
  checks a subagent runs see the base branch's guides while the restore is in place.
  If the base branch has no `.agents/guides` (or the restore fails), the review replies
  `Needs human` and the issue gets `pixi-needs-human` with the program's comment
  (`E12_NEEDS_HUMAN`). What the person does then,
  step by step: a pull request in a listed repository whose base branch is not `main` (for
  example a release branch) and has no `.agents/guides` stops this way; (1) read the review in
  its session on the issue (its Blocked by line names the missing folder); (2) point the
  pull request at a base branch that has the folder and go on with (3)-(4); or, to review it
  by hand, remove `pixi-execute` instead (removing `pixi-needs-human` would start the same
  review again); (3) write a new comment on the issue (not a reply in Pixi's thread) saying
  what you did; (4) remove `pixi-needs-human` last: 5 minutes after the last change the review
  runs again, and its prompt carries your comment and what the reviewer was blocked by.
- The status of an issue (stage 2) moves only forward, by the owner's rule: `STATUS_STATE_NAMES` in
  `workflows/mi_issue_forge/workflow.py` gives a state name for each of three events, shipped as start `In Progress`, review
  `In Review` and merge `Done`. The program looks for a state with exactly that name in the issue's own team (the
  states come from the round's team read; Linear's Git automation rules are not used). When the implement prompt is posted
  the issue goes to the start state, when the review prompt is posted to the review state (straight from Todo too), and when
  the program's own automatic merge went through (only with `AUTO_MERGE` on) to the merge state. The position of an issue
  is the latest event whose state it is in; the program moves only to a later event, never back. It leaves Triage, Backlog,
  Canceled, Duplicate and every completed state alone; a started state no event names (`Ongoing`, `Wait / Blocked`) counts as before start,
  like Todo, so the next event moves it. Start and review move only to a started-type state, merge only to a completed-type state.
  A failed write never stops the round: it is logged as `mi_issue_forge_exec_state_forward_failed` and the next event tries
  again. Every move is logged as `mi_issue_forge_exec_state_forward`; a stay that a person may want to know about as
  `mi_issue_forge_exec_state_forward_none` with `why` `no_state` (the team has no state of that name; `found` lists the team's
  state names), or `wrong_target_type`. What the person does, with a real case: a person moves the
  issue from In Review back to In Progress to ask for more work. The program does not move it again for the fix prompt
  (no event); at the next review prompt it moves the issue to In Review again. If a team lacks a state of the set name
  (for example a team without `In Review`), the log says `why=no_state` and the issue stays where it is: either create the
  state in that team's workflow settings in Linear or change the name in `STATUS_STATE_NAMES`.
- Credentials are never in code. The program writes everything as its own Linear
  app (labels, prompts and its own comments), with the Console's oauth_token
  inject on `api.linear.app`; Linearbot then opens Pixi's agent session on the
  app's prompt comment. No personal Linear key is used. The app user
  (`PROGRAM_ACTOR_IDS`) is the only author of program prompts. Porta's interrupt
  route and its execution-result route are called by their full DNS name (`PORTA_API_BASE_URL`) and take
  `MI_ISSUE_FORGE_PORTA_KEY` as a bearer placeholder. When Porta cannot give a finished answer, the issue is
  skipped for that round (log event `mi_issue_forge_porta_unavailable`) and read again in the next one.
- A prompt whose comment still has no agent session 15 minutes after it was
  written (`NO_SESSION_ERROR_AFTER_SECONDS = 900`) is a technical error: the
  program reposts it, and after `MAX_RUNS_PER_STEP` errors it hands the step to
  a person. A younger prompt without a session waits; a running session has no
  timeout. If the real session appears between the snapshot and the write, the
  repost (and the third-error hand-over) is skipped as `late_session_skip`, and
  the next round waits for that session.
- Every schedule round first reads `viewer { id }` through the injected app
  credential, before any write (dry runs included). If the id is not in
  `PROGRAM_ACTOR_IDS`, or the query fails, the round writes nothing and returns
  `{"error": "identity_mismatch"}`. The result is never cached. If a prompt still
  comes out under another author (`prompt_author_mismatch`), the round halts:
  every further write in it is refused (`round_halted`) and a person must look.
- At row 3 (Pixi answered with a `Type`) the program also removes the team's
  conflicting type labels (`Bug`, `Feature`, `Improvement`; Research removes all
  three) in the same label update as its own labels. They are matched by exact
  name, the workspace and the team label alike, and the program never adds one.
  These removals are not read as a human takeover.
- Pixi's reply, in all five formats (elaboration, description review, implement, pull request review, fix), is one fenced
  `json` block at the end of the reply, with nothing after it; the program reads the last such block. Each prompt names the
  keys of its format, and the reply to a prompt is read with the reader that prompt asked for: a prompt posted before this
  format (it does not say "as one json block at the end of the reply") still has its reply read by the old line reader,
  so a run that is open across the upgrade finishes under the format it was asked in. In stage 2 a reply that cannot be read goes
  back to Pixi with the exact problem, as before; in stage 1 it stops the issue at once (`R11_UNREADABLE`), with no retry.
- The module never raises: an error comes back as `{"error": ...}` so the
  platform does not retry the run five times at once. The next round is the retry.
- Layout: the entry is `workflows/mi_issue_forge/workflow.py` (constants,
  `SCHEDULE`, `WEBHOOKS`, `handler`). Next to it are `config.py`, `prompts.py`
  (assembly, reply parser, comment texts), `clients.py` (Linear and Porta clients
  over a `Transport` protocol), `logic.py` (pure decisions) and `run.py` (rounds
  and webhook). Tests are in `workflows/tests/mi_issue_forge/`, with the fakes
  in `_mi_issue_forge_fakes.py` and the probe payloads in `fixtures/`.

Run the network-free workflow tests with:

```sh
uv run --with pytest --with openai python -m pytest workflows/tests
```
