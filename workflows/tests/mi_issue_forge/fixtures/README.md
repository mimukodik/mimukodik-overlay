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

Ten byte copies of the spec package `golden/*.md`: the exact assembled prompts, plus six D-96 files (below). `.gitattributes`
marks them `-text` so no checkout changes their line endings.

## `templates/`

Byte copies of `{en,hu}/{common,bug,feature,improvement}.md` from the `mimukodik/mi-issue-forge-prompts`
repo: `bug`, `feature` and `improvement` at commit `9ea923e`, `common.md` at commit `d2455c4` of the BER-980
code-review-method branch (the older-SHA line of Code read at, BER-985 U2; the stage-1 review test compares its
form with the review prompt). The heading check tests read them through `TEMPLATES_DIR`
(`_mi_issue_forge_fakes.install` points the config at this folder). Research has no type file.

Plus `{en,hu}/code-review.md`, byte copies from the BER-980 code-review-method branch of the prompts repo (commit
`cd10875`, draft PR mimukodik/mi-issue-forge-prompts#3). The review prompt tells the reviewer to read the file;
the program checks that it can read it and logs its sha256 (BER-985, D-70), so without these two files every
review decision in the execute tests would stop with `REVIEW_METHOD_UNREADABLE`.

Plus `{en,hu}/reply-{elaborate,review,implement,code-review,fix}.md`, ten byte copies of the reply format files from the
`mimukodik/mi-issue-forge-prompts` repo (draft PR mimukodik/mi-issue-forge-prompts#4, commit `28bcfbb`; after the merge, the
merge commit). Every prompt names its step's file; the program reads the file before it posts the prompt and checks that its
keys are the keys of its reader (`load_reply_format`), so without these ten files no prompt would be posted. A test checks that
every copy passes that check. After the prompts repository PR is merged, the copies must be byte copies of the merge commit.

## Stage 2: prompts

The prompt files in `data/execute/` are the stage-2 package prompts (`stage-2/prompts/`) with exactly
the five BER-980 D-1 replacements per language, so the words "plan" and "terv" only ever mean the plan
document (and, since 2026-10-20, K6, V13 and M2), and the 17 BER-985 U2 pairs per language (implement 5, review 10,
fix 2: the code check of step 1 and the Trace in step 4 (D-66, D-67, D-68), the review method file, the blocking
definition and the code line in Evidence (D-69, D-70), the review without the running app for a comment-only diff
(Q18), and the Translation-only lines (D-76)), then the 5 review pairs per language of BER-985 D-85, D-86, D-89 (the second classifier's
`Needs a person` subagent and reply line, the separate Security subagent, the Code subagent reading the code first; the 14
`code-review*` goldens were regenerated for them); they are `PROMPT_REPLACEMENTS` in
`test_mi_issue_forge_exec_prompts.py`. Every other byte is the package's. The assembly script is the
spec repo's `tools/assemble.py` (the package's plus the M2 `head` key); `exec_prompts.py` never produces a golden.

| Folder | What it holds | Source and what changed |
| --- | --- | --- |
| `golden_execute/` | The 44 assembled prompts, as the program posts them | Produced by the spec repo's `tools/assemble.py` over the spec repo prompts (commands below). Of the first 14, none is byte-equal to the package golden any more: they differ in the D-1 words, the K6/V13 sentences (`code-review*`), the M2 heading (`implement-request`), the BER-985 U2 pairs (all) and, in the round 2 review, the Q19 later-review rule (`ASSEMBLY_REPLACEMENTS` in the test). The 16 added ones (the 10 of the BER-980 E19 redesign, the 6 of BER-985, the merge gate's send-backs) have no package counterpart, see below. The 14 D-96 ones are the overlay's own, see "BER-980 D-96" below. Named like the spec repo `golden/` files (`code-review-*`, the package says `review-*`) |
| `execute_examples/` | The 44 example contexts the goldens are assembled from | The spec repo `examples/*.json`, which are the package `examples/*.json` with the file names `code-review-*` and `"kind": "code-review"` instead of `review-*` and `"kind": "review"`. Nothing else changed |
| `execute_package_prompts/` | The 6 package prompt files, unchanged (`implement`, `review`, `fix`, en and hu) | Byte copies of `stage-2/prompts/`. They exist only for the D-1 diff test (`package.replace(...) == data/execute`) |
| `execute_package_golden/` | The 14 package goldens, unchanged | Byte copies of `stage-2/golden/` (`review-*` names). They exist only for `test_exec_golden_is_package_golden_with_d1` |

