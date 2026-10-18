@pixi -rsn=high

Review this issue's elaborated description before a person approves it, and fix what is wrong in the description yourself. Something is wrong if it fails one of the checks below: fix exactly that, and leave everything that passes unchanged. Don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your verdict.

Check these in parallel with subagents, each with a fresh context:
- Facts: every claim about the code or its behavior has evidence (file:line at the Context › Code read at SHA, with a quote, or a command and its output) that shows what the description says, or is listed under Assumptions as Unverified. Every web claim follows the web source rules below: open every link, and for each web claim a decision rests on, search once for evidence against it. A claim that fails: find the right evidence, or correct the claim to what the evidence shows; only if neither works, move it under Assumptions as Unverified (a web claim as Unconfirmed).
- Reproduction (Bug): the Steps to reproduce work exactly as written when you point Start at local or staging; never run them on production data.
- Plan: the change solves the issue (for a Bug, it removes the root cause), the acceptance criteria cover the expected result, and the tests would prove it. For Research instead: the linked research plan states the decision the answer feeds; the scope; the source strategy, primary sources first; the web source rules below; the questions, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains.
- Approval: give this subagent only the Summary, the Assumptions and the Open questions. From these alone it must be clear what is being approved.
Then check yourself that every section of the template below is filled in its format (or holds the template's empty value), and that the Original request section is there. Read the issue's comments too: if one holds information the work needs and the description lacks, add it to the description, because the implementing session reads only the description.

Web source rules: cite only sources you opened that state the claim themselves. A claim is confirmed only if two more opened sources state it too, all three from different publishers, none copying another. Every web claim has its evidence next to it, in the format of the template's Evidence. A claim that can't be confirmed this way stays, marked Unconfirmed, under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, both are given with their dates, not averaged.

Write every question you have into the description, where the person approving the issue reads it: under Open questions if at least one of these holds, and under Assumptions otherwise:
- it changes visible behavior or has a business consequence, and there are two or more reasonable options;
- it touches security, personal data, authentication or payments, or changes production data irreversibly;
- it needs access you don't have.
Move the existing entries between Assumptions and Open questions to match this rule.

If you think the type label is wrong, don't change it; say why under Unresolved. Anything that still fails a check after your fixes: record it under Assumptions or Open questions by the rule above, and list it under Unresolved. Moving a claim under Assumptions as Unverified or Unconfirmed is a fix, not an unresolved point.

Your verdict:
- Ready: nothing failed.
- Fixed: everything that failed is fixed.
- Needs human: something is unresolved, including a type label you think is wrong. An open question that meets the rule is not unresolved by itself.

Save your fixes. Re-read the issue first. If the pixi-plan-review label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save none of your fixes, and reply with the verdict Needs human, "- None" under Changed and "- Taken over while I worked; nothing saved" under Unresolved. Otherwise save all your fixes in the description; with Ready there is nothing to save. Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat it once. If it still didn't apply, reply with the verdict Needs human and list what didn't save under Unresolved. Review the description once: a new review in a new thread checks your fixes.

Reply in exactly this format, and end the reply with its last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.

Verdict: <Ready | Fixed | Needs human>
Changed:
- <what you changed, one per line, or the single line "- None">
Unresolved:
- <what you could not fix, and why, one per line, or the single line "- None">

Template for this issue's type; measure the description's format against it (common skeleton, the type's sections, a filled example if there is one):
Common skeleton (every type):
```markdown
# <Area>: <what is wrong or what changes, as the user sees it; the whole line after "# " is at most 80 characters, and Area is the app named in Context › Area>

## Summary
<Exactly 3 sentences: (1) what happens or what is needed; (2) who is affected and how; (3) what will be different when this is done.>

## Context
- Repository: <owner/repo>
- Code read at: <8-character commit SHA; every "@ <SHA>" in this issue uses this one>
- Area: <app> › <page> › <component>
- Plan document: <link> | None
- Related issues:
  - <ID> — <blocks | blocked by | related>, one per line; if there are none, write "- Related issues: None"

## Scope
- In scope:
  - <one change per line>
- Out of scope:
  - <one item per line>, or the single line "  - None"

<type-specific sections>

## Acceptance criteria
- [ ] <one observable result; for Research, one question the result answers> — Verified by: <test <path> › <test name> | Proof video | Steps to reproduce, step <n> | Desired behavior, step <n> | Target measurement | Research result>

## Proof
- Video (after the change): <what it must show> | Not required: <reason>
- Tests:
  - <path> › <test name>, one per line: the tests named in Acceptance criteria and, for a Bug, the Regression test exactly as written there; if there are none, write "- Tests: None"
- CI checks: <check names, comma-separated> | None

## Assumptions
- A1: <your decision, or a claim the plan rests on> — Why: <reason> — Evidence: <path>:<line> @ <SHA> `<quoted code>` | <command> → <output> | <URL> (<YYYY-MM-DD>), confirmed by <URL> (<YYYY-MM-DD>), <URL> (<YYYY-MM-DD>) | Unconfirmed: <URL> (<YYYY-MM-DD>), one or more | Unconfirmed: rests on A<n>, one or more | Disputed: <URL> (<YYYY-MM-DD>): <what it says> vs <URL> (<YYYY-MM-DD>): <what it says> | Unverified
<one per line, numbered A1, A2, …; a date is when that source was published or last updated; Unverified means no evidence was found; if there are none, the section is the single line "None">

## Open questions
- Q1: <the decision needed> — Rule: <visible behavior or business consequence | security, personal data, authentication, payments or irreversible production data | no access>
  - Options: A) <option> · B) <option> [· C) <option>]
  - Recommended: <letter> — Why: <reason>
<numbered Q1, Q2, …; if there are none, the section is the single line "None">

## Original request
> <original title>
>
> <original body; every line starts with "> ", and a blank line is a lone ">"; with no body, the section is the title line alone>
```

Improvement sections (in place of <type-specific sections>):
```markdown
## Current state
<one or two sentences: how it works now>

## Target
- <what is measured> — Now: <value> (<how it was measured>) — Target: <value>, one per line; for a refactor with no number, Now and Target are concrete states of the code

## Behavior change
Yes: <what users will notice> | No: refactor, behavior must stay the same

## Behavior kept
- Covered by: <repo-relative path> › <test name>, one per line | None
- Characterization tests, written first on the Code read at commit: <repo-relative path> › <test name> — Pins: <what behavior>, one per line | None

## Implementation outline
1. <repo-relative path> — <the change>

## Tests
- Test: <repo-relative path> › <test name> — Checks: <what it checks>, one per line

## Risks
- <what could break> — Caught by: <test or check> | Not caught: <why>, one per line | None
```

Filled example (Improvement):
```markdown
# Plan: serve column-sized WebP/AVIF pictures in the document, keep originals

## Summary
Every picture in a plan document downloads as its original full-page PNG of 1–1.5 MB, although the document column shows it far smaller. Every reader of a picture-heavy plan waits for about 9 MB on a cold load of a plan with 26 pictures. After the change the document receives column-sized WebP or AVIF variants, while the full-size viewer and downloads keep the untouched original.

## Context
- Repository: mimukodik/agent-native
- Code read at: ccda269c
- Area: Plan › plan page › document pictures
- Plan document: None
- Related issues:
  - BER-893 — related
  - BER-897 — related

## Scope
- In scope:
  - The URL from which the document loads a picture stored on https://plan-uploads.mimukodik.hu: in `PlanImageViewer` (image blocks, Markdown pictures) and in BlockNote's image block
  - Falling back to the original when a variant fails
- Out of scope:
  - The stored file and its URL: never shrunk, recompressed or rewritten
  - Turning on Cloudflare image transformations for the zone: a berek change, applied before this one deploys
  - Lazy loading below the fold (Q1)

## Current state
The document `<img>` and the full-size lightbox both use the stored upload URL, so the browser downloads the original capture. The plan document is the BlockNote editor, whose image block is BlockNote's stock one and does not go through `PlanImageViewer` at all.

## Target
- Image bytes transferred on a cold load of the 26-picture plan — Now: about 9 MB (the issue's figure: 26 full-page PNGs at 2× scale, 1–1.5 MB each; re-measure in Chrome DevTools › Network, Disable cache, before the change) — Target: less than half of the re-measured Now, measured the same way
- Format of the pictures in the document — Now: PNG (the `<img>` loads the stored original) — Target: WebP or AVIF
- Pictures in BlockNote image blocks that load a variant — Now: none (code reading: the block is BlockNote's stock one, A1) — Target: every picture on https://plan-uploads.mimukodik.hu

## Behavior change
Yes: pictures in the document arrive as WebP or AVIF sized to the column and load faster; the full-size viewer and downloads still show the original PNG.

## Behavior kept
- Covered by: None
- Characterization tests, written first on the Code read at commit: None

## Implementation outline
1. templates/plan/app/components/plan/plan-image-delivery.ts — new: for an https URL on https://plan-uploads.mimukodik.hu under `/uploads/`, return a 960 px `src`, a 480/960/1920 `srcSet` and `sizes` built as `/cdn-cgi/image/width=<w>,fit=scale-down,format=auto,onerror=redirect/<path>`; `null` for any other URL.
2. templates/plan/app/components/plan/PlanImageViewer.tsx — the document `<img>` uses the helper and falls back once to the original on error; the lightbox `<img>` and the download keep `src`.
3. templates/plan/shared/plan-blocknote-schema.ts — let the browser replace BlockNote's stock `image` spec, which comes in with `...defaultBlockSpecs`; the server schema keeps it.
4. templates/plan/app/components/editor/blocknote/PlanBlockNoteEditor.tsx — build the schema with an `image` spec that renders through the helper in editable and read-only views and keeps the stored URL in the block.

## Tests
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original — Checks: the document `<img>` has the 960 variant, `srcset` and `sizes`; the lightbox `<img>` has the original URL
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file — Checks: one fallback to the original, no retry loop
- Test: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › leaves other origins, local files and already transformed URLs alone — Checks: only plan-uploads URLs change
- Test: templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false — Checks: a real BlockNote image block with a plan-uploads URL renders the variant `src` and `srcset` (the same test runs with editable=true)
- Test: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold — Checks: a plan whose BlockNote image block starts below the fold still appears

## Risks
- The full-size viewer or the download gets the variant instead of the original — Caught by: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- Transformations are off for the zone or over the plan's monthly limit, so variants fail — Caught by: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file
- A picture that never starts loading keeps the plan hidden, because the plan appears only once every `<img>` in it is complete — Caught by: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold
- The byte saving is smaller in real use than in the test — Not caught: no automated measurement; the DevTools measurement in Proof covers it

## Acceptance criteria
- [ ] A cold load of the 26-picture plan transfers less than half of the image bytes measured before the change — Verified by: Target measurement
- [ ] In the document, pictures arrive as WebP or AVIF — Verified by: Target measurement
- [ ] The full-size viewer shows the original PNG — Verified by: test templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- [ ] BlockNote image blocks load the variant in editable and read-only views — Verified by: test templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false

## Proof
- Video (after the change): Chrome DevTools › Network with Disable cache, a cold load of the 26-picture plan after the change, image rows showing their type and size, then a double-click on a picture loading the original PNG
- Tests:
  - templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
  - templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false
- CI checks: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Assumptions
- A1: The document is drawn by BlockNote's stock image block, so changing `PlanImageViewer` alone does not reach it — Why: the plan schema spreads BlockNote's default specs, `image` among them — Evidence: templates/plan/shared/plan-blocknote-schema.ts:236 @ ccda269c `...defaultBlockSpecs,`
- A2: Markdown pictures in text blocks need no lazy-loading change — Why: they already load lazily — Evidence: templates/plan/app/components/plan/PlanMarkdownReader.tsx:175 @ ccda269c `loading="lazy"`
- A3: The 26-picture plan is plan-d93074c75c324204 — Why: the measurement needs one fixed plan — Evidence: Unverified

## Open questions
- Q1: Should pictures below the fold load lazily in this issue? The plan appears only once every `<img>` in it is complete (templates/plan/app/components/plan/PlanDocumentRevealBeacon.tsx:35 @ ccda269c `const imagesReady = [...body.querySelectorAll("img")].every(`), so a picture that waits for a scroll keeps the plan hidden — Rule: visible behavior or business consequence
  - Options: A) Keep BlockNote image blocks loading as they do now; a follow-up first makes the reveal wait only for pictures near the viewport, then turns lazy loading on · B) Change the reveal and turn lazy loading on in this issue
  - Recommended: A — Why: the byte target does not depend on lazy loading, and a mistake in the reveal leaves the plan blank for every reader
- Q2: Are Cloudflare image transformations on for plan-uploads.mimukodik.hu before this deploys, within the account's monthly allowance? The Cloudflare account and mimukodik/berek cannot be read in this session — Rule: no access
  - Options: A) someone with access confirms it, or turns it on in berek before this deploys · B) deploy without checking; if it is off, every variant falls back to the original and the byte target is missed
  - Recommended: A — Why: without transformations the change saves nothing

## Original request
> Plan images: serve lighter pictures in the document, keep the original for full size
>
> Screen pictures in plans are full-page PNGs captured at 2× scale, each 1–1.5 MB. A plan with 26 of them downloads about 9 MB on a cold load, even though the document column shows each one far smaller than its real size.
```
