# Recap skeleton

Contents: Title · Skeleton · What is particular to a recap

A recap shows a reviewer what a change did before they read its diff: what a user sees change, how the structure, the schema and the contracts moved, which files it touches, and the key hunks with a note on the lines that carry them. Everything in it comes from the change it covers, the pull request, its commits, the branch or the diff, as `SKILL.md` ("Content and look are separate questions") sets. **The sections are content**: keep the ones the change fills, in this order, and renumber them. **A recap reports what the change does and adds no verdict of its own**: no section of review results, review notes, verdicts or checks, whatever its heading, no verdict line in `0. In short` or in a callout, and no state label for a check its writer ran, such as `🟢 VERIFIED` beside a command's output, because the reviewer who reads it judges the change, and a check the writer ran is not part of the change. A request for a code-review recap asks for this document, not for a verdict. **The shaping inside each section is design** and stays, whatever is cut. Its Hungarian twin is `skeleton-recap.hu.md` (`SKILL.md`, step 2). The skeleton is the `plan.mdx` that `create-visual-recap` takes (`round-trip.md`, "Writing a recap"). Its opening callout keeps only the lines `SKILL.md` ("The frame") allows, and is cut when none applies.

## Title

`<topic glyph> <what the change does>`, or `<topic glyph> <prefix> · <what the change does>` where `SKILL.md` ("The frame") allows a prefix.

## Skeleton

````mdx
---
title: "<topic glyph> <what the change does>"
brief: "<One sentence on the change the recap covers.>"
---

<Callout id="opening" tone="info">

🔗 **<Pull request, commit or branch>:** [<its title>](<its link>)

</Callout>

## ⚡ 0. In short

<Callout id="in-short" tone="success">

- <topic glyph> **<What changed, as a claim that stands alone.>** <One or two sentences; the reason only where the pull request or a commit message gives one> (<section number>).

</Callout>

---

## 👀 1. <What a user sees change>

### 1.1 🟧 Before

<WireframeBlock id="s1-before">
  <Screen surface="<surface>" html={"<The screen before the change, as a semantic HTML fragment in the product's own words>"} css={"<Scoped styles>"} />
</WireframeBlock>

### 1.2 🟩 After

<WireframeBlock id="s1-after">
  <Screen surface="<surface>" html={"<The same screen after the change, in the same form>"} css={"<Scoped styles>"} />
</WireframeBlock>

---

## 🧩 2. <How the structure changed>

<Diagram id="s2-structure">

```html
<div class="diagram-panel" data-rough><div class="diagram-card">🟧 Before<div class="diagram-node"><glyph> <part><br><span class="diagram-muted"><path></span></div></div><div class="diagram-card">🟩 After<div class="diagram-node"><glyph> <part><br><span class="diagram-muted"><path></span></div></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; }
```

</Diagram>

---

## 📐 3. <What the schema and the contracts now say>

### 3.1 <The entities the change touches>

<DataModel id="s3-model" entities={[
  { "id": "<entity>", "name": "<entity>", "change": "modified", "fields": [
    { "name": "<field>", "type": "<type after>", "change": "modified", "was": "<type before>" },
    { "name": "<field>", "type": "<type>", "change": "added" }
  ] }
]} />

### 3.2 🟧 Before: `<METHOD> <path>`

<Endpoint id="s3-before" method="<METHOD>" path="<path>" params={[
  { "name": "<param>", "in": "<in>", "type": "<type before>" }
]} responses={[
  { "status": "<status>", "description": "<what it returned>" }
]} />

### 3.3 🟩 After: `<METHOD> <path>`

<Endpoint id="s3-after" method="<METHOD>" path="<path>" change="modified" params={[
  { "name": "<param>", "in": "<in>", "type": "<type after>", "change": "modified", "was": "<type before>" }
]} responses={[
  { "status": "<status>", "description": "<what it returns>", "example": "<one JSON value, as the diff has it>" }
]} />

- ⚠️ **<What breaks for existing callers>:** <the field or endpoint, and who calls it, as the diff shows>

---

## 🗂️ 4. Files touched

<FileTree id="s4-files" entries={[
  { "path": "<path, as the diff has it>", "change": "modified", "note": "🔧 <What changed in it>" },
  { "path": "<path, as the diff has it>", "change": "added", "note": "<glyph> <What it holds>" }
]} />

---

## 🔍 5. Key changes

### 5.1 <What the change in this file does>

<Diff id="s5-<file>" filename="<path>" language="<language>" mode="split" before={"<the lines before, exactly as the diff has them>"} after={"<the lines after, exactly as the diff has them>"} annotations={[
  { "side": "after", "lines": "<n-m>", "note": "🔧 **<What these lines do.>** <What the reviewer checks in them.>" }
]} />

### 5.2 <What the new file does>

<AnnotatedCode id="s5-<file>" filename="<path>" language="<language>" code={"<the new file's lines, exactly as the diff has them>"} annotations={[
  { "lines": "<n-m>", "note": "🔧 **<What these lines do.>**" }
]} />
````

## What is particular to a recap

- **Every block is copied from the change, never written from memory or from the plan behind it**: paths, lines, fields, methods and `change` flags come from the diff, the commits or the pull request, and a fact the change does not hold is left out rather than guessed (`SKILL.md`, "Content and look are separate questions"). The reason for a change comes only from the pull request's text or a commit message.
- **What a user sees comes first, and only when the diff changes something rendered**: a `wireframe` before and after, each under its own `###` heading, when the comparison shows the change; the after state alone when the change only adds; a screen flow as the canvas (`blocks.md`, "Canvas"). Each screen shows the product's own words from the diff, because a recap with an empty wireframe is rejected whole (`round-trip.md`, "Writing a recap").
- **A structure that moved is one `diagram` with a before and an after panel**, each side and its nodes in its colour square (`design.md`, "Diagrams and code").
- **Schema and contracts are shown as they are after the change, with what moved flagged on them**: a `data-model` with `change` on each entity and field the diff touches and `was` on a changed type, and a changed endpoint as its before and after `api-endpoint`, each under its own `###` heading; a new or removed endpoint is one block with `change` set. A break for existing callers is a ⚠️ bullet under the block, naming the field or the endpoint.
- **Files touched lists every file in the diff**, each with the `change` the diff gives it and a glyph-led note on what changed in it, so the reviewer sees the whole footprint before the detail.
- **Key changes are the hunks a reviewer must read, not every file**: one `diff` per key file, `mode: "split"`, under a `###` heading that says what the change in that file does, with annotations on the lines that carry it, on the `after` side unless they point at removed lines. A new file, or a block added with no meaningful before, is an `annotated-code` block rather than a one-sided diff. The file tree covers the rest.
- **Several diffs or annotated files are consecutive blocks**, never grouped in tabs or columns, which Plan does not have (`SKILL.md`, "Writing through the Plan MCP").
- **The 🔗 line names the change the recap covers**, and so do the call's `source…` fields (`round-trip.md`, "Writing a recap").
- **A recap written to an MDX folder adds `kind: "recap"` and `localOnly: true` under `brief`**, as `round-trip.md` ("The MDX folder") gives, because the skeleton's frontmatter is the one `create-visual-recap` takes, which carries neither.
