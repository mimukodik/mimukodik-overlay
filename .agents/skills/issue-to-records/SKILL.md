---
name: issue-to-records
description: >-
  Prepare or refine an issue for delegation, or curate lasting knowledge
  from it into Docmost Records. Use for issue review/refinement, requested record
  migration, or a consequential durable finding; ordinary implementation
  choices and PR reviews do not require Records edits or an ADR.
---

# Issues and durable records

Start from the current Linear issue, relevant discussion, its linked plans
(Plan MCP) and linked Docs pages (Docs MCP). State your recommendation and evidence;
distinguish accepted decisions, proposals and material open choices without
forcing response labels. Respect explicit user corrections to older records.

## Keep the issue executable

The issue holds the outcome, repositories, concrete work, constraints,
dependencies, acceptance and proof. Substantial ideation, alternatives and
plans go in a plan in the Plan app (Plan MCP); link the issue and the plan
both ways and point the requester to the plan for discussion. Do not replace
an executable description with only a link.

Keep the requested whole outcome and current acceptance inventory in its
owning issue. When accepted scope changes, update that description and any
index that summarizes it. Move residual work discovered in a PR or review into
the owning issue before treating the slice as finished; a PR note or handoff is
not ownership. Child issues are optional and useful only when a slice can be
owned and accepted independently; closing one does not close its parent.
Overflow found during a timeboxed issue is the one exception: file it as a
temporary sub-issue of the box while work continues, not flat from the start
— one place to see what still needs triage. When the box's exit is met, run
one triage pass: show the owner the proposed placements, then detach each
sub-issue into the project or
milestone it actually belongs to (product work to the product project,
platform work to the platform milestones), keeping a relation back to the
box, so the box closes with no open children.

For a review request, give the judgment; for an authorized refinement,
update the issue. Resolve routine implementation choices within scope.
Do not invent blockers, split into more issues, reassign or reprioritize
merely because you reviewed it. Reuse related work and add blocking relations
only for actual prerequisites. Complete authorized work without repeated
confirmation; ask when a material unresolved choice blocks dependent work.

## Prepare a delegation that can succeed

When asked to make work ready for an agent, check the handoff, not just the
plausibility of its proposed fix. Scale detail to the task: a small change
may need a few sentences, not a compulsory template or design document.

- Verify the premise against current source and relevant configuration. For
  an integration or fork, check the upstream implementation and supported
  configuration before prescribing custom code. Distinguish a missing
  feature from existing behavior that is not wired into this deployment.
  Name the evidence/revision; mark every narrowing assumption the brief
  introduces "assumption, not decided", separate from accepted decisions,
  rather than assigning a readiness rating from the issue text alone — it
  cannot harden into architecture unreviewed (BER-150: an unstated scoping
  assumption from a brief's fact-finding pass later collided with product
  intent).
- Identify the owning repositories and useful entry points, intended
  behavior, constraints and exclusions. State an accepted approach when one
  exists; do not disguise an unresolved design choice as an implementation
  instruction or accept a material product-scope change on the requester's
  behalf. Leave routine choices to the implementer.
- Separate the brief's stop conditions into two kinds:
  - **Hard stops — ask in the thread and wait:** a public export or API
    disappears; a fenced or other-lane path changes; runtime behavior changes
    beyond the brief's design; an allowlist or baseline gains a row; identity,
    secrets or migration semantics change; a file owned by another running
    slice is needed; or a product decision is needed. Add issue-specific hard
    stops when needed.
  - **Judgment calls — decide, record, carry on:** where a symbol belongs,
    module restructuring covered by the brief's principles, or mechanical work
    exceeding a size estimate when one rule fully defines it. These remain
    within scope and subject to the hard stops. Pixi records each decision and
    its reason in the PR's decision table, posts a one-line FYI in the thread,
    and keeps going; review catches a wrong call.
  Size caps estimate scope creep; they are not stops for work one rule fully
  defines.
- Before wholesale deferral or removal, trace dependencies and distinguish
  existing callers from behavior the intended retained product must support.
  Include source changes needed for a coherent migration when they fit the
  outcome; keep deployment expansion separate. Ask only for a concrete product
  or scope choice that cannot be resolved from accepted context.
