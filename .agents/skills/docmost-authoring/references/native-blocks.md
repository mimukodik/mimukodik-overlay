# Native Docmost block recipes

Use these when the content benefits from them; they are not a page template.
Docmost 0.95.0 supports the following HTML shapes in its client and server
schemas. [Authoring examples](https://docs.mimukodik.hu/s/work/p/t2CwI0cQMC)
contains native examples whose saved structure was
read back through MCP. Browser appearance requires a separate check.

## Author through the available tool

Use ordinary Markdown for simple content. Use `format: "html"` for these
structured blocks. The current MCP advertises JSON writes but this installation
rejects them with `Invalid content format`; JSON readback works. Preserve
existing block IDs and comments when editing, as described in SKILL.md.

### Callouts

```html
<div data-type="callout" data-callout-type="note">
  <p><strong>Decision.</strong> The accepted choice and its reason.</p>
</div>
```

Valid types: `default`, `info`, `note`, `success`, `warning`, `danger`.
Use `note` for a decision or assumption and `warning` for a material risk;
write the meaning in the text. `decision` and `risk` are Plan tones, not native
Docmost types. Label recommendations as proposed until accepted. If the block
does not survive readback, use a labelled blockquote.

### Two-column comparisons

```html
<div data-type="columns" data-layout="two_equal">
  <div data-type="column">
    <p><strong>Current</strong></p>
    <p>The behavior being changed.</p>
  </div>
  <div data-type="column">
    <p><strong>Proposed</strong></p>
    <p>The intended behavior.</p>
  </div>
</div>
```

Each column can contain supported blocks. Use a table when readers compare
the same criteria across options. Prefer full width for long code or a crowded
diagram. Do not nest columns or use them just to fill horizontal space.

### Collapsible supporting detail

```html
<details>
  <summary>Supporting rationale</summary>
  <div data-type="detailsContent">
    <p>Secondary detail that can be skipped on the first read.</p>
  </div>
</details>
```

Keep the recommendation, material risks, acceptance and open questions outside
collapsed content. Use descriptive labels; repeated toggles are not a tab UI.

## Useful substitutions for Plan components

- Tabs: labelled collapsible sections for secondary material, columns for
  simultaneous comparison, or ordinary headings when all content matters.
- Annotated code/API viewers: short code examples with adjacent notes and
  parameter/response tables. Link the PR for interactive diffs and line comments.
- Data-model viewer: Mermaid ER for relationships and a table for field details.
- Question forms: one Open Questions section with labelled options and a
  recommendation. Collect answers through comments or the agent conversation;
  avoid fake submit buttons or checkboxes that imply an approval workflow.
- UI sketches: a requested UX design is a rendered picture of the screen, an
  image in the page or a link to an existing visual, never a diagram; a small
  Mermaid block diagram stays for rough screen regions when no design is asked
  for. Prototype development is a separate task. A picture made for the page
  is opened and looked at before the page is handed over, and where the
  environment offers no way to look at an image or to read its size, report
  that boundary rather than claiming the picture was checked.

After saving, read JSON and check `callout` and its `type` attribute,
`columns` with `column` children, and `details` containing `detailsSummary`
and `detailsContent`. Check text, links and existing IDs too. Readback verifies
structure; browser inspection verifies appearance and interaction.

Source: [Docmost 0.95.0 editor extensions](https://github.com/docmost/docmost/tree/v0.95.0/packages/editor-ext/src/lib).
