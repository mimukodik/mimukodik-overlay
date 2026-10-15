# Table

- **Use it for** three or more items with shared attributes, options compared on the same points, and any mapping (`design.md`, "Tables"). Not for one item's properties or a single row, and never as a pipe table inside rich text (`blocks-more.md`, "Other markdown in rich text").
- **Fields:** `columns` (required: the header cells, as strings), `rows` (required: one list of cell strings per row), `density` (`compact`, `normal`, `relaxed`). The published schema sets no limits; Plan's source caps a table at 12 columns of at most 120 characters and 100 rows of at most 12 cells of at most 2000 characters (unverified).
- **JSON form** (unverified):

```json
{ "id": "s2-cases", "type": "table", "data": { "columns": ["Case", "State", "What the retry does"], "rows": [["**Timeout**", "🟢 VERIFIED", "Sends the same order id"], ["**Network error**", "🟡 PARTLY", "Sends the same order id; ➡️ the charge may arrive late"], ["**Declined card**", "🔴 TO MEASURE", "–"]] } }
```

- **MDX form** (catalogue):

```mdx
<Table
  id="example-table"
  columns={["Field", "Type", "Note"]}
  rows={[
    ["id", "uuid", "primary key"],
    ["content", "jsonb", "normalized plan blocks"],
  ]}
/>
```

- **In the design**, header and cells render markdown, so `design.md` ("Tables", "State labels") applies as written: the first column in inline code or bold, a state label first in a state cell, a verdict glyph first in a comparison cell, `–` for an empty one. A contract compared field by field names its two states in `columns` (`design.md`, "Side by side").
