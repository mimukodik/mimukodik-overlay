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