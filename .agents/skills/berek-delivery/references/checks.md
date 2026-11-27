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
3. `pr-open` runs `ci:fill` in the repository root before its one push,
   including on `--update`, when root `package.json` defines it, only inside a
   sandbox pod (`KUBERNETES_SERVICE_HOST` is present). It uses the root
   `packageManager` to choose `pnpm ci:fill` or `bun run ci:fill`, defaulting
   to pnpm when the declaration is absent. On a laptop it skips fill and
   leaves every Turbo task to CI.
   - Fill plans the branch against its merge base with `origin/main`, as CI's
     pull-request event does. It runs Turbo over CI's task list,
     replaying shared-cache hits and filling misses with remote write.
   - **`pr-open`'s fill is the only fill.** Do not run the fill script yourself
     beforehand: a second fill of the same head replays hits only for cacheable
     tasks, so any task fill runs that declares `cache: false` costs its full
     time again. Measured on agent-native on 2026-11-09, where that was one
     task, `@agent-native/core#test:audited`: a repeat fill of an unchanged head
     cost **about 22 CPU-minutes**, and two runs that filled before `pr-open`
     repeated roughly 45 CPU-minutes between them. Counting `cache: false` in
     `turbo.json` does not give you that set - most of those tasks are not in a
     fill at all, the root guards among them, because `pnpm guards` runs them
     outside Turbo.
   - It needs the sandbox's `TURBO_API`, `TURBO_TEAM` and `TURBO_TOKEN`
     (names only), a real install, and the branch committed: the plan names
     `HEAD`, and fill refuses a checkout that differs from it. Never run it
     from a laptop against the shared cache.
   - Fill is heavy work (browser tests, PostgreSQL) under the sandbox's
     memory leases; budget for it before publication.
   - `pr-open` streams fill output unchanged. On a non-zero exit it prints
     the last 40 output lines unchanged and publishes with a **Fill failures** list
     in Verification: each failed Turbo task id and its error line, or
     `ci:fill` and its last output line if no Turbo summary printed.
     CI runs the cache misses. Publication stops if the checkout head differs,
     the declared manager is unsupported, its executable is missing, or
     `package.json` is unreadable.
   - On success or failure, `pr-open` copies the comma-separated `Left to CI:`
     jobs (`none` means no jobs) into the body, merging without duplicates with
     the implementer's Left-to-CI file. Job names are not checked against a
     fixed list: it includes selected jobs the fill does not cover yet.
     If a failed fill prints no such line, it adds
     `every Turbo task (fill failed)`.
   - `--dry-run` previews the body without running fill. There is no fill
     skip flag; sandbox publication always fills when the script exists.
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
  `mimukodik/legroom`’s `.github/workflows/ci.yml` (unmeasured); the git hooks run taplo, cargo fmt and typos
