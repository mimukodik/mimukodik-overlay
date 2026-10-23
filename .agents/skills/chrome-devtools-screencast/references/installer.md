# Serving and installing the scripts

Read this to serve the page scripts, install them in the page, pick the cursor style, or install on a page whose Content Security Policy forbids `eval` or the fetch.

## The page scripts

| File                    | What it is                                                                                                                               |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/overlay.js`    | Cursor, click ripple, 3D key caps, captions, text highlight, hand-drawn circle: `window.__demoCursor`                                    |
| `scripts/intro.js`      | Floating intro card (problem, solution or both), floating red end card, and the sync mark the sounds are placed by: `window.__demoIntro` |
| `scripts/panels.js`     | The Network and Console panels, drawn in the page: `window.__demoPanels` ([panels.md](panels.md))                                        |
| `scripts/storyboard.js` | Plays a whole demo from one step list: `window.__demoStory` ([storyboard.md](storyboard.md))                                             |
| `scripts/vendor/`       | The panels' footer sculpture and the three.js license it ships with                                                                      |

Each file is one function expression whose header comment is its full API.

## Serve

```sh
node scripts/trim.mjs serve
```

Run it in the background. It serves the skill's `scripts/` folder read-only on `http://127.0.0.1:8765/`, prints one JSON line `{"serving": "http://127.0.0.1:8765/", "root": …, "timeout": …}` and stops after `--timeout` seconds (3600 by default; `--host` and `--port` change the address). It sends `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Private-Network: true` and `Cache-Control: no-store`, so the page's cross-origin and private-network fetches succeed, and answers anything but GET, HEAD and OPTIONS with 405.

## The installer

For a new take, run this `evaluate_script` call after `serve` has printed its address and the generated preflight has proved empty story storage ([execution.md](execution.md#preserve-the-used-story-and-capture-evidence)). Replace only `base` when the script server listens elsewhere. For an active navigation continuation, use the generated `installer-<start>` capture instead, so its actual resume result is retained ([navigation.md](navigation.md)).

```js
async () => {
  const base = "http://127.0.0.1:8765/";
  const load = async (f) =>
    (0, eval)(
      "(" + (await (await fetch(base + f, { cache: "no-store" })).text()) + ")",
    )({ base });
  const r = {
    overlay: await load("overlay.js"),
    intro: await load("intro.js"),
    story: await load("storyboard.js"),
    panels: await load("panels.js"),
  };
  if (window.__demoStory.pending())
    r.resumed = await window.__demoStory.resume();
  return r;
};
```

It returns each script's `{ installed, version, reused }`. The panels install hidden. An older version found on the page is uninstalled when a newer one installs.

## Cursor style

A fresh overlay uses the Mac cursor: a black arrow with a white outline. To select the white arrow, call `() => window.__demoCursor.setStyle('current')` after installation; `'mac'` switches back, and any other value throws a `TypeError`. Same-version reuse keeps the choice. A fresh install after navigation defaults to Mac, so reapply a requested choice before the saved suffix resumes: put the call after the four installs and before the installer's `pending()`/`resume()` branch.

## Strict pages

**On a page whose Content Security Policy forbids `eval` or the fetch**, read the four unmodified files in order: `scripts/overlay.js`, `scripts/intro.js`, `scripts/storyboard.js`, `scripts/panels.js`. Submit each entire function expression as the `function` of its own exposed `evaluate_script` call, including the actual schema's required page identifier. Do not use an eval or fetch wrapper, edit the files, or change CSP. If direct installation itself fails, report the failed install rather than starting a take.

Pass `panels.js` its optional `{ base }` only if the actual tool schema supports an object argument. An `args` array of DOM UID strings cannot carry that object; omit it and install with the file's default options instead. Without `base`, or when its footer-module fetch is blocked, the footer shows the wordmark alone: disclose that degradation.

Separate direct installs do not auto-resume. For a verified active take after its same-origin navigation, follow [execution.md](execution.md#preserve-the-used-story-and-capture-evidence)'s continuation identity and suffix checks, then use its generated `resume-<original suffix start>` capture through the transfer helper exactly once after all four installs. Do not resume unrelated saved work, start a second recording or rerun the entire storyboard. For a new take, run that reference's empty-storage preflight before installation, then start and run once.
