# Animation catalog

Read this to search the upstream animation catalog, to show one record, when the user chooses a catalog ID or link, or when the user asks for a new animation. Opening or browsing it visually is in [catalog-browser.md](catalog-browser.md).

## Contents

- [Choose only when requested](#choose-only-when-requested)
- [Search and show](#search-and-show)
- [Filters and ranking](#filters-and-ranking)
- [Usage records](#usage-records)
- [Snapshot schema](#snapshot-schema)

## Choose only when requested

- Ordinary demos use the existing recording-script APIs. Use the catalog only when the user asks to open, browse or search it, requests a new animation, or chooses a catalog ID or link.
- A standalone catalog request goes directly to the commands below and needs no recorder, recording setup or video finishing.
- An unimplemented result is a candidate, never permission to select or install it. Browsing or searching grants no permission to install a candidate. An agent-proposed new animation needs the user's permission before selection or integration; show actual page-rendered images or video for their graphical decision.
- Usage distinguishes a local adaptation from inspiration; it never promises the entire upstream look. No effect is drawn in post-production.
- After an actual integration, its usage is recorded by file and function, never by line number, with the repository's catalog maintenance tooling.

## Search and show

Run from the skill folder with Node.js 26.10.0 or newer. Search and show are offline, metadata-only and never install anything. Use these bounded JSON commands rather than reading the full snapshot (`assets/catalog/catalog.json`). English and Hungarian queries use the same `search --query ...` command, without a language switch:

```sh
node scripts/catalog.mjs search --query 'marker highlight text' --source hyperframes --used yes --limit 3
node scripts/catalog.mjs search --query 'highlight' --limit 3
node scripts/catalog.mjs search --query 'kiemelés' --limit 3
node scripts/catalog.mjs search --role caption --license-access permissive --limit 5
node scripts/catalog.mjs show hyperframes:component:inline-highlight
node scripts/catalog.mjs sources
node scripts/catalog.mjs validate
```

- Search emits one JSON object: `schema_version`, `command`, `ranking`, `query`, `filters`, `total`, `limit`, `truncated`, `results`. Default limit is 5; maximum is 50.
- Results contain stable `id`, `source`, `license`, descriptions, video roles and reason, compatibility, download/preview/catalog links, dependency and options metadata and `usage`. `integration_state` is `adapted`, `inspired` or `none`; `usage: []` means no local reference. `--used yes` finds any usage reference, including inspiration.
- `show` resolves one exact ID, including retired annotations. `sources` lists the configured sources; `validate` checks the snapshot against the schema.
- Exit 0 means success (an empty search is success); 2 means invalid arguments or data. Errors are JSON on stdout (`schema_version`, `error`, `error_type`), capped at 1000 characters, with no traceback, including for malformed nested objects, scalars and invalid URL syntax. `--help` is human-readable.
- `--catalog PATH`, before the subcommand, reads another snapshot.

Reproducible recommendation: the first command returns locally adapted `inline-highlight` with `overlay.js` / `highlight`, its Apache-2.0 source and wrapping marker description. Recommend the existing `highlight` storyboard step for this request; do not copy the upstream snippet again.

## Filters and ranking

- Filters are ANDed: `--source`, `--kind` (`block`, `component`, `example`, `css`, `react`), exact `--tag`, `--role`, `--used any|yes|no`, `--license-access permissive|conditional`, `--compatibility adapt-live|css-live|port-react`.
- Query terms are Latin words or numbers, accent-insensitive and ORed; a query is at most 500 characters.
- The score counts distinct matches with name/title/tags weights 8/5/3, and source description, notes, video reason and current localized descriptions weight 1; the stable ID breaks ties. Repeated words do not inflate scores.
- This lexical search does not translate queries or promise equal Hungarian and English results, and may miss synonyms: rephrase a no-result query rather than assuming semantic search. Query and notes never leave the machine.

## Usage records

Existing usage is stored by file and function, never line number: `overlay.js` / `caption`, `showKey`, `highlight`, `circle`, `hash`, `wobbleEllipse`; `panels.js` / `netPaint`, `logPaint`, `badgePop`, `badgeBump`, `footer`; `intro.js` / `play`.

- The intro's `code-diff` and `strikethrough-replace` entries are **inspiration**, with no copied code. Other marked entries record local adaptations.
- The exact upstream demo is not implied to be implemented; ordinary recording uses only the existing file and function APIs.
- Inspired entries are labelled as ideas, and a new upstream look still needs a user request, permission and visual approval.

## Snapshot schema

`catalog.mjs validate` owns the version-1 schema. Snapshot keys: `schema_version`, `sources`, source `revisions` (40-character Git SHAs), `records`. Source configuration is mirrored in `assets/catalog/sources.json`. Record identity is `source:kind:name`; URLs are HTTPS.

- Every record has title, description and origin, tags, download/source/metadata links, previews, dependencies, optional duration/dimensions/variables, availability, compatibility, `video_roles`, `video_reason`, local notes and usage.
- `localization` stores full Hungarian and English animation descriptions bound to a content hash; `visual_links` stores target- and revision-bound audit status and evidence. Stale claims are suppressed from search, show and HTML.
- Roles are caption, title, opening, background, transition, highlight, callout, data, overlay, cursor and scene. Qualification is deterministic: motion described by native metadata or specifically inspected caption styles; CSS animation imports; a curated React video-motion map. Unknown or non-animated utilities are excluded rather than assigned a generic video label.

Changing the snapshot (refresh, link and color audits, translations, usage records) and adding an effect are repository maintenance in the skill's source repository (`docs/catalog-maintenance.md`, `docs/adding-an-effect.md`), not part of this skill.
