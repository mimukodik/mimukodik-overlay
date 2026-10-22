"""mi-issue-forge stage 1: take Triage issues from "new" to "awaiting approval".

A schedule round (every ``SCHEDULE`` interval: 10 minutes, 3 during the trial) reads the issues of the ``TEAMS`` teams (BER and MIM)
and moves each one along the state machine in the spec package (docs/02-allapotgep.md,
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
``ENABLED`` itself. The launch is live, on BER and MIM, writing from the
first round (``DRY_RUN = False``; ``True`` would log ``mi_issue_forge_would_write``
and write nothing). Prompts are byte copies of the spec package
in ``data/`` next to this file and are read at run time. Every file of the
workflow lives in this folder; the helpers are imported as ``mi_issue_forge.<name>``.

Stage 2 (execution) ships in the same file, switched off: ``EXECUTE_ENABLED = False``
makes the schedule round do no stage-2 read and write nothing, and the webhook keeps its
stage-1 path. When it is switched on, a second pass in the same round takes the approved Todo
issues that carry ``pixi-execute`` through implement, review and fix, and ends at a merge-ready
pull request. ``AUTO_MERGE = False`` keeps the program from merging at all; with
``AUTO_MERGE_SHADOW = True`` it only comments what it would have done. The stage-2 constants
sit below, each with its decision comment.

Two rules (the owner, 2026-10-20) touch stage 1 itself, whatever ``EXECUTE_ENABLED`` says: it removes a
``pixi-awaiting-approval`` and a ``pixi-needs-human`` without ``pixi-execute`` from an issue outside Triage
(row 14), and its Labels query always asks for the stage-2 label names too (19 names), so that with the
switch off it takes stage-2 flow labels off Triage issues itself (row 1a).

The module is import-safe: no I/O and no environment reads at import time.
"""

from __future__ import annotations

from typing import Any

WORKFLOW_NAME = "mi_issue_forge"
WORKFLOW_PRINCIPAL = True  # derived principal workflow-mi-issue-forge; carries the secrets
# DECISION (the owner, 2026-10-19): the launch is live on BER and MIM from the first
# round, writing; the live probes already proved the writing path.
ENABLED = True  # module convention only; the handler returns at once when False
DRY_RUN = False  # DECISION (the owner, 2026-10-19): True = read and decide, log intended writes, write nothing
TEAMS = ["BER", "MIM"]
TEAM_IDS = {
    "BER": "c1e2ba2b-2dee-41a8-9229-b9f9680006a6",
    "MIM": "f2db7508-fd8d-47b6-8440-b225d5e3acfc",
}  # the webhook filter needs literal ids
# DECISION (the owner, 2026-10-19): the probe limit is lifted for the launch.
# None = every issue of TEAMS; a frozenset of Linear issue ids limits the program to those.
ONLY_ISSUE_IDS: frozenset[str] | None = None
LANGUAGE = "en"
WORKSPACE_URL_KEY = "3px"

MAX_RUNNING = 2
MAX_REVIEW_ROUNDS = 5
# DECISION (the owner, 2026-10-19): a failed heading check gets up to 3 targeted fix rounds
# (they count toward MAX_REVIEW_ROUNDS) before the issue goes to a person.
MAX_FIX_ROUNDS = 3
MAX_RUNS_PER_STEP = 3
# DECISION (the owner, 2026-10-20; tries): the tries a step gets before a person is asked, shared by
# every kind of fixable failure of Pixi's reply (the pull request is a draft or on the wrong base, a bad
# pull request link, an unreadable reply, a "Fixed" without a new commit): the program sends the same
# step back to Pixi with the failure named, up to this many times in all.
MAX_TRIES_PER_STEP = 3
MAX_COMMENTS_PER_ROUND = 10  # spam guard: prompt and program comments per round
ROUND_BUDGET_SECONDS = 300  # stop starting new issues after this (overlap guard)
HTTP_TIMEOUT_SECONDS = 30

# Identities (Linear user ids)
# DECISION (the owner, 2026-10-18): the program writes as its own Linear app and nothing else. The app user
# is the only author of program prompts, so a person's own "@pixi ..." comment is never taken
# for one. The former personal-key owner (c04af407-...) is now an ordinary human.
PROGRAM_ACTOR_IDS = frozenset({"32f95a43-1384-48a8-979a-d3de092daa1c"})  # the app user (seen in the live probes)
# Pixi saves with its own team token, so its edits carry Pixi's user id. The bot actor was seen
# to be null; it is to be re-checked after the team-token fix, and until then botActor stays unused.
PIXI_USER_IDS = frozenset({"f6b9b9e6-3c59-4f37-9874-f1605c06e58d"})  # DECISION (the owner, 2026-10-18): Pixi user only
PIXI_BOT_ACTOR_IDS: frozenset[str] = frozenset()  # DECISION (the owner, 2026-10-18): a probe showed botActor null

