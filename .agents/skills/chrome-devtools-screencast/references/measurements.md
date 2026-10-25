# Measured alignment

Read this for the measured accuracy of the recorder and the finishing pipeline, or to check a sound against its frame by hand. These are the precision these takes were read at, not a guarantee for any later recording.

## Contents

- [The recorded takes](#the-recorded-takes)
- [Glyph cell geometry](#glyph-cell-geometry)
- [Single-line and fixture takes](#single-line-and-fixture-takes)
- [Sound alignment](#sound-alignment)
- [How alignment was read](#how-alignment-was-read)
- [Motion](#motion)
- [Scrolling and waits](#scrolling-and-waits)
- [Compression](#compression)

## The recorded takes

Three fresh takes ran the whole used-story chain through the real recorder
behind the frame rate wrapper: `size-0`, `size-1`, `fps`, `preflight`,
`start`, `page-0`, `run-0`, the navigation's `page-<n>` and `installer-<n>`,
and `stop`, every call accepted. They recorded the same storyboard as the
earlier Full HD and 4K takes with chrome-devtools-mcp 1.12.0's built-in
recorder behind the skill's frame rate wrapper `scripts/rec-proxy.mjs`,
headless with the configs' recorder flags and no `--screencast-fps`. Each
take's frame rate was set through `set_recording_fps` before preflight,
each screen was set by `resize_page` and one `emulate` before the page
loaded, and each take was finished by `make --fps <FPS> --quality standard`
(with `--scale 2` for the 4K take) and its lossless `convert`. Each start
receipt ended with `Recording frame rate: up to <FPS> fps.`, and the
wrapper's config file held `{"screencastFps":<FPS>}` after the take.

| Take            | Video     | Frame rate | Length   | File                      | End card | Key sounds placed / dropped by the gap |
| --------------- | --------- | ---------- | -------- | ------------------------- | -------- | -------------------------------------- |
| Full HD, 30 fps | 1920×1080 | 30         | 45.267 s | 1.00 MB (999,761 bytes)   | 3.519 s  | 71 / 51                                |
| 4K, 30 fps      | 3840×2160 | 30         | 45.200 s | 2.32 MB (2,315,728 bytes) | 3.502 s  | 69 / 53                                |
| Full HD, 60 fps | 1920×1080 | 60         | 45.250 s | 1.31 MB (1,312,512 bytes) | 3.502 s  | 62 / 60                                |

Every take records 139 events, 8 clicks and 122 key events, with 8 click
snaps and 97 glyph snaps and `unsnapped` 0, and all five `make` checks
pass (`freezes` none, `end_card_s` 3.519 / 3.502 / 3.502, `record_scale`
1 / 2 / 1, `screen_stable` `1920x1080@1` / `1920x1080@2` / `1920x1080@1`).
The raw recordings are a variable frame rate under the ceiling: at 30 fps,
1269 frames over 47.30 s (Full HD) and 1269 over 47.27 s (4K), 26.8
frames/s on average; at 60 fps, 2525 frames over 47.28 s, 53.4 frames/s on
average. The finished files are a constant 30/1 or 60/1: 1358 frames (Full
HD 30), 1356 (4K 30), 2715 (Full HD 60). The alignment and motion figures
below are read on these three takes.

Five earlier takes of the same storyboard were recorded with
chrome-devtools-mcp 1.12.0's built-in recorder, headless with this skill's
server flags, one at each screen, each set by `resize_page` and one
`emulate` before the page loaded, all in a 60 fps container, the fixed rate
of the time, and finished by `make` with its lossless `convert`:

| Take             | Video     | Length   | File    | End card | Key sounds placed / dropped by the gap |
| ---------------- | --------- | -------- | ------- | -------- | -------------------------------------- |
| Full HD          | 1920×1080 | 44.600 s | 3.68 MB | 3.502 s  | 62 / 60                                |
| 4K               | 3840×2160 | 44.633 s | 9.02 MB | 3.502 s  | 63 / 59                                |
| Tablet portrait  | 1640×2360 | 40.717 s | 4.05 MB | 3.502 s  | 62 / 60                                |
| Tablet landscape | 2360×1640 | 40.650 s | 5.01 MB | 3.508 s  | 64 / 58                                |
| Mobile portrait  | 786×1704  | 41.400 s | 5.51 MB | 3.502 s  | 63 / 59                                |

The tablet and mobile takes leave out the panel steps
([screen-sizes.md](screen-sizes.md#network-and-console-facts-on-tablet-and-mobile)).
These five takes, and every take in this file not named as a 30 fps or 60 fps
take, were recorded with a 60 fps ceiling, the fixed rate the recorder ran at
then.
The earlier alignment and motion figures below are read on the earlier
Full HD and 4K takes. Those two preserve all 33 `test-page.json` actions,
their own six clicks, both intro texts and the solution marker, with
eleven actions before the final end, 44 in all. Every take records eight
clicks, 122 key events and 139 events, the first 136 of them logged before
the same-tab, same-origin navigation the page starts itself, and kept its
screen size and device pixel ratio through it. 97 of the logged keys carry an
annotated intro glyph cell, and the snap reports an onset for every one
of them on every take; only the first grapheme of each line was read by
eye from decoded frames, so the rest are detector-reported counts and not
a claim about all 97 individually. The destination's three-action suffix
runs once, with one native start/stop pair and the final log saved before
stop. All `make` checks pass, with eight snapped clicks and no remaining
freezes. No mode has a bottom summary.

Three earlier takes, with a 60 fps ceiling, ran the whole used-story
chain through the real recorder, the way an executor runs it: `prepare`,
then the snapshot's `transferFunction` for `size-0`, `size-1`,
`preflight`, `start`, `page-0`, `run-0`, the navigation's `page-<n>` and
`installer-<n>`, and `stop`, each answer ingested unchanged. Every call
was accepted, and `make` passed all five checks:

| Take    | Video     | Length   | File    | `screen_stable` | `record_scale` | Clicks / keys placed | Unsnapped |
| ------- | --------- | -------- | ------- | --------------- | -------------- | -------------------- | --------- |
| Full HD | 1920×1080 | 45.250 s | 3.68 MB | `1920x1080@1`   | 1              | 8 / 62               | 0         |
| 4K      | 3840×2160 | 45.367 s | 8.76 MB | `1920x1080@2`   | 2              | 8 / 64               | 0         |
| Mobile  | 786×1704  | 42.150 s | 5.68 MB | `393x852@3`     | 2              | 8 / 63               | 0         |

On the Full HD and mobile takes the recorder's `screencast_start` and
`screencast_stop` answers ended with its `Emulating viewport: {...}`
line, which the decoders accept only for the prepared screen
([execution.md](execution.md#preserve-the-used-story-and-capture-evidence)).
A take that emulated a phone by hand after `size-1` got `ok: false` from
`preflight`, with the page's `393x852` at ratio 3, and its `start` was
refused naming both screens.

The other figures here that name 3810×2160 come from earlier takes of the
same storyboard on chrome-devtools-mcp 1.10.1's ffmpeg recorder
(`--experimental-screencast`, VP9, the page's scrollbar left out of the
frame). They are separate measurements and do not describe the takes
above.

## Glyph cell geometry

With `glyphBox` rounding the cell's scaled edges (`round((x + w) * sx) - round(x * sx)`)
and `exact=1` on the crop filter, replaying on the earlier pre-`exact`
campaign moves only problem glyph index 63 (`3.083333 s` to `3.133333 s`
on the full take and `3.083333 s` to `3.116667 s` on problem-only, leaving
the other 96/97, 53/54 and 43/43 cells unchanged) and matches a 2 px-inset
interior oracle on all 388 annotated cells across both earlier campaigns.
On the 3810×2160 take, problem glyph index 63 (box `[29,56,1597,1116]`
on the full take and `[29,56,1597,1124]` on problem-only) snaps to its own
onset frame (`3.1 s` after `3.083333 s` on the full take and `3.25 s` after
`3.233333 s` on problem-only, both mapping to `2.716667 s` in the final
video, where that key's voice is intentionally dropped by the 60 ms
`key_min_gap` rule after the preceding placed key at `2.667 s`).

## Single-line and fixture takes

The problem-only and solution-only takes are separate measurements of the
same pipeline on the ffmpeg recorder at 3810×2160/60: they are 10.267 s and
10.567 s long, with 3.513 s and 3.515 s of end card, one click each, and
only the selected line's key voice.

The isolated headless fixture takes are separate measurements. An
isolated headless ffmpeg recorder (chrome-devtools-mcp 1.10.1) with the
same 1920×1080 viewport, scale 2 and 60 fps flags records the whole width
without a visible scrollbar, so the full-mode fixture take is 3840×2160,
43.883 s long, with 3.502 s of end card. It does not describe the recorded
takes above.

Its problem-only and solution-only fixture takes are 10.183 s and 9.783 s,
respectively, both at 3840×2160/60, with 3.500 s of end card. All their
`make` checks pass. Each logs only the selected line's key voice.

The ffmpeg recorder's native WebMs lack duration metadata. For these measurements only,
a container-only stream-copy remux with `-copyts` supplies the duration
before `make`; every encoded packet hash and PTS/DTS matches the native
file exactly. No effects are added or drawn during that normalization.

## Sound alignment

- The fresh Full HD 30 fps take's eight click sounds are −0.021, +0.084,
  +0.083, +0.083, −0.021, −0.250, −0.021 and −0.041 ms from the first
  ripple frame, the fresh 4K 30 fps take's are +0.084, +0.083, −0.250,
  −0.041, −0.688, +0.083, +0.104 and +0.083 ms, and the fresh Full HD
  60 fps take's are −0.021, +0.084, +0.083, +0.083, −0.021, −0.250, +0.084
  and −0.041 ms, all inside one frame. Negative means audio before the
  frame. They were read as the section "How alignment was read" says, with
  YDIF 0.1 in the 160 CSS px square and the audio onset from
  `silencedetect=n=-50dB:d=0.05`; the frame before each ripple frame and
  the ripple frame were read by eye on all 24 clicks: no ripple before, the
  ripple on the onset frame.
- The earlier Full HD take's eight click sounds are −0.021, −0.021,
  +0.021, −0.250, +0.084, +0.084, +0.084 and +0.104 ms from the first
  ripple frame, and the earlier 4K take's +0.104, +0.104, +0.104, +0.083,
  −0.021, −0.042, +0.084 and +0.104 ms, all inside one frame. Negative
  means audio before the frame. Each onset was read with `ffmpeg` exiting 0,
  the frame before each onset was read by eye and shows no ripple, and
  every onset agrees with the snap's own `onset` within one frame. The
  3810×2160 takes are separate measurements: their click sounds fall
  between −0.041 ms and +0.105 ms, eight clicks in each full take, and the
  single-line takes' one click each is −0.021 ms (problem-only) and
  +0.084 ms (solution-only).
- With `moveTo` followed by a separate MCP `click` on an earlier take,
  sounds start 4.9 ms and 0.2 ms before the ripple, within one frame.
- The fresh takes' first typing sounds: on the Full HD 30 fps take the
  problem line's glyph frame is 0.966667 s and its sound is at 0.966750 s
  (+0.083 ms), the preceding frame at 0.933333 s shows the caret only; the
  solution line's glyph frame is 4.833333 s and its sound at 4.832875 s
  (0.458 ms before), the preceding frame at 4.800000 s caret only. On the
  4K 30 fps take the problem line is 0.966667 s with its sound at 0.966750 s
  (+0.083 ms), the preceding frame 0.933333 s; the solution line is
  4.833333 s with its sound at 4.832583 s (0.750 ms before), the preceding
  frame 4.800000 s. On the Full HD 60 fps take the problem line is
  0.966667 s with its sound at 0.966750 s (+0.083 ms), the preceding frame
  0.950000 s; the solution line is 4.850000 s with its sound at 4.850125 s
  (+0.125 ms), the preceding frame 4.833333 s. All are inside one frame.
- On the earlier takes, first typing sounds on the Full HD take start
  +0.083 ms after its first problem glyph (0.966667 s to 0.966750 s, the
  preceding frame at 0.950000 s carries the caret only) and 0.937 ms before
  its first solution glyph's frame (4.833333 s, the sound at 4.832396 s, the
  preceding frame at 4.816667 s). On the 4K take they start +0.083 ms
  after the problem glyph (0.966667 s to 0.966750 s, preceding frame at
  0.950000 s) and +0.042 ms after the solution glyph (4.833333 s to
  4.833375 s, preceding frame at 4.816667 s). All are inside one frame.
  The 3810×2160 single-line takes agree on their own line: +0.083 ms at
  0.966667 s to 0.966750 s (preceding frame at 0.950000 s) and +0.125 ms
  at 0.966667 s to 0.966792 s (preceding frame at 0.950000 s).
  This is the precision these takes were read at, not a guarantee for any
  later recording.
- Both earlier takes retain the original sync epoch and all 136 preceding
  events through same-tab, same-origin navigation, with 139 final events.
  The two clicks the navigation separates are snapped from a prediction 2 ms away
  from the frame the ripple appears on, on both takes, and their sounds
  start 0.084 ms and 0.104 ms after it, on both takes. The destination's
  three-action suffix runs once, with one native start/stop pair and the
  final log saved before stop.

## How alignment was read

For click alignment, read frame-to-frame luma difference (YDIF) in a square
of 160 CSS px around the click (320 px at 4K, 160 px at Full HD). Take the first frame at or
after the click's mapped predicted time whose YDIF reaches 0.1, and check
consecutive frames to confirm that the preceding frame has no ripple; a
cursor glide sits before that time and is not the ripple's first frame.
Take the audio onset from the end of its preceding silence with
`silencedetect=n=-50dB:d=0.05`. The signed offset is audio onset minus
visual onset. For intro typing, read the visual onset independently of the
detector: inspect consecutive decoded frames of that glyph's own cell, find
the first frame that shows the typed character, and check by eye that the
frame before it shows only the caret. The cell's luma statistic, or the
`glyph_snaps` entry's own `onset`, can locate candidate frames but cannot
certify its own physical onset; compare the independently read frame time
with that line's first audio onset.

## Motion

Motion in the final video's 1 to 3 s intro window was measured with the
default video-only `mpdecimate` filter:

```sh
ffmpeg -hide_banner -nostdin -v error -ss 1 -t 2 -i final.mp4 -map 0:v:0 -vf mpdecimate -fps_mode vfr -f framemd5 - </dev/null
```

The fresh Full HD 30 fps take retains 53 frames over 2 s, 26.5 visual
changes/s; the fresh 4K 30 fps take retains 52, 26.0/s; the fresh Full HD
60 fps take retains 63, 31.5/s.

The earlier Full HD and 4K takes each retained 63 frames over 2 s, or 31.5
visual changes/s. The 3810×2160 takes are separate
measurements: the full take retained 68 (34.0/s), problem-only 62
(31.0/s) and solution-only 89 (44.5/s); the isolated fixture takes 58
(29.0/s), 54 (27.0/s) and 59 (29.5/s). This filter- and window-dependent
proxy describes visible change, not the browser's paint rate.

A still page is not exactly still in the raw recording. Over a 2 s window
with nothing moving (31.7 s to 33.7 s of each earlier raw take), the whole
frame's YDIF from frame to frame ran from 0.00003 to 0.056 on the Full HD take
(114 of its 120 frames under 0.01) and from 0.0002 to 0.041 on the 4K take
(95 of its 98 frames), and no frame was exactly 0. A cropped block of
static text inside the same window was exactly 0 on 117 of 120 (Full HD)
and 92 of 98 (4K) frames. The ffmpeg
recorder's VP9 takes measured 0.01 to 0.12. This is why `convert` merges
near-identical frames ([pipeline.md](pipeline.md#why-convert-merges-frames)).

## Scrolling and waits

In the recorded take, `scrollBy` with `y: 400, ms: 600` reaches inner
scrollTop 400 while document scrollTop stays 0, as observed by the following
JS. Separate vanilla DOM browser cases confirm current-range shrink/growth,
upward motion and preserved horizontal position, without establishing an
app-specific cause or React compatibility. A step targeting the document
retains its native behavior; this take adds a measured 600 ms settling wait
before the next click.

In separate browser cases on an owned vanilla DOM fixture, without a wait,
immediate next-step JS saw no input; with
`waitFor`, an input inserted about 251 ms after activation received its
first typed character 14 ms after insertion and was filled once. An
already present hidden node with timeout 0 required no poll timer, and an
absent node rejected at its indexed step without running the suffix.
These observations establish the fixture's DOM behavior, not React or
other framework compatibility. The recorded take is one runtime instance
of the same shape and no more: there the replacement input appeared
250.5 ms after activation, its first input event followed 2.9 ms later,
two input events filled the replacement with `42`, and the
pre-replacement field's value was captured as `Árvíztűrő tükörfúrógép`.
The original input was replaced, so that captured value is a
measurement, not text seen in the finished video.

## Compression

The compression levels a finish can use, measured on a busy one minute demo
against its own lossless finish: the VMAF harmonic mean and the size in MB per
minute.

| Size    | Quality    | CRF | VMAF harmonic mean | MB per minute |
| ------- | ---------- | --- | ------------------ | ------------- |
| Full HD | `standard` | 30  | 93.81              | 1.34          |
| Full HD | `high`     | 20  | 96.81              | 3.37          |
| Full HD | `lossless` | 0   | the reference      | 20.36         |
| 4K      | `standard` | 30  | 97.91              | 3.07          |
| 4K      | `high`     | 20  | 99.94              | 7.80          |
| 4K      | `lossless` | 0   | the reference      | 51.41         |

The lossless finish is the reference the VMAF means are measured against, so it
has no mean of its own. Full HD used the `vmaf_v0.6.1` model and 4K the
`vmaf_4k_v0.6.1` model, so the two sizes' numbers are not compared with each
other.
