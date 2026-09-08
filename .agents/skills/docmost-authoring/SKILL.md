---
name: docmost-authoring
description: >-
  Create and update issue-linked plans and design notes in Docmost Work when
  a task needs separate design or the user asks for a plan; archive its Work
  documents when the task closes. Keep documents
  and Linear issues linked both ways. Reviews and recaps stay in Linear/PRs;
  use issue-to-records for durable knowledge.
---

# Docmost plans

Linear is the entrypoint and execution record. Work holds the plan, design
discussion and alternatives; Records holds curated durable knowledge. The
Plan application is not the current plan-authoring surface.

## Find the context

Read the issue, relevant discussion and its linked documents first. Fetch
Docs links through the Docs MCP (`get_page`), not unauthenticated scraping.
Use the current tool schemas; names and optional arguments vary by harness.
Search Work by issue identifier only when a needed page is not linked. Read
and reuse a matching page instead of creating a duplicate after a retry.

Read [Work / Start here](https://docs.mimukodik.hu/s/work/p/FXKiJaLEqD)
when authoring. Work's space ID is `01a07daa-2c94-7e73-b3f0-8b7be0af00f3`.
Resolve a slug to the returned UUID before mutations or comment operations.
Use [Authoring examples](https://docs.mimukodik.hu/s/work/p/t2CwI0cQMC)
for visual examples and detailed recipes; keep Start here a short entrypoint.

## Author only what the task needs

You may create a plan without an explicit page request when substantial
design needs discussion. Routine changes can stay entirely in the issue.
Default to one page per issue, `PX-NNN · <title>`, containing the plan itself.
Add child pages only when multiple substantial documents need their own scope
or discussion; give each child a distinct subject. Do not create an empty
issue wrapper around a single plan. Reuse existing pages and preserve their
links; changing this default does not require reorganizing older plans.
A shared plan links all issues it serves, and each issue links directly to it.

## Compose for the reader

Lead with the outcome and a short explanation that stands alone. Choose blocks
by what the reader needs to understand, rather than turning every section into
prose or decorating a fixed template:

- Settled decision and rationale: a concise decision callout beside the relevant
  section. Label a recommendation as proposed until it is accepted.
- Material risk, assumption or constraint: a short labelled callout near the
  affected approach, rather than a distant wall of warnings.
- Alternatives or before/after: a table for shared comparison criteria; two
  labelled native columns when each side needs prose, code or a visual. Keep
  wide diagrams and code full-width if columns make them hard to read.
- Supporting rationale, long examples or secondary alternatives: a labelled
  collapsible section. Keep the recommendation, material risks, acceptance
  criteria and open questions visible without expanding anything.
- Ordered work: a numbered list. Checkable acceptance: a task list; execution
  status and verification receipts still belong in Linear.
- A concrete API, data shape or command: a short fenced code example with an
  explanation of what matters.
- Relationships, behavior or quantitative evidence: a nearby Mermaid diagram
  when it makes the problem easier to understand. Choose the diagram type for
  the question: sequence for interactions, state for lifecycles, ER for data
  relationships, and other types where their notation fits. Do not turn every
  problem into a flowchart. Use the hand-drawn look where supported, preserving
  Docmost's light/dark theme; clarity and the right notation take priority.
  Read [Mermaid in Docmost](references/mermaid.md) when adding a diagram for
  type selection, authoring syntax and installation-specific limits.
- Unresolved choices: one distinct Open Questions section with the recommended
  option and tradeoff where useful; do not repeat the questions elsewhere.

Use Docmost's stock blocks through the available tool format. Read
[native block recipes](references/native-blocks.md) when authoring callouts,
columns or collapsible sections: it contains the supported HTML shapes and
fallbacks for Plan's custom viewers. Docmost has native columns, but Plan's
component syntax, interactive forms, tabs and custom styling do not transfer.
Use a labelled options table and comments for choices; code with brief adjacent
notes for annotated examples; ER plus field tables for data models. Reuse a
linked viewer when it already explains the question. For interaction or realistic
UI behavior, create a small HTML/CSS/JS prototype within the task's scope, host
it through the available authorized workflow and embed its URL with Docmost's
native iframe block. Use restrained sketch styling for exploratory wireframes;
use the actual design when fidelity is the question. See the native block
recipes for embedding and styling. Do not build new tools merely to decorate
a plan.

Keep variety proportional to the content: a short plan may need only prose
and a checklist. There is no block quota, mandatory diagram or demo layout.
Do not duplicate the same explanation in prose, a table and a visual. Avoid
hero art, decorative cards, excessive callouts and custom HTML for styling.
Use HTML only when the content requires it; escape literal `<`, `>` and `&`
in HTML code text. Read back saved content; distinguish structural readback
from browser verification of appearance when reporting the result.

An example, not a mandatory section list:

```markdown
**Summary.** The outcome and the design question this plan addresses.

Issue: [PX-NNN · title](https://linear.app/3px/issue/PX-NNN)
PR: <link, when one exists>

## Proposed approach
Recommendation, constraints, meaningful alternatives and tradeoffs.

## Decisions and open questions
What the requester accepted; what still needs discussion.

## Delivery and acceptance
The approach and observable success criteria. Linear tracks execution.

on behalf of <actual requester>
```

Point the requester to the plan in the originating thread, identifying the
choices to discuss. Creating a plan does not make its proposal accepted.
Continue independent work; resolve routine choices yourself and ask about
material choices that block implementation.

## Preserve edits and complete both links

- Read before updating. Prefer `update_page` with `operation: append` for
  new discussion or amendments. Preserve human content and comment anchors.
  Do not replace a page that may be under concurrent editing. For an
  authorized rewrite, inspect comments, re-read immediately before writing,
  retain block IDs where supported, and stop/reconcile if the page changed.
  A freshness check is not a lock; if concurrency is uncertain, append.
- Put a real clickable issue link in every Work document, including an issue
  root page. Add the returned page URL to the issue's links/attachments in
  the same task, using the available Linear API. Preserve unrelated links;
  do not replace the attachment collection with only the new link. An
  execution description may also link the plan, but do not copy its body.
- When a PR exists, link it from the plan and use `Spec: <plan URL>` in the
  PR body. Keep review findings, recaps and verification receipts in
  Linear/the PR; do not create parallel Docs review or recap pages.
- Read back both the page and issue. Check destination, content and links
  in both directions. Repair a missing backlink on an existing page.
  If one write fails, retain the successful page and report the missing
  link; retry by page ID rather than creating again. Do not claim completion
  until both sides are verified.
- Use the granted identity and actual requester; never expose credentials
  or infer the requester from a name mentioned in the issue. If access is
  missing, report the particular missing tool/grant; do not create a second
  local knowledge base or use a personal key as a fallback.

## Close the work documents with the task

Archiving is part of task closure, not a separate cleanup to request. When
you are authorized to close a task, or handling a task a human has closed,
read its final state and linked Work documents. Merge alone is not closure.

- Reuse Work's root `Archive`, creating it if missing. Move a finished single
  page directly there with `move_page`. For a multi-page scope, move its root
  and children together. Keep page IDs, content, comments and links.
- Add a short closed/archived status with the date and issue link to the
  affected documents. Point unresolved work to its continuing issue/plan
  or state that it was dropped; do not leave historical proposals looking
  like current instructions. Do not duplicate the delivery recap into Docs.
- Check whether a page or descendant is still the current plan for another
  open task. Keep that shared content active and note which task closed;
  archive only the finished scope. A link to an open umbrella alone does
  not make a completed child plan active. Do not move an active umbrella's
  outline when closing one child.
- Keep reciprocal issue/PR links. Read back the issue state, every moved
  page's parent and status, and the existing URLs. If a move fails, report
  document cleanup as incomplete on the issue; retry by ID, not by copying.
- For canceled or duplicate tasks, include the disposition and successor
  link when there is one. If a task reopens, restore its archived scope when
  it is again the working plan and verify the links.

Prefer archive over deletion; delete only when explicitly requested. Use
`issue-to-records` only if lasting knowledge merits curation, not as an
automatic prerequisite for closing every task.
