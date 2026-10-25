# The copyable executor prompt

Read this when handing a prepared demo to a fresh executor. Fill the packet first ([execution-packet.md](execution-packet.md)).

## Contents

The block below is one piece; its parts, in order:

- The role and the PACKET fields to fill.
- Readiness checks before recording.
- NEW TAKE: the two size calls, the frame rate call when the packet names `fpsTool`, preflight, the standard installer, start and the one run.
- KNOWN ACTIVE TAKE CONTINUATION after a navigation.
- DIRECT WHOLE-FILE ROUTE for strict CSP pages.
- TRUSTED EVENTS for apps that reject synthetic input.
- Saving the event log, stopping, `make` and visual QA.
- FAILURE handling and the hand-over.

## The prompt

Copy the whole block after filling it. The procedures inside are part of
the handoff, so a fresh executor receives them with the packet.

```text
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
- Storyboard: <compiled artifact with exact run/preflight/outcome functions, or complete raw JSON array/readable absolute JSON file>
- Used-story snapshot: <absolute used.json from prepare; original complete source/options, identity, actual evidencePacket, chosen save mode and exact transferFunction>
- Requested final story fields: <name/file/steps booleans; all false by default>
- Run options: <approved storyboard options; {} uses run's 3700 ms endWait>
- App URL and origin: <URL; exact origin>
- Starting state and read-only checks: <visible state, selectors, field
  values, login, scroll position and checks proving readiness>
- Authorized preparation: <app/script server commands and working folders,
  login/preconditions; already-running servers and their addresses>
- Chosen page/tab: <identifier, selection/open tool and exact arguments>
- Screen: <fullhd (default), or 4k, tablet, tablet-landscape or mobile on
  the user's request; the used input's execution.screen, and SCALE for
  make: 1 for fullhd, 2 for the others>
- Frame rate: <30 by default, up to 60 only on the user's request; the
  used input's execution.fps, and FPS for make>
- Quality: <standard by default, high or lossless only on the user's
  request; execution.quality, and QUALITY for make>
- Mode: <NEW TAKE or KNOWN ACTIVE TAKE CONTINUATION>
- New-take reset authority: <none, or exact authorized fresh-tab/reset
  actions, tools and arguments; preserve unrelated saved work>
- Active continuation identity: <none, or take/raw recording identity,
  recording status, page ID, origin, actual {navigated, at, remaining}
  result, destination, expected stored {steps, opts} and matching checks>
- Expected visible outcomes: <approved outcomes to check in final images>
- Tools: <exact exposed callable names and schemas/relevant arguments for
  page discovery/selection/open/navigation, evaluate, recording start/stop,
  the recorder's resize_page and emulate, its set_recording_fps when the
  packet names fpsTool, shell, file reading and image viewing; required page IDs on every call;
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
explicitly authorized reset if needed. Confirm server readiness. Never call
the emulate or resize tool yourself, not even to test.

NEW TAKE: load the unchanged transferFunction from the prepared snapshot. On
the chosen tab, before the app is loaded, run
transferFunction(tools,'size-0',snapshot) and then
transferFunction(tools,'size-1',snapshot): they set the packet's screen.
When the packet names fpsTool, run
transferFunction(tools,'fps',snapshot) after them: it sets the packet's
frame rate.
Then load the app and, before installing, invoke its 'preflight' call.
Retain its actual page receipt.
Require the correct page/origin and screen, pendingRaw === null and the
packet's app starting-state checks. Any stored value, malformed/unknown storage or an
inability to inspect it blocks startup. Return it to the preparer; do not
run the installer, start recording or blindly remove storage. If the
packet authorizes a fresh tab or concrete reset, perform only that action
and repeat storage AND app-state checks on the resulting chosen tab.
Reloading or opening a tab is not evidence that its storage is empty.

For a NEW TAKE, install only after preflight passes. A KNOWN ACTIVE TAKE
CONTINUATION skips new-take startup and uses the continuation procedure
below, keeping the existing recording active. For a NEW TAKE's standard installation submit this
actual function to the exposed evaluate tool, with its required page ID.
Replace only the base address with the packet's verified script base:

async () => { const base = 'http://127.0.0.1:8765/'; const load = async (f) => (0, eval)('(' + await (await fetch(base + f, { cache: 'no-store' })).text() + ')')({ base }); const r = { overlay: await load('overlay.js'), intro: await load('intro.js'), story: await load('storyboard.js'), panels: await load('panels.js') }; if (window.__demoStory.pending()) r.resumed = await window.__demoStory.resume(); return r; }

For a NEW TAKE, require successful installation of all four scripts before
screencast start. Follow <SKILL>/references/execution.md ("Preserve the used story and capture evidence"). Load the snapshot's exact
transferFunction. Its preflight runs before installation. Start only through
transferFunction(tools,'start',snapshot); retain its positive receipt and bound
actual RAW path. Obtain and capture page-0, then ONE generated run-0 via the same
helper. Compiled and raw stories use this same source-bound capture; do not paste
arrays or hand-compose returned JSON. Trusted input uses its prepared ordered
trusted/check/end calls instead.

Await capture and persistence. A done result proves only the exact bound remaining
segment, with its actual page/start receipts; report verifies the whole chain.
For {navigated, at, remaining}, keep recording and follow the continuation
procedure below; do not save a partial log as the completed take.

KNOWN ACTIVE TAKE CONTINUATION (also after this run's planned navigation):
wait for the destination, then verify the actual navigation result, active
take/raw recording identity, same page/tab and origin, destination and raw
stored {steps, opts} against this run's expected suffix and options. A
cross-origin destination, mismatch or unknown identity is a failed take,
not permission to resume unrelated work. Preserve matching storage. Use the generated page-<suffix start> check through
the transfer helper, then installer-<start> ONCE for the standard route. It
auto-resumes and captures the actual resumed result; inspect failure/navigation. Never run
the whole storyboard again, clear its suffix or call resume a second time.

DIRECT WHOLE-FILE ROUTE: follow the direct-file prose in
<SKILL>/references/installer.md ("Strict pages"). Read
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
await transferFunction(tools, 'resume-<original suffix start>', snapshot)
Require the verified expected suffix; an unexpected empty result is a
failed continuation. For a new take use the one run call above after start.

TRUSTED EVENTS: storyboard clicks are synthetic. If the app requires trusted
input, replace the run call with only the packet's prepared fallback after
installation and recording start, following
<SKILL>/references/manual-effects.md, execution-trusted.md and the script
headers. Glide via
__demoCursor.moveTo, then use the actual MCP click on the prepared element;
use press_key for a real key. A storyboard key is a visual keycap, not a
real keypress. Require the packet's verified end timing before this take:
direct __demoIntro.end() has a default 2000 ms hold, divided by speed,
and does not inherit run's endWait. Missing timing blocks preflight; do
not invent an end hold, add an unapproved wait or rely on save/tool latency.
Use the generated trusted-<index>, check-<index> and end invocations through
the same transfer helper, retaining their actual receipts. Execute and await
the supplied sufficient end timing unchanged. An
unexpected synthetic rejection returns for preparation repair; do not
improvise new actions mid-take.

After completion, save the FINAL event log using the exposed evaluate tool
with function () => window.__demoEvents and filePath <EVENTS>/events.json,
plus the required page identifier. Verify that the JSON file was written.
Only then use transferFunction(tools,'stop',snapshot); retain its actual native
stop receipt and bound raw path.
Run this shell command with the filled absolute paths quoted:
node "<SKILL>/scripts/trim.mjs" make "<RAW>" --events "<EVENTS>/events.json" --out "<FINISH>" --scale <SCALE> --fps <FPS> --quality <QUALITY>

Require exit 0, make.json.ok true and all checks passing: freezes,
unsnapped === 0, end_card_s >= 3.0, record_scale and screen_stable. For storyboard run, preserve its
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
or quality/footer fallback. Do not claim savings or success without QA. If and only if story fields were
requested, use the shared report CLI with the retained ordered evidence and
separate finishing/QA status. Return only requested fields and an available actual
source file. No request means no extra report, offer or question. A late request
uses retained original data; missing data is unavailable, never reconstructed.
```
