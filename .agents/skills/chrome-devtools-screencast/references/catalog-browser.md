# Visual catalog browser

Read this when the user asks to open or browse the animation catalog, such as "open the animation catalog" or "nyisd meg a katalogust nekem". It needs no recorder setup. Searching from the command line, usage records and the rules for choosing an animation are in [catalog.md](catalog.md).

## Contents

- [Open it](#open-it)
- [What the page shows](#what-the-page-shows)
- [Preview modal](#preview-modal)

## Open it

Run this **Node.js** entry point from the skill folder on macOS:

```sh
node scripts/catalog-browser.mjs
node scripts/catalog-browser.mjs --source hyperframes --out /tmp/animation-catalog.html
```

- Options: `--out PATH`, `--source ID` and `--catalog PATH`. An unknown option exits 2 with a JSON error on stdout.
- It generates one self-contained dark Hungarian/English page from the saved snapshot, then calls macOS `open` with one literal absolute filename.
- The default output is an owned temporary directory; delete it after use.
- When `open` cannot start, the command exits 1 with the error on stderr; when `open` itself fails, it exits with `open`'s status. Either way the HTML is already written at the `--out` path (or the default temporary path).
- On Linux, generate without a GUI: `node scripts/catalog.mjs html --out /tmp/animation-catalog.html` (also takes `--source`).
- Generation, rendering, search and navigation perform no fetch or LLM call. Explicit preview clicks can load remote media or sandboxed demos; external source links access their websites.

## What the page shows

- **Tree**: a collapsible video-role tree with real upstream tag, import or name subcategories under each source.
- **Search**: the header search matches names, tags and English/Hungarian descriptions accent-insensitively (AND across words). Every available category or query match appears on the same view; there is no pagination. The query persists by default across category and subcategory navigation, language and grid/list changes; an opt-in switch clears it only on actual navigation to a different category or subcategory.
- **Names and descriptions**: official names and IDs stay original; the full individual animation descriptions are stored in both languages, and the original English source description is separately expandable. Missing or stale translations are labelled honestly.
- **Cards and list rows** show local-adaptation, idea-only or no-reference status, compact compatibility badges, a copyable stable ID and the license. "Live-page adaptation" identifies a native composition needing adaptation, "CSS element" scopes CSS motion to an owned element, and "React port" requires a page-compatible port; these badges do not mark implementation.
- Grid/list preserves search, category, language and open tree groups. Source, metadata and license links open separate pages; preview buttons open a modal in this page.
- Only verified matching demos are labelled as animation demos; posters are labelled still images. Animate.css uses its named interactive picker: select the card's official name there.
- The user picks an animation by its ID, for example "use `hyperframes:component:inline-highlight`"; [catalog.md](catalog.md#choose-only-when-requested) sets what happens next.

## Preview modal

- Every preview click checks the stable record ID, current source revision, recomputed target fingerprint and exact record target before assigning media. Iframes load the audited `visual.url`; an optional `embed.url` may only repeat that exact URL. Nested motion proof must identify the same URL apart from its fragment and the exact named picker or component. Native payloads must identify the exact official `/public/catalog/{kind}s/{name}.json`, with positive finite duration and distinct finite playback times. Missing, malformed or stale evidence yields the unavailable state without loading a target.
- Verified posters use an image and verified video containers use a video element. Native demos fetch the exact official item JSON and run its `data.html` in an opaque `allow-scripts` sandbox using the external pinned `@hyperframes/player@0.8.114` runtime from jsDelivr. This click-only preview dependency is separate from the dependency-free UI; no effect is installed into the recording skill and no usage is marked.
- Native readiness requires the current wrapper's positive-duration, advancing-time handshake; media or player errors and bounded timeouts stay unavailable. The video path becomes ready on `loadeddata`; error or timeout stays unavailable.
- Closing aborts pending fetches and removes or stops the iframe, video, timers and listeners. Close pauses the video, removes its `src`, calls `load()` to reset it and returns focus; disposed or failed callbacks cannot restore readiness.
- The live cross-origin iframe cannot reliably expose its DOM, playback, CSP or XFO errors to the parent; its `load` event is **not** proof. Even with saved audit evidence, the modal states that current playback is unconfirmed; it never claims ready from load. Missing embed proof is unavailable.
- The dialog has a named close button, initial focus, inert background and focus return. Parent and native preview Escape/Tab are handled, including the native player's inner frame. Foreign page keyboard events can stay inside that page: use **Close preview** to exit; full inner-frame Escape and focus trapping is not promised. No preview automatically opens a new tab.
