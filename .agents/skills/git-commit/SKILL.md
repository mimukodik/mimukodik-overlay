---
name: git-commit
description: >-
  Format and rules for creating git commits in this workspace. Use whenever
  committing changes, staging files, writing commit messages, or creating git
  commits.
scope: dev
---

# Git Commit Guidelines

## Format

Use Conventional Commits or clear imperative English summaries:

```text
<type>: <subject> [(<ticket>)]

[optional high-signal body explaining context and why]
```

### Types

- `feat`: New feature or user-visible capability
- `fix`: Bug fix
- `test`: Adding or updating tests and verification probes
- `docs`: Documentation changes
- `chore`: Tooling, configs, dependencies, workspace maintenance
- `refactor`: Code restructuring without behavioral change
- `build`: Build system, packaging, or container changes
- `verify`: Verification harness, live acceptance probes

### Rules

1. **Length (50/72 rule)**: Target <= 50 characters for the subject line; wrap body lines at <= 72 characters.
2. **Subject**: Imperative mood, present tense (e.g. `add`, `fix`, `pin`), lowercase start, no trailing period.
3. **Omit noisy scopes**: Prefer `<type>: <subject>` without scope unless strictly necessary.
4. **High-signal body**: In non-trivial commits, always explain the **why**, context, and decisions that are not obvious from the diff alone.
5. **Ticket ID**: Append ticket or issue reference if applicable (e.g. `(PX-544)`, `(#61)`).
6. **Language**: Always English.
7. **Merge strategy**: Prefer merge commits for multi-commit feature branches to preserve history and context (single-commit branches can be fast-forwarded or squashed).

## Workflow

1. **Inspect**: Check `git status` and `git diff` before staging.
2. **Stage selectively**: Stage only files relevant to the change. Never commit secrets, `.env` files, or temporary scratch artifacts.
3. **Commit**: Execute `git commit -m "<subject>" [-m "<body>"]`.

## Examples

- `fix: follow configured Slack provider (PX-544)`
- `chore: pin Node version to 22 with mise`
- `docs: refresh hosted MCP closure ledger`
- `test: add hosted sandbox acceptance`
- `fix: refresh action claims before access (PX-547)`
