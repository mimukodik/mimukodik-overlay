# Prepared execution

Read this when preparing or executing a prepared demo, and before every take for the used-story snapshot and the transfer helper. The preparer settles the content and starting state; the executor records, finishes and checks it without redesigning it.

## Contents

- [Preserve the used story and capture evidence](#preserve-the-used-story-and-capture-evidence)
  - [Save mode](#save-mode)
  - [The transfer helper](#the-transfer-helper)
  - [Failures, interruption and binding](#failures-interruption-and-binding)
  - [Navigation continuation](#navigation-continuation)

Related references:

- Choosing the executor's model and effort: [execution-model.md](execution-model.md).
- Filling the handoff packet: [execution-packet.md](execution-packet.md).
- The copyable prompt for a fresh executor: [executor-prompt.md](executor-prompt.md).
- Trusted input (real MCP clicks and keys): [execution-trusted.md](execution-trusted.md).
- The requested story report: [story-report.md](story-report.md).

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

### Save mode

Choose save mode before playback. Default temporary snapshots usually use
`save:{mode:"inline",mcpRoots:<actual absolute roots or null when unset>,localWritable:true}`.
The generated call omits evaluate `filePath`, and the shell adapter saves the
actual returned object. Optional filePath mode requires a permitted new destination
and prepared positive file-write receipt checks. Existing files are refused before
invocation; a denied/unknown write never retries run or resume. Do not change roots,
configuration, profiles or clients to make a path writable. An absent packet,
unavailable shell or incomplete save checks means `execution.available:false`:
source is retained, but no execution helper is supplied. Resolve this before take.

### The transfer helper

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
// Check the outcome and save the final event log, then:
await transferFunction(tools, "stop", prepared.snapshot);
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
response proves no new prefix.

### Failures, interruption and binding

For cancellation or failed-take interruption,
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

### Navigation continuation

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
