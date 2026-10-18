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
