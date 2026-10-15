# Writing, changing and reading back through the Plan MCP, and the form of plan.mdx

`SKILL.md` ("Writing through the Plan MCP", "Reading back") sets the rules for every write; this file gives the calls and the form of `plan.mdx`. Where a tool's own schema gives a field differently from this file, the schema wins.

Contents: Writing a plan · Changing a document · Writing a recap · Reading back · The MDX folder

## Writing a plan

- **`get-plan-blocks`** takes `format`: `reference`, the default, returns the block table, the authoring rules and an MDX example of most blocks; `schema` adds each block's JSON schema. Read `reference` once per request, before its first write (`SKILL.md`, "Writing through the Plan MCP", says when to read it again), and `schema` when a block's nested fields are in doubt.
- **`list-visual-plans`** takes `view` (`personal`, `team`, `shared` or `all`), `contextId` for a team's view, `status`, `limit`, `deleted` (`active`, `deleted` or `all`), `query` (words that must all occur in a plan's title, brief or current focus), and `searchBody` (with `query`, also searches the plan body).
- **`create-visual-plan`** takes:
  - `context`, as `SKILL.md` ("Writing through the Plan MCP") sets it for what the tool's schema shows: required, optional or absent. The team form is `{ "type": "team", "id": "<team id>" }` and is passed only where `context` is required. Where the schema omits `context`, omit it. The person creating the document stays the author whether it is personally or team-owned, and an unauthorised `context` fails the call where it is passed.
  - `title` and `brief`, as the frame sets them (`SKILL.md`), and `status` (`draft`, `review` by default, `approved`, `in_progress`, `complete`, `archived`) when the request sets one.
  - `content`: `version` and `blocks`, at most 2000 blocks, each `{ "id", "type", "data" }` with an `id` unique in the plan and at most 120 characters long. A `rich-text` block's `data` is `{ "markdown": "…" }`:

```json
{
  "version": 2,
  "blocks": [
    { "id": "s1-heading", "type": "rich-text", "data": { "markdown": "---\n\n## 🔍 1. What does the retry send?" } },
    { "id": "s1-choice", "type": "callout", "data": { "tone": "decision", "body": "🧭 **Keep the order id as the key**: it stays the same on every retry." } }
  ]
}
```

- **A line break inside `markdown` is `\n` in the JSON string**, which arrives as a real line break. Written as `\\n`, it arrives as a backslash and an `n`, and a one-line value written with `\\n` is rejected, because it would render as one long heading (`get-plan-blocks`, "Payload integrity").
- **Keep the `planId` the call returns**: every later change and read names it.

## Changing a document

- **Read the document with `get-visual-plan` (`id`) before a patch**: its blocks carry the stable ids a patch names.
- **`update-visual-plan` takes `planId` and `contentPatches`**, at most 80 per call, each one targeted edit. It changes a plan and a recap alike. The ops this design uses:

| Op | Does | Takes |
| --- | --- | --- |
| `set-metadata` | Changes the title or the brief | `title`, `brief` |
| `append-block` | Adds a block after `afterBlockId`, or at the end without it | `block`, `afterBlockId` |
| `update-rich-text` | Replaces a `rich-text` block's markdown | `blockId`, `markdown` |
| `update-block` | Changes a block's data | `blockId`, `patch.data` |
| `remove-block` | Removes a block | `blockId` |
| `patch-diagram-html` | Edits a diagram's HTML by find and replace | as the tool's schema gives |
| `patch-wireframe-html` | Edits a wireframe's HTML by find and replace | as the tool's schema gives |

- **Neither `update-block` nor `update-rich-text` is given a `title`**, though both accept one, because no block carries a title (`SKILL.md`, "The frame").
- **`status`, `title` and `brief` can also be set on the call itself**, and `note` labels the change in the version history. `patchKey` makes a retry idempotent: send the same key again when a call's answer did not arrive.
- **A full replacement is `update-visual-plan` with a whole `content`, only where the tool's schema offers `content`**, and only for a rebuild the user asked for. Read `get-visual-plan` immediately before and pass its `plan.updatedAt` exactly as `expectedUpdatedAt`; carry forward every block that stays in its relative order and every canvas or prototype surface that stays, because `content` replaces the whole document rather than merging into it; set `allowDestructive: true` only for intentional losses required by the rebuild: removed block ids, a nonempty canvas reduced to zero frames, or a nonempty prototype reduced to zero screens. Where the schema omits `content`, use the incremental patches it offers on a structured plan, updating blocks in place, removing only blocks to remove and appending only new blocks. Never remove and append an existing id in one call. If the available patches cannot express the requested rebuild, report the limitation to the user rather than creating another document. A recap rebuild follows "Writing a recap" instead.
- **Changing authored blocks or document metadata requires editor access**, on a recap as on a plan. Commenter access permits the tool's supported comment and review-markup calls; viewer access permits neither those calls nor authoring changes. Report an access refusal to the user rather than publishing a replacement or creating a second document.

