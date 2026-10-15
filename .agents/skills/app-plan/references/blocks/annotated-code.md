# Annotated code

- **Use it for** a file whose key lines each need a note, and for a map of the files a change turns on: one block per file, all under one `###` heading that names the map (`design.md`, "From content to block"). Not for a file with nothing to note, which is a `code-tabs` tab.
- **Fields:** `code` (required, 100000), `filename` (400), `language` (40), `annotations` (80 items), each `lines` (required: one line or a range counted from 1, `"3"` or `"3-5"`), `label` (160, plain text), `note` (required, 1–4000, markdown).
- **The code keeps its whitespace exactly**, as in `blocks/code.md`.
- **JSON form** (unverified):

```json
{ "id": "s3-orders", "type": "annotated-code", "data": { "filename": "server/orders.ts", "language": "ts", "code": "export async function charge(order: Order) {\n  const key = order.id;\n  return payments.create({ amount: order.total }, { idempotencyKey: key });\n}\n", "annotations": [{ "lines": "2", "note": "🔧 **The key is the order id**, so every retry sends the same one." }] } }
```

- **MDX form** (catalogue):

```mdx
<AnnotatedCode
  id="example-annotated-code"
  filename="server/plan-content.ts"
  language="ts"
  code={
    "export function normalizePlanContent(\n  content: PlanContentInput | undefined,\n  options: { salvageInvalidBlocks?: boolean } = {},\n) {\n  const migrated = migratePlanContent(content);\n  return sanitizePlanContent(planContentSchema.parse(migrated));\n}"
  }
  annotations={[
    {
      lines: "4",
      label: "Salvage flag",
      note: "Recaps pass `salvageInvalidBlocks: true`; plans stay strict.",
    },
    {
      lines: "5-6",
      note: "Migrate legacy shapes before validating.",
    },
  ]}
/>
```

- **In the design**, each `note` opens with its glyph and a bold lead-in like any line.
