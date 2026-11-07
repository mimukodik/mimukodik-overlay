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
  and state the limitation. For a mimukodik UI PR, stop and ask if neither
  a GitHub attachment nor an authorized preview copy works for PR readers.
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

## Bind each capture to its source

Keep Before and After captures in separate done-when evidence entries. For
each entry that links a capture, add these fields. Keep the six standard
evidence fields too. The source id names the original, not the PR copy.

```text
Commit: 0123456789abcdef0123456789abcdef01234567
Scenario: open settings, change the name, and save it.
Source asset: Linear upload id, or the original preview asset path.
```

Use the full SHA on which you made the capture. An After capture must use
the PR head. There is no prose waiver. Make a new capture after a change.
A Before capture can name its baseline SHA. Label it `Before`, or put it
under a `Before` heading. Do not mix it with After proof in the same entry.

The check reads Markdown images, including relative paths, extensionless
paths and reference images. It also reads image and video file links and
known media hosts. A normal raw GitHub source or log link is not a capture.
The check cannot prove what a capture shows. The reviewer checks the
scenario, source and capture against the stated commit.

## Keep a copy that PR readers can open

For a submission with captures, show at least one identified After capture
in the PR recap. Use an `After` link label or heading. Keep the original
where it is. Put the readable copy in a GitHub-managed attachment at
`https://github.com/user-attachments/...`. Or use the authorized preview's
static assets at a stable version URL. Use the same copy in the recap
comment. Link that exact copy URL from its evidence entry too.

A preview copy needs a receipt in its evidence entry. Use one line with
these four parts, separated by ` | `:

```text
Preview receipt: <exact copy URL> | authorization: <approval source> | version: <full PR head SHA> | readability: <check command and successful result>
```

The stable copy URL must contain the full head SHA in its path. Do not use
query tokens. Name the source that authorizes this preview and its
visibility. Record how a PR reader can fetch and decode the copy. A receipt
is a claim with a source, not an automatic network check. Verify the
published copy as described above.

A Linear upload, a raw GitHub URL or a signed private image URL is not the
readable copy. An unknown host without the preview receipt stays unresolved.
Adding another unknown URL does not resolve access. A missing After capture
also stays unresolved. Before and Source links do not count as After proof.
A backend-only submission with no captures needs none of these fields.

`pr-open` lists missing capture fields, a wrong commit and unresolved access
in English, Hungarian and the machine block for drafts. A draft can open
while its preview is prepared. Ready creation and ready updates refuse
before push when any required media proof is unresolved. Other formal
body gaps keep their existing warning behavior. Dry-run uses the same rule.

Do not create a new public host to fix access. If neither allowed route
works for a mimukodik UI PR, stop and ask the delegator. Name the access
limit in the handoff. Keep published rendering and access checks separate
from the structural checks in `pr-open`.
