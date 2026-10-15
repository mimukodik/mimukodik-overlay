# Data model

- **Use it for** entities, their fields and their relations (`design.md`, "From content to block"). Not for fields with no entity around them, such as an endpoint's parameters, which belong to its `api-endpoint`.
- **Fields:** `entities` (required, 1–60 items), each `id` (required, 1–120), `name` (required, 1–160), `fields` (required, 80 items), `note` (600, plain text), `change` (`added`, `modified`, `removed`, `renamed`); each field `name` (required, 1–160), `type` (120), `pk` and `nullable` (booleans), `fk` (200, as `<entity>.<field>`), `default` (400), `note` (600, plain text), `change`, `was` (400); `relations` (200 items), each `from` and `to` (required: entity ids), `kind` (`1-1`, `1-n`, `n-n`), `label` (160, plain text).
- **JSON form** (unverified):

```json
{
  "id": "s2-model",
  "type": "data-model",
  "data": {
    "entities": [
      { "id": "orders", "name": "orders", "fields": [
        { "name": "id", "type": "uuid", "pk": true },
        { "name": "charge_id", "type": "text", "fk": "charges.id", "nullable": true, "change": "added", "note": "Set by the first successful charge" }
      ] },
      { "id": "charges", "name": "charges", "fields": [{ "name": "id", "type": "text", "pk": true }] }
    ],
    "relations": [{ "from": "orders", "to": "charges", "kind": "1-1", "label": "charged by" }]
  }
}
```

- **MDX form** (catalogue):

```mdx
<DataModel
  id="example-data-model"
  entities={[
    {
      id: "plans",
      name: "plans",
      fields: [
        {
          name: "id",
          type: "uuid",
          pk: true,
        },
        {
          name: "owner_id",
          type: "uuid",
          fk: "users.id",
        },
        {
          name: "content",
          type: "jsonb",
        },
      ],
    },
    {
      id: "users",
      name: "users",
      fields: [
        {
          name: "id",
          type: "uuid",
          pk: true,
        },
      ],
    },
  ]}
  relations={[
    {
      from: "plans",
      to: "users",
      kind: "1-n",
    },
  ]}
/>
```

- **In the design**, what a change added, altered or renamed is its `change` and `was`, so a note never repeats them, and a note says only what the name and the type do not.
