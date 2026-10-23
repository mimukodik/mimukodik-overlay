# Waits and scrolling

Read this when a click makes a framework replace its DOM before the next step, or when the demo scrolls the page or an inner container.

## `waitFor` after a DOM replacement

A click can finish before a framework replaces its DOM. Insert `waitFor` on the new editable element before a following `type` or `js`:

```json
[
  { "click": "#activate", "after": 0 },
  { "waitFor": "#cell input", "timeout": 3000 },
  { "type": "#cell input", "text": "42" }
]
```

- `waitFor` means DOM presence, including a hidden match: not visibility, enabled state, no later replacement or finished network work. A selector matching the old wrapper already succeeds, so choose one identifying the new input.
- `timeout` is a finite number >= 0, default 3000 ms. It queries immediately; a present node resolves without a pause. If absent, it polls every 50 ms, capped by the remaining monotonic deadline. A scheduled wake at or beyond the deadline rejects before querying. With timeout 0, the one immediate query succeeds if present and times out if absent.
- Expiration rejects with `storyboard step <i> (waitFor): waitFor <sel> timed out`; invalid CSS rejects promptly with the same indexed runtime wrapper. `validate()` stays pure and does not check CSS syntax.
- Fixed `wait` steps still serve deliberate pacing.

## `scrollBy`: an inner container's contents

```json
[
  { "scrollBy": "#scroller", "y": 800, "ms": 600 },
  { "scrollBy": "#scroller", "y": -200 },
  { "scrollBy": "#scroller", "y": 100, "ms": 0 }
]
```

- `y` is required, finite signed CSS pixels; negative scrolls upward. `ms` is finite >= 0, default 600.
- It queries once and keeps that exact node, its initial scrollTop/Left and the requested initialTop + y. It animates with elapsed-time cosine easing and preserves the initial horizontal position.
- On every frame and the final write, it clamps that request and the interpolated position to the current `max(0, scrollHeight - clientHeight)`: growth can make the original request reachable, and shrinkage can lower the endpoint. Each `scrollTo` uses `behavior: 'instant'`, so CSS smooth behavior does not extend the motion. The final current legal position is written before the next action.
- `ms: 0`, `y: 0`, no overflow or an initially already-clamped endpoint applies the legal position immediately, without waiting for future growth.
- A missing selector, invalid CSS, detachment or layout/write/RAF error rejects at the indexed step and stops further frames and actions; a replacement matching the selector is never used.
- It covers normal downward scrollers, not reverse-flow negative scrollTop, implicit ancestors, shadow roots, virtualized rows or app-controlled resets. Scroll-snap and app updates can override positions; prepare those cases with the `js` action.

## `scroll`: reveal a target

`scroll` reveals a target through its ancestors with `el.scrollIntoView({ behavior: 'smooth', block })` (`block` default `'center'`), then sleeps 600 ms. Target a descendant to reveal it inside its scroller; targeting the container itself reveals the container without moving its contents. The native smooth call and the 600 ms sleep provide pacing, not a native completion guarantee.
