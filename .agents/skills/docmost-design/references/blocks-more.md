# Other Docmost blocks

Every block Docmost's editor has beyond the ones in `blocks.md`: when each is right, when it is not, how to write it, and where it sits in the design. The marks stored, source and unverified mean what `blocks.md` ("Verification marks") says.

Contents: To-do list · Quote · Image · Video, audio, PDF and file attachment · Embed · Math · Footnotes · Mention · Page break · Synced block · Base and Kanban · Draw.io and Excalidraw · Date, time and emoji · Underline, highlight, text colour, superscript, subscript · Alignment and indent · Comments

## To-do list

- **Use it for** a checklist the reader ticks off in Docmost: open actions, acceptance items someone will confirm. Not for a procedure, which is numbered steps, or for a reported state, which is a badge: a tick box records the reader's own progress.
- **Write** `- [ ] ` for an open item and `- [x] ` for a done one (source).
- **In the design**, each item opens with a glyph and a bold lead-in like any bullet, inside the section whose work it tracks.

## Quote

- **Use it for** someone's exact words that the page needs verbatim and that run longer than a line, such as a decision in the user's words. Not for a warning, a note or an aside, which are callouts, and not for a short quote, which stays inside the sentence in quotation marks.
- **Write** `> ` before each line (stored).
- **In the design**, the line opens with 💬 and the speaker in bold: `> 💬 **<name>:** "<words>"`.

## Image

- **Use it for** a picture that is itself the content: a screenshot of what the reader will see, a chart that is the result. Not for decoration, and not for a diagram that mermaid can draw as text. A UX design the request asks for on a page is an image by default; a request for HTML or something clickable is asked about before writing where the page cannot hold it. Ask through the harness's question tool: `AskUserQuestion` in Claude Code, `request_user_input` in Codex (Plan mode only), `ask_question` in `agy`. Where none is available (a subagent, a headless run, Codex outside Plan mode), ask in a plain message and wait for the answer.
- **Check the picture on the file itself before it goes onto the page.** Open the final image and look at it at full size, never judging it from a thumbnail, a file name or a size on disk, a tall one in sections and every one at its right and bottom edges: nothing is cut off, overflows or overlaps, the copy is the copy the page is about, and no data the reader should not see is in the frame. Where it is a capture of a rendered page, its pixel size equals what was requested, times the scale factor it was requested at (a viewport capture the viewport's width and height; a full-page capture the viewport's width and at least the viewport's height, as tall as the page; a region capture the region's width and height); a right size does not show that the page fitted it, which only the look shows. A picture that fails is replaced by one taken again, never by a shrunk or a recompressed file; a smaller new capture gets the same checks. Where the environment offers no way to look at an image or to read its size, say which pictures were not checked where the page is reported, and do not call them checked.
- **Write** `![<what the image shows>](<image URL>)` on its own line for an image at a public URL (source). An uploaded image is added in the Docmost editor; a markdown write that uploads one is unverified.
- **In the design**, a glyph-led line above it says what to look at; an image that is evidence goes inside a collapsible under the claim it proves.

## Video, audio, PDF and file attachment

- **Use them for** a file that is itself the deliverable: a recording, a signed PDF, an export. Not for something a link can point at.
- **Write** nothing for audio, PDF or an attachment in markdown: audio and PDF blocks keep only the address of a file uploaded to Docmost and drop any other (source), and a file attachment points at an uploaded file (unverified for any other address). Ask the user to upload the file in the editor, and name the section where it belongs. A video at a public address is `<video src="<URL>"></video>` on its own line (source for the form; playback from outside Docmost unverified).
- **In the design**, a 📄 lead-in line names the file and why to open it.

## Embed