`.gitattributes` marks the three golden and package folders `-text`, so no checkout changes their line endings.

How the goldens were made (checked again on 2026-10-20; `$PKG` is the stage-2 package, `$SPEC` the spec repo
work tree, `$SCRATCH` an empty folder; nothing is run from inside the package):

```sh
mkdir -p $SCRATCH/tools $SCRATCH/prompts $SCRATCH/out
cp $SPEC/tools/assemble.py $SCRATCH/tools/assemble.py   # BER-980: the spec repo's (it knows the M2 head key)
for l in en hu; do
  cp $SPEC/prompts/implement.$l.md $SPEC/prompts/fix.$l.md $SCRATCH/prompts/
  cp $SPEC/prompts/code-review.$l.md $SCRATCH/prompts/review.$l.md   # the reference reads review.*
done
for f in $SPEC/examples/*.json; do
  python3 -I $SCRATCH/tools/assemble.py "$f" > "$SCRATCH/out/$(basename "${f%.json}").md"
done
# out/ is golden_execute/, name for name (the spec repo's examples are named code-review-*)
```

All 14 outputs were `cmp`-equal to `golden_execute/` and to the spec repo `golden/`. (On 2026-10-21, after the E19 redesign, the same commands give 24 outputs, each `cmp`-equal to `golden_execute/` and to the spec repo `golden/`; the spec repo `golden/` also holds the 10 stage-1 files, which are `golden/` here.) The D-1 replacement
set is in `exec_prompts`' tests (`D1_REPLACEMENTS`), each applied exactly once per file that carries it.

BER-980, the user's decisions of 2026-10-20 (the spec repo commit "stage-2 prompts after the 2026-10-20
decisions") changed three things in these fixtures, and nothing else:

- `code-review.{en,hu}.md` (K6, V13): the risk subagent and the "no CI run, run the checks yourself" sentence.
  The 6 `code-review-*` goldens changed with them (the `implement*` and `fix*` ones did not).
- `implement-request.{en,hu}.json` (M2): the request carries `"head": "answered"`, a key of the spec repo's
  `tools/assemble.py` (the package assembler knows only the send-back heading), so the continuation golden says
  "Answered by ..." instead of "Sent back by ...". `implement-request.{en,hu}.md` changed with it.
- `execute_package_prompts/` and `execute_package_golden/` stay the unchanged package files. The test
  `test_exec_golden_is_package_golden_with_d1` applies the D-1 words, the K6/V13 sentences (`PROMPT_REPLACEMENTS`
  in `test_mi_issue_forge_exec_prompts.py`) and the M2 heading to them, and demands the golden.

The goldens are still made only by the spec repo's `tools/assemble.py`; run it over `$SPEC/examples/*.json`
and `cmp` the outputs with `golden_execute/` as above (the commands use the spec repo's assembler now, because
the package one has no `head` key).

BER-980 E19 redesign (S7, 2026-10-21) added 10 examples and goldens, five names in both languages. They are the spec
repo's `examples/*.json` and `golden/*.md`, byte for byte, and `test_mi_issue_forge_exec_prompts.py` builds the program's own
context for each and demands the golden:

| Name | What it shows | Decision |
| --- | --- | --- |
| `implement-continue` | The continuation of a stopped implement step: the stop line (where and why it stopped) and the person's comment | D-27, D-37, D-38 (K5) |
| `fix-continue` | The same for a stopped fix step: the fix keeps its round number | D-34, D-38 |
| `code-review-continue` | The same for a stopped review: the next review number, no round used | D-33, D-38 |
| `code-review-retry-format` | The program sends a review back to Pixi with the exact format error and "Fix this first (try n of 3)" | D-30, D-32 (K4) |
| `code-review-nopreview-why` | The review prompt names Pixi's own reason when the pull request has no preview | D-57 (TECH-B7 C) |
| `fix-gate-conflict` | The merge gate sends a merge conflict back: a fix with no finding, "Fix this first (try 2 of 3)" | D-64 (BER-985) |
| `fix-gate-retry-format` | The reply to that fix could not be read: the conflict sentence stays, the format sentence follows after " Also: " | D-64, D-30 (BER-985) |
| `code-review-retry-risk-none` | The review approved with a Risk basis that quotes no diff line: the review again, same number | D-49 (BER-985) |

