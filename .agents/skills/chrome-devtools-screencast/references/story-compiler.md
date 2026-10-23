# Structured bug and feature stories

Read this for a complete single-take bug reproduction or working feature demo: `scripts/story-build.mjs` compiles small structured data into a storyboard. Other demos start from a raw template ([templates.md](templates.md)).

## Contents

- [Build](#build)
- [Data fields](#data-fields)
- [Key steps](#key-steps)
- [Section order and timing](#section-order-and-timing)
- [The artifact](#the-artifact)

## Build

Supply creative text and verified app actions in small
structured JSON; the compiler owns intro/end, section order, captions, reading
holds and function assembly. It uses the existing pure storyboard validator and
`assets/ui-elements.json`, without running app code. The script header owns the
full API, error and file-handling contract.

```sh
node scripts/story-build.mjs example --type bug > /tmp/bug-data.json
# Fill every TODO with verified recording-specific data; feature uses --type feature.
node scripts/story-build.mjs build --input /tmp/bug-data.json
node scripts/story-build.mjs build --input /tmp/bug-data.json --out /tmp/bug-packet.json
```

The default is a unique OS-temp work folder, outside the project and installed
skill. Explicit project/skill preservation requires `--keep-project`; it never
permits overwriting input aliases or installed source. Build validates before an
atomic replacement. Invalid data/I/O keeps the source and previous good output.
Exit 2 returns bounded JSON `{ok:false,error,path?}`; success says `syntax-valid`,
with the artifact path, type, ID and step count. Identical data produces identical
artifact bytes. Keep the final packet/video until its requested use is fulfilled.
An abrupt kill before rename can leave only a disposable sibling
`.story-build-*` staging folder beside the output; it cannot publish a partial final packet.

## Data fields

All fields below are required unless marked optional; unknown fields and TODO
strings at any depth reject at a concrete input path. IDs, titles and text are
separate recording data, never changes to the inventory.

| Field                          | Contract                                                                                                                                                                                                                                                                                                                                           |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `schema_version`, `type`, `id` | `1`, `bug` or `feature`, nonempty recording identifier                                                                                                                                                                                                                                                                                             |
| `opening`                      | `{element,title,text}`; bug `opening.problem`, feature `opening.solution`; title and typed text nonempty                                                                                                                                                                                                                                           |
| `starting`                     | `{text,checks}`: visible explanation and nonempty read-only check list                                                                                                                                                                                                                                                                             |
| Check                          | `{selector,present?,text?,value?}`: nonempty selector and at least one assertion; exact `textContent`, exact `value` (including `""`), or boolean DOM presence. Absent checks cannot assert text/value. Presence alone does not imply visibility/readiness                                                                                         |
| `actual`, `expected`           | Bug only: separate nonempty actual error and expected behavior explanations                                                                                                                                                                                                                                                                        |
| `goal`, `result`               | Feature only: nonempty user goal and visible result explanation; bug fields reject                                                                                                                                                                                                                                                                 |
| `actions`                      | Nonempty ordered wrappers `{step,caption?,effect?,effectCheck?,trusted?}`. `step` is an existing operational step: move/click/type/wait/waitFor/scroll/scrollBy/js/key/panels/navigate. Caption is optional nonempty explanatory text. No embedded intro/end or graphical section overrides                                                        |
| `emphasis`                     | Bug `{element:"callout.circle",selector,label}`; feature `{element:"highlight.marker",selector,text}`. Nonempty target and label/exact result phrase, with no cross-type fields                                                                                                                                                                    |
| `ending`                       | `{element:"ending.default",text}` with nonempty final text                                                                                                                                                                                                                                                                                         |
| `navigation`                   | Required for navigate operations; otherwise absent/null. `{origin,destinations:[{actionIndex,url,effectIndex?}]}` with verified exact http(s) origin, absolute same-origin URLs exactly matching operations, ordered one-to-one coverage and 0-based indices. `effectIndex` is required only when that action's effect contains multiple navigates |

## Key steps

`key` is a visual keycap, not an app keypress. Its wrapper requires exactly one
of these preparation routes; the extensions never become runtime key options:

- `effect`: nonempty supplied non-key operational steps, plus
  `effectCheck:{selector,text,evidence}` with exact expected visible text and
  nonempty live preparation evidence. The compiler places visual key, supplied
  effects, then a read-only exact text check that rejects on failure. Verify the declared app operation from checked starting state and app source
  before recording; use a native-key comparison when available. Syntax does not
  establish app effects or native/trusted equivalence. Effects cannot contain nested keys,
  wrapper extensions or extra intro/end.
- `trusted:{evidence,plan}`: supplied unresolved route. Plan is
  `{actions:[{tool,args,expected}],end:{function,holdMs}}`: nonempty actual
  callable name/expected result/function, an argument object, and separately
  verified direct end timing of at least 3700 ms. Build preserves this data;
  it cannot verify tools, trusted semantics or end duration. Complete and verify
  the existing [execution packet](execution-packet.md) and its [trusted route](execution-trusted.md) before using this route.
  `requiresTrustedPacket:true` stays explicit; generated `runFunction` throws
  rather than playing a visual-only story.

## Section order and timing

Bug order: problem intro -> starting explanation -> original actions/captions ->
actual-result caption and circle -> expected-behavior explanation -> clear -> end.
Feature order: solution intro -> separate goal/starting explanations -> original
use actions/captions -> result caption and exact marker -> clear -> end. Captions
use the existing pill at 2600 ms, explanation/result reading holds 1800 ms and
`runOptions.endWait` 3700 ms. Click-only input adds no type/key. Sound placement
continues to use the page's own event log, with no handwritten offsets.

## The artifact

The single JSON artifact contains `storyboard`, `preparation`, `runOptions`,
`preflightFunction`, `outcomeFunction` and `runFunction`. Submit read-only preflight/outcome functions unchanged. Before recording, pass
the full artifact or raw array/file and original options to the shared `prepare`
command in [execution.md](execution.md#preserve-the-used-story-and-capture-evidence).
Playback uses its generated source-bound transfer/capture functions; no per-video
array or tool-response transcription. Preflight checks starting DOM, raw pending storage (must be null)
and declared navigation origin before installation. It returns booleans and
bounded check errors, never page contents. Outcome checks target presence, exact
feature phrase containment and declared key result texts on the actual page;
key checks also occur immediately after each supplied effect. These functions
establish only their DOM assertions, not full app reproduction or video success.
If later actions intentionally replace an earlier key result, outcome failure
must be assessed against the preserved packet; do not suppress the evidence.

Navigation preparation preserves compiled and current-segment return indices,
remaining count and exact stored `{steps,opts}` suffix for every destination.
Follow [execution.md](execution.md#preserve-the-used-story-and-capture-evidence)'s actual same-tab take/origin/epoch checks;
never infer live recording identity from this fragment, rerun the whole story
or start another take. All required starting/actual/expected/goal/result, opening,
ending, key evidence and navigation data remain in `preparation`.

A compiler artifact is a preparation fragment, never the complete packet: [execution-packet.md](execution-packet.md) fills the real environment around it. The compiler assembles sections and timing and validates through the current runtime; it never runs app operations or proves readiness. Outcome checks are DOM checks only: the rendered video, visual and audio QA still follow.
