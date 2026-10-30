# Models in Claude Code

Read this when the harness check in
[efficient-execution.md](efficient-execution.md) prints `models-claude.md`.

| Model | Effort | Tier | Max parallel | Roles | Caution |
| --- | --- | --- | --- | --- | --- |
| `claude-sonnet-5-5` | medium | strong | 20 | coordinating, implementation, rework round, lookup/log triage, web research | On a `--provider alibaba-cloud-singapore` or `--deepseek-1017` turn the `sonnet` alias runs `deepseek-v4.1-flash-1017`. |
| `claude-sonnet-5-5` | high | strong | 20 | independent code review, planning/design | As above. |
| `claude-opus-5-5` | medium | strong | 20 | coordinating, planning/design, implementation, rework round, web research | On a `--provider alibaba-cloud-singapore` or `--deepseek-1017` turn the `opus` alias runs `deepseek-v4.1-flash-1017`. |
| `claude-opus-5-5` | high | strong | 20 | independent code review, security review, escalation | The research ranked opus at medium for review; high is the delivery rule. Alibaba alias as above. |
| `claude-fable-5-1` | high | strong | 20 | escalation, security review, planning/design, implementation | Only when the user asks for it. Slower. Cybersecurity-flagged requests may be re-run on another model or refused. |
| `claude-haiku-5-5` | medium | medium | 20 | lookup/log triage | On a `--provider alibaba-cloud-singapore` or `--deepseek-1017` turn the `haiku` alias runs `qwen3.8-flash`. |
| `claude-haiku-5-5` | low | medium | 20 | lookup/log triage | Only a short search: on a long prompt it may skip a search or a check. Alibaba alias as above. |

Max parallel is the default subagent limit per session, shared by all rows
together, not a limit per model.

The research gives this table and the orders as a starting point to test,
not a verified ranking.

Owner's rule: the independent reviewer always runs at high effort in a fresh
context.

Order per task type, by alias (the next one when the previous is unavailable
or at its limit):

- coordinating: sonnet[medium], opus[medium]
- implementation: sonnet[medium], opus[medium]
- rework round: sonnet[medium], opus[medium]
- independent code review: opus[high], sonnet[high]
- security review: opus[high]
- planning/design: opus[medium], sonnet[high]
- web research: sonnet[medium], opus[medium]
- lookup/log triage: haiku[medium], sonnet[medium]
- escalation: opus[high]

The rework round order applies only to a new worker, after the original one
closed; while it is open, the round goes to it.

An "Unknown model" error means the model is unavailable: take the next one in
the order. Report any other error.

Prompt text does not switch the running model; report the actual model and
never claim a switch.
