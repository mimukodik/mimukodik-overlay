# The requested story report

Read this only when the user asks for the used story's name, file or steps, during the work or later. Without a request there is no extra story report, file, offer or question, and no ZIP is generated.

Only a user request sets independent `request:{name,file,steps}` booleans. All
false is the default: no extra final story report/file/offer/question. After work,
or for a later request while the retained source exists, run:

```sh
node scripts/story-build.mjs report --input <report-input.json>
```

Input is `{schema_version:1,snapshot:"<used.json>",evidence:["<returned evidence paths in order>"],request:{name:true,file:true,steps:true},video:{finishing:"passed",qa:"passed"}}`.
Each of name, file and steps is an independent request; a later request uses the retained original source and actual evidence. Give only requested fields and only an available actual file; partial or unknown execution is never reported as full success. The normal-route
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
