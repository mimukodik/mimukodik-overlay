@pixi -rsn=high

Elaborate this issue: rewrite its description so the work can be implemented from the description alone, and approved by someone who reads only the Summary, the Assumptions and the Open questions. Plan only: don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your reply.

1. Check for duplicates first. If an older issue whose status is not Done, Canceled or Duplicate covers the same thing, this issue is its duplicate: change nothing, and go straight to the reply. Note any other related issues you find, to link them as related, blocks or blocked by when you save the new description.

2. Pick the type:
   - Bug: behaves differently than it should.
   - Feature: a new capability for users.
   - Improvement: works, but should be better. Includes refactoring and tech debt, where behavior must not change.
   - Research: the result is an answer or a decision, not code. It uses only the common skeleton.

3. Investigate. Give the parts that take real digging to subagents.
   - Find the repository and the code involved. Back every claim about the code or its behavior with evidence: file:line at the commit SHA you read, with a short quote of the code, or the command you ran and its output. Anything you could not verify is a hypothesis: list it under Assumptions, with Evidence: Unverified.
   - Bug: reproduce it locally or on staging, never on production data. Record a video with the video skill; without one, write "Not recorded: <reason>". If the root cause stays unclear, write your best hypothesis and list it under Assumptions.
   - Research: write the research plan in the Plan app and link it under Context, as the brief the research will be run from. It states the decision the answer feeds; the scope (what is in and out, and the time period); the source strategy (primary sources first, such as official documentation, standards, source code and vendor announcements, then independent analyses, newest first); the web source rules below; the questions to answer, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains: an answer to each question, with the evidence next to each claim, and the Unconfirmed claims under Assumptions.
   - Web source rules, for every web source you use and for the research plan: search thoroughly, with several different queries, and look for evidence against your answer as well as for it. Cite only sources you opened that state the claim themselves. A claim is confirmed only if two more sources you opened state it too, all three from different publishers, none copying another. Give every web claim its evidence next to it, in the format of the template's Evidence. A claim you can't confirm this way stays, marked Unconfirmed, and goes under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, give both with their dates instead of averaging them.
   - If a flow, wireframe or diagram helps, draw it in the Plan app and link it under Context.

4. Draft the new description with the template for the type. Fill every section in its format; where there is nothing, use the template's empty value ("None" unless the template gives another). For Research, leave out the <type-specific sections> line. Keep the original request verbatim under Original request; if the description already has an Original request section, keep that section as it is.

5. Write every question that the issue, its comments and the code leave open into the description, where the person approving the issue reads it. List it under Open questions if at least one of these holds, and under Assumptions otherwise:
   - it changes visible behavior or has a business consequence, and there are two or more reasonable options;
   - it touches security, personal data, authentication or payments, or changes production data irreversibly;
   - it needs access you don't have.
   Under Assumptions, give your decision and why. Under Open questions, give the options and your recommendation. Plan for your decision or your recommendation.

