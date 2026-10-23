# Screen sizes: desktop, tablet and mobile

Read this when a video is recorded at a tablet or mobile screen size, in landscape, or back at desktop after one.

## Contents

- [Presets](#presets)
- [Call order](#call-order)
- [Video frame size](#video-frame-size)
- [What fits](#what-fits)
- [Network and console facts on tablet and mobile](#network-and-console-facts-on-tablet-and-mobile)
- [Back to desktop](#back-to-desktop)

## Presets

`emulate` takes the page's `pageId` and `viewport: '<width>x<height>x<devicePixelRatio>[,mobile][,touch][,landscape]'`. Always give the device pixel ratio.

| Size                         | Call                                                                | Video     |
| ---------------------------- | ------------------------------------------------------------------- | --------- |
| Desktop (the server default) | none                                                                | 3810x2160 |
| Tablet portrait (iPad Air)   | `emulate { pageId, viewport: "820x1180x2,mobile,touch" }`           | 1640x2360 |
| Tablet landscape (iPad Air)  | `emulate { pageId, viewport: "1180x820x2,mobile,touch,landscape" }` | 2360x1640 |
| Mobile portrait (iPhone 15)  | `emulate { pageId, viewport: "393x852x3,mobile,touch" }`            | 786x1704  |

Use `emulate` for tablet and mobile. `resize_page` alone sets the CSS size but not the `mobile` and `touch` flags.

## Call order

1. `emulate` the open tab, before the `navigate_page` that loads the app. `emulate` needs the tab's `pageId`, so a tab opened with `new_page` is emulated after it opens, and the app is then loaded with `navigate_page`.
2. After `navigate_page`, follow [SKILL.md](../SKILL.md#record)'s Record steps 4 to 8 and [Finish](../SKILL.md#finish), unchanged.

Do not change the screen size after `screencast_start`: set it before the take, and for another size record another take.

## Video frame size

The video's frame size is the CSS viewport times the server's `--force-device-scale-factor=2` ([setup.md](setup.md#what-it-is)), whatever device pixel ratio `emulate` gives the page. A 393x852 page records 786x1704 at a ratio of 1 and of 3 alike; the ratio changes only `take_screenshot` (393x852 at 1, 1179x2556 at 3). The desktop width is 3810, not 3840, because the page's 15 px scrollbar is left out.

## What fits

The effects each measured take showed in the frame:

| Preset           | Seen in the frame                                                                               |
| ---------------- | ----------------------------------------------------------------------------------------------- |
| Tablet portrait  | cursor, click ripple, key caps, captions, end card                                              |
| Tablet landscape | cursor, click ripple, captions                                                                  |
| Mobile portrait  | cursor, click ripple, key caps, captions (at most 80% of the width), intro card (88%), end card |

An effect missing from a row was not checked at that preset. At all four presets `make` placed 97 of 97 typing sounds at the logged viewport size.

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

1. `emulate { pageId }` with no `viewport` clears the override.
2. `resize_page { pageId, width: 1920, height: 1080 }` restores the window.

After both, the page measures `innerWidth` 1920, `innerHeight` 1080 and `devicePixelRatio` 2.
