@pixi -rsn=high

Review this issue's elaborated description before a person approves it, and fix what is wrong in the description yourself. Something is wrong if it fails one of the checks below: fix exactly that, and leave everything that passes unchanged. Don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your verdict.

Check these in parallel with subagents, each with a fresh context:
- Facts: every claim about the code or its behavior has evidence (file:line at the Context › Code read at SHA, with a quote, or a command and its output) that shows what the description says, or is listed under Assumptions as Unverified. Every web claim follows the web source rules below: open every link, and for each web claim a decision rests on, search once for evidence against it. A claim that fails: find the right evidence, or correct the claim to what the evidence shows; only if neither works, move it under Assumptions as Unverified (a web claim as Unconfirmed).
- Reproduction (Bug): the Steps to reproduce work exactly as written when you point Start at local or staging; never run them on production data.
- Plan: the change solves the issue (for a Bug, it removes the root cause), the acceptance criteria cover the expected result, and the tests would prove it. For Research instead: the linked research plan states the decision the answer feeds; the scope; the source strategy, primary sources first; the web source rules below; the questions, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains.
- Approval: give this subagent only the Summary, the Assumptions and the Open questions. From these alone it must be clear what is being approved.
Then check yourself that every section of the template below is filled in its format (or holds the template's empty value), and that the Original request section is there. Read the issue's comments too: if one holds information the work needs and the description lacks, add it to the description, because the implementing session reads only the description.

Web source rules: cite only sources you opened that state the claim themselves. A claim is confirmed only if two more opened sources state it too, all three from different publishers, none copying another. Every web claim has its evidence next to it, in the format of the template's Evidence. A claim that can't be confirmed this way stays, marked Unconfirmed, under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, both are given with their dates, not averaged.

Write every question you have into the description, where the person approving the issue reads it: under Open questions if at least one of these holds, and under Assumptions otherwise:
- it changes visible behavior or has a business consequence, and there are two or more reasonable options;
- it touches security, personal data, authentication or payments, or changes production data irreversibly;
- it needs access you don't have.
Move the existing entries between Assumptions and Open questions to match this rule.

If you think the type label is wrong, don't change it; say why under Unresolved. Anything that still fails a check after your fixes: record it under Assumptions or Open questions by the rule above, and list it under Unresolved. Moving a claim under Assumptions as Unverified or Unconfirmed is a fix, not an unresolved point.

Your verdict:
- Ready: nothing failed.
- Fixed: everything that failed is fixed.
- Needs human: something is unresolved, including a type label you think is wrong. An open question that meets the rule is not unresolved by itself.

Save your fixes. Re-read the issue first. If the pixi-plan-review label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save none of your fixes, and reply with the verdict Needs human, "- None" under Changed and "- Taken over while I worked; nothing saved" under Unresolved. Otherwise save all your fixes in the description; with Ready there is nothing to save. Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat it once. If it still didn't apply, reply with the verdict Needs human and list what didn't save under Unresolved. Review the description once: a new review in a new thread checks your fixes.

Reply in exactly this format, and end the reply with its last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.

Verdict: <Ready | Fixed | Needs human>
Changed:
- <what you changed, one per line, or the single line "- None">
Unresolved:
- <what you could not fix, and why, one per line, or the single line "- None">

Template for this issue's type; measure the description's format against it (common skeleton, the type's sections, a filled example if there is one):
Common skeleton (every type):
```markdown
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
```

Bug sections (in place of <type-specific sections>):
```markdown
## Steps to reproduce
- Start: <full URL or screen name>
- Signed in as: <role or test account> | Not signed in
- Preconditions: <setting = value; setting = value> | None
1. <one action, with the exact label of what to click or the exact text to type>
2. <one action>

## Actual result
<one sentence; quote any visible text exactly>

## Expected result
<one sentence; quote any visible text exactly>

## Environment
- Seen in: <local | staging | production>, on <YYYY-MM-DD>
- Reproduced on: <local | staging> | Not reproduced: <reason>
- Version: <tag or deploy name> (<SHA>)
- Browser / device: <name and version> | Not relevant

## Frequency
<n> of <m> reproduction attempts

## Impact
- Severity: <Blocker | Major | Minor | Cosmetic; pick the first that matches: Blocker = the main flow cannot be completed; Major = the main flow ends with a wrong result, or can be completed only with a workaround; Minor = only a flow outside the main flow is affected; Cosmetic = only the appearance is wrong>
- Who: <which users or roles>
- Workaround: <how users get around it> | None

## Reproduction evidence
<link to the video of the bug, made before any fix> | Not recorded: <reason>

## Root cause
- Location: <repo-relative path>:<line> @ <SHA> `<quoted code>`; one line per location
- Why it fails: <one or two sentences>
- Confidence: Confirmed — <command and output | failing test> | Hypothesis

## Fix approach
1. <repo-relative path> — <the change>

## Regression test
- Test: <repo-relative path> › <test name>
- Asserts: <what it checks>
- Must fail on: <SHA>
```

Filled example (Bug):
```markdown
# Plan: toolbar shows English labels for up to 1 s when the UI is Hungarian

## Summary
When a user whose UI language is Hungarian opens or reloads a plan page, the top toolbar shows English labels for up to a second before switching to Hungarian. This affects every such user whose browser language is not Hungarian, on every load. After the fix the toolbar shows Hungarian labels from the first frame.

## Context
- Repository: mimukodik/agent-native
- Code read at: 23aefe88
- Area: Plan › plan page › top toolbar
- Plan document: None
- Related issues:
  - BER-539 — related

## Scope
- In scope:
  - The language the Plan app uses for its first render
- Out of scope:
  - Server-side rendering and its cache
  - Translations in other apps

## Steps to reproduce
- Start: https://plan.mimukodik.hu/plans/plan-84d0685cd1ef46df
- Signed in as: any user
- Preconditions: Settings › Language › Interface language = Hungarian (hu-HU); browser language = en-GB; Chrome DevTools › Network throttling = Fast 4G
1. Press Ctrl+Shift+R to reload the page without cache.
2. Watch the top toolbar until the page has loaded.

## Actual result
The toolbar shows "Read", "Edit" and "Share" for 250–930 ms, then "Olvasás", "Szerkesztés" and "Megosztás".

## Expected result
The toolbar shows "Olvasás", "Szerkesztés" and "Megosztás" from the first visible frame.

## Environment
- Seen in: production, on 2026-10-13
- Reproduced on: local
- Version: main-131 (23aefe88)
- Browser / device: Chrome 141, desktop

## Frequency
3 of 3 reproduction attempts

## Impact
- Severity: Cosmetic
- Who: users whose UI language is Hungarian and whose browser language is not Hungarian
- Workaround: set the browser language to Hungarian

## Reproduction evidence
[ber-931-before.mp4](https://uploads.linear.app/example/ber-931-before.mp4)

## Root cause
- Location: templates/plan/app/root.tsx:135 @ 23aefe88 `return getLocaleInitScript();`
- Location: packages/core/src/localization/server.ts:104 @ 23aefe88 `const safeLocale = normalizeLocaleCode(options.locale) ?? DEFAULT_LOCALE;`
- Why it fails: the init script gets no options, so it starts from DEFAULT_LOCALE (en-US), and the stored hu-HU preference is applied only after the page has rendered.
- Confidence: Confirmed — `pnpm tsx -e "import { getLocaleInitScript } from './packages/core/src/localization/server'; console.log(getLocaleInitScript())"` → `…"locale":"en-US","preference":"system"…`

## Fix approach
1. templates/plan/app/root.tsx — call getLocaleInitScript with the stored preference.
2. packages/core/src/localization/server.ts — when no locale is passed, use the stored preference before DEFAULT_LOCALE.

## Regression test
- Test: packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser
- Asserts: with stored hu-HU and browser en-GB, the init script resolves hu-HU
- Must fail on: 23aefe88

## Acceptance criteria
- [ ] With interface language hu-HU and browser en-GB, the toolbar shows no English label from the first frame until the page has loaded — Verified by: Proof video
- [ ] With a stored hu-HU preference and browser en-GB, the init script resolves hu-HU — Verified by: test packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser

## Proof
- Video (after the change): the Steps to reproduce, three times, with Hungarian labels from the first frame
- Tests:
  - packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser
- CI checks: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Assumptions
- A1: A stored language preference wins over the browser language — Why: the user chose it in Settings — Evidence: packages/core/src/client/i18n.tsx:232 @ 23aefe88 `resolveLocaleFromPreference(preference, browserLanguageCandidates())`

## Open questions
None

## Original request
> Plan toolbar flashes English
>
> plan app: magyar nyelvnél a toolbar gombjai angolul villannak fel betöltéskor
```
