# centaur-overlay

The pixi delivery-agent overlay for the berek centaur plane: persona system
prompt plus workspace skills, in the conventional centaur overlay layout.

- `services/sandbox/SYSTEM_PROMPT.md` — appended to every sandbox's base
  prompt via `CENTAUR_OVERLAY_DIR`.
- `.agents/skills/` — copied into every sandbox workspace by the tool-shim
  installer.
- `tools/` — installed as sandbox CLIs; credential declarations are resolved by
  iron-proxy and never expose the worker credential to the sandbox.

The delivery pack contains `git-commit`, `delivery-drill`, `recap`, and
`porta-fork`. `scripts/sync-git-commit-skill` checks the vendored git guidance
against its canonical Műhely copy and accepts `--write` to refresh it.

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
