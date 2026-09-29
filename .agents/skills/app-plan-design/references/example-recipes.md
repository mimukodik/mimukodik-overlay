# Worked example: a short document of recipes

A document of a kind no skeleton covers, with little content, built from the frame in `SKILL.md` and the rules in `design.md`, and written as `plan.mdx` like the skeletons (`round-trip.md`, "The MDX document shape"). Its request is in English and names no language, so the document is English and prints the English labels (`design.md`, "Labels").

## The request

"Put the three ways we undo a change in git in a document: fix the last commit, undo a commit that is already pushed, throw away a file's edits, whether staged or not, or back to an older commit. Exact commands, and how to see that each one worked."

## The content, sorted

| Piece of the request | Shape (`design.md`, "From content to block") |
| --- | --- |
| Not in the request: what the document is for, the one sentence the frame adds | The `brief` |
| Which recipe fits which situation | `0. In short`, one bullet per recipe, each with a state label for how much it changes |
| Each recipe's commands | A `code` block with `language` `bash` |
| How to see that a recipe worked | A ✅ check line after the commands, or a ✅ column when the recipe has variants |
| The request's own split between pushed and not pushed: amending a pushed commit breaks other people's copies | A `warning` callout led by ❗ |
| Three cases of throwing a file's edits away, sharing situation, command and check | A table: the case in bold, the command, a ✅ check column |
| What "throw away" means: restored edits are gone for good | A `risk` callout led by ❗ |

**Cut as filler**: how git's undo commands came about, a sources list, a notes section, a status line. The request asked for none of them.

## The document

````mdx
---
title: "↩️ Undoing a change in git: three recipes"
brief: "The three ways we undo a change in git, each with its exact commands and the check that shows it worked."
---

## ⚡ 0. In short

<Callout id="in-short" tone="success">

- ✏️ **Not pushed yet: amend.** 🟡 REWRITES THE COMMIT Folds the fix into the last commit (1.).
- ↩️ **Already pushed: revert.** 🟢 SAFE Adds a commit that undoes the old one; history stays as others have it (2.).
- 🧹 **A file's edits: restore.** 🔴 LOSES EDITS Puts the file back to a committed state (3.).

</Callout>

---

## ✏️ 1. Amend the last commit

<Code id="s1-amend" language="bash" code={"git add <file>\ngit commit --amend --no-edit\n"} />

✅ **Check:** `git log -1 --stat` lists `<file>` in the last commit.

<Callout id="s1-pushed" tone="warning">

❗ **Already pushed?** Use 2. instead: amend replaces the commit with a new one under a new hash, so the branch no longer matches what others pulled.

</Callout>

---

## ↩️ 2. Revert a pushed commit

<Code id="s2-revert" language="bash" code={"git revert --no-edit <commit hash>\n"} />

✅ **Check:** `git log -1 --oneline` shows `Revert "<subject of the undone commit>"`. Push it like any other commit.

---

## 🧹 3. Restore a file

<Table id="s3-restore" columns={["To undo", "Command", "✅ Check: prints nothing"]} rows={[
  ["**Edits not yet staged**", "`git restore <file>`", "`git diff <file>`"],
  ["**Edits already staged**", "`git restore --staged --worktree <file>`", "`git diff HEAD -- <file>`"],
  ["**Everything since an older commit**", "`git restore --source=<commit hash> <file>`", "`git diff <commit hash> -- <file>`"],
]} />

<Callout id="s3-no-undo" tone="risk">

❗ **No undo:** all three overwrite the file's uncommitted edits, and git keeps no copy of edits that were never staged.

</Callout>
````

## What the example shows

- **The frame holds on a document of three short sections**: the `brief`, `0. In short`, numbered glyph headings, a rule between sections. There is no opening callout, because the request names no issue, goal or status for one of its lines, so the body opens with `0. In short`.
- **Every piece of content took a shape**: state labels carry how risky each recipe is, the commands became `code` blocks, the cases a table with a check column, and each trap the callout its kind calls for.
- **Nothing was added that the request did not carry**: the check lines were asked for, and the `brief` is the one sentence the frame adds. No 🎯 line opens the document, because the request states no goal for it.
