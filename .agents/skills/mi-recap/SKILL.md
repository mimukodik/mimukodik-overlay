---
name: mi-recap
description: Turn a PR, branch, commit, or diff into a standalone visual HTML recap and publish it on the MÍ artifact host.
---

# MÍ Recap

This is the MÍ standalone fork of `visual-recap`. It preserves the source
skill's diff-grounding and review shape, but publishes one self-contained HTML
artifact instead of writing to the Plan database.

## Scope and evidence

1. Resolve the base and head refs, then read the complete diff once. Separate
   work owned by this issue from unrelated dirty files.
2. Build a surface inventory: changed routes, contracts, data, components,
   access states, failure states, and deployment wiring.
3. Derive paths, names, schemas, endpoints, and code excerpts mechanically from
   the diff. Mark any interpretation as an inference. Never copy credentials,
   private tokens, webhook secrets, or sensitive personal data into the recap.

## HTML deliverable

Write one responsive, self-contained `index.html`; do not depend on remote
scripts, fonts, images, or stylesheets. Use semantic HTML and accessible colors.
The page should contain:

1. A title of at most 70 characters and a 1–3 sentence outcome summary.
2. A compact architecture or before/after diagram when structure changed.
3. Wireframes first when rendered UI or interaction changed. Cover the entry
   point, opened interaction, and resulting state; label inferred visuals.
4. Contract or data-model cards when APIs or schemas changed.
5. A changed-file tree with added, modified, removed, and renamed states.
6. Three to eight key-change sections, each with a short intent note and a
   focused real excerpt or before/after diff. Prefer fewer than 150 lines each.
7. Verification, rollout, and material review risks. State `not run` with the
   exact reason for checks that could not run; never call them skipped.

Keep the page reviewable rather than decorative. Use a restrained neutral
palette, clear hierarchy, readable code, and print-friendly styling. A small
single-file diff may use a compact page, but every PR still receives a recap.

## Validate and publish

1. Open or render the HTML when browser tooling exists and inspect it visually.
   Otherwise verify the document structure and state that visual inspection was
   not available.
2. Run:

   ```bash
   <skill-dir>/scripts/publish-artifact <path-to-index.html> <stable-slug>
   ```

   Use a stable slug such as `px-653-porta-pr-58`. The command prints the
   absolute public URL returned by the artifact service.
3. Open the returned URL or fetch it without authorization and verify the
   rendered artifact surface before claiming success.
4. Add that absolute URL to the PR comment/body. Artifacts are public to anyone
   with the URL, so never publish a recap whose source material is unsuitable
   for that visibility.

`ARTIFACTS_BASE_URL` selects the service. `ARTIFACTS_TOKEN` must be a literal
placeholder in the sandbox and is replaced only on the outbound Authorization
header by iron-proxy. If either variable is unavailable or publishing returns
401, stop and report the missing grant; never retrieve or materialize the real
worker credential in the sandbox.
