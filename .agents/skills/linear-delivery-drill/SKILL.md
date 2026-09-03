---
name: linear-delivery-drill
description: Deliver a Linear-owned issue through correctly linked branches, commits, stacked PRs, verification, and recap.
---

# Linear Delivery Drill

Use this skill when a Linear issue owns repository delivery.

1. Read the exact issue and immediate thread. Keep its `PX-NNN` identifier.
2. Create the writable branch as
   `mimukodik/px-NNN-<layer>-<timestamp>`. The identifier in the branch is the
   Linear/GitHub integration key; verify the linked PR and final Linear state
   instead of adding closure keywords to compensate for a bad branch name.
3. If the issue needs layers, make one ordered stack for the issue. Each later
   PR targets the previous branch; do not create unrelated parallel PRs for one
   delivery chain.
4. Use the `git-commit` skill for every commit and PR title.
5. The PR body starts with the standalone line `Part of PX-NNN`. Add the exact
   `Prompted by:` line supplied by the requesting surface as another standalone
   line. Never infer a GitHub handle from a display name or email.
6. Record every required check honestly. Never write `skip` or `ignore` for a
   missing check; say `not run` and give the blocker.
7. Run `mi-recap` against every PR, publish it, and add the returned absolute
   URL to the PR. A publishing failure is a delivery failure to diagnose, not a
   reason to silently omit the recap.
8. After merge, verify the PR association and Linear state. The configured
   integration may close the issue from the linked branch merge; do not claim
   that happened until the issue surface shows it.
