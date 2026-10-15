# Code

- **Use it for** every command, configuration, snippet and output, and anything else the reader copies whole, such as a prompt or a template (`design.md`, "Diagrams and code"). Several whole files are one `code-tabs` block, a file whose lines need notes is `annotated-code`, and a change is a `diff`; code inside a procedure's step is a fenced block in the step (`design.md`, "Steps").
- **Fields:** `code` (required, 100000), `language` (40), `filename` (400), `caption` (400, plain text), `maxLines` (integer, 0–2000).
- **The code keeps its whitespace exactly**, so in MDX it is a JSON string attribute (`round-trip.md`, "The MDX folder").
- **JSON form** (unverified):

```json
{ "id": "s3-config", "type": "code", "data": { "language": "yaml", "filename": "config/retry.yaml", "code": "retry:\n  attempts: 3\n  key: order_id\n" } }
```

- **MDX form** (catalogue):

```mdx
<Code
  id="example-code"
  filename="server/plan-block-examples.ts"
  language="ts"
  caption="Serialize one canonical block to its MDX authoring form."
  code={"const mdx = await serializeBlockToMdx(EXAMPLE_BLOCKS.code);\n"}
/>
```

- **In the design**, `language` is always set, `filename` whenever the code is a file's content, and `maxLines` on long output (`design.md`, "Long content").
