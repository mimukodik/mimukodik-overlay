# Exact Christmas motion

Use this together with [design.md](design.md). Every loop below is a CSS
animation in [korzo.css](assets/korzo.css) on an element that
[scenery.js](assets/scenery.js) generates. Keep the keyframes, durations,
easings, delays and the `--phase` offsets the generators write. There is no
script-driven motion.

Page content is visible immediately. Add no loading bar, entrance animation,
automatic scrolling, scripted pointer or animated catalogue swap. Filtering
renders the final state directly.

## Continuous loops

All loops repeat infinitely.

| Element | Where | Keyframes and timing | Effect |
| --- | --- | --- | --- |
| `.tram` | Hero street | `market-tram` 25s linear, delay −10.4s | The tram crosses the street and pauses at the market (39% to 48%) |
| `.walker` | Hero street pedestrians | `walk` 7s ease-in-out alternate, `--phase` delay | Steps from −5px to 22px |
| `.apartment` | Lit windows in the hero street and the counter art | `glow` 8s ease-in-out, `--phase` delay | Opacity .2 to .85 and back |
| `.pendant` | Garland ornaments, market wings, star lantern | `pendulum` 8s ease-in-out alternate, `--phase` delay | Swings from −4° to 4° |
| `.window-light` | Display windows | `lightpass` 9s ease-in-out alternate, `--phase` delay | A light beam slides 300px |
| `.hanging` | Paper star in each display window | `swing` 4.6s ease-in-out alternate, `--phase` delay | Swings from −9° to 10° |
| `.light-sign i` | The catalogue's window sign | `lamp` 4s ease-in-out alternate | The lamp glow grows and fades |
| `.porch` | The current checkout step's door | `glow` 3.6s ease-in-out alternate | The porch light glows |

## Hover and focus

These are transitions on real pointer and keyboard states, never staged by a
script.

| Target | State |
| --- | --- |
| Product card, product figure | On hover or focus the window lamp brightens (opacity .22 to .95, .4s) and the device lifts by 5px and tilts −3° (.45s) |
| Buttons | Background change and a 1px press, .18s |
| Header links | Gold text with an underline |
| Shop sign | Lighter wine background |

## Motion control

The footer has a button that pauses every animation. It toggles the
`paused` class on the root element, and the stylesheet's `.paused` rule sets
`animation-play-state: paused` on every element. The button carries
`aria-pressed`, the pause icon with "Mozgás szüneteltetése" while motion
runs, and the play icon with "Mozgás indítása" while paused. Focus stays on
the button after it is pressed.

## Reduced motion

`prefers-reduced-motion: reduce` turns off every animation and transition
through the stylesheet's media query, and the tram rests at the market
(`translate(464px, 40px)`). All scenery stays visible in its resting state.
