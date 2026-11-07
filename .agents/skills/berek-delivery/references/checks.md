# Checks per repository

What each repository can prove from a sandbox without a cluster or docker.
Measured on 2026-09-04 in a sandbox with 4 CPU / 8Gi (PX-655), unless a
section says otherwise. Run the
repository's own guide first if it says otherwise; this list is the fallback,
not a replacement.

## porta

- Porta regularly merges its Centaur upstream (the `upstream` remote): the
  engineering principles guide the code we add, not the upstream code we keep.
- `pnpm install --frozen-lockfile`
- per changed service: `bun run check:types` and `bun test test`
- in `crates/harness-server`: `cargo fmt --check`, `cargo clippy`, `cargo test`
- sandbox image code: `python3 -m unittest discover -s services/sandbox -p 'test_*.py'`
- git hooks: `bash services/sandbox/test-git-hooks.sh`
- `cargo check -p centaur-api-server` works (about two minutes); api-rs tests
  and the console tests need a database and cannot run here.

## muhely

- `pnpm install --frozen-lockfile`
- `pnpm typecheck` (prints an apps/clips production-database warning and passes)
- `pnpm build:plan`, `pnpm build:clips` or `pnpm build:factory` for the app
  you changed (the doctor gate runs inside)
- root `pnpm build` needs docker: cannot run here
- `pnpm lint` is red on `main` today (a YAML file); report, do not fix

## agent-native

Prefix every command with `bash scripts/with-node.sh`, the checked runtime
entry point. On main 474b449f26 (2026-11-07) it runs Node 26.13 from
`.node-version`, with pnpm 12.17 from `packageManager`.

CI's tests run as Turbo tasks with a shared remote cache, so the sandbox runs
each of them once and CI replays the result (`cheapest-work-is-work-not-done`).
Don't run `pnpm test:fast`, `pnpm test`, `pnpm build` or the whole-tree
`pnpm lint` yourself: fill runs the cached tasks, and CI runs the rest once.

1. `pnpm install --frozen-lockfile` (its postinstall builds the workspace
   packages; 75 s and 4.3 GiB on 2026-10-10).
2. `pnpm check:changed`: the lint, typecheck and guards CI selects for the
   branch, scoped by CI's own classifier, one at a time. These are not cached
   tasks yet, so CI runs them again; they stay because they are cheap when
   scoped (a Plan change's typecheck took 17 s and 2.1 GiB) and save a red CI
   round. A narrow oxlint config over the new files is not this gate: the
   first BER-153 CI run failed on five unused symbols a scripts-only lint had
   passed.
3. The cached tasks, through fill:

   ```
   mkdir -p .tmp
   CI_BASE_SHA=$(git merge-base HEAD origin/main) CI_HEAD_SHA=$(git rev-parse HEAD) \
     bash scripts/with-node.sh node scripts/ci-plan.ts create > .tmp/fingerprint-plan.json
   bash scripts/with-node.sh node scripts/ci-fingerprint.ts fill --plan .tmp/fingerprint-plan.json
   ```

   - It plans the branch the way CI's pull-request event does (the merge
     base, not `origin/main`), then checks every registered task of the
     selected jobs against the shared cache. A hit is replayed and runs
     nothing. A miss runs that task's own Turbo command once with remote
     write, so CI replays it.
   - It needs the sandbox's `TURBO_API`, `TURBO_TEAM` and `TURBO_TOKEN` (the
     shared-cache proxy), a real install, and the branch committed: the plan
     names `HEAD`, and fill refuses a checkout that differs from it. Fill sets
     the modelled CI workflow env, the plan and its hash, the runtime and the
     cache-write settings itself; a task's own prerequisites, such as a
     database or a browser, it does not. Never run it from a laptop against
     the shared cache.
   - Output: `Left to CI: <jobs>` first, then the logs of any task it runs,
     then, only on success, `Fingerprint cache check` with one
     `<task id>: replayed` line per task (a task filled in this run prints
     `replayed` too). Exit 0 means every task hit or was filled. Any failure
     prints one named error, for example `TaskFailed: <task id>` or
     `CacheUnavailable: <task id>: …`, and exits 1 with no summary; a
     failure after a partial write still fails.
   - Fill stops at the first failure: the tasks after it are not attempted.
     After any exit 1, run the same command with `check` in place of `fill`.
     It runs nothing and prints each task as `replayed` or `run`; every `run`
     task is unfilled, so list its job as left to CI and name it in the PR as
     not verified here.
   - Plan E2E 2/3 and 3/3 need PostgreSQL and a browser, which a sandbox
     lacks, and fill does not skip them yet. A failure there is an environment
     exception only when the task's own log shows the missing prerequisite:
     the `PLAN_COMMENT_TEST_DATABASE_URL must name…` error, or Playwright's
     `Executable doesn't exist` error. Quote that line in the PR, list Plan
     E2E as left to CI, and don't retry it, set the variable or provision a
     database. A Plan task id alone is not that proof: an assertion, a build
     error, a cache or protocol error, or a `TaskFailed` without that line is
     a real failure.
   - Copy the `Left to CI:` jobs into the PR's Left-to-CI file, one per line
     (`none` means an empty file), with any job the `check` step added. On main
     474b449f26 the registry covers core tests 1/2 and 2/2 and Plan E2E 2/3
     and 3/3; the fast-test lanes, Toolkit stories, lint, typecheck, guards,
     build and scaffold join it as BER-1767, 1823, 1822 and 1821 land, with
     no change to this command.
4. Optionally, the suites of the packages you changed, when they are not in
   the registry yet and you need the answer before CI.
5. A dev server for browser checks: Plan's reaches 4.2 GiB. It holds its
   lease while it runs; stop it and the browser when you are done.

Never run in a sandbox: the PostgreSQL service smokes (shared-foundations,
workspace-smoke, core-integration, ssr-boot-smoke; no Postgres or Docker),
the Toolkit story baselines (they need the credentialed R2 runner), or any
`--force` or baseline-update mode. Those are left to CI. In a sandbox each
command that still executes heavy work takes a memory lease sized from these
peaks (BER-907); a fill with only hits takes none.

## berek

- from the repository root: `./ansible/scripts/run.sh -i inventory.yml site.yml --syntax-check`
- `(cd ansible && uvx ansible-lint@26.6.0)`
- `mise install && mise exec -- terraform fmt -check -recursive`
- `helm template` needs the porta chart at the pinned commit; skip unless
  you have it

## sites, compass

- `pnpm install` and `pnpm build` in the site directory you changed

## mimukodik-overlay

- `uv run --with pytest --with openai --with httpx python -m pytest workflows/tests tests`

## legroom

- `mise trust` in a fresh worktree, then `mise install` and the steps in its
  `ci.yml` (unmeasured); the git hooks run taplo, cargo fmt and typos
