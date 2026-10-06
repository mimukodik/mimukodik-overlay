# Plan blocks the design uses

The blocks every plan and recap is built from: when each is right, its fields, how to write it into `content.blocks` and into a folder's `plan.mdx`, and its place in the design (`design.md`). Every other block and surface Plan has is in `blocks-more.md`.

Contents: Verification marks · Every block · Rich text · Table · Callout · Checklist · Code · Code tabs · Annotated code · Diff · Diagram · Mermaid · File tree · Data model · API endpoint · OpenAPI spec · JSON explorer · Wireframe · Question form · Canvas

## Verification marks

Each write form carries one mark:

- **stored**: written through the Plan MCP to a scratch plan in this form and read back identical with `get-visual-plan`. No form in this catalogue carries it.
- **catalogue**: copied verbatim from the authoring examples `get-plan-blocks` returns. Plan generates those from its own serializer and round-trips each through its strict parser, so the form imports as this block; how it renders is not measured.
- **lint**: passed the Plan CLI's offline lint (`plan local check` on `@agent-native/core` 0.193.0), and nothing stronger. The mark records how the form was checked; no step of a write runs that lint. It reads few tags: it caught a checklist item or a question with no `id` and a question with no `mode`, and it passed a `Columns` block, an unclosed `<RichText>`, a callout `tone` outside the five, a `Table` whose `columns` was a string, and rich text holding a literal `\n`. It proves little.
- **unverified**: not measured. Every structured JSON form here carries this mark, since none has been written through the Plan MCP. Write it only when the block is needed, and read the document back before relying on it.

What an entry says about how Plan renders a field, as markdown or as plain text that prints `**` as typed, was read in Plan's source rather than seen in a document, and is unverified.

**Fields** lists a block's `data` from its published schema (`get-plan-blocks`, `format: schema`): a number is a maximum length in characters, `a–b` a length range, `n items` a maximum count, and a field not marked required is optional.