# Credentials
LINEAR_API_URL = "https://api.linear.app/graphql"
LINEAR_APP_AUTH = "inject"  # DECISION (the owner, 2026-10-18): "inject" (one credential on api.linear.app); alt "bearer_placeholder"
LINEAR_APP_TOKEN_PLACEHOLDER = "MI_ISSUE_FORGE_LINEAR_APP_TOKEN"  # only for "bearer_placeholder"
# The Porta API by its full DNS name. The Console's principal-JWT inject rule
# matches only the host ``berek-centaur-api-rs`` and iron-proxy matches hosts exactly, so on
# the full name the replace-mode ingress key (PORTA_KEY_PLACEHOLDER) survives.
PORTA_API_BASE_URL = "http://berek-centaur-api-rs.berek.svc.cluster.local:8080"  # DECISION (the owner, 2026-10-18): full DNS name; alt None -> CENTAUR_API_URL
PORTA_KEY_PLACEHOLDER = "MI_ISSUE_FORGE_PORTA_KEY"  # replace mode, sent as "Bearer <placeholder>"

# Interrupt
INTERRUPT_ENABLED = True  # DECISION (the owner, 2026-10-18): False = no stop at all
INTERRUPT_REASON = "Stopped on request."
INTERRUPT_FENCE = "idempotency_key"  # DECISION (the owner, 2026-10-18): "idempotency_key" (stop only our run); alt "none"
# Linear's webhookTimestamp is signed in the body; 600 s leaves room for the queued workflow
# pod start, and the event-after-prompt rule covers the rest.
WEBHOOK_MAX_AGE_SECONDS = 600

# Behaviour choices
TAKEOVER_SAME_LABEL = "repost"  # DECISION (the owner, 2026-10-18): "repost" (re-run the step); alt "needs_human"
ROW1_BLOCKING_SESSIONS = "any"  # DECISION (the owner, 2026-10-18): by row 1 of the spec's «Részletek, 1. szakasz» section «Átmenetek», "any" unfinished session; alt "program"
CHAIN_AFTER_LABEL_ONLY = True  # DECISION (the owner, 2026-10-18): True, review prompt in the same round as row 3; alt False
REPLY_IGNORE_CODE_FENCES = True  # DECISION (the owner, 2026-10-18): strict, watch the first live runs; keyword lines inside code fences are ignored
# DECISION (the owner, 2026-10-18): a program prompt whose comment has no agent session this long after it
# was written is a technical error (Linearbot did not open the session). It counts in
# step_errors: row 10 reposts, MAX_RUNS_PER_STEP errors lead to row 11. Younger prompts wait.
# A running session has no timeout.
NO_SESSION_ERROR_AFTER_SECONDS = 900
# DECISION (the owner, 2026-10-18): when the program sets the pixi type label at row 3 (from
# Pixi's "Type:" line) it also removes the team's own type labels on the issue whose type differs,
# in the same label update. Keyed by type, the value is the team label's name. A label of the
# same type stays, Research has no team label so all three go, and the program never adds one.
# Names are matched on the issue's own labels, so a workspace and a team label of that name count.
# Only row 3 does this; a person who adds the label back later is left alone.
TEAM_TYPE_LABELS = {"Bug": "Bug", "Feature": "Feature", "Improvement": "Improvement"}
# Row 2 always creates the duplicate relation, then sets the Duplicate state if Linear did not
# (a probe showed that the relation alone moves the issue and the state alone is rejected).

