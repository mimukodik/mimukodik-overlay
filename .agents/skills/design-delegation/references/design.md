# A useful, distinctive design

This is the maintained design baseline for Pixi's headless workflow. It is
original guidance tailored to the sites work, not a vendored Impeccable copy.
It covers the decisions needed for this first flow without desktop plugin
dependencies, automatic skill updates, or mandatory project initialization.
Repository-specific PRODUCT.md, DESIGN.md and current user direction supply
the actual brand rules; do not invent missing rules or revive retired pages.

## Begin with the customer

Identify what the visitor needs to understand or decide, then show one concrete
example. Name the input, what happens, what the person controls, and the useful
result. Explain product names in those terms. Avoid internal status language,
architecture vocabulary and promises that the product cannot substantiate.

Lead with the useful outcome and a believable path to it. Reduce uncertainty
about customer effort, timing, ownership and the next step when facts support
it. Do not turn the page into a sales formula. Animations can improve
understanding without claiming measured conversion improvement.

Illustrations, sample weeks and projected gains must be identifiable as such.
Do not turn activity counts into accepted outcomes, customer savings or ROI.
Keep qualification near the claim and write it for the visitor.

## Preserve character with a coherent hierarchy

Read representative CSS and components before recommending new styling.
Use the site's type roles, colors, spacing and visual motifs consistently.
Let an unusual wordmark, a paper detail, a diagram or a meaningful hover carry
personality; avoid adding unrelated decoration to every section.

Headings should explain the section, body text should answer its question, and
the next action should be clear. Keep body text comfortably readable, with
reasonable line length and contrast. Align icons, rules and labels by their
visual relationship; do not mistake intentional asymmetry for an error, but
explain its purpose when retaining it. Check long Hungarian and English text.

## Make interaction teach

Prefer a small explorable workflow over a whole page that must be operated.
Keep meaningful content visible before interaction and when JavaScript fails.
Show cause and effect: request → context → proposal → human decision → result.
Allow revision and replay when they clarify how the product works.

Use an exploded component view only if it answers a real question, such as
what a proposal is based on. Each layer must reveal useful information. Skip
it when a short sentence or static diagram explains the same thing better.

Decorative stamps may react to hover but should not gain button semantics,
keyboard focus or a pointer cursor when there is no action. Real controls need
clear affordances, accessible names, focus indication and keyboard operation.
Hover-only information must also be available to touch and keyboard users.

## Verify the experience

Capture the relevant state at desktop and narrow mobile widths. Inspect actual
rendering, overflow, readable text, section rhythm, focus and interaction.
Provide a reduced-motion alternative and avoid animations that hide content
until a scroll trigger fires. Use native HTML where it provides the behavior.
Add 3D only when it earns its complexity; check load cost and responsive behavior.

Explain what changed and why, what was actually tested, and material limits.
The delivery skill owns the PR format and image-hosting verification; do not
duplicate or weaken that contract here.
