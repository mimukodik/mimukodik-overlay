# Callout

- **Use it for** the messages `design.md` ("Callouts") gives each tone, one message per callout.
- **Fields:** `tone` (`info`, `decision`, `risk`, `warning`, `success`), `body` (required, 1–10000, markdown). `tone` is optional in the schema and always set in the design (`design.md`, "Callouts").
- **JSON form** (unverified):

```json
{ "id": "s2-trap", "type": "callout", "data": { "tone": "warning", "body": "❗ **Keep the key stable:** a key built from the clock changes on every retry and charges twice." } }
```

- **MDX form** (catalogue); the body is the markdown between the tags:

```mdx
<Callout id="example-callout" tone="info">

This recap is informational; reviewers still inspect the diff.

</Callout>
```

- **In the design**, the body opens with its lead glyph and a bold label, then one or two short paragraphs or one list. Plan draws a tone as a coloured bar with no icon, so the glyph names the kind (`design.md`, "Callouts").
