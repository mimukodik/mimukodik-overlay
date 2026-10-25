# Screen sizes: desktop, tablet and mobile

Read this when a video is recorded in 4K, at a tablet or mobile screen size, in landscape, or back at desktop after one.

## Contents

- [Presets](#presets)
- [Call order](#call-order)
- [Video frame size](#video-frame-size)
- [What fits](#what-fits)
- [Network and console facts on tablet and mobile](#network-and-console-facts-on-tablet-and-mobile)
- [Back to desktop](#back-to-desktop)

## Presets

The used input's `execution.screen` names the screen ([execution.md](execution.md#preserve-the-used-story-and-capture-evidence)), and `prepare` turns it into two calls: `size-0` runs `resize_page` and `size-1` runs `emulate`, with these arguments.

| `screen`                      | `size-0` (`resize_page`) | `size-1` (`emulate` viewport)       | Video     | `make --scale` |
| ----------------------------- | ------------------------ | ----------------------------------- | --------- | -------------- |
| `fullhd` (default, Full HD)   | 1920x1080                | `1920x1080x1`                       | 1920x1080 | `1`            |
| `4k` (on request)             | 1920x1080                | none: clears the override           | 3840x2160 | `2`            |
| `tablet` (iPad Air portrait)  | 820x1180                 | `820x1180x2,mobile,touch`           | 1640x2360 | `2`            |
| `tablet-landscape`            | 1180x820                 | `1180x820x2,mobile,touch,landscape` | 2360x1640 | `2`            |
| `mobile` (iPhone 15 portrait) | 393x852                  | `393x852x3,mobile,touch`            | 786x1704  | `2`            |

Record 4K only when the user asks for it. `resize_page` sets the size of the page; `emulate` adds the device pixel ratio and, for tablet and mobile, the `mobile` and `touch` flags.

## Call order

1. On the tab you record, run `size-0` and then `size-1` through `transferFunction`, before the app is loaded. A tab opened with `new_page` gets both calls after it opens. With the packet's `fpsTool`, the prepared `fps` call follows `size-1`.
2. Load the app with `navigate_page` and continue with [SKILL.md](../SKILL.md#record)'s Record steps from `preflight`, unchanged.

The recorder runs headless ([setup.md](setup.md#what-it-is)), so the page keeps its size through every navigation, including one the page starts itself: all five screens kept their size and ratio through the measured takes. A page whose `screen.width`, `screen.height` or `devicePixelRatio` differs from the screen's returns `ok: false` from `preflight`, or from the `page-<n>` after a navigation, and the take stops there: `start`, or that navigation's installer and resume, are refused with a message that names both screens. After the take, `make`'s `screen_stable` check fails a take whose clicks and typed keys logged more than one size. Do not call `emulate` or `resize_page` outside the two prepared calls; for another size, prepare and record another take.

A page without a `<meta name="viewport">` tag lays itself out 980 px wide at `tablet` and `mobile`, as on a real phone: its `innerWidth` is 980 while `screen.width` stays 820 or 393, which is why the checks read `screen`. Such a page is drawn zoomed out, with every effect small, and `make`'s `record_scale` fails (0.802 on a measured mobile take): that is the page's own layout, and this skill does not record it at those screens.

## Video frame size

The video's frame size is the CSS viewport times the page's device pixel ratio, up to the server's `--force-device-scale-factor=2` ([setup.md](setup.md#what-it-is)): the recorder scales down, never up. A 393x852 page records 786x1704 at a ratio of 3 and of 2 alike, and 392x852 at 1 (the width rounded down to even); `take_screenshot` follows the page's own ratio (1179x2556 at 3). The desktop frame includes the page's 15 px scrollbar, so it is 1920 or 3840 wide. `make --scale` names the recorded ratio, so its `record_scale` check catches a take recorded at another size.

## What fits

The effects each measured take showed in the frame:

| Preset           | Seen in the frame                                                                               |
| ---------------- | ----------------------------------------------------------------------------------------------- |
| Tablet portrait  | cursor, click ripple, key caps, captions, end card                                              |
| Tablet landscape | cursor, click ripple, captions                                                                  |
| Mobile portrait  | cursor, click ripple, key caps, captions (at most 80% of the width), intro card (88%), end card |

An effect missing from a row was not checked at that preset. On the headless takes at all five screens the snap found the frame of all 97 annotated intro glyphs.

**The Network and Console panels are for desktop recordings only.** They are 640 px wide, 48 px from the right edge: at 393 px they are cut off on the left and cover the whole page, and at 820 px they cover most of it.

## Network and console facts on tablet and mobile

Leave every `panels` step out of a tablet or mobile storyboard, and every step whose selector targets a panel element (`.dp-*`), such as `{ "circle": ".dp-con .dp-log.error", ... }` in `assets/storyboards/test-page.json`; the installed panels then stay hidden. Say in plain words, in a caption right after the action, what the request or the console line was. Take the facts from a rehearsal of the same flow, not from memory.

On the bundled test page ([templates.md](templates.md#rehearse-on-the-test-page)):

```json
{ "click": "#btn-pay" },
{ "wait": 600 },
{ "caption": "The payment request returned 501", "ms": 2600, "style": "pill" },
{ "wait": 2600 },
{ "caption": "The console logged a failed payment, status 501", "ms": 2600, "style": "pill" },
{ "wait": 2600 }
```

A `caption` step returns once the caption has faded in, and `ms` only sets when it goes, so the `wait` after it keeps it readable before the next step.

## Back to desktop

Each take sets its own screen with its own `size-0` and `size-1`, so a desktop take after a tablet or mobile one needs nothing more: `fullhd` emulates `1920x1080x1` over the earlier override, and `4k` clears it. The page then measures `innerWidth` 1920, `innerHeight` 1080 and a `devicePixelRatio` of 1 (Full HD) or 2 (4K).
