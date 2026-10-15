# JSON explorer

- **Use it for** a JSON payload the reader browses; a long one opens folded with `collapsedDepth` (`design.md`, "Long content"). Not for JSON the reader copies whole, such as a configuration, which is a `code` block with `language: "json"`.
- **Fields:** `json` (required, 200000: the JSON as a string), `collapsedDepth` (integer, 0–20), `title` (200; `dataTitle` in MDX).
- **JSON form** (unverified):

```json
{ "id": "s2-payload", "type": "json-explorer", "data": { "json": "{\n  \"id\": \"ord_1\",\n  \"charge\": { \"id\": \"ch_1\", \"status\": \"succeeded\" }\n}", "collapsedDepth": 1 } }
```

- **MDX form** (catalogue):

```mdx
<Json
  id="example-json-explorer"
  dataTitle="Recap payload"
  json={'{\n  "ok": true,\n  "blocks": 4,\n  "salvaged": 0\n}'}
  collapsedDepth={1}
/>
```

- **In the design**, `dataTitle` is left out (`blocks.md`, "Every block").