BER-985 added the last three rows of the table (six files). They were made by a draft copy of the spec repo's `tools/assemble.py`
(spec commit `aceb775` plus the merge-gate sentences and the `also` key of `fix_first`), never by `exec_prompts.py`; the same example
and golden files go to the spec repo unchanged when its documentation is updated.

BER-980 D-96 (temporary, owner 2026-10-21 and 2026-10-22) added 14 stage-2 examples and goldens (seven names, en and hu) and
six stage-1 goldens, for a repository on `GUIDES_REPOS`: its prompts point at the repository's own `.agents/guides/HOW_TO_*.md`
files and local verification as `HOW_TO_TEST.md` says replaces the preview. Every other golden is unchanged, byte for byte: a
repository that is not on the list (or an empty list) gets the old prompt. The spec repo's assembler does not know the guides
yet, so these files were made by the overlay (`exec_prompts.py`, `prompts.py`) and are proven by an independent test each: the
golden of a repository that is not on the list, with literal replacements, is the new golden
(`test_exec_guides_goldens_are_the_not_listed_golden_with_the_guide_texts`, `test_guide_golden_is_the_spec_golden_with_the_sentence`).
Their hashes are in `GOLDEN_SHA256` all the same.

| Name | What it shows |
| --- | --- |
| `implement-guides` | The first implement prompt of a listed repository: HOW_TO_DEVELOP first, HOW_TO_TEST instead of the preview, no preview link, `Preview: None: verified locally as HOW_TO_TEST says`, and a stop when HOW_TO_TEST is missing |
| `implement-request-guides`, `implement-continue-guides` | The same with a person's request, and the continuation after a stop |
| `code-review-guides` | The review of a pull request in a listed repository: the whole `.agents/guides` folder is put back as it is on the base branch before any subagent reads or runs a file in it (first `git ls-tree -d origin/<base branch> .agents/guides` must print a line, else `Needs human`; then `git restore --source=origin/<base branch> --staged --worktree .agents/guides`, a failure is `Needs human`, not committed; every subagent reads the diff from the commits, `git diff origin/<base branch>...HEAD`; the pull request's copy is put back at the end, whatever the verdict, with `git restore --source=HEAD --staged --worktree .agents/guides`), HOW_TO_REVIEW for the four method subagents, verification without a preview as the base branch's HOW_TO_TEST says (the reply gave the note `verified locally as HOW_TO_TEST says`) |
| `code-review-guides-preview` | The same, but the reply gave a preview URL anyway: the prompt is byte-equal to `code-review-guides` (the URL is not used) |
| `fix-guides`, `fix-request-guides` | The fix prompt of a listed repository: HOW_TO_DEVELOP, verification without a preview, the stop, the Preview line |

The six stage-1 goldens in `golden/` are `elaborate.{en,hu}.guides-if.md` (the first elaboration cannot know the repository, so
while the list is not empty it always gets the conditional sentence), `review.{en,hu}.Bug.guides.md` (the description's
Repository line names a listed repository: the direct sentence) and `review.{en,hu}.Bug.guides-if.md` (the line cannot be read:
the conditional sentence). A description whose Repository line names another repository gets the old `review.{en,hu}.Bug.md`.

`implement-request` stays, with its M2 heading ("Answered by"). The `-continue` prompts are what the program posts after
a person's answer to a stop.

## The reply as one json block (`golden/`, `golden_execute/`, `golden_before_json/`)

Every prompt the program posts now asks Pixi to end its reply with one fenced `json` block, and the program reads the reply of
a prompt with the reader that prompt asked for. So all 16 stage-1 and 44 stage-2 goldens were regenerated from the program:
only the reply instructions and the reply templates changed, every other line is byte for byte as before, and the guide
goldens still equal the matching non-guide golden with the literal replacements. The spec package files differ from the goldens
exactly by `JSON_REPLY_REPLACEMENTS` in `test_mi_issue_forge_exec_prompts.py`, which `test_exec_golden_is_package_golden_with_d1`
applies to the package text; the spec repo's `tools/assemble.py` has not been brought up to this format.

`golden_before_json/` holds ten of the prompts as the program posted them before the switch (elaboration and description
review in both languages for one type, and the implement, review and fix prompts in both languages). They are the proof
that a reply to such a prompt is still read with the line reader: the tests read the reader off these bytes, not off a
setting. `.gitattributes` marks the folder `-text` like the other golden folders.

## The formats left the prompts (`golden/`, `golden_execute/`, `golden_inline_format/`)

The `json` formats of the five replies moved to the prompts repository (`templates/*/reply-*.md`, above). Each prompt now has one
paragraph that names its step's file, the code-review prompt a sentence that numbers the new findings, and the implement and
fix prompts the Preview rule (`{{preview_rule}}`) in place of the Preview line inside the format. All 16 stage-1 and 44 stage-2
goldens were regenerated from the program, and the 26 example contexts without an owner got `"github_owner": "mimukodik"` (every
prompt names the owner's prompts repository now). The goldens are byte copies of what the spec repo's assembler must produce
once it is brought up to this change; until then they are the program's own output, and the second, independent checks are
the package chain (`with_reply_format_file` in `test_mi_issue_forge_exec_prompts.py`) and the guide pairs.

`golden_inline_format/` holds ten of the prompts as the program posted them with the formats inside (the prompts of the
state before this change): they are the proof that such a prompt is still recognised, that everything read back from it is the
same as from the new one, and that a reply to it is still read.

Synthetic reply fixtures (terminal activity shape of `p4_session_final.json`, one `AgentActivityResponseContent`
with the reply body; each has a `_synthetic` key). The reply tests parse them with the values the matching
prompt would give. They are line replies, the format of a prompt posted before the json block; the json replies are built
in the test helpers and read by the json readers:

| Fixture | Replaced by |
| --- | --- |
| `s2_synthetic_reply_implement_pr.json` | the real terminal reply of an implement session (prototype check 11.6) |
| `s2_synthetic_reply_implement_needs_human.json` | the same, a `Needs human:` reply |
| `s2_synthetic_reply_review_changes.json` | the real reply of review 1 (`Changes requested`; prompt: no previous findings, `next_finding` 1) |
| `s2_synthetic_reply_review_approve.json` | the real reply of review 2 (`Approve`; prompt: previous finding F1, `next_finding` 3) |
| `s2_synthetic_reply_fix.json` | the real reply of a fix session (prompt: finding F1, no request) |
| `s2_synthetic_reply_truncated.json` | a real reply that Porta cut at 50 000 characters (shortened here) |


## Stage 2: GitHub

Real GitHub payloads were captured on 2026-10-20 with read-only `GET` calls (`gh api`) on the `mimukodik`
repositories. They are byte copies of the answers. Only the file name changed (`s2_gh_` prefix). No fixture
contains a token or a secret. The shared `.gitattributes` does not need a rule for them.

The `s2_gh_checks_*` files are kept as evidence only: the client no longer reads check runs (a fine-grained
token has no Checks permission, BER-980 option A), and every one of their 110 check runs comes from the
`github-actions` app (a test asserts that), which is why the `s2_gh_runs_*` workflow runs carry the same signal.

| Fixture | Real source (capture file) | Used for |
| --- | --- | --- |
| `s2_gh_pr_mibolt424_open_draft.json` | `pr_mibolt424_open_draft.json` | An open draft PR, `mergeable: true`, 90 + 2 lines in 4 files; the head of the derived happy path |
| `s2_gh_files_mibolt424.json` | `files_mibolt424_open_draft.json` | Real `db/changelog` paths (no tool fixes that name: `no_forbidden_path` passes) |
| `s2_gh_checks_mibolt424.json` | `checks_mibolt424_open_draft.json` | Evidence only: 19 check runs, all `success` or `skipped`, all from the `github-actions` app |
| `s2_gh_pr_mibolt420_merged.json` | `pr_mibolt420_merged.json` | Merged, `## Rollout` in the body, 568 + 44 = 612 lines in 16 files, `merged_by` a person |
| `s2_gh_files_mibolt420.json` | `files_mibolt420_merged.json` | `.agents/**`, `.github/**` and `deploy/**` paths (only `.github/**` is forbidden) |
| `s2_gh_checks_mibolt420.json` | `checks_mibolt420_merged.json` | Evidence only: 20 check runs |
| `s2_gh_pr_mibolt423_closed_unmerged.json` | `pr_mibolt423_closed_unmerged.json` | Closed, not merged (a draft that was closed) |
| `s2_gh_files_mibolt423.json` | `files_mibolt423_closed_unmerged.json` | An empty file list (`[]`) |
| `s2_gh_pr_berek235_merged.json` | `pr_berek235_merged_nochecks.json` | Merged, `## Rollout`, no check runs at all |
| `s2_gh_files_berek235.json` | `files_berek235_merged_nochecks.json` | One file, `apps/berek/values.yaml` |
| `s2_gh_checks_berek235.json` | `checks_berek235_merged_nochecks.json` | Evidence only: `{"total_count":0,"check_runs":[]}` (0 check runs) |
| `s2_gh_pr_overlay92_merged.json` | `pr_overlay92_merged.json` | Merged, one `tests` run, 14 + 14 lines in 14 files |
| `s2_gh_files_overlay92.json` | `files_overlay92_merged.json` | Prompt, golden and test paths under `workflows/` (not restricted: `no_forbidden_path` passes) |
| `s2_gh_checks_overlay92.json` | `checks_overlay92_merged.json` | Evidence only: one check run, `success` |
| `s2_gh_pr_porta206_merged.json` | `pr_porta206_merged.json` | Base `deploy`, the default branch of porta |
| `s2_gh_files_porta206.json` | `files_porta206_merged.json` | Two Rust files under `services/api-rs/` |
| `s2_gh_checks_porta206.json` | `checks_porta206_merged.json` | Evidence only: 22 check runs |
| `s2_gh_repo_porta.json` | `repo_porta.json` | `default_branch: "deploy"` |
| `s2_gh_repo_mibolt.json` | `repo_mibolt.json` | `default_branch: "main"` |
| `s2_gh_pr_agentnative264_merged.json` | `pr_agentnative264_merged.json` | Merged, 185 + 6 lines in 5 files |
| `s2_gh_files_agentnative264.json` | `files_agentnative264_merged.json` | Files without a forbidden path |
| `s2_gh_checks_agentnative264.json` | `checks_agentnative264_merged.json` | Evidence only: 48 check runs, many `skipped` |
| `s2_gh_pr_agentnative265_merged.json` | `pr_agentnative265_merged.json` | Merged, 503 + 40 lines in 24 files: the owner's size example (BER-985, D-75). The name says merged, because that is what GitHub returned |
| `s2_gh_files_agentnative265.json` | `files_agentnative265_merged.json` | The 24 files of #265 with their patches: 11 product files (52 lines) and 13 test files (491 lines) |
| `s2_gh_runs_mibolt424.json` | `runs_mibolt424.json` | GitHub Actions runs of f364e44 (mi-bolt#424, the happy-path head): 3 runs (Preview Deployment, Candidate Build, CI), all `success` |
| `s2_gh_runs_mibolt420.json` | `runs_mibolt420.json` | 4 runs of e5b99d9 (#420); Preview Label and Preview Deployment are workflow-level `skipped` (all jobs' `if` false) |
| `s2_gh_runs_mibolt423.json` | `runs_mibolt423.json` | 9 runs of 8b47bd1 (#423, closed): Preview Deployment x6 (4 `success`, 2 `skipped`), Preview Label, CI, Candidate Build. Duplicates of one workflow on one SHA, and the paging source |
| `s2_gh_runs_agentnative264.json` | `runs_agentnative264.json` | 6 runs of 539fe3d (#264), all `success` (the 48 check runs are these 6 workflow runs); `plan-preview deploy` and `plan-preview teardown` share one `workflow_id`, so the gate counts 5 |
| `s2_gh_runs_berek235.json` | `runs_berek235.json` | `{"total_count":0,"workflow_runs":[]}`: 0 runs, the `ci` condition passes with the V13 reason |
| `s2_gh_runs_overlay92.json` | `runs_overlay92.json` | One run (`Tests`, `success`): the singular text |
| `s2_gh_runs_porta206.json` | `runs_porta206.json` | 2 runs; the CI run has `run_attempt` 2 (attempt 1 failed, the list shows only the latest attempt: a re-run is one entry) |
| `s2_gh_runs_mibolt355.json` | `runs_mibolt355_closed.json` | 5 runs of 5e74b7f (mi-bolt#355, closed): newer CI #207 `cancelled` and Candidate Build #38 `failure` after older successes #176 and #15 on the same SHA. Found by scanning `actions/runs?status=failure&event=pull_request&per_page=30` of mi-bolt, porta and agent-native; the only SHA with several runs of one workflow including a failure. No PR capture |
| `s2_gh_status_mibolt424.json` | `status_mibolt424_open_draft.json` | The combined status: `pending`, 0 entries. It documents why the client never reads it (a test asserts that) |

A merged PR has `mergeable: null` in these captures (GitHub stops computing it), so the gate tests that need
a mergeable PR use the derived files below.

### Derived fixtures

A derived fixture is an instruction file, not a payload. `_derived_from` names the fixture it starts from (a real
one or another derived one), `_changed` says in words what it changes, and the other keys are applied by
`derive()` in `_mi_issue_forge_github_fakes.py` (`patch`, `copy_keys_from`, `runs_patch`, `rename`, `strip`,
`repeat`, `slice`; the order and meaning are in its docstring).

| Fixture | Derived from | What changed |
| --- | --- | --- |
| `s2_derived_pr_open_ready.json` | `s2_gh_pr_mibolt424_open_draft.json` | `draft` false, `mergeable` true, `mergeable_state` clean, `head.ref` `greg/ber-1-halloween-demo-seed` (it carries a test identifier). The base of the happy path |
| `s2_derived_pr_mergeable_null.json` | `s2_derived_pr_open_ready.json` | `mergeable` null, `mergeable_state` unknown |
| `s2_derived_pr_open_rollout.json` | `s2_derived_pr_open_ready.json` | `body` copied from the real mibolt420 PR (`## Rollout`) |
| `s2_derived_pr_open_too_many_files.json` | `s2_gh_pr_overlay92_merged.json` | Open, not merged, not draft, mergeable, `changed_files` 21 |
| `s2_derived_pr_base_mismatch.json` | `s2_derived_pr_open_ready.json` | `base.ref` `release` |
| `s2_derived_pr_head_moved.json` | `s2_derived_pr_open_ready.json` | `head.sha` is another commit |
| `s2_derived_runs_in_progress.json` | `s2_gh_runs_mibolt424.json` | The run `CI` (id 38742278167) is `in_progress`, conclusion null |
| `s2_derived_runs_failed.json` | `s2_gh_runs_mibolt424.json` | The run `CI` concluded `failure` |
| `s2_derived_runs_newer_success.json` | `s2_gh_runs_mibolt355.json` | The older CI #176 and Candidate Build #15 concluded `failure`, the newer CI #207 and Candidate Build #38 `success`: an older failure must not block a newer success |
| `s2_derived_runs_queued_newest.json` | `s2_gh_runs_mibolt423.json` | The newest Preview Deployment run (#9) is `queued`, conclusion null; the older runs stay |
| `s2_derived_runs_mibolt423_page1.json` | `s2_gh_runs_mibolt423.json` | The first 5 of the 9 runs, `total_count` still 9 |
| `s2_derived_runs_mibolt423_page2.json` | `s2_gh_runs_mibolt423.json` | Runs 5 to 8 (4 runs) |
| `s2_derived_files_clean.json` | `s2_gh_files_mibolt424.json` | The two `db/changelog` paths renamed to `.../resources/seed/...`; the spec file renamed to a plain source file (BER-985, D-75: no test path), same 4 files and 92 lines |
| `s2_derived_files_forbidden.json` | `s2_derived_files_clean.json` | The first path renamed to `.github/workflows/ci.yml` |
| `s2_derived_files_multipage_page1.json` | `s2_gh_files_mibolt420.json` | `patch` removed, the 16 files repeated to 112 entries, entries 0 to 99 (a full page) |
| `s2_derived_files_multipage_page2.json` | `s2_gh_files_mibolt420.json` | The same 112 entries, entries 100 to 111 (a short last page) |

### Synthetic fixtures (GitHub)

Each has a `_synthetic` key that says which real capture replaces it. The shapes are the ones GitHub documents
for `PUT /repos/{owner}/{repo}/pulls/{n}/merge`; no real merge has been made yet (probe 11.3 is for that).

| Fixture | Replaced by |
| --- | --- |
| `s2_synthetic_merge_ok.json` | the real 200 answer of probe 11.3 (`{"sha", "merged": true, "message"}`) |
| `s2_synthetic_merge_405.json` | a real 405 answer ("Pull Request is not mergeable"), if probe 11.3 sees one |
| `s2_synthetic_merge_409.json` | a real 409 answer ("Head branch was modified"), if probe 11.3 sees one |


### Stage 2: a recorded comparison (BER-985)

One fixture, `s2_gh_compare_agentnative_02570dca.json`: the real answer of `GET /repos/mimukodik/agent-native/compare/02570dcad9f7e2d5a474b430caaa03c602a0fbb6...main`,
captured on 2026-10-21 with a read-only `gh api` call. It drops `commits`, `base_commit`, `merge_base_commit` and the `patch` of every file. It
shows the real shape of the answer (status `ahead`, 25 files) to `GitHubClient.compare`, whose parser the merge gate's vouching uses.

### Stage 2: the program's merge queue (BER-985, D-90)

No fixture file: the data of the program's own queue is synthetic and built in code, because it describes what GitHub does after
`update-branch` (a merge commit, three comparisons), which the read-only captures above cannot show. `simulate_update` in
`_mi_issue_forge_github_fakes.py` writes it into a `GhStore` for a pull request that is already in the store: the merge commit
(its parents are the reviewed head and a base commit), whether that base commit is in the base branch (`on_base`), and the three
comparisons the update check reads (`compares`: reviewed...new head, reviewed...base commit, base commit...reviewed), with blob
shas made from the file names. The pull request's head becomes the new commit and has no workflow runs until the test sets them.
Each keyword turns one thing into what an evil or odd merge looks like: `extra_file`, `other_bytes`, `left_out`, `reverted`,
`on_base=False`, `parents="one" | "three" | "swapped"`, `reviewed_in_head=False`, `cut=True`. `GhStore.allow_update`,
`update_response` and `update_calls` do for `update-branch` what `allow_merge` does for the merge call; `vouch_fail`
makes one of the three reads answer 503.

## Stage 2: Linear

Real Linear `IssueHistory` payloads were captured on 2026-10-20 with read-only queries (`issue { history }`).
They are the captures with the stage-1 README rule applied: `title` and `description` are `"<title>"` and
`"<description>"`, and the display names of people are role names (`"PR Author"` for the person whose own
move into In Review was the Linear GitHub automation, `"Teammate"` for any other person, `"Program App"`
for the program's app). Every id, timestamp, `actor` / `botActor` shape, state and label id is unchanged.
The `exec_logic` tests read them through `real_history()` (the same mapping as `LinearClient.issue_history`)
and build a stage-2 run around the real entries.

| Fixture | Real source (capture file) | Used for |
| --- | --- | --- |
| `s2_history_BER-973.json` | `linear/history_BER-973.json` | 2026-10-19 18:52:23 Triage to In Review by a person (the PR author, through the Linear GitHub automation): not a takeover (probe 11.5). 19:25:24 In Review back to Triage by a person: a takeover (D-5) |
| `s2_history_MIM-486.json` | `linear/history_MIM-486.json` | 2026-10-07 18:49:02 In Progress to In Review with `actor: null` and `botActor {type: integration, subType: github}`: not a takeover. Then Done by a person (a takeover) |
| `s2_history_MIM-505.json` | `linear/history_MIM-505.json` | 2026-10-14 14:41:22 In Progress to In Review by the PR author: not a takeover |
| `s2_history_BER-978.json` | `linear/history_BER-978.json` | A real stage-1 finish: the program, Pixi and a person on the stage-1 labels, ending with `pixi-awaiting-approval` in Triage. The D-2 base: approved into Todo with `pixi-execute`, the label left on |
| `s2_history_MIM-538.json` | `linear/history_MIM-538.json` | The issue stays In Review after the merge (no Done): E20 decides from the pull request, not from the status |


Synthetic (each has a `_synthetic` key that says which real capture replaces it):

| Fixture | Replaced by | Used for |
| --- | --- | --- |
| `s2_synthetic_labels.json` | the real Labels query answer after setup step S1 (the nine stage-2 workspace labels) | the stage-2 label ids of the fakes (`FakeLinear.labels` returns them when a store sets `exec_labels_present`); the ids are readable placeholders, the shape is `baseline_labels.json`'s |
| `s2_synthetic_webhook_state_in_review.json` | the real body of the Linear GitHub automation moving an issue to In Review (check 11.5 / 11.6) | the stage-2 webhook tests: a state change into a started type by a person (the PR author, as in BER-973) does not interrupt |
