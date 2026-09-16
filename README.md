# mimukodik-overlay

The home of the berek development practices: the pixi persona every sandbox
runs with, and the skills every sandbox and every desktop harness load. One
copy, referenced by the repositories, never vendored.

- `services/sandbox/SYSTEM_PROMPT.md` — appended to every sandbox's base
  prompt via `CENTAUR_OVERLAY_DIR`. Sections: identity, workspace, the cobold
  workshop loop, the PR workflow, the porta rollout rule.
- `.agents/skills/` — copied into every sandbox workspace by the tool-shim
  installer (`.claude/skills` in the workspace is a symlink to it):
  - `berek-delivery` — the drill for a change to any mimukodik repository:
    clone with `git-branch`, read the repository's guide, run its checks
    (`references/checks.md`), one conventional commit, one PR per repository
    through `scripts/pr-open`, report in the thread.
  - `portal-delivery` — assignment-first Portal/Dhamma execution with explicit
    exploratory/upstream stages, canonical GitHub outcomes, mirror progress,
    human review and authenticated Pixi PR authorship.
  - `git-commit` — the commit shape (conventional type, 50/72, why-first
    body, ticket id). Canonical copy; muhely's copy points here.
  - `cobold-delivery` — the Cobold vs Hero workshop loop.
  - `docmost-authoring` — issue-linked Work plans and design discussions;
    reciprocal links, safe updates and a direct handoff to the requester.
  - `issue-to-records` — delegation readiness, executable issue refinement
    and selective curation of high-signal, lasting knowledge; no automatic
    ADR or architecture edit.
  - `execution-retro` — evidence-backed review of a defined execution cohort,
    separating inherited work, substantive findings and avoidable rework.
  - `bounded-research` — decision-focused investigation with bounded sources,
    delegation, primary-source verification and stopping conditions.

Rules that hold on every turn live in the persona; procedures live in the
skills; anything that can be a script is one (`pr-open` composes the PR body
and refuses a branch without the issue identifier).

Linear is the entrypoint for execution, reviews, recaps and proof. Agents
follow its document links through Docs MCP. Work holds plans and substantial
design discussion, linked back to the issue; Records holds curated durable
knowledge. Plans may be created when needed and are surfaced for discussion.
The [Work guide](https://docs.mimukodik.hu/s/work/p/FXKiJaLEqD) describes the
human-facing convention; skills contain the agent procedures.

## On a desktop

One checkout per machine, linked into the harnesses' user-level skill
directories:

```sh
scripts/link-skills            # ~/.agents/skills, ~/.claude/skills, ~/.codex/skills
scripts/link-skills --update   # fast-forward first (clean checkout on main)
scripts/link-skills --unlink   # remove only the links this script made
```

Repositories carry no copy: one pointer line in each repository's
`AGENTS.md` (read by Codex) and `CLAUDE.md` (read by Claude Code) names the
`berek-delivery` skill as the drill for changes. Both local Codex and Claude
use these linked skills; Pixi sandboxes receive the same skill files.
`issue-to-records` prepares the handoff; the delivery skills check it against
the checkout before implementation. The sandbox persona routes to those
procedures, so their details are not duplicated in local agent prompts.

After merge, refresh the desktop checkout with `scripts/link-skills --update`
and verify repo-cache uptake for new sandboxes. Both track `main`, but an
existing session may retain already-loaded instructions; matching source
files alone does not prove that session reloaded them. Use a fresh session
when verifying changed guidance.

## Execution defaults

The shared [efficient execution policy](.agents/skills/berek-delivery/references/efficient-execution.md)
is dual-mode: the same roles in Codex (Sol / medium coordination,
implementation and review, Luna lookups, Astra escalation) and in Claude
Code (Sonnet, Haiku lookups, Opus review, Fable escalation), with the
harness primitives named per column. All three delivery skills and the
sandbox persona route to that one policy. This is agent guidance, not a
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

## Tests

```sh
uv run --with pytest --with openai python -m pytest workflows/tests tests
```

`tests/` covers the skill scripts; `workflows/tests` covers the workflows.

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
and test modules do not declare workflow names. All four workflows are
on-demand; none declares a webhook or schedule.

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

Run the network-free workflow tests with:

```sh
uv run --with pytest --with openai python -m pytest workflows/tests
```
