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
entry point (Node 22, pnpm 10). Run them in this order. The times and peak
memory are from a 4-CPU sandbox-shaped pod replaying a Plan change (BER-906,
2026-10-10); in a sandbox each heavy command takes a memory lease sized from
these peaks (BER-907).

- `pnpm install --frozen-lockfile`: 75 s, 4.3 GiB (its postinstall runs tsc)
- the gate before the first push:
  - `pnpm check:changed`, where the checkout has it. It runs the lint,
    typecheck and guards CI selects for the branch, one at a time, through
    CI's own classifier. For a Plan change its typecheck takes 17 s and
    2.1 GiB.
  - Otherwise `pnpm lint` (81 s, 4.4 GiB; tsgolint alone reaches 3.6 GB),
    then `pnpm guards` (47 s, 2.6 GiB). Prefix `pnpm lint` with
    `TYPECHECK_WORKSPACE_CONCURRENCY=2` until the checkout's
    `scripts/workspace-run.ts` sizes concurrency by memory.
  - A narrow oxlint config over the new files is not the gate: the first
    BER-153 CI run failed on five unused symbols a scripts-only lint had
    passed.
- the suites of the packages you touched, or `pnpm test:fast`. Plan's whole
  suite takes about 9 minutes at 2.2 GiB.
- a dev server for browser checks: Plan's reaches 4.2 GiB. It holds its lease
  while it runs; stop it and the browser when you are done.
- `pnpm test` for the full suites, `pnpm build` for the workspace build
- PostgreSQL-backed suites (authority, the shared resource model) need a
  disposable database you own on a free port; set that suite's
  `*_TEST_DATABASE_URL` on the command only and stop the database after.
  Nothing here reaches the live installation.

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
