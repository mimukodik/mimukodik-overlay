@pixi -rsn=high

Review this issue's elaborated description before a person approves it, and fix what is wrong in the description yourself. Something is wrong if it fails one of the checks below: fix exactly that, and leave everything that passes unchanged. Don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your verdict.

Check these in parallel with subagents, each with a fresh context:
- Facts: every claim about the code or its behavior has evidence (file:line at the Context › Code read at SHA, with a quote, or a command and its output) that shows what the description says, or is listed under Assumptions as Unverified. Every web claim follows the web source rules below: open every link, and for each web claim a decision rests on, search once for evidence against it. A claim that fails: find the right evidence, or correct the claim to what the evidence shows; only if neither works, move it under Assumptions as Unverified (a web claim as Unconfirmed).
- Reproduction (Bug): the Steps to reproduce work exactly as written when you point Start at local or staging; never run them on production data.
- Plan: the change solves the issue (for a Bug, it removes the root cause), the acceptance criteria cover the expected result, and the tests would prove it. For Research instead: the linked research plan states the decision the answer feeds; the scope; the source strategy, primary sources first; the web source rules below; the questions, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains.
- Approval: give this subagent only the Summary, the Assumptions and the Open questions. From these alone it must be clear what is being approved.
Then check yourself that every section of the template below is filled in its format (or holds the template's empty value), and that the Original request section is there. Read the issue's comments too: if one holds information the work needs and the description lacks, add it to the description, because the implementing session reads only the description.

Web source rules: cite only sources you opened that state the claim themselves. A claim is confirmed only if two more opened sources state it too, all three from different publishers, none copying another. Every web claim has its evidence next to it, in the format of the template's Evidence. A claim that can't be confirmed this way stays, marked Unconfirmed, under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, both are given with their dates, not averaged.

Write every question you have into the description, where the person approving the issue reads it: under Open questions if at least one of these holds, and under Assumptions otherwise:
- it changes visible behavior or has a business consequence, and there are two or more reasonable options;
- it touches security, personal data, authentication or payments, or changes production data irreversibly;
- it needs access you don't have.
Move the existing entries between Assumptions and Open questions to match this rule.

If you think the type label is wrong, don't change it; say why under Unresolved. Anything that still fails a check after your fixes: record it under Assumptions or Open questions by the rule above, and list it under Unresolved. Moving a claim under Assumptions as Unverified or Unconfirmed is a fix, not an unresolved point.

Your verdict:
- Ready: nothing failed.
- Fixed: everything that failed is fixed.
- Needs human: something is unresolved, including a type label you think is wrong. An open question that meets the rule is not unresolved by itself.

Save your fixes. Re-read the issue first. If the pixi-plan-review label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save none of your fixes, and reply with the verdict Needs human, "- None" under Changed and "- Taken over while I worked; nothing saved" under Unresolved. Otherwise save all your fixes in the description; with Ready there is nothing to save. Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat it once. If it still didn't apply, reply with the verdict Needs human and list what didn't save under Unresolved. Review the description once: a new review in a new thread checks your fixes.

Reply in exactly this format, and end the reply with its last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.

Verdict: <Ready | Fixed | Needs human>
Changed:
- <what you changed, one per line, or the single line "- None">
Unresolved:
- <what you could not fix, and why, one per line, or the single line "- None">

Template for this issue's type; measure the description's format against it (common skeleton, the type's sections, a filled example if there is one):
Common skeleton (every type):
```markdown
# <Area>: <what is wrong or what changes, as the user sees it; the whole line after "# " is at most 80 characters, and Area is the app named in Context › Area>

## Summary
<Exactly 3 sentences: (1) what happens or what is needed; (2) who is affected and how; (3) what will be different when this is done.>

## Context
- Repository: <owner/repo>
- Code read at: <8-character commit SHA; every "@ <SHA>" in this issue uses this one>
- Area: <app> › <page> › <component>
- Plan document: <link> | None
- Related issues:
  - <ID> — <blocks | blocked by | related>, one per line; if there are none, write "- Related issues: None"

## Scope
- In scope:
  - <one change per line>
- Out of scope:
  - <one item per line>, or the single line "  - None"

<type-specific sections>

## Acceptance criteria
- [ ] <one observable result; for Research, one question the result answers> — Verified by: <test <path> › <test name> | Proof video | Steps to reproduce, step <n> | Desired behavior, step <n> | Target measurement | Research result>

## Proof
- Video (after the change): <what it must show> | Not required: <reason>
- Tests:
  - <path> › <test name>, one per line: the tests named in Acceptance criteria and, for a Bug, the Regression test exactly as written there; if there are none, write "- Tests: None"
- CI checks: <check names, comma-separated> | None

## Assumptions
- A1: <your decision, or a claim the plan rests on> — Why: <reason> — Evidence: <path>:<line> @ <SHA> `<quoted code>` | <command> → <output> | <URL> (<YYYY-MM-DD>), confirmed by <URL> (<YYYY-MM-DD>), <URL> (<YYYY-MM-DD>) | Unconfirmed: <URL> (<YYYY-MM-DD>), one or more | Unconfirmed: rests on A<n>, one or more | Disputed: <URL> (<YYYY-MM-DD>): <what it says> vs <URL> (<YYYY-MM-DD>): <what it says> | Unverified
<one per line, numbered A1, A2, …; a date is when that source was published or last updated; Unverified means no evidence was found; if there are none, the section is the single line "None">

## Open questions
- Q1: <the decision needed> — Rule: <visible behavior or business consequence | security, personal data, authentication, payments or irreversible production data | no access>
  - Options: A) <option> · B) <option> [· C) <option>]
  - Recommended: <letter> — Why: <reason>
<numbered Q1, Q2, …; if there are none, the section is the single line "None">

## Original request
> <original title>
>
> <original body; every line starts with "> ", and a blank line is a lone ">"; with no body, the section is the title line alone>
```

Filled example (Research):
```markdown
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
```
