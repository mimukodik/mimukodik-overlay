# Docmost blocks the design uses

The blocks every page is built from: when each is right, how to write it inside the markdown sent with `format: markdown`, and its place in the design (`design.md`). Every other block Docmost has is in `blocks-more.md`.

Contents: Verification marks · Paragraph · Heading · Divider · Bulleted list · Numbered list · Table · Callout · Status badge · Collapsible · Columns · Code block · Mermaid diagram · Child page list · Link · Bold, italic, strikethrough, inline code

## Verification marks

Each write form carries one mark:

- **stored**: written through the MCP in this form and read back as this block.
- **source**: Docmost's own markdown converter and the block's parse rule turn this form into this block. The markdown import runs exactly that path, and the MCP has behaved the same wherever a form was read back.
- **unverified**: neither is known. Write it only when the block is needed, and read the page back before relying on it.

**An HTML form keeps its blank lines exactly as shown.** Markdown written directly against an HTML tag is not parsed as markdown, and a blank line inside a block of HTML ends it.

## Paragraph

- **Use it for** the sentence or two no block on the page says (`design.md`, "Prose").
- **Write** plain text on one line, with a blank line before and after (stored). A line break inside a paragraph becomes a hard line break (source), so a paragraph is never wrapped by hand.

## Heading

- **Use it for** sections (`##`) and subsections (`###`). The page title is not a heading: it goes in `title`.
- **Write** `## ⚡ 0. In short`, `### 3.1 <title>` (stored). Levels four to six exist (source) and the design does not use them.

## Divider

- **Use it for** the break between two `##` sections, nowhere else.
- **Write** `---` on its own line with a blank line before and after (stored). Without the blank line before it, the line above becomes a heading instead (source).

## Bulleted list

- **Use it for** one item's properties, a mechanism in parts, the bullets of `0. In short`; three or more items with shared attributes become a table instead.
- **Write** `- ` at the start of each item (stored), and two spaces of indent for a nested item (source). Each item opens with a glyph and a bold lead-in.

## Numbered list

- **Use it for** a procedure, one step per item (`design.md`, "Steps").
- **Write** `1. `, `2. ` … A code block may follow a step at the left margin, and the next step then carries its real number (`3. `), which Docmost stores as a list that starts at that number (stored).

## Table

- **Use it for** three or more items with shared attributes, options compared on the same points, and any mapping (`design.md`, "Tables"). Not for one item's properties or for a single row.
- **Write** a pipe table with the real header row first and a `| --- |` line under it (stored; the header row is stored as header cells). A cell holds inline content only: text, bold, inline code, links, badges. A literal pipe inside a cell is written `\|`.
- **Merged cells and a header column** have no markdown syntax; the design does without them.

## Callout

- **Use it for** the messages `design.md` ("Callouts") assigns to each colour, one message per callout.
- **Write** `:::info`, `:::success`, `:::warning` or `:::danger` on its own line, the body, then `:::` on its own line (stored for `info`, `success` and `warning`; source for `danger`). Any other name, `:::note` included, is stored as `info`.
- **The body ends at the first `:::` after the opening line**, so a callout cannot hold another callout or a code block that contains `:::`. The body is ordinary markdown: bold lead-ins, lists, links, code blocks, a blank line between paragraphs.
- **A note callout has no markdown name**; write its HTML form (stored):

```markdown
<div data-type="callout" data-callout-type="note">

✋ **<Label>:**

- <topic glyph> **<Item>:** <its reason>

</div>
```

The same form with `data-callout-type` set to `info`, `success`, `warning` or `danger` stores those types (source). A `data-callout-icon="<emoji>"` attribute replaces the callout's type icon (source); the design leaves it out, so the icon and the colour name the kind of message and the body's lead glyph names the message.

## Status badge

