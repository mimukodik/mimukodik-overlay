# Checks per repository

What each repository can prove from a sandbox without a cluster or docker.
Measured on 2026-09-04 in a sandbox with 4 CPU / 8Gi (PX-655). Run the
repository's own guide first if it says otherwise; this list is the fallback,
not a replacement.

## porta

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

Measured on 2026-09-16 on a desktop checkout (BER-153, agent-native PR #67).
Prefix every command with `bash scripts/with-node.sh`, the checked runtime
entry point (Node 22, pnpm 10).

- `pnpm install --frozen-lockfile`
- `pnpm lint` before the first push: `pnpm fmt:check`, `pnpm oxlint` over the
  whole tree, then `pnpm typecheck`. CI's "Lint & format" job checks the full
  tree; a narrow oxlint config over the new files is not the gate (the first
  BER-153 CI run failed on five unused symbols a scripts-only lint had passed).
- `pnpm guards`: the security guards CI runs
- `pnpm test:fast` for the fast lanes, `pnpm test` for the full suites,
  `pnpm build` for the workspace build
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

- `uv run --with pytest --with openai python -m pytest workflows/tests tests`

## legroom

- `mise trust` in a fresh worktree, then `mise install` and the steps in its
  `ci.yml` (unmeasured); the git hooks run taplo, cargo fmt and typos

## cobold-vs-hero

- `mise run ci`, `mise run verify`, `mise run contracts:check`; the
  cobold-delivery skill owns the rest
