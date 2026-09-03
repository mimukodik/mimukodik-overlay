---
name: delivery-drill
description: Ship delegated work from a Linear issue through a linked GitHub PR. Use whenever a Linear issue asks for implementation, a branch, commits, a PR, a stacked change, or delivery evidence.
---

# Linear Delivery Drill

Treat the Linear issue identifier as part of the delivery contract.

1. Read the issue and identify its `PX-NNN` identifier and the narrow layer being delivered.
2. Create the writable checkout with `git-branch <org/repo> px-NNN-<layer>`. Keep the identifier lowercase in the slug; verify the resulting branch contains `px-NNN` so Linear links it without a magic word.
3. Keep one PR stack per issue. If the issue needs layers, base each later branch and PR on the previous layer and record the dependency; do not mix another issue into that stack.
4. Use the `git-commit` skill for every commit. Do not set or change Git identity or attribution trailers; the sandbox supplies them.
5. Title the PR in the same shape as a commit subject: `<type>: <imperative subject> (PX-NNN)`. Target 50 characters, use English, lowercase the subject start, and omit a trailing period.
6. Make the first physical line of the PR body exactly `Part of PX-NNN`. Use `Fixes PX-NNN` instead only when merging this PR is itself the complete proof and should close the issue. Never use `Fixes` merely to make Linear link the branch.
7. Copy the exact standalone `Prompted by: ...` line from requester or binding context when supplied, regardless of whether the request originated in Slack, Linear, GitHub, or another surface. Never infer a GitHub handle.
8. Resolve failed checks and review findings. Never use `skip` or `ignore` to bypass a hook, test, review, or delivery requirement.
9. Push the PR branch, open the PR, then use the `recap` skill to publish a visual recap and add its absolute URL as a PR comment. Every PR gets a recap.
10. Verify the rendered surfaces with `gh`: the branch includes the issue identifier, the body starts with `Part of` (or the justified `Fixes` exception), commit subjects follow `git-commit`, and a recap comment is present.

When a layer is blocked, state the exact unmet gate in the PR rather than claiming the issue is complete.