**An MDX form keeps its blank lines exactly as shown.** A tag with markdown between its opening and closing tags (`<RichText>`, `<Callout>`, `<Endpoint>`, `<Diagram>`) needs a blank line after the opening tag and before the closing one: without them the tag is parsed as inline text inside a paragraph rather than as a block (read in Plan's source).

## Every block

- **The blocks go into `content.blocks` in reading order, each in the form `round-trip.md` ("Writing a plan") gives**, which also sets the limits on its `id` and the object the blocks go in. A block's `type` is its type, and its `data` holds the fields its entry below lists.
- **`title`, `summary` and `editable` stay unset.** They sit beside `data` on every block; a `title` is replaced by a `###` heading above the block (`SKILL.md`, "The frame"), and the design has no use for the other two.
- **In MDX a block is its component tag, with `id` and every `data` field as attributes of that one tag**: text as `"…"`, anything else inside braces, such as `{1}`, `{true}` or `{[…]}`. Each entry names its tag.
- **Four `data` fields take another attribute name in MDX**, because their own name is an envelope field: the `summary` of `api-endpoint` is `dataSummary`, and the `title` of `file-tree`, `json-explorer` and `openapi-spec` is `dataTitle` (`get-plan-blocks`, "Data fields with a different MDX attribute name"). Under the bare name the value lands in the envelope and the block's own heading stays empty, with no error. In JSON the field keeps its own name.
- **Those `data.title` fields are a heading inside the block, and the design leaves them unset**, because the `###` heading above the block already names it.

## Rich text

- **Use it for** every heading, rule, paragraph, list and procedure: rich text is the document's prose, and every other block stands between rich-text blocks. Not for content `design.md` ("From content to block") gives a block of its own, such as a table, a callout or a command.
- **Fields:** `markdown` (required, 100000). `get-plan-blocks` publishes no schema for `rich-text`; this one is read in Plan's source (unverified).
- **The markdown holds real line breaks**: in JSON as `round-trip.md` ("Writing a plan") gives them, and in MDX as prose written on real lines, never with a typed `\n`.
- **Markdown only**: Plan renders rich text as GitHub-flavoured markdown and prints HTML inside it as text (`design.md`, "No raw HTML").
- **JSON form** (unverified):

```json
{ "id": "s2-intro", "type": "rich-text", "data": { "markdown": "---\n\n## 🔁 2. Why a retry never charges twice\n\nThe retry sends the order id as its key, so the payment provider returns the first charge.\n\n### 2.1 🔧 The key the retry sends" } }
```

- **MDX form**: prose written at the top level as plain markdown becomes a rich-text block (lint). `<RichText id="…">` … `</RichText>` is only for prose whose block `id` other content refers to (`get-plan-blocks`, "MDX prose and component syntax"), in this form (catalogue):

```mdx
<RichText id="example-rich-text">

### Summary

Adds per-block salvage so one bad block never blanks a recap.

</RichText>
```

### Paragraph

- **Use it for** the sentence or two no block in the document says (`design.md`, "Prose").
- **Write** plain text on one line, with a blank line before and after (catalogue). A single line break folds into a space (`SKILL.md`, "Steps"), so a paragraph is never wrapped by hand.

### Heading

- **Use it for** sections (`##`), subsections and block headings (`###`). The document title is not a heading: it goes in `title` (`SKILL.md`, "The frame").
- **Write** `## ⚡ 0. In short`, `### 3.1 <title>` (catalogue for the `###` form). `design.md` ("Headings and rules") sets the numbering, the glyph, where a block's heading goes, and that no deeper level is used.

### Divider

- **Use it for** the break between two `##` sections, nowhere else.
- **Write** `---` on its own line, first in its rich-text block or with a blank line above it (unverified); `design.md` ("Headings and rules") says why.

### Bulleted list

- **Use it for** one item's properties, a mechanism in parts, the bullets of `0. In short`; three or more items with shared attributes become a table instead.
- **Write** `- ` at the start of each item, and two spaces of indent for a nested item (unverified). Each item opens with a glyph and a bold lead-in.

### Numbered list

- **Use it for** a procedure, one step per item (`design.md`, "Steps").
- **Write** `1. `, `2. ` … (unverified). A step's code is a fenced block right under the step at the left margin, and the next step then carries its real number, as `design.md` ("Steps") sets.

### Link

- **Use it for** an issue, pull request, branch, plan or document the text rests on; the ones the whole document rests on go on the opening callout's 🔗 line (`SKILL.md`, "The frame").
- **Write** `[<glyph> <title>](<URL>)` (unverified). The link text is a title, never the bare address, because a reader running down the lines reads titles, not addresses.

### Bold, italic, strikethrough, inline code

- **Bold** `**…**` for lead-ins and one key term in a sentence; **inline code** `` `…` `` for everything a reader types or looks up (`design.md`, "Glyphs and lead-ins").
- **Italic** `*…*` and **strikethrough** `~~…~~` (unverified) are rare: italic for a term being defined, strikethrough for something withdrawn that the reader must still see was there.

## Table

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

## Callout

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

## Checklist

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

## Code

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

## Code tabs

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

## Annotated code

- **Use it for** a file whose key lines each need a note, and for a map of the files a change turns on: one block per file, all under one `###` heading that names the map (`design.md`, "From content to block"). Not for a file with nothing to note, which is a `code-tabs` tab.
- **Fields:** `code` (required, 100000), `filename` (400), `language` (40), `annotations` (80 items), each `lines` (required: one line or a range counted from 1, `"3"` or `"3-5"`), `label` (160, plain text), `note` (required, 1–4000, markdown).
- **The code keeps its whitespace exactly**, as in "Code".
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

## Diff

- **Use it for** a change to a file's code. Both sides are one block, with `mode: "split"` when they are read against each other (`design.md`, "Side by side").
- **Fields:** `before` (required, 100000), `after` (required, 100000), `filename` (400), `language` (40), `mode` (`unified`, `split`), `annotations` (80 items), each `side` (`before`, `after`), `lines` (required, as in "Annotated code"), `label` (160, plain text), `note` (required, 1–4000, markdown).
- **Several changed files are one `diff` each**, with its `filename`, under its own `###` heading: no tab or column container groups them, and nothing narrows a top-level block, so `split` keeps the full width (`get-plan-blocks`, "Multiple diffs").
- **The code keeps its whitespace exactly**, as in "Code".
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

- **In the design**, each `note` opens with its glyph and a bold lead-in, as in "Annotated code".

## Diagram

- **Use it for** what connects to what, who reads what, layers, or a structure before and after (`design.md`, "Diagrams and code"). Not for calls in order or a branching decision, which read more clearly as `mermaid`, and not for a screen or a UI flow, which is a `wireframe` or the canvas (a UX design takes the format `design.md` ("Design format") sets, whether the request asks for it or the plan makes it on its own).
- **Fields:** `html` (100000), `css` (50000), `caption` (600, plain text), `frame` (`auto`, `show`, `hide`), `renderMode` (`wireframe`, `design`), and the older `nodes` (80 items), `edges` (120 items) and `notes` (40 items), which the design does not use.
- **Write `html` and `css`**, built from Plan's classes and coloured only through `--wf-*` tokens (`design.md`, "Diagrams and code"). `frame` stays unset: a plan and a recap already draw a diagram framed, the same result as the `show` that `get-plan-blocks` names for a recap's before and after. `renderMode` stays unset too, unless the request explicitly asks for a polished, production-like visual (`get-plan-blocks`, "Visual frames", "Visual fidelity and renderMode").
- **JSON form** (unverified):

```json
{ "id": "s1-flow", "type": "diagram", "data": { "html": "<div class=\"diagram-panel\" data-rough><div class=\"diagram-node\">🛒 Checkout<br><span class=\"diagram-muted\">web/checkout.ts</span></div><div class=\"diagram-node\">🔁 Retry<br><span class=\"diagram-muted\">server/orders.ts</span></div><div class=\"diagram-node\">💳 Payments</div></div>", "css": ".diagram-panel { display: flex; gap: 12px; }" } }
```

- **MDX form** (catalogue), the HTML and the CSS as fenced blocks between the tags:

````mdx
<Diagram id="example-diagram" caption="Recap import flow.">

```html
<div class="diagram-panel" data-rough><div class="diagram-node">Diff</div><div class="diagram-node">Recap blocks</div><div class="diagram-node">Published recap</div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; }
```

</Diagram>
````

- **In the design**, each node opens with its glyph and a short name, with the detail on a second line; a compared subject keeps its colour square; the diagram opens the section it explains (`design.md`, "Diagrams and code").

## Mermaid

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

## File tree

- **Use it for** a directory layout, or the files a change touches (`design.md`, "From content to block"). Not for files whose code is the point, which are `code-tabs` or `annotated-code`.
- **Fields:** `entries` (required, 1–200 items), each `path` (required, 1–500, slash-separated), `change` (`added`, `modified`, `removed`, `renamed`), `note` (2000, plain text), `snippet` (50000), `language` (40); `title` (180; `dataTitle` in MDX).
- **JSON form** (unverified):

```json
{ "id": "s3-tree", "type": "file-tree", "data": { "entries": [{ "path": "server/orders.ts", "change": "modified", "note": "🔧 Builds the retry key from the order id" }, { "path": "config/retry.yaml", "change": "added", "note": "📄 The retry limits" }] } }
```

- **MDX form** (catalogue):

```mdx
<FileTree
  id="example-file-tree"
  dataTitle="Files touched"
  entries={[
    {
      path: "server/plan-content.ts",
      change: "modified",
      note: "Added per-block salvage.",
    },
    {
      path: "server/plan-block-examples.ts",
      change: "added",
      note: "New canonical authoring examples.",
    },
  ]}
/>
```

- **In the design**, each `note` opens with its glyph alone (`design.md`, "Glyphs and lead-ins"); a change is the entry's `change`, which Plan draws as a badge, never a word in the note; and `dataTitle` is left out ("Every block").

## Data model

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

## API endpoint

- **Use it for** one HTTP endpoint. A changed contract is two blocks under their own `###` headings (`design.md`, "Side by side"); a whole API is an `openapi-spec`.
- **Fields:** `method` (required: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS`), `path` (required, 1–500), `summary` (400, plain text; `dataSummary` in MDX), `description` (20000, markdown), `auth` (200), `deprecated` (boolean), `change` (`added`, `modified`, `removed`, `renamed`), `params` (60 items), `request`, `responses` (40 items). Each param: `name` (required, 1–160), `in` (required: `path`, `query`, `header`, `body`), `type` (120), `required` (boolean), `description` (1000, plain text), `change`, `was` (400). `request`: `contentType` (160), `example` (20000). Each response: `status` (required, 1–40), `description` (1000, plain text), `example` (20000), `change`.
- **JSON form** (unverified):

```json
{
  "id": "s2-endpoint",
  "type": "api-endpoint",
  "data": {
    "method": "POST",
    "path": "/v1/orders",
    "summary": "Create an order",
    "description": "🔧 **Idempotent:** a retry with the same key returns the first order.",
    "auth": "Bearer token",
    "params": [{ "name": "Idempotency-Key", "in": "header", "type": "string", "required": true, "change": "added" }],
    "responses": [{ "status": "201", "description": "Created" }, { "status": "409", "description": "The key was reused with a different body" }]
  }
}
```

- **MDX form** (lint); the description is the markdown between the tags:

```mdx
<Endpoint id="example-api-endpoint" method="POST" path="/v1/messages" dataSummary="Create a message" auth="Bearer token" params={[
  {
    "name": "idempotency-key",
    "in": "header",
    "type": "string"
  },
  {
    "name": "model",
    "in": "body",
    "type": "string",
    "required": true,
    "description": "Model id."
  }
]} request={{
  "contentType": "application/json",
  "example": "{ \"model\": \"<model id>\", \"messages\": [] }"
}} responses={[
  {
    "status": "200",
    "description": "OK",
    "example": "{ \"id\": \"msg_1\" }"
  },
  {
    "status": "429",
    "description": "Rate limited"
  }
]}>

Creates a message and returns the assistant response.

</Endpoint>
```

- **In the design**, the description opens with its glyph and a bold lead-in; what a change added, altered or renamed is `change` and `was`, never a word in a description.

## OpenAPI spec

- **Use it for** a whole API (`design.md`, "From content to block"). One endpoint is an `api-endpoint`.
- **Fields:** `spec` (required, 400000: a complete OpenAPI 3 or Swagger 2 document, as a JSON string), `title` (200; `dataTitle` in MDX).
- **JSON form** (unverified):

```json
{ "id": "s2-api", "type": "openapi-spec", "data": { "spec": "{\"openapi\": \"3.0.0\", \"info\": {\"title\": \"Orders API\", \"version\": \"1.0.0\"}, \"paths\": {\"/v1/orders\": {\"post\": {\"summary\": \"Create an order\", \"responses\": {\"201\": {\"description\": \"Created\"}}}}}}" } }
```

- **MDX form** (catalogue):

```mdx
<OpenApi
  id="example-openapi-spec"
  dataTitle="Messages API"
  spec={
    '{\n  "openapi": "3.0.0",\n  "info": { "title": "Messages API", "version": "1.0.0" },\n  "paths": {\n    "/v1/messages": {\n      "post": {\n        "summary": "Create a message",\n        "responses": { "200": { "description": "OK" } }\n      }\n    }\n  }\n}'
  }
/>
```

- **In the design**, `dataTitle` is left out ("Every block").

## JSON explorer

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

- **In the design**, `dataTitle` is left out ("Every block").

## Wireframe

- **Use it for** one screen or UI state inside a section, such as a recap's before and after, when the request does not ask for a UX design and the screen is not one a plan makes on its own judgement (`design.md`, "Design format"), under its own `###` heading; two states are two blocks (`design.md`, "Side by side"). A requested UX design uses this block only where its format is HTML (`design.md`, "Design format"); beside a picture a plan makes on its own judgement this block may stand only where the request names HTML (`design.md`, "Design format"); a flow of screens the request asks for goes on the canvas ("Canvas").
- **Fields:** `surface` (required: `desktop`, `mobile`, `popover`, `panel`, `browser`), `html` (40000), `css` (20000), `caption` (400, plain text), `frame` (`auto`, `show`, `hide`), `renderMode` (`wireframe`, `design`), `skeleton` (boolean), `screen` (200 items: a kit tree).
- **Write `html`, a semantic HTML fragment, never the kit tree in `screen`.** The authoring example `get-plan-blocks` gives for this block is a kit tree (`<Screen>` holding `<Row>`, `<Sidebar>`, `<NavItem>` …), while its authoring rules require `data.html` and keep kit trees for old plans; follow the rules. Scoped styles go in `css`, never in a `<style>` tag, colours only through `--wf-*` tokens (`design.md`, "Diagrams and code"), and the fragment holds no `<html>`, `<head>`, `<body>` or `<script>` tag (unverified; read in Plan's source).
- **A page-like screen** (`browser`, `desktop`) gives its outer element padding and centres its content in a wrapper such as `width:100%;max-width:720px;margin-inline:auto` (`get-plan-blocks`, "Page alignment").
- **`frame` stays unset**: a plan and a recap already draw a wireframe framed, the same result as the `show` that `get-plan-blocks` names for a recap's before and after. `renderMode` stays unset too, unless the request explicitly asks for a higher-fidelity, pixel-accurate or production-like mockup: "clean" or "minimal" does not (`get-plan-blocks`, "Visual frames", "Visual fidelity and renderMode").
- **The label is the `###` heading above, never text inside the HTML** ("Before" and "After" included), and a wireframe in a recap shows real product content (`round-trip.md`, "Writing a recap").
- **JSON form** (unverified):

```json
{ "id": "s4-after", "type": "wireframe", "data": { "surface": "desktop", "html": "<main class=\"page\"><div class=\"body\"><h1>Order placed</h1><p>We charged your card once.</p><button>View order</button></div></main>", "css": ".page { padding: 32px; } .body { width: 100%; max-width: 720px; margin-inline: auto; }" } }
```

- **MDX form** (lint): a `<Screen>` inside `<WireframeBlock>`, with `html` and `css` as JSON string attributes:

```mdx
<WireframeBlock id="s4-after">
  <Screen surface="desktop" html={"<main class=\"page\"><div class=\"body\"><h1>Order placed</h1><p>We charged your card once.</p><button>View order</button></div></main>"} css={".page { padding: 32px; } .body { width: 100%; max-width: 720px; margin-inline: auto; }"} />
</WireframeBlock>
```

- **In the design**, the heading above carries the glyph and names the state (`### 2.2 🟩 After`), and the screen shows the product's own words.

## Question form

- **Use it for** the questions the reader should answer: one form, last in the document, under `### ❓ Open questions` (`SKILL.md`, "The frame").
- **Fields:** `questions` (required, 1–40 items), each `id` (required, 1–120), `title` (required, 1–260, plain text), `mode` (required: `single`, `multi`, `freeform`), `subtitle` (700, plain text), `options` (40 items), `allowOther` and `required` (booleans), `placeholder` (240, plain text); each option `id` (required, 1–120), `label` (required, 1–220, plain text), `detail` (800, plain text), `recommended` (boolean), and `wireframe` or `diagram`, a preview in that block's `data` shape (unverified); `submitLabel` (80, plain text).
- **JSON form** (unverified):

```json
{
  "id": "open-questions",
  "type": "question-form",
  "data": {
    "questions": [
      { "id": "retry-limit", "title": "How many times may a payment be retried?", "mode": "single", "options": [
        { "id": "three", "label": "Three times", "detail": "The payment provider's own limit.", "recommended": true },
        { "id": "five", "label": "Five times" }
      ] },
      { "id": "keep", "title": "What else must a retry keep?", "mode": "freeform" }
    ]
  }
}
```

- **MDX form** (lint):

```mdx
<QuestionForm
  id="open-questions"
  questions={[
    {
      id: "retry-limit",
      title: "How many times may a payment be retried?",
      subtitle: "The payment provider allows three retries.",
      mode: "single",
      options: [
        {
          id: "three",
          label: "Three times",
          detail: "The payment provider's own limit.",
          recommended: true,
        },
        {
          id: "five",
          label: "Five times",
          detail: "Needs the provider to raise its limit.",
        },
      ],
      required: true,
    },
    {
      id: "keep",
      title: "What else must a retry keep?",
      mode: "freeform",
      placeholder: "Fields, headers or limits",
    },
  ]}
  submitLabel="Send answers"
/>
```

- **In the design**, questions and options are plain text (`design.md`, "Glyphs and lead-ins"); the recommended option carries `recommended: true` rather than a word in its label, and `subtitle` holds the one line of context a question needs.

## Canvas

- **Use it for** a canvas, storyboard, UI, screen or product flow, or visual comparison the request asks for (`get-plan-blocks`, "Canvas storyboards"): Plan draws the canvas above the document (read in Plan's source) as artboards on a board the reader pans and zooms, and the document below keeps this design (`design.md`, "From content to block"). Not for one screen in a section, which is a `wireframe` (a UX design takes the format `design.md` ("Design format") sets, requested or the plan's own), and not for architecture or data flow, which is a `diagram` below the canvas.
- **It is not a block**: it is `content.canvas`, beside `content.blocks`, or a folder's `canvas.mdx`. `get-plan-blocks` gives its rules ("Canvas storyboards", "Canvas fit") but no schema, so the fields below are read in Plan's source (unverified).
- **Fields:** `frames` (40 items: the artboards), each `id` (required, 1–120), `label` (180), `surface` (as in "Wireframe"), `wireframe` (a `wireframe` block's `data`) or `blockId` (the id of a `wireframe` block in the document), `height` (at least 80), and `x`, `y`, `width`, `order`; `flow` (80 items), each `from` and `to` (required: frame ids) and `label` (100); `annotations` (80 items), each `id` (required), `text` (required, 1–2000), `title` (180), `targetId` (a frame id), `placement` (`top`, `right`, `bottom`, `left`, or a corner such as `top-right`); `title` (180); `sections` (40 items). A frame with a `label` and neither a `wireframe` nor a `blockId` is rejected.
- **Each artboard's `wireframe` is semantic HTML in `html`**, as "Wireframe" sets, never a kit tree or kit components such as `<Card>` or `<Btn>` inside `<Screen>`, which Plan keeps for old plans only and draws worse on the canvas; a picture artboard holds only the image (`design.md`, "Design format").
- **Artboards do not scroll**: a screen taller than its surface gets a larger `height` on its artboard, its width unchanged, so no row or footer is cut off (`get-plan-blocks`, "Canvas fit").
- **An annotation is a note beside one frame**, placed with `targetId` and `placement`, without a `type` or coordinates, which Plan keeps for free markup (unverified).
- **The value of `content.canvas`** (unverified):

```json
{
  "title": "🛒 Checkout",
  "frames": [
    { "id": "cart", "label": "🛒 Cart", "surface": "browser", "wireframe": { "surface": "browser", "html": "<main class=\"page\"><h1>Your cart</h1><button>Pay</button></main>", "css": ".page { padding: 32px; }" } },
    { "id": "paid", "label": "🧾 Order placed", "surface": "browser", "wireframe": { "surface": "browser", "html": "<main class=\"page\"><h1>Order placed</h1><p>We charged your card once.</p></main>", "css": ".page { padding: 32px; }" } }
  ],
  "flow": [{ "from": "cart", "to": "paid", "label": "Pays" }],
  "annotations": [{ "id": "cart-note", "targetId": "cart", "placement": "right", "text": "Pay sends the order id as the retry key." }]
}
```

- **`canvas.mdx`** (lint):

```mdx
<DesignBoard title="🛒 Checkout">
  <Artboard id="cart" label="🛒 Cart" surface="browser">
    <Screen surface="browser" html={"<main class=\"page\"><h1>Your cart</h1><button>Pay</button></main>"} css={".page { padding: 32px; }"} />
  </Artboard>

  <Artboard id="paid" label="🧾 Order placed" surface="browser">
    <Screen surface="browser" html={"<main class=\"page\"><h1>Order placed</h1><p>We charged your card once.</p></main>"} css={".page { padding: 32px; }"} />
  </Artboard>

  <Annotation id="cart-note" targetId="cart" placement="right" text="Pay sends the order id as the retry key." />

  <Connector from="cart" to="paid" label="Pays" />
</DesignBoard>
```

- **In the design**, each artboard's `label` opens with its screen's glyph and names the state, a compared subject keeps its colour square, and a sequence the reader must click through adds a prototype (`blocks-more.md`, "Prototype").
