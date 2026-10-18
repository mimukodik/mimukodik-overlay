"""mi-issue-forge stage 1: take Triage issues from "new" to "awaiting approval".

A schedule round (every 10 minutes) reads the BER team's issues and moves each
one along the state machine in the spec package (docs/02-allapotgep.md,
transitions 1-14 and main-page case 13): it sets the single ``pixi-flow``
label, posts Pixi's prompts and reads Pixi's replies from the Linear agent
sessions. Only the schedule round writes. A Linear webhook run only stops a
running Pixi session (Porta interrupt) when a person takes the issue over, and
only for a fresh event that happened after the program's latest prompt.

The workflow ships switched off: ``ENABLED = False`` makes the handler return
at once, and ``SCHEDULE["enabled"] = False`` stops the platform ticking. The
webhook registers as soon as this file syncs, so the handler must check
``ENABLED`` itself. Prompts and templates are byte copies of the spec package
in ``data/`` next to this file and are read at run time. Every file of the
workflow lives in this folder; the helpers are imported as ``mi_issue_forge.<name>``.

The module is import-safe: no I/O and no environment reads at import time.
"""

from __future__ import annotations

from typing import Any

WORKFLOW_NAME = "mi_issue_forge"
WORKFLOW_PRINCIPAL = True  # derived principal workflow-mi-issue-forge; carries the secrets
ENABLED = False  # module convention only; the handler returns at once when False
DRY_RUN = False  # DECISION Q11: True = read and decide, log intended writes, write nothing
TEAMS = ["BER"]
TEAM_IDS = {"BER": "c1e2ba2b-2dee-41a8-9229-b9f9680006a6"}  # the webhook filter needs literal ids
LANGUAGE = "en"
WORKSPACE_URL_KEY = "3px"

MAX_RUNNING = 2
MAX_REVIEW_ROUNDS = 5
MAX_RUNS_PER_STEP = 3
MAX_COMMENTS_PER_ROUND = 10  # spam guard: prompt and program comments per round
ROUND_BUDGET_SECONDS = 300  # stop starting new issues after this (overlap guard)
HTTP_TIMEOUT_SECONDS = 30

# Identities (Linear user ids)
PROGRAM_ACTOR_IDS = frozenset({"32f95a43-1384-48a8-979a-d3de092daa1c"})  # the app user (probes 1, 3, 6)
KEY_OWNER_USER_ID = "c04af407-c5ca-4338-9606-db67fbf0f1dc"  # personal key owner (probe 4)
# App-authored prompts still count as prompts, so a misconfigured credential cannot cause a repost loop.
PROMPT_AUTHOR_IDS = frozenset({KEY_OWNER_USER_ID, *PROGRAM_ACTOR_IDS})
PIXI_USER_IDS = frozenset({"f6b9b9e6-3c59-4f37-9874-f1605c06e58d"})  # DECISION Q1: Pixi user only
PIXI_BOT_ACTOR_IDS: frozenset[str] = frozenset()  # DECISION Q1: probe 3 shows botActor null

# Credentials
LINEAR_API_URL = "https://api.linear.app/graphql"
LINEAR_APP_AUTH = "inject"  # DECISION Q2: "inject" | "bearer_placeholder"
LINEAR_APP_TOKEN_PLACEHOLDER = "MI_ISSUE_FORGE_LINEAR_APP_TOKEN"  # only for "bearer_placeholder"
LINEAR_USER_KEY_PLACEHOLDER = "MI_ISSUE_FORGE_LINEAR_USER_KEY"  # replace mode, sent bare
PORTA_API_BASE_URL = None  # DECISION Q3: None -> CENTAUR_API_URL at call time; an alias host goes here
PORTA_KEY_PLACEHOLDER = "MI_ISSUE_FORGE_PORTA_KEY"  # replace mode, sent as "Bearer <placeholder>"

# Interrupt
INTERRUPT_ENABLED = True  # DECISION Q3: False = no stop at all
INTERRUPT_REASON = "Stopped on request."
INTERRUPT_FENCE = "idempotency_key"  # DECISION Q4: "idempotency_key" | "none"
# Linear's webhookTimestamp is signed in the body; 600 s leaves room for the queued workflow
# pod start, and the event-after-prompt rule covers the rest.
WEBHOOK_MAX_AGE_SECONDS = 600

# Behaviour choices
TAKEOVER_SAME_LABEL = "repost"  # DECISION Q5: "repost" | "needs_human"
ROW1_BLOCKING_SESSIONS = "any"  # DECISION Q7: "any" unfinished session on the issue | "program"
CHAIN_AFTER_LABEL_ONLY = True  # DECISION Q9: re-evaluate once in the same round after row 3
REPLY_IGNORE_CODE_FENCES = True  # DECISION Q10: keyword lines inside code fences are ignored
# Row 2 always creates the duplicate relation, then sets the Duplicate state if Linear did not
# (probe 12: the relation alone moves the issue; the state alone is rejected).

SCHEDULE: dict[str, Any] = {"interval_seconds": 600, "input": {}}
SCHEDULE["enabled"] = False
WEBHOOKS = [
    {
        "slug": "mi-issue-forge",
        "provider": "linear",
        "auth": {
            "type": "hmac",
            "secret_ref": "MI_ISSUE_FORGE_LINEAR_WEBHOOK_SECRET",
            "signature_header": "Linear-Signature",
            "signature_prefix": "",
            "encoding": "hex",
            "algorithm": "sha256",
        },
        "trigger_key": {"type": "header", "header": "Linear-Delivery"},
        "allowed_methods": ["POST"],
        "allowed_content_types": ["application/json"],
        "filter": {  # DECISION Q13: type, action and team only; the handler checks labels and state
            "all": [
                {"source": "body", "key": "type", "op": "equals", "value": "Issue"},
                {"source": "body", "key": "action", "op": "equals", "value": "update"},
                {"source": "body", "key": "data.teamId", "op": "in", "values": list(TEAM_IDS.values())},
            ]
        },
    }
]


async def handler(inp: Any, ctx: Any) -> dict[str, Any]:
    from mi_issue_forge.config import config_from_module
    from mi_issue_forge.run import run

    return await run(inp, ctx, config_from_module(globals()))
