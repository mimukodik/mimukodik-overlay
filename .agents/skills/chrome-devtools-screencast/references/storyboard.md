# The storyboard

Read this when writing or fixing a storyboard, when the installer has to run on a page with a strict Content Security Policy, or when the panels are part of the demo. `SKILL.md` ("Record") gives the flow; this file gives every step, every call and every failure.

## Contents

- [Structured bug and feature stories](#structured-bug-and-feature-stories)
- [Steps](#steps)
- [`run`, `validate`, `pending`, `resume`, `uninstall`](#run-validate-pending-resume-uninstall)
- [Navigation](#navigation)
- [The event log](#the-event-log)
- [The installer and strict pages](#the-installer-and-strict-pages)
- [The panels](#the-panels)
- [Templates](#templates)
- [A worked example](#a-worked-example)

## Structured bug and feature stories

Use `scripts/story-build.mjs` for a complete single-take bug reproduction or
working feature demo. Supply creative text and verified app actions in small
structured JSON; the compiler owns intro/end, section order, captions, reading
holds and function assembly. It uses the existing pure storyboard validator and
`assets/ui-elements.json`, without running app code. The script header owns the
full API, error and file-handling contract.

```sh
node scripts/story-build.mjs example --type bug > /tmp/bug-data.json
# Fill every TODO with verified recording-specific data; feature uses --type feature.
node scripts/story-build.mjs build --input /tmp/bug-data.json
node scripts/story-build.mjs build --input /tmp/bug-data.json --out /tmp/bug-packet.json
```

The default is a unique OS-temp work folder, outside the project and installed
skill. Explicit project/skill preservation requires `--keep-project`; it never
permits overwriting input aliases or installed source. Build validates before an
atomic replacement. Invalid data/I/O keeps the source and previous good output.
Exit 2 returns bounded JSON `{ok:false,error,path?}`; success says `syntax-valid`,
with the artifact path, type, ID and step count. Identical data produces identical
artifact bytes. Keep the final packet/video until its requested use is fulfilled.
An abrupt kill before rename can leave only this build's disposable staging
folder beside the output; it cannot publish a partial final packet.

All fields below are required unless marked optional; unknown fields and TODO
strings at any depth reject at a concrete input path. IDs, titles and text are
separate recording data, never changes to the inventory.

| Field                          | Contract                                                                                                                                                                                                                                                                                                                                           |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `schema_version`, `type`, `id` | `1`, `bug` or `feature`, nonempty recording identifier                                                                                                                                                                                                                                                                                             |
| `opening`                      | `{element,title,text}`; bug `opening.problem`, feature `opening.solution`; title and typed text nonempty                                                                                                                                                                                                                                           |
| `starting`                     | `{text,checks}`: visible explanation and nonempty read-only check list                                                                                                                                                                                                                                                                             |
| Check                          | `{selector,present?,text?,value?}`: nonempty selector and at least one assertion; exact `textContent`, exact `value` (including `""`), or boolean DOM presence. Absent checks cannot assert text/value. Presence alone does not imply visibility/readiness                                                                                         |
| `actual`, `expected`           | Bug only: separate nonempty actual error and expected behavior explanations                                                                                                                                                                                                                                                                        |
| `goal`, `result`               | Feature only: nonempty user goal and visible result explanation; bug fields reject                                                                                                                                                                                                                                                                 |
| `actions`                      | Nonempty ordered wrappers `{step,caption?,effect?,effectCheck?,trusted?}`. `step` is an existing operational step: move/click/type/wait/waitFor/scroll/scrollBy/js/key/panels/navigate. Caption is optional nonempty explanatory text. No embedded intro/end or graphical section overrides                                                        |
| `emphasis`                     | Bug `{element:"callout.circle",selector,label}`; feature `{element:"highlight.marker",selector,text}`. Nonempty target and label/exact result phrase, with no cross-type fields                                                                                                                                                                    |
| `ending`                       | `{element:"ending.default",text}` with nonempty final text                                                                                                                                                                                                                                                                                         |
| `navigation`                   | Required for navigate operations; otherwise absent/null. `{origin,destinations:[{actionIndex,url,effectIndex?}]}` with verified exact http(s) origin, absolute same-origin URLs exactly matching operations, ordered one-to-one coverage and 0-based indices. `effectIndex` is required only when that action's effect contains multiple navigates |

`key` is a visual keycap, not an app keypress. Its wrapper requires exactly one
of these preparation routes; the extensions never become runtime key options:

- `effect`: nonempty supplied non-key operational steps, plus
  `effectCheck:{selector,text,evidence}` with exact expected visible text and
  nonempty live preparation evidence. The compiler places visual key, supplied
  effects, then a read-only exact text check that rejects on failure. Verify the declared app operation from checked starting state and app source
  before recording; use a native-key comparison when available. Syntax does not
  establish app effects or native/trusted equivalence. Effects cannot contain nested keys,
  wrapper extensions or extra intro/end.
- `trusted:{evidence,plan}`: supplied unresolved route. Plan is
  `{actions:[{tool,args,expected}],end:{function,holdMs}}`: nonempty actual
  callable name/expected result/function, an argument object, and separately
  verified direct end timing of at least 3700 ms. Build preserves this data;
  it cannot verify tools, trusted semantics or end duration. Complete and verify
  the existing [execution packet](execution.md) before using this route.
  `requiresTrustedPacket:true` stays explicit; generated `runFunction` throws
  rather than playing a visual-only story.

Bug order: problem intro → starting explanation → original actions/captions →
actual-result caption and circle → expected-behavior explanation → clear → end.
Feature order: solution intro → separate goal/starting explanations → original
use actions/captions → result caption and exact marker → clear → end. Captions
use the existing pill at 2600 ms, explanation/result reading holds 1800 ms and
`runOptions.endWait` 3700 ms. Click-only input adds no type/key. Sound placement
continues to use the page's own event log, with no handwritten offsets.

The single JSON artifact contains `storyboard`, `preparation`, `runOptions`,
`preflightFunction`, `outcomeFunction` and `runFunction`. Submit read-only preflight/outcome functions unchanged. Before recording, pass
the full artifact or raw array/file and original options to the shared `prepare`
command in [execution.md](execution.md#preserve-the-used-story-and-capture-evidence).
Playback uses its generated source-bound transfer/capture functions; no per-video
array or tool-response transcription. Preflight checks starting DOM, raw pending storage (must be null)
and declared navigation origin before installation. It returns booleans and
bounded check errors, never page contents. Outcome checks target presence, exact
feature phrase containment and declared key result texts on the actual page;
key checks also occur immediately after each supplied effect. These functions
establish only their DOM assertions, not full app reproduction or video success.
If later actions intentionally replace an earlier key result, outcome failure
must be assessed against the preserved packet; do not suppress the evidence.

Navigation preparation preserves compiled and current-segment return indices,
remaining count and exact stored `{steps,opts}` suffix for every destination.
Follow [execution.md](execution.md)'s actual same-tab take/origin/epoch checks;
never infer live recording identity from this fragment, rerun the whole story
or start another take. All required starting/actual/expected/goal/result, opening,
ending, key evidence and navigation data remain in `preparation`.

## Steps

A step list is a JSON array. Every step is a plain object with **exactly one action key**; the step's other keys are that action's options. `C` is `window.__demoCursor` (overlay.js) and `I` is `window.__demoIntro` (intro.js).

| Step                                      | Options and defaults                                                                                                             | What it does                                                                                                                                                                                                                                                                                                                                          |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `{ "intro": { … } }`                      | none; the value is `play()`'s own object: `mode`, `issue`, `title`, `problem`, `solution`, `highlight`, `emoji`, `speed`, `hold` | `await I.play(value)`: default `mode: 'full'` types and strikes the red problem, then types the green solution; `'problem'` types only red and `'solution'` only green. Its backdrop snapping on in one frame is the sync mark the sounds are placed by, and `play()` starts a fresh event log, so the first step of a storyboard is always the intro |
| `{ "end": { … } }`                        | none; the value is `end()`'s own object: `text`, `speed`, `hold`                                                                 | `I.end(value)`, then holds until `endWait` ms is up, counted from the moment before `end()` was called. The card stays on screen                                                                                                                                                                                                                      |
| `{ "caption": "text" }`                   | `ms`, `style`, `karaoke`, `msPerWord`; `null` removes the caption                                                                | `await C.caption(value, opts)`                                                                                                                                                                                                                                                                                                                        |
| `{ "move": "<sel>" }`                     | `at` (an `[x, y]` pair), `ms`, `scroll`                                                                                          | `await C.moveTo(value, opts)`: glides the cursor to the element                                                                                                                                                                                                                                                                                       |
| `{ "click": "<sel>" }`                    | `after` (ms)                                                                                                                     | `await C.click(value, opts)`: the glide, a 180 ms rest on the target, the ripple and a synthetic event sequence (`isTrusted` false); counted as one click in `run()`'s result                                                                                                                                                                         |
| `{ "select": "<sel>", "text": "…" }`      | `text` required, `ms`                                                                                                            | `await C.selectText({ within: value, text, ms })`: selects text inside the element                                                                                                                                                                                                                                                                    |
| `{ "highlight": "<sel>", "text": "…" }`   | `text` required, `color`, `height`, `origin`, `ms`, `blend`                                                                      | `await C.highlight(value, text, rest)`: the yellow marker behind an exact phrase                                                                                                                                                                                                                                                                      |
| `{ "circle": "<sel>" }`                   | `label`, `labelAt`, `seed`, `pad`, `color`, `ms`, `boil` (a boolean)                                                             | `await C.circle(value, opts)`: the hand-drawn callout                                                                                                                                                                                                                                                                                                 |
| `{ "clear": "circles" }`                  | the value is `'circles'`, `'highlights'`, `'caption'` or `'all'`                                                                 | `clearCircles()`, `clearHighlights()`, `caption(null)`, or all three                                                                                                                                                                                                                                                                                  |
| `{ "type": "<sel>", "text": "…" }`        | `text` required, `msPerChar` (75), `voice` (`'problem'` or `'solution'`, `'solution'`), `sound` (`true`)                         | Focuses the element and types the text grapheme by grapheme, so the page sees a real `input` event per character and React works. Every non-space grapheme logs a `'key'` event, and the step waits for the frame that logs it, then sleeps `msPerChar` ms                                                                                            |
| `{ "key": "Enter" }`                      | `ms`                                                                                                                             | `await C.key(value, opts)`: a 3D key cap that pops, presses and rings. A visual cap, no real keypress                                                                                                                                                                                                                                                 |
| `{ "wait": 500 }`                         | the value is the number of ms, 0 or more                                                                                         | Sleeps                                                                                                                                                                                                                                                                                                                                                |
| `{ "waitFor": "<sel>" }`                  | `timeout` (3000 ms), a finite number >= 0                                                                                        | Queries immediately, then polls for DOM presence, including hidden elements. A scheduled wake at or beyond the deadline rejects before querying. With timeout 0, the one immediate query succeeds if present and times out if absent                                                                                                                  |
| `{ "scroll": "<sel>" }`                   | `block` (`'center'`)                                                                                                             | `el.scrollIntoView({ behavior: 'smooth', block })`, then sleeps 600 ms                                                                                                                                                                                                                                                                                |
| `{ "scrollBy": "<container>", "y": 800 }` | `y` required, finite signed CSS pixels; `ms` (600), finite >= 0                                                                  | Animates the selected node's contents with elapsed-time cosine easing and instant writes, preserving its initial horizontal position; the final current legal position is written before the next action                                                                                                                                              |
| `{ "js": "return 1 + 1" }`                | the value is a function body                                                                                                     | Runs it as an async function and awaits it. For anything the vocabulary does not cover                                                                                                                                                                                                                                                                |
| `{ "navigate": "https://…" }`             | none                                                                                                                             | Starts the navigation; see [Navigation](#navigation)                                                                                                                                                                                                                                                                                                  |
| `{ "panels": "show" }`                    | the value is `'show'`, `'hide'` or `'clear'`                                                                                     | `await window.__demoPanels.show()`, `hide()` or `clear()`; see [The panels](#the-panels)                                                                                                                                                                                                                                                              |

Choose the intro mode for the recording:

```json
{ "intro": { "mode": "problem", "issue": "MIM-123", "problem": "The cart total changes on every key." } }
{ "intro": { "mode": "solution", "issue": "MIM-123", "solution": "The cart total changes only with the cart." } }
{ "intro": { "mode": "full", "issue": "MIM-123", "problem": "The cart total changes on every key.", "solution": "The cart total changes only with the cart." } }
```

`issue` and the selected mode's text are non-empty strings; full mode needs both texts.
Omitting `mode` selects full. Problem mode has no strike, dimming, green line or marker
and rejects `highlight`, including an empty string. Solution mode has no red line or
strike; an optional `highlight` marks a substring of its solution. No mode has a bottom
summary row, and a `metric` option is rejected before playback. `speed` is finite and
positive; `hold` is finite ms >= 0, measured after typing and an optional marker finish,
then divided by speed. The card enters, floats without tilt and exits in every mode.
Each typed non-space grapheme logs its mode's key voice; full mode logs both. Every mode
starts a fresh event log with the same backdrop sync mark.

**Validation runs before anything plays.** An unknown key, a wrong value type, a missing required option, two action keys in one step, or a string that still contains `TODO` fails with `TypeError('storyboard step <i>: <reason>')`, where `<i>` is 0-based. A `steps` argument that is not a non-empty array throws `TypeError('storyboard: steps must be a non-empty array')`. A step that throws while playing rejects with `Error('storyboard step <i> (<action>): <message>')` and leaves the page as it is.

`scroll` is both an action and a `move` option; it only counts as a second action when it is not an option of the step's own action.

After a click schedules a framework DOM replacement, wait for the new editable element before typing or running code:

```json
[
  { "click": "#activate", "after": 0 },
  { "waitFor": "#cell input", "timeout": 3000 },
  { "type": "#cell input", "text": "42" }
]
```

`waitFor` means presence, not visibility, enabled state, no later replacement or finished network work. A selector
matching the old wrapper already succeeds, so choose one identifying the new input. It polls every 50 ms, capped
by the remaining monotonic deadline. Expiration rejects with `storyboard step <i> (waitFor): waitFor <sel> timed out`;
invalid CSS rejects promptly with the same indexed runtime wrapper. `validate()` remains pure and does not check CSS
syntax. Fixed `wait` steps still serve deliberate pacing.

To scroll the contents of an inner container by an amount:

```json
[
  { "scrollBy": "#scroller", "y": 800, "ms": 600 },
  { "scrollBy": "#scroller", "y": -200 },
  { "scrollBy": "#scroller", "y": 100, "ms": 0 }
]
```

`scrollBy` queries once and keeps that exact node, its initial scrollTop/Left and the requested initialTop + y.
On every frame and the final write, it clamps that request and the interpolated position to the current
`max(0, scrollHeight - clientHeight)`: growth can make the original request reachable, and shrinkage can lower
the endpoint. Each `scrollTo` uses `behavior: 'instant'`, so CSS smooth behavior does not extend the motion.
Negative amounts scroll upward. `ms: 0`, `y: 0`, no overflow or an initially already-clamped endpoint applies
the legal position immediately, without waiting for future growth. A missing selector, invalid CSS, detachment
or layout/write/RAF error rejects at the indexed step and stops further frames and actions; a replacement
matching the selector is never used. This covers normal downward scrollers, not reverse-flow negative
scrollTop, implicit ancestors, shadow roots, virtualized rows or app-controlled resets. Scroll-snap and app
updates can override positions; prepare those cases with the existing `js` action.

`scroll` instead reveals a target through its ancestors. Target a descendant to reveal it inside its scroller;
targeting the container itself reveals the container without moving its contents. Its unchanged native smooth
call and 600 ms sleep provide pacing, not a native completion guarantee.

## `run`, `validate`, `pending`, `resume`, `uninstall`

- **`validate(steps)`** is synchronous and pure: `{ ok: true, steps: n }`, or a thrown `TypeError`. Call it to check a storyboard without playing it.
- **`await run(steps, opts)`** validates, then plays the steps in order. `opts.endWait` is ms, 0 or more, default **3700**; it is how long the `end` step holds the end card. It resolves `{ done: true, steps, ms, clicks, keys }` when every step has played, or `{ navigated, at, remaining }` on a `navigate` step.
- **`pending()`** is synchronous: how many steps a `navigate` step saved, 0 when there are none.
- **`await resume()`** plays those saved steps with their saved options, and returns `{ done: true, steps: 0, ms: 0, clicks: 0, keys: 0 }` when nothing was saved.
- **`uninstall()`** is synchronous and deletes `window.__demoStory`.

An older version found on the page is uninstalled when a newer one installs.

## Navigation

A `navigate` step saves `{ steps: <the steps after this one>, opts }` as JSON in `sessionStorage['__demoStory']`, starts the navigation in a 50 ms timeout and resolves at once, so the `evaluate_script` call returns before the page unloads. After the actual destination and expected stored suffix check, use the shared generated `installer-<original suffix start>` capture once, or the direct whole-file installs and one generated resume capture. The original runtime still calls `pending()`/`resume()` and continues after the navigate. See [execution.md](execution.md#preserve-the-used-story-and-capture-evidence) for receipts and source binding.

The screencast keeps recording across a navigation in the same tab, and the video's time stays in step with the page's clock: the original synchronization epoch and all 136 preceding events survive unchanged, with 139 final events. Click snaps before and after navigation are +1 ms and +3 ms (+2 ms difference); the three-action destination suffix runs once.

The panels are hidden again on the page after the navigation, since the document that held them is gone, so a storyboard that showed them adds `{ "panels": "show" }` after the `navigate`. The event log survives a same-origin navigation (it is mirrored to `sessionStorage`); keep a recording on one origin.

## The event log

The page keeps `window.__demoEvents = { clock: 'epoch_ms', sync: { kind: 'step', t_ms } | null, events: [{ t_ms, kind, line? }] }`, mirrored to `sessionStorage['__demoEvents']` after every push. `t_ms` is `performance.timeOrigin` plus the `requestAnimationFrame` timestamp of the frame in which the change is painted, rounded to 0.1 ms.

The storyboard writes one `'key'` event per typed grapheme, with `line: 'problem'` or `line: 'solution'`, so `trim.mjs sound` gives each line its own key voice. `overlay.js` writes `'click'`, `'arrive'` and `'key'` (line `'solution'`, for a real `press_key` and for `key()` alike), `intro.js` writes the sync mark, `'key'` and the end card's `'end'`. Each script's header comment documents its own events.

## The installer and strict pages

After `node scripts/trim.mjs serve` has printed its address and the generated new-take preflight proves empty storage, this `evaluate_script` call installs all four scripts. For an active navigation continuation use the shared generated installer capture instead, so its actual resume result is retained:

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

It returns each script's `{ installed, version, reused }`. A fresh overlay uses the Mac cursor. To select the original white arrow, call `window.__demoCursor.setStyle('current')` after installation; `'mac'` switches back. Same-version reuse retains the choice. A fresh install after navigation defaults to Mac, so reapply a requested choice before the saved suffix resumes: put that call after the four installs and before the installer's `pending()`/`resume()` branch.

`serve` answers the page's cross-origin and private-network fetches: it sends `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Private-Network: true` and `Cache-Control: no-store`, and it answers anything but GET, HEAD and OPTIONS with 405. It serves the skill's `scripts/` folder read-only and stops after `--timeout` seconds (3600 by default).

**On a page whose Content Security Policy forbids `eval` or the fetch**, read the four unmodified files in order: `scripts/overlay.js`, `scripts/intro.js`, `scripts/storyboard.js`, `scripts/panels.js`. Submit each entire function expression as the `function` of its own exposed `evaluate_script` call, including the actual schema's required page identifier. Do not use an eval or fetch wrapper, edit the files, or change CSP. If direct installation itself fails, report the failed install rather than starting a take.

Pass `panels.js` its optional `{ base }` only if the actual tool schema supports an object argument. An `args` array of DOM UID strings cannot carry that object; omit it and install with the file's default options instead. Without `base`, or when its footer-module fetch is blocked, the footer shows the wordmark alone: disclose that degradation.

Separate direct installs do not auto-resume. For a verified active take after its same-origin navigation, follow [execution.md](execution.md)'s continuation identity/suffix checks, then use its generated `resume-<original suffix start>` capture through the transfer helper exactly once after all four installs. Do not resume unrelated saved work, start a second recording or rerun the entire storyboard. For a new take, follow that reference's empty-storage preflight before installation, then start and run once.

## The panels

`panels.js` draws a Network panel and a Console panel as ordinary elements of the page, in the mimukodik.hu dark palette, at the right edge of the viewport. A screencast captures page pixels only, so the real DevTools panels can never show in a recording.

**What they list**: the `fetch` and `XMLHttpRequest` requests and the console lines made after the install — `log`, `info`, `warn`, `error`, uncaught errors and unhandled rejections. **What they do not list**: anything from before the install, and the requests to `base`, which are the installer's own script fetches.

The API is `show()`, `hide()`, `clear()` and `counts()` (which returns `{ net, log }`), plus `uninstall()`. The panels **install hidden**, so the head of a recording stays still and `trim` can cut it; a `panels` step shows them.

They lean three degrees and do not float. While they show, their live status dot, the footer's blinking cursor and the turning sculpture keep animating, so `trim` cannot cut a still while they are on screen; the head and tail cut in [pipeline.md](pipeline.md) is what removes the gaps, and the one storyboard call is what keeps those gaps from forming.

A reload or a navigation removes them with the document: install them again afterwards.

## Templates

- **`assets/storyboards/bugreport.json`** — one page, red problem-only intro for reproducing a bug.
- **`assets/storyboards/solution.json`** — one page, green solution-only intro for demonstrating a change.
- **`assets/storyboards/bugfix.json`** — one page: the intro, a caption, a click, typing, a circle and the end card.
- **`assets/storyboards/two-pages.json`** — two pages, with a `navigate` step in the middle.
- **`assets/storyboards/test-page.json`** — the test page: the three request buttons, the field, the key caps and the panels.

For bug/feature stories use the compiler above. For other/custom step lists, copy the fitting raw template and replace every `TODO`. A template **refuses to play** while a string still holds `TODO`: validation fails with `storyboard step <i>: replace the TODO placeholder in <key>`, naming the top-level key that holds it (`intro`, `caption`, `click`, …).

`packages/story-browser/test/templates.test.ts` keeps the templates valid: its Vitest jsdom harness installs emitted `storyboard.js` and checks the exact five-file directory, that `test-page.json` validates as it stands, and that the four `TODO` templates throw while unfilled and validate once filled. The two single-mode templates also run their complete action sequence against helpers. A template added under `assets/storyboards/` needs a test of its own in that file, and its file name in that file's directory test.

## A worked example

`test-page.json`'s first six steps:

```json
{ "intro": { "issue": "MIM-457", "title": "Demo prep", "problem": "A videóban nem látszott, mi történik a hálózaton és a konzolban.", "solution": "Élő Network és Console panel látszik a felvételen.", "highlight": "Élő Network és Console panel" } },
{ "panels": "show" },
{ "wait": 300 },
{ "caption": "Kattintás, kiemelés, karika", "ms": 2600, "style": "pill" },
{ "click": "#btn-light" },
{ "wait": 400 }
```

The runtime receives the complete array in one call, mechanically generated by the used-story capture helper:

```js
async () => window.__demoStory.run([ …the steps… ])
```
