# Canvas

- **Use it for** a canvas, storyboard, wireframe, mockup, UI, screen or product flow, or visual comparison the request asks for (`get-plan-blocks`, "Canvas storyboards"): Plan draws the canvas above the document (read in Plan's source) as artboards on a board the reader pans and zooms, and the document below keeps this design (`design.md`, "From content to block"). Not for one screen in a section, which is a `wireframe`, and not for architecture or data flow, which is a `diagram` below the canvas.
- **It is not a block**: it is `content.canvas`, beside `content.blocks`, or a folder's `canvas.mdx`. `get-plan-blocks` gives its rules ("Canvas storyboards", "Canvas fit") but no schema, so the fields below are read in Plan's source (unverified).
- **Fields:** `frames` (40 items: the artboards), each `id` (required, 1–120), `label` (180), `surface` (as in `blocks/wireframe.md`), `wireframe` (a `wireframe` block's `data`) or `blockId` (the id of a `wireframe` block in the document), `height` (at least 80), and `x`, `y`, `width`, `order`; `flow` (80 items), each `from` and `to` (required: frame ids) and `label` (100); `annotations` (80 items), each `id` (required), `text` (required, 1–2000), `title` (180), `targetId` (a frame id), `placement` (`top`, `right`, `bottom`, `left`, or a corner such as `top-right`); `title` (180); `sections` (40 items). A frame with a `label` and neither a `wireframe` nor a `blockId` is rejected.
- **Each artboard's `wireframe` is semantic HTML in `html`**, as `blocks/wireframe.md` sets, never a kit tree or kit components such as `<Card>` or `<Btn>` inside `<Screen>`, which Plan keeps for old plans only and draws worse on the canvas.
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