## Writing a recap

- **`create-visual-recap` takes the recap as MDX**: `mdx` holding `plan.mdx` in the form "The MDX folder" gives, and `context` as for a plan. Its `title` and `brief` come from the `plan.mdx` frontmatter, or from the call's `title` and `brief`, which win over it. `kind` and `localOnly` belong to a folder only: the tool makes the document a recap itself.
- **The call's `source…` fields name the change the recap covers**, as the tool's schema lists them, and the recap's content is read from that change (`SKILL.md`, "Content and look are separate questions").
- **A recap the user asks to have rebuilt is `create-visual-recap` again with its `planId`**, which replaces it in place, instead of the full replacement `SKILL.md` gives for a plan; every other change is an `update-visual-plan` patch.
- **`visibility` (`private`, `team`, `org` or `public`) is set only to the audience the user names**: left out, the recap is visible to the signed-in members of the organisation it is published from (`org`) and never public, and one created for a team keeps that team's audience, so the message that gives the user its link says which audience it has. When the call is refused because the Plan connection belongs to no organisation (its message says an org-visible recap requires an active organization; read in Plan's source), ask the user, as `SKILL.md` ("Writing through the Plan MCP") says, whether to publish it `private`, and never switch to `private` unasked.
- **A block the schema rejects does not stop a recap**: the recap is published with that block replaced by a `warning` callout whose body holds `__unknown_block__:` and the block's type (read in Plan's source), which "Reading back" checks for.
- **A `wireframe` in a recap shows real product content**: a recap with an empty one is rejected whole (read in Plan's source).

## Reading back

- **`get-visual-plan` takes `id`** and returns the stored document: `plan.updatedAt`, the content with its block ids, its `comments`, and, with `include.mdx: true` or `include.html: true`, its MDX or its exported HTML.
- **Compare it with what was sent**: the number, order and types of the blocks; each `rich-text` block's headings; each callout's `tone`; each table's `columns`; each code block's `language`; that no block has a `title`; for a recap, that no body holds `__unknown_block__:`; for a patch, that the blocks it did not name are unchanged.
- **Fix what differs with a patch on the same `planId`**, never with a second create.

## The MDX folder

This is the form of `plan.mdx` wherever the skill writes one: a recap's body for `create-visual-recap`, the draft the page checker reads (`checker.md`), and a local folder, which is written only after the user agreed to one (`mdx-folder.md`).

- **The folder holds `plan.mdx`.** It may also hold `canvas.mdx`, `prototype.mdx`, `.plan-state.json` and `assets/`, which a document without a canvas or prototype does not need. Each document gets a folder of its own, its name a short hyphenated form of the title.
- **`plan.mdx` opens with frontmatter**, and a recap's folder adds the last two lines, which Plan's folder format sets for a recap (read in Plan's source):

```mdx
---
title: "<topic glyph> <subject>"
brief: "<one sentence on what the document is for>"
kind: "recap"
localOnly: true
---
```

- **A folder has no `status` field**: `plan.mdx`'s frontmatter holds none (read in Plan's source), so a status the request asks for goes on the opening callout's 📌 line as a state label, a status Plan has itself included (`SKILL.md`, "The frame").
- **The body is the blocks in order, with no `#` title**: prose is plain markdown, each run of it between two components one `rich-text` block (read in Plan's source), and every other block is its MDX component (`<Callout>`, `<Table>`, `<Diff>` and the rest) in the form its catalogue entry gives (`blocks/`, `blocks-more.md`). So a document drafted as `plan.mdx`, as the skeletons are, goes into a plan's `content.blocks` in the same order, each component as its block's JSON form and each run of prose as one `rich-text` block.
- **Every component tag is self-closing (`<Table … />`) or closed around its children (`<Callout …>` … `</Callout>`)**: a bare opening tag fails the import.
- **No `<…>` placeholder is left outside inline code, a code block or a quoted value**: MDX reads it as a component tag, and the import fails (read in Plan's source). A placeholder the reader fills in, such as `<file>` in a command, stays inside the code.
- **The code in `<Code>`, `<AnnotatedCode>` and `<Diff>` is a JSON string attribute**, such as `code={"line one\n  line two"}`, because those blocks keep whitespace exactly; a static template literal works too while it holds no `${…}`.
- **Every block `id` is unique in the file.**
