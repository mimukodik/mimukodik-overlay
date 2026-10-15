# Diff

- **Use it for** a change to a file's code. Both sides are one block, with `mode: "split"` when they are read against each other (`design.md`, "Side by side").
- **Fields:** `before` (required, 100000), `after` (required, 100000), `filename` (400), `language` (40), `mode` (`unified`, `split`), `annotations` (80 items), each `side` (`before`, `after`), `lines` (required, as in `blocks/annotated-code.md`), `label` (160, plain text), `note` (required, 1–4000, markdown).
- **Several changed files are one `diff` each**, with its `filename`, under its own `###` heading: no tab or column container groups them, and nothing narrows a top-level block, so `split` keeps the full width (`get-plan-blocks`, "Multiple diffs").
- **The code keeps its whitespace exactly**, as in `blocks/code.md`.
- **JSON form** (unverified):

```json
{ "id": "s3-diff", "type": "diff", "data": { "filename": "server/orders.ts", "language": "ts", "mode": "split", "before": "const key = Date.now().toString();\n", "after": "const key = order.id;\n", "annotations": [{ "side": "after", "lines": "1", "note": "🔧 **Stable across retries:** the order id never changes." }] } }
```

- **MDX form** (catalogue):

```mdx
<Diff
  id="example-diff"
  filename="server/plan-content.ts"
  language="ts"
  mode="split"
  before={"function parse(value) {\n  return JSON.parse(value);\n}\n"}
  after={
    "function parse(value) {\n  try {\n    return JSON.parse(value);\n  } catch {\n    return null;\n  }\n}\n"
  }
  annotations={[
    {
      side: "after",
      lines: "2-5",
      label: "Fail closed",
      note: "Return null instead of throwing on malformed JSON.",
    },
  ]}
/>
```

- **In the design**, each `note` opens with its glyph and a bold lead-in, as in `blocks/annotated-code.md`.
