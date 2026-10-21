# Animation catalog

- [Choose only when requested](#choose-only-when-requested)
- [Callable discovery](#callable-discovery)
- [Requested visual browser and audits](#requested-visual-browser)
- [Sources and refresh](#sources-and-refresh)
- [Shared schema and usage](#shared-schema-and-usage)
- [Integrate and extend](#integrate-and-extend)

## Choose only when requested

Ordinary demos use the existing recording-script APIs. Usage distinguishes a local adaptation from inspiration; it never promises the entire upstream look. Use the catalog when the user asks to open, browse or search it, requests a new animation, or chooses a catalog ID/link. A standalone catalog request goes directly to the commands below and needs no recorder, recording setup or video finishing. An unimplemented result is a candidate, never permission to select or install it. An agent-proposed new animation needs the user's permission before selection/integration; show actual page-rendered images/video for their graphical decision. After actual integration, mark its file/function usage with the command below. No effect is drawn in post-production.

## Callable discovery

Run from the skill folder with Node.js 26.10.0 or newer. Search and show are offline, metadata-only and never install anything. Use the bounded JSON commands rather than reading the full snapshot. English and Hungarian queries search the stored names/descriptions with the same `search --query ...` command, without a language switch:

```sh
node scripts/catalog.mjs search --query 'marker highlight text' --source hyperframes --used yes --limit 3
node scripts/catalog.mjs search --query 'highlight' --limit 3
node scripts/catalog.mjs search --query 'kiemelés' --limit 3
node scripts/catalog.mjs search --role caption --license-access permissive --limit 5
node scripts/catalog.mjs show hyperframes:component:inline-highlight
node scripts/catalog.mjs sources
node scripts/catalog.mjs validate
node scripts/catalog.mjs check-usage --root /absolute/repository
```

Search emits one JSON object: `schema_version`, `command`, `ranking`, `query`, `filters`, `total`, `limit`, `truncated`, `results`. Default limit is 5; maximum is 50. Results contain stable `id`, `source`, `license`, descriptions, video roles/reason, compatibility, download/preview/catalog links, dependency/options metadata and `usage`. `integration_state` is `adapted`, `inspired` or `none`; `usage: []` means no local reference. `--used yes` finds any usage reference, including inspiration. `show` resolves one exact ID, including retired annotations. Exit 0 means success (empty search is success); 2 invalid arguments/data; 3 network/source failure. Errors are JSON on stdout, including malformed nested objects/scalars and invalid URL syntax; no traceback is emitted for invalid catalog data and error messages are capped at 1000 characters. `--help` is human-readable.

Filters are ANDed: `--source`, `--kind` (`block`, `component`, `example`, `css`, `react`), exact `--tag`, `--role`, `--used any|yes|no`, `--license-access permissive|conditional`, `--compatibility adapt-live|css-live|port-react`. Query terms are Latin words/numbers, accent-insensitive and ORed. Score counts distinct matches with name/title/tags weights 8/5/3, and source description/notes/video reason/current localized descriptions weight 1, then stable ID breaks ties. Repeated words do not inflate scores. This lexical search does not translate queries or promise equal HU/EN results and may miss synonyms; rephrase a no-result query rather than assuming semantic search. Query/notes never leave the machine.

Reproducible recommendation: the first command returns locally adapted `inline-highlight` with `overlay.js` / `highlight`, its Apache-2.0 source and wrapping marker description. Recommend the existing `highlight` storyboard step for this request; do not copy the upstream snippet again.

## Requested visual browser

For a request to open or browse the catalog, such as “open the animation catalog” or “nyisd meg a katalogust nekem”, run this **Node.js** entry point on macOS without recorder setup:

```sh
node scripts/catalog-browser.mjs
node scripts/catalog-browser.mjs --source hyperframes --out /tmp/animation-catalog.html
```

It generates one self-contained dark HU/EN page from the saved snapshot. The collapsible video-role tree has real upstream tag/import/name subcategories under each source. Header search matches names, tags and English/Hungarian descriptions accent-insensitively (AND across words). Every available category/query match appears on the same view; there is no pagination. Query persists by default across category/subcategory navigation, language and grid/list changes; the opt-in switch clears it only on actual different category/subcategory navigation. Official names/IDs remain original; the full individual animation descriptions are stored in both languages and the original English source description is separately expandable. Missing/stale translations are labelled honestly.

Cards and list rows show local-adaptation / idea-only / no-reference status, compact compatibility badges, a copyable stable ID and license. “Live-page adaptation” identifies a native composition needing adaptation, “CSS element” scopes CSS motion to an owned element, and “React port” requires a page-compatible port; these badges do not mark implementation. Grid/list preserves search, category, language and open tree groups. Source/metadata/license links open separate pages; preview buttons open a modal in this page. Only verified matching demos are labelled as animation demos; posters are labelled still images. Animate.css uses its named interactive picker; select the card's official name there. The user can request “use `hyperframes:component:inline-highlight`”. Generation/render/search/navigation performs no fetch or LLM call. Explicit preview clicks can load remote media or sandboxed demos; external source links access their websites. Default output is an owned temporary directory; delete it after use. On Linux, generate without GUI: `node scripts/catalog.mjs html --out /tmp/animation-catalog.html`. The Node.js launcher calls macOS `open`; CI observes argv through a fake executable.

### Repeatable link audit

```sh
node scripts/catalog-links.mjs --out /tmp/catalog-links.json --apply
node scripts/catalog-links-browser.mjs --catalog assets/catalog/catalog.json --audit /tmp/catalog-links.json --endpoint http://127.0.0.1:9222 --out /tmp/catalog-browser-links.json
node scripts/catalog-links.mjs --import-report /tmp/catalog-browser-links.json --out /tmp/catalog-final-links.json --apply
```

Use an **owned disposable Chrome** with remote debugging for the browser command; never connect it to the shared recorder/profile. The HTTP audit uses six workers, 15-second requests and at most 2 MiB per response; it checks actual MIME/container bytes, exact item titles and named interactive preview/picker markup. A homepage, soft404, raw metadata or wrong item is not a demo. Native live demos additionally require browser verification: two owned tabs, bounded polling, exact item/player payload, ready state, positive duration and advancing unpaused time. Tabs are closed even on errors. `--limit 1` permits a focused diagnostic. Audit commands emit bounded JSON summaries and export full details. `--apply` imports only current ID/revision/URL fingerprints and validates the complete report on a copy before publication; malformed imported reports are rejected even without `--apply`, before replacing either file; invalid/restricted/unverified targets are findings, not fake success claims. No audit media is installed or saved. Initial browsing/search/navigation remain offline; CI tests local fixtures rather than contacting hundreds of sites.

### Modal runtime and its limits

Every preview click checks the stable record ID, current source revision, recomputed target fingerprint and exact record target before assigning media. Iframes load the audited `visual.url`; optional `embed.url` may only repeat that exact URL. Nested motion proof must identify the same URL apart from its fragment and the exact named picker/component. Native payloads must identify the exact official `/public/catalog/{kind}s/{name}.json`, with positive finite duration and distinct finite playback times. Missing, malformed or stale evidence yields the existing unavailable state without loading a target.

Verified posters use an image and verified video containers use a video element. Native demos fetch the exact official item JSON and run its `data.html` in an opaque `allow-scripts` sandbox using the external pinned `@hyperframes/player@0.8.114` runtime from jsDelivr. This click-only preview dependency is separate from the dependency-free UI; no effect is installed into the recording skill and no usage is marked. Native readiness requires the current wrapper's positive-duration/advancing-time handshake; media/player errors or bounded timeouts remain unavailable. Closing aborts pending fetches and removes/stops the iframe/video and timers/listeners. The video path becomes ready on `loadeddata`; error/timeout remains unavailable. Close pauses the video, removes its `src`, calls `load()` to reset it and returns focus; disposed or failed callbacks cannot restore readiness.

Related human demos need **nested modal** evidence, not just successful top-level pages. Generate the current HTML, then audit its actual modal/sandbox:

```sh
node scripts/catalog.mjs html --out /tmp/catalog.html
node scripts/catalog-links-browser.mjs --catalog assets/catalog/catalog.json --audit /tmp/catalog-browser-links.json --endpoint http://127.0.0.1:9222 --out /tmp/catalog-embed-links.json --mode embed --html /tmp/catalog.html
node scripts/catalog-links.mjs --import-report /tmp/catalog-embed-links.json --out /tmp/catalog-final-links.json --apply
```

The owned audit uses a disposable copy of that generated HTML, verifies the nested exact component/active example or named CSS picker, and observes animation progression at distinct times. It exports current revision/fingerprint-bound embed proof. Wrong items, soft errors, blocked frames and motionless examples get no verified embed marker. The producer fixes its owned audit viewport at 1440×1100 and uses a separate audit modal in a disposable copy, with a closure restricted to the matching catalog/generated-page ID, source, revision, recomputed fingerprint and canonical URL. This sandboxed measurement path can inspect fresh, already audited or stale records without fabricating verified evidence or granting a production-viewer bypass. Existing saved evidence is left intact until a new observation produces its report; failed remeasurement is honestly unverified. The temporary file/tab are removed.

The live cross-origin iframe cannot reliably expose its DOM/playback/CSP/XFO errors to the parent; its `load` event is **not** proof. Even with saved audit evidence, the modal states that current playback is unconfirmed; it never claims ready from load. Missing embed proof is unavailable here. The dialog has a named close button, initial focus, inert background and focus return. Parent/native preview Escape/Tab are handled, including the native player's inner frame. Foreign page keyboard events can remain inside that page: use **Close preview** to exit; full inner-frame Escape/focus trapping is not promised. No preview automatically opens a new tab.

### Translations and computed color checks

```sh
node scripts/catalog.mjs import-translations --file /tmp/catalog-hu.json
node scripts/catalog-contrast.mjs --endpoint http://127.0.0.1:9222 --url file:///tmp/catalog.html --out /tmp/catalog-colors.json
```

Translation input is `{schema_version:1, translations:[{id,source_hash,description}]}`. Hash is SHA256 of compact UTF-8 JSON `[record.description,record.video_reason]`; copy the current `description_hash` from `show`. Import requires exact current IDs/hashes, unique IDs and nonempty full descriptions, then writes atomically. Changed upstream text invalidates its old translation; the viewer reports missing HU rather than substituting generic role text. The source EN text and its original details remain available.

The owned-Chrome color command reports bounded counts and detailed computed foreground/background/font/threshold evidence for HU/EN grid/list, named observed focus/hover/selected control states, expanded original descriptions, compatibility/integration badges and available image/video/native/foreign modal states. It selects each exact current matching modality link, rather than assuming the first preview has the required kind. It selects records/categories from the generated data and exports honest skipped reasons for source-filtered, empty or preview-free HTML. Project targets are normal text/placeholder minimum 7:1, actual large text 4.5:1 and necessary controls/focus 3:1, using unrounded comparisons and alpha/opacity composition, including each placeholder or checkbox-mark pseudoelement’s own opacity and computed font. Necessary borders are checked against both interior/exterior backgrounds and focus against its exterior. Enhanced text targets do not imply full WCAG AAA conformance. This is a color audit, **not full WCAG certification**; source-owned image/video/iframe content and browser-provided video controls are outside the local UI color check. Search, both languages/views, reset, navigation/tree summaries, original summaries, preview, copy, external links and modal Close are targeted by their actual renderer selectors; missing controls in valid empty/filtered inputs have explicit skips. Focus and hover must be observed before a named sample is recorded. Both endpoint discovery JSON requests have a total 20-second deadline covering headers and body, abort their request on completion/error, and attempt owned target closure and close acquired connections on failed setup (a failed close is reported as an error). Missing/stale/unverified modality targets produce explicit skipped reasons; actual runtime failures remain observed unavailable states.

## Sources and refresh

```sh
node scripts/catalog.mjs refresh
node scripts/catalog.mjs refresh --source hyperframes
node scripts/catalog.mjs refresh --source animate-css --source motion-primitives
```

`--catalog /path/catalog.json` goes **before** the subcommand when working on another snapshot. Refresh obtains the source's current Git SHA, verifies its license marker, fetches only metadata at that revision, validates, then atomically replaces the snapshot. Any failed selected source leaves the whole file unchanged. It preserves authored `usage`/`notes`, keeps current source-hash-bound translations, and invalidates demo claims when targets or revisions change; removed used/annotated records remain `available: false` and are not recommended. Repeating against unchanged revisions produces identical data. No pagination is used: each supported upstream publishes a complete index. Exact duplicates collapse; conflicting identities fail.

| Source                                                                                         | Acquisition and access                                                                                                                                                                                                                                                                                                                                                                                                                                         | License and compatibility                                                                                                                                                                                 |
| ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [HyperFrames](https://hyperframes.heygen.com) / [hyperframes.dev](https://www.hyperframes.dev) | [Official registry index](https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry/registry.json), per-item `registry-item.json`, and [preview index](https://raw.githubusercontent.com/heygen-com/hyperframes/main/docs/public/catalog-index.json). hyperframes.dev's public JS fetches these same official files: these are two surfaces for one source. Public GitHub endpoints need no login; rate limits/network failure can block refresh. | [Apache-2.0](https://github.com/heygen-com/hyperframes/blob/main/LICENSE). Native HyperFrames compositions/snippets require live-page adaptation; inspect runtime/font/media licenses separately.         |
| [Animate.css](https://animate.style)                                                           | [CSS import index](https://raw.githubusercontent.com/animate-css/animate.css/main/source/animate.css); utility imports skipped. Descriptions are derived from animation/category names, explicitly labelled. Individual CSS paths are saved, never downloaded by refresh; its human demo is the interactive animate.style picker. Related CSS motions, not a native registry.                                                                                  | [Hippocratic-2.1](https://github.com/animate-css/animate.css/blob/main/LICENSE), conditional use; read the full terms before copying. CSS can animate owned page elements after naming/timing adaptation. |
| [Motion Primitives](https://github.com/ibelick/motion-primitives)                              | [Public metadata registry](https://raw.githubusercontent.com/ibelick/motion-primitives/main/public/c/registry.json). Curated animation names cover text, statistics, emphasis and scene transitions; a pinned complete Git tree verifies item documentation routes as candidate documentation links; actual demo status still needs content audit. Other interactive UI/static utilities are excluded. Related React inspiration, not a native registry.       | [MIT](https://github.com/ibelick/motion-primitives/blob/main/LICENCE.md). React/Motion/Tailwind components require a DOM/CSS/WAAPI port; inspect dependency licenses.                                     |

Searches also found hyperframes.app, skillsdocs.com and index.chele.bi as documentation/discovery surfaces, plus repository forks. No independently maintained native registry was verified there; they are not counted twice or scraped into invented APIs. Source homepages can reject automated access while public raw metadata remains available. Availability and licenses are evidence for discovery, not a compatibility guarantee. `assets/catalog/THIRD-PARTY-NOTICES.txt` carries the notices for included metadata.

## Shared schema and usage

`catalog.mjs validate` owns the version-1 schema shared by every adapter/read/write. Snapshot keys: `schema_version`, `sources`, source `revisions` (40-character Git SHAs), `records`. Source configuration is mirrored in `assets/catalog/sources.json`; update both definitions when adding a source and validate their agreement in tests. Record identity is `source:kind:name`; URLs are HTTPS. Every record has title/description/origin, tags, download/source/metadata links, previews, dependencies, optional duration/dimensions/variables, availability, compatibility, `video_roles`, `video_reason`, local notes and usage. `localization` stores full HU/EN animation descriptions bound to a content hash; `visual_links` stores target/revision-bound audit status and evidence. Stale claims are suppressed from search/show/HTML. Roles are caption/title/opening/background/transition/highlight/callout/data/overlay/cursor/scene. Qualification is deterministic: motion described by native metadata or specifically inspected caption styles; CSS animation imports; a curated React video-motion map. Unknown/nonanimated utilities are excluded rather than assigned a generic video label.

Existing usage is stored by file/function, never line number: `overlay.js` / `caption`, `showKey`, `highlight`, `circle`, `hash`, `wobbleEllipse`; `panels.js` / `netPaint`, `logPaint`, `badgePop`, `badgeBump`, `footer`; `intro.js` / `play`. The intro's `code-diff` and `strikethrough-replace` entries are **inspiration**, with no copied code. Other marked entries record local adaptations. The exact upstream demo is not implied to be implemented; ordinary recording uses only the existing file/function APIs. Inspired entries are labelled as ideas, and a new upstream look still needs a user request/permission and visual approval. `check-usage` confirms each named function still exists; it cannot prove visual equivalence.

After implementing a selected effect and checking its real page output:

```sh
node scripts/catalog.mjs mark-used hyperframes:component:inline-highlight --file skills/chrome-devtools-screencast/scripts/overlay.js --function highlight --relationship adapted --detail 'Wrapping live-page marker bands' --root /absolute/repository
```

This upserts a file/function reference, verifies the function exists, validates and writes atomically. Use `inspired` when only an idea is reused. Refresh keeps these authored references. Tests cover adapters, eligibility, errors, retention, ranking, CLI, usage, launcher/HTML, semantic links and state/render behavior: `bun run verify:catalog` from the repository root. The workspace uses Bun 1.4.2 and strict TypeScript 6; installed commands use Node.js 26.10.0 or newer.

## Integrate and extend

Fetch only the user-selected source files into an owned scratch directory. Inspect their license/notices, runtime dependencies and media; retain required notices and mark adaptations. A HyperFrames `data-composition-src` or paused GSAP timeline is not a plugin installation contract. Build a minimal owned HTML fixture, render actual images/video and obtain the user's graphical decision before integrating. Port the chosen motion into live page DOM/CSS/WAAPI with a scoped name, deterministic timing, a resolving/cancellable Promise, tracked timers/animations, idempotent install and complete uninstall. Preserve event-log paint timestamps and navigation reinstall behavior. Add storyboard validation/dispatch only if it introduces a new action; prefer an existing action for an alternate look. Run fixture/error/cancellation tests and required new 4K/60 measurement for affected recording behavior. Finally run `mark-used`, `validate`, `check-usage` and the full repository checks.

The current scripts can accept focused internal additions: `overlay.js` already has owned item lifecycle/update/stop hooks; `intro.js` owns one cancellable card; `panels.js` owns one panel set; `storyboard.js` centrally validates and dispatches actions. They do not expose a third-party extension ABI, and directly pasting timelines can leak timers, replace transforms or bypass the sync log. Keep small requested effects in those owners. A future creative extension system needs an explicit install/play/cancel/dispose contract and validated import/export format before dynamic loading. This catalog establishes metadata/selection/usage only; it creates no global plugin store, ZIP importer or extension runtime.