# Stage 2: execution. Every value below is a decision recorded in the implementation plan;
# the whole stage ships switched off.
# DECISION (the owner, 2026-10-20): the stage-2 master switch. False = the schedule round makes no stage-2 read
# or write and the webhook stays on the stage-1 path. Switched on by the owner's decision for the trial issues
# in EXECUTE_ONLY_ISSUE_IDS, with merges still left to a person.
# ROLLBACK (the owner, 2026-10-20): switching it off needs no manual step. Stage 1 asks for the
# stage-2 label names in both positions of the switch (19 names in the one Labels request), and with the
# switch off it takes the stage-2 pixi-flow labels off a Triage issue itself (row 1a, no comment), so row 1
# never meets an exclusive label group that holds a label. With the switch on, E18 does that.
EXECUTE_ENABLED = True
# DECISION (the owner, 2026-10-20): the stage-2 allowlist, separate from ONLY_ISSUE_IDS. None = every issue of
# TEAMS that carries pixi-execute; a collection of Linear issue ids limits stage 2 to those.
# The trial runs on four issues stage 1 elaborated, two waves of two; a person
# starts each wave by approving its issues (Todo + pixi-execute). Lifted to None when the trial setup is done.
EXECUTE_ONLY_ISSUE_IDS: frozenset[str] | None = frozenset(
    {
        "5b76fe2f-4796-4d0d-9000-f1e1cac7f0c1",  # first wave
        "f94efd6a-61d7-4b9a-81f2-d9b518f80d6c",  # first wave
        "77635d78-6c58-4043-93bb-b3f73361c80f",  # second wave
        "c726541c-05f4-4663-aa03-448d9b15224d",  # second wave
        # DECISION (the owner, 2026-10-22 01:5x): "irjunk ki egy issue-t(triage) hogy e2e tesztekbol ami bukik
        # azt csinaljuk meg vagy rakjuk skip-re. Az issue szamat irjuk bele a configba hogy megcsinalja a rendszer".
        "946ff9c3-471e-44ca-a0cb-b796279cdf76",  # the failing Plan e2e test: fix it or skip it
        "dbe910eb-56e4-46e0-9010-423ef7f45865",  # can the typecheck use less memory than its 3.5 GiB lease
    }
)
# DECISION (the owner, 2026-10-20): the program does not merge. The package default was True; the user
# decided on False, so no merge call can happen until a later, separate change flips it.
AUTO_MERGE = False
# DECISION (the owner, 2026-10-20): shadow mode. With AUTO_MERGE False, a True here evaluates every merge
# condition except "AUTO_MERGE is True", waits for CI the same way, and takes E8 with a
# "would have merged: yes|no" comment and a pixi-would-merge label on "yes". No merge call is reachable.
AUTO_MERGE_SHADOW = True
# DECISION (the owner, 2026-10-18): at most this many executions run at once, independent of MAX_RUNNING.
EXECUTION_CONCURRENCY = 2
# DECISION (the owner, 2026-10-20): fix rounds (a fix, then its review) allowed after the first review.
MAX_ROUNDS = 3
# DECISION (the owner, 2026-10-20): extra rounds after a human send-back, once per issue.
EXTRA_ROUNDS = 2
# DECISION (the owner, 2026-10-20): a transient GitHub error (network, 5xx, 401, 403, 408, 429) is
# retried every round; once the step that needs the read has waited this many rounds of
# SCHEDULE["interval_seconds"] (2 x 180 s = 6 minutes during the trial, 20 at 600 s) and one immediate retry fails too, the issue goes to
# pixi-needs-human with a comment (E25). The program stores nothing: the time comes from the history and
# the end of the latest stage-2 prompt's session.
GITHUB_TRANSIENT_MAX_ROUNDS = 2
# DECISION (the owner, 2026-10-20; quiet time): the program acts on a person's change only after this many
# seconds without any further human change on the issue (a label or status change by a person, a person's
# top-level comment, the issue's creation by a person), so a person can finish a comment and the label
# changes in any order before the program starts.
HUMAN_QUIET_SECONDS = 300
# DECISION (the owner, 2026-10-20; two Pixis): the GitHub login of Pixi. A pull request comment that
# mentions it (the mention goes to Pixi's webhook and starts a second Pixi on the same pull request) stops
# the step and asks a person; Pixi's own comments are ignored.
PIXI_GITHUB_LOGIN = "pixi-mimukodik"
# DECISION (the owner, 2026-10-21 03:41:47 Budapest: "ha pixi elindul a vegrehajtassal inprogress-be kell rakni, ebbol csak
# user rakhatja visszafele barmelyik statuszba. Ha elkezdodott a review akkor review-ba keruljon az issue es visszafele csak a user
# rakhatja. Ha auto-merg(majd ha be lesz kotve) merge-i akkor done-ba keruljon es csak user mozgathatja vissza."; chosen 2026-10-22
# 15:48 Budapest: "A te szavaid szerint"): the owner's rule for the status. The state name of each event: when Pixi starts the
# execution the issue goes to the state of this name in the issue's own team, when the review starts to the second, and when the
# program's own automatic merge happens to the third. The program moves an issue only forward and only to a state with exactly
# that name; a team without such a state is not moved. Moving back is always a person's.
STATUS_STATE_NAMES = {"start": "In Progress", "review": "In Review", "merge": "Done"}
# DECISION (the owner, 2026-10-21): upper limit for an automatic merge: added plus deleted lines.
AUTO_MERGE_MAX_LINES = 400
# DECISION (the owner, 2026-10-21): upper limit for an automatic merge: changed files.
AUTO_MERGE_MAX_FILES = 20
# DECISION (the owner, 2026-10-20): the GitHub merge_method for every repo (the package default was "squash").
MERGE_METHOD = "merge"
# DECISION (the owner, 2026-10-21): repo names (without the owner) where there is never an automatic merge.
# Starts empty; a person fills it in when needed.
HUMAN_ONLY_REPOS: list[str] = []
# DECISION (the owner, 2026-10-21 23:50:16, 23:55:43 and 2026-10-22 00:07:12 Budapest, TEMPORARY): the repositories
# (owner/name) whose prompts send the agent to the repository's own .agents/guides/HOW_TO_DEVELOP.md, HOW_TO_REVIEW.md and
# HOW_TO_TEST.md, and for which local verification as HOW_TO_TEST.md says replaces the preview. The program never checks that the files exist: the repository knows that. Empty = the prompts are what they were
# before this setting, everywhere. Remove the setting when the guides are read by another means.
GUIDES_REPOS: list[str] = ["mimukodik/agent-native"]
# DECISION (the owner, 2026-10-21 17:46:06 Budapest; the spec's «Részletek, 2. szakasz» section «A merge feltételei»): a pull request that touches a path
# matching any of these is never merged automatically. Only names that a tool fixes: GitHub (.github), Docker (Dockerfile)
# and the dependency manifests and lock files of the package managers. No repository path and no guessed name is in the
# list; prompt and instruction files are not restricted.
FORBIDDEN_PATHS = [
    ".github/**",
    "**/Dockerfile*",
    "**/package.json",
    "**/package-lock.json",
    "**/pnpm-lock.yaml",
    "**/yarn.lock",
    "**/pyproject.toml",
    "**/uv.lock",
    "**/requirements*.txt",
    "**/Cargo.toml",
    "**/Cargo.lock",
    "**/go.mod",
    "**/go.sum",
    "**/pom.xml",
    "**/build.gradle*",
]
# DECISION (the owner, 2026-10-21 14:49:52 Budapest): test files do not count as lines in the size limit (they
# still count as files). General test-tool conventions only: no pattern names a project or a repository. A rename counts as a
# test file only when the old and the new path both match. Lock files stay in FORBIDDEN_PATHS and fail that condition first.
# DECISION (the owner, 2026-10-21 17:30:16 Budapest): the program knows no generated file. No
# name pattern decides that lines do not count: every line counts except the lines of the TEST_PATHS files above.
TEST_PATHS = [
    "**/*.spec.*",
    "**/*.test.*",
    "**/test_*.py",
    "**/*_test.py",
    "**/*_test.go",
    "**/tests/**",
    "**/__tests__/**",
    "**/e2e/**",
    "**/__snapshots__/**",
]
# DECISION (the owner, 2026-10-21 14:58:22 Budapest): the limits of a pull request that Pixi called
# translation-only, the review confirmed, and whose CI on the head is green.
AUTO_MERGE_TRANSLATION_MAX_LINES = 1000
# DECISION (the owner, 2026-10-21 14:58:22 Budapest): the file limit of the same pull request.
AUTO_MERGE_TRANSLATION_MAX_FILES = 40
# DECISION (Claude, 2026-10-20): how long a pending merge condition (a GitHub Actions run of the head commit still
# running, or mergeable still unknown) is re-read before it counts as failed: 60 minutes (the spec's «Részletek, 2. szakasz» section «A merge feltételei»).
CI_WAIT_MAX_SECONDS = 3600
# DECISION (Claude, 2026-10-20): GitHub access. The sandbox holds the literal placeholder in the Authorization
# header and the iron proxy swaps it for the PAT, like the Linear and Porta placeholders.
GITHUB_API_URL = "https://api.github.com"
# DECISION (the owner, 2026-10-21): the one GitHub owner whose repos stage 2 reads and merges.
# DECISION (the owner, 2026-10-21 19:5x Budapest, "Egy beállításból"): and the one source of every owner name in
# the program: the prompts repository's path in the prompts and in the program's comments comes from this setting.
# PIXI_GITHUB_LOGIN is the only other name, its own setting (a user name).
GITHUB_OWNER = "mimukodik"
# DECISION (Claude, 2026-10-20): the placeholder name is the literal the proxy replaces (see GITHUB_API_URL).
GITHUB_TOKEN_PLACEHOLDER = "GITHUB_TOKEN"

# Trial (the owner, 2026-10-20): a round every 3 minutes instead of 10 while stage 2 is tested.
# Set it back to 600 after the trial.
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
        "filter": {  # DECISION (the owner, 2026-10-18): type, action, team, and a label or state change (porta exists op); the handler still checks which labels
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