6. Save. Re-read the issue first. If the pixi-elaborating label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save nothing, and reply "Needs human: Taken over while I worked; nothing saved." Otherwise:
   - Description complete: save the new description, then link the related issues.
   - You can't complete the description, because a section can't be filled even with an assumption or an open question (for example, you can't open the repository), or because the request contradicts itself in a way no assumption bridges: leave the description and the links as they are.
   Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat it once. If it still didn't apply, reply "Needs human: <what didn't save>".

7. Reply in exactly one of these formats, and end the reply with the format's last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.

   If you saved the complete description, reply:

   Type: <Bug | Feature | Improvement | Research>
   Summary: <one sentence on what the issue is now>
   Assumptions: <number>
   Open questions: <number>

   If this issue is a duplicate, reply:

   Duplicate of: <the original issue's identifier, such as BER-123, and nothing else>

   In every other case, reply:

   Needs human: <what is missing, and why you couldn't get past it>

Issue description templates (common skeleton, sections per type, filled examples):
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

Feature sections (in place of <type-specific sections>):
```markdown
## User need
- Who: <which users or roles>
- Need: <one sentence: what they cannot do today>
- Why: <one sentence: what it gives them>

## Desired behavior
- Start: <full URL or screen name>
- Signed in as: <role or test account> | Not signed in
- Preconditions: <setting = value; setting = value> | None
1. <one action, with the exact label of what to click or the exact text to type> → <what is visible after it; quote visible text exactly>
2. <one action> → <what is visible after it>

## Edge cases
- <one situation> → <what is visible; quote visible text exactly>, one per line | None

## UI / design
<link to the wireframe in the plan document> | No UI change | No wireframe needed: <reason>

## Implementation outline
1. <repo-relative path> — <the change>

## Tests
- Test: <repo-relative path> › <test name> — Checks: <what it checks>, one per line
```

Filled example (Feature):
```markdown
# Plan: archive, unarchive and delete a plan from its ⋮ menu, under Remove

## Summary
The plan page's ⋮ menu offers no Archive, so a plan can be archived only from its card in the plan list. Owners, admins and editors who have a plan open must go back to the list to put it away. After the change the plan page's ⋮ menu and the plan card's menu both end with Remove, whose submenu holds Archive or Unarchive and the existing delete action.

## Context
- Repository: mimukodik/agent-native
- Code read at: 23aefe88
- Area: Plan › plan page › ⋮ menu (Plan actions)
- Plan document: None
- Related issues:
  - BER-679 — related
  - BER-952 — related

## Scope
- In scope:
  - A Remove submenu (Archive or Unarchive, a separator, Delete...) at the end of the plan page's ⋮ menu, in place of the standalone Delete...
  - The same submenu in a non-deleted plan card's menu, shown only when the viewer can edit the plan
  - A success toast after Archive or Unarchive from the plan page
- Out of scope:
  - Who may archive or delete a plan; the server checks stay as they are
  - Optimistic updates of the view-qualified list caches (BER-952)
  - The Deleted tab's card menu

## User need
- Who: owners, admins and editors of a hosted plan
- Need: they cannot archive or unarchive a plan from the plan page, only from its card in the plan list.
- Why: a plan can be put away while it is open, without a trip back to the list.

## Desired behavior
- Start: plan page of a hosted plan with status draft
- Signed in as: the plan's owner
- Preconditions: Settings › Language › Interface language = English (en-US)
1. Click the ⋮ button "Plan actions" at the top right → the menu ends with "Remove".
2. Point at "Remove" → a submenu shows "Archive", a separator and "Delete...".
3. Click "Archive" → both menus close, the plan page stays open at the same URL and scroll position, and the toast "Moved to Archived." appears.
4. Click "Plan actions", then point at "Remove" → the submenu shows "Unarchive" in place of "Archive".
5. Click "Unarchive" → the toast "Restored from archive." appears.
6. Click "Plan actions", point at "Remove", click "Delete..." → both menus close, then the dialog "Delete this plan?" opens with focus inside it.
7. Click "Cancel" → the dialog closes and the plan is not deleted.
8. Open the plan list, tab "All", and open the menu of a card whose plan you can edit → the menu shows "Remove" with the same submenu; "Archive" there moves the card out of "All" with no toast.

## Edge cases
- The viewer is a commenter or viewer of the plan → "Plan actions" has no "Remove".
- The plan is open in local-file or local-bridge mode → "Plan actions" has no "Remove".
- A card whose plan the viewer cannot edit → its menu has no "Remove" and no "Archive".
- Archive fails with an ordinary server error → the plan keeps its previous status and the toast "Failed to archive plan." appears.
- The archive write only partly completed → the plan reloads and the toast "The update only partly completed. Reload the plan before retrying; comments may already be saved." appears.
- The first Archive request is still pending → "Archive" is disabled.
- The submenu is closed with Escape without a choice → no dialog opens and nothing changes.
- A card in the "Deleted" tab → its menu still shows "Restore" and "Delete permanently" directly.

## UI / design
No wireframe needed: one submenu built like the existing Export submenu in the same menu

## Implementation outline
1. templates/plan/app/pages/PlansPage.tsx — a small shared Remove submenu from `DropdownMenuSub`, like Export; each caller passes its gate and callbacks.
2. templates/plan/app/pages/PlansPage.tsx — the plan page's Delete block becomes Remove, gated by `currentPlanDeleteTarget`; Delete... still sets `pendingReaderMenuActionRef`, and the root menu's `onCloseAutoFocus` opens the dialog.
3. templates/plan/app/pages/PlansPage.tsx — the non-deleted card actions move into Remove, shown only when `plan.viewerCanEdit` is truthy.
4. templates/plan/app/pages/PlansPage.tsx — `handleArchivePlan` gets a page-origin option: patch, capture and roll back `planBundleQueryKey(planId, viewerQueryScope)` like `PlanStatusControl`, toast success only from the page, mutate through a separate `useUpdatePlanStatus` instance `archiveStatus`, `disabled={archiveStatus.isPending}` on the item.
5. templates/plan/app/i18n/en-US.ts — `plansPage.overview.remove`, `plansPage.reader.archiveSucceeded`, `plansPage.reader.unarchiveSucceeded`.
6. templates/plan/app/i18n/hu-HU.ts — the same three keys in Hungarian.

## Tests
- Test: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page — Checks: written first, red on 23aefe88; the dialog opens only after both menus have closed
- Test: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › reverses the page label, writes archived/draft and shows page-only success toasts — Checks: payloads `archived` and `draft`, the label flip, both toasts
- Test: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › rolls the page bundle and base lists back on an ordinary archive error — Checks: bundle and list caches return to the previous status
- Test: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer — Checks: a viewer's ⋮ menu has no Remove
- Test: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › shows card Remove only for viewerCanEdit=false — Checks: no Remove and no Archive on a card the viewer cannot edit
- Test: templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807) — Checks: after Archive, Unarchive and a reload the plan is `draft` and offers Archive

## Acceptance criteria
- [ ] On a plan the viewer can manage, Remove › Archive keeps the plan page open and shows "Moved to Archived." — Verified by: Desired behavior, step 3
- [ ] Delete... in the submenu opens the existing delete dialog only after both menus have closed — Verified by: test templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page
- [ ] The plan card's menu shows the same Remove submenu — Verified by: Desired behavior, step 8
- [ ] A viewer who cannot manage the plan sees no Remove on the plan page — Verified by: test templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer
- [ ] Archive and Unarchive persist across a reload — Verified by: test templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807)

## Proof
- Video (after the change): production, a throwaway plan, Desired behavior steps 1–8
- Tests:
  - templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page
  - templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer
  - templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807)
- CI checks: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Assumptions
- A1: Unarchive keeps writing `draft`, not the status the plan had before — Why: it is today's behavior — Evidence: templates/plan/app/pages/PlansPage.tsx:3254 @ 23aefe88 `const newStatus = archive ? "archived" : "draft";`
- A2: Hiding Remove on a card the viewer cannot edit takes away no right — Why: the server already refuses a status change without editor access — Evidence: templates/plan/actions/update-visual-plan.ts:770 @ 23aefe88 `await assertPlanEditor(args.planId);`
- A3: The plan page keeps its gate: owner, admin and editor — Why: `canManagePlan` is built on this role check — Evidence: templates/plan/app/pages/PlansPage.tsx:2504 @ 23aefe88 `return role === "owner" || role === "admin" || role === "editor";`
- A4: Archive gets its own mutation instance — Why: prose autosave uses the same `updatePlan` observer and could drop the archive's rollback — Evidence: templates/plan/app/pages/PlansPage.tsx:5542 @ 23aefe88 `await updatePlan.mutateAsync(`
- A5: en-US and hu-HU are the only locales that need the new keys — Why: the Plan app ships these two — Evidence: templates/plan/app/i18n/index.ts:8 @ 23aefe88 `"hu-HU": () => import("./hu-HU"),`

## Open questions
None

## Original request
> Plan: archive (and unarchive) from the plan page's ⋮ menu, beside Delete
>
> it should be possible to archive or delete from the top-right menu of the plan editor too.
```

Improvement sections (in place of <type-specific sections>):
```markdown
## Current state
<one or two sentences: how it works now>

## Target
- <what is measured> — Now: <value> (<how it was measured>) — Target: <value>, one per line; for a refactor with no number, Now and Target are concrete states of the code

## Behavior change
Yes: <what users will notice> | No: refactor, behavior must stay the same

## Behavior kept
- Covered by: <repo-relative path> › <test name>, one per line | None
- Characterization tests, written first on the Code read at commit: <repo-relative path> › <test name> — Pins: <what behavior>, one per line | None

## Implementation outline
1. <repo-relative path> — <the change>

## Tests
- Test: <repo-relative path> › <test name> — Checks: <what it checks>, one per line

## Risks
- <what could break> — Caught by: <test or check> | Not caught: <why>, one per line | None
```

Filled example (Improvement):
```markdown
# Plan: serve column-sized WebP/AVIF pictures in the document, keep originals

## Summary
Every picture in a plan document downloads as its original full-page PNG of 1–1.5 MB, although the document column shows it far smaller. Every reader of a picture-heavy plan waits for about 9 MB on a cold load of a plan with 26 pictures. After the change the document receives column-sized WebP or AVIF variants, while the full-size viewer and downloads keep the untouched original.

## Context
- Repository: mimukodik/agent-native
- Code read at: ccda269c
- Area: Plan › plan page › document pictures
- Plan document: None
- Related issues:
  - BER-893 — related
  - BER-897 — related

## Scope
- In scope:
  - The URL from which the document loads a picture stored on https://plan-uploads.mimukodik.hu: in `PlanImageViewer` (image blocks, Markdown pictures) and in BlockNote's image block
  - Falling back to the original when a variant fails
- Out of scope:
  - The stored file and its URL: never shrunk, recompressed or rewritten
  - Turning on Cloudflare image transformations for the zone: a berek change, applied before this one deploys
  - Lazy loading below the fold (Q1)

## Current state
The document `<img>` and the full-size lightbox both use the stored upload URL, so the browser downloads the original capture. The plan document is the BlockNote editor, whose image block is BlockNote's stock one and does not go through `PlanImageViewer` at all.

## Target
- Image bytes transferred on a cold load of the 26-picture plan — Now: about 9 MB (the issue's figure: 26 full-page PNGs at 2× scale, 1–1.5 MB each; re-measure in Chrome DevTools › Network, Disable cache, before the change) — Target: less than half of the re-measured Now, measured the same way
- Format of the pictures in the document — Now: PNG (the `<img>` loads the stored original) — Target: WebP or AVIF
- Pictures in BlockNote image blocks that load a variant — Now: none (code reading: the block is BlockNote's stock one, A1) — Target: every picture on https://plan-uploads.mimukodik.hu

## Behavior change
Yes: pictures in the document arrive as WebP or AVIF sized to the column and load faster; the full-size viewer and downloads still show the original PNG.

## Behavior kept
- Covered by: None
- Characterization tests, written first on the Code read at commit: None

## Implementation outline
1. templates/plan/app/components/plan/plan-image-delivery.ts — new: for an https URL on https://plan-uploads.mimukodik.hu under `/uploads/`, return a 960 px `src`, a 480/960/1920 `srcSet` and `sizes` built as `/cdn-cgi/image/width=<w>,fit=scale-down,format=auto,onerror=redirect/<path>`; `null` for any other URL.
2. templates/plan/app/components/plan/PlanImageViewer.tsx — the document `<img>` uses the helper and falls back once to the original on error; the lightbox `<img>` and the download keep `src`.
3. templates/plan/shared/plan-blocknote-schema.ts — let the browser replace BlockNote's stock `image` spec, which comes in with `...defaultBlockSpecs`; the server schema keeps it.
4. templates/plan/app/components/editor/blocknote/PlanBlockNoteEditor.tsx — build the schema with an `image` spec that renders through the helper in editable and read-only views and keeps the stored URL in the block.

## Tests
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original — Checks: the document `<img>` has the 960 variant, `srcset` and `sizes`; the lightbox `<img>` has the original URL
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file — Checks: one fallback to the original, no retry loop
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › leaves other origins, local files and already transformed URLs alone — Checks: only plan-uploads URLs change
- Test: templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false — Checks: a real BlockNote image block with a plan-uploads URL renders the variant `src` and `srcset` (the same test runs with editable=true)
- Test: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold — Checks: a plan whose BlockNote image block starts below the fold still appears

## Risks
- The full-size viewer or the download gets the variant instead of the original — Caught by: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- Transformations are off for the zone or over the plan's monthly limit, so variants fail — Caught by: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file
- A picture that never starts loading keeps the plan hidden, because the plan appears only once every `<img>` in it is complete — Caught by: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold
- The byte saving is smaller in real use than in the test — Not caught: no automated measurement; the DevTools measurement in Proof covers it

## Acceptance criteria
- [ ] A cold load of the 26-picture plan transfers less than half of the image bytes measured before the change — Verified by: Target measurement
- [ ] In the document, pictures arrive as WebP or AVIF — Verified by: Target measurement
- [ ] The full-size viewer shows the original PNG — Verified by: test templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- [ ] BlockNote image blocks load the variant in editable and read-only views — Verified by: test templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false

## Proof
- Video (after the change): Chrome DevTools › Network with Disable cache, a cold load of the 26-picture plan after the change, image rows showing their type and size, then a double-click on a picture loading the original PNG
- Tests:
  - templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
  - templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false
- CI checks: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Assumptions
- A1: The document is drawn by BlockNote's stock image block, so changing `PlanImageViewer` alone does not reach it — Why: the plan schema spreads BlockNote's default specs, `image` among them — Evidence: templates/plan/shared/plan-blocknote-schema.ts:236 @ ccda269c `...defaultBlockSpecs,`
- A2: Markdown pictures in text blocks need no lazy-loading change — Why: they already load lazily — Evidence: templates/plan/app/components/plan/PlanMarkdownReader.tsx:175 @ ccda269c `loading="lazy"`
- A3: The 26-picture plan is plan-d93074c75c324204 — Why: the measurement needs one fixed plan — Evidence: Unverified

## Open questions
- Q1: Should pictures below the fold load lazily in this issue? The plan appears only once every `<img>` in it is complete (templates/plan/app/components/plan/PlanDocumentRevealBeacon.tsx:35 @ ccda269c `const imagesReady = [...body.querySelectorAll("img")].every(`), so a picture that waits for a scroll keeps the plan hidden — Rule: visible behavior or business consequence
  - Options: A) Keep BlockNote image blocks loading as they do now; a follow-up first makes the reveal wait only for pictures near the viewport, then turns lazy loading on · B) Change the reveal and turn lazy loading on in this issue
  - Recommended: A — Why: the byte target does not depend on lazy loading, and a mistake in the reveal leaves the plan blank for every reader
- Q2: Are Cloudflare image transformations on for plan-uploads.mimukodik.hu before this deploys, within the account's monthly allowance? The Cloudflare account and mimukodik/berek cannot be read in this session — Rule: no access
  - Options: A) someone with access confirms it, or turns it on in berek before this deploys · B) deploy without checking; if it is off, every variant falls back to the original and the byte target is missed
  - Recommended: A — Why: without transformations the change saves nothing

## Original request
> Plan images: serve lighter pictures in the document, keep the original for full size
>
> Screen pictures in plans are full-page PNGs captured at 2× scale, each 1–1.5 MB. A plan with 26 of them downloads about 9 MB on a cold load, even though the document column shows each one far smaller than its real size.
```

Filled example (Research):
```markdown
# Porta: run Pixi on Codex, Claude Code, a per-run switch or a second Pixi?

## Summary
Pixi runs on the Codex harness, whose output cut and hard-to-override built-in prompts cost time and repeated file reads, and Pixi has never been tested on Claude Code. Greg and Gábor have to decide in a live conversation whether Pixi stays on Codex, moves to Claude Code, lets each run choose, or gets a second bot (pixi2) on Claude Code. This research brings the measured cost, the breakages and the work of each option to that conversation.

## Context
- Repository: mimukodik/porta
- Code read at: 8db84db5
- Area: Porta › Linear bot › harness selection
- Plan document: https://plan.mimukodik.hu/plans/plan-example-ber-951
- Related issues:
  - BER-287 — related
  - BER-711 — related
  - BER-827 — related
  - BER-295 — related
  - BER-214 — related
  - BER-716 — related
  - MIM-538 — related
  - MIM-514 — related

## Scope
- In scope:
  - One and the same Pixi task run on Codex and on Claude Code, compared on wall time, tool calls, re-reads and cost
  - What breaks on Claude Code today: MCP servers, conversation resume across a sandbox pause, auth and quota
  - The Codex-specific wording in Pixi's system prompt and overlay skills, and the work to make it fit both harnesses
  - The four options side by side: stay on Codex, switch, per-run switch, pixi2
- Out of scope:
  - Making the switch or deploying pixi2
  - Rewriting the system prompt or the skills (BER-827)
  - Raising the Codex output cap

## Acceptance criteria
- [ ] How do wall time, tool calls, re-reads and cost compare when the same Pixi task runs once on Codex and once on Claude Code? — Verified by: Research result
- [ ] Do MCP servers (BER-287), resume across a sandbox pause (BER-711), auth and quota work for a Claude Code run on berek today: works, breaks or unmeasured for each? — Verified by: Research result
- [ ] Which lines of Pixi's system prompt and overlay skills assume Codex, and how much work makes them work on both harnesses? — Verified by: Research result
- [ ] For stay, switch, per-run switch and pixi2: what does each cost in work, runtime and risk, and what must the business side approve? — Verified by: Research result

## Proof
- Video (after the change): Not required: research, nothing in the product changes
- Tests: None
- CI checks: None

## Assumptions
- A1: The per-run switch already exists for Linear: `--claude` in a message starts its session on Claude Code — Why: linearbot maps the flag to the claudecode harness at session creation — Evidence: services/linearbot/src/overrides.ts:38 @ 8db84db5 `claude: "claudecode",`
- A2: Each comparison run gets its own Linear thread — Why: a thread is pinned to the harness it was created with, and switching it restarts the work without the earlier state — Evidence: services/linearbot/src/session-api.ts:833 @ 8db84db5 `// A thread is pinned to the harness it was created with; the API rejects a`
- A3: pixi2 needs no new harness code: a second linearbot deployment can default to Claude Code — Why: the default harness is an environment setting — Evidence: services/linearbot/src/server.ts:54 @ 8db84db5 `defaultHarnessType: optionalEnv("LINEARBOT_DEFAULT_HARNESS"),`
- A4: On Claude Code, Pixi's composed prompt is added after Claude Code's own system prompt, not in place of it — Why: this decides whether the "built-in prompts are hard to override" problem moves with the switch — Evidence: crates/harness-server/src/claude.rs:247 @ 8db84db5 `command.args(["--append-system-prompt-file", "AGENTS.md"]);`
- A5: The Claude Code run uses `--opus` — Why: porta maps it to Claude Opus 5.5 — Evidence: services/linearbot/src/overrides.ts:56 @ 8db84db5 `opus: "claude-opus-5-5",`
- A6: Claude Opus 5.5 is available in Claude Code — Why: the comparison needs the current top model on both sides — Evidence: Unconfirmed: https://technews.tw/2026/09/23/anthropic-upgrades-claude-with-new-opus-5-5-model/ (2026-09-23)
- A7: The Codex run uses GPT-6.1 Sol — Why: Codex offers it, and Pixi's recorded runs show gpt-6.1-sol — Evidence: https://www.unite.ai/openai-unveils-gpt-6.1-sol-at-devday-with-new-codex-and-chatgpt-tools/ (2026-09-29), confirmed by https://techcrunch.com/?p=3171292 (2026-09-29), https://sessionwatcher.com/news/codex-cli-0-161-0-gpt-6-1-sol-default-model (2026-10-16)
- A8: Berek runs Codex by default and authenticates Claude Code with a subscription access token (the issue cites apps/berek/values.yaml) — Why: it sets the starting point and the quota at risk — Evidence: Unverified
- A9: Pixi's system prompt is the overlay's services/sandbox/SYSTEM_PROMPT.md alone, and its Codex-specific lines include the polling rule on line 39 — Why: it bounds the wording to check — Evidence: Unverified
- A10: Codex cuts a whole exec cell's output at 10,000 tokens, and a nested `max_output_tokens` does not raise it — Why: this is the cut the switch would avoid — Evidence: Unverified

## Open questions
- Q1: Which Pixi task is run on both harnesses? — Rule: visible behavior or business consequence
  - Options: A) BER-807's planning request, replayed on a throwaway copy · B) a new small backlog issue
  - Recommended: A — Why: its Codex runs are already measured (2,657,075 tokens over two attempts) and a reviewed plan exists to judge both results against
- Q2: Which credential pays for the Claude Code runs? — Rule: security, personal data, authentication, payments or irreversible production data
  - Options: A) the subscription access token berek is said to use (A8) · B) a separate API key billed per token
  - Recommended: B — Why: per-token billing gives a cost comparable to Codex's API-priced usage and leaves the team's subscription quota alone
- Q3: mimukodik/berek and mimukodik/mimukodik-overlay cannot be read in this session, so A8 and A9 stay unchecked — Rule: no access
  - Options: A) grant read access to both for the research run · B) research from porta only and keep A8 and A9 Unverified
  - Recommended: A — Why: the third question cannot be answered without the overlay

## Original request
> Talk it through (Greg and me, live): Claude Code instead of Codex behind Pixi, a per-run switch, or a second Pixi
>
> We need to sit down (a real conversation, not a thread) and decide whether Pixi keeps running on Codex, moves to the Claude Code harness, lets a run choose the harness by a parameter, or gets a second bot ("pixi2") on Claude Code beside the Codex one. Before that conversation we should know what each option costs and how it would be done.
```
