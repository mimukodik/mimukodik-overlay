# Other Plan blocks

Every block and surface Plan has beyond the ones in `blocks.md`: when each is right, when it is not, how to write it, and where it sits in the design. The marks stored, catalogue, lint and unverified, and the notation under **Fields**, mean what `blocks.md` ("Verification marks") says.

Contents: Custom HTML · Image · Implementation map · Legacy wireframe · Visual questions · Prototype · Other markdown in rich text · Comments

## Custom HTML

- **Use it for** an HTML fragment shown as it renders when that rendering is itself the content, such as an email template the request is about. Not for a screen, which is a `wireframe` or the canvas (a UX design takes the format `design.md` ("Design format") sets, whether the request asks for it or the plan makes it on its own), not for a structure, which is a `diagram`, and not for a badge, a folding section or columns, which the design replaces (`design.md`, "No raw HTML").
- **Fields:** `html` (required, 100000), `css` (50000), `caption` (400, plain text), and no other field. The fragment holds no `<html>`, `<head>`, `<body>`, `<script>`, `<style>`, `<iframe>` or `<form>` tag and no `on…=` handler attribute (unverified; read in Plan's source); styles go in `css`. Plan draws it in a sandboxed frame.
- **JSON form** (unverified):

```json
{ "id": "s2-email", "type": "custom-html", "data": { "html": "<article class=\"mail\"><h2>Your order is placed</h2><p>We charged your card once.</p></article>", "css": ".mail { padding: 24px; }" } }
```

- **MDX form** (lint), self-closing, with `html` and `css` as JSON string attributes:

```mdx
<HtmlBlock id="s2-email" html={"<article class=\"mail\"><h2>Your order is placed</h2><p>We charged your card once.</p></article>"} css={".mail { padding: 24px; }"} />
```

- **In the design**, the `###` heading above names what the fragment is, and a `code` block after it gives the source when the reader copies it.

## Image

- **Use it for** a picture that is itself the content: a screenshot of what the reader will see, a chart that is the result. Not for decoration, and not for a diagram, which is a `diagram` or `mermaid` block written as text. A requested UX design that names no format is one of these (`design.md`, "Design format"). So is each screen a plan makes on its own judgement, a captured before included (`design.md`, "Design format").
- **`get-plan-blocks` lists no `image` block**; the `create-visual-plan` type list has one ("asset/URL image"), and its fields are read in Plan's source (unverified).
- **Fields:** `alt` (required, 1–400), `url` (2000), `assetId` (1–200), `caption` (400, plain text), `fit` (`contain`, `cover`); `url` or `assetId` is required.
- **An image reaches a document as a file sent with the write, or as an address the reader's browser can open.** `create-visual-recap` takes image files, base64-encoded and keyed by file name, under `mdx["assets/"]`, and the image's `url` is then `assets/<file>` (measured through the Plan MCP on a scratch recap: the file is stored, and the block reads back as a `rich-text` block whose markdown is an image holding the stored file's address, not as an `image` block). `create-visual-plan` and `update-visual-plan` take files under `assets`, keyed the same way, only where their schema lists that input, and `url` is then `assets/<file>` too (unverified; read in Plan's source). That input is also what makes an `<img src="assets/<file>">` inside a wireframe's HTML show the file, as the rule on screenshots and images in `get-plan-blocks` sets out on an instance that has one. Where the schema lists no such input, neither tool takes a file: `url` is an address, and an image with no address is left out, which the message that gives the user the document's link says. Image bytes are never written into a document as a `data:` address, and an image is never shrunk or recompressed to fit a field. When a write's result reports a file as not stored, its image is missing from the document: send a smaller capture, the part of the screen that matters, rather than a degraded one. In a folder, the file goes in `assets/` and `url` is `assets/<file>` (unverified). `assetId` names a file already stored in Plan and is not written, because each of these routes names the image through `url`. An image is never replaced by a `wireframe`, other HTML or a placeholder, whatever stopped it (`design.md`, "Design format").
- **An image is checked on the file itself before any write carries it, each one, a smaller capture sent again included.** Open the final file and look at it at full size, never judging it from a thumbnail, its file name or its size on disk: nothing is cut off at an edge, nothing overflows or overlaps what it sits in, the copy is the copy the document is about, prices and other figures are legible, and no data the reader should not see is in the frame. Read a tall image in sections, and look at the right and bottom edges of every image, because a whole-image view hides a cut edge. Where the image is a capture of a rendered page, read its pixel size from the file and compare it with what was requested, times the scale factor it was requested at: a viewport capture equals the viewport's width and height; a full-page capture equals the viewport's width and is at least as tall as the viewport, as tall as the page at that width; a capture of one region equals that region's width and height. Where the environment reports the page's layout width, read it just before and just after the capture: both readings equal the viewport width. A right size does not show that the page fitted it: a layout that widens only while the capture runs leaves the size as requested and cuts content off at the edge, which only the look shows. An image drawn rather than captured has no requested viewport, so the look is the whole check. An image that fails is not sent: fix the cause where the image was made (the mockup, the page or the capture), take it again, capturing less rather than worse (the viewport or the region that matters, never a shrunk or a recompressed file), and make and check again every image the fix changes, a smaller new capture included. One that still fails is left out as `design.md` ("Design format") sets for a file not stored. Where the environment offers no way to look at an image or to read its size, the reply that gives the document's link names which images were not looked at or not measured, and no message calls them checked.
- **JSON form** (unverified):

```json
{ "id": "s1-shot", "type": "image", "data": { "url": "<image URL>", "alt": "The checkout page after a retry, with one charge listed" } }
```

- **MDX form** (lint):

```mdx
<Image id="s1-shot" url="assets/checkout-after-retry.png" alt="The checkout page after a retry, with one charge listed" />
```

- **In the design**, a glyph-led line above it says what to look at, and `alt` says what the image shows.

## Implementation map

- **Write none**: a new file list is a `file-tree` (`blocks.md`, "File tree"). `get-plan-blocks` lists no `implementation-map`; `create-visual-plan` can make one when it splits `planText` or `markdown` into sections, which `SKILL.md` ("Writing through the Plan MCP") rules out, and Plan draws it as a `file-tree` of its files (unverified; read in Plan's source).
- **Fields**, for reading one an older plan holds (unverified; read in Plan's source): `files` (required, 1–80 items), each `path` (required, 1–500), `note` (required, 1–2000), `title` (180), `language` (40), `snippet` (50000).

## Legacy wireframe

- **Write none**: `legacy-wireframe` is the region-based wireframe older plans hold, and the `create-visual-plan` type list says not to author it new. A screen is a `wireframe` with `html` (`blocks.md`, "Wireframe"), unless it belongs to a requested UX design (`design.md`, "Design format"), or to one a plan makes on its own judgement.
- **Fields**, for reading one an older plan holds (unverified; read in Plan's source): `regions` (80 items), each a positioned box with `id`, `kind`, `label`, `x`, `y`, `width` and `height`; `viewport` (`desktop`, `tablet`, `phone`), `template`, `caption` (400).

## Visual questions

- **Write none**: `visual-questions` (tag `<VisualQuestions>`) is deprecated, and `get-plan-blocks` says to prefer `question-form`, which takes the same questions and options. Every open question goes in the one `question-form` (`blocks.md`, "Question form").

## Prototype

- **Use it for** a sequence of screens the reader must click through, when the request asks for a prototype, something clickable or a flow the reader has to feel: Plan shows it above the document beside the canvas, whose artboards stay (unverified). Not for screens the reader only looks at, which are the canvas (`blocks.md`, "Canvas"); a UX design the reader only looks at, requested or the plan's own, takes the format `design.md` ("Design format") sets.
- **It is not a block**: it is `content.prototype`, or a folder's `prototype.mdx`, and `get-plan-blocks` gives no schema for it, so the fields below are read in Plan's source (unverified).
- **Fields:** `screens` (required, 1–16 items), each `id` (required, 1–120), `html` (required, 40000), `css` (20000), `title` (180), `summary` (500), `surface` (as for a wireframe), `renderMode`, `state` (24 items of `label` and `value`); `transitions` (80 items), each `from` and `to` (required: screen ids), `label` (120), `trigger` (240); `initialScreenId` (a screen id); `title` (180), `brief` (800), `surface`.
- **A control that moves to another screen carries `data-goto="<screen id>"`** in its HTML (`get-plan-blocks`, "Wireframes"), and a screen that is also on the canvas keeps the same HTML and CSS in both (`get-plan-blocks`, "Payload integrity"). The HTML follows `blocks.md` ("Wireframe").
- **The value of `content.prototype`** (unverified):

```json
{
  "initialScreenId": "cart",
  "screens": [
    { "id": "cart", "title": "🛒 Cart", "surface": "browser", "html": "<main class=\"page\"><h1>Your cart</h1><button data-goto=\"paid\">Pay</button></main>", "css": ".page { padding: 32px; }" },
    { "id": "paid", "title": "🧾 Order placed", "surface": "browser", "html": "<main class=\"page\"><h1>Order placed</h1><p>We charged your card once.</p></main>", "css": ".page { padding: 32px; }" }
  ],
  "transitions": [{ "from": "cart", "to": "paid", "label": "Pays", "trigger": "Clicks Pay" }]
}
```

- **`prototype.mdx`** (lint):

```mdx
<Prototype initialScreenId="cart">
  <PrototypeScreen id="cart" title="🛒 Cart" surface="browser" html={"<main class=\"page\"><h1>Your cart</h1><button data-goto=\"paid\">Pay</button></main>"} css={".page { padding: 32px; }"} />

  <PrototypeScreen id="paid" title="🧾 Order placed" surface="browser" html={"<main class=\"page\"><h1>Order placed</h1><p>We charged your card once.</p></main>"} css={".page { padding: 32px; }"} />

  <PrototypeTransition from="cart" to="paid" label="Pays" trigger="Clicks Pay" />
</Prototype>
```

- **In the design**, each screen's `title` opens with its glyph and names the state, as a canvas artboard's `label` does.

## Other markdown in rich text

Plan renders these inside a `rich-text` block, and the design uses them rarely or never (`design.md`, "No raw HTML", gives what HTML becomes).

- **Quote**: `> ` before each line (unverified), for someone's exact words that the document needs verbatim and that run longer than a line, such as a decision in the user's words: `> 💬 **<name>:** "<words>"`. Never a warning, a note or an aside, which are callouts (`design.md`, "Callouts"), and never a short quote, which stays inside the sentence in quotation marks.
- **Task list**: `- [ ] ` renders tick boxes the reader cannot tick (unverified), so items the reader ticks off are a `checklist` block (`blocks.md`, "Checklist").
- **Pipe table**: renders, but a table is a `table` block (`blocks.md`, "Table"), because a pipe table stays text inside a rich-text block, where reading back finds no `columns` to compare (`round-trip.md`, "Reading back").
- **Footnotes**: `[^1]` in the text and `[^1]: <text>` at the end of the block (unverified), only for a precise citation tied to one word of prose, in a document whose request asks for sources, where a source column does not fit.

## Comments

- **Comments are for people reviewing a document in Plan**; a write never adds one, so `create-visual-plan`'s `comments` stays unset, because what the document says belongs in its blocks, where every reader sees it.
