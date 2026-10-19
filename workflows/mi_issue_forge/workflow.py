"""mi-issue-forge stage 1: take Triage issues from "new" to "awaiting approval".

A schedule round (every 10 minutes) reads the BER team's issues and moves each
one along the state machine in the spec package (docs/02-allapotgep.md,
transitions 1-14 and main-page case 13): it sets the single ``pixi-flow``
label, posts Pixi's prompts and reads Pixi's replies from the Linear agent
sessions. Only the schedule round writes.

One identity writes everything: the program's own Linear app (app user
``PROGRAM_ACTOR_IDS``; its credential is the Console oauth_token inject on
api.linear.app). Labels, prompts and program comments all go out as the app; the
user's personal Linear key is not used anywhere. Every schedule round first asks Linear
``viewer { id }`` through that credential and writes nothing unless it is the app
(``identity_mismatch``). Linearbot opens Pixi's agent session on the app's prompt comment
by itself. A prompt whose comment still has no agent session after
``NO_SESSION_ERROR_AFTER_SECONDS`` (15 minutes) counts as a technical error: the program
reposts it, and after ``MAX_RUNS_PER_STEP`` errors it hands the step to a person (row 11).
A younger prompt without a session waits; a running session has no timeout. A Linear
webhook run only stops a running Pixi session (Porta interrupt) when a person takes the
issue over, and only for a fresh event that happened after the program's latest prompt.

The workflow shipped switched off: ``ENABLED = False`` makes the handler return
at once, and ``SCHEDULE["enabled"] = False`` stops the platform ticking. The
webhook registers as soon as this file syncs, so the handler must check
``ENABLED`` itself. For the BER-973 live probe it is on and writing again, with
``ONLY_ISSUE_IDS`` limited to the test issue; it is switched off after it. Prompts are byte copies of the spec package
in ``data/`` next to this file and are read at run time. Every file of the
workflow lives in this folder; the helpers are imported as ``mi_issue_forge.<name>``.

The module is import-safe: no I/O and no environment reads at import time.
"""

from __future__ import annotations

from typing import Any

WORKFLOW_NAME = "mi_issue_forge"
WORKFLOW_PRINCIPAL = True  # derived principal workflow-mi-issue-forge; carries the secrets
# BER-973 live probe (user 2026-10-19): on and writing, with ONLY_ISSUE_IDS limited to BER-964.
# Switched off after the probe; the launch steps in report.md start with DRY_RUN = True.
ENABLED = True  # module convention only; the handler returns at once when False
DRY_RUN = False  # DECISION Q11: True = read and decide, log intended writes, write nothing
TEAMS = ["BER"]
TEAM_IDS = {"BER": "c1e2ba2b-2dee-41a8-9229-b9f9680006a6"}  # the webhook filter needs literal ids
# DECISION (user 2026-10-19): the program reads, writes, chains and interrupts only these Linear
# issue ids (BER-964, the live-probe test issue the user asked for); it stays until the launch.
# None = every issue of TEAMS; set it to None for the real launch.
ONLY_ISSUE_IDS: frozenset[str] | None = frozenset({"3dd8a7e1-2588-4008-b5d5-647524d40ad1"})
LANGUAGE = "en"
WORKSPACE_URL_KEY = "3px"

MAX_RUNNING = 2
MAX_REVIEW_ROUNDS = 5
# DECISION (BER-973, user 2026-10-19): a failed heading check gets up to 3 targeted fix rounds
# (they count toward MAX_REVIEW_ROUNDS) before the issue goes to a person.
MAX_FIX_ROUNDS = 3
MAX_RUNS_PER_STEP = 3
MAX_COMMENTS_PER_ROUND = 10  # spam guard: prompt and program comments per round
ROUND_BUDGET_SECONDS = 300  # stop starting new issues after this (overlap guard)
HTTP_TIMEOUT_SECONDS = 30

# Identities (Linear user ids)
# DECISION (option C): the program writes as its own Linear app and nothing else. The app user
# is the only author of program prompts, so a person's own "@pixi ..." comment is never taken
# for one. The former personal-key owner (c04af407-...) is now an ordinary human.
PROGRAM_ACTOR_IDS = frozenset({"32f95a43-1384-48a8-979a-d3de092daa1c"})  # the app user (probes 1, 3, 6)
# Under C Pixi saves with its own team token, so its edits carry Pixi's user id. Probe 3 is
# re-run after the team-token fix (U6); until then botActor stays unused.
PIXI_USER_IDS = frozenset({"f6b9b9e6-3c59-4f37-9874-f1605c06e58d"})  # DECISION Q1: Pixi user only
PIXI_BOT_ACTOR_IDS: frozenset[str] = frozenset()  # DECISION Q1: probe 3 shows botActor null