- **Use it for** a live object the section is about, which the reader works inside: a board, a design, a spreadsheet, a video. Not for a page the reader may simply follow, which is a link, the lighter block.
- **Write** `<div data-type="embed" data-src="<URL>" data-provider="<provider>"></div>` on its own line (source), with `<provider>` one of `youtube`, `vimeo`, `loom`, `figma`, `miro`, `airtable`, `typeform`, `framer`, `gdrive`, `gsheets`, or `iframe` for any other address.
- **The markdown import turns a bare link into this block** when the link's text is its address and the address belongs to one of the named providers (source).
- **Docmost also has a separate YouTube block**; the embed form covers YouTube, so the design uses that one.
- **In the design**, a glyph-led line above it names what the embed shows; a section holds one embed at most.

## Math

- **Use it for** a formula. Not for a plain number or unit.
- **Write** `$<formula>$` inline and a block as `$$` on its own line, the formula, `$$` on its own line (source). **Double every backslash** in the formula (`\\frac{a}{b}`, `\\,`), because the markdown pass removes one before a punctuation mark (source).
- **Two dollar signs in prose can pair up into a formula**: a `$` that starts a word, then text, then a `$` that ends a word and is not followed by a digit (source). Put prices and shell variables in inline code, where they stay text.
- **In the design**, a block formula follows the sentence that says what it computes.

## Footnotes

- **Use them for** a precise citation or remark tied to one word of prose, on a page whose request asks for sources, where a source column does not fit. Not for sources in general, which are a table column or the sources section, and not for remarks nobody asked for.
- **Write** `[^1]` in the text and `[^1]: <text>` on its own line at the end of the page (source); Docmost numbers them and lists them at the bottom.

## Mention

- **Use it for** pointing at another Docmost page with a chip that shows its live title. Not for anything outside Docmost.
- **Write** `<span data-type="mention" data-entity-type="page" data-entity-id="<page id>" data-slug-id="<slugId>" data-label="<page title>"></span>` with the ids from `get_page` (unverified). A link (`blocks.md`, "Link") does the same job with a stored form, so it is the default.
- **A person mention** takes `data-entity-type="user"` and the person's Docmost user id (unverified); without that id, the person's name in bold does the job.

## Page break

- **Use it for** a page meant to be printed, before a part that must start on a new sheet. Not as a section separator on screen, which is the divider.
- **Write** `<div data-type="pageBreak"></div>` on its own line (source).

## Synced block

- **Use it for** the same passage kept live on several pages, edited in one place. Not for text that appears once.
- **Write** nothing for it in markdown: a synced block and its copies are created in the Docmost editor (unverified). Say in the page, with a 🔗 line, which page holds the source passage, and leave the syncing to the user.

## Base and Kanban

- **Use them for** a dataset people keep editing, as a grid or as cards on a board. Not for a table written once, which is a markdown table.
- **Write** nothing for them in markdown: they show a base page created in the Docmost editor, and they appear only where the workspace has bases (unverified).

## Draw.io and Excalidraw

- **Use them for** a diagram the user wants to draw and edit by hand. Not for a diagram written from content, which is mermaid: mermaid is text, so it is written through the MCP and reviewed like any other line.
- **Write** nothing for them in markdown: both store their drawing as an uploaded file created in the editor (unverified).

## Date, time and emoji

- **A date or a time is written as plain text**, which is what the editor's date and time commands insert (source). **A glyph is written as its character** (stored for every glyph the design uses); the editor's emoji picker is only a way to type one.

## Underline, highlight, text colour, superscript, subscript

- **Write** `<u>…</u>`, `<mark>…</mark>`, `<span style="color: <colour>">…</span>`, `<sup>…</sup>`, `<sub>…</sub>` inline (source).
- **The design does not use underline, highlight or text colour**: colour meaning belongs to callouts and badges, where it is consistent, and none of the three has a markdown form, so a markdown read-back shows plain text in their place (unverified). Superscript and subscript are for units and formulas (m², H₂O), where the Unicode character is simpler still.

## Alignment and indent

- **The design does not use them**: every block stays left-aligned and unindented, so the glyphs line up down the page. They are editor formatting with no markdown form.

## Comments

- **Inline comments are for people reviewing a page in the editor**; a page write never adds one.
