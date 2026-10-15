# File tree

- **Use it for** a directory layout, or the files a change touches (`design.md`, "From content to block"). Not for files whose code is the point, which are `code-tabs` or `annotated-code`.
- **Fields:** `entries` (required, 1–200 items), each `path` (required, 1–500, slash-separated), `change` (`added`, `modified`, `removed`, `renamed`), `note` (2000, plain text), `snippet` (50000), `language` (40); `title` (180; `dataTitle` in MDX).
- **JSON form** (unverified):

```json
{ "id": "s3-tree", "type": "file-tree", "data": { "entries": [{ "path": "server/orders.ts", "change": "modified", "note": "🔧 Builds the retry key from the order id" }, { "path": "config/retry.yaml", "change": "added", "note": "📄 The retry limits" }] } }
```

- **MDX form** (catalogue):

```mdx
<FileTree
  id="example-file-tree"
  dataTitle="Files touched"
  entries={[
    {
      path: "server/plan-content.ts",
      change: "modified",
      note: "Added per-block salvage.",
    },
    {
      path: "server/plan-block-examples.ts",
      change: "added",
      note: "New canonical authoring examples.",
    },
  ]}
/>
```

- **In the design**, each `note` opens with its glyph alone (`design.md`, "Glyphs and lead-ins"); a change is the entry's `change`, which Plan draws as a badge, never a word in the note; and `dataTitle` is left out (`blocks.md`, "Every block").
