# Local Claude Code execution controls

Use when configuring or auditing Claude Code, not as a required read for
ordinary Codex delivery. The shared execution policy applies to both harnesses;
these settings and hooks are specific to Claude Code.

- For long-running children, `subagentPromptCacheTtl: "1h"` in user settings
  avoids the default five-minute lifetime. Verify actual response usage shows
  `cache_creation.ephemeral_1h_input_tokens`; environment/provider overrides
  can change the result. Longer cache writes have different rates: measure
  cache writes and accepted outcomes, not a promised subscription saving.
- Routine coordinator effort is medium. A project may choose Opus instead
  of the shared Sonnet default. Builders use their defined medium effort;
  independent reviewers use high; consequential security/architecture keeps
  its required specialist review. Avoid general-purpose children silently
  inheriting xhigh for lookup or docs work.
- `effortLevel` and the canonical model's `modelSettings.*.effortLevel` set
  defaults. Existing sessions need `/effort medium`; a file edit alone does
  not prove their active effort changed. Do not inject commands into a busy
  session or overwrite an unsent user prompt.
- A project `autoCompactWindow: 200000` and worker frontmatter
  `autoCompactWindow: 150000` are starting limits for large-context runs,
  not a quality claim. Checkpoint worker IDs, ownership, operations and
  evidence before compaction; do not replace necessary source inspection
  with a lossy summary.
- `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS=2` and
  `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` are conservative per-session
  defaults for one builder and one reviewer. They do not cap other sessions,
  agent-team teammates, or every resume/fork path. The coordinator still owns
  the total work in progress and the machine's shared heavy-job queue.
- The optional `PreToolUse` Bash hook
  `python3 <berek-delivery>/scripts/execution-guard.py` refuses literal
  whole-disk/home searches, obsolete per-lane heavy locks, and whole-suite
  shell loops. It does not approve commands, replace secret guards, parse
  every shell/program construct, or enforce a global resource semaphore.
- Both Codex and Claude Code use that script's `--worktree`/`--allow` mode
  before committing a delegated unit. It checks changed paths without
  printing file contents. Shared functions inside an allowed file still
  need explicit ownership and review.

Validate settings against the installed runtime; config loading is distinct
from an observed model request. Back up local settings and preserve unrelated
permissions, hooks, credentials and model overrides. These controls require
recent Claude Code; do not copy them into Codex settings.

Primary references: [cache controls](https://code.claude.com/docs/en/prompt-caching#choose-the-ttl-yourself),
[settings reload](https://code.claude.com/docs/en/settings#when-edits-take-effect),
[worker context and limits](https://code.claude.com/docs/en/sub-agents).
