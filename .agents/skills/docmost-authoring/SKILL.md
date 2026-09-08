---
name: docmost-authoring
description: >-
  Create and update issue-linked plans and design notes in Docmost Work when
  a task needs separate design or the user asks for a plan. Keep documents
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

## Author only what the task needs

You may create a plan without an explicit page request when substantial
design needs discussion. Routine changes can stay entirely in the issue.
Use one issue root, `PX-NNN · <title>`, with a child plan titled
`PX-NNN · <title> · plan — YYYY-MM-DD`; design notes may use `note`.
Reuse existing linked flat pages as-is; do not restructure them just to
enforce a new convention. A shared plan links all issues it serves, and
each issue links directly to the plan, not merely its root.

Use Markdown with Docmost's stock paragraphs, headings, lists, tables,
task lists and fenced code. Mermaid is optional when it clarifies a design;
no diagram, custom block, recap template or demo layout is mandatory.
Use HTML only when ordinary content requires it; escape literal `<`, `>`
and `&` in HTML code text (`&lt;`, `&gt;`, `&amp;`). Read back rendered
content before claiming the format worked.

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

Closed work is historical. Archive it under Work only as part of an
authorized cleanup, preserving links; do not delete or continually rewrite
old plans. Use `issue-to-records` only if lasting knowledge merits curation.
