---
name: ux-verification
description: >-
  Before handing a UI change to a person, have fresh-context agents use the
  running app as a user would, in a real browser, and report what is broken
  with evidence; reproduce, fix and re-check before the handoff. Use after a
  UI change passes its own checks; skip changes nothing renders.
---

# UX verification

A person should not be the first to use a UI change. Once the change passes
its own checks, one or two fresh-context reviewers drive the running app in a
browser the way a user would, measure what moves, and report. You reproduce
what they report, fix it, re-check, and only then hand the change over. This
complements the code review and the tests; it replaces neither.

## Who reviews

Calibrated on 2026-10-10 (BER-833, Plan read mode proof of concept): three
reviewers, each given the same blind brief for the same page, scored against
five issues already known there (toolbar buttons appearing after load, the
comment and ⋮ buttons switching modes instead of acting, edit controls on
hover in a read-only view, a size and position change between modes, a layout
shift of about 0.24). "Further" counts distinct faults beyond those five; a
fault seen in both directions counts once.

| Claude Code reviewer | Known issues found | Further real faults | Tokens | Time |
| --- | --- | --- | --- | --- |
| Haiku | 1, and 2 partly | 1 | 113k | about 3 min |
| Sonnet | 4, and 1 partly | 4 | 146k | 8 min |
| Opus | 5 | 7, the worst ones included | 275k | 30 min |

The three ran at once on one machine, which inflated the Opus time and froze
one of its tabs. Opus measured the two worst faults in full: the page jumping
about 1,100 px when switching modes deep in a long page, and the editor taking
7 to 40 s to become usable with nothing on screen saying so. Sonnet saw both
only in part (a 155 px jump, and "an editor failure hidden behind the read
view"); Haiku saw neither.

- **Routine UI change:** one Sonnet reviewer. This departs on purpose from the
  Opus default for code review: for using an app, Sonnet found nearly as much
  at about half the cost. In Claude Code pass the model to `Agent` explicitly.
- **The UX is the deliverable** (a new surface, a transition, a handoff the
  person asked to have checked): Opus and Sonnet in parallel, Opus on the
  flows and transitions with measurements, Sonnet on a broad sweep including
  phone width.
- **Haiku** only re-checks one named issue after its fix; it is not a
  discovery reviewer.
- **At most two at once** on one machine, each with its own browser session.
  Two at once was not measured; three at once overloaded the machine.
- **Codex:** Sol/medium for each discovery pass, one after the other (a parent
  runs one child at a time), and Luna for re-checks
  ([efficient execution defaults](../berek-delivery/references/efficient-execution.md));
  uncalibrated, so say so in the report.
- **A sandbox** needs a browser CLI, a URL it can reach (the PR's preview) and
  a test account; without any of them the check is not performed, and the
  report says so rather than calling the change verified.

## The brief

Write it blind: describe the surface and what a user does there, never the
issues you know or suspect, because a primed reviewer confirms instead of
finding. The reviewer does not read the diff, the PR, the issue or the source.
Give each reviewer:

- the URL and how to sign in, with a local test account, never a person's
  credentials;
- the flows in user terms: the first load and what appears late, every
  control on the changed surface, each state switch both at the top and deep
  in a long page, hover, keyboard focus, a 390 px wide window, back and
  forward;
- every locale the product ships, phone width included: on BER-833 the
  English-only reviewers saw a toolbar overlap at 320 px, while in Hungarian,
  whose labels are longer, it overlapped at every phone width;
- that controls revealed on hover are reached as a user reaches them, by
  moving the pointer over their owner first: a click at a hidden control's
  place hits what lies under it, and on BER-833 that was reported as the
  control being covered;
- the limits: what it must not click (delete, share, send, publish), no
  typing into content unless input is the subject, its own browser session,
  a scratch directory for evidence, no code or content changes;
- the evidence: screenshots it has looked at, console errors, and numbers
  from the page for anything about motion or timing:
  - layout shifts during load from a `PerformanceObserver` on `layout-shift`
    with `buffered: true`;
  - a jump after a click from an anchor element's `getBoundingClientRect().top`
    before and after, because shifts within 500 ms of input are flagged
    `hadRecentInput` and left out of the layout-shift score;
  - time until a state is usable, polled with `performance.now()` until it
    responds (for an editor, until a typed character appears);
  - each switch repeated several times, since some faults appear only after
    repetition;
- the report: issues ranked by severity, each with steps, expected, actual,
  the evidence path and "unsure" where it cannot tell an app fault from its
  own environment; then what it checked and found fine, and what it did not
  test;
- the stop: when every flow is covered, or after about 20 minutes, reporting
  what it did not reach.

## Browser

On a desktop, `agent-browser` with its own `--session`, with any shared
browser-profile variable unset so it does not reuse a signed-in profile.
Headless Chrome may lack emoji and some fonts: glyphs drawn as "?" boxes are
an environment artefact until a normal browser shows them too. On macOS, if
every screenshot hangs while scripts still run, the display is asleep: the
browser draws no frames (`requestAnimationFrame` never fires), so layout-shift
scores, frame timing and screenshots all come back empty. `caffeinate -u -t 4`
before the capture wakes it where the session may assert user activity; where
it cannot ("Failed to create UserIsActive assertion"), Playwright's headless
shell (`chromium.launch({ headless: true })`) still draws frames and takes
screenshots, so run the measurements as a Playwright script instead.

## Triage, fix, re-check

- Reproduce each finding before acting on it; a report is a claim.
- Sort each one: an app fault, an environment artefact (local configuration,
  a missing backend, fonts), a content problem in the document under review,
  or out of scope, which becomes an issue rather than a silent drop.
- Fix the app faults, re-check each fix, and run a full blind pass again
  after substantial fixes. After two rounds, hand over with the faults still
  open listed rather than looping.
- Hand over with what the reviewers covered, what was fixed and the
  evidence, what remains and why, and what the person should still look at
  themselves. A clean report is not acceptance; the person's own use is.
- In the PR's verification section, name the reviewer models, the date, the
  scope and the outcome; the fixes' screenshots belong in the visual recap.
