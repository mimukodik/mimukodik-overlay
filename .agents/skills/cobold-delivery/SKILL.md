---
name: cobold-delivery
description: >-
  Work on the Cobold vs Hero workshop repo through the controlled delivery
  loop: orient, change, verify, and open a PR.
---

# Cobold Delivery

Use this skill for requests to modify, test, explain, or open a PR for
`mimukodik/cobold-vs-hero`, in a sandbox or local checkout. Keep explanation
and review requests read-only unless changes are also requested.

For implementation, use the shared [implementation preflight](../berek-delivery/SKILL.md#implementation-preflight)
before substantial edits, then follow this workshop's workflow and checks.
For preparing a delegation brief, use `issue-to-records`.

Read the shared [efficient execution defaults](../berek-delivery/references/efficient-execution.md)
once when starting or resuming work; retain this skill's acceptance and
permission boundaries.

## Workflow

1. Run `git-branch mimukodik/cobold-vs-hero <issue>-<slug>` and work in the
   printed writable path. If an issue-named writable clone already exists,
   confirm its branch and status before reusing it.
2. Read `docs/onboarding/README.md`, `ai-runbook/README.md`, and the closest
   component README before editing.
3. Identify the narrowest relevant checks from `mise tasks`.
4. Make the smallest coherent change that satisfies the request.
5. Run the relevant checks and capture exact command outcomes.
6. Commit intentional files on the issue-named branch, push, and open a PR
   with `gh pr create`.

## Verification Defaults

- Docs or prompt changes: `mise run contracts:check`
- Backend changes: `mise run be:test`
- BFF changes: `mise run bff:build`
- Frontend changes: `mise run fe:build`
- Cross-component changes: `mise run verify`
- API behavior with running services: `mise run api:smoke`
- UI behavior with running services: `mise run ui:smoke`

Do not claim deployment success from local checks. The GitHub preview workflow is
the deployment evidence for PRs.
