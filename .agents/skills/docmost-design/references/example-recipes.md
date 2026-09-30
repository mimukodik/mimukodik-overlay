# Worked example: a short page of recipes

A page of a kind no skeleton covers, with little content, built from the frame in `SKILL.md` and the rules in `design.md`. It is written in English, so it prints the English labels (`design.md`, "Labels").

## The request

"Put the three ways we undo a change in git on a page: fix the last commit, undo a commit that is already pushed, throw away a file's edits, whether staged or not, or back to an older commit. Exact commands, and how to see that each one worked."

## The content, sorted

| Piece of the request | Shape (`design.md`, "From content to block") |
| --- | --- |
| Not in the request: what the page is for, the one sentence the frame adds | The opening `info` callout, a 📌 line |
| Which recipe fits which situation | `0. In short`, one bullet per recipe, each with a badge for how much it changes |
| Each recipe's commands | `bash` code blocks |
| How to see that a recipe worked | A ✅ check line after the commands, or a ✅ column when the recipe has variants |
| The request's own split between pushed and not pushed: amending a pushed commit breaks other people's copies | A `warning` callout led by ❗ |
| Three cases of throwing a file's edits away, sharing situation, command and check | A table: the case in bold, the command, a ✅ check column |
| What "throw away" means: restored edits are gone for good | A `danger` callout led by ❗ |

**Cut as filler**: how git's undo commands came about, a sources list, a notes section, a status line. The request asked for none of them.

## The page

`title`: `↩️ Undoing a change in git: three recipes`

````markdown
:::info
📌 **What is this page for?** The three ways we undo a change in git, each with its exact commands and the check that shows it worked.
:::

## ⚡ 0. In short

:::success
- ✏️ **Not pushed yet: amend.** <span data-type="status" data-color="yellow">REWRITES THE COMMIT</span> Folds the fix into the last commit (1.).
- ↩️ **Already pushed: revert.** <span data-type="status" data-color="green">SAFE</span> Adds a commit that undoes the old one; history stays as others have it (2.).
- 🧹 **A file's edits: restore.** <span data-type="status" data-color="red">LOSES EDITS</span> Puts the file back to a committed state (3.).
:::

---

## ✏️ 1. Amend the last commit

```bash
git add <file>
git commit --amend --no-edit
```

✅ **Check:** `git log -1 --stat` lists `<file>` in the last commit.

:::warning
❗ **Already pushed?** Use 2. instead: amend replaces the commit with a new one under a new hash, so the branch no longer matches what others pulled.
:::

---

## ↩️ 2. Revert a pushed commit

```bash
git revert --no-edit <commit hash>
```

✅ **Check:** `git log -1 --oneline` shows `Revert "<subject of the undone commit>"`. Push it like any other commit.

---

## 🧹 3. Restore a file

| To undo | Command | ✅ Check: prints nothing |
| --- | --- | --- |
| **Edits not yet staged** | `git restore <file>` | `git diff <file>` |
| **Edits already staged** | `git restore --staged --worktree <file>` | `git diff HEAD -- <file>` |
| **Everything since an older commit** | `git restore --source=<commit hash> <file>` | `git diff <commit hash> -- <file>` |

:::danger
❗ **No undo:** all three overwrite the file's uncommitted edits, and git keeps no copy of edits that were never staged.
:::
````

## What the example shows

- **The frame holds on a page of three short sections**: the opening callout, `0. In short`, numbered glyph headings, a rule between sections.
- **Every piece of content took a shape**: badges carry how risky each recipe is, the cases became a table with a check column, each trap became the callout its kind calls for.
- **Nothing was added that the request did not carry**: the check lines were asked for, and the 📌 line is the one sentence the frame adds. No 🎯 line opens the page, because the request states no goal for it.
