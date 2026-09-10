---
name: design-delegation
description: >-
  Use Pixi's native Codex design partner for substantive website visual direction,
  difficult UX or content decisions, or an explicit request for design help.
  The parent owns implementation and delivery. Small copy and CSS fixes stay
  with the parent unless a specialist is requested.
---

# Design delegation

Keep one Pixi conversation. Use native Codex collaboration tools; do not start
another Porta session, bot identity, CLI, or provider API to simulate a helper.
This recipe requires the configured `design_partner` role. If it is missing,
report the missing setup instead of claiming delegation happened.

## Brief the partner

Read the target repository's instructions, product/design context and relevant
page first. In the resolved directory of this skill, read
[the design guide](references/design.md). If Impeccable is available, use its
relevant design guidance too; it is not a required desktop dependency.

Prepare a self-contained brief with:

- Customer outcome, audience, target page and the precise decision needed.
- Absolute repository, source, product/design and design-guide paths.
- Screenshots with absolute paths, viewport/state and what the user noticed.
- Constraints, known product facts, requested output and excluded work.

Fetch accessible image URLs and inspect them before handing off. A URL in a
Linear comment is not automatically an image attachment. Use the available
authenticated retrieval path where needed; do not copy desktop secrets. If an
image cannot be retrieved, explain the gap and distinguish source-only advice
from a visual review. Never claim to have seen an image from its filename.

## Delegate and integrate

Use the native spawn tool with `agent_type: "design_partner"`, a descriptive
`task_name`, and `fork_turns: "none"`. Send the brief in `message`, with image
paths the partner can inspect. Use the tool schema exposed by the running
Codex version; 0.153.4's V2 tool rejects the older `fork_context` argument.
The Berek default is Astra/high; the parent remains Sol/medium. The role itself
does not pin a model, so an explicit spawn `model` and `reasoning_effort` can
override these defaults. Use full IDs such as `gpt-6-astra`, not `astra`.

Keep one child active. The partner inspects and advises; it does not edit code,
publish, contact users, or delegate again. Wait for its result, examine its
evidence, and integrate useful findings into the parent's work. Use a bounded
follow-up for clarification or visual checking. Wait for completion and use
the native interrupt tool for a helper that is still running when work stops.
If a child fails or its model is unavailable, report that fact accurately. Do
not silently relabel a fallback as Astra or repeatedly spawn replacement runs.

The parent owns all repository edits, checks, commits, PRs and user-facing
messages. A partner's agreement is advice, not human approval. Preserve the
existing authorization boundary and keep unrelated work intact.

## Finish on the rendered result

Run the page locally and inspect the changed behavior on desktop and mobile.
Check keyboard behavior, reduced motion, layout overflow and readability as
relevant to the change. Use the rendered result to decide whether the design
works; a successful build or a screenshot file existing is insufficient.

Use `berek-delivery` for the PR and its visual-recap reference for preview/image
delivery. Record actual parent/child model, effort, useful findings, changes and
verification in the issue. If the tool receipt omits model/effort, label them
configured rather than observed; the operator can verify actual values in the
child's turn metadata. Separate local proof from deployed acceptance.

## Prompt examples

“Improve the Berek page within the existing style. Use design_partner for a
bounded critique of clarity and visual hierarchy, then implement the useful
changes and verify desktop/mobile behavior.”

“Use design_partner with gpt-5.6-sol at high for this focused spacing review.”
The corresponding native spawn request explicitly supplies
`model: "gpt-5.6-sol"` and `reasoning_effort: "high"`; keep `fork_turns: "none"`.
These are child settings, not Linear parent-message flags.
