# The `trim.py` pipeline

Read this for an option or default of `scripts/trim.py`, for its exit codes and reports, for why a step works as it does, or when a step fails. `SKILL.md` ("Finish") runs `make`; the single steps below are the ones `make` runs, and [What `make` does](#what-make-does) has the order. `python3 scripts/trim.py <subcommand> --help` prints each subcommand's options.

## Contents

- [Subcommands](#subcommands)
- [What `make` does](#what-make-does)
- [Exit codes](#exit-codes)
- [Why `convert` merges frames](#why-convert-merges-frames)
- [What `trim` cuts](#what-trim-cuts)
- [How `sound` places the sounds](#how-sound-places-the-sounds)
- [The three reports](#the-three-reports)
- [Measured alignment](#measured-alignment)
- [When a step fails](#when-a-step-fails)

## Subcommands

| Subcommand | What it does | Options and defaults |
| --- | --- | --- |
| `probe INPUT` | Prints the video stream's codec, profile, pixel format, width, height, frame rate, duration, file size and whether it is faststart, as JSON | none |
| `convert INPUT OUTPUT` | H.264 (`yuv420p`), faststart, no audio, width and height rounded down to even; near-identical frames merged | `--fps`: the input's own, at most 60; `--crf 18` |
| `trim INPUT OUTPUT` | Cuts still stretches down to the hold, and with `--events` the still wait before each click, the head before the intro and the tail after the end card; writes `OUTPUT.trim.json` and prints it | `--max-hold 2.5`, `--noise -90dB`, `--passes 3`, `--fps` as `convert`, `--events` the saved event log, `--head-keep 0.5`, `--end-hold 3.5` |
| `verify INPUT` | Lists every freeze longer than the hold plus 0.1 s | `--max-hold 2.5`, `--noise -90dB` |
| `frames INPUT --at T... --out DIR` | One PNG per time, in seconds | none |
| `sheet INPUT --start S --end E --out FILE` | One contact sheet of the range | `--fps 4`, `--cols 4`, `--width 480` per tile |
| `sound INPUT TRIMMED OUTPUT --events LOG` | Click and typing sounds mixed into `TRIMMED`, written to `OUTPUT` with the video copied; writes `OUTPUT.sound.json` and prints it | `--report` (default `TRIMMED.trim.json`), `--click-gain 1.0`, `--key-gain`, `--key-min-gap 0.06`, `--bitrate 128k`, `--dry-run` prints the placement and writes nothing |
| `make RAW --events LOG --out DIR` | The whole finish from the raw screencast: `convert`, `trim --events`, `sound`, a probe, the QA sheet and the QA frames, the checks, and `make.json`; see [What `make` does](#what-make-does) | `--max-hold 2.5`, `--noise -90dB`, `--passes 3`, `--head-keep 0.5`, `--end-hold 3.5` |
| `serve` | Serves this skill's `scripts/` folder read-only on `http://127.0.0.1:8765/`, so a page can fetch and install all four scripts in one call; prints one JSON line and stops after the timeout | `--host 127.0.0.1`, `--port 8765`, `--timeout 3600` |

`INPUT` of `sound` is the video `trim` got as its input, because the sync mark is found there; `TRIMMED` is `trim`'s output. When nothing was trimmed, pass the same file as both.

The 2.5 s hold is the longest a still stretch stays in the video. `-90dB` is the freeze threshold a 1906x1080 recording needed: at `-80dB` the overlay cursor's glide, a white arrow over a light page that changes very few pixels, was classed as frozen and cut.

## What `make` does

`make RAW --events LOG --out DIR` takes the raw screencast and its event log and finishes the video in one command:

1. `convert` → `DIR/rec-h264.mp4`
2. `trim --events` → `DIR/rec-trim.mp4`
3. `sound` → `DIR/rec-final.mp4`, the video to hand over
4. a `probe` of the final video
5. the contact sheet `DIR/qa/sheet.png`, one frame per second
6. the QA frames under `DIR/qa/`: every placed click plus 0.05 s (`click-1`, `click-2`, …), the first typed key of each intro line (`key-problem`, `key-solution`), the end card's first frame plus 0.3 s (`end-in`), and 0.2 s before the end (`end-last`)

It writes `DIR/make.json` and prints it. It searches the sync step once and takes `verify`'s answer from `trim`'s last pass, so it decodes the 4K video fewer times than the separate steps.

`serve` is the other end of the pipeline: it hands the browser the four scripts, so the recording needs one installer call instead of four pastes. It sends `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Private-Network: true` and `Cache-Control: no-store`, answers anything but GET, HEAD and OPTIONS with 405, and prints one JSON line `{"serving": …, "root": …, "timeout": …}`. See [storyboard.md](storyboard.md) for the installer that uses it.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Done. `trim` also exits 0 when freezes remain, and prints a warning to stderr |
| 1 | Findings: `verify` found a freeze longer than the hold, `trim --events` or `sound` found no sync mark (`sync error:` on stderr), or `make` found a failed check |
| 2 | Bad command or missing input (`error:` on stderr) |
| 3 | `ffmpeg` or `ffprobe` failed, timed out or is missing (`ffmpeg error:` on stderr) |

## Why `convert` merges frames

A measured 4K VP9 recording using the `chrome-video-recorder` settings flickers on a still page (frame-to-frame luma difference, YDIF, of 0.01 to 0.12), which `ffmpeg`'s freeze detection at `-90dB` never classes as frozen, so `trim` would cut nothing and `verify` would fail on the end card. `convert` merges near-identical frames and refills the frame rate with exact repeats, so a still page is truly still. A kept frame keeps its time, so the duration, the sync mark and the click times do not move.

## What `trim` cuts

- **Long stills.** Each still stretch longer than `--max-hold` keeps its first `--max-hold` seconds and loses the rest. `trim` then checks its own output again and repeats, up to `--passes` times.
- **The wait before each click, with `--events`.** A real MCP click lands about 0.8 s after the overlay cursor arrives (the agent's tool round trip), which leaves a dead stop before every click; the cursor should go there and click at once. For each click that follows an `arrive` event, `trim` keeps 0.15 s after the arrival and 0.03 s before the click and cuts the still parts between them that last at least 0.2 s. These cuts are made in the first pass, in the source's time.
- **The head and the tail, with `--events`.** `trim` keeps `--head-keep` 0.5 s of the page before the intro's sync step and `--end-hold` 3.5 s of the end card after its `'end'` event, and cuts the rest of the head and the tail. Why: the floating cards and the panels' live animations are never still, so a freeze cut alone would leave every pause between two tool calls in the video. The head and tail cut is what removes those gaps; the one storyboard call is what keeps them from forming.

## How `sound` places the sounds

1. **Sync.** The intro's backdrop snaps on in one frame. `sound` finds the first frame at least 6 luma levels darker than the one before it and at most 0.8 of its brightness (a light page measured 188 to 93), and anchors the log's sync mark there.
2. **Click snap.** Chrome's screencast frame times differ from the page's paint times, typically by 25 to 48 ms and once by 179 ms, so the logged time alone can put a sound visibly off the ripple. For each logged click, `sound` looks from 70 ms before to 400 ms after the predicted time, inside a 160 CSS px square around the ripple's centre, decoded from 100 ms before that window so its first frame has a difference of its own. It puts the sound on the first frame whose YDIF there reaches 0.1 right after at least 4 frames below 0.1 (first ripple frames measured 0.56 to 2.8, a still page at most 0.0006). The overlay's `click()` rests the cursor 180 ms before its ripple, and an MCP click follows a longer hold, so the ripple comes after still frames, while a glide into the square showed at most two still frames in a row. When no frame qualifies, the first frame that reaches 0.1 takes the sound. A click with no frame that reaches 0.1 keeps its logged time and counts as unsnapped.
3. **Through the cuts.** Each event's time is mapped through every pass of `trim`'s cuts. An event inside a cut is dropped.
4. **Typing.** Each character the intro or a storyboard `type` step types, and each storyboard `key` step, gets one synthesised key sound, placed from its logged time. Each logged key carries the line it was typed on, and each line has its own key voice: a deeper one for the problem line, a brighter one for the solution line; a key logged without a line takes the solution voice. Each key's gain varies slightly, drawn from a fixed seed. A key closer than `--key-min-gap` to the last one kept is skipped, because closer sounds blur into a buzz.
5. **Mixing.** The sounds are synthesised with `ffmpeg` from fixed seeds, so every run is identical and no sample file is needed. The track is mixed to the video's exact length and muxed as AAC; the video stream is copied, not re-encoded.

## The three reports

`OUTPUT.trim.json`: `input_duration`, `output_duration`, `passes` (each pass's `cuts`, `start` and `end` in that pass's input time), `click_cuts` (every event cut: the click holds, the head and the tail), `head_cut`, `end_cut`, `sync_video_t` (where the sync step was found, in the converted video), and `remaining_freezes`.

`OUTPUT.sound.json`:

| Field | Meaning |
| --- | --- |
| `sync` | `page_t_ms`, the logged sync time, and `video_t`, where the step was found |
| `placed` | How many `click` and `key` sounds went in |
| `dropped` | `in_cut`, `out_of_range` and `key_gap` counts |
| `ignored` | Log events that make no sound, such as `arrive` |
| `events` | Each placed sound's time in the output and its kind |
| `snaps` | Per logged click: `pred`, the predicted time, `onset`, the ripple's first frame or `null`, and `snap_ms`, the difference |
| `unsnapped` | Clicks that kept their logged time |

A good run has every click in `snaps` with an `onset`, `unsnapped` 0, and `placed.click` equal to the clicks the plan made, less those inside a cut.

`make.json`, which `make` writes into its `--out` directory and prints:

| Field | Meaning |
| --- | --- |
| `raw` | The raw screencast `make` read |
| `events` | The event log `make` read |
| `outputs` | `h264`, `trimmed`, `final` and `sheet`, the four files it wrote |
| `trim` | The trim report's `input_duration`, `output_duration`, `head_cut`, `end_cut`, `click_cuts` and `remaining_freezes` |
| `sound` | The sound report's `sync`, `placed`, `dropped`, `unsnapped` and `snaps` |
| `final` | The probe of the final video |
| `frames` | Each QA frame's `label`, `t` and `path` |
| `checks` | `freezes` (ok when `remaining_freezes` is empty), `unsnapped` (ok at 0) and `end_card_s` (ok when the end card shows at least 3.0 s) |
| `ok` | True when every check passed |

`sync.video_t` and each snap's `pred` and `onset` are seconds in the converted video before the cuts; `snap_ms` is `onset` minus `pred`.

## Measured alignment

The full-mode fixture take is 3840×2160 in a 60 fps container, 43.883 s
long, with 3.502 s of end card. An isolated headless recorder uses the
pinned recorder and the same 1920×1080 viewport, scale 2 and 60 fps flags;
without a visible scrollbar it records the whole width. This does not
change the harness configurations or their visible-scrollbar 3810 px
width measurements. The take preserves all 33 `test-page.json` actions,
their six clicks, both intro texts and the solution marker, with eleven
actions before the final end, 44 in all. All `make` checks pass, with eight
snapped clicks and no remaining freezes. No mode has a bottom summary.

Problem-only and solution-only fixture takes are 10.183 s and 9.783 s,
respectively, both at 3840×2160/60, with 3.500 s of end card. All their
`make` checks pass. Each logs only the selected line's key voice.

The native WebMs lack duration metadata. For these measurements only,
a container-only stream-copy remux with `-copyts` supplies the duration
before `make`; every encoded packet hash and PTS/DTS matches the native
file exactly. No effects are added or drawn during that normalization.

- The full storyboard's six standard click sounds start −0.021, +0.083,
  +0.104, +0.083, +0.104 and +0.021 ms relative to the first ripple
  frame. Its pre/post-navigation clicks are both +0.083 ms; each solo
  take's click is +0.083 ms. Negative means audio before the frame.
- With `moveTo` followed by a separate MCP `click` on an earlier take,
  sounds start 4.9 ms and 0.2 ms before the ripple, within one frame.
- First typing sounds start +0.166 ms after the full card's first problem
  glyph and +0.021 ms after its first solution glyph. Each single-mode
  take's first sound starts +0.062 ms after its first glyph.
- The full take retains the original sync epoch and all 136 preceding
  events through same-tab, same-origin navigation, with 139 final events.
  Pre/post-navigation click snaps are +1 ms and +3 ms (+2 ms difference).
  The destination's three-action suffix runs once, with one native
  start/stop pair and the final log saved before stop.

For click alignment, read frame-to-frame luma difference (YDIF) in a 320 px
square around the click (160 CSS px at scale 2). Take the first frame whose
YDIF reaches 0.1, and check consecutive frames to confirm that the
preceding frame has no ripple. The cursor's 180 ms rest keeps its glide
out of this window.
Take the audio onset from the end of its preceding silence with
`silencedetect=n=-50dB:d=0.05`. The signed offset is audio onset minus
visual onset. For intro typing, inspect consecutive frames for the first
visible character on each line and compare its time with that line's first
audio onset. The cursor's 180 ms rest matters: on an earlier measured take,
a glide straight into the ripple gave sounds 50–83 ms before the ripple,
because the snap took the last glide frames for its onset.

Motion in the final video's 1–3 s intro window was measured with the
default video-only `mpdecimate` filter:

```sh
ffmpeg -hide_banner -nostdin -v error -ss 1 -t 2 -i final.mp4 -map 0:v:0 -vf mpdecimate -fps_mode vfr -f framemd5 - </dev/null
```

Full mode retained 58 frames over 2 s, or 29.0 visual changes/s.
Problem-only retained 54 (27.0/s); solution-only 59 (29.5/s).
This filter- and window-dependent proxy describes visible change, not the
browser's paint rate. Original CDP frame identities were not persisted;
the historical 44.5/s figure has no verified method and is not a comparable
baseline.

In the recorded take, `scrollBy` with `y: 400, ms: 600` reaches inner
scrollTop 400 while document scrollTop stays 0, as observed by the following
JS. Separate vanilla DOM browser cases confirm current-range shrink/growth,
upward motion and preserved horizontal position, without establishing an
app-specific cause or React compatibility. The legacy document-target step
retains its native behavior; this take adds a measured 600 ms settling wait
before the next click.

In separate browser cases on an owned vanilla DOM fixture, without a wait,
immediate next-step JS saw no input; with
`waitFor`, an input inserted about 251 ms after activation received its
first typed character 14 ms after insertion and was filled once. An
already present hidden node with timeout 0 required no poll timer, and an
absent node rejected at its indexed step without running the suffix.
These observations establish the fixture's DOM behavior, not React or
other framework compatibility.

To check a click by eye, extract the frames around a click's `onset` with `frames --at` and confirm the first one with the ripple is the onset frame.

## When a step fails

- **`make` exits 1.** The failing check is in `make.json` under `checks`:
  - `freezes` is a still longer than the hold left in the video. Look at each one with the QA frames or `sheet`, and run `make` again with a larger `--passes`.
  - `unsnapped` is a click for which no frame changed enough around its point; the sound stayed at the logged time, which can be off by the frame-time differences above. Look at the last entry below.
  - `end_card_s` is under 3.0 s. Either the storyboard's `end` step ran with an `endWait` too short, or the screencast stopped before the card had shown for 3 s. Record the end again.
- **`verify` exits 1.** Look at each listed freeze with `frames` or `sheet`. When it is a still the video should not hold, run `trim` on the converted video again with a larger `--passes`.
- **`sync error: the event log has no sync mark`.** The intro's `play()` did not run after the overlay and intro were installed, or the log was read from another page. Record again with the intro first; the sync mark cannot be added afterwards.
- **`sync error: no sync step found`.** `sound` or `trim` got a video that does not hold the intro's backdrop step: one recorded without the intro, or one cut so that the intro is missing.
- **`error: the event log is not {clock: 'epoch_ms', sync, events: [...]}`.** The file does not hold the log object at all: save the file `evaluate_script` wrote, or write the `window.__demoEvents` object as JSON by hand. A file that holds the JSON string `() => JSON.stringify(window.__demoEvents)` returns is read as well, `trim.py` decodes it once.
- **Unsnapped clicks.** No frame in the search window changed enough around the click point, or the click was logged without its point; the sound stays at the logged time, which can be off by the frame-time differences above.
