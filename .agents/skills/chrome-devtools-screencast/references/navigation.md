# Navigation in a storyboard

Read this when a demo spans two pages through a `navigate` step.

- A `navigate` step saves `{ steps: <the steps after this one>, opts }` as JSON in `sessionStorage['__demoStory']`, starts the navigation in a 50 ms timeout and resolves at once with `{ navigated, at, remaining }`, so the `evaluate_script` call returns before the page unloads.
- **Keep a recording on one origin**: the saved steps and the event log live in `sessionStorage`. The event log survives a same-origin navigation because it is mirrored there.
- On the destination, check the actual destination and the expected stored suffix through the generated `page-<original suffix start>` call, then use the generated `installer-<original suffix start>` capture once. On a strict-CSP page, install the four whole files directly and use the generated `resume-<original suffix start>` capture once ([installer.md](installer.md#strict-pages)). The runtime itself calls `pending()`/`resume()` and continues after the navigate. Receipts, source binding and the identity checks are in [execution.md](execution.md#preserve-the-used-story-and-capture-evidence).
- On `navigated`, keep the recording running and continue on the destination; save the log and stop only after the last segment returns `done`.
- Never rerun the whole storyboard, clear its suffix, resume twice or start a second recording.
- The panels are gone after the navigation, since the document that held them is gone: a storyboard that showed them adds `{ "panels": "show" }` after the `navigate`. A fresh install after navigation also resets the cursor to Mac ([installer.md](installer.md#cursor-style)).

The screencast keeps recording across a navigation in the same tab, and the video's time stays in step with the page's clock. In the measured take, the original synchronization epoch and all 136 preceding events survived unchanged, with 139 final events; the two clicks the navigation separates were snapped from a prediction +50 ms and +66 ms away from the ripple's frame and their sounds still started +0.105 ms and +0.104 ms after it ([measurements.md](measurements.md#sound-alignment)), and the three-action destination suffix ran once.
