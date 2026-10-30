# Models in Codex

Read this when the harness check in
[efficient-execution.md](efficient-execution.md) prints `models-codex.md`.

| Model | Effort | Tier | Max parallel | Roles | Caution |
| --- | --- | --- | --- | --- | --- |
| `gpt-6.1-sol` | medium | strong | 5 | coordinating, implementation, rework round, lookup/log triage, web research | Slowest of the family. |
| `gpt-6.1-sol` | high | strong | 5 | independent code review, security review, planning/design | About four times Terra's cost per session. |
| `gpt-6.1-sol` | xhigh | strong | 5 | escalation | No measurement shows xhigh beating high. |
| `gpt-6-astra` | high | strong | 5 | security review, escalation, planning/design, independent code review | Only when the user asks for it. Five times Sol's price. Critical cyber tier: safeguards can interrupt legitimate security work and refuse PoC exploits. Leaves little written reasoning. 272K context. |
| `gpt-6-astra` | medium | strong | 5 | coordinating | Only when the user asks for it. As above. |
| `gpt-6.1-terra` | medium | medium | 5 | implementation, rework round, lookup/log triage, web research, planning/design | Unverified in berek. Trails Sol by 13 points on planning. Acted without permission on messages from unknown agents in 13.75% of cases (one source). Not used for review: the research's reviewer evidence for Terra concerned gpt-5.6 models. |
| `gpt-6-luna` | high | weak | 5 | lookup/log triage | Unverified in berek. No writes or multi-step work; check its result (it hid a broken search tool in 28.7% of cases). |
| `gpt-6-sol` | medium | medium | 5 | coordinating, implementation | Unverified in berek. Previous generation: only when `gpt-6.1-sol` is unavailable. |

Max parallel is the Berek session limit, shared by all rows together, not a
limit per model.

The research gives this table and the orders as a starting point to test,
not a verified ranking.

Owner's rule: the independent reviewer always runs at high effort in a fresh
context.

Order per task type (the next one when the previous is unavailable or at its
limit):

- coordinating: gpt-6.1-sol[medium], gpt-6-sol[medium]
- implementation: gpt-6.1-terra[medium], gpt-6.1-sol[medium], gpt-6-sol[medium]
- rework round: gpt-6.1-terra[medium], gpt-6.1-sol[medium]
- independent code review: gpt-6.1-sol[high]
- security review: gpt-6.1-sol[high]
- planning/design: gpt-6.1-sol[high], gpt-6.1-terra[medium]
- web research: gpt-6.1-terra[medium], gpt-6.1-sol[medium]
- lookup/log triage: gpt-6-luna[high], gpt-6.1-terra[medium], gpt-6.1-sol[medium]
- escalation: gpt-6.1-sol[xhigh]

The rework round order applies only to a new worker, after the original one
closed; while it is open, the round goes to it.

An "Unknown model" error means the model is unavailable: take the next one in
the order. Report any other error.

Prompt text does not switch the running model; report the actual model and
never claim a switch.
