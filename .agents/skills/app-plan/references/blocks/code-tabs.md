# Code tabs

- **Use it for** several files shown whole with nothing to note on their lines: one block, one tab per file (`design.md`, "From content to block"). A tab holds a code string, never another block, so an `annotated-code` block or a `diff` never goes inside one.
- **Fields:** `tabs` (required, 1–12 items), each `id` (required, 1–120), `label` (required, 1–120, plain text), `code` (required, 100000), `language` (40), `caption` (400, plain text), `maxLines` (integer, 0–2000).
- **There is no `tabs` block**: a map of annotated files is one `annotated-code` block per file under one `###` heading.
- **JSON form** (unverified):

```json
{ "id": "s3-files", "type": "code-tabs", "data": { "tabs": [{ "id": "retry-yaml", "label": "config/retry.yaml", "language": "yaml", "code": "retry:\n  attempts: 3\n" }, { "id": "orders-ts", "label": "server/orders.ts", "language": "ts", "code": "export const RETRY_KEY = \"order_id\";\n" }] } }
```

- **MDX form** (lint), self-closing, with `tabs` as a JSON array:

```mdx
<CodeTabs id="s3-files" tabs={[{ "id": "retry-yaml", "label": "config/retry.yaml", "language": "yaml", "code": "retry:\n  attempts: 3\n" }, { "id": "orders-ts", "label": "server/orders.ts", "language": "ts", "code": "export const RETRY_KEY = \"order_id\";\n" }]} />
```

- **In the design**, each tab's `label` is the file's path (`design.md`, "From content to block").
