# The event log and the sounds

Read this to save or read the event log, to see how `trim.mjs sound` places click and typing sounds, or when a sound is missing, late or unsnapped.

## Contents

- [The event log](#the-event-log)
- [Which actions make a sound](#which-actions-make-a-sound)
- [How `sound` places the sounds](#how-sound-places-the-sounds)

## The event log

The page keeps `window.__demoEvents = { clock: 'epoch_ms', sync: { kind: 'step', t_ms } | null, events: [{ t_ms, kind, line? }] }`, mirrored to `sessionStorage['__demoEvents']` after every push. `t_ms` is `performance.timeOrigin` plus the `requestAnimationFrame` timestamp of the frame in which the change is painted, rounded to 0.1 ms.

The storyboard writes one `'key'` event per typed grapheme, with `line: 'problem'` or `line: 'solution'`, so `trim.mjs sound` gives each line its own key voice. `overlay.js` writes `'click'`, `'arrive'` and `'key'` (line `'solution'`, for a real `press_key` and for `key()` alike), `intro.js` writes the sync mark, `'key'` and the end card's `'end'`. Each script's header comment documents its own events.

Save it before `screencast_stop` with `evaluate_script`, function `() => window.__demoEvents` and `filePath` set to an absolute path inside the MCP's workspace roots: the tool writes the log object as JSON. A log saved from `() => JSON.stringify(window.__demoEvents)` comes back as a JSON string, which `trim.mjs` also reads, decoding it once. The intro's `play()` starts a fresh log, so the intro comes first; the sync mark cannot be added afterwards.

## Which actions make a sound

- **Clicks**: every logged `'click'`: the storyboard's `click` step, and a real MCP `click` after `__demoCursor.moveTo`, whose pointer-down draws the ripple and logs the click. The storyboard click's cursor rests 180 ms on the target before the ripple, so the click sound lands on the ripple's first frame (measured: the recorded take's eight clicks +0.083 to +0.105 ms after it, the single-line takes' one click each -0.021 ms and +0.084 ms; more in [measurements.md](measurements.md)).
- **Typing**: the intro's typed lines, the storyboard's `type` step (unless `sound: false`) and `key` steps, and a real `press_key`. Typing into the app's own field by any other route makes no sound.
- No sound is placed by a hand-counted time: every sound comes from the page's own event log.

## How `sound` places the sounds

1. **Sync.** The intro's backdrop snaps on in one frame. `sound` finds the first frame at least 6 luma levels darker than the one before it and at most 0.8 of its brightness (a light page measured 188 to 93), and anchors the log's sync mark there.
2. **Click snap.**
   - Chrome's screencast frame times differ from the page's paint times, typically by 25 to 48 ms and once by 179 ms, so the logged time alone can put a sound visibly off the ripple.
   - For each logged click, `sound` looks from 70 ms before to 400 ms after the predicted time, inside a 160 CSS px square around the ripple's centre, decoded from 100 ms before that window so its first frame has a difference of its own.
   - A click event carries the client viewport (`vw`, `vh`), the layout viewport with scrollbars (`iw`, `ih`) and the device pixel ratio (`dpr`, which `make`'s `screen_stable` check reads), and the square is scaled by the logged viewport whose aspect ratio matches the video: the layout viewport with scrollbars for Chrome's built-in screen recorder, the client viewport for a log without `iw`/`ih`.
   - The square is read from `convert`'s lossless output, where a keyframe leaves a still page still ([pipeline.md](pipeline.md#why-convert-is-lossless)).
   - It puts the sound on the first frame whose YDIF there reaches 0.1, right after at least 4 frames below 0.1 and while the square still moves within 100 ms of that frame (first ripple frames measured 0.56 to 2.8, a still page at most 0.0006).
   - The overlay's `click()` rests the cursor 180 ms before its ripple, and an MCP click follows a longer hold, so the ripple comes after still frames, while a glide into the square showed at most two still frames in a row.
   - The 100 ms is animation time, not decoded frames: the two are not the same, and a confirmation counted in frames rejects the frame the ring is first visible on. It is a bounded choice between two measured gaps, not a cadence or a rate: on the recorded take two ripple changes are 83.334 ms apart (16.033333 s to 16.116667 s), while the glide's last change at 28.883333 s and the ripple at 29.05 s on the glide-click trace are 166.667 ms apart.
   - A candidate the decoded window stops short of disproving is kept. When no frame qualifies, the first frame that reaches 0.1 takes the sound. A click with no frame that reaches 0.1 keeps its logged time and counts as unsnapped.
3. **Through the cuts.** Each event's time is mapped through every pass of `trim`'s cuts. An event inside a cut is dropped. A cut is charged the frames `trim` removes from it, `ceil(end*fps)-ceil(start*fps)` capped at the pass's own length, rather than its rounded seconds: on a three-pass take the five cuts ahead of a late click drop 23, 81, 19, 101 and 47 frames, 271 frames and 4.516666667 s at 60 fps (that take was recorded with a 60 fps ceiling), where their rounded lengths sum to 4.484 s, so charging the rounded lengths subtracts 32.666667 ms too little and that click's sound then lands after its picture rather than ahead of it.
4. **Typing.** Each character the intro or a storyboard `type` step types, and each storyboard `key` step, gets one synthesised key sound, placed from its logged time. Each logged key carries the line it was typed on, and each line has its own key voice: a deeper one for the problem line, a brighter one for the solution line; a key logged without a line takes the solution voice. Each key's gain varies slightly, drawn from a fixed seed. A key closer than `--key-min-gap` to the last one kept is skipped, because closer sounds blur into a buzz, so a logged key is not an audible one.
   - **Annotated intro keys are placed from the video, not from the log.**
     - When the intro types a character it may also log, optionally, that character's own cell: its `x`, `y`, `w` and `h` in CSS px, its `index` on the line, the client viewport `vw` and `vh` it measured, the layout viewport with scrollbars, `iw` and `ih`, and the device pixel ratio `dpr`.
     - With both cell and viewport present, `sound` scales the cell's edges by the video's own width over the logged viewport's width and its height over the logged viewport's height (`round((x + w) * sx) - round(x * sx)` and `round((y + h) * sy) - round(y * sy)`), clamps the rectangle to the frame, and crops it with `exact=1`. The logged viewport is the one whose aspect ratio matches the video: the layout viewport with scrollbars for Chrome's built-in screen recorder, the client viewport for a log without `iw`/`ih`.
     - Both parts of that geometry are required: without `exact=1`, FFmpeg's crop filter aligns a yuv420p output down to even and pulls one leading column or row of the preceding cell into an odd-origin box; and if `x * sx` and `w * sx` are rounded independently instead of rounding the cell's scaled edges, cells where both carry fractional parts >= 0.5 whose sum carries a fractional part < 0.5 overshoot by one trailing column or row into the next cell, where the caret bar lands on the same animation frame that this cell's grapheme is painted. Either neighbour's caret bar steps on its own grapheme's frame and can cross the 4 luma levels to name the wrong onset.
     - The cell's mean luma is then read from `pred` − 0.12 s to `pred` + 0.4 s. A frame is the onset when three conditions hold together: its level changed by at least 4 from the sample in front of it, its level differs by at least 4 from a sample about 0.1 s earlier, and its level is still within 4 of itself 0.1 s later.
     - The first condition says the cell moved; the second rejects a level that stepped and came straight back, which is a flicker rather than a grapheme; the third is the settle window, which a fading line, a growing line or the card's float does not hold and a typed grapheme does.
     - The earlier sample is not required to lie inside the search window: the capture already reads 0.1 s of context before the window opens, so a candidate in the window's first 0.1 s is still measurable.
     - The cell holds the caret bar until its own grapheme is painted over it, so the change names the glyph; the ripple's rules are not reused, because a ripple keeps moving after its onset while the cell settles once.
     - Such a key is placed on that frame instead of its logged time, and that time is mapped through `trim`'s cuts like any other event.
     - A key logged without a glyph cell (a storyboard `key` or `type` step, a caption's own key, an intro key logged without its optional cell) is never searched for and keeps its established placement; an annotated key the search does not find counts as unsnapped.
5. **Mixing.** The sounds are synthesised with `ffmpeg` from fixed seeds, so every run is identical and no sample file is needed. The track is mixed to the video's exact length and muxed as AAC; the video stream is copied, not re-encoded.
