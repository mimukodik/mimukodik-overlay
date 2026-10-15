# Diagram

- **Use it for** what connects to what, who reads what, layers, or a structure before and after (`design.md`, "Diagrams and code"). Not for calls in order or a branching decision, which read more clearly as `mermaid`, and not for a screen or a UI flow, which is a `wireframe` or the canvas.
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
