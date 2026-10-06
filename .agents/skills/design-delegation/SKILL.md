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

Read the target repository's instructions and relevant page first. Use the
bundled [Impeccable skill](../impeccable/SKILL.md) as the design procedure;
read [the Pixi integration](references/impeccable.md) for setup ownership,
absolute paths and the one-active-child adaptation. Impeccable is required
for this flow. If its files are missing, report the incomplete installation.
Our [project priorities](references/design.md) supplement it, not replace it.

The parent runs Impeccable's context setup once for the actual target, reads
the brand or product register and the relevant command reference, and handles
any necessary initialization or user questions. Then delegate a bounded
assessment using those same files. Do not send the whole command's orchestration
to a child that cannot edit, contact the user or spawn more agents.

Prepare a self-contained brief with:

- Customer outcome, audience, target page and the precise decision needed.
- Absolute repository, source, product/design and Impeccable paths: SKILL.md,
  selected register and command reference, plus completed setup context.
- Screenshots with absolute paths, viewport/state and what the user noticed.
- Constraints, known product facts, requested output and excluded work.

Fetch accessible image URLs and inspect them before handing off. A URL in a
Linear comment is not automatically an image attachment. Use the available
authenticated retrieval path where needed; do not copy desktop secrets. If an
image cannot be retrieved, explain the gap and distinguish source-only advice
from a visual review. Never claim to have seen an image from its filename.

## Delegate and integrate

Use existing explicit delegation authorization, including an established
Sol-to-Astra design workflow. Do not repeat permission questions for work
already authorized. For a full critique without that authorization, apply
the consent gate in the Impeccable integration reference before spawning.

Use the native spawn tool with `agent_type: "design_partner"`, a descriptive
`task_name`, and `fork_turns: "none"`. Send the brief in `message`, with image
paths the partner can inspect. Use the tool schema exposed by the running
Codex version; 0.153.4's V2 tool rejects the older `fork_context` argument.
The role pins Astra/high (`gpt-6-astra`); the parent and other helpers use
Berek's 6.1 Sol/medium default. Codex applies the role file after spawn
arguments, so do not pass `model` or `reasoning_effort` for this role and do
not promise another pairing; the child runs Astra/high regardless.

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
The child inherits the parent's permissions. Its no-edit/no-recursion rules
are task instructions, not an independently enforced security boundary.

## Finish on the rendered result

Apply the relevant Impeccable implementation/refinement guidance in the parent
(for example `clarify`, `polish` or `animate`). Use `audit` when a technical
audit is part of the task. Read the actual command reference before using it;
do not turn every small edit into every available command.
Run the page locally and inspect the changed behavior on desktop and mobile.
Check keyboard behavior, reduced motion, layout overflow and readability as
relevant to the change. Use the rendered result to decide whether the design
works; a successful build or a screenshot file existing is insufficient. The
same holds of a picture made for a plan, a brief or a recap rather than of the
page: it is opened and looked at before the hand-over, and where it is a
capture of a rendered page its size is checked against the viewport and the
scale factor it was requested at; a right size does not show that the page
fitted it, which only the look shows.

Use `berek-delivery` for the PR and its visual-recap reference for preview/image
delivery. Record actual parent/child model, effort, useful findings, changes and
verification in the issue. If the tool receipt omits model/effort, label them
configured rather than observed; the operator can verify actual values in the
child's turn metadata. Separate local proof from deployed acceptance.

## Prompt examples

“Improve the Berek page within the existing style. Use Impeccable and
design_partner for a bounded assessment of clarity and visual hierarchy,
then implement the useful
changes and verify desktop/mobile behavior.”

A request for design_partner on another model, such as “use design_partner
with gpt-5.6-sol”, cannot be honoured: the role file pins Astra/high. Say so,
run the partner on Astra/high, and record the actual model in the issue.
