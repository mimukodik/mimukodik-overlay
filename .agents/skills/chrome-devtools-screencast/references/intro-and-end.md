# Intro card and end card

Read this to choose the intro card's mode and texts, or to time the end card. Element names for both are in [ui-elements.md](ui-elements.md) (`opening.*`, `ending.default`).

## Intro modes

The first step of every storyboard is the intro: its backdrop snapping on in one frame is the sync mark the sounds are placed by, and `play()` starts a fresh event log. Choose the mode for the recording:

```json
{ "intro": { "mode": "problem", "issue": "MIM-123", "problem": "The cart total changes on every key." } }
{ "intro": { "mode": "solution", "issue": "MIM-123", "solution": "The cart total changes only with the cart." } }
{ "intro": { "mode": "full", "issue": "MIM-123", "problem": "The cart total changes on every key.", "solution": "The cart total changes only with the cart." } }
```

- `issue` and the selected mode's text are non-empty strings; full mode needs both texts. Omitting `mode` selects full. `title` sets the card's header title.
- Problem mode types only the red line: no strike, dimming, green line or marker, and it rejects `highlight`, including an empty string.
- Solution mode types only the green line: no red line or strike; an optional `highlight` marks a substring of its solution.
- Full mode types and strikes the red problem, then types the green solution; `highlight` must be a substring of the solution.
- No mode has a bottom summary row, and a `metric` option is rejected before playback.
- `speed` is finite and positive (default 1) and divides every duration of the card; `hold` is finite ms >= 0 (default 1600), measured after typing and an optional marker finish, then divided by speed.
- `emoji` is merged over `{ header: '📋', problem: '🐛', solution: '✅' }`; an empty string drops that emoji.
- The card enters, floats without tilt and exits in every mode. Each typed non-space grapheme logs its mode's key voice; full mode logs both. Every mode starts a fresh event log with the same backdrop sync mark.

The intro holds the page still for 1 s before the scrim appears (`leadIn`, default 1000 ms, not divided by `speed`), so the recording always has the luminance step `make` synchronises on. `trim` keeps only the `--head-keep` 0.5 s before that step, so the finished video looks the same.

## The end card

The red end card is the only end card. **It must show for at least 3.0 s in the finished video**: `make` checks this as `end_card_s`.

- **From the storyboard**, the `end` step calls `I.end(value)` and holds until `run()`'s `endWait` is up, counted from the moment before `end()` was called; the card stays on screen. `endWait` defaults to 3700 ms. Keep it unless the packet approves another sufficient hold.
- **As a separate call** (an app that needs real clicks, [manual-effects.md](manual-effects.md)), `__demoIntro.end()` does not inherit `run()`'s `endWait`. Its default hold is 2000 ms and its 350 ms entrance, both divided by `speed`. At the default `speed: 1`, `async () => await window.__demoIntro.end({ hold: 3700 })` is a sufficient example. The preparer supplies approved end options and any wait sufficient for 3 s of final end card; missing end timing blocks recording, and the executor never invents a hold or relies on tool latency to extend it.
- Save the event log and stop the screencast only after the end card's timing has passed.
