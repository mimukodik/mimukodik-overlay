# Effects without the storyboard

Read this for an app that ignores synthetic clicks (the storyboard's `click` is synthetic, `isTrusted` false). Prepare the effects as separate calls before the take, with real MCP clicks and keys. In a prepared handoff these calls run as the packet's trusted plan ([execution-trusted.md](execution-trusted.md)).

**Verify the end-card timing first.** Direct `__demoIntro.end()` does not inherit storyboard `run()`'s 3700 ms `endWait`: its default hold is 2000 ms and its durations are divided by `speed`, so the preparer supplies approved end options and any wait sufficient for at least 3 s of final end card ([intro-and-end.md](intro-and-end.md#the-end-card)). An incomplete fallback blocks recording; do not invent a missing hold during execution.

- **Play the intro alone** and wait for it:
  ```js
  async () =>
    await window.__demoIntro.play({
      issue: "…",
      title: "…",
      problem: "…",
      solution: "…",
      highlight: "…",
    });
  ```
- **Glide, then click through the MCP**: one `evaluate_script` call, `async () => { await window.__demoCursor.moveTo('#save'); }`, then a separate `click` on that element's `uid`. The real pointer-down draws the ripple and logs the click the sound is placed by.
- **Press a real key** with `press_key`; the key caps pop on it. A storyboard `key` step is a visual cap, not a real keypress.
- **Caption, highlight and circle** as the plan says: `window.__demoCursor.caption('…', { karaoke: true })`, `.highlight('sel', 'exact words')`, `.circle('#total', { label: 'here' })`; `caption(null)`, `clearHighlights()` and `clearCircles()` remove them.
- **Show the panels** with `window.__demoPanels.show()` ([panels.md](panels.md)).
- **End on the end card**: a sufficient separate-call example at the default `speed: 1` is `async () => await window.__demoIntro.end({ hold: 3700 })`. Await the approved end timing before saving the log and stopping.

Each pause between two calls stays in the raw video; `trim` cuts the still wait before each MCP click and the head and tail ([pipeline.md](pipeline.md#what-trim-cuts)), but a floating card or the panels keep the page moving. An unexpected synthetic rejection during a take goes back for preparation repair: do not improvise new actions mid-take.