# Credentials
LINEAR_API_URL = "https://api.linear.app/graphql"
LINEAR_APP_AUTH = "inject"  # DECISION Q2: DECIDED "inject" (one credential on api.linear.app); alt "bearer_placeholder"
LINEAR_APP_TOKEN_PLACEHOLDER = "MI_ISSUE_FORGE_LINEAR_APP_TOKEN"  # only for "bearer_placeholder"
# The Porta API by its full DNS name. The Console's principal-JWT inject rule
# matches only the host ``berek-centaur-api-rs`` and iron-proxy matches hosts exactly, so on
# the full name the replace-mode ingress key (PORTA_KEY_PLACEHOLDER) survives.
PORTA_API_BASE_URL = "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"  # DECISION Q3: DECIDED full DNS name; alt None -> CENTAUR_API_URL
PORTA_KEY_PLACEHOLDER = "MI_ISSUE_FORGE_PORTA_KEY"  # replace mode, sent as "Bearer <placeholder>"

# Interrupt
INTERRUPT_ENABLED = True  # DECISION Q3: False = no stop at all
INTERRUPT_REASON = "Stopped on request."
INTERRUPT_FENCE = "idempotency_key"  # DECISION Q4: DECIDED "idempotency_key" (stop only our run); alt "none"
# Linear's webhookTimestamp is signed in the body; 600 s leaves room for the queued workflow
# pod start, and the event-after-prompt rule covers the rest.
WEBHOOK_MAX_AGE_SECONDS = 600

# Behaviour choices
TAKEOVER_SAME_LABEL = "repost"  # DECISION Q5: DECIDED "repost" (re-run the step); alt "needs_human"
ROW1_BLOCKING_SESSIONS = "any"  # DECISION Q7: DECIDED by spec row 1, "any" unfinished session; alt "program"
CHAIN_AFTER_LABEL_ONLY = True  # DECISION Q9: DECIDED True, review prompt in the same round as row 3; alt False
REPLY_IGNORE_CODE_FENCES = True  # DECISION Q10: DECIDED strict, watch the first live runs; keyword lines inside code fences are ignored
# DECISION (audit F1): a program prompt whose comment has no agent session this long after it
# was written is a technical error (Linearbot did not open the session). It counts in
# step_errors: row 10 reposts, MAX_RUNS_PER_STEP errors lead to row 11. Younger prompts wait.
# A running session has no timeout.
NO_SESSION_ERROR_AFTER_SECONDS = 900
# DECISION (audit F4, user 2026-10-18): when the program sets the pixi type label at row 3 (from
# Pixi's "Type:" line) it also removes the team's own type labels on the issue whose type differs,
# in the same label update. Keyed by type, the value is the team label's name. A label of the
# same type stays, Research has no team label so all three go, and the program never adds one.
# Names are matched on the issue's own labels, so a workspace and a team label of that name count.
# Only row 3 does this; a person who adds the label back later is left alone.
TEAM_TYPE_LABELS = {"Bug": "Bug", "Feature": "Feature", "Improvement": "Improvement"}
# Row 2 always creates the duplicate relation, then sets the Duplicate state if Linear did not
# (probe 12: the relation alone moves the issue; the state alone is rejected).

# Probing (user 2026-10-19): a round every 3 minutes instead of 10, for the probe only.
# Set it back to 600 for the launch.
SCHEDULE: dict[str, Any] = {"interval_seconds": 180, "input": {}}
SCHEDULE["enabled"] = True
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
        "filter": {  # DECISION Q13: type, action, team, and a label or state change (porta exists op); the handler still checks which labels
            "all": [
                {"source": "body", "key": "type", "op": "equals", "value": "Issue"},
                {"source": "body", "key": "action", "op": "equals", "value": "update"},
                {"source": "body", "key": "data.teamId", "op": "in", "values": list(TEAM_IDS.values())},
                {
                    "any": [
                        {"source": "body", "key": "updatedFrom.labelIds", "op": "exists"},
                        {"source": "body", "key": "updatedFrom.stateId", "op": "exists"},
                    ]
                },
            ]
        },
    }
]


async def handler(inp: Any, ctx: Any) -> dict[str, Any]:
    from mi_issue_forge.config import config_from_module
    from mi_issue_forge.run import run

    return await run(inp, ctx, config_from_module(globals()))
