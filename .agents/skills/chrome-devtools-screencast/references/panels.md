# The Network and Console panels

Read this when the demo shows network requests or console output.

`panels.js` draws a Network panel and a Console panel as ordinary elements of the page, in the mimukodik.hu dark palette, at the right edge of the viewport. A screencast captures page pixels only, so the real DevTools panels can never show in a recording.

**The panels are for desktop recordings only.** At a tablet or mobile size the captions say what they would show ([screen-sizes.md](screen-sizes.md#network-and-console-facts-on-tablet-and-mobile)).

- **What they list**: the `fetch` and `XMLHttpRequest` requests and the console lines made after the install: `log`, `info`, `warn`, `error`, uncaught errors and unhandled rejections.
- **What they do not list**: anything from before the install, and the requests to `base`, which are the installer's own script fetches.
- **API**: `show()`, `hide()`, `clear()` and `counts()` (which returns `{ net, log }`), plus `uninstall()`. In a storyboard, `{ "panels": "show" }`, `"hide"` or `"clear"` calls them.
- **They install hidden**, so the head of a recording stays still and `trim` can cut it; a `panels` step shows them.
- They lean three degrees and do not float. While they show, their live status dot, the footer's blinking cursor and the turning sculpture keep animating, so `trim` cannot cut a still while they are on screen. The head and tail cut ([pipeline.md](pipeline.md#what-trim-cuts)) removes the gaps, and the one storyboard call keeps those gaps from forming.
- A reload or a navigation removes them with the document: install them again and show them afterwards.
- The footer sculpture loads from `scripts/vendor/` through `base`; without it the footer shows the wordmark alone ([installer.md](installer.md#strict-pages)).
