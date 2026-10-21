# Prepared execution

Read this when choosing who prepares graphical content or when preparing or carrying out a handoff of an agreed demo.
The preparer settles the content and starting state; the executor records,
finishes and checks it without redesigning it.

## Contents

- [Choose the model and effort](#choose-the-model-and-effort)
- [Preserve the used story and capture evidence](#preserve-the-used-story-and-capture-evidence)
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

## Preserve the used story and capture evidence

Every take first runs `node scripts/story-build.mjs prepare --input <used-input.json>`.
Use the already filled complete source: `story:{artifact:"<absolute compiled packet>"}`,
`story:{file:"<absolute JSON array>"}`, or `story:{steps:[...]}`. Supply original
`runOptions`, the selected story's `identity:{kind,label,id?}` when known, and
`execution:{takeId,pageId,origin,rawPath?,scriptBase?,evidencePacket}`. `pageId` is
numeric; `origin` is exact. Omit `rawPath` when native start chooses its path.
The script preserves the original complete array and all options outside the
project/installed skill. Inline input is saved before playback; navigation suffixes
never replace it. This internal preservation is mandatory even without an export
request. Project preservation needs a separate user request and `--keep-project`.

The script header owns the complete input/API. `evidencePacket` contains the
actual `evaluateTool`, `startTool`, `stopTool`, verified save capability and small
receipt checks. Discover their real schemas and observed response formats first.
The recorder evaluate uses `function`, numeric `pageId` and optional `filePath`;
start uses `pageId` and optional recording `filePath`, stop uses `pageId`. There is
no recording-status query. Receipt roles are page/start/stop/capture/trusted/end;
checks are exact JSON path/value assertions against payload, raw tool result or
invocation. A check ID equal to a prepared call ID selects its call-specific
checks; otherwise shared role/tool checks apply. File mode needs positive raw
write assertions containing that call's exact new output path before the take. Use `evaluate-json` only for the actual recorder's one complete
`Script ran on page and returned:` JSON fence, optionally followed by one
`Page navigated to <destination>.` line matching the positive envelope
`result.navigated` string exactly. The complete original response is retained;
unknown, duplicated or mismatched trailing text rejects. Navigation still needs
its source index/count, destination, suffix and options checks. `native-start`/`native-stop` decode
the complete positive sentences and their actual RAW path. Other tools need their
own observed `single-text` or evaluate decoder and positive checks. An arbitrary
expected explanation alone proves no app effect.

Choose save mode before playback. Default temporary snapshots usually use
`save:{mode:"inline",mcpRoots:<actual absolute roots or null when unset>,localWritable:true}`.
The generated call omits evaluate `filePath`, and the shell adapter saves the
actual returned object. Optional filePath mode requires a permitted new destination
and prepared positive file-write receipt checks. Existing files are refused before
invocation; a denied/unknown write never retries run or resume. Do not change roots,
configuration, profiles or clients to make a path writable. An absent packet,
unavailable shell or incomplete save checks means `execution.available:false`:
source is retained, but no execution helper is supplied. Resolve this before take.

Load the exact returned snapshot's `transferFunction` through the available file
reader, without rewriting it or its tool responses. It needs injected actual
`tools`, including the packet's callable tools and `exec_command` with shell
write access to the workdir. A normal sequence is:

```js
await transferFunction(tools, "preflight", prepared.snapshot);
// Install and check all four unmodified scripts using the packet's route.
await transferFunction(tools, "start", prepared.snapshot);
await transferFunction(tools, "page-0", prepared.snapshot);
await transferFunction(tools, "run-0", prepared.snapshot);
```

`preflight` inspects actual origin/URL and requires empty raw story storage; retain
separate app-state checks. `start` saves its actual positive native receipt, then
binds the returned RAW path into `take.json` before run is obtainable. An explicit
prepared RAW path must match that response. Snapshot/source/options never change.
The helper reads the exact prepared invocation through `call`, invokes it once,
then base64/quotes the complete actual response into `ingest` and awaits persistence.
It returns bounded receipt/evidence paths, not page contents. Retain those returned
evidence paths in order for report. Captured `error` is failed playback even if
receipt ingestion succeeded; follow failed-take recovery. A tool error or lost
response proves no new prefix. For cancellation or failed-take interruption,
`interrupt --input <input.json>` takes `{schema_version:1,snapshot,resultReceipt,reason}`
and generates interruption evidence from the actual retained stop/error receipt;
never compose a completed index or interruption envelope by hand. Stop stays available for one own positive-start
recovery if binding publication fails; missing/failed/foreign start cannot authorize
it. `bind --snapshot <used.json> --start <accepted receipt>` can retry only binding,
without another native start. The call adapter durably records its exact invocation before returning it.
Unknown/lost tool or save outcome prevents replay, including stop; an own-known
start permits one recovery stop after another unknown call. Re-ingest a retained
actual result to retry only persistence, never the tool. Do not replay an already
invoked call.

After navigation, use `page-<original suffix start>` to check actual destination,
origin, raw storage, full expected suffix and effective options against the previous
navigation receipt and original start chain. Its actual URL, segment-local `at`,
full-source `remaining` count and contiguous original suffix mapping must agree
before the page check or either continuation call is obtainable. Unknown or externally changed take
identity blocks resume; these links do not attest inaccessible concurrent state.
Then use `installer-<start>` once for the standard installer, or install the four
whole unmodified files directly for strict CSP and use `resume-<start>` once.
The standard capture retains the actual resumed result and does not resume twice.
A final navigation completes only after its destination and empty suffix check,
never from a naked done/0. Direct installations are never wrapped/evaluated as a
CSP bypass. Preserve unrelated storage; no full-story rerun or new recorder start.

Trusted input supplies the full ordered `trustedPlan` with original source indices,
actual tool/args, approved expected descriptions/checks and separately verified
end timing. Use `trusted-<index>`, its `check-<index>` when prepared, then `end` through
the same helper. Each prepared `checkFunction` must return its bound `result.ok:true`
before another operation or end is obtainable; missing or failed checks block
playback and whole completion. Actions without a prepared checker remain valid.
Report lists native operations in their prepared execution order, each with its
own state, exact tool/args and original `sourceIndex`/`sourceStep` association.
Several operations can share a source index without sharing completion. The
prepared end call has a separate row. Expected prose is labelled as a prepared
expectation, never proof of an app effect; source key steps are not reported as
played visual keycaps. A missing required check is pending, a false check failed,
a call not invoked by this adapter not-run, and a missing outcome unknown.
Interruption preserves verified operations and marks remaining unproved rows
interrupted. Compiled trusted run remains blocked. Missing checks or end results
leave execution incomplete. Save the final event log by its existing workflow before
`transferFunction(tools,'stop',prepared.snapshot)` on a successful take. Retain raw,
events, finishing and visual/audio QA independently; receipt success is not video QA.

Only a user request sets independent `request:{name,file,steps}` booleans. All
false is the default: no extra final story report/file/offer/question. After work,
or for a later request while the retained source exists, run:

```sh
node scripts/story-build.mjs report --input <report-input.json>
```

Input is `{schema_version:1,snapshot:"<used.json>",evidence:["<returned evidence paths in order>"],request:{name:true,file:true,steps:true},video:{finishing:"passed",qa:"passed"}}`.
Give only requested fields and only an available actual file. The normal-route
scripted list preserves original order/text/options and marks completed/failed/
pending/unknown/not-run. Trusted rows preserve native operation order and individual
states with original source associations; the original file stays unchanged.
Synthetic click, visual keycap and DOM-presence wait are named accurately;
custom JS uses its supplied indexed description or an honest generic label, never
an inferred app effect. Missing source is unavailable, not rebuilt from a template.
Indexed failures prove only their awaited prefix; missing/corrupt/foreign evidence
cannot complete. Storyboard completion and video finishing/QA remain separate.
The shared `readUsedStory` is the source/identity access point for later packaging;
this route performs no selection or ZIP export and makes no packaging offer.

## Prepare the packet

Verify the storyboard against [storyboard.md](storyboard.md) and the
script headers. Replace every placeholder in the prompt below, including
the installer base and shell paths. For a structured bug/feature story, use [storyboard.md](storyboard.md#structured-bug-and-feature-stories)'s compiler. Its artifact preserves preparation and supplies exact
`preflightFunction`, `outcomeFunction` and `runFunction`; submit the read-only
preflight/outcome functions unchanged through the actual evaluate tool for DOM checks. Pass the compiler artifact, or
the custom raw complete array/absolute JSON file, to the shared `prepare` route
above; playback uses its unchanged generated capture/transfer functions. Use `none` only for fields that are genuinely unused.
Missing required information must be resolved before handing it over.

A compiler artifact is a preparation fragment, never the complete actual packet.
Fill the actual URL/tab/login/tool schemas, reset authority, permitted paths,
recorder quality and trusted route below from the real environment. Run its
read-only starting preflight before the installer, retain the result, and stop on
failed checks. `requiresTrustedPacket:true` means a verified full fallback is
still required and the generated run refuses playback. Declared key effects need
source and live app-operation evidence; a native-key comparison is an additional
probe where available, never a synthetic trust claim.
Retain outcome checks after playback; actual rendered/video/audio checks remain
mandatory. Generated navigation suffix/options are expectations; active take
identity and the actual navigation response must still be verified below.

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

NEW TAKE: before installing, load the unchanged transferFunction from the
prepared snapshot and invoke its 'preflight' call. Retain its actual page receipt.
Require the correct page/origin, pendingRaw === null and the packet's app
starting-state checks. Any stored value, malformed/unknown storage or an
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
screencast start. Use the shared source/evidence procedure above. Load the snapshot's exact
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
await transferFunction(tools, 'resume-<original suffix start>', snapshot)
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
node "<SKILL>/scripts/trim.mjs" make "<RAW>" --events "<EVENTS>/events.json" --out "<FINISH>"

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
or quality/footer fallback. Do not claim savings or success without QA. If and only if story fields were
requested, use the shared report CLI with the retained ordered evidence and
separate finishing/QA status. Return only requested fields and an available actual
source file. No request means no extra report, offer or question. A late request
uses retained original data; missing data is unavailable, never reconstructed.
```
