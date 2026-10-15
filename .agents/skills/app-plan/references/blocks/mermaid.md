# Mermaid

- **Use it for** what Mermaid's grammar says more clearly than a layout: `sequenceDiagram` for calls between parties in order, `flowchart TD` for a decision or a process (`design.md`, "Diagrams and code"). Not for an architecture map, which is a `diagram`.
- **Fields:** `source` (required, 50000), `caption` (400, plain text).
- **JSON form** (unverified):

```json
{ "id": "s1-calls", "type": "mermaid", "data": { "source": "sequenceDiagram\n  autonumber\n  actor U as 👤 Shopper\n  participant S as 🛒 Checkout\n  participant P as 💳 Payments\n  U->>S: Pay\n  S->>P: Charge with the order id as key\n  P-->>S: The first charge, once\n" } }
```

- **MDX form** (lint), self-closing, with `source` as a JSON string attribute:

```mdx
<Mermaid id="s1-calls" source={"sequenceDiagram\n  autonumber\n  actor U as 👤 Shopper\n  participant S as 🛒 Checkout\n  participant P as 💳 Payments\n  U->>S: Pay\n  S->>P: Charge with the order id as key\n  P-->>S: The first charge, once\n"} />
```

- **Syntax to write** (unverified):
  - Labels are quoted and open with a glyph, `A["🟧 Service A"]`, and `<br/>` breaks a line inside one.
  - An edge label is quoted too, `-->|"<label>"|`; a dotted edge is `-.->`, a thick one `==>`.
  - A question is a diamond, `Q{"<question?>"}`; an actor is a stadium, `U(["👤 <role>"])`.
  - `subgraph G["📁 <group>"]` … `end` groups nodes.
  - A literal `<` or `>` in a label is written `&lt;` or `&gt;`.
  - `sequenceDiagram` takes `autonumber` on its second line, and `actor` and `participant` lines open with a glyph.
