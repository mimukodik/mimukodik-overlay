---
name: porta-fork
description: Work safely in the Porta private mirror while keeping its upstream carry explicit and reviewable.
---

# Porta Fork

Use this skill for `mimukodik/porta`.

- `origin/main` is the pristine upstream reference available in a sandbox.
  There is no `.refs/centaur` checkout in the sandbox.
- `origin/deploy` is the production branch: upstream `main` plus the private
  carry. Normal delivery branches start from `deploy` and PR back to `deploy`.
- Inspect fork-owned carry with `git log --no-merges origin/main..origin/deploy`
  and `git diff origin/main...origin/deploy`. Prefer additive, isolated files
  and one concern per commit.
- For an upstream sync, fetch the configured upstream remote, fast-forward the
  protected `main` mirror through its authorized owner/automation, then merge
  `main` into `deploy`. Never rebase published `deploy`, push to `upstream`, or
  bypass the sandbox pre-push guard.
- Use `UPSTREAM.md` from the current checkout as the detailed source of truth;
  stop if it conflicts with this summary.
