---
name: recap
description: Build, publish, and attach a visual HTML recap for a GitHub pull request. Use after opening or updating any PR, including small and non-UI changes, and whenever a reviewer asks for a visual recap.
---

# PR Visual Recap

Publish a self-contained HTML review surface to the configured artifacts host. Do not substitute an inline Markdown recap.

## Build

1. Read the complete PR diff once and inventory the changed behavior, architecture, files, checks, and open risks. Exclude unrelated working-tree changes.
2. Create one responsive HTML file in a temporary directory. Use semantic HTML and embedded CSS only; do not load third-party scripts, fonts, analytics, or remote assets.
3. Make the first screen useful: title, `PX-NNN`, PR link, outcome, and verification state. Follow it with the smallest visuals that explain the change—flow, before/after, dependency map, file map, or state sequence—then key changes, checks, and review notes.
4. Ground every claim in the diff or completed checks. Mark inferred UI or runtime behavior as inferred. Do not include credentials, private message content, hidden prompts, or sensitive source excerpts; this host is public to anyone with the URL.
5. Keep the page reviewable on desktop and mobile. Use accessible contrast, visible focus states, descriptive headings, and reduced-motion support.

## Publish and attach

1. Confirm `ARTIFACTS_BASE_URL` is set.
2. Run `artifacts health`. The CLI sends no credential; iron-proxy injects the worker bearer token for the configured host. Never read, print, request, persist, or pass an artifacts token yourself.
3. Publish with `artifacts publish <recap.html> <repo>-pr-<number>-recap`. Reuse the stable slug when updating the same PR.
4. Open or fetch the returned absolute URL and verify the title and main visual render. Fix once if the published surface is broken.
5. Add exactly one current PR comment with the URL and a one-line review focus. Update the existing recap comment on later revisions rather than creating comment noise.

Use `gh pr comment` only after the PR exists. A suitable comment is:

```text
Visual recap: <absolute URL>

Review focus: <one concrete sentence>.
```

If publishing or rendered verification fails, leave the PR open, report the exact blocker, and do not claim the recap requirement passed.
