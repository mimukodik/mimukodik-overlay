---
name: issue-to-records
description: >-
  Refine an issue into executable work or curate lasting knowledge from it
  into Docmost Records. Use for issue review/refinement, requested record
  migration, or a consequential durable finding; ordinary implementation
  choices and PR reviews do not require Records edits or an ADR.
---

# Issues and durable records

Start from the current Linear issue, relevant discussion and linked Docs
pages, retrieving Docs through MCP. State your recommendation and evidence;
distinguish accepted decisions, proposals and material open choices without
forcing response labels. Respect explicit user corrections to older records.

## Keep the issue executable

The issue holds the outcome, repositories, concrete work, constraints,
dependencies, acceptance and proof. Substantial ideation, alternatives and
plans go in Work (`docmost-authoring`); link the issue and each Work page
both ways and point the requester to the plan for discussion. Do not replace
an executable description with only a link.

For a review request, give the judgment; for an authorized refinement,
update the issue. Resolve routine implementation choices within scope.
Do not invent blockers, split into more issues, reassign or reprioritize
merely because you reviewed it. Reuse related work and add blocking relations
only for actual prerequisites. Complete authorized work without repeated
confirmation; ask when a material unresolved choice blocks dependent work.

## Apply the lasting-value threshold

Records editing is allowed when it serves the task and adds high-signal,
long-term value. Ask: will a future maintainer need this after the issue
closes, and does it change their understanding or decisions?

- A typo fix, small UI change, local parameter choice or routine implementation
  detail normally needs only the issue/PR or Work plan. No Records update.
- A material change to the current system model can justify a focused edit
  to the existing relevant architecture page. Keep planned and deployed
  behavior distinct. No new page or diagram merely because a PR exists.
- An ADR is for a consequential, durable choice with rationale/tradeoffs
  worth preserving: for example a lasting trust boundary, ownership rule,
  compatibility contract or difficult-to-reverse direction. Many useful
  findings belong in an existing page; not every decision earns a number.
- A significant incident may merit a post-mortem with impact, causes,
  recovery, corrective work and evidence limits. Preserve reusable lessons,
  not a running log of every task.

## Curate without losing the source

1. Read the destination and check for an existing relevant record. Consult
   [Records destinations and lifecycle](references/records.md) only when
   curating; no broad Records sweep on every implementation task.
2. Preserve the requester's accepted decision. A proposed approach stays
   proposed. Do not present code, merge, deployment and live acceptance as
   interchangeable evidence. Prefer the smallest useful update.
3. Create/update the destination through MCP. Preserve human content and
   anchors; append if concurrent editing is possible. For an authorized
   rewrite, read comments and current content immediately before writing,
   preserve block IDs, and reconcile changes instead of overwriting them.
4. Read back the destination before shortening the source. Leave the issue
   executable, replace long historical/design narrative with direct links,
   and link the record back to its source issue or Work plan. Retain material
   rationale, evidence and limitations in the destination.
5. Read back the issue and record, including reciprocal links, placement,
   status and preservation of unrelated metadata. After a partial failure,
   keep the successful work and repair by ID; do not retry a create blindly.

Use existing access. A Records permission failure is an access gap, not
permission to borrow a human's key or change grants. Report it specifically.
The overlay contains executable instructions, not a mirrored knowledge base.
