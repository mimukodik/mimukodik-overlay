# Checklist

- **Use it for** items a reader ticks off in Plan, such as acceptance criteria or a release checklist. Not for a procedure, which is numbered steps, or for a reported state, which is a state label: a tick records the reader's own progress.
- **Fields:** `items` (required, 200 items), each `id` (required, 1–120), `label` (required, 1–400, plain text), `checked` (boolean), `note` (800, plain text).
- **JSON form** (unverified):

```json
{ "id": "s4-accept", "type": "checklist", "data": { "items": [{ "id": "same-key", "label": "🧪 A retry sends the first request's order id" }, { "id": "one-charge", "label": "🧪 Two identical requests leave one charge", "note": "Run it with the provider's test card." }] } }
```

- **MDX form** (lint):

```mdx
<Checklist
  id="s4-accept"
  items={[
    {
      id: "same-key",
      label: "🧪 A retry sends the first request's order id",
      checked: true,
    },
    {
      id: "one-charge",
      label: "🧪 Two identical requests leave one charge",
      note: "Run it with the provider's test card.",
    },
  ]}
/>
```

- **In the design**, `label` and `note` are plain text (`design.md`, "Glyphs and lead-ins"), so each label opens with its glyph alone and carries no backticks; `checked: true` marks only an item the request reports as done.
