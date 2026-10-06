# Visual PRs and review artifacts

Use for UI changes or when the user requests a visual recap. Preserve the
format Greg approved in sites PR #4: previews first, the concrete reason
for the change, a useful visual, compact verification. Do not add visual
sections to backend-only or instructions-only changes without a reason.

## Format

`pr-open` accepts optional `--preview-file` and `--visual-recap-file` inputs.
Write plain Markdown with actual newlines to files outside the repository;
the script supplies the headings. Keep the issue line first and the
requester last:

```markdown
Part of PX-NNN

[Primary preview](https://preview.example/) · [Second locale](https://preview.example/en/)

## Why
The concrete problem and resulting behavior, in one or two paragraphs.
Include a source or scope boundary when it helps assess a product claim.

### Visual recap

![Changed workflow, desktop](https://preview.example/review-assets/workflow.png)

[Mobile capture](https://preview.example/review-assets/mobile.png) · [Detail](https://preview.example/review-assets/detail.png)

## Verification
- Relevant checks and results, with material limitations.
- Keep local checks, CI, preview checks, and production status distinct.

Prompted by: requester
```

Use the locales and extra captures that exist; do not invent links or fill
unused slots. Prefer one representative inline image with descriptive alt
text and links to mobile or additional views. A second inline image is
useful when it explains another material change. Keep technical proof out
of product copy unless it helps that product's visitors.

Add a top-level recap comment with the same previews and verified images,
a short interaction to try, and verification status. On revision, update
both the description and the existing recap comment. Regenerate captures
whose content changed; remove stale claims and links. Avoid duplicate recap
comments for each iteration.

## Captures

- Capture at device scale factor 2 and keep the PNG the browser wrote. A
  1× capture is soft on current laptop and phone screens, and small text
  is the first thing lost.
- Never shrink, convert or recompress a capture so that it fits somewhere
  it was not meant to go (BER-745: full-page captures were squeezed to
  about 23 KB of lossy WebP to fit inside a Plan wireframe's HTML, and the
  text in them broke up). When a destination's file limit is the problem,
  capture less, not worse: the viewport or the region that changed instead
  of the whole page.
- Check each capture on the file itself before it is attached, each one.
  Open the final image and look at it at full size, never as a thumbnail or
  a byte size, a tall one in sections and every one at its right and bottom
  edges: nothing is cut off, nothing overflows or overlaps, the copy is the
  current copy, prices and figures are legible, and no data that must not be
  published is in the frame. Where the capture is of a rendered page, its
  pixel size equals what was requested, times the scale factor it was
  requested at: a viewport capture the viewport's width and height, a
  full-page capture the viewport's width and at least the viewport's height,
  as tall as the page, a region capture the region's width and height; where
  the environment reports the page's layout width, it equals the viewport
  width just before and just after the capture. A right size
  does not show that the page fitted it: a layout that widens while the
  capture runs cuts content off at the edge, which only the look shows. A
  capture that fails is taken again once its cause is fixed, never shrunk
  or recompressed, and every capture the fix changes, a smaller new capture
  included, is checked again. Where the environment offers no
  way to look at an image or to read its size, the recap says which captures
  were not looked at and never calls them checked.
- Give each destination the original file. Upload the PNG itself to GitHub
  and to Linear; do not download an image back out of Plan, a PR or a
  preview and reuse those bytes.
- In the Plan app an image is a file sent with the write and referenced by
  name, never a `data:` URL. `create-visual-recap` takes files under
  `mdx["assets/"]`, 2 MB each, and shows one through an `Image` block whose
  `url` is `assets/<file>`. Where `get-plan-blocks` says more about images,
  follow it. A capture's base64 is far too long to write into a tool call
  by hand: build the request from the file with a script.

## Attachments that render for reviewers

- Prefer a GitHub-managed attachment when an upload capability is available.
  Otherwise, screenshots of an already-public site can be served as static
  assets by its authorized preview. Use a stable version URL, not a local
  file path or a developer-only server. Exclude review assets from search
  indexing when the hosting setup supports it.
- A private repository's `raw.githubusercontent.com` URL is not a reliable
  Markdown embed, even for a reviewer signed into GitHub. A git blob page
  is a file-view link, not an image attachment. Do not put expiring private
  download tokens or credentials into PR Markdown.
- Preserve the captured surface's visibility. Do not publish internal UI,
  customer data, or secrets on a public preview to fix an embed. Use an
  appropriate attachment or authenticated artifact link instead. If inline
  delivery is unavailable, provide a working access-controlled view link
  and state the limitation rather than leaving a broken image.
- Inspect captures for correct content, readable layout, current copy, and
  accidental data exposure. Stop animations or wait for transitions before
  capturing a specific state. Do not mistake a local image for proof that
  the uploaded image can be fetched.

## Verify the published recap

After writing the PR body and comment, inspect GitHub's rendered HTML or
open the rendered PR in a browser. Confirm every intended image decodes
with nonzero dimensions in both places. If using the rendered HTML/API,
fetch the actual `img src` URL, including GitHub's image proxy when present:
expect a successful image response and decodable image bytes, not just a
200 HTML/login page. Check that the image is the intended capture.

Also open the preview, mobile, and detail links for the current revision.
For public preview assets, verify without authentication; an authenticated
API fetch of a private blob proves only that the author can read it.

A preview may become available only after PR creation triggers CI. Prepare
the copy and captures first, create the PR with the available information,
then add the resolved URLs to both description and comment and verify them.
Do not invent a preview address or claim the recap is checked before this
step. If a link fails, repair its delivery and repeat the rendered check.
