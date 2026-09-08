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
- UI sketches: Mermaid block diagrams can show rough screen regions; Excalidraw
  or Draw.io fit free placement. Use the prototype path below when behavior
  matters. Docs MCP currently has no drawing-scene or attachment-upload action;
  use available authorized browser/API capabilities or state that limitation.

## Embed an interactive HTML prototype

The [HTML prototype example](https://docs.mimukodik.hu/s/work/p/AieASjl66C)
includes the complete source. Reuse
[task-review-prototype.html](../assets/task-review-prototype.html) for a small
dependency-free example with filtering, empty states and expandable details.
It runs locally without a build. Host through the task's authorized workflow
before embedding; the reference page states whether a live preview is available.

Docmost's native `embed` block accepts arbitrary HTTP(S) URLs through its iframe
provider. The iframe permits scripts and forms; the prototype is a separately
hosted page, not executable HTML inserted into the document body. Prefer an
existing suitable prototype or build only the interaction under discussion.
Use the task's authorized hosting workflow and access controls. If no hosting
path is available, report the missing capability rather than inventing a URL.

```html
<div data-type="embed" data-provider="iframe"
     data-src="https://prototype.example.org/review/"
     data-width="800" data-height="600"></div>
<p><a href="https://prototype.example.org/review/">Open prototype separately</a></p>
```

Replace the example URL with the actual deployed artifact. The host must permit
framing by `https://docs.mimukodik.hu`; check CSP `frame-ancestors`,
`X-Frame-Options` and the intended viewer's sign-in flow. Do not weaken access
controls to make an embed work. Keep the standalone link when framing is blocked.
Check the prototype's main interaction inside the embed when browser access is
available; saving an embed node alone does not prove that the iframe loads.

For exploratory wireframes, put a restrained sketch treatment in the prototype's
own CSS. Use readable text, neutral surfaces, thin slightly irregular borders,
one accent and generous spacing. Keep text and controls straight. For example:

```css
:root { color-scheme: light dark; --paper: #faf9f5; --ink: #292720; }
@media (prefers-color-scheme: dark) {
  :root { --paper: #25231c; --ink: #eeeadd; }
}
body { margin: 0; padding: 1rem; font: 16px/1.5 system-ui;
       background: var(--paper); color: var(--ink); }
button, input, select, textarea { font: inherit; color: inherit;
                                background: var(--paper); }
.sketch-panel { border: 1.5px solid var(--ink);
                border-radius: 5px 9px 6px 8px / 8px 5px 9px 6px;
                padding: 1rem; }
```

This is a light sketch cue, not a full hand-drawn renderer. Reuse an existing
sketch stylesheet if available; add rough.js only when actual drawn strokes
help the review. An iframe does not inherit Docmost's CSS or manual theme
selection: give the prototype its own light/dark support and verify contrast.
Use actual design tokens instead when realistic visual fidelity is the task.

After saving, read JSON and check `callout` and its `type` attribute,
`columns` with `column` children, and `details` containing `detailsSummary`
and `detailsContent`; for embeds check `src` and provider `iframe`. Check text,
links and existing IDs too. Readback verifies
structure; browser inspection verifies appearance and interaction.

Source: [Docmost 0.95.0 editor extensions](https://github.com/docmost/docmost/tree/v0.95.0/packages/editor-ext/src/lib).
