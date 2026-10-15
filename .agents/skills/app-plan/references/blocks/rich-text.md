# Rich text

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
