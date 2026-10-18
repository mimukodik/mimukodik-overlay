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
