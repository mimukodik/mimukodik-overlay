---
name: chrome-devtools-screencast
description: Record demo videos of web pages and apps through the Chrome DevTools MCP screencast, with scripted cursor, captions and sounds. Use for video recording, screen recording, screencast, demo video, animation, walkthrough or bug-report video of a web page or app, and animation catalog requests. Not for desktop, terminal or native-app recording, or editing existing videos.
license: MIT
---

# Chrome DevTools screencast

Experimental: the scripts and numbers here come from measured recordings, but the skill has not yet been used on real work. Say so when you hand over a video, and report what broke.

- **Every effect is drawn live in the page while the screencast records**: cursor, click ripple, 3D key caps, captions, highlights, circles, the intro card, the Network and Console panels, the end card. Nothing is added in editing afterwards, except the sounds `trim.mjs` mixes in from the page's own event log.
- A screencast captures page pixels only, so the real mouse and the real DevTools never show; the scripts draw them in the page.
- A recording costs a handful of tool calls, so the care goes into the storyboard, not into the calls.

Paths are relative to this skill's folder. Tool names (`evaluate_script`, `click`, `screencast_start`) are the chrome-devtools MCP's own; find their harness-specific callable names on the `chrome-video-recorder` server first. Each script's header comment is its full API: read it before using a call no reference shows.

## Requirements

- The `chrome-video-recorder` MCP server (chrome-devtools-mcp with Chrome's built-in recorder at the take's frame rate, 30 by default and up to 60 only when the user asks, headless: Full HD by default, 4K on request), shipped by the plugin.
- `ffmpeg` and `ffprobe` on `PATH` for finishing; Node.js 26.10.0 or newer with `npx`. The shipped `.mjs` commands need no install.

## Which reference to open

Open only the row that matches the situation.

