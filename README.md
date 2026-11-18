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
- `services/sandbox/brief-format.md` — the canonical per-turn budget line and
  monitor contract; `run-stop-rules.md` includes the 30-minute push checkpoint.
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
    mi-skill-chrome-devtools-screencast **0.15.0**, MIT; `UPSTREAM.json` records
    provenance and per-file hashes.
  - `mibolt-admin-frontend`, `mibolt-backend-code-standards`,
    `mibolt-commerce-backend`, `mibolt-cross-package-changes`,
    `mibolt-frontend-code-standards`, `mibolt-project-map`,
    `mibolt-shop-frontend`, `mibolt-verification`, `mibolt-workspace-ops` —
    MiBolt project skills, pinned copy from `mimukodik/mi-bolt`
    `.agents/skills` at the commit recorded in each `UPSTREAM.json`.
  - `engineering-principles` — the engineering principles every mimukodik
    codebase is designed, written and reviewed by, with the reviewer's
    procedure. Generated from `source/principles.json`; the persona and
    `berek-delivery` point to it.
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

To update `engineering-principles`, edit
`.agents/skills/engineering-principles/source/principles.json` in a PR and
run its `scripts/sync-principles` to regenerate the references and the
SKILL.md index. For a removed principle, delete its entry; the script then
reports its reference file, which you delete too.
`tests/test_engineering_principles.py` fails on any drift. Do not hand-edit
the generated files.

The whole overlay is distributed to every sandbox receiving its public cache
source. Keep only installation-wide material here. Private repositories still
use the session's authorized checkout path and do not become additional shared
cache sources.

Rules that hold on every turn live in the persona; procedures live in the
skills; anything that can be a script is one (`pr-open` composes the PR body
and binds an accepting review to the published head).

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
selects the independent fresh-context reviewer by the implementer's provider:
Claude implementations get a Claude reviewer; Codex or Pixi implementations
get a Codex reviewer. The implementer owns review and fixes. The coordinator
adds no review by default, but may request another when risk and complexity
call for it. The delivery skills and sandbox persona use that policy. Verify
the actual model and available tools; prompt wording does not change runtime
settings. Apply the normal post-merge refresh above; existing sessions may
retain older guidance.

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
uv run --with pytest --with openai --with httpx python -m pytest workflows/tests tests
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
`WORKFLOW_NAME` and an async `handler(params, ctx)`. The five Műhely modules
also set `WORKFLOW_PRINCIPAL = True`, which gives each one its derived
`workflow-<slug>` principal. `workflows/muhely_small_tasks.py` has no workflow
name, so discovery ignores it while the runnable modules import it as their
shared helper. Before importing a file, the host skips filenames starting
with `_` and files without a top-level string `WORKFLOW_NAME`. That makes
`workflows/tests` safe under the recursive scan: support files start with `_`,
and test modules do not declare workflow names. The five Műhely workflows
are on-demand; none declares a webhook or schedule.

`mi_issue_forge` (`workflows/mi_issue_forge/workflow.py`) is the issue
forge: a Linear issue in Triage goes through plan, plan check, human plan
approval, Pixi's implementation, pull requests, CI, AI review, risk tiering,
optional human review and a merge commit. Its engine and setup live in
`workflows/mi_issue_forge/` (see its `README.md`); the forge receiver in porta starts
its runs.

The available workflow names are:

- `mi_issue_forge`
- `muhely_transcription`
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

### Recording transcription

`muhely_transcription` accepts version 1, `origin`, a non-empty `recordingId`
(up to 500 characters), nullable ISO language hint, and
`media: {url, expiresAt, contentType}`. The media URL must be HTTPS without
userinfo or a fragment; `expiresAt` is a future timezone-qualified ISO date,
and `contentType` is audio or video. Clips supplies a short-lived signed URL
for one stored recording object. The worker downloads that object once, without
redirects or forwarded authorization headers. The URL is never passed to the
speech provider or included in workflow logs/results/failure messages.

The worker requires `ffmpeg` and the normal `OPENAI_API_KEY` environment used
by the sibling workflows. It makes `whisper-1` audio transcription requests
with `verbose_json`, passing the language hint only when supplied. It uses no
Files, file deletion, or fine-tuning API. The client uses normal environment
routing and disables SDK retries; each audio chunk gets one speech request.

Media is limited to 512 MiB and 15 minutes of audio. Local ffmpeg extraction
accepts common audio/video containers, disables network protocols, and produces
mono 16 kHz WAV chunks of at most five minutes (under 25,000,000 bytes).
Fixed 300-second cuts can split a spoken word at a chunk boundary, with at most
two boundaries per recording. This slice accepts that limit; silence-based cuts
and overlapping audio are outside its scope.
Temporary media and audio files are removed on success and failure. The total
run deadline is 540 seconds, including a 120-second download deadline,
120-second extraction deadline, and a 90-second deadline per speech request.
Fifteen minutes requires at most three chunks: their combined speech deadlines
plus download and extraction total 510 seconds, leaving 30 seconds within the
540-second consumer-facing budget. Longer recordings fail with
`TRANSCRIPTION_DURATION_EXCEEDED`; supporting longer meetings needs a separate
job/consumer deadline contract rather than silently truncating their audio.
The result is `{version: 1, language, fullText, segments}` with non-empty text
and finite millisecond `startMs`/`endMs` timings; chunks use recording-relative
offsets. Output is bounded to 200,000 text characters and 100,000 segments.

Failures raise `TranscriptionError` with a stable, sanitized code:
`TRANSCRIPTION_INVALID_INPUT`, `TRANSCRIPTION_MEDIA_EXPIRED`,
`TRANSCRIPTION_MEDIA_UNAVAILABLE`, `TRANSCRIPTION_MEDIA_TOO_LARGE`,
`TRANSCRIPTION_DURATION_EXCEEDED`, `TRANSCRIPTION_FFMPEG_UNAVAILABLE`,
`TRANSCRIPTION_AUDIO_INVALID`, `TRANSCRIPTION_CREDENTIAL_UNAVAILABLE`,
`TRANSCRIPTION_PROVIDER_FAILED`, `TRANSCRIPTION_RESPONSE_INVALID`,
`TRANSCRIPTION_PROCESSING_TIMEOUT`, or unexpected `TRANSCRIPTION_FAILED`. Raw dependency
exceptions, response bodies, and ffmpeg stderr are not propagated.

The repo-cache refresh supplies this module to the configured workflow directory.
Its existing name and `WORKFLOW_PRINCIPAL = True` derive the dedicated principal
`workflow-muhely-transcription`. The coordinator's read-only checks on 2026-11-18
found that its `infra/workflow-openai` credential grant is live, OpenAI-host
egress has been demonstrated by a sibling workflow, and infrastructure proxy
access logging omits URL queries. Greg approved the credential grant; these
operational findings come from the coordinator's checks. They are deployment
evidence, not repository-test results or proof of this worker's live operation. Signed-object R2 egress
remains unconfirmed pending the live slice, and ffmpeg is present in the image
source but unverified in the live workflow runtime. Repository tests mock
media/provider calls (with an optional local ffmpeg fixture) and do not establish
live access. Reverting this module's implementation is the rollback; no other
workflow's credential scope needs changing.
