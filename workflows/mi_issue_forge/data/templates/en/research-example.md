# Porta: run Pixi on Codex, Claude Code, a per-run switch or a second Pixi?

## Summary
Pixi runs on the Codex harness, whose output cut and hard-to-override built-in prompts cost time and repeated file reads, and Pixi has never been tested on Claude Code. Greg and Gábor have to decide in a live conversation whether Pixi stays on Codex, moves to Claude Code, lets each run choose, or gets a second bot (pixi2) on Claude Code. This research brings the measured cost, the breakages and the work of each option to that conversation.

## Context
- Repository: mimukodik/porta
- Code read at: 8db84db5
- Area: Porta › Linear bot › harness selection
- Plan document: https://plan.mimukodik.hu/plans/plan-example-ber-951
- Related issues:
  - BER-287 — related
  - BER-711 — related
  - BER-827 — related
  - BER-295 — related
  - BER-214 — related
  - BER-716 — related
  - MIM-538 — related
  - MIM-514 — related

## Scope
- In scope:
  - One and the same Pixi task run on Codex and on Claude Code, compared on wall time, tool calls, re-reads and cost
  - What breaks on Claude Code today: MCP servers, conversation resume across a sandbox pause, auth and quota
  - The Codex-specific wording in Pixi's system prompt and overlay skills, and the work to make it fit both harnesses
  - The four options side by side: stay on Codex, switch, per-run switch, pixi2
- Out of scope:
  - Making the switch or deploying pixi2
  - Rewriting the system prompt or the skills (BER-827)
  - Raising the Codex output cap

## Acceptance criteria
- [ ] How do wall time, tool calls, re-reads and cost compare when the same Pixi task runs once on Codex and once on Claude Code? — Verified by: Research result
- [ ] Do MCP servers (BER-287), resume across a sandbox pause (BER-711), auth and quota work for a Claude Code run on berek today: works, breaks or unmeasured for each? — Verified by: Research result
- [ ] Which lines of Pixi's system prompt and overlay skills assume Codex, and how much work makes them work on both harnesses? — Verified by: Research result
- [ ] For stay, switch, per-run switch and pixi2: what does each cost in work, runtime and risk, and what must the business side approve? — Verified by: Research result

## Proof
- Video (after the change): Not required: research, nothing in the product changes
- Tests: None
- CI checks: None

## Assumptions
- A1: The per-run switch already exists for Linear: `--claude` in a message starts its session on Claude Code — Why: linearbot maps the flag to the claudecode harness at session creation — Evidence: services/linearbot/src/overrides.ts:38 @ 8db84db5 `claude: "claudecode",`
- A2: Each comparison run gets its own Linear thread — Why: a thread is pinned to the harness it was created with, and switching it restarts the work without the earlier state — Evidence: services/linearbot/src/session-api.ts:833 @ 8db84db5 `// A thread is pinned to the harness it was created with; the API rejects a`
- A3: pixi2 needs no new harness code: a second linearbot deployment can default to Claude Code — Why: the default harness is an environment setting — Evidence: services/linearbot/src/server.ts:54 @ 8db84db5 `defaultHarnessType: optionalEnv("LINEARBOT_DEFAULT_HARNESS"),`
- A4: On Claude Code, Pixi's composed prompt is added after Claude Code's own system prompt, not in place of it — Why: this decides whether the "built-in prompts are hard to override" problem moves with the switch — Evidence: crates/harness-server/src/claude.rs:247 @ 8db84db5 `command.args(["--append-system-prompt-file", "AGENTS.md"]);`
- A5: The Claude Code run uses `--opus` — Why: porta maps it to Claude Opus 5.5 — Evidence: services/linearbot/src/overrides.ts:56 @ 8db84db5 `opus: "claude-opus-5-5",`
- A6: Claude Opus 5.5 is available in Claude Code — Why: the comparison needs the current top model on both sides — Evidence: Unconfirmed: https://technews.tw/2026/09/23/anthropic-upgrades-claude-with-new-opus-5-5-model/ (2026-09-23)
- A7: The Codex run uses GPT-6.1 Sol — Why: Codex offers it, and Pixi's recorded runs show gpt-6.1-sol — Evidence: https://www.unite.ai/openai-unveils-gpt-6.1-sol-at-devday-with-new-codex-and-chatgpt-tools/ (2026-09-29), confirmed by https://techcrunch.com/?p=3171292 (2026-09-29), https://sessionwatcher.com/news/codex-cli-0-161-0-gpt-6-1-sol-default-model (2026-10-16)
- A8: Berek runs Codex by default and authenticates Claude Code with a subscription access token (the issue cites apps/berek/values.yaml) — Why: it sets the starting point and the quota at risk — Evidence: Unverified
- A9: Pixi's system prompt is the overlay's services/sandbox/SYSTEM_PROMPT.md alone, and its Codex-specific lines include the polling rule on line 39 — Why: it bounds the wording to check — Evidence: Unverified
- A10: Codex cuts a whole exec cell's output at 10,000 tokens, and a nested `max_output_tokens` does not raise it — Why: this is the cut the switch would avoid — Evidence: Unverified

## Open questions
- Q1: Which Pixi task is run on both harnesses? — Rule: visible behavior or business consequence
  - Options: A) BER-807's planning request, replayed on a throwaway copy · B) a new small backlog issue
  - Recommended: A — Why: its Codex runs are already measured (2,657,075 tokens over two attempts) and a reviewed plan exists to judge both results against
- Q2: Which credential pays for the Claude Code runs? — Rule: security, personal data, authentication, payments or irreversible production data
  - Options: A) the subscription access token berek is said to use (A8) · B) a separate API key billed per token
  - Recommended: B — Why: per-token billing gives a cost comparable to Codex's API-priced usage and leaves the team's subscription quota alone
- Q3: mimukodik/berek and mimukodik/mimukodik-overlay cannot be read in this session, so A8 and A9 stay unchecked — Rule: no access
  - Options: A) grant read access to both for the research run · B) research from porta only and keep A8 and A9 Unverified
  - Recommended: A — Why: the third question cannot be answered without the overlay

## Original request
> Talk it through (Greg and me, live): Claude Code instead of Codex behind Pixi, a per-run switch, or a second Pixi
>
> We need to sit down (a real conversation, not a thread) and decide whether Pixi keeps running on Codex, moves to the Claude Code harness, lets a run choose the harness by a parameter, or gets a second bot ("pixi2") on Claude Code beside the Codex one. Before that conversation we should know what each option costs and how it would be done.
