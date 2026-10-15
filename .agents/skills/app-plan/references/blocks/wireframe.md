# Wireframe

- **Use it for** one screen or UI state inside a section, such as a recap's before and after, when the request does not itself ask for a wireframe or a mockup, under its own `###` heading; two states are two blocks (`design.md`, "Side by side"). A flow of screens the request asks for goes on the canvas (`blocks/canvas.md`).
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
