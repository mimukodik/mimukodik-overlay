# Models in Claude Code

Read this when the harness check in
[efficient-execution.md](efficient-execution.md) prints `models-claude.md`.

| Model | Call | Effort | Tier | Max parallel | Roles | Caution |
| --- | --- | --- | --- | --- | --- | --- |
| `claude-sonnet-5-5` | the session; `Agent`, `model: sonnet` | medium | strong | | coordinating, implementation, rework round, lookup/log triage | |
| `claude-sonnet-5-5` | `Agent`, `model: sonnet` | high | strong | | independent code review, planning/design, web research | |
| `claude-opus-5-5` | the session; `Agent`, `model: opus` | medium | strong | | coordinating, planning/design, implementation, rework round | |
| `claude-opus-5-5` | `Agent` general-purpose, `model: opus`, fresh context, or the `code-review` skill at high effort | high | strong | | independent code review, security review, escalation | The research ranked opus at medium for review; high is the delivery rule. |
| `claude-fable-5-1` | `Agent`, `model: fable` | high | strong | | escalation, security review, planning/design, web research, implementation | Slower. Cybersecurity-flagged requests may be re-run on another model or refused. |
| `claude-haiku-5-5` | `Agent`, `model: haiku` | medium | medium | | lookup/log triage | |
| `claude-haiku-5-5` | `Agent`, `model: haiku` | low | medium | | lookup/log triage | Only a short search: on a long prompt it may skip a search or a check. |

The research gives this table and the orders as a starting point to test,
not a verified ranking. Max parallel is empty everywhere: no per-model limit
is known, only the session limit below.

Owner's rule: the independent reviewer always runs at high effort in a fresh
context.

Order per task type, by alias (the next one when the previous is unavailable
or at its limit):

- coordinating: sonnet[medium], opus[medium]
- implementation: sonnet[medium], opus[medium], fable[high]
- rework round: sonnet[medium], opus[medium]
- independent code review: opus[high], sonnet[high]
- security review: opus[high], fable[high]
- planning/design: opus[medium], fable[high], sonnet[high]
- web research: fable[high], sonnet[high]
- lookup/log triage: haiku[medium], sonnet[medium]
- escalation: fable[high], opus[high]

The rework round order applies only to a new worker, after the original one
closed; while it is open, the round goes to it.

## Calls

- Berek runs Claude Code 2.1.310. The `Agent` tool's `model` takes only the
  aliases `sonnet`, `opus`, `haiku` and `fable`, and `effort` is set per call.
  Pass both: in berek a worker spawned without a model gets
  `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`, and without an effort opus, sonnet and
  haiku run at medium and fable at high.
- The table and order are for the Claude models named above. Before relying
  on a row, check what its alias actually resolves to in this session. For
  example, on a turn started with `--provider alibaba-cloud-singapore` or
  `--deepseek-1017`, `opus` and `sonnet` resolve to `deepseek-v4.1-flash-1017`
  and `haiku` to `qwen3.8-flash`, and no order is verified for these.
- Up to 20 subagents run at once per session by default. In berek
  `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` makes every `Agent` call
  foreground: the call returns the result and no completion notification
  comes, so send the calls in one message to run workers at once. `Monitor`
  still runs in the background, for external state. A fresh context is a new
  `Agent` call, not a fork. Rework round: `SendMessage` to the same agent.
- Prompt text does not switch the running model or configure deployed
  routing: in berek the harness and model come from the sandbox values and the
  bot flags (`--sonnet`, `--opus`, `--haiku`, `--fable` select Claude Code for
  a turn; the default is Codex). If a model is unavailable or the parent
  cannot switch, report that once with the actual model; never claim a switch.
