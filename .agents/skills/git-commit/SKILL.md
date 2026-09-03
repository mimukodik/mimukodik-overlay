---
name: git-commit
description: Prepare a focused commit and matching pull-request title from the actual staged diff.
---

# Git Commit

Use this skill whenever work will be committed or a pull request title is
needed.

1. Read the repository instructions and inspect `git status --short`, the
   unstaged diff, and the staged diff. Preserve unrelated work.
2. Stage only the coherent files for this change. Never hide a failure or an
   unintended file with `skip` or `ignore`.
3. Run the narrow required checks before committing. If a check cannot run,
   report it as not run with the exact blocker.
4. Write a short, imperative, sentence-case title with no terminal period.
   Keep the first line at 72 characters or fewer. Use a conventional prefix
   when the repository requires one.
5. Add a body only when it explains motivation, compatibility, rollout, or a
   non-obvious verification result. Wrap body text at 72 characters.
6. Re-read `git diff --cached --check` and `git diff --cached` immediately
   before `git commit`.

Use the same title shape for the pull request: imperative, specific, and about
the resulting behavior rather than the work session. The PR title need not be
byte-identical to the commit when a stacked layer needs issue or layer context.
