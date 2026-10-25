# Preparing the execution packet

Read this when preparing a handoff of an agreed demo to an executor. The packet is the filled block in [executor-prompt.md](executor-prompt.md); the used-story route it relies on is in [execution.md](execution.md#preserve-the-used-story-and-capture-evidence).

Verify the storyboard against [storyboard.md](storyboard.md) and the
script headers. Replace every placeholder in the [executor prompt](executor-prompt.md), including
the installer base and shell paths. For a structured bug/feature story, use [story-compiler.md](story-compiler.md)'s compiler. Its artifact preserves preparation and supplies exact
`preflightFunction`, `outcomeFunction` and `runFunction`; submit the read-only
preflight/outcome functions unchanged through the actual evaluate tool for DOM checks. Pass the compiler artifact, or
the custom raw complete array/absolute JSON file, to the shared `prepare` route
in [execution.md](execution.md#preserve-the-used-story-and-capture-evidence); playback uses its unchanged generated capture/transfer functions. Use `none` only for fields that are genuinely unused.
Missing required information must be resolved before handing it over.

A compiler artifact is a preparation fragment, never the complete actual packet.
Fill the actual URL/tab/login/tool schemas, reset authority, permitted paths,
recorder quality and trusted route from the real environment. Run its
read-only starting preflight before the installer, retain the result, and stop on
failed checks. `requiresTrustedPacket:true` means a verified full fallback is
still required and the generated run refuses playback. Declared key effects need
source and live app-operation evidence; a native-key comparison is an additional
probe where available, never a synthetic trust claim.
Retain outcome checks after playback; actual rendered/video/audio checks remain
mandatory. Generated navigation suffix/options are expectations; active take
identity and the actual navigation response must still be verified by the executor.

Discover tools in the executor's actual session: copy their callable names,
schemas and required page identifiers, not a guessed namespace. The packet
names the recorder's `resize_page` and `emulate` as `resizeTool` and
`emulateTool`, with `size`-role `single-text` receipt checks for each, and the
used input names the screen the user asked for (`fullhd` unless they asked
for another, [screen-sizes.md](screen-sizes.md#presets)). The packet names
the wrapper's `set_recording_fps` as the optional `fpsTool`, with an
`fps`-role `single-text` receipt check, and the used input names the take's
frame rate (`execution.fps`) and compression level (`execution.quality`).
Verify the recorder definition and quality with [setup.md](setup.md). Include shell,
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
