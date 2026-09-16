---
name: execution-retro
description: >-
  Review a bounded execution cohort to explain causes, rework and
  routing improvements from source-backed evidence. Use after a defined batch;
  do not use status counts alone as a post-mortem.
---

# Execution retrospective

Before delegating research or interpreting results, establish
the exact cohort, time window, workflow or policy version, and inherited
acceptance evidence. A screenshot, issue list and goal-accounting window may
describe different populations. Resolve differences from the user's scope and
execution records; do not charge inherited work to the measured run.
Keep the requested review population and each metric's population explicit.
If goal counters cover more work than a screenshot or selected issue subset,
report them as goal-wide; never relabel them as the subset's usage.

Reconstruct a small sample from primary artifacts: issue and handoff, execution
events, agent output, diffs, checks, review findings and relevant runtime logs.
For each sampled outcome, cite the source and revision or timestamp. Explain
sampled causes with evidence; report status counts separately. A failed,
cancelled, retried or completed status is a symptom until its cause is traced.

Compare the policy that was in force at execution time with what actually
happened. Identify whether the work was substantively correct, mechanically
reworked (format, wiring, merge or evidence repair), or blocked by
infrastructure/access. Do not turn a later policy improvement into a defect in
an earlier run without saying so.

When usage is available, bound every number by source and scope: cohort window,
workflow, requester, child execution set, and whether tokens are cached or
uncached. Distinguish goal counters, coordinator totals and child-agent totals;
state when remote or child usage is unavailable. Usage counts do not establish
cost, quality, or savings, and elapsed time is not a price proxy.
For cumulative counters, record the window endpoints; never sum repeated
cumulative snapshots or double-count child usage already included upstream.

End with the smallest ranked actionable improvements. Name an existing owner,
the trigger or evidence they address, and how the next comparable batch will
be evaluated. Prefer one change that removes observed rework over broad new
process. Preserve unresolved uncertainty and counterfactuals for review.

Keep the recommendation, supporting evidence and important limits visible;
omit irrelevant accounting or empty sections. Keep the recap in the authorized review or
execution record. Do not automatically write policy, create issues, change
ownership, or declare a phase complete from this skill.
