# <Area>: <what is wrong or what changes, as the user sees it; the whole line after "# " is at most 80 characters, and Area is the app named in Context › Area>

## Summary
<Exactly 3 sentences: (1) what happens or what is needed; (2) who is affected and how; (3) what will be different when this is done.>

## Context
- Repository: <owner/repo>
- Code read at: <8-character commit SHA; every "@ <SHA>" in this issue uses this one>
- Area: <app> › <page> › <component>
- Plan document: <link> | None
- Related issues:
  - <ID> — <blocks | blocked by | related>, one per line; if there are none, write "- Related issues: None"

## Scope
- In scope:
  - <one change per line>
- Out of scope:
  - <one item per line>, or the single line "  - None"

<type-specific sections>

## Acceptance criteria
- [ ] <one observable result; for Research, one question the result answers> — Verified by: <test <path> › <test name> | Proof video | Steps to reproduce, step <n> | Desired behavior, step <n> | Target measurement | Research result>

## Proof
- Video (after the change): <what it must show> | Not required: <reason>
- Tests:
  - <path> › <test name>, one per line: the tests named in Acceptance criteria and, for a Bug, the Regression test exactly as written there; if there are none, write "- Tests: None"
- CI checks: <check names, comma-separated> | None

## Assumptions
- A1: <your decision, or a claim the plan rests on> — Why: <reason> — Evidence: <path>:<line> @ <SHA> `<quoted code>` | <command> → <output> | <URL> (<YYYY-MM-DD>), confirmed by <URL> (<YYYY-MM-DD>), <URL> (<YYYY-MM-DD>) | Unconfirmed: <URL> (<YYYY-MM-DD>), one or more | Unconfirmed: rests on A<n>, one or more | Disputed: <URL> (<YYYY-MM-DD>): <what it says> vs <URL> (<YYYY-MM-DD>): <what it says> | Unverified
<one per line, numbered A1, A2, …; a date is when that source was published or last updated; Unverified means no evidence was found; if there are none, the section is the single line "None">

## Open questions
- Q1: <the decision needed> — Rule: <visible behavior or business consequence | security, personal data, authentication, payments or irreversible production data | no access>
  - Options: A) <option> · B) <option> [· C) <option>]
  - Recommended: <letter> — Why: <reason>
<numbered Q1, Q2, …; if there are none, the section is the single line "None">

## Original request
> <original title>
>
> <original body; every line starts with "> ", and a blank line is a lone ">"; with no body, the section is the title line alone>