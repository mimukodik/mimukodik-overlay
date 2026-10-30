# Models in Codex

Read this when the harness check in
[efficient-execution.md](efficient-execution.md) prints `models-codex.md`.

| Model | Call | Effort | Tier | Max parallel | Roles | Caution |
| --- | --- | --- | --- | --- | --- | --- |
| `gpt-6.1-sol` | the session; `spawn_agent` for implementation, rework round | medium | strong | | coordinating, implementation, rework round, lookup/log triage | Slowest of the family. |
| `gpt-6.1-sol` | `spawn_agent`, fresh context | high | strong | | independent code review, security review, planning/design, web research | About four times Terra's cost per session. |
| `gpt-6.1-sol` | `spawn_agent` | xhigh | strong | | escalation | No measurement shows xhigh beating high. |
| `gpt-6-astra` | `spawn_agent` | high | strong | | security review, escalation, planning/design, independent code review | Five times Sol's price. Critical cyber tier: safeguards can interrupt legitimate security work and refuse PoC exploits. Leaves little written reasoning. 272K context. |
| `gpt-6-astra` | the session; `spawn_agent` for web research | medium | strong | | web research, coordinating | As above. |
| `gpt-6.1-terra` | `spawn_agent` | medium | medium | | implementation, rework round, lookup/log triage, web research, planning/design | Unverified in berek. Trails Sol by 13 points on planning. Acted without permission on messages from unknown agents in 13.75% of cases (one source). Not used for review: the research's reviewer evidence for Terra concerned gpt-5.6 models. |
| `gpt-6-luna` | `spawn_agent` | high | weak | | lookup/log triage | Unverified in berek. No writes or multi-step work; check its result (it hid a broken search tool in 28.7% of cases). |
| `gpt-6-sol` | the session; `spawn_agent` for implementation | medium | medium | | coordinating, implementation | Unverified in berek. Previous generation: only when `gpt-6.1-sol` is unavailable. |

The research gives this table and the orders as a starting point to test,
not a verified ranking. Max parallel is empty everywhere: no per-model limit
is known, only the session limit below.

Owner's rule: the independent reviewer always runs at high effort in a fresh
context.

Order per task type (the next one when the previous is unavailable or at its
limit):

- coordinating: gpt-6.1-sol[medium], gpt-6-sol[medium], gpt-6-astra[medium]
- implementation: gpt-6.1-terra[medium], gpt-6.1-sol[medium], gpt-6-sol[medium]
- rework round: gpt-6.1-terra[medium], gpt-6.1-sol[medium]
- independent code review: gpt-6.1-sol[high], gpt-6-astra[high]
- security review: gpt-6-astra[high], gpt-6.1-sol[high]
- planning/design: gpt-6.1-sol[high], gpt-6-astra[high], gpt-6.1-terra[medium]
- web research: gpt-6-astra[medium], gpt-6.1-sol[high], gpt-6.1-terra[medium]
- lookup/log triage: gpt-6-luna[high], gpt-6.1-terra[medium], gpt-6.1-sol[medium]
- escalation: gpt-6-astra[high], gpt-6.1-sol[xhigh]

The rework round order applies only to a new worker, after the original one
closed; while it is open, the round goes to it.

## Calls

- Berek runs Codex 0.159.1. The session is `gpt-6.1-sol` at medium, and
  `[agents]` sets `max_concurrent_threads_per_session = 5` and a default
  subagent of `gpt-6.1-sol` at medium. Berek config names only `gpt-6.1-sol`
  and `gpt-6-astra`. Move to the next model in the order only when this model
  is unavailable or at its own limit. The error ``Unknown model `X` for
  spawn_agent. Available models: ...`` means the model is unavailable. Report
  any other schema or call error; it is not a missing model. At the session limit, wait for a running worker to
  finish.
- `spawn_agent(task_name=..., message=..., model=..., reasoning_effort=..., fork_turns="none")`.
  The model override needs `fork_turns="none"`, which is also the fresh
  context; a full-history fork rejects it. Always pass the effort: with a
  model but no effort the model's own default applies (low for Sol and
  Terra). If the schema shows no model or effort field, say so and run other
  roles on the default; if a high-effort, fresh-context reviewer cannot be
  confirmed, report the independent review as not done.
- Rework round: `followup_task` to the same worker. Waiting: `wait_agent`.
- Prompt text does not switch the running model or configure deployed
  routing: in berek the harness and model come from the sandbox values and the
  bot flags (`--sonnet`, `--opus`, `--haiku`, `--fable` select Claude Code for
  a turn; the default is Codex). If a model is unavailable or the parent
  cannot switch, report that once with the actual model; never claim a switch.
