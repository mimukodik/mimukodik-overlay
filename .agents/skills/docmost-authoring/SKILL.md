---
name: docmost-authoring
description: >-
  Create and update wiki-like Docmost pages: research, marketing and other
  documents not tied to a code change, and maintain existing Work pages. Never
  use it for code-related plans, HLDs or recaps: those live in the Plan app
  (Plan MCP), and a request from the Plan app's side panel is a Plan request.
---

# Docmost pages

Code-related plans, HLDs and recaps live in the Plan app, created and edited
with the Plan MCP; this skill does not apply to them. Docmost holds wiki-like
documents: research, marketing and other material not tied to a code change,
Records (through `issue-to-records`) and the existing Work pages, until a
Plan-based solution replaces it. This skill describes how to write and
maintain those pages.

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

Write a Docmost page when the task calls for a wiki-like document (research,
marketing, other material not tied to a code change), for Records curation
under `issue-to-records`, or for link and status upkeep on an existing page.
Never create a code-related plan, HLD or recap here: they go to the Plan app.
When an issue's existing plan is a Docmost Work page, treat it as history:
continue in a Plan-app plan that links it, and add a one-line pointer to the
new plan on the old page. Reuse existing pages and preserve their links.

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
notes for annotated examples; ER plus field tables for data models. Link an
existing viewer when useful. Keep a requested Docmost page to native blocks
and Mermaid; creating or hosting a prototype is separate work, only when
explicitly requested.

Keep variety proportional to the content: a short plan may need only prose
and a checklist. There is no block quota, mandatory diagram or demo layout.
Do not duplicate the same explanation in prose, a table and a visual. Avoid
hero art, decorative cards, excessive callouts and custom HTML for styling.
Use HTML only when the content requires it; escape literal `<`, `>` and `&`
in HTML code text. Read back saved content; distinguish structural readback
from browser verification of appearance when reporting the result.

An example of a requested page, not a mandatory section list:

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

Point the requester to the page in the originating thread, identifying the
choices to discuss. Writing a page does not make its proposal accepted.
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
- A PR's `Spec: <url>` points to the Plan-app plan, not to a Docmost page.
  Keep review findings and verification receipts in Linear/the PR; recaps
  live in the Plan app. Never create Docs review or recap pages.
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
