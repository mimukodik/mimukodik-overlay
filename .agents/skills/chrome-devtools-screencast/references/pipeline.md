# The `trim.mjs` pipeline

Read this for an option or default of `scripts/trim.mjs`, for its exit codes, for why `convert` and `trim` work as they do, or when a step fails. `SKILL.md` ("Finish") runs `make`; the single steps below are the ones `make` runs, and [What `make` does](#what-make-does) has the order. `node scripts/trim.mjs <subcommand> --help` prints each subcommand's options.

- Report fields (`make.json`, `OUTPUT.trim.json`, `OUTPUT.sound.json`): [pipeline-reports.md](pipeline-reports.md).
- How `sound` places clicks and keys: [sounds.md](sounds.md#how-sound-places-the-sounds).
- Measured alignment and motion figures: [measurements.md](measurements.md).

## Contents

- [Subcommands](#subcommands)
- [What `make` does](#what-make-does)
- [Exit codes](#exit-codes)
- [Why `convert` merges frames](#why-convert-merges-frames)
- [Why `convert` is lossless](#why-convert-is-lossless)
- [What `trim` cuts](#what-trim-cuts)
- [When a step fails](#when-a-step-fails)

## Subcommands

| Subcommand                                 | What it does                                                                                                                                                                                                                     | Options and defaults                                                                                                                                                        |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `probe INPUT`                              | Prints the video stream's codec, profile, pixel format, width, height, frame rate, duration, file size and whether it is faststart, as JSON                                                                                      | none                                                                                                                                                                        |
| `convert INPUT OUTPUT`                     | H.264 (`yuv420p`), faststart, no audio, width and height rounded down to even; near-identical frames merged                                                                                                                      | `--fps`: the input's own, at most 60; `--crf 0` (lossless)                                                                                                                  |
| `trim INPUT OUTPUT`                        | Cuts still stretches down to the hold, and with `--events` the still wait before each click, the head before the intro and the tail after the end card; writes `OUTPUT.trim.json` and prints it                                  | `--max-hold 2.5`, `--noise -90dB`, `--passes 3`, `--fps` as `convert`, `--events` the saved event log, `--head-keep 0.5`, `--end-hold 3.5`                                  |
| `verify INPUT`                             | Lists every freeze longer than the hold plus 0.1 s                                                                                                                                                                               | `--max-hold 2.5`, `--noise -90dB`                                                                                                                                           |
| `frames INPUT --at T... --out DIR`         | One PNG per time, in seconds                                                                                                                                                                                                     | none                                                                                                                                                                        |
| `sheet INPUT --start S --end E --out FILE` | One contact sheet of the range                                                                                                                                                                                                   | `--fps 4`, `--cols 4`, `--width 480` per tile                                                                                                                               |
| `sound INPUT TRIMMED OUTPUT --events LOG`  | Click and typing sounds mixed into `TRIMMED`, written to `OUTPUT` with the video copied; writes `OUTPUT.sound.json` and prints it                                                                                                | `--report` (default `TRIMMED.trim.json`), `--click-gain 1.0`, `--key-gain 1.0`, `--key-min-gap 0.06`, `--bitrate 128k`, `--dry-run` prints the placement and writes nothing |
| `make RAW --events LOG --out DIR`          | The whole finish from the raw screencast: `convert`, `trim --events`, `sound`, a probe, the QA sheet and the QA frames, the checks, and `make.json`; see [What `make` does](#what-make-does)                                     | `--max-hold 2.5`, `--noise -90dB`, `--passes 3`, `--head-keep 0.5`, `--end-hold 3.5`, `--scale 1`, `--fps 30`, `--quality standard`                                         |
| `serve`                                    | Serves this skill's `scripts/` folder read-only on `http://127.0.0.1:8765/`, so a page can fetch and install all four scripts in one call; prints one JSON line and stops after the timeout ([installer.md](installer.md#serve)) | `--host 127.0.0.1`, `--port 8765`, `--timeout 3600`                                                                                                                         |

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

It writes `DIR/make.json` and prints it. It searches the sync step once and takes `verify`'s answer from `trim`'s last pass, so it decodes the video fewer times than the separate steps.

`make` takes the take's frame rate and its compression level: `--fps` is an integer from 30 to 60 and 30 by default, `--quality` is `standard`, `high` or `lossless` and `standard` by default. Every encode runs at that frame rate, and the finished video keeps it: a take recorded at another rate is not converted to match. The quality names the H.264 compression of the finished file: `standard` finishes at CRF 30, `high` at CRF 20 and `lossless` at CRF 0, with the profile "High 4:4:4 Predictive" for `lossless` and "High" for the other two. The convert step stays lossless (CRF 0) in every case.

`serve` is the other end of the pipeline: it hands the browser the four page scripts ([installer.md](installer.md#serve)).

## Exit codes

| Code | Meaning                                                                                                                                                         |
| ---- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | Done. `trim` also exits 0 when freezes remain, and prints a warning to stderr                                                                                   |
| 1    | Findings: `verify` found a freeze longer than the hold, `trim --events` or `sound` found no sync mark (`sync error:` on stderr), or `make` found a failed check |
| 2    | Bad command or missing input (`error:` on stderr)                                                                                                               |
| 3    | `ffmpeg` or `ffprobe` failed, timed out or is missing (`ffmpeg error:` on stderr)                                                                               |

## Why `convert` merges frames

Chrome's recorder does not repeat a still page exactly: on the measured AV1 takes ([measurements.md](measurements.md#motion)) a still 2 s window's whole-frame luma difference from frame to frame (YDIF) ran from 0.00003 to 0.055, and no frame was exactly 0. `ffmpeg`'s freeze detection at `-90dB` never classes such frames as frozen, so `trim` would cut nothing and `verify` would fail on the end card. `convert` merges near-identical frames and refills the frame rate with exact repeats, so a still page is truly still. A kept frame keeps its time, so the duration, the sync mark and the click times do not move.

## Why `convert` is lossless

The click and glyph snaps read `convert`'s output, and a lossy H.264 encode changes a still page at every keyframe. On the measured headless Full HD and 4K takes, a still 160 CSS px box around a click read a YDIF of 0.11 to 0.90 on each keyframe, over the 0.1 a click's ripple is detected at, so a keyframe 66 ms before a ripple became that click's onset and its sound played 66 ms early. At `--crf 0` the same boxes read 0 to 0.0131 on every still keyframe. The lossless file is larger (22 MB in place of 3.6 MB for the Full HD take, 59 MB in place of 8.9 MB for the 4K take) and was faster to write; `trim` encodes the video that is handed over at the take's quality.

## What `trim` cuts

- **Long stills.** Each still stretch longer than `--max-hold` keeps its first `--max-hold` seconds and loses the rest. `trim` then checks its own output again and repeats, up to `--passes` times.
- **The wait before each click, with `--events`.** A real MCP click lands about 0.8 s after the overlay cursor arrives (the agent's tool round trip), which leaves a dead stop before every click; the cursor should go there and click at once. For each click that follows an `arrive` event, `trim` keeps 0.15 s after the arrival and 0.03 s before the click and cuts the still parts between them that last at least 0.2 s. These cuts are made in the first pass, in the source's time.
- **The head and the tail, with `--events`.** `trim` keeps `--head-keep` 0.5 s of the page before the intro's sync step and `--end-hold` 3.5 s of the end card after its `'end'` event, and cuts the rest of the head and the tail. Why: the floating cards and the panels' live animations are never still, so a freeze cut alone would leave every pause between two tool calls in the video. The head and tail cut is what removes those gaps; the one storyboard call is what keeps them from forming.

## When a step fails

- **`make` exits 1.** The failing check is in `make.json` under `checks`:
  - `freezes` is a still longer than the hold left in the video. Look at each one with the QA frames or `sheet`, and run `make` again with a larger `--passes`.
  - `unsnapped` is a click, or an annotated intro key, for which no frame was found; the sound stayed at the logged time, which can be off by the frame-time differences in [sounds.md](sounds.md#how-sound-places-the-sounds). Look at the last entry below.
  - `end_card_s` is under 3.0 s. Either the storyboard's `end` step ran with an `endWait` too short, or the screencast stopped before the card had shown for 3 s. Record the end again.
  - `record_scale` is the scale the take was recorded at, the video's height over the page's `innerHeight`, and it differs from `--scale`. A Full HD take whose page was not emulated at `1920x1080x1` comes out 4K (2); a 4K, tablet or mobile take is 2 ([screen-sizes.md](screen-sizes.md#presets)). Record again at the asked size, or pass the scale the take was asked at.
  - `screen_stable` lists every page size and device pixel ratio the clicks and typed keys logged, as `<innerWidth>x<innerHeight>@<devicePixelRatio>`, and fails when there is more than one: the page was resized or emulated again during the take. Record it again, and call `emulate` or `resize_page` only through the prepared size calls ([screen-sizes.md](screen-sizes.md#call-order)).
- **`verify` exits 1.** Look at each listed freeze with `frames` or `sheet`. When it is a still the video should not hold, run `trim` on the converted video again with a larger `--passes`.
- **`sync error: the event log has no sync mark`.** The intro's `play()` did not run after the overlay and intro were installed, or the log was read from another page. Record again with the intro first; the sync mark cannot be added afterwards.
- **`sync error: no sync step found`.** `sound` or `trim` got a video that does not hold the intro's backdrop step: one recorded without the intro, or one cut so that the intro is missing.
- **`error: the event log is not {clock: 'epoch_ms', sync, events: [...]}`.** The file does not hold the log object at all: save the file `evaluate_script` wrote, or write the `window.__demoEvents` object as JSON by hand. A file that holds the JSON string `() => JSON.stringify(window.__demoEvents)` returns is read as well, `trim.mjs` decodes it once.
- **Unsnapped clicks and keys.** No frame in the search window changed enough around the click point, or the click was logged without its point; and for an annotated intro key no frame in its window moved the cell by the settle rule. The sound stays at the logged time, which can be off by the frame-time differences in [sounds.md](sounds.md#how-sound-places-the-sounds).

To check a click by eye, extract the frames around a click's `onset` (from `make.json`'s sound `snaps`) with `frames --at` and confirm the first one with the ripple is the onset frame.
