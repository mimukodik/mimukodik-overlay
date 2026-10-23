# Measured alignment

Read this for the measured accuracy of the recorder and the finishing pipeline, or to check a sound against its frame by hand. These are the precision these takes were read at, not a guarantee for any later recording.

## Contents

- [The recorded take](#the-recorded-take)
- [Glyph cell geometry](#glyph-cell-geometry)
- [Single-line and fixture takes](#single-line-and-fixture-takes)
- [Sound alignment](#sound-alignment)
- [How alignment was read](#how-alignment-was-read)
- [Motion](#motion)
- [Scrolling and waits](#scrolling-and-waits)

## The recorded take

The recorded take is 3810×2160 in a 60 fps container, 45.4 s long, with
3.506 s of end card from the current end-card mapping. It preserves all 33
`test-page.json` actions, their own six clicks, both intro texts and the
solution marker, with eleven actions before the final end, 44 in all. It
records eight clicks, 122 key events of which 66 are placed as key sounds
and 56 are dropped by the minimum gap, and 139 events, 136 of them
unchanged across the same-tab, same-origin navigation. 97 of its logged
keys carry an annotated intro glyph cell, and the snap reports an onset
for every one of them; only the first grapheme of each line and problem
glyph index 63 were read by eye from decoded frames, so the rest are
detector-reported counts and not a claim about all 97 individually. The
destination's three-action suffix runs once, with one native start/stop
pair and the final log saved before stop. All `make` checks pass, with
eight snapped clicks and no remaining freezes. No mode has a bottom
summary.

## Glyph cell geometry

With `glyphBox` rounding the cell's scaled edges (`round((x + w) * sx) - round(x * sx)`)
and `exact=1` on the crop filter, replaying on the earlier pre-`exact`
campaign moves only problem glyph index 63 (`3.083333 s` to `3.133333 s`
on the full take and `3.083333 s` to `3.116667 s` on problem-only, leaving
the other 96/97, 53/54 and 43/43 cells unchanged) and matches a 2 px-inset
interior oracle on all 388 annotated cells across both earlier campaigns.
On the current recorded take, problem glyph index 63 (box `[29,56,1597,1116]`
on the full take and `[29,56,1597,1124]` on problem-only) snaps to its own
onset frame (`3.1 s` after `3.083333 s` on the full take and `3.25 s` after
`3.233333 s` on problem-only, both mapping to `2.716667 s` in the final
video, where that key's voice is intentionally dropped by the 60 ms
`key_min_gap` rule after the preceding placed key at `2.667 s`).

## Single-line and fixture takes

The problem-only and solution-only takes are separate measurements of the
same pipeline at the same 3810×2160/60: they are 10.267 s and
10.567 s long, with 3.513 s and 3.515 s of end card, one click each, and
only the selected line's key voice.

The isolated headless fixture takes are separate measurements. An
isolated headless recorder uses the pinned recorder and the same 1920×1080
viewport, scale 2 and 60 fps flags; without a visible scrollbar it records
the whole width, so the full-mode fixture take is 3840×2160, 43.883 s long,
with 3.502 s of end card. This does not change the harness configurations
or their visible-scrollbar 3810 px width measurements, and the 3840 width
does not describe the recorded take above.

Its problem-only and solution-only fixture takes are 10.183 s and 9.783 s,
respectively, both at 3840×2160/60, with 3.500 s of end card. All their
`make` checks pass. Each logs only the selected line's key voice.

The native WebMs lack duration metadata. For these measurements only,
a container-only stream-copy remux with `-copyts` supplies the duration
before `make`; every encoded packet hash and PTS/DTS matches the native
file exactly. No effects are added or drawn during that normalization.

## Sound alignment

- The recorded take's eight click sounds are +0.083, +0.104, +0.105, +0.083,
  +0.104, +0.104, +0.105 and +0.104 ms from the first ripple frame, all
  inside one frame. Negative means audio before the frame. Each onset was
  read with `ffmpeg` exiting 0, and the frame before each onset was read
  by eye and shows no ripple. The single-line takes' one click each is
  −0.021 ms (problem-only) and +0.084 ms (solution-only). The earlier
  recorded takes of the same shape are separate measurements: their click
  sounds fall between −0.041 ms and +0.105 ms, eight clicks in each full
  take.
- With `moveTo` followed by a separate MCP `click` on an earlier take,
  sounds start 4.9 ms and 0.2 ms before the ripple, within one frame.
- First typing sounds on the recorded take start +0.083 ms after its first
  problem glyph (0.950000 s to 0.950083 s, the preceding frame at
  0.933333 s carries the caret only) and +0.125 ms after its first solution
  glyph (4.833333 s to 4.833458 s, the preceding frame at 4.816667 s), inside
  one frame each. The single-line takes agree on their own line: +0.083 ms
  at 0.966667 s to 0.966750 s (preceding frame at 0.950000 s) and +0.125 ms
  at 0.966667 s to 0.966792 s (preceding frame at 0.950000 s).
  This is the precision these takes were read at, not a guarantee for any
  later recording.
- The full take retains the original sync epoch and all 136 preceding
  events through same-tab, same-origin navigation, with 139 final events.
  The two clicks the navigation separates are snapped from a prediction
  +50 ms and +66 ms away from the frame the ripple appears on, and their
  sounds still start 0.105 ms and 0.104 ms after it. The destination's
  three-action suffix runs once, with one native start/stop pair and the
  final log saved before stop.

## How alignment was read

For click alignment, read frame-to-frame luma difference (YDIF) in a 320 px
square around the click (160 CSS px at scale 2). Take the first frame at or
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

The recorded 3810×2160 take retained 68 frames over 2 s, or 34.0 visual
changes/s; the problem-only take retained 62 (31.0/s) and the solution-only
take 89 (44.5/s). The isolated fixture takes are separate
measurements: the full-mode fixture retained 58 frames (29.0/s),
problem-only 54 (27.0/s) and solution-only 59 (29.5/s).
This filter- and window-dependent proxy describes visible change, not the
browser's paint rate.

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
