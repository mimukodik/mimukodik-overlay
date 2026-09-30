---
name: project-mibolt
description: >-
  MiBolt project context: repository, skill hand-offs, tools and verification.
  Use at the start of MiBolt or mi-bolt work, including BOLT planning,
  implementation, review and demo preparation.
---

# MiBolt project context

MiBolt is a demo webshop in `mimukodik/mi-bolt`: an Angular storefront,
admin and demo-payment app, a Spring Boot commerce service, and a shared
OpenAPI contract. Use this guide to select the working context, then load
only the area skills the task needs. `berek-delivery` owns implementation
and PR delivery; `app-plan-design` owns plans and recaps in the Plan app.

## Establish the working context

1. Read the request, the issue and its linked plan. Match the actual product
   and repository; a BOLT label or an existing checkout alone is not enough.
   If the task names another repository, resolve that scope rather than
   silently redirecting it to MiBolt.
2. When source inspection or editing is needed, obtain an authorized
   `mimukodik/mi-bolt` checkout. In a sandbox use the `git-branch` procedure
   in `berek-delivery` and work in its printed path. On a desktop use the
   intended checkout or worktree. Record its path and commit, read its root
   `README.md`, and any applicable `AGENTS.md` or `CLAUDE.md` that exists.
3. Read the selected skills from that checkout's `.agents/skills/` when
   present. Otherwise use the installed `mibolt-*` snapshot, whose
   `UPSTREAM.json` records the source commit; check its guidance against the
   actual checkout. Keep a skill's scripts and references beside its
   `SKILL.md`. Code-specific corrections belong in `mi-bolt`, followed by
   an unchanged snapshot refresh in the overlay.

Read repository instructions and skill files explicitly. A shell `cd` or a
clone does not make the neutral Porta harness discover that repository's
instructions or activate its `.codex/config.toml` or `.mcp.json`.
This project guide grants no repository or service access.

## Select the relevant skills

Each name below resolves to `.agents/skills/<name>/SKILL.md` in the selected
checkout, or to the installed sibling skill as described above. Commands
operate on the MiBolt checkout, not the overlay or neutral workspace; follow
each skill's explicit cwd rules for its bundled scripts.

| Task | Read |
|---|---|
| Unfamiliar area, product orientation or a question spanning areas | `mibolt-project-map` |
| Storefront, checkout, payment app or shop mocks | `mibolt-shop-frontend` |
| Admin screens, product editing or admin mocks | `mibolt-admin-frontend` |
| Commerce endpoints, business rules or persistence | `mibolt-commerce-backend` |
| Contract, generated clients, shared API code or catalogue data | `mibolt-cross-package-changes` |
| Frontend or backend code conventions | `mibolt-frontend-code-standards` or `mibolt-backend-code-standards` |
| Setup, mise tasks, run modes, containers, CI or deployment wiring | `mibolt-workspace-ops` |
| Check selection, failing tests or delivery evidence | `mibolt-verification` |

For a feature spanning the API and UI, coordinate contract and generation
first, backend implementation next, then every affected frontend consumer.
The cross-package skill owns that procedure. Keep one task and its shared
acceptance criteria across those steps. Playwright specs have their own
configuration and fixtures under `frontend/`; consult
`frontend/playwright.config.ts`, `frontend/e2e/` and `frontend/specs/`.

## Check tools before relying on them

Use the capabilities actually available to this requester and session.
Keep hosted MCP registration and credentials in the platform configuration.

| Capability | Readiness check |
|---|---|
| Plan documents | Discover the Plan MCP and verify the requested personal/team context with a read before writing. Use `app-plan-design`. |
| Linear and GitHub | Use the platform-granted tools for the actual issue and repository; another account's connected app is not a credential fallback. |
| Angular MCP | Verify its workspace/root points at this checkout and make a read-only call. A registered server is not proof it works. |
| Browser or Playwright | Verify an available browser/tool can reach the chosen app or preview. Test configuration and any app-start requirements come from the checkout. |
| Spring Tools MCP, when needed | Check the checkout's installer/configuration and Java/JAR prerequisites before relying on it. It is not required for every backend task. |
| Containers and PostgreSQL | `docker info` must reach a daemon. A Pixi sandbox has the Docker CLI but no daemon, no Compose and no PostgreSQL server, so `mise run db`, `backend`, `backend:docker`, `dev`, `dev:docker` and `stack` cannot start there. |

Repository MCP files describe local setup, not permission to import arbitrary
servers into Porta. If a needed MCP is unavailable, use a repository command
only when it satisfies the same check; otherwise report the specific missing
capability. Do not silently replace a browser check with a build or move a
Plan document to another service.

## Verify and hand off

Use `mise tasks --all` from the checkout to discover current commands, then
`mibolt-verification` to choose checks and prerequisites. The root README and
`mibolt-workspace-ops` distinguish mock-backed UI development from a complete
backend-backed run; use the mode the task needs. Report a broken setup task
as a failure, not as a completed setup.

In a Pixi sandbox only the mock-backed modes run (`mise run storefront`,
`admin`, `payment`, `frontend`), along with the backend's own tests, which
use H2. Make a backend-backed browser pass on the pull request's preview,
which the `bolt-preview` label enables (`deploy/candidate/README.md` in the
checkout). Everything started in the sandbox shares one memory limit, and
reaching it kills the session: a dev server holds about 1 GiB, `ng lint`
1.5 GiB, a test run with its workers more than 1 GiB and a browser 0.5 GiB.
Serve only the apps the pass needs, never start a second instance of a
running server or browser, and stop every server and the browser before a
gate. Run gates one after another. `mise run verify` does so by itself
once the checkout has mi-bolt #406; on an older checkout, where it starts
up to eight checks at once, run it as `MISE_JOBS=1 mise run verify`.

Before handing off a demo change, retain the checkout revision, selected
skill source, check results, PR/preview links and any unverified steps.
Validate changed user-visible behavior in a real browser against the intended
backend or mock mode. A successful overlay test or skill refresh does not
prove a fresh Pixi session selected this guide or completed the demo.
