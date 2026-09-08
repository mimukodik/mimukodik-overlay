# Mermaid in Docmost

Mermaid is the default when a plan benefits from a diagram, not a requirement
for every plan. Put each visual beside the question it answers. Keep labels
short, explain non-obvious notation, and split a crowded visual by concern.
Use a table or prose if it communicates the same point more simply.

## Choose the notation for the question

| Reader's question | Suitable Mermaid type |
| --- | --- |
| What happens next, or which branch is taken? | Flowchart |
| Who calls whom, in what order, including retries or responses? | Sequence |
| Which states exist, and what permits a transition? | State (`stateDiagram-v2`) |
| How do stored entities relate, with what cardinality? | ER |
| How do types, interfaces or classes relate? | Class |
| What are the system boundaries, components and connections? | Architecture or C4; a grouped flowchart for a simpler dependency view |
| How is a topic broken down? | Mindmap; tree view for a strict hierarchy |
| What does a person experience across stages? | User journey |
| What happened when? What work overlaps or depends on other work? | Timeline for milestones; Gantt for durations and dependencies |
| How do measured values change or compare? | XY for trends/bars; pie for a few parts of a whole; Sankey for weighted flows; radar for comparable dimensions; treemap for hierarchical proportions |
| How do options compare on two meaningful dimensions? | Quadrant |
| What specialized relationship matters? | Requirement for traceability; Git graph for branching; packet for bit layout; block for spatial grouping; event modeling, Ishikawa, Venn or Wardley when their notation fits |

Use real values and dates, or explicitly label illustrative data. Do not invent
scores, percentages or schedules to fill a chart. A comparison table is usually
better than unsupported quantitative precision. Kanban is available, but live
execution status belongs in Linear rather than a second board in the plan.

## Author an editable native diagram

Use a fenced `mermaid` code block. For HTML writes use
`<pre><code class="language-mermaid">…</code></pre>` and HTML-escape the
diagram text. Read back that the saved node has language `mermaid` and the
complete source, including frontmatter. Do not substitute a screenshot.

Prefer this frontmatter for types whose renderer supports the hand-drawn look:

```mermaid
---
config:
  look: handDrawn
---
stateDiagram-v2
  [*] --> Waiting
  Waiting --> Running: capacity available
  Running --> Done: result recorded
  Done --> [*]
```

`handDrawn` is a **look**, not a theme. Leave `theme` unset so Docmost chooses
colors for light/dark mode. Do not force a font or custom palette. The pinned
renderers support hand-drawn flowcharts, state, class, ER and requirement
diagrams, among others; it is not universal (for example, sequence diagrams
use their own rendering). Keep the appropriate type in its native appearance
when the look is unavailable. Do not distort the notation to obtain a style.

Check rendering in Docmost when browser access is available: labels, contrast,
clipping and legibility at page width. A saved code block, successful parse or
upstream example does not establish correct appearance in the live editor.
Report that boundary when only structural or source verification was possible.

## Installation boundaries

Checked 2026-09-08: Berek deploys `docmost/docmost:0.95.0`; that release pins
Mermaid **11.15.0**. Its editor passes Mermaid code directly to `mermaid.render`
and sets the theme from the UI color scheme, without a diagram-type allowlist.
The table above reflects bundled types, not live visual acceptance of each one.
Recheck the deployed version and integration before relying on newer syntax.

The bundled registry also contains newer specialist types; use the pinned
version's syntax, including any `-beta` identifiers, rather than assuming the
latest online examples work. Optional integrations are separate: this Docmost
renderer does not register ELK layouts, external ZenUML or custom icon packs.
Do not prescribe `layout: elk`, ZenUML or external icons without checking that
the installation has gained that support. Built-in architecture icons are fine.

Sources:

- [Docmost 0.95.0 client dependencies](https://github.com/docmost/docmost/blob/v0.95.0/apps/client/package.json)
- [Docmost Mermaid renderer](https://github.com/docmost/docmost/blob/v0.95.0/apps/client/src/features/editor/components/code-block/mermaid-view.tsx)
- [Mermaid 11.15.0 diagram registry](https://github.com/mermaid-js/mermaid/blob/mermaid%4011.15.0/packages/mermaid/src/diagram-api/diagram-orchestration.ts)
- [Pinned rendering tests](https://github.com/mermaid-js/mermaid/tree/mermaid%4011.15.0/cypress/integration/rendering)
