# Reading back, rewriting, and the import file

Contents: What the markdown export changes · Rewriting a page from the export · The import file

## What the markdown export changes

`get_page` returns markdown unless asked otherwise, and that export differs from what is stored:

| Stored | The markdown export shows |
| --- | --- |
| A table's header row | An empty header row (`\|     \|     \|`), then the real header as the first body row |
| A note callout | `:::note`, which a markdown write turns into info |
| A status badge | Its text only |
| Columns | The columns' content one after the other |
| A child page list | Nothing |
| `-` after inline code, `3.` at the start of a cell | `\-`, `3\.`: backslash escapes, harmless if written back |

**To see what the export hides, ask for another format.** `get_page` with `format: html` shows header cells as `<th>`, callout types as `data-callout-type` and badges as `data-type="status"` with their colour; `format: json` shows every block, columns and the child page list included, at many times the size of the markdown. A block from `blocks-more.md` without a markdown form (an embed, uploaded media, a mention) is checked the same way; what its markdown export shows is unverified. `format: json` is for reading only: `update_page` with `format: json` fails with `Invalid content format`, even on the JSON `get_page` just returned for the same page, so a page is never written in it.

## Rewriting a page from the export

A `replace` built from `get_page` markdown gets these repairs first, because each difference between the export and the stored page would otherwise be written into the page:
1. **Tables.** Delete the empty header row and move the first body row into its place, above the `| --- |` line.
2. **Note callouts.** Turn each `:::note` … `:::` into the note callout's HTML form (`blocks.md`, "Callout").
3. **Badges, columns, child page list.** Restore each one that `format: html` or `format: json` shows, with its colour and layout.
4. **Collapsible titles.** Remove the backslash from each `` \` `` inside a `<summary>` tag, because written back it is stored as a literal backslash in the title.

Other backslash escapes may stay. A page sent in several calls, a rewrite included, is split only between top-level blocks, and only a rewrite's first call is a `replace`. A table whose rows are split across two `format: html` appends is stored as a table of the first call's rows with the second call's rows as a paragraph under it (row `3 | 4` becomes the text `34`), while the same table in one call is stored whole; a split through any other block is unverified.

## The import file

When the docmost MCP is missing, the page goes to a `.md` file that the user imports (`SKILL.md` says when and how to hand it over). The import turns the file's markdown into HTML with Docmost's own converter and reads that into blocks, so every form marked stored or source in `blocks.md` and `blocks-more.md` holds in the file too. The file differs from an MCP write in these ways (source):

- **The first line is `# <page title>`, and nothing comes before it.** When the file's first block is a heading of any level, the import makes it the page title and removes it from the body. A file that starts with its opening callout therefore gets its file name as the title, and one that starts with a section heading loses that heading to the title.
- **The file never opens with `---`**: the import strips everything from a leading `---` line to the next `---` line as front matter.
- **One line per paragraph, list item and callout line**, as everywhere: the import keeps a line break inside a paragraph as a hard line break.
- **Every link carries a title as its text**: a link whose text is its own address, pointing at a provider `blocks-more.md` ("Embed") names, is imported as an embedded frame.
- **The file name ends in `.md`**: the Markdown import accepts no other extension. Unless the user named the file, its name is a short hyphenated form of the page title, and a file already there is never overwritten: the name then takes `-2`, `-3` and so on. The file sits directly in the directory the user named or in the temporary directory `SKILL.md` gives, never in a subfolder such as `references/`, because a path this skill cites is one of the skill's own files, not a place to write.
- **The imported page lands at the top level of its space.** When it belongs under a parent page, the hand-over message says which one, so the user can move it there.
