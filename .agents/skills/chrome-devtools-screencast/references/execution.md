# Prepared execution

Read this when choosing who prepares graphical content or when preparing or carrying out a handoff of an agreed demo.
The preparer settles the content and starting state; the executor records,
finishes and checks it without redesigning it.

## Contents

- [Choose the model and effort](#choose-the-model-and-effort)
- [Prepare the packet](#prepare-the-packet)
- [Copyable executor prompt](#copyable-executor-prompt)

## Choose the model and effort

Honor the user's explicit model, effort and resource choices. Use only
model, effort and delegation controls actually exposed in the session;
these instructions guide a choice, not an automatic router.

- **Prepared storyboard execution:** choose a less expensive suitable
  model with `medium` reasoning effort. Prefer a new subagent with clean
  context, given the complete verified packet below and access to its
  actual tools/files. It records, finishes and checks the agreed demo;
  it does not redesign graphics or rewrite approved content. The parent
  retains responsibility for checking final artifacts before handover.
- **Graphics, design and necessary UI-code preparation:** choose an
  available model at the parent's capability tier or one tier weaker.
  Compare exposed capability descriptions and relevant observed results
  for image understanding, design and UI-code ability; use `medium` or
  `high` effort according to complexity. Do not invent a tier hierarchy,
  visual ranking or benchmark from missing comparison data. Actual
  page-rendered images/video still require the user's graphical decision.

Briefly disclose the chosen settings and basis, including unknown
comparisons or unavailable controls. If model/effort selection is absent,
continue with the current model and disclose the limitation; if delegation
is absent, use the prepared packet in the current or a separate session.
Do not claim an unavailable setting was applied or savings were measured.
If a suitable graphical choice within the allowed tiers cannot be
identified, clarify that real choice before assigning it; do not silently
select a stronger tier or depart materially from the user's resource
preference. No model names, environment-specific switches or adapters are
needed for this policy.

## Prepare the packet

Verify the storyboard against [storyboard.md](storyboard.md) and the
script headers. Replace every placeholder in the prompt below, including
the installer base and shell paths. Supply the complete step array inline
or as a readable absolute JSON file; paste that array into the run function
before submitting it. Use `none` only for fields that are genuinely unused.
Missing required information must be resolved before handing it over.

Discover tools in the executor's actual session: copy their callable names,
schemas and required page identifiers, not a guessed namespace. Verify the
recorder definition and quality with [setup.md](setup.md). Include shell,
file reading and image viewing capabilities as well as recorder tools.
Ensure every output is in a permitted write root. Prepare any app server,
login, authorized reset and trusted-event fallback before the take. Verify
that a trusted-event fallback supplies approved direct end options and any
wait sufficient for at least 3 s of final end card. Direct `intro.end()`
does not inherit `run()`'s `endWait`: its default 2000 ms hold and 350 ms
entrance are divided by `speed`. At default speed 1, `end({ hold: 3700 })`
is a sufficient separate-call example. Missing end timing blocks handoff;
the executor must not invent it or rely on tool latency to extend the hold.

For a new take, inspect the chosen tab's raw `__demoStory` storage before
the auto-resuming installer. An unrelated suffix must never run. Specify
whether a fresh tab or a concrete reset is authorized; permission to record
does not authorize deleting saved work. A known active-take continuation
instead needs its actual navigation result, expected suffix and options,
take identity, page identity and same origin. Do not infer these from a
saved suffix alone.

## Copyable executor prompt

Copy the whole block after filling it. The procedures inside are part of
the handoff, so a fresh executor receives them with the packet.

````text
Record and finish this prepared demo using the supplied skill and packet.
Use the packet's chosen model/effort where controls are available; otherwise
report the limitation. Execute at `medium` effort unless the user chose
otherwise. Keep approved content and graphics unchanged; return missing
preparation to the parent rather than redesigning it. The parent checks
final artifacts before handover.
Keep its content, scripts, timing and live-page effects unchanged. Sounds
come only from the page's event log. Do not add effects in post-production.

PACKET
- Execution settings: <chosen model/effort, user overrides, selection
  basis and unavailable controls; fresh subagent where supported>
- Absolute skill folder: <SKILL>
- Storyboard: <complete JSON array or readable absolute JSON file>
- Run options: <approved storyboard options; {} uses run's 3700 ms endWait>
- App URL and origin: <URL; exact origin>
- Starting state and read-only checks: <visible state, selectors, field
  values, login, scroll position and checks proving readiness>
- Authorized preparation: <app/script server commands and working folders,
  login/preconditions; already-running servers and their addresses>
- Chosen page/tab: <identifier, selection/open tool and exact arguments>
- Mode: <NEW TAKE or KNOWN ACTIVE TAKE CONTINUATION>
- New-take reset authority: <none, or exact authorized fresh-tab/reset
  actions, tools and arguments; preserve unrelated saved work>
- Active continuation identity: <none, or take/raw recording identity,
  recording status, page ID, origin, actual {navigated, at, remaining}
  result, destination, expected stored {steps, opts} and matching checks>
- Expected visible outcomes: <approved outcomes to check in final images>
- Tools: <exact exposed callable names and schemas/relevant arguments for
  page discovery/selection/open/navigation, evaluate, recording start/stop,
  shell, file reading and image viewing; required page IDs on every call;
  actual evaluate function, filePath and optional argument support>
- Script base and status: <address ending in /; already running or command>
- Installer route: <standard or direct whole-file for strict CSP>
- Navigation plan: <none, or approved same-origin destinations and expected
  remaining suffix/options after each navigate step>
- Trusted-event plan: <none, or prepared ordered actions, actual MCP click
  UIDs/discovery, press_key tools/arguments, expected effects and explicit
  approved end options/speed and any wait verified to keep the final end
  card for at least 3 s; direct end does not inherit run's endWait>
- Permitted absolute paths: <RAW>, <EVENTS>/events.json, <FINISH>
- Expected final artifacts: <FINISH>/rec-final.mp4, <FINISH>/make.json,
  <FINISH>/qa/sheet.png and every frame listed in make.json; raw and events
- Authorized repair/retry: <none, or concrete bounded actions>

Before recording, read <SKILL>/SKILL.md and the storyboard and verify that
all required packet data, files, tools and permissions are available. Stop
and name a missing requirement rather than guessing a tool or app state.
Perform the supplied preparation, serve/open/select actions and only the
explicitly authorized reset if needed. Confirm server readiness.

NEW TAKE: before installing, use the actual evaluate tool on the selected
page with this read-only function, keeping its response:
() => ({ url: location.href, origin: location.origin,
  pendingRaw: sessionStorage.getItem('__demoStory') })
Require the correct page/origin, pendingRaw === null and the packet's app
starting-state checks. Any stored value, malformed/unknown storage or an
inability to inspect it blocks startup. Return it to the preparer; do not
run the installer, start recording or blindly remove storage. If the
packet authorizes a fresh tab or concrete reset, perform only that action
and repeat storage AND app-state checks on the resulting chosen tab.
Reloading or opening a tab is not evidence that its storage is empty.

For a NEW TAKE, install only after preflight passes. A KNOWN ACTIVE TAKE
CONTINUATION skips new-take startup and uses the continuation procedure
below, keeping the existing recording active. For the standard route submit this
actual function to the exposed evaluate tool, with its required page ID.
Replace only the base address with the packet's verified script base:

async () => { const base = 'http://127.0.0.1:8765/'; const load = async (f) => (0, eval)('(' + await (await fetch(base + f, { cache: 'no-store' })).text() + ')')({ base }); const r = { overlay: await load('overlay.js'), intro: await load('intro.js'), story: await load('storyboard.js'), panels: await load('panels.js') }; if (window.__demoStory.pending()) r.resumed = await window.__demoStory.resume(); return r; }

For a NEW TAKE, require successful installation of all four scripts before
screencast start. Start with the packet's actual tool/arguments and absolute
RAW path. For storyboard execution, submit ONE run call with the packet's
unchanged steps and approved options (a prepared trusted-event plan instead
uses the TRUSTED EVENTS procedure below):

async () => window.__demoStory.run(<PASTE COMPLETE STEP ARRAY>, <RUN OPTIONS>)

Await its result. {done: true, steps, ms, clicks, keys} is completion.
For {navigated, at, remaining}, keep recording and follow the continuation
procedure below; do not save a partial log as the completed take.

KNOWN ACTIVE TAKE CONTINUATION (also after this run's planned navigation):
wait for the destination, then verify the actual navigation result, active
take/raw recording identity, same page/tab and origin, destination and raw
stored {steps, opts} against this run's expected suffix and options. A
cross-origin destination, mismatch or unknown identity is a failed take,
not permission to resume unrelated work. Preserve matching storage and
rerun the standard installer: it resumes automatically. Inspect its
resumed result for completion or the next planned navigation. Never run
the whole storyboard again, clear its suffix or call resume a second time.

DIRECT WHOLE-FILE ROUTE: follow the direct-file prose in
<SKILL>/references/storyboard.md ("The installer and strict pages"). Read
each unmodified file in order: scripts/overlay.js, scripts/intro.js,
scripts/storyboard.js, scripts/panels.js. Submit each entire function
expression as the actual evaluate tool's function in a separate call,
with its required page ID. Do not eval, fetch, wrap, shorten or edit the
files as a CSP bypass, and do not change CSP. Pass panels' optional {base}
only through arguments supported by the actual tool schema. If unsupported,
install without base; if its footer module cannot load, disclose the
wordmark-only footer. After all four direct installs, only for a verified
active continuation, submit this pending/resume branch ONCE explicitly
(the separate installs do not auto-resume):
async () => window.__demoStory.pending() ? await window.__demoStory.resume() : { done: true, steps: 0, ms: 0, clicks: 0, keys: 0 }
Require the verified expected suffix; an unexpected empty result is a
failed continuation. For a new take use the one run call above after start.

TRUSTED EVENTS: storyboard clicks are synthetic. If the app requires trusted
input, replace the run call with only the packet's prepared fallback after
installation and recording start, following SKILL.md's
"Without the storyboard" and storyboard.md/script headers. Glide via
__demoCursor.moveTo, then use the actual MCP click on the prepared element;
use press_key for a real key. A storyboard key is a visual keycap, not a
real keypress. Require the packet's verified end timing before this take:
direct __demoIntro.end() has a default 2000 ms hold, divided by speed,
and does not inherit run's endWait. Missing timing blocks preflight; do
not invent an end hold, add an unapproved wait or rely on save/tool latency.
Execute and await the supplied sufficient end timing unchanged. An
unexpected synthetic rejection returns for preparation repair; do not
improvise new actions mid-take.

After completion, save the FINAL event log using the exposed evaluate tool
with function () => window.__demoEvents and filePath <EVENTS>/events.json,
plus the required page identifier. Verify that the JSON file was written.
Only then stop the screencast; retain its response and actual raw path.
Run this shell command with the filled absolute paths quoted:
python3 "<SKILL>/scripts/trim.py" make "<RAW>" --events "<EVENTS>/events.json" --out "<FINISH>"

Require exit 0, make.json.ok true and all checks passing: freezes,
unsnapped === 0, and end_card_s >= 3.0. For storyboard run, preserve its
default 3700 ms endWait unless the packet approves another sufficient hold;
the trusted-event path uses its separately approved end timing. Open
<FINISH>/qa/sheet.png and EVERY frame listed in make.json (clicks, first
typed keys and the end card's start/last frame). Compare their visible
content to the approved outcomes. Failed or unavailable visual QA is not
a successful handover.

FAILURE: a validation TypeError means no step played; preserve any
retrievable log as failure evidence (it may predate this take), stop the
failed take and report its indexed error for preparation repair. For runtime, navigation
or install failure, preserve any available log and raw artifact, stop an
active recording when possible and report the precise failed step. If
log saving fails, report it and preserve any retrievable log; stopping
before log save is permitted only as failed-take recovery. Retain make
stdout/stderr, exit status and any report on finishing failure; consult
<SKILL>/references/pipeline.md. Apply only the packet's bounded authorized
repair/retry; otherwise return the failure to its preparer.

Hand over final video, raw/events/report paths, actual model/effort and execution environment
where known, QA image paths inspected and anomalies. Say the skill is
experimental and has not yet been used on real work, and report breakage
or quality/footer fallback. Do not claim savings or success without QA.
````
