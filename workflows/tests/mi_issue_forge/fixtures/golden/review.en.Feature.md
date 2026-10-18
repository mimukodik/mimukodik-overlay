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