- Give the agent a feasible way to prove success: relevant checks, their
  prerequisites and an observable result that would catch the failure.
  Fixtures or isolated tests can unblock implementation without production
  access; their results must not be presented as live acceptance.
  For substantial work, connect each material claim to the artifact or boundary
  that can prove it. Separate inherited evidence from new proof and the slice's
  acceptance from final integration. Identify fragile build, packaging or
  browser proof mechanics to exercise early; do not postpone discovering that
  a command cannot produce the required artifact until final review. Link the
  repository's runtime entry point instead of copying machine-specific setup
  into every issue. Small changes need no evidence matrix.
- Give the brief a proof budget: use checks that run anyway (guards,
  regenerated baseline diff, the full gate once on the final head, and CI)
  and keep only their last output lines. Use spot checks rather than per-item
  reruns. Put row-level accounting in generated files; keep the PR body to
  decisions. Require one red-without proof per new behavior test, none for
  moved code.
- Keep a project repository independent of the environment that runs it:
  put the environment's internal checks, such as what it trusts before
  accepting a run, in the issue, not in the project's code, tests or docs.
  Usage notes for running the project there can stay.
- Separate prerequisites for implementation, verification and rollout.
  Turn source-resolvable unknowns into concrete first steps. Ask the owner
  only for a material decision or access that blocks dependent work; continue
  independent work. Do not send a sandbox to retrieve desktop-only secrets.
- Define the requested finish: investigation, patch, PR, or approved rollout,
  with its evidence and remaining handoff. Also distinguish a slice's finish
  from closure of the owning outcome, which requires the original acceptance
  inventory as amended by the requester. Preparing an issue does not itself
  delegate it or authorize production changes. Delegate only once the issue
  is ready: the agent reads it when its run starts and does not pick up later
  edits on its own, so record a correction as an issue comment and also send it as
  a reply in its session. Model choice is secondary to a bounded task and
  available checks.

For example, a brief fragment for a mechanical import migration:

```text
Hard stops — ask in the thread and wait: a public export must disappear,
or the migration needs auth/ (owned by another running slice).
Judgment calls — decide, record, carry on: choose symbol homes and restructure
modules by the ownership principles above, within this slice's paths. The
80-file estimate may be exceeded for imports covered by the same rewrite rule.
Record each choice and reason in the PR's decision table; post a one-line FYI
in the thread and continue. All hard stops still apply.
```

## Write for the person; put execution detail in Agent notes

Write the description for a person: what is wrong, the evidence and the
done-when, in short sentences. Put agent-specific detail in one collapsible
"Agent notes" section at the end: the whole Pixi or local-worker brief, file
lists, repro logs, and measurement sources and limits. Use this literal syntax:

```text
+++ Agent notes
<execution detail>
+++
```

Each marker is on its own line. Linear stores the markers as `>>>`; pass
them literally, never as HTML entities. The brief follows the
[numbered done-when and expected-proof rule](../berek-delivery/references/review-and-verdict.md#1-declare-what-closes-the-issue).
Keep anything the run must not miss within the first 8,000 characters of the
description, leaving room for the context header: linearbot caps the whole
issue-context preamble, not just the description ([porta source](https://github.com/mimukodik/porta/blob/2f8cd4955d8795622b1e821b9a78a4d04391c891/services/linearbot/src/index.ts#L745-L748)).
Recheck that cap on current `deploy` before relying on the number.

Put changes during a run in issue comments, not edits to Agent notes; follow
the [active-run correction handoff](#prepare-a-delegation-that-can-succeed).
A follow-up issue carries its repro inline, without needing the parent thread.
Substantial design stays in the [linked Plan](#keep-the-issue-executable).

On a demonstrated delegation failure, record the specific cause in the issue.
When process improvement is authorized, correct the skill or test setup narrowly.
Do not automatically create a new issue, permanent rule or ADR for every incident.

## Apply the lasting-value threshold

Records editing is allowed when it serves the task and adds high-signal,
long-term value. Ask: will a future maintainer need this after the issue
closes, and does it change their understanding or decisions?

- A typo fix, small UI change, local parameter choice or routine implementation
  detail normally needs only the issue/PR or its plan. No Records update.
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
   and link the record back to its source issue or plan. Retain material
   rationale, evidence and limitations in the destination.
5. Read back the issue and record, including reciprocal links, placement,
   status and preservation of unrelated metadata. After a partial failure,
   keep the successful work and repair by ID; do not retry a create blindly.

Use existing access. A Records permission failure is an access gap, not
permission to borrow a human's key or change grants. Report it specifically.
The overlay contains executable instructions, not a mirrored knowledge base.
