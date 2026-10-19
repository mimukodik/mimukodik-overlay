# mi-issue-forge test fixtures

Real payloads come from the BER-961 prototype probes (the "Source" column is the probe file name).
They are byte-for-byte the probe answers, except that the display name of the key owner was replaced
with "Key Owner". Every id, timestamp and body is unchanged. No fixture contains a token or a secret.

| Fixture | Source (probe) | Used for |
| --- | --- | --- |
| `p1_app_comment_create.json` | p1/create-a.json | Program actor id; an app-authored mention |
| `p1_app_comment_session_null.json` | p1/comment-bfb999f4-actor.json | A prompt with `agentSession: null` is unfinished |
| `p2_comment_active.json` | p2/A-comment.json | Session `active` on a comment |
| `p2_comments_list.json` | p2/sessions-after-B.json | `IssueComments` shape (parentId, user, agentSession) |
| `p3_issue_after.json` | p3/issue-after.json | History shape: program entry, key-owner entry with `botActor: null` |
| `p3_session_final.json` | p3/session-final.json | Activities with Action and Thought plus a final Response |
| `p4_key_comment_create.json` | p4/create.json | Key-owner author, `createdAt`, trailing newline kept |
| `p4_comment_session.json` | p4/comment-session.json | A session opened by a key-owner comment |
| `p4_session_final.json` | p4/session-final.json | `complete` plus Response; activities newest first |
| `p5_session_final.json` | p5/session-final.json | A Response body |
| `p9_exclusive_error.json` | p6-p9/3-update-addedLabelIds-needs-human.json | The `INPUT_ERROR` shape of a second flow label |
| `p9_swap_ok.json` | p6-p9/7-swap-removed+added-to-plan-review.json | A successful remove-and-add swap |
| `p6_coalesced_history.json` | p6-window/2-after-gap-420.json | Coalesced history entries (`createdAt` differs from `updatedAt`) |
| `baseline_labels.json` | baseline/pixi-labels.json | The ten workspace labels and their ids |
| `baseline_team.json` | baseline/ber-states-labels.json | BER states, including `Duplicate` with type `duplicate` |
| `p6_webhook_issue_update.json` | probe 6, the live `mi_issue_forge_webhook_event` line of 2026-10-19 on BER-964 (the app's removal of `pixi-elaborating`, round row 12) | A Linear Issue update webhook body; the actor is the program app, whose `actor.type` is `user` like a human's. From the log: every key name, `actor.id`, `actor.type`, `data.id`, `data.identifier`, `data.labelIds`, `data.stateId`, `updatedFrom.labelIds`, the top-level `createdAt` and `webhookTimestamp`. From the issue in Linear: `data.createdAt`, `data.addedToTeamAt`, `data.startedTriageAt`, `data.creatorId`; `data.teamId` is the BER team. Everything else is a placeholder |
| `p6_webhook_event_fields.json` | the same live lines (a human adding `pixi-elaborating`, then the app removing it) | The two `webhook_event_fields` results, verbatim: `[human, app]`. The body fixture must reproduce the app entry |
| `p11_sessions_sample.json` | p11/agent-sessions-full.json (extract) | `session_state` mapping |

`p11_sessions_sample.json` holds the first session of each kind in the probe file:
complete `e4aa1017-de62-4960-bfc4-27a29853b522`, error `0a68e0ad-f950-4117-846b-3a73a11e6244`, awaitingInput `b917500d-6021-42b8-affe-1f9573772bcf`,
stale without activities `d9330221-7f1b-46c9-b728-ed2741512c6d`.

The BER team id is not in `baseline_team.json`; it is `c1e2ba2b-2dee-41a8-9229-b9f9680006a6`
(spec package `docs/07-berek-felmeres-bizonyitekok/cluster-bindings.md:18`).

## Synthetic fixtures

Each has a `_synthetic` key that says which real capture replaces it.

| Fixture | Replaced by |
| --- | --- |
| `synthetic_error_run_limit.json` | a real error activity of a run that hit the run limit |
| `synthetic_stopped_response.json` | probe 7 (an interrupted session) |
| `synthetic_session_human_followup.json` | a real session where a human wrote into Pixi's thread after the program's answer (BER-971) |

## `golden/`

Ten byte copies of the spec package `golden/*.md`: the exact assembled prompts. `.gitattributes`
marks them `-text` so no checkout changes their line endings.

## `templates/`

Byte copies of `{en,hu}/{common,bug,feature,improvement}.md` from the `mimukodik/mi-issue-forge-prompts`
repo at commit `9ea923e`. The heading check tests read them through `TEMPLATES_DIR`
(`_mi_issue_forge_fakes.install` points the config at this folder). Research has no type file.