| Situation                                                                                      | Open                                                                                                       |
| ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| The recorder server, its flags, tool names and Chrome profile                                  | [setup.md](references/setup.md)                                                                            |
| Bug reproduction or working feature demo                                                       | [story-compiler.md](references/story-compiler.md)                                                          |
| Writing or fixing any other storyboard: step list, options, validation errors, `run()` API     | [storyboard.md](references/storyboard.md)                                                                  |
| Intro card modes, end card, `endWait`                                                          | [intro-and-end.md](references/intro-and-end.md)                                                            |
| Typing after a click that replaces DOM (`waitFor`), scrolling an inner container (`scrollBy`)  | [waits-and-scrolling.md](references/waits-and-scrolling.md)                                                |
| A demo over two pages (`navigate` step)                                                        | [navigation.md](references/navigation.md)                                                                  |
| Network and Console panels                                                                     | [panels.md](references/panels.md)                                                                          |
| 4K, tablet or mobile screen size, landscape, back to desktop                                   | [screen-sizes.md](references/screen-sizes.md)                                                              |
| A raw template to start from, the worked example, rehearsing on the test page                  | [templates.md](references/templates.md)                                                                    |
| Element names, variants and their current calls                                                | [ui-elements.md](references/ui-elements.md)                                                                |
| Serving and installing the scripts, cursor style, a page whose CSP forbids `eval` or the fetch | [installer.md](references/installer.md)                                                                    |
| Every take: the used-story snapshot, the transfer helper, receipts, navigation continuation    | [execution.md](references/execution.md#preserve-the-used-story-and-capture-evidence)                       |
| Choosing model and effort for an executor or for graphics work                                 | [execution-model.md](references/execution-model.md)                                                        |
| Preparing a handoff packet for an executor                                                     | [execution-packet.md](references/execution-packet.md)                                                      |
| The copyable prompt for a fresh executor                                                       | [executor-prompt.md](references/executor-prompt.md)                                                        |
| An app that ignores synthetic clicks: separate effect calls with real MCP clicks and keys      | [manual-effects.md](references/manual-effects.md), [execution-trusted.md](references/execution-trusted.md) |
| The user asks for the used story's name, file or steps                                         | [story-report.md](references/story-report.md)                                                              |
| `trim.mjs` subcommands, options, exit codes, a failed finishing step                           | [pipeline.md](references/pipeline.md)                                                                      |
| Fields of `make.json`, the trim report or the sound report                                     | [pipeline-reports.md](references/pipeline-reports.md)                                                      |
| The event log, how click and typing sounds are placed, a missing or late sound                 | [sounds.md](references/sounds.md)                                                                          |
| Measured alignment and motion figures, checking a sound against its frame by hand              | [measurements.md](references/measurements.md)                                                              |
| Searching the animation catalog, a chosen catalog ID or link, a request for a new animation    | [catalog.md](references/catalog.md)                                                                        |
| Opening or browsing the animation catalog visually                                             | [catalog-browser.md](references/catalog-browser.md)                                                        |

**A catalog-only request** (open, browse or search the catalog) needs no recorder, recording or finishing: follow the catalog reference alone.

## Record

1. **Prepare the story.** For a bug reproduction or feature demo, compile it with `scripts/story-build.mjs` ([story-compiler.md](references/story-compiler.md)); otherwise copy a raw template from `assets/storyboards/` and replace every `TODO` ([templates.md](references/templates.md)). Every omitted step is absent from the video. Use the existing recording-script APIs; a catalog animation enters only as [catalog.md](references/catalog.md) allows.
2. **Preserve the used story** before every take: `node scripts/story-build.mjs prepare --input <used-input.json>`, then load the snapshot's unchanged `transferFunction` ([execution.md](references/execution.md#preserve-the-used-story-and-capture-evidence)). The input's `execution.screen` names the screen size: leave it out for Full HD, and set `4k`, `tablet`, `tablet-landscape` or `mobile` only when the user asks for that size ([screen-sizes.md](references/screen-sizes.md)). For a handoff, fill the packet ([execution-packet.md](references/execution-packet.md)).
3. **Serve the scripts** with `node scripts/trim.mjs serve`, in the background.
4. **Set the screen, then open the page.** On the tab you record, run `transferFunction(tools, 'size-0', snapshot)` and `transferFunction(tools, 'size-1', snapshot)`: they resize and emulate the page to the snapshot's screen. When the packet names `fpsTool`, run `transferFunction(tools, 'fps', snapshot)` right after them, before the app is loaded: it sets the take's frame rate. The used input's `execution.fps` names the take's frame rate and its `execution.quality` the take's compression level: 30 fps and `standard` unless the user asked for something else ([setup.md](references/setup.md)). Then load the app with `navigate_page`, bring it to its starting state and run `transferFunction(tools, 'preflight', snapshot)`; a compiled story also submits its unchanged `preflightFunction`. A page at another size or device pixel ratio returns `ok: false` from `preflight`, and `start` is then refused with a message that names both screens.
5. **Install all four scripts in one `evaluate_script` call** ([installer.md](references/installer.md)).
6. **Start the screencast** through `transferFunction(tools, 'start', snapshot)`, then capture `page-0` through the same helper.
7. **Play the storyboard in ONE call** through `transferFunction(tools, 'run-0', snapshot)`. It validates every step before playing any: a `TypeError` naming `storyboard step <i>` means nothing played. It resolves `{ done: true, steps, ms, clicks, keys }`, or `{ navigated, at, remaining }` on a `navigate` step: keep recording, continue on the destination ([navigation.md](references/navigation.md)) and run step 8 only after the last segment returns `done`. A packet with a trusted plan replaces `run-0` with its `trusted-<i>`, `check-<i>` and `end` calls ([execution-trusted.md](references/execution-trusted.md)); a compiled story whose `requiresTrustedPacket` is true never plays through `run-0`.
8. **Check, save the log, then stop.** Submit a compiled story's unchanged `outcomeFunction`. Save the event log with `evaluate_script`, function `() => window.__demoEvents`, `filePath` an absolute path inside the MCP's workspace roots such as `<recording folder>/events.json`. Verify the file was written, then stop through `transferFunction(tools, 'stop', snapshot)`.

A failed take keeps any retrievable log and raw file, is stopped when possible and is reported as a failure. Repair or retry only within the packet's or the user's explicit authority.

## Finish

```sh
node scripts/trim.mjs make raw.mp4 --events events.json --out out/ --fps <FPS> --quality <QUALITY>            # Full HD
node scripts/trim.mjs make raw.mp4 --events events.json --out out/ --scale 2 --fps <FPS> --quality <QUALITY>  # 4K, tablet or mobile
```

`out/rec-final.mp4` is the video to hand over. `make` takes the take's frame rate and its compression level: `--fps <FPS>` is the value of `execution.fps` and `--quality <QUALITY>` the value of `execution.quality`. `make` exits 1 unless five checks pass: no freeze longer than the hold is left (`freezes`), every click and annotated intro key found its frame (`unsnapped` is 0), the end card shows for at least 3.0 s (`end_card_s`), the video was recorded at the scale `--scale` names (`record_scale`, default 1 for Full HD; pass `--scale 2` for a 4K, tablet or mobile take), and the page kept one size and device pixel ratio through the take (`screen_stable`). It prints and writes `out/make.json`.

**Look at the result before handing it over**: open `out/qa/sheet.png` and every frame `make.json` lists under `qa/`, and look for anything the storyboard did not intend. Run a single `trim.mjs` step only to redo or inspect that step ([pipeline.md](references/pipeline.md)).

Produce a story report only when the user asks for one ([story-report.md](references/story-report.md)): without a request, no extra report, file, offer or question, and no ZIP.

## Limitations

- **Typing sounds come only from the intro's typed lines, the storyboard's `type` and `key` steps and a real `press_key`.** Typing into the app's own field makes no sound.

## Do not

- If the `chrome-video-recorder` tools are not available in this session, tell the user that the recorder is not available and stop. Do not install, add or replace a server, and do not record through another one.
- Do not add an effect after recording: every effect is scripted in the page during the take.
- Do not edit, shorten or wrap a script's text before installing it.
- Do not start the screencast before the installer has run, or play the storyboard before the screencast.
- Do not call `emulate` or `resize_page` yourself, not even to test: the screen is set only by the prepared `size-0` and `size-1` calls, and a changed size fails `preflight`, the navigation checks or `make`.
- Do not split the storyboard into several calls: a pause between two calls stays in the video.
- Do not call `screencast_stop` before the event log is saved on a successful take: the log lives in the page. Failed-take recovery may stop after preserving any retrievable log, and is reported as a failure, including no-play validation or log persistence failure.
- Do not pass the raw recording to `trim` or `sound`: give it to `make`, or `convert` it first.
- Do not choose an unimplemented catalog animation on your own: it needs the user's permission and their decision from page-rendered images or video.
- Never set `execution.fps` above 30 unless the user asked for that frame rate, and never choose `high` or `lossless` quality unless the user asked for it.