- **Use it for** a state, a verdict or a category from a small fixed set (`design.md`, "Badges").
- **Write** `<span data-type="status" data-color="green">VERIFIED</span>` inline, after a bold label or in a table cell (stored for `green`, `yellow`, `red` and `blue`). Docmost's colours are `gray`, `blue`, `green`, `yellow`, `red` and `purple` (source); a badge with no `data-color` is gray.

## Collapsible

- **Use it for** what the reader checks rather than reads (`design.md`, "Collapsing").
- **Write** this form (stored):

```markdown
<details>
<summary><glyph> <what is inside, with a count or an ID range> (expandable)</summary>
<div data-type="detailsContent">

<a table, a list, a code block>

</div>
</details>
```

## Columns

- **Use it for** two parallel artefacts the reader compares side by side: two configuration files, a before and an after. Not for prose, which reads worse in half the width.
- **Write** this form (stored for `two_equal`):

```markdown
<div data-type="columns" data-layout="two_equal"><div data-type="column">

<left column markdown>

</div><div data-type="column">

<right column markdown>

</div></div>
```

- **Other layouts** are `two_left_sidebar`, `two_right_sidebar`, `three_equal`, `three_left_wide`, `three_right_wide`, `three_with_sidebars`, `four_equal` and `five_equal`, each with that many column blocks (source).
- **In the design**, columns take the shape `design.md` ("From content to block") gives two parallel artefacts.

## Code block

- **Use it for** every command, configuration, snippet and output, and anything else the reader copies whole, such as a prompt or a template (`design.md`, "Diagrams and code").
- **Write** a fenced block with its language after the opening fence, never without one: `bash`, `yaml`, `json`, `toml` and `text` are stored, and other common language names, `markdown` among them, are highlighted too (source). The language is what picks the highlighting.
- **Fence with four backticks when the text itself holds three**, as a prompt or a markdown sample often does; a fence closes only on a fence at least as long (source).
- **Every code block shows a copy button** that copies its whole text (source), which is why anything the reader pastes elsewhere goes in one.

## Mermaid diagram

- **Use it for** a structure, a flow, a branching decision or an order of calls (`design.md`, "Diagrams and code").
- **Write** a fenced code block with the language `mermaid` (stored); Docmost draws it as a diagram.
- **Syntax that holds up:**
  - Labels are quoted and open with a glyph, `A["🟠 Service A"]`, and `<br/>` breaks a line inside one.
  - An edge label is quoted too, `-->|"<label>"|`; a dotted edge is `-.->`, a thick one `==>`.
  - A question is a diamond, `Q{"<question?>"}`; an actor is a stadium, `U(["👤 <role>"])`.
  - `subgraph G["📁 <group>"]` … `end` groups nodes.
  - A literal `<` or `>` in a label is written `&lt;` or `&gt;`.
  - `sequenceDiagram` takes `autonumber` on its second line, and `actor` and `participant` lines open with a glyph.

## Child page list

- **Use it for** a page that has child pages, last on the page under `### 📎 Subpages`.
- **Write** `<div data-type="subpages"></div>` on its own line (stored). It lists the children Docmost has, so it needs no maintenance.

## Link

- **Use it for** a page, issue, change or document the text rests on.
- **Write** `[<glyph> <title>](<URL>)` (stored); a Docmost page is `<docmost base URL>/s/<space>/p/<slugId>`. The link text is a title, never the bare URL: the markdown import turns a bare link to a video, design or document service into an embedded frame (source; `blocks-more.md`, "Embed"). The address is one the request gives or a page the session has read, never one built from a name: a source named without a full address links the part the request gives (`pnpm.io/blog`), or is its name in plain text.

## Bold, italic, strikethrough, inline code

- **Bold** `**…**` for lead-ins and one key term in a sentence; **inline code** `` `…` `` for everything a reader types or looks up (stored).
- **Italic** `*…*` and **strikethrough** `~~…~~` (source) are rare: italic for a term being defined, strikethrough for something withdrawn that the reader must still see was there.
