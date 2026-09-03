---
name: porta-fork
description: Preserve mimukodik/porta as a small, syncable private fork. Use for any change, upstream sync, conflict resolution, or PR in the porta repository.
---

# Porta Fork Conventions

- Read `AGENTS.md`, `UPSTREAM.md`, and the nearest component `AGENTS.md` before editing.
- Treat `.refs/centaur` as the read-only upstream reference. Compare behavior and files against it; never edit, commit, or delete anything below it.
- Keep fork-owned files and changes outside `.refs/centaur`. Prefer isolated additive files and narrow hooks so the carry remains easy to inspect and drop when upstream ships the equivalent.
- Fetch from the `upstream` remote only. Never push to it and never open an issue or PR from the organization against upstream.
- Keep `main` as the pristine upstream mirror and `deploy` as `main` plus the fork carry. Merge upstream into the mirror and merge the mirror into `deploy`; never rebase published carry.
- Put one concern in each commit and inspect the carry against the reference before delivery.
- After an upstream sync, inspect newly inherited workflows and keep every upstream workflow disabled. Only the fork-owned image build workflow may run.
- Follow the `delivery-drill` and `git-commit` skills for issue branches, commits, PR bodies, and recaps. The sandbox pre-push refusal is final; never bypass it or route around it.
