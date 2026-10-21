---
name: chrome-devtools-screencast
description: Record, screencast or film web app demos with live on-page effects and scripted finishing. Also use for standalone video animation catalog open, browse or search requests, new demo animations, or selected catalog IDs/links.
license: MIT
---

# Chrome DevTools screencast

Experimental: the scripts and numbers here come from measured recordings, but the skill has not yet been used on real work. Say so when you hand over a video, and report what broke.

**Every effect is drawn live in the page while the screencast records**: cursor, click ripple, 3D key caps, captions, highlights, circles, the intro card, the Network and Console panels, the end card. Nothing is added in editing afterwards, except the sounds `trim.mjs` mixes in from the page's own event log. A screencast captures page pixels only, so the real mouse and the real DevTools never show; the scripts draw them in the page.

A recording costs a handful of tool calls: the installer, one storyboard call, the event log, `screencast_stop`, and one `make` command. So the care goes into the storyboard, not into the calls.

## Choose the route

Paths below are relative to this skill's folder.

- **Catalog only:** for “open the animation catalog” or “nyisd meg a katalogust nekem”, read [references/catalog.md](references/catalog.md) and run `node scripts/catalog-browser.mjs` from this folder on macOS. Linux supports HTML generation only, as that reference explains. For a requested catalog search, use its bounded `catalog.mjs search --query ...` command; English and Hungarian use the same command without a language switch. Skip recording setup and the recording/finishing steps for these requests.
- **Demo:** continue below, using existing recording-script APIs by default. A requested new animation or selected catalog ID/link routes to [references/catalog.md](references/catalog.md); browsing/searching grants no permission to install a candidate.
- **Work assignment:** before choosing an executor for a prepared storyboard or assigning graphical design/code preparation, read [references/execution.md](references/execution.md#choose-the-model-and-effort). It gives the task-specific model, effort and fresh-subagent policy without binding it to an environment.

## What you need for recording

- **The `chrome-video-recorder` MCP server**: chrome-devtools-mcp started for a 4K, 60 fps recording. The plugin ships it; a skill folder copied without the plugin needs it added by hand. Its tool names differ per harness. Read [references/setup.md](references/setup.md) when the tools below cannot be found, when setting the server up, or before recording through another chrome-devtools MCP server.
- **`ffmpeg` and `ffprobe` on `PATH`** (the screencast tools need `ffmpeg` too), **Node.js 26.10.0 or newer with `npx`** for the installed `.mjs` commands and recorder. The installed skill runs emitted JavaScript without a workspace install. Bun 1.4.2 is required only to develop/build this repository.

| File                                                    | What it is                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/overlay.js`                                    | Cursor, click ripple, 3D key caps, captions, text highlight, hand-drawn circle: `window.__demoCursor`                                                                                                                                                                                                                                                           |
| `scripts/intro.js`                                      | Floating intro card (problem, solution or both), floating red end card, and the sync mark the sounds are placed by: `window.__demoIntro`                                                                                                                                                                                                                        |
| `scripts/panels.js`                                     | The Network and Console panels, drawn in the page: `window.__demoPanels`                                                                                                                                                                                                                                                                                        |
| `scripts/storyboard.js`                                 | Plays a whole demo from one step list: `window.__demoStory`                                                                                                                                                                                                                                                                                                     |
| `scripts/story-build.mjs`                               | Compiles stories; preserves exact used source/options and captures/ingests actual execution evidence for requested reports                                                                                                                                                                                                                                      |
| `scripts/vendor/`                                       | The panels' footer sculpture and the three.js license it ships with                                                                                                                                                                                                                                                                                             |
| `scripts/trim.mjs`                                      | `serve`, `make`, and the single steps `probe`, `convert`, `trim`, `verify`, `sound`, `frames`, `sheet`                                                                                                                                                                                                                                                          |
| `assets/ui-elements.json` / `references/ui-elements.md` | Own element IDs, variants, recording-time text fields and current calls; Markdown generated by `scripts/ui-elements.mjs`                                                                                                                                                                                                                                        |
| `assets/storyboards/`                                   | `bugreport.json` (red only), `solution.json` (green only), `bugfix.json` (both), `two-pages.json`, and `test-page.json` for the test page                                                                                                                                                                                                                       |
| `assets/test-page.html`                                 | A page to rehearse effects on: light and dark sections, an inner scroller, a text field, a log showing whether each event was trusted, and three buttons that make a request: load a cart (200), check a missing coupon (404), and POST a payment, which the optional external Python standard-library fixture server `python3 -m http.server` answers with 501 |

Each script's header comment is its full API. Read it before using a call this file does not show.

## Record

The tool names below are the chrome-devtools MCP's own (`evaluate_script`, `click`, `screencast_start`); find their harness-specific callable names on the `chrome-video-recorder` server before using them.

1. **Prepare the story first.** For a bug reproduction or working feature demo, read [references/storyboard.md](references/storyboard.md#structured-bug-and-feature-stories). Run `node scripts/story-build.mjs example --type bug` (or `feature`), fill the small structured data with verified app content/operations, then `node scripts/story-build.mjs build --input <data.json>`. Generated artifacts go outside the project/installed skill by default. The compiler assembles sections/timing and validates through the current runtime; it never runs app operations or proves readiness. Use its unchanged `preflightFunction` before installation and its preserved preparation to complete [references/execution.md](references/execution.md)'s actual packet. `requiresTrustedPacket` needs that verified trusted route; generated run is blocked. For other/custom demos, copy the fitting raw template from `assets/storyboards/`, replace every `TODO` and read [references/storyboard.md](references/storyboard.md) for steps/options. Every omitted step is absent from the video.
   For element names and variants, read [references/ui-elements.md](references/ui-elements.md). An inventory ID identifies an element; supply the title and recording text separately through its documented API. Planned entries have no current call.
   Use the existing recording-script APIs by default; catalog usage distinguishes adaptations from inspiration and never promises the complete upstream look. When the user asks to browse/search the catalog, requests a new animation or chooses a catalog ID/link, read [references/catalog.md](references/catalog.md) and use its search/browser commands. An unimplemented animation must not be chosen autonomously: an agent-proposed choice needs the user's permission before selection/integration and their graphical decision from actual page-rendered images/video. After integration, mark the catalog's usage with its file/function, never line numbers, using `catalog.mjs mark-used`.
   For a prepared handoff, read [references/execution.md](references/execution.md) when preparing or executing it. Verify the storyboard and fill its execution packet before the take; prefer a fresh subagent with a less expensive suitable model and `medium` effort where supported. The parent checks the final artifacts before handover. Before every take, follow that reference's [used-source/evidence route](references/execution.md#preserve-the-used-story-and-capture-evidence): `node scripts/story-build.mjs prepare --input <used-input.json>`, choose verified inline/filePath save before execution, and retain the original complete story/options. Use the generated transfer helper for actual page/start/run/resume/trusted/stop receipts. Internal retention is mandatory; extra final identity/file/steps are independent explicit requests, all false by default.
2. **Serve the scripts** with `node scripts/trim.mjs serve`, in the background. It prints `{"serving": "http://127.0.0.1:8765/", …}` and stops after an hour.
3. **Open the page** with `navigate_page` or `new_page` and bring the app to its starting state.
4. **Install everything in one `evaluate_script` call:**
   ```js
   async () => {
     const base = "http://127.0.0.1:8765/";
     const load = async (f) =>
       (0, eval)(
         "(" +
           (await (await fetch(base + f, { cache: "no-store" })).text()) +
           ")",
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
   It returns each script's `{ installed, version, reused }`. The panels install hidden. The cursor defaults to a black Mac arrow with a white outline; select the original white arrow after installation with `() => window.__demoCursor.setStyle('current')`. Same-version reuse keeps the choice; a fresh install after navigation defaults to Mac. On a page whose Content Security Policy forbids `eval` or the fetch, see [references/storyboard.md](references/storyboard.md).
5. **Start the screencast** after installation through the snapshot's unchanged `transferFunction(tools,'start',snapshot)`. It uses the prepared actual tool and optional permitted RAW `filePath`, binds the native response's actual path in `take.json`, and preserves the original snapshot. Then capture `page-0` through the same helper. Missing/failed binding blocks run; a known own positive start still permits one recovery stop.
6. **Play the storyboard in ONE call** through `transferFunction(tools,'run-0',snapshot)`. Compiled and raw source use the same generated capture with exact original steps/options. Prepared trusted input uses the reference's ordered native/check/end calls; compiled trusted run remains blocked. The helper saves the actual tool response and envelope before returning its bounded receipt/evidence paths. Captured rejection is failed playback, even when ingestion succeeded.
   It checks every step before playing any: a `TypeError` naming `storyboard step <i>` means nothing has played. Preserve any retrievable log as failure evidence, stop the failed take and report the indexed error; repair and retry only within the packet's or user's explicit authority. It resolves `{ done: true, steps, ms, clicks, keys }`. One call, because the floating cards and the panels' live animations keep the page moving, and a pause between two calls would stay in the video.
7. **Check the outcome, save the event log, then stop.** For a compiled story, submit its read-only `outcomeFunction` and retain its DOM-check results; actual app/visual/audio QA still follows below. Call `evaluate_script` with the function `() => window.__demoEvents` and `filePath` set to an absolute path such as `<recording folder>/events.json`: the tool writes the log object as JSON, and the path has to be inside the MCP's workspace roots. A log saved from `() => JSON.stringify(window.__demoEvents)` comes back as a JSON string, which `trim.mjs` also reads. On a successful take, verify the file was written before `screencast_stop`. Use the prepared transfer helper for `stop` and retain its native receipt. If playback or log persistence fails, preserve any retrievable log and raw artifact, stop the failed take when possible and report the failure; this recovery is not a successful handover. Repair or retry only within the packet's or user's explicit authority.

A storyboard with a `navigate` step: `run()` resolves `{ navigated, at, remaining }` before the page goes, so follow the reference's generated page/suffix check and `installer-<original suffix start>` once on the destination; strict CSP installs the whole files and uses one generated direct resume capture. The screencast keeps recording across the navigation, and the event log's times still map onto the video. Keep a recording on one origin, because the saved steps and the event log live in `sessionStorage`.

## Finish

```sh
node scripts/trim.mjs make raw.mp4 --events events.json --out out/
```

`out/rec-final.mp4` is the video to hand over. `make` runs the whole finish and checks three things: no freeze longer than the hold is left (`freezes`), every click and every annotated intro key found its frame on the video (`unsnapped` is 0), and the end card shows for at least 3.0 s (`end_card_s`). It exits 1 when a check fails, and prints the report it writes to `out/make.json`.

**Look at the result before handing it over**: open `out/qa/sheet.png`, a contact sheet at one frame per second, and the frames `make.json` lists under `qa/`: every placed click, the first typed key of each intro line, and the end card's start and last frame. Look for anything the storyboard did not intend.

Only if requested, use `node scripts/story-build.mjs report --input <report-input.json>` from [execution.md](references/execution.md#preserve-the-used-story-and-capture-evidence). Independent name/file/steps requests, including later requests, use retained original source and actual evidence. Deliver only requested fields and an available actual file; partial/unknown execution is never full success. Without a request, no extra story report, file, offer or question; no ZIP is generated.

Read [references/pipeline.md](references/pipeline.md) for every step, option, report and failure. Run a single step (`convert`, `trim`, `verify`, `sound`, `frames`, `sheet`) only to redo or inspect that one step.

## Without the storyboard

For an app that ignores synthetic clicks, prepare the effects as separate calls before the take. Verify the end-card timing too: direct `__demoIntro.end()` does not inherit storyboard `run()`'s 3700 ms `endWait`. Its default hold is 2000 ms and its durations are divided by `speed`, so the preparer must supply approved end options and any wait sufficient for at least 3 s of final end card. An incomplete fallback blocks recording; do not invent a missing hold during execution.

- **Play the intro alone** and wait for it:
  ```js
  async () =>
    await window.__demoIntro.play({
      issue: "…",
      title: "…",
      problem: "…",
      solution: "…",
      highlight: "…",
    });
  ```
- **Glide, then click through the MCP**: one `evaluate_script` call, `async () => { await window.__demoCursor.moveTo('#save'); }`, then a separate `click` on that element's `uid`. The real pointer-down draws the ripple and logs the click the sound is placed by.
- **Press a real key** with `press_key`; the key caps pop on it.
- **Caption, highlight and circle** as the plan says: `window.__demoCursor.caption('…', { karaoke: true })`, `.highlight('sel', 'exact words')`, `.circle('#total', { label: 'here' })`; `caption(null)`, `clearHighlights()` and `clearCircles()` remove them.
- **End on the end card**: a sufficient separate-call example at the default `speed: 1` is `async () => await window.__demoIntro.end({ hold: 3700 })`. Await the approved end timing before saving the log and stopping.

## Limitations

- **The storyboard's `click` is synthetic** (`isTrusted` false): an app that ignores synthetic events needs "Without the storyboard". Its cursor rests 180 ms on the target before the ripple, so the click sound lands on the ripple's first frame (six measured standard clicks: −0.021 to +0.104 ms relative to it).
- **A click can finish before a framework replaces its DOM.** Insert `waitFor` on the new editable element before a following `type` or `js`; it waits for presence only. See [references/storyboard.md](references/storyboard.md) for its timeout and selector choices.
- **Typing sounds come only from the intro's typed lines, the storyboard's `type` step, its `key` steps and a real `press_key`.** Typing into the app's own field makes no sound.

## Do not

- Do not add an effect after recording: every effect is scripted in the page during the take.
- Do not edit, shorten or wrap a script's text before installing it.
- Do not start the screencast before the installer has run, or play the storyboard before the screencast.
- Do not split the storyboard into several calls.
- Do not call `screencast_stop` before the event log is saved on a successful take: the log lives in the page. Failed-take recovery may stop after preserving any retrievable log; report it as a failure, including no-play validation or log persistence failure.
- Do not pass the raw recording to `trim` or `sound`: give it to `make`, or `convert` it first.
