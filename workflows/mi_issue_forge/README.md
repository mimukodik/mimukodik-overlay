# mi-issue-forge

`mi_issue_forge` takes an issue from the tracker's Triage to merged pull
requests: plan → automatic plan check → human plan approval → implementation →
pull requests → CI → automatic code review → risk tiering → (human code review)
→ merge commit → done. People work only in the tracker; every message, label
and status goes back there. GitHub only receives branches, pull requests, CI
and the merge — nobody comments on GitHub.

A visual walkthrough in Hungarian is in `docs/`: [`flow.html`](docs/flow.html)
(flow diagram, label table, risk tiers and settings),
[`prompts.html`](docs/prompts.html) (every prompt in English with a Hungarian
translation) and [`story.html`](docs/story.html) (one issue from Triage to
Done: every prompt, answer and comment). Open them in a browser. The last two
are generated from the golden test files:

```bash
python workflows/mi_issue_forge/docs/build_docs.py   # after UPDATE_GOLDEN=1
```

The Hungarian texts live in `docs/hu.json` (one entry per English paragraph of
the golden files), `docs/prompts-meta.json` and `docs/story-captions.json`; the
docs test fails when a page is stale, a paragraph has no translation, or a
translation or caption is no longer used. `flow.html` is written by hand; the
two generated pages take their styles from it.

Changing the workflow: follow [`AGENTS.md`](AGENTS.md). Every prompt change
(any text an agent receives: `prompts.py`, `anthropic_texts.py`, the repair
prompt, every message sent to an agent) is reviewed by at least two models
from two different vendors, neither of them the model that wrote it, and the
pull request lists the reviewers and how each finding was handled.

The agent is Pixi: every agent turn of the workflow runs as Pixi, the agent
of every Berek sandbox, and the workflow only gives it the task of the role
(planner, re-planner, plan checker, implementer, CI fixer, reviewer, security
fixer, change-request fixer, conflict fixer, risk classifier).
The engine is tracker-neutral. Linear is the first adapter.

**Agent turns.** Each task starts in a new sandbox (a thread key nobody used
before) with one self-contained prompt, and ends with one JSON block. The
workflow validates it strictly (`schemas.py`, pydantic, no unknown fields) and
against the turn's context: only the repositories it was given, and exactly one
response per objection, request or finding id (`O1`, `H1`, `R1`, `S1`, `K1`). An
invalid answer gets one repair turn in the same sandbox; its prompt lists the
errors and quotes the previous answer, and the repair message for an id error,
or for a schema error in a re-plan answer's JSON object, also lists the round's
valid ids, so
the repair also works when the runtime had to replace a cleaned-up sandbox. A
turn the model provider stopped (429, 5xx, overload, a dropped model stream, a
model-API timeout) waits and then goes on in the same sandbox and thread with
a short continue message: until the reset the error gives (at least 30
seconds), or, without one, 30 seconds doubling, at most 15 minutes in total
for the turn with its retry and repair; a wait is cut to what is left of
those 15 minutes. A reset beyond what is left, or an
error that outlasts the 15 minutes, asks a person (`pixi-needs-human`, with
the reset time when the error gave one); see [Model provider
limit](#model-provider-limit). A person's stop can also continue in the same
sandbox when it still exists; see [Stop](#stop-pixi-stop-and-pixi-skip). Any
other failed turn, also one that left no
detail (the sandbox did not start, the session was lost), is retried once in a
new sandbox. After that,
`pixi-needs-human`, and the step starts again in a new sandbox with its prompt
built again: the issue as last read and the comments people wrote meanwhile,
so guidance written for the help request reaches it (the risk classifier is the exception: an answer that is still invalid
means high risk, see Risk below). The issue carries `pixi-working` for the
whole run, from the start (right after **In Progress**) to the end, also while
it waits for CI, GitHub or a slot, except while a person is asked: when a
human-gate label is out (`pixi-plan-ready`, `pixi-review-ready`,
`pixi-needs-input`, `pixi-needs-human`) or a comment request waits, the label
comes off, and it goes back on when the run goes on after the person's
reaction (see
[Labels](#labels)). The slot is renewed before a turn, so a lost slot (the
issue waits for one) or a failing slot store (it waits for a person) is
handled before the turn starts. What happened on
GitHub is read from GitHub, not taken from the agent: the branch head before
and after the turn, the commits in between, and CI per check. A push the agent
reports but GitHub does not show goes to a person. Prompts and tracker comments are in English;
only the `docs/` pages are Hungarian.

**Skills and system prompt.** The forge can switch skills off for its agent
turns and give the turns their own system prompt files. When
`MI_ISSUE_FORGE_SKILLS_OFF` or `MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS` is set,
every agent turn carries a `sandbox_config` argument (porta): `skill_overrides`
with each listed skill set to `off`, `skill_overrides_mode`
(`MI_ISSUE_FORGE_SKILLS_MODE`) and `system_prompt_paths`. Without them no
`sandbox_config` is sent and the turns run like any other session.

- api-rs applies it when it creates the turn's sandbox (each task starts in a
  new sandbox; a repair, a continue turn and a restart after a stop whose
  sandbox still exists run in the sandbox it already has, with the same
  settings). A turn with these settings never gets a sandbox
  from the warm pool, so it starts a little slower.
- Skills are switched off with every harness. Claude Code
  (`MI_ISSUE_FORGE_HARNESS=claudecode`) reads them from its `skillOverrides`.
  With another harness, the default `codex` included, api-rs passes the names
  to the sandbox (`CENTAUR_SKILLS_OFF`, porta), which leaves those skill
  folders out of the places the harness reads skills from (the workspace's and
  the home folder's `.agents/skills`, and Codex's own `skills` folder). A name
  must be the skill's folder name. Skills built into the Codex binary are not
  covered.
- `merge` (the default) adds the forge's `off` entries to the deployment's own
  skill overrides. `replace` drops the deployment's skill overrides for these
  turns and keeps only the forge's entries, so a skill the deployment switched
  off or limited is fully on again. A skill the forge does not list keeps the
  deployment's setting with `merge` (it may be off there) and is available
  with `replace`. With another harness a skill is only on or off: `merge`
  adds the forge's names to a `CENTAUR_SKILLS_OFF` the deployment sets, and
  `replace` keeps only the forge's names.
- The system prompt files replace the sandbox's whole system prompt (its base
  prompt and the home overlay); a persona prompt and, without observability
  access, the observability notice are still appended. This works
  with every harness. A missing or empty file fails the sandbox start, so
  every turn fails and asks a person.

On Berek the forge turns run with these skills off: `berek-delivery`,
`docmost-authoring`, `docmost-design`, `execution-retro`, `issue-to-records`
and the nine `mibolt-*` skills (`mibolt-admin-frontend`,
`mibolt-backend-code-standards`, `mibolt-commerce-backend`,
`mibolt-cross-package-changes`, `mibolt-frontend-code-standards`,
`mibolt-project-map`, `mibolt-shop-frontend`, `mibolt-verification`,
`mibolt-workspace-ops`); `portal-delivery` stays on, and the forge prompt still
points to it for dhammaorg repositories. These values belong to the Berek
deployment's environment, not to this repository; the code's default switches
nothing off. The turns run with `services/sandbox/SYSTEM_PROMPT.forge.md`: the
main system prompt (`services/sandbox/SYSTEM_PROMPT.md`) with exactly six
replacements that take out or reword every pointer to `berek-delivery` (the
delivery procedure, its efficient-execution policy and its `ci-wait`
script). `tests/test_system_prompt_forge.py` lists the six replacements and
fails when the main prompt changes without the forge prompt, or when the
forge prompt names `berek-delivery`.

**Repository instructions.** Claude Code in the sandbox loads the `AGENTS.md`
files beside `CLAUDE.md` through its built-in agents-md plugin, so a forge turn
on the Claude Code harness runs with those `AGENTS.md` instructions in effect.
The plugin is switched on in the Berek Helm values, in
the `pluginConfigs` entry of `CLAUDE_CONFIG_OVERLAY` in
`apps/berek/values.yaml`: the built-in `cc-plugin-agents-md` plugin with
`instructionFiles` set to `claude-md-and-agents-md`. Claude Code reads plugin
options only from user settings, and the merged `~/.claude/settings.json` is
the user settings.

## Flow

Every Linear comment is measured as a whole in UTF-16 code units. Linear's
100,000-character limit has an undocumented unit, so the forge uses a 1,000
unit margin and sends bodies of at most 99,000 units unchanged. Longer bodies
are uploaded in full as UTF-8 text to private Linear storage. The issue shows
the original title with a running file number, says the text is too large, and
links to the file. For example, `📝 **Plan** (file 3)` links to the complete plan.
The downloaded name includes the issue key, number, a short ASCII title and UTC
upload time, for example `MIM-555-file-3-plan-20261101T1405Z.txt`. The number
counts earlier file notices posted by the forge on that issue. When reading
comments, the forge downloads marked files only from its own key and caches
each download by comment ID for the process.
If the upload fails, the adapter raises an error and does not post a partial
comment; the normal retry and help handling applies.

```mermaid
flowchart LR
  A[Comment the forge posts] --> B{At most 99000 UTF-16 units?}
  B -- yes --> C[Post the complete comment]
  B -- no --> D[Upload the complete text file]
  D -- success --> E[Post the file link and marker]
  D -- failure --> F[Raise an error]
  E --> G[Open the file in Linear or read it with authentication]
```

```mermaid
flowchart TD
  T[Issue enters exact configured Triage name<br/>without pixi-skip] --> G[Grace period,<br/>10 minutes]
  G --> C{Same Triage entry<br/>and no pixi-skip added<br/>by a person?}
  C -- no --> X[The run ends silently]
  C -- yes --> SL{First in the queue and<br/>a free regular slot?<br/>pixi-priority: also the extra slot<br/>or one given way at a step boundary}
  SL -- "no: waits untouched in Triage,<br/>waits for its bell" --> C
  SL -- yes --> S[Old labels removed, In Progress,<br/>start comment, cleanup of earlier runs]
  S --> P[Planner writes a plan]
  P --> PC{Plan check passes?}
  PC -- "fails, rounds left" --> RP[Re-planner answers the objections]
  RP --> PC
  PC -- "passes, or failed in every round" --> G1[/Gate 1: a person decides on the plan/]
  G1 -- pixi-plan-changes --> GC{Gate limit reached?}
  GC -- "no: comment requests changes" --> RQ[Re-planner applies every request]
  GC -- yes --> GS[Run closes with pixi-needs-human;<br/>open a follow-up issue]
  RES[A stopped run resumes at the limit,<br/>the limit comment is already posted] -- "closes again, the comment is not repeated" --> GS
  RQ --> PC
  G1 -- pixi-plan-approved --> I[Implementer pushes the branch<br/>of every repository, in one turn]
  I --> PR[Workflow opens the pull requests]
  PR --> L[CI and review loop]
  L -- every PR merged by hand --> D
  L --> R[Risk decision]
  R -- "every PR merged by hand meanwhile" --> D
  R -- "low, auto merge on, nothing rules it out" --> M[Merge]
  R -- otherwise --> G2[/Gate 2: a person reviews the pull requests/]
  G2 -- pixi-review-approved --> M
  G2 -- "pixi-review-changes, the fixer pushed" --> L
  G2 -- "pixi-review-changes, the fixer only answered" --> G2
  G2 -- "pixi-review-changes, every PR merged by hand:<br/>the changes are not made" --> D
  M -- "pixi-human-review added before an auto merge" --> G2
  M -- "a new head: branch update, conflict fix or push" --> L
  M -- every PR merged --> D[Labels, summary comment, status Done]
```

The diagram is the whole issue flow; the table below says what each phase
does. The two parallelograms are the decision gates where a person acts (see
[When Pixi waits for you](#when-pixi-waits-for-you)). Any phase can also stop
at a question (`pixi-needs-input`), a help request (`pixi-needs-human`), a
comment request or a stop (`pixi-stop`, `pixi-skip`), and wait for a slot before it goes on after a
person's step (see [Concurrency limit](#concurrency-limit)); those stops are
left out of the diagram, except a stopped run that resumes at the plan gate
limit, which is drawn. The CI and review loop
and the merge have their own diagrams below the table.

| Phase | Who | What happens |
|---|---|---|
| Start | ingress | Triage here means the exact `MI_ISSUE_FORGE_STATUS_TRIAGE` name, including during start, slot waiting and resume checks. Another state of kind `triage` does not qualify. An issue that never started enters Triage without `pixi-skip` → one run starts. A started issue cannot return to Triage; its previous status is restored with a comment. |
| Grace | workflow | Waits 10 minutes, re-reads the issue. Still in Triage (the same Triage entry) and no `pixi-skip` → takes a regular slot (see [Concurrency limit](#concurrency-limit); without a free one the issue stays untouched in Triage, without a label or comment, and the oldest waiting issue starts first), then removes the `pixi-*` labels an earlier run left (all except `pixi-skip`, `pixi-human-review` and `pixi-priority`, which stay), status **In Progress**, posts the start comment with its run marker, then cleans up after earlier runs: closes the PRs they left open (and deletes those PRs' branches) and deletes the branches they pushed without ever opening a PR (only this issue's `mi-issue-forge/<issue-key>-` branches, never the run's own; see [Cleanup of an earlier run](#cleanup-of-an-earlier-run)); otherwise the run ends silently. |
| Plan | agent | Planner (read-only; gets the issue, the people's comments and the attachment list) picks the repositories and writes a plan; a separate plan checker judges it (the workflow recomputes the verdict from the objections' severities). A planner that asks a question, finds the issue not actionable, or names a repository the workflow cannot reach → a question with `pixi-needs-input`, then the planner runs again with the answers. A failed check sends the previous plan and every objection of the round with its severity to the re-planner, which answers each one; a minor is optional and may be answered `no_change_needed` with a reason. The new plan is checked again. The new plan is a complete replacement that reads on its own without the previous plan; what changed is described only in `responses` when the round has objections or requests. After `MI_ISSUE_FORGE_PLAN_MAX_ROUNDS` (default 2) failed rounds the plan goes to people with `pixi-plan-check-failed`; the check count resets after each Gate 1 answer below the gate limit. The plan says in `ui` whether the change touches the UI (`interaction`: people use it, needs a video; `static`: only looks different, screenshots are enough) and whether a "before" recording is needed: yes when an existing element changes (for example a form), no for a new element (for example a new menu item); the plan comment shows it under **UI**. See [UI changes](#ui-changes). |
| Gate 1 | human | `pixi-plan-approved`, or `pixi-plan-changes` + comment: below the gate limit the re-planner must apply every request, and the new plan is checked again. Without a comment the workflow asks for one and waits for it. At `MI_ISSUE_FORGE_PLAN_MAX_GATES` (default 3), changes close the run with `pixi-needs-human` and ask for a new follow-up issue. When both labels are on the issue, `pixi-plan-changes` wins. |
| Implement | agent | One turn that covers every repository of the plan. Input: the approved plan (the contract), plus the issue description, the people's comments and the attachment list as context. Pushes branch `mi-issue-forge/<issue-key>-<run>`: the key in lower case and the first 8 letters and digits of the run's task id, in lower case, for example `mi-issue-forge/eng-123-0190a1b2` (one branch per run); never opens PRs. When no branch moved in any repository → `pixi-needs-human` ("Implementation found nothing to change in any repository."). For a UI change the browser test is mandatory and the implementer makes the recordings (the "before" one before the fix); see [UI changes](#ui-changes). |
| Pull requests | workflow | Opens one PR, through the GitHub API, for every repository whose branch moved; title `<KEY>: <title>`, body with the plan summary, a "Notes for the reviewer" section (when there is anything to note: every note of the plan check round that accepted the plan, and every deviation the implementer reported in any of its rounds, also in a round that changed nothing and was run again after a help request), the issue link, `Refs <KEY>` and the line "Opened by Pixi (mi-issue-forge). Discussion and approvals happen on the tracker issue, not on this pull request." The description is written once, when the PR opens: notes found later are only in the Gate 2 comment, which also lists what later rounds changed ("Changed later by …"). Deviations reported by the CI fixer, the security fixer or the change-request fixer are not notes. An open PR that already exists for the branch is reused. |
| CI | workflow | A bell on the issue and head wakes on the forge receiver's CI rings; the first finished read counts. While CI runs, Pixi reads again at least hourly; an empty result is watched for 10 minutes with repeated reads. Pull requests are waited for one after another. Red → one CI-fix turn covering every red PR (max 3 in a row) → `pixi-needs-human`. Flaky or infrastructure failures can be re-run once per head without counting a fix attempt. A fixer that pushes nothing when no re-run applies asks a person. No checks after 10 minutes means no CI; the CI comment says so and the risk level does not change. |
| Review | agent | Each turn starts with a fresh CI read of every open PR head (a failed read asks a person like any step), and the prompt shows the implementer's reported checks and those CI results as evidence to check. The CI results include check runs and commit statuses; an empty list of checks or CI results renders as `- none`. One turn: Claude Code's `/code-review` at high level with `--fix` (subagents find, the reviewer fixes, commits and pushes), then `/security-review`; the texts are Anthropic's, with our frame. The prompt asks for about max(2, min(8, ⌈changed lines / 150⌉)) finder subagents per pull request, and never more than 3 subagents at the same time (start at most 3, wait for them, then the next batch). The answer lists every finder subagent of the code review with its result (`findings`, `no_findings` or `not_reported`); an empty list or a finder named twice makes the answer invalid too; a finder that did not report (for example one still running in the background) makes the answer invalid, so the repair turn in the same sandbox collects the missing result, and that round does not count as a finished review. The reviewer's own push → CI again. Commits during the review turn that are not the reviewer's own → a 🔁 comment, CI, and the review runs again on the new state (a PR also merged by hand in the meantime gets only the ℹ️ comment); a push counts as the reviewer's own only when it reported the push, GitHub's head is the head it reported, and the committer of every new commit is `MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL`. A CI fix after the review's push → the review runs again as well. Every round of a review turn counts, also one that ended blocked: its push and its skipped findings. A review round that runs anyway (after a security fix, a CI fix or a foreign push) gets the earlier skipped findings of its repositories (K1, K2, …) and answers each as `fixed` or `still_present`; `fixed` closes it. Each PR's reviewed head is the one the review accepted. Security findings with confidence ≥ 8 → security fixer → CI → review again (max `MI_ISSUE_FORGE_SECURITY_FIX_MAX_ROUNDS`, default 2, then `pixi-needs-human`). |
| Risk | workflow + agent | Hard rules first (sensitive paths, size) force high. The classifier's low counts only with confidence ≥ 8 and a safe category for every changed file; otherwise medium. The level never goes down within a run. A non-cleanup finding skipped in any review round of the run (also in a round that ended blocked) rules out auto-merge until a later review round, which is asked about it, reports it fixed; an agent-resolved merge conflict rules it out as well, and so does a UI change whose browser test or recording is missing ("UI verification is missing: …"). When the classifier's answer still fails the check after its repair turn, the level is high (reason: the risk classifier gave no usable answer) and Gate 2 follows, without `pixi-needs-human` and without a new sandbox. A failure of the first turn (after its retry in a new sandbox), a failure of the repair turn and a model provider stop in either turn ask a person; after the label is removed the classifier runs again with the comments written since then. Labels `pixi-risk-low/medium/high`. |
| Gate 2 | human | Medium/high, shadow mode, `pixi-human-review`, a skipped correctness finding, an agent-resolved conflict, or a UI change whose browser test or recording is missing → `pixi-review-ready`; `pixi-review-approved`, or `pixi-review-changes` + comment (asked for when missing). |
| Merge | workflow | CI is re-checked on exactly the sha being merged (not green → the CI step runs again first), then the merge (`MI_ISSUE_FORGE_MERGE_METHOD`, by default a merge commit, history kept), and the PR's branch is deleted. Only the head the review accepted is merged; any other head on GitHub (a push after the review, during the risk turn or while Gate 2 waits) runs the whole loop again. Behind → the workflow updates the branch through the GitHub API (when GitHub refuses the update, the PR is handled as dirty); dirty → conflict fixer (max 3 tries, then `pixi-needs-human`); every new push runs the whole loop again: CI, review, risk and, when needed, Gate 2. Any new push drops an earlier approval. An unknown merge state is merged without waiting. After a 405, a fresh read routes obstacles and red CI to their rounds; a clean, blocked, draft or otherwise unfixable state asks for help with GitHub’s message. If the state remains unknown, up to 40 merge retries follow 15 seconds apart, each after a fresh read and CI check, then `pixi-needs-human`; a merge GitHub refuses because the head moved (409) runs the whole loop again. `pixi-human-review` added before an auto merge → a comment says so and the PRs not merged yet go to Gate 2; the Gate 2 comment lists the PRs already merged separately. |
| Done | workflow | Labels, summary comment, then status **Done** (last: a Done issue gets no resumed run, so a run stopped on the way finishes again and does not post the summary twice). When at least one PR went in through the workflow's low-risk auto merge, the issue gets `pixi-auto-merged`, 10% of those `pixi-sampled`. When the PRs did not all go in the same way, the comment says per PR how: auto merge, approved by a person, or merged outside the workflow (with the GitHub login of whoever merged it). When every PR was merged outside the workflow, the comment is also per PR; its footer is only `Risk: <level>.`, or there is no footer when no risk decision was made yet. |

Always: `pixi-stop` stops the run at once and `pixi-skip` before its next
step; removing the label lets it go on from there (see [Stop](#stop-pixi-stop-and-pixi-skip)).
Only a person's label stops it: an app's, or one whose author cannot be read,
gets a ⚠️ comment and the run goes on. During a run, Canceled ends it at the next check; other status changes are restored with a comment (see [Merge](#merge)). An agent question
adds `pixi-needs-input` and waits until a person removes the label; the
answer is read from the comments people wrote since the question; when the
label comes off without one, Pixi asks for a comment and puts the label back,
and waits there again. A technical failure is retried: a failed agent turn once in a new
sandbox (an invalid answer gets one repair turn in the same sandbox, and a
model provider error is waited out in the same sandbox, see [Model provider
limit](#model-provider-limit)), a Linear
or GitHub call is tried three times within the step (2 and 10 seconds apart). Then `pixi-needs-human`; after
the person removes the label the step runs again (which comments its next
turn sees is under [Help request](#help-request-pixi-needs-human)). When even that help request
cannot be posted (the tracker itself fails), the workflow waits
`MI_ISSUE_FORGE_FAILURE_RETRY_SECONDS` and tries the step again, without a
comment; a failed slot step is the exception, it always asks (see [Slot store
failure](#slot-store-failure)). The bot waits for people without a time limit
and without reminders; it only comments again when a change it saw does not
count (a gate label added or removed by a bot or an app, or a person changing one of the gate's own labels while
the gate's condition does not hold: "still waiting"), or when a person reacted
after the issue gave its slot up and no slot is free ("⏳ **Waiting for a free
slot.**"). A started issue moved to Triage is restored to its previous status,
with a comment explaining that rollback is unsupported. To start over, cancel
the issue and create a new one.

A PR merged by hand on GitHub, outside the workflow, drops out of the run: the
workflow re-reads every open PR before the CI wait, before and after the
review, before any fix turn (CI fix, security fix, requested changes), after
the risk decision and in the merge phase. When it finds a PR merged by hand it comments "ℹ️ … was merged
outside the workflow by @login …", and from then on the PR gets no CI wait,
review, fix, risk assessment or merge. The risk turn looks only at the PRs
still open. When no PR is left open, the run ends right there with **Done**,
without Gate 2; the final comment names every PR as merged outside the
workflow, without a footer if no risk decision was made yet. While Gate 2
waits the workflow does not read GitHub: a merge by hand is noticed after the
next label. If that label is `pixi-review-changes` and every PR is merged by
then, the changes are not made: the workflow comments "⚠️ The requested
changes were not made: every pull request was merged outside the workflow
while Gate 2 was waiting. Open a new issue for them.", removes
`pixi-review-changes` and ends with **Done**.

What to do after that ⚠️ comment:

1. Read the final comment: each PR merged by hand is listed as "merged
   outside the workflow by @login", and one Pixi had merged before (for
   example before a switch to human review) with how it was approved; the code
   is on the default branches.
2. Decide whether the change you asked for is still needed. Your
   `pixi-review-changes` comment is above the ⚠️ comment; between the two are
   the ℹ️ comments about the merges by hand the workflow noticed just then.
3. If the merged code must not stay, revert the PR on GitHub (the **Revert**
   button opens a revert PR); the workflow does not do this.
4. Open a new issue for the change, linking the old issue and the merged PRs,
   and put it in Triage (without `pixi-skip`). A new run starts for it.

Example: at Gate 2 of BER-1042 Ada adds `pixi-review-changes` with the comment
"Show the date as Delivery: <date>". Meanwhile Grace merged acme/shop-api#1
and acme/shop-web#2 on GitHub. The run posts the ⚠️ comment and ends with
**Done**. Ada keeps the merged code and opens BER-1043 "Show the delivery
estimate as Delivery: <date>" in Triage, linking BER-1042 and both PRs; Pixi
starts a new run for BER-1043.

The status names come from `MI_ISSUE_FORGE_STATUS_TRIAGE`,
`MI_ISSUE_FORGE_STATUS_IN_PROGRESS`, `MI_ISSUE_FORGE_STATUS_DONE` and
`MI_ISSUE_FORGE_STATUS_CANCELED`. All four are required and have no default: a
missing, empty or whitespace-only setting stops the run before it starts, with
an error that names the variable. The names in this guide refer to those
configured names; they are preserved exactly.

The workflow writes the configured **In Progress** name when it starts and the
configured **Done** name after the merge. Each write requires an exact team
state name. A missing name raises an error naming the team and the configured
name; another state of the same kind is never selected. Status checks use
the exact configured names too.

### CI and review loop

```mermaid
flowchart TD
  A[Re-read the open PRs;<br/>a PR merged by hand drops out] --> W[Wait for CI on every head: a bell on the issue and the head,<br/>the first finished read counts; only old Actions identities stay pending,<br/>at least one read an hour while CI runs]
  W --> Q{Any PR red?}
  Q -- no --> CC[CI comment; no checks after<br/>10 minutes means no CI]
  Q -- yes --> LIM{3 CI fixes in a row already?}
  LIM -- yes --> H1[pixi-needs-human:<br/>CI is still red after 3 fix attempts]
  H1 -- "a person removes the label, counter reset" --> A
  LIM -- no --> F[CI fixer: one turn for every red PR]
  F -- pushed --> A
  F -- "nothing pushed, every failure flaky,<br/>not re-run on this head yet" --> RS[Subscribe to issue and red head topics]
  RS --> RR[Failed jobs re-run once, comment]
  RR --> RW[Wait for issue or CI ring,<br/>or hourly fallback]
  RW --> A
  F -- "nothing pushed, any other case" --> H2[pixi-needs-human:<br/>I am stuck in step cifix]
  H2 -- a person removes the label --> A
  CC --> RV["Review turn: fresh CI read of every open PR head,<br/>/code-review high --fix, then /security-review"]
  RV --> FL{Did every finder report?}
  FL -- "no: not_reported" --> RP[One repair turn in the same sandbox:<br/>collect the missing result]
  RP --> FL2{Does the repaired answer<br/>list every finder's result?}
  FL2 -- "no" --> H4[pixi-needs-human: the answer<br/>failed the check twice]
  H4 -- "a person removes the label:<br/>a new review in a new sandbox" --> RV
  FL2 -- yes --> MV
  FL -- yes --> MV{Did a branch move during the turn?}
  MV -- no --> SF
  MV -- "yes, the reviewer's own push" --> CI1[CI loop for the new head]
  CI1 --> SF{Security findings with<br/>confidence 8 or more?}
  MV -- "yes, other commits" --> FP[Comment: the new commits did<br/>not come from the reviewer]
  FP --> CI2[CI loop for the new head]
  CI2 --> RV
  SF -- no --> AC{Heads still the ones<br/>the review accepted?}
  AC -- yes --> OUT[Reviewed heads recorded; risk next]
  AC -- "no, a CI fix pushed" --> RV
  SF -- yes --> SL{Security fix rounds used up?}
  SL -- yes --> H3[pixi-needs-human: the security review<br/>still finds vulnerabilities]
  H3 -- "a person removes the label, counter reset" --> RV
  SL -- no --> SX[Security fixer]
  SX -- pushed --> CI3[CI loop for the new head]
  CI3 --> RV
  SX -- nothing pushed --> RV
```

After a re-run the wait is woken at once by a change on the issue, by the
re-run's CI events, or by the hourly read, and a read that shows no GitHub
Actions run of the re-run yet counts as still running.

The upper half is the CI step (`ci_phase`), the lower half the review step
(`review_phase`); every "CI loop" box runs the upper half again. CI is read
for every open pull request; one CI-fix turn covers every red one. After 3 fix
turns in a row, or when the CI fixer pushed nothing without a flaky diagnosis
for every failure, a person is asked; after the label is removed the step
re-reads the pull requests and waits for CI again (after the limit with the
counter at 0). The review turn counts a push as the reviewer's own only when
it reported the push, GitHub's head is the head it reported, and every new
commit's committer is `MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL`; any other commit
gets the 🔁 comment, CI, and a new review. Security findings (confidence 8 or
more, high or medium) go to the security fixer, at most
`MI_ISSUE_FORGE_SECURITY_FIX_MAX_ROUNDS` times (default 2) before a person is
asked; after the fixer the review always runs again. The loop ends when the
review finds no such findings and the heads did not move since the review
accepted them; those heads are the only ones the merge takes.

### ENG-123's CI runs for 25 minutes

1. Pixi opens acme/shop-api#1 and waits; you do nothing.
2. CI finishes green at 10:25. The forge receiver rings, Pixi reads the checks at once
   and posts "🚦 **CI results**".
3. If that webhook is lost, Pixi reads CI again at the latest an hour after
   its last read.
4. If you push a new commit while CI runs, Pixi notices the new head at the
   next ring or hourly read and waits for CI on it.
5. If the repository has no checks, Pixi looks every minute and after 10
   minutes says there is no CI and goes on.


### Merge

```mermaid
flowchart TD
  S[Next PR not merged yet] --> CLD{Canceled? Other changes restored<br/>with a comment}
  CLD -- yes --> FIN[The run ends silently]
  CLD -- no --> HR{pixi-human-review added<br/>before an auto merge?}
  HR -- yes --> G2[Switched to human review, Gate 2]
  HR -- no --> RD[Read the PR]
  RD -- merged by hand --> NX[Next PR; after the last one, Done]
  RD --> HD{Head is the reviewed head?}
  HD -- no --> LP[Whole loop again: CI, review,<br/>risk, Gate 2 when needed]
  HD -- yes --> ST{Merge state}
  ST -- behind --> UB[Update branch through the GitHub API]
  UB -- updated --> LP
  UB -- refused --> CT
  ST -- dirty --> CT{3 conflict tries used?}
  CT -- yes --> H2[pixi-needs-human: Could not resolve conflicts]
  H2 --> RD
  CT -- no --> CF[Conflict fixer]
  CF -- pushed --> LP
  CF -- nothing pushed --> RD
  ST -- other --> CI{CI green on the reviewed sha?}
  CI -- no --> CL[CI loop]
  CL -- head moved --> LP
  CL -- same head --> RD
  CI -- yes --> BL{Blocked, draft or not mergeable?}
  BL -- yes --> HELP[pixi-needs-human: Cannot merge]
  HELP --> RD
  BL -- no --> RF{Previous merge refused?}
  RF -- no --> MG[Merge request]
  RF -- "yes, unknown and retries remain" --> WT[Wait 15 seconds, then retry]
  WT --> RD
  RF -- "yes, unknown and retry delay completed" --> MG
  RF -- "yes, clean or retries exhausted" --> HELP
  MG -- merged --> DB[The PR's branch is deleted]
  DB --> NX
  MG -- "409, the head moved" --> LP
  MG -- "405, refused" --> RD
  MG -- "merged false" --> HELP
```

The merge takes the pull requests one by one (`merge_phase`). Each check
starts with the stop labels (`pixi-stop`, `pixi-skip`: the run waits until
they come off) and, for an auto merge, `pixi-human-review`. Every
"pixi-needs-human" box waits until a person removes the label, then reads the
pull request again. "Whole loop again" drops an earlier `pixi-review-approved`
and goes back to CI, review and risk; Gate 2 follows when the new risk
decision needs a person. A pull request without CI ("this repo has no CI." in the CI comment)
counts as green here when it still has no checks.

During the merge window a forbidden status is restored to In Progress with a
Still merging comment listing the pull requests not merged yet. Canceled ends
the run at its next check. For example, if ENG-127 has two pull requests and
Done is set after the first merges, Pixi restores In Progress, names the second
pull request in its comment, and continues merging it.

### How a gate waits

```mermaid
flowchart TD
  O[Gate opens: its labels added,<br/>old decision labels removed,<br/>comment with a gate marker] --> SV[State saved with the open gate]
  SV --> B[New bell: subscribe to the issue's topic]
  B --> R[Read the issue]
  R --> GU{pixi-stop or pixi-skip added by a person,<br/>a newer run of the issue, or the issue closed?}
  GU -- "added by a person" --> SK[Stop comment, pixi-working off,<br/>slot freed; waits until the label<br/>comes off, then status decides]
  SK --> B
  GU -- newer run --> SU[The run ends silently]
  GU -- Canceled --> FI[Saved state deleted, the slot<br/>freed; the run ends silently]
  GU -- forbidden status --> RS[In Progress and comment]
  GU -- Triage on a started issue --> TR[Re-read, previous status and comment]
  RS --> GU
  TR --> GU
  GU -- no --> C{Gate condition holds?}
  C -- "comment gate: a new comment by a person" --> GO[The run goes on]
  C -- "label gate: label added or removed" --> HU{Did a person change the label?}
  HU -- yes --> GO
  HU -- "no, or cannot verify" --> UV[Label removed again or put back,<br/>comment, new gate marker]
  UV --> B
  C -- no --> LC{Did a person change one of the gate's labels<br/>since the last look?}
  LC -- yes --> SW[Still waiting comment,<br/>new gate marker]
  SW --> HS
  LC -- "no, or first look" --> HS[Slot at the gate: keep it after a reaction,<br/>or give it back; never taken back here]
  HS --> WT[Wait for the bell; while the gate holds a slot,<br/>at most until the slot is due back]
  WT -- "rang: label, status or comment change,<br/>or the slot is due back" --> B
```

Every stop that waits for a person works this way (`gate`): Gate 1 (`plan`),
Gate 2 (`review`), a question (`input`, opens when `pixi-needs-input` is
removed), a help request (`human`, opens when `pixi-needs-human` is removed)
and a comment request (`comment`, opens at a person's new comment). A decision
gate (Gate 1, Gate 2) first removes its old decision labels, so only a label
added for this gate counts. There is no time limit and no reminder. "A newer
run" is a newer run marker on the issue, or a later run of the issue holding
its slot; that run ends silently. Canceled ends the
run silently too: no comment, the saved state is deleted, the slot freed, and
the labels stay as they are. Every label, status and comment change rings the
issue bell, so the gate reads the issue and decides again. Only the decision
takes a slot back. What the person does at each one is in [When Pixi waits for
you](#when-pixi-waits-for-you).

**ENG-123 waits at Gate 1**

1. You see the Gate 1 comment with the plan.
2. You write "Does the estimate need the customer's time zone?" Pixi wakes
   at once, reads the issue, finds no decision, posts nothing and waits again.
   If it still holds a slot, the 10 minutes start again from your comment.
   If instead you remove `pixi-plan-ready` without deciding, Pixi posts
   "⏳ Still waiting for your decision (I saw a label change, but the condition is not met)."
   along with the decision labels it awaits, once and waits again.
3. You add `pixi-plan-approved`: the forge receiver rings, Pixi reads the issue at
   once and goes on.
4. Nothing else wakes the gate on a timer: if no one acts, it waits.

## UI changes

The after recording follows the before state, always marked `after`: repeat
an implementer's own before recording; record the steps shown by the issue's
video (or its described steps if the video cannot be watched); without a
before recording, record the new or changed UI.

The planner says in the plan's `ui` whether the change touches the UI, which
`kind` it is and whether a "before" recording is needed. When it touches the
UI:

- The implementer's browser test is mandatory: it opens the changed UI in a
  browser and checks the acceptance criteria there (the sandbox has the
  `ux-verification` skill).
- An interaction (people click, type or navigate) needs a video
  (`chrome-video-recorder` MCP or the `chrome-devtools-screencast` skill);
  screenshots may be added next to the video. A static change (it only looks
  different) needs screenshots.
- The implementer makes both recordings: the "before" one before it changes
  anything (only for a changed existing element), the "after" one when the
  fix works. A video already in the issue (an attachment with a video file
  name, or a link to a video file in the description) counts as the "before"
  recording; then the implementer does not make one.
- The implementer uploads each recording with the sandbox's
  `linear upload <path> --json` (Linear's `fileUpload`: a signed upload URL,
  then a `PUT` of the file; the workflow host cannot read sandbox files) and
  reports the `asset_url` value of its JSON output, a
  `https://uploads.linear.app/…` URL, in `ui_verification`. The prompt also
  says that this upload is allowed: the hard rules forbid comments, reviews,
  reactions, pull request actions, labels and status changes, not uploads. The workflow
  accepts only such URLs, and only a complete report: the browser test, and
  every needed recording or, in `missing`, why it was not made; otherwise the
  repair turn asks again.
- After the implementation, before "🔀 **Pull requests opened**", the
  workflow posts one "🎬 **UI recordings**" comment with every recording: the
  issue's own "before" video, the "before" and "after" recordings, the
  browser test's result and, as "Missing: …", what is missing. Screenshots are
  shown inline. The comment comes only when a branch moved (so pull requests
  open) and the implementer reported its UI verification.
- When the browser test or a recording is missing, the work goes on, but
  auto-merge is ruled out: the "⚖️ **Risk: …**" comment lists "UI verification
  is missing: …" among its reasons, and the first line of the Gate 2 comment
  says what is missing and why (see [Missing UI
  verification](#missing-ui-verification)).

```mermaid
flowchart TD
  P{Plan: does the change<br/>touch the UI?} -- no --> I0[Implement as usual]
  P -- yes --> V{A video in the issue?<br/>attachment or link to a video file}
  V -- yes --> B0[It is the before recording]
  V -- no --> BR{before_recording?<br/>existing element changes}
  BR -- yes --> B1[Implementer records before the fix:<br/>video for an interaction,<br/>screenshot for a static change]
  BR -- "no: new element" --> B2[No before recording]
  B0 --> F[Fix, browser test, after recording]
  B1 --> F
  B2 --> F
  F --> U[linear upload --json; the asset_url<br/>values in ui_verification]
  U --> C{Complete report?<br/>Linear URLs, browser test, every<br/>recording or why it is missing}
  C -- "no, first time" --> R[Repair turn in the same sandbox] --> C2{Complete now?}
  C2 -- yes --> K
  C2 -- no --> HN[pixi-needs-human: the answer failed<br/>the check twice; then the implementer<br/>again in a new sandbox]
  HN --> F
  C -- yes --> K[Comment: UI recordings]
  K --> M{Anything missing?}
  M -- no --> G[CI, review, risk as usual]
  M -- yes --> H[No auto-merge; Gate 2 comment<br/>starts with what is missing and why]
```

## Concurrency limit

Pixi works on at most `MI_ISSUE_FORGE_REGULAR_SLOTS` issues (default 2) at
the same time, plus at most `MI_ISSUE_FORGE_EXTRA_SLOTS` (default 1) issues
coming back to it after a person's step, so three by default. The limit is
shared by every issue the workflow handles (the teams of
`MI_ISSUE_FORGE_TEAM_KEYS`), not counted per team. Each run reads the limits
when it starts: a changed value counts for runs that start afterwards, not for
a run that already waits.

- **Start.** An issue takes a regular slot when it starts, after the grace
  period, and holds it until its run ends. A new issue never takes an extra
  slot (except with `pixi-priority`, see [Priority](#priority-pixi-priority)):
  without a free regular slot it stays untouched in Triage (no label, no
  comment, status unchanged) and waits for its bell. When it leaves
  Triage, gets `pixi-skip` or enters Triage again, the waiting run ends
  silently; a slot a holder handed it meanwhile (see
  [Priority](#priority-pixi-priority)) is freed with it.
- **Queue.** Only the first issue in the queue may take a slot. The order:
  issues with `pixi-priority` (in the order the label was added), then issues
  that gave their slot to a priority issue, then returning issues, then new
  ones; within the last three groups the one waiting longest goes first. A
  slot write rings the slot topic, and the platform rings when a run ends.
  The first eligible waiting issue reads again and takes a free slot at once.
- **Human step.** At Gate 1, Gate 2, a question, a help request or a comment
  request the issue keeps its slot for the grace period
  (`MI_ISSUE_FORGE_GRACE_SECONDS`, 10 minutes), counted from the gate's first
  look, right after the gate comment. A reaction of a person within that time
  keeps the slot until 10 minutes after the reaction itself. A reaction is a
  comment by a person, or a label or status change by a person; an edit of the
  title or description, an assignment, an emoji or a change by an app is not.
  The gate looks again when the slot is due back; with no newer reaction it
  gives the slot back; the slot write wakes the waiting issues.
  A decision while the issue holds its slot ends the human step, and the work
  goes on with that slot. Example: the plan waits for approval from 9:50; Ada
  comments at 9:55. The comment wakes the gate at once, and it keeps the slot
  until 10:05;
  without an approval or another reaction by then, the slot goes on.
- **What wakes a gate at once.** The forge receiver rings the issue bell for every
  label, status and comment change. The gate reads and decides again; a human
  reaction that does not decide keeps the slot hold going from that reaction.
- **Returning issue.** After the issue gave its slot up, a person's decision
  makes it a returning issue: it takes a free regular slot, or else an extra
  slot; when every slot is taken it posts "⏳ **Waiting for a free slot.**"
  once and waits in the queue after the returning issues that waited longer,
  before every new issue. The work goes on as soon as it has a slot; until
  then the decision label and the gate's ready label (`pixi-plan-ready`,
  `pixi-review-ready`) stay on the issue. Any other reaction (for example a
  question in a comment) takes no slot, joins no queue and posts nothing: the
  gate notes it as seen and keeps waiting for a decision without a slot.
  While a returning issue waits for a slot, closing the issue or a newer run
  of the issue stops the run, and it leaves the queue; `pixi-stop` or
  `pixi-skip` makes it leave the queue and wait until the label comes off. A
  run resumed after a mode switch keeps the slot its predecessor held and
  preserves yielded precedence and a yielded queue position, and drops an
  ordinary queue entry its predecessor left; without a slot, and a
  mode-switch start without saved state, it is a returning issue.
- **The record.** The slots are one record in the workflow's key-value store
  (`slots:<tracker>`), changed with compare-and-swap writes
  (`ctx.kv_put(..., expected=...)`, porta), so two runs never take the same
  last slot. A slot names the run holding it and when that run began: a later
  run of the same issue (one for a new Triage entry, or a resumed run) takes
  it over while the entry is still in the record (see Run state), and an
  earlier run that finds a later one on its slot stops without freeing it. Queue entries carry the run's start the same way: an earlier run
  that finds a later run's entry for its issue in the queue stops without
  changing or dropping it.
- **Run state.** The `owner` of every holder and queue place is the run's
  task id (`ctx.task_id`). At every slot look (take, ownership check, wait,
  boundary or adoption), the forge asks `ctx.run_status(owner)` about the
  owners of other issues. An earlier run of the same issue is not asked: when
  the later run of the issue looks, its slot or queue place goes to that run
  even when the earlier run has ended. A run of another issue that looks
  first does ask about it and drops it when it has ended, so a later run
  takes an earlier run's slot or queue place over only while the entry is
  still in the record. A `mode-resume` run is the exception: the forge receiver gives
  it `resume_stopped`, the task ids of every run the switch stopped that gets
  a continuation. As its first action in `run()`, before `resume()` reads
  saved state, each `mode-resume` run writes `continuing[issue id] = ctx.task_id`
  in the slot record with a top-level durable compare-and-swap step. A listed
  owner is skipped while its marked continuation is active, and while it has
  no marker and its issue is still open: the forge reads that issue from the
  tracker, and a closed one (completed or canceled) gets no continuation, so
  the entry is checked normally and its slot or queue place is dropped only
  if the owner is also inactive. A failed read during a waiting run's take
  fails the slot step and asks a person with the error. Other slot steps keep
  the entry protected and log `mi_issue_forge_slot_issue_read_failed`. An issue
  that stays open but that
  the mode no longer handles keeps the slot held until a run without the list
  looks (a known limit). If the marked continuation is inactive, the owner
  is checked normally. A
  marker that names a run `resume_stopped` lists is a leftover from the switch
  before: a cancelled run runs no end path, so its marker stays. That run is
  already stopped, and the issue's continuation is a new run that has not
  written its marker yet, so the listed owner stays protected and the stale
  marker goes.
  Each look also drops inactive continuation markers, even those without slot
  entries. A record written before `continuing` existed reads as an empty map.
  A run that ends or leaves for good clears only its own marker when it
  releases its slot or its predecessors' entries, keeping another
  continuation's marker; giving the slot back at a gate keeps it, the run is
  still alive. With empty `resume_stopped`,
  owner checks work as before; a `mode-resume` run still writes and clears its
  marker. A resumed run that ends without taking its predecessor's entries over
  (the issue was closed, a gate on the issue ended the run, or it was back in
  Triage and the new run ended before its slot step) removes the entries that
  the runs it continues (`resume_task`, `resume_owners`) left; an entry of any
  other run of the issue, a later run included, stays. A new issue started in
  the same seconds gets no list, so it may
  drop a stopped run's entry before that run's continuation arrives (a known
  limit). Active runs (pending, running or sleeping) keep their entries.
  Inactive runs (completed, failed, cancelled or not found) lose their holders
  and queue places; each removal logs `mi_issue_forge_slot_inactive` with the
  issue and state; an entry that moved to the resumed run is not logged. Giving a
  slot back and leaving the queue ask about no other run. Every entry carries
  its run id, and writes reject an empty owner. There is no lease or expiry timer. A waiting run frees a dead run's
  entry when the platform rings on the run ending. A status-call error keeps
  the record and
  follows the slot step's existing failure handling.
  An entry is never freed by its issue's status or labels: its run gives the
  slot back, or run state finds the run inactive, so a Done issue still
  merging and a canceled or skipped issue whose turn still runs keep their slots.
  Release when a run ends or stops is best effort: a failure logs
  `mi_issue_forge_slot_step_failed`; another run frees the entry after the
  holding run ends. A mode-switch resume takes over yielded precedence,
  including a yielded queue entry's original position; only priority issues
  pass that rank, and it has no time limit. A holder with its own
  `pixi-priority` keeps its place among priority issues by its label time.
- **Slot store failure.** Every other slot step (take, renew, release at a
  gate, leave the queue, adopt, mark a step boundary, set the continuation marker, read the clock) is
  tried three times, 2 and 10 seconds apart; a compare-and-swap that loses 20
  times in a row also counts as a failure ("the slot record kept changing").
  Then Pixi asks for help: `pixi-needs-human` and "🛑 **Technical failure in
  step “slot.renew”, also after retrying.**" (with the step's name) and the
  error. It never waits silently, also not when the step fails while another
  help request is being posted or is open: then a second help request opens
  inside it, and one removal of the label answers both. While that help
  request waits, no slot step runs (no renewal, no release, no take), so the
  issue keeps the slot it had. When a person removes the label, the run takes
  a slot back if it has none (another slot step, which asks again if the store
  still fails) and runs the failed step again; another failure asks again. A
  step that failed while a gate waited goes back to waiting at that gate
  without taking a slot (that gate's decision takes one), and a step that
  failed while the run waited for a slot goes on with that wait as it was (a
  new issue stays a new issue). The read of the last human reaction fails silently. A failed holder label
  read or unreadable priority time asks for help with the exact error or value. See [Slot store failure](#slot-store-failure) for what to do.

```mermaid
flowchart TD
  G[Grace period over,<br/>still in Triage, no pixi-skip added by a person] --> LS
  F{First in the queue<br/>and a free regular slot?}
  F -- no --> W[Stays untouched in Triage;<br/>waits for its bell]
  W --> L{Left Triage, a pixi-skip added<br/>by a person or a new Triage entry?}
  L -- yes --> E[The run ends silently,<br/>leaves the queue]
  L -- no --> LS{Owner in resume_stopped?}
  LS -- no --> RS[Check other owners with ctx.run_status]
  LS -- yes --> CM{Issue has a continuing marker?}
  CM -- no --> OP{Issue still open?<br/>tracker read}
  OP -- yes --> F
  OP -- no --> RS
  OP -- error --> KR[Waiting take: ask for help with error;<br/>other steps: protect and log] --> F
  CM -- yes --> CS{Continuation active?<br/>ctx.run_status}
  CS -- yes --> F
  CS -- no --> SM{Marker names a run<br/>in resume_stopped?}
  SM -- yes --> SK[The listed entry stays;<br/>the stale marker goes] --> F
  SM -- no --> CP[Drop the stale marker] --> RS
  CS -- error --> ER
  RS --> AC{Run active?}
  AC -- yes --> F
  AC -- no --> DR[Remove its holder or queue place;<br/>log issue and state] --> F
  RS -- error --> ER[Keep entries; slot failure handling]
  F -- yes --> S[Start: labels, In Progress,<br/>start comment; holds a regular slot]
  S --> H{A human step?}
  H -- no --> R[Work goes on; ownership is checked<br/>before every agent turn]
  R --> H
  R -- the run ends --> FR[Slot freed]
  H -- yes --> K{Slot held: 10 min from the gate,<br/>or from the person's last reaction}
  K -- a decision --> R
  K -- "another reaction: held until<br/>10 min after it" --> K
  K -- "no reaction: the time is up" --> P[Slot given back; the first waiting<br/>issue wakes and takes it]
  P --> Q{A person reacts later}
  Q -- "another reaction: noted as seen;<br/>no slot, no comment" --> Q
  Q -- a decision --> T{Free regular slot?<br/>Else a free extra slot?}
  T -- "no: Waiting for a free slot, once;<br/>in the queue before every new issue" --> T
  T -- yes --> R
```

The diagram follows one issue. The first box is a new issue's start; a
returning issue (the lower part) queues before every new one. A slot step that
fails in any box asks for help as described above:

```mermaid
flowchart TD
  A[Slot step: take, renew, release,<br/>leave, adopt, boundary,<br/>continuing.set or clock] --> B{Works within 3 tries,<br/>2 and 10 seconds apart?}
  B -- yes --> C[The run goes on]
  B -- no --> H[pixi-needs-human: Technical failure in<br/>step slot.kind, also after retrying;<br/>also inside another help request]
  H --> N[While it waits no slot step runs;<br/>the issue keeps the slot it had]
  N --> RM[A person removes the label]
  RM --> T{Does the run hold a slot?}
  T -- "no, and it neither waits at a gate<br/>nor waits for a slot" --> TK[Takes one back as a returning issue;<br/>a failure here asks again]
  TK --> A
  T -- "yes, or it waits at a gate<br/>or for a slot" --> A
```

### Priority: `pixi-priority`

A person adds `pixi-priority` to an issue that should not wait. The label
stays on the issue; no run removes it. Only a label a person added counts
(Linear's label history); one an app added is ignored.

- **The grace period.** The label never changes the grace period: an issue
  that enters Triage with it waits the whole period like any other, and
  adding the label during the period does not end it. The forge receiver rings the
  issue topic when the label changes, waking a run waiting for a slot.
- **First in the queue.** Issues with the label go before every other waiting
  issue, in the order the label was added according to Linear history. A failed
  label read or unreadable time asks for help with the exact error or value. The label counts from
  the moment it was added, also on an issue that took its slot without it:
  each run writes its own label time into its slot at every renewal, and a
  waiting issue reads the other holders' labels at every look. Like a
  returning issue, a priority issue may take the extra slot, also as a new
  issue.
- **Taking a running issue's slot.** When the regular and the extra slots are
  all taken, a priority issue takes the slot of an issue no agent works on
  right now and that stands behind it in label order (no label, or a label
  added later): one waiting for CI, for GitHub (also the merge state before a
  merge), for a person (Gate 1, Gate 2, a question, a help request, a comment
  request), or between two steps. An agent turn is never interrupted, also
  not while it waits out a model provider error. Of several such holders,
  one without the label gives way first, the one whose run started latest;
  then a priority holder, the one whose label came latest. With no such
  holder, the first holder whose agent turn ends, or that starts waiting for
  a person, hands its slot over right there.
- **Starting at once.** The handoff writes the slot record, ringing the slot
  topic. The waiting priority run wakes and starts as soon as it can take the slot.
- **The issue that gave way** gets the next free slot, before every issue
  without the label, with no time limit: its place stays until it gets a
  slot. A holder with its own `pixi-priority` keeps its place among priority
  issues by its label time. A run that was working queues at once and notices
  at its next check
  (at the latest before its next agent turn); it posts "⏳ **Waiting for a
  free slot.**" once, waits, and goes on where it was. A run waiting for a
  person does not queue and blocks nobody: it waits for the person without a
  slot, and takes one when the person decides (see [Slot lost at a human
  step](#slot-lost-at-a-human-step)).

Every look subscribes before reading. It reads the issue (Triage and
`pixi-skip`) and its own `pixi-priority` time again, and removes holders
whose runs ended before reading the remaining holders, so it does not ask
about a holder whose run had already ended. It subscribes to the tasks and
issues the record names and reads the holders again before taking a slot.
A holder gives way only by the priority times read in that same look. After
any answered help request during the slot wait, Pixi starts a new look before
taking a slot. If the record changes between the check and the take, Pixi
looks again before writing, while still removing holders whose runs ended.

Each holder's entry in the slot record says where its run is: in an agent
turn, waiting for a person, or working without an agent. The run writes it
before every agent turn, after every agent turn (with its repair and retry),
when a gate starts and stops waiting, and when it takes a slot while it waits
(a decision at a gate brings a slot back, for example).

```mermaid
flowchart TD
  P[A priority issue asks for a slot] --> F{Free regular slot,<br/>else free extra slot?}
  F -- yes --> R[It takes it]
  F -- no --> B{A holder no agent works on,<br/>behind it in label order?}
  B -- "yes: no label first, the latest started;<br/>then the latest label" --> Y[That holder gives way;<br/>the priority issue takes its slot]
  B -- "no: every such holder runs an agent turn" --> W[Waits for its bell]
  W --> F
  W -- "a holder's turn ends, or it waits for a person:<br/>it hands the slot over and rings" --> Y
  Y --> Q{Was the holder waiting for a person,<br/>or before a saved decision gate that still waits?}
  Q -- "no" --> QC[Queues first among issues without<br/>the label; Waiting for a free slot, once;<br/>then goes on where it was]
  Q -- "yes" --> QH[Waits for the person without a slot,<br/>not queued; the decision takes a slot<br/>back, first among issues without the label]
```

## Cleanup of an earlier run

A run that starts from the beginning (after the grace period, or a
`mode-resume` run without state it may take over, see [Mode switch](#mode-switch))
cleans up what earlier runs on the issue left on GitHub, right after its start
comment. Each run works on its own branch, so nothing of an earlier run is
reused:

```mermaid
flowchart TD
  A[Fresh start, after the start comment] --> B[Read the workflow's own comments]
  B --> C[Candidate PRs: the PR links in the comments]
  B --> D[Branches named in the change summaries]
  D --> E{Branch of this issue and<br/>not the run's own?}
  E -- no --> K[Left alone]
  E -- yes --> F{Open PR on the branch?}
  F -- GitHub error --> K
  F -- yes --> C
  F -- no --> G{Did the branch ever have a PR?}
  G -- "yes, or GitHub error" --> K
  G -- never --> X[Branch deleted]
  C --> P{PR still open, on a branch of<br/>this issue, not the run's own?}
  P -- "no, or GitHub error" --> K
  P -- yes --> Q[PR closed without a GitHub comment,<br/>its branch deleted]
  Q --> R[Comment: Closed the open pull<br/>requests of an earlier Pixi run]
```

1. It reads the workflow's own comments on the issue. Every pull request link
   in them is a candidate; every branch named in a change summary (a 🛠️
   comment, whose push blocks start with the repository and the branch) is
   checked too, because a run can stop after pushing and before opening its
   pull request.
2. For each such branch that belongs to this issue (`mi-issue-forge/<issue-key>-`) and is
   not the run's own: an open pull request on it becomes a candidate. Without
   one, the workflow asks GitHub whether the branch ever had a pull request
   (open, closed or merged). Only a branch that never had one is deleted; a
   branch whose pull request a person closed or merged stays. The forge does
   not look under the old `pixi/` prefix. After rollout, delete old `pixi/`
   forge branches by hand, each only once no run uses it; a resumed run keeps
   the branch saved in its state.
3. Each candidate pull request is read again. Only one that is still open, on a
   branch of this issue and not on the run's own branch is closed (no comment
   on GitHub), and its branch is deleted.
4. When it closed any, it comments: "♻️ Closed the open pull requests of an
   earlier Pixi run (this run works on a new branch):" with the links.

A GitHub error while finding a pull request, checking for an earlier one or
reading a candidate skips that item. A failure while closing a pull request is
retried like any GitHub call and then goes to a person with
`pixi-needs-human`. Closing the pull request and deleting its branch are
separate steps after the read that chose them, each retried and then asked
like any GitHub call; repeating either after GitHub already did it is
harmless (closing a closed pull request, deleting a deleted branch), so a
failure after GitHub closed the pull request still deletes the branch and
lists the pull request in the ♻️ comment. A failure while deleting a branch
that never had a pull request is ignored (the branch stays).

A `mode-resume` run that resumes the implementation phase does not run this
cleanup; it drops the stopped run's branch instead (see [Mode switch](#mode-switch)).

## When Pixi waits for you

Every stop below is a Linear comment and, except for the information-only
comments and the comment request, a label. A new issue waiting for a slot gets
no comment and no label until it starts; a returning issue that finds no free
slot posts the information-only "⏳ **Waiting for a free slot.**" comment (see
[Slot lost at a human step](#slot-lost-at-a-human-step)), and so does an issue
that gave its slot to a priority issue while it waited for CI (see [Slot given
to a priority issue](#slot-given-to-a-priority-issue)). A run that ends
because the issue was closed posts nothing (see [Issue closed while Pixi
waits](#issue-closed-while-pixi-waits)). Pixi never reminds you and has no
time limit; it goes on only after the change described here. The examples use
ENG-123, "Show the delivery estimate on the order page", with the pull
requests acme/shop-api#1 and acme/shop-web#2. Comments are quoted as Pixi
writes them; the last line of a waiting comment is its gate marker
(`mi-issue-forge-gate:…`), which you leave alone.

### Gate 1: approve the plan

ENG-123 waits at Gate 1. In Linear you see the "📝 **Plan**" comment (summary,
Context, Repositories with their files, Approach, Acceptance criteria, Test
plan, Risks, Out of scope, Reuses, and **UI**: whether the change touches the
UI, its kind and whether a "before" recording is made), then "✅ **Automatic plan check:** …" and
"Approve with `pixi-plan-approved`. Request changes with `pixi-plan-changes`
plus a comment." The issue has `pixi-plan-ready`, and `pixi-working` is off
while it is out (it comes back on when the run goes on after your decision). When the plan check failed in
every round, the comment says "⚠️ **The automatic plan check rejected the plan
in all 2 rounds** (`pixi-plan-check-failed`). Objections:" with the
objections, and the issue also has `pixi-plan-check-failed`; you decide the
same way.

1. Read the plan, including the repositories and the files: the implementer
   follows the approved plan as its contract.
2. To approve, add `pixi-plan-approved` yourself. Pixi removes
   `pixi-plan-ready` (and `pixi-plan-check-failed`), the implementer starts in
   a new sandbox (when the plan waited longer than 10 minutes since the gate or
   your last reaction, Pixi first takes a slot back, see [Slot lost at a human
   step](#slot-lost-at-a-human-step)), and you see "🛠️ **Implementation**" with the commits GitHub
   shows, for a UI change "🎬 **UI recordings**", then "🔀 **Pull requests
   opened**" ending with "Waiting for CI now." `pixi-plan-approved` stays on
   the issue as a record.
3. To change it, write a comment first, for example "Show the time of day too,
   not only the date.", then add `pixi-plan-changes`. Every comment people
   wrote since the plan comment is a request (H1, H2, …). The re-planner must
   follow each one, the plan check runs again, and a new "📝 **Plan**" comment
   with "**What changed since the previous plan**" opens a new Gate 1
   (`pixi-plan-changes` is removed right before it), up to the configured limit.
4. If you send back the plan at the last gate (the third by default), Pixi
   adds `pixi-needs-human` and posts "🛑 **The plan was sent back at all 3
   gates.**" The `pixi-plan-changes` label stays on the issue. The comment says
   the run is closed and will not continue, and asks you to open a new
   follow-up issue. Narrow the work or split it into smaller issues;
   work continues in a new run on the follow-up issue. Removing `pixi-needs-human`
   does not continue the closed run. If the run was stopped and resumes after this
   comment, it closes again without posting the comment a second time. Pixi does
   not ask for a change comment at the limit.
5. Below the limit, if you add `pixi-plan-changes` without a comment, see
   [Comment request](#comment-request). If both labels are on the issue,
   `pixi-plan-changes` wins.

Only a label a person added after the plan comment counts: Pixi removes old
decision labels before it posts the gate, and rejects a label added by a bot
or an app (see [Unverified label or removal](#unverified-label-or-removal)).

### Gate 2: review the pull requests

ENG-123 waits at Gate 2. In Linear you see "⚖️ **Risk: medium**" with its
reasons (for example "risk signal: adds a field to a public API response")
and "Human review required.", then "👀 **Human code review needed**" with
links to acme/shop-api#1 and acme/shop-web#2 (when the browser test or a
recording of a UI change is missing, a line before it says what is missing and
why, see [Missing UI verification](#missing-ui-verification)), then, when
there is anything to note, "**Notes for the reviewer**": the minor notes of the plan check round
that accepted the plan ("From the plan check (minor): …") and the
implementer's deviations from the plan ("Deviation from the plan: …"), then
what every later round that pushed changed after the implementation
("Changed later by Review in acme/shop-api: … (fixed: src/orders/serialize.ts:41 …)",
also for a CI fix, a security fix, a conflict fix or a change request), so a
deviation the review overtook is not the last word; the pull request's
description has the plan check notes and the deviations, as they were when it
opened. A plan a person approved
over a failed plan check has no accepting round, so its objections are not
listed there. Then "Approve with `pixi-review-approved`. Request changes with
`pixi-review-changes` plus a comment." Labels: `pixi-review-ready` and `pixi-risk-medium`; `pixi-working`, on while CI, review and risk ran, is off now. Gate 2 comes for
medium or high risk, for `pixi-human-review`, for a skipped correctness
finding, for a merge conflict an agent resolved, for a UI change whose
browser test or recording is missing (see [Missing UI
verification](#missing-ui-verification)), and for low risk in shadow mode
("Low risk, but auto-merge is in shadow mode: human review required.").

1. Open the pull requests on GitHub and review the diff there. Write your
   feedback in Linear: Pixi does not read GitHub comments.
2. To approve, add `pixi-review-approved`. Pixi takes a slot back first when
   it gave its slot up (see [Slot lost at a human
   step](#slot-lost-at-a-human-step)), removes `pixi-review-ready`, checks
   that each pull request is still at the head the review accepted and
   that CI is green on exactly that sha, merges, and posts "✅ **Done,
   merged.**" ending with "Risk: medium. Approved: Ada." (the person who added
   the label). The status becomes **Done**.
3. To change it, write a comment first, for example "Show “Arrives today” when
   the estimate is today.", then add `pixi-review-changes`. The change-request
   fixer gets every comment people wrote since the Gate 2 comment (R1, R2, …)
   and answers each one in "🛠️ **Applying requested changes**". Pixi removes
   `pixi-review-changes` when the fixer is done. If it pushed, the whole loop
   runs again: CI, review, risk and, when needed, a new Gate 2. If it pushed
   nothing (it only answered, for example with a question back), a new Gate 2
   follows at once.
4. Without a comment, see [Comment request](#comment-request).

A push to a pull request after your approval (a person's push, a branch
update, a conflict fix) removes `pixi-review-approved` and runs the loop
again; approve the new state at the next Gate 2. When `pixi-human-review` is
added after a low-risk decision but before the auto merge, Pixi posts
"⚖️ **Switched to human review**" and the pull requests not merged yet come to
Gate 2; that Gate 2 comment lists the ones already merged under "Already
merged, not part of this review (reverting is up to a person):".

### Missing UI verification

ENG-123's order page changes, so the plan says the change touches the UI.
The implementer could not make the "after" recording: the recorder MCP did not
start in the sandbox. Pixi goes on: CI, review and risk run as usual, but
there is no auto-merge, and the Gate 2 comment starts with:

```
⚠️ Missing UI verification: the after recording (the recorder MCP did not start in the sandbox).

👀 **Human code review needed**
```

The "🎬 **UI recordings**" comment after the implementation also ends with
"Missing: the after recording (…)".

1. Check the change in the UI yourself (the pull request's preview, or a local
   run), or record it.
2. Then decide at Gate 2 as usual: `pixi-review-approved`, or
   `pixi-review-changes` with a comment (for example "Record the after video
   again.").

### Waiting for a slot

ENG-130 enters Triage at 9:00 while ENG-123 and ENG-124 hold both regular
slots. After the grace period (9:10), nothing happens on ENG-130: no comment,
no label, and it stays in Triage.

1. You do nothing.
2. ENG-124 is merged at 11:02 and its run ends. The platform rings the slot
   waiters, and ENG-130 takes the free slot at once and starts (In Progress,
   `pixi-working`).
3. To take it out of the queue, add `pixi-skip` or move it out of Triage:
   it reads the issue at once and leaves.
4. A changed `MI_ISSUE_FORGE_REGULAR_SLOTS` counts for runs started afterwards;
   restart ENG-130 by moving it out of Triage and back to use the new limit.

### Slot lost at a human step

The plan of ENG-123 waits for approval from 9:50. Nobody reacts by 10:00, so
ENG-123 gives its slot back, and ENG-130, which was waiting, takes it at once.
Ada approves the plan at 11:20: the issue bell rings, and ENG-123
takes a free regular slot, or the extra slot, and the implementer starts.
When every slot is taken, it posts:

```
⏳ **Waiting for a free slot.**

Pixi works on at most 2 issues at a time, plus 1 extra slot for issues coming back to it, and every slot is taken. This issue goes on as soon as one is free, before any new issue.
```

While it waits, `pixi-plan-approved` and `pixi-plan-ready` both stay on the
issue; Pixi waits for its bell.

1. Nothing to do: it goes on as soon as a slot is free, before any new issue
   (behind returning issues that waited longer). `pixi-plan-ready` comes off
   then, and the implementation starts.
2. To end it instead, close the issue; the issue bell wakes the run, which ends and
   leaves the queue. `pixi-skip` or `pixi-stop` takes it out of the queue
   until you remove the label.

A comment or another reaction within 10 minutes of the gate, or of the
person's last reaction, keeps the slot.

### A reaction after the slot went

ENG-123's plan waits from 9:50 and gave its slot back at 10:00. At 10:20 Ada
asks in a comment: "Does the estimate need the customer's time zone?". A
comment at Gate 1 rings the issue bell, so Pixi notices it at once and
notes it as seen. It takes no slot, joins no queue and
posts nothing: only a decision brings a slot back. Nobody answers Ada's
comment: the plan gate waits for a decision, not for a conversation.

1. Decide with the label as usual: `pixi-plan-approved`, or
   `pixi-plan-changes` with a comment. The question in the comment does not
   move the work on by itself.
2. The decision rings the issue bell; ENG-123 takes a slot back as in [Slot lost
   at a human step](#slot-lost-at-a-human-step) and goes on.

### Urgent issue: `pixi-priority`

ENG-140, "Checkout fails for every card payment", enters Triage at 14:00.
Every slot is taken: ENG-123's implementer is working (an agent turn),
ENG-124 waits for CI (its run started at 12:30), and ENG-125 waits at Gate 2
(its run started at 13:10, holding the extra slot it took when its plan was
approved while every regular slot was taken).

1. Add `pixi-priority` to ENG-140, before or after moving it to Triage.
   Either way the run first waits out the whole 10-minute grace period
   like every other run; the label changes no step of the start.
2. Nothing else to do. ENG-140 goes before every waiting issue without the
   label. No slot is free, so it takes the slot of an issue no agent works
   on: ENG-124 and ENG-125 both qualify; ENG-125's run started later, so
   ENG-140 takes the extra slot from ENG-125. ENG-123's turn is never
   interrupted. ENG-140 then starts as usual with "🤖 **Pixi started working
   on this issue.**" and keeps the label.
3. If every holder were in an agent turn, ENG-140 would wait (untouched in
   Triage) until the first of those turns ends; that holder hands its slot
   over and the slot write rings the waiters, so ENG-140 starts at once.
4. With several urgent issues, the one whose label was added first goes
   first, also against an urgent issue that already holds a slot: ENG-141
   got the label at 14:00 while in the Backlog, ENG-142 at 14:05 in Triage
   and took the last slot; when ENG-141 enters Triage at 14:10, ENG-142 hands
   its slot over at its next agent-free moment. To make an issue wait
   normally again, remove the label before it takes a slot. A
   `pixi-priority` an app added does not count.

### Slot given to a priority issue

ENG-124 waits for CI at 14:05 when the urgent ENG-140 takes its slot (see
[Urgent issue](#urgent-issue-pixi-priority)). ENG-124 notices at its next
check during the CI wait, at the latest before its next agent turn (or right
when its last agent turn ended, if ENG-140 was already waiting), and posts
once:

```
⏳ **Waiting for a free slot.**

Pixi works on at most 2 issues at a time, plus 1 extra slot for issues coming back to it, and every slot is taken. This issue goes on as soon as one is free, before any new issue.
```

1. Nothing to do: ENG-124 gets the next free slot, before every other issue
   without `pixi-priority` (however long it waits), and goes on where it
   was: waiting for CI, or with the CI result.
2. To end it instead, close the issue; to pause it, add `pixi-skip`.

At a person's step it posts nothing: ENG-125 waited at Gate 2 when it gave its
slot to ENG-140, and it keeps waiting for the review decision. It does not queue
meanwhile, so it keeps no other issue waiting. When you add
`pixi-review-approved` or `pixi-review-changes`, it takes a slot back before
every issue without the label, and goes on (with "⏳ **Waiting for a free
slot.**" if none is free), as in [Slot lost at a human
step](#slot-lost-at-a-human-step).

### Missing label

ENG-123's team has no `pixi-working`: someone deleted it after the forge receiver started.

1. You see this comment and `pixi-needs-human` on the issue:

   ```
   🛑 **The label `pixi-working` does not exist in team ENG.**

   - MissingLabelError: Linear label 'pixi-working' does not exist in team ENG: there is no team label and no workspace label of that name
   ```
2. Create the label in the team or as a workspace label, with the name, color
   and description in the Setup table: `pixi-working`, `#8A93A6`, "Pixi: an
   agent is working on this issue right now.".
3. Remove `pixi-needs-human`.
4. Pixi tries the label step again and goes on.

If `pixi-needs-human` is missing too, the comment says so. Create it, add it
 to the issue and remove it; Pixi goes on.

While a run stops for `pixi-stop`, `pixi-skip`, or a closed issue, it writes
"⚠️ **The label `pixi-working` does not exist in team ENG.**" with the exact
error line and "I could not take it off while stopping." There is nothing to
 do then. Create the label before removing the stop label, or the run asks for
help as above.

```mermaid
flowchart TD
  A[The run adds or removes a pixi- label] --> B{The label exists in the team<br/>or the workspace?}
  B -- yes --> S[The step is done, the run goes on]
  B -- no --> ST{A stop path?}
  ST -- yes --> N[Comment: the exact error;<br/>no label added, the stop goes on]
  ST -- no --> C{Is it pixi-needs-human?}
  C -- no --> H[Comment: the exact error with team and label;<br/>pixi-needs-human added]
  H --> P[A person creates the label]
  P --> RM[The person removes pixi-needs-human]
  RM --> A
  C -- yes --> H2[Comment: the error, and pixi-needs-human<br/>is missing too; no label added]
  H2 --> P2[A person creates pixi-needs-human,<br/>adds it to the issue and removes it]
  P2 --> A
```

### Slot store failure

At 14:00 ENG-123's implementer is about to start, but api-rs cannot reach the
workflow key-value store. After three tries (2 and 10 seconds apart) you see:

```
🛑 **Technical failure in step “slot.renew”, also after retrying.**

- <the error api-rs gave>

Please help (a fix or guidance in a comment), then remove the `pixi-needs-human` label and I will continue.
```

The step's name says which slot step failed (`slot.take`, `slot.renew`,
`slot.release`, `slot.leave`, `slot.adopt`, `slot.boundary`,
`slot.continuing.set` or `slot.clock`).
While the help request waits, Pixi runs no slot step: ENG-123 keeps the slot
it had while its run is active. Other runs check its state; a failed status
call does not free it.

1. Check porta: api-rs and its database (the `workflow_kv` table) must answer;
   the bullet has the error. "the slot record kept changing" means 20 writes
   in a row lost the compare-and-swap race; try again.
2. Remove `pixi-needs-human` when the store works again. Pixi takes a slot back
   if ENG-123 lost it meanwhile (it may post "⏳ **Waiting for a free slot.**"),
   unless it was waiting at a gate or for a slot when the step failed, then
   runs the failed step again. If the store still fails, a new help
   request opens.
3. If ENG-123 already waited at another gate or help request, this 🛑 comment
   comes on top of it; removing the label once answers both, and the run goes
   back to waiting at the earlier gate.

### Issue closed while Pixi waits

ENG-123 waits at Gate 2, and Ada cancels it in Linear. The status change
rings the issue bell; Pixi reads it at once and the run ends silently.
There is no comment; the saved state is deleted and the slot freed; the labels
(`pixi-review-ready`, `pixi-risk-medium`) and the open pull requests stay.

1. Nothing to do. Remove the labels and close the pull requests on GitHub if
   you like.
2. To start over, create a new issue.

A run that is working ends at its next check when Canceled is set. A running
agent turn finishes first; `pixi-stop` interrupts it.

### Status changed while Pixi works

1. If you set Backlog during review, Pixi restores In Progress and explains
   why. No action is needed. To pause, add `pixi-stop`; to stop for good, set Canceled.
2. If you set Done during the merge after the first of two pull requests,
   Pixi restores In Progress and names the second pull request in its comment.
3. If a started issue enters Triage, the forge receiver or Pixi restores its previous
   status and comments: "This issue has already started, so it cannot go back
   to Triage. I moved it back to In Progress. Rollback is not supported: to
   start over, set this issue to Canceled and create a new issue." No action is
   needed.
4. If Pixi cannot read the previous status, set the status the issue should
   have, then remove `pixi-needs-human`.

### Comment request

You added `pixi-plan-changes` or `pixi-review-changes` without a comment. Pixi
posts "✍️ I saw the `pixi-review-changes` label but no comment with it. Write
what to change in a comment; I continue at your next new comment."
`pixi-working` is off while it waits for your comment.

1. Write one comment with what to change. Leave the labels as they are.
2. At your next new comment Pixi goes on as in step 3 of Gate 1 or Gate 2.
   Every comment people wrote since the gate comment is a request.

The same ✍️ comment follows a question whose `pixi-needs-input` came off
without an answer, but there the label goes back on and Pixi waits at the
question again, not at a comment request (see [Question](#question-pixi-needs-input));
there you write the answer in a comment and remove the label again.

### Question: `pixi-needs-input`

The planner has a question about ENG-123. You see "❓ **I need input before I
continue:**", the question ("Should the order page show only the date, or
also the time of day?") and "Answer in a comment, then remove the
`pixi-needs-input` label." The planner, the re-planner, the implementer, the
CI fixer, the security fixer, the change-request fixer and the conflict fixer
can ask; the plan checker, the reviewer and the risk classifier cannot. The
same comment comes when the planner finds the issue not actionable, and when
the plan names a repository the workflow cannot reach ("I cannot reach
repository acme/shop-cms from the plan (GitHub API 404: Not Found). Which repository should I use?").
The text in parentheses is GitHub’s answer; for example, a 404 means the
repository does not exist or the forge’s GitHub App cannot access it (a wrong
name, or the App is not installed on it or not given access to it).

1. Answer in a comment, for example "Only the date, in the customer's
   locale." The answer must be a comment: an edit to the issue's title or
   description made before you remove the label reaches the agent too (it
   gets the issue as Pixi last read it), but it is not an answer.
2. Remove `pixi-needs-input` yourself.
3. The agent that asked runs again in a new sandbox, with every comment people
   wrote since the question as its answers.
4. If you remove the label without a comment, Pixi asks for one: "✍️ The
   `pixi-needs-input` label came off, but I found no answer in a comment.
   Write your answer in a comment, then remove the label again; I continue
   when it comes off with a new comment." It puts `pixi-needs-input` back and
   waits at the question again; the question is not asked a second time.
   Write the answer, then remove the label again: a comment alone does not
   continue the run while the label is on. Removing it again without a
   comment gives the same ✍️ comment and the label back, so this repeats
   until the label comes off with a new human comment. A run resumed after a
   mode switch at a saved question waits the same way: a removal without a
   comment does not start the step again, so the agent does not ask the same
   question twice.

If a bot or an app removes the label, Pixi puts it back (see
[Unverified label or removal](#unverified-label-or-removal)).

### Help request: `pixi-needs-human`

Pixi is stuck. You see "🛑 **<title>**", the details as bullets, and "Please
help (a fix or guidance in a comment), then remove the `pixi-needs-human` label
and I will continue." The title says why:

| Title | Cause |
|---|---|
| The label `pixi-working` does not exist in team ENG. | A label needed by a step is missing; see [Missing label](#missing-label). |
| Technical failure in step “…”, also after retrying. | An agent turn failed twice (in two sandboxes), a repair turn failed, a Linear or GitHub call failed three times, subscribing to or waiting for a bell failed three times (see below), or a slot step failed three times (see [Slot store failure](#slot-store-failure)). |
| The agent's answer in step “…” failed the check twice. | The answer failed the schema or context check, and its repair turn (in the same sandbox) failed the check too. A repair turn that fails itself gives the technical failure title (or the model provider one) with its error. |
| I am stuck in step “…”. | The agent reported `blocked`; or it reported a push GitHub does not show ("The agent reported a push to acme/shop-api (mi-issue-forge/eng-123-0190a1b2), but the branch did not move on GitHub."); or the implementation changed nothing anywhere; or the CI fixer pushed nothing and either did not diagnose every failure as flaky, or did so again for a head whose failed jobs were already re-run once. |
| CI is still red after 3 fix attempts. | See [CI-fix limit](#ci-fix-limit). |
| The security review still finds vulnerabilities after 2 fix rounds. | See [Security-fix limit](#security-fix-limit). |
| Cannot merge acme/shop-api#1 (state: …) | See [Stuck merge](#stuck-merge). |
| Could not resolve the merge conflicts of acme/shop-api#1 after 3 attempts. | See [Stuck merge](#stuck-merge). |
| The model provider stopped step “…”. | See [Model provider limit](#model-provider-limit). |

Subscribing to or waiting for a bell can fail too (the workflow's event store does not
answer). A failed subscription asks for help under `bell.subscribe`; a failed
wait is tried three times, 2 and 10 seconds apart, each try under
a new wait name, every failure logged at error level; then the help request
names the step `wait.` and the wait's name, for example “wait.gate.task0001abcd:plan-1”.
After you remove the label, the gate looks at the issue again; while the event
store still fails, every new look asks again.

1. Read the title and the bullets: the error text or the agent's questions are
   there.
2. Fix the cause: push a fix to the pull request's branch, repair the CI or
   an access right, or write guidance in a comment. Whether your comment
   reaches the turn that runs again depends on the help request:
   - After any help request the turn that runs again gets its prompt built
     again, with the issue as last read: a role whose prompt shows the
     discussion (the planner, the implementer, the security fixer, the
     change-request fixer, for example) reads the comments again, and the CI
     fixer, the conflict fixer and the reviewer get the comments people wrote
     since this help request, under "Comments by people since the workflow
     last asked them for help"; the risk classifier reads the comments since
     the help request too. So a comment written now reaches that turn. After
     a technical failure or a model provider stop, fixing the cause itself
     (the CI, an access right, the provider) is usually what helps.
   - After the CI-fix limit and the security-fix limit, the next CI fixer or
     security fixer turn is a new step: it reads your comment (the CI fixer
     under the heading above, the security fixer in the discussion).
   - Every role sees the comments in a later step, and after a mode switch
     resumed the run.
3. Remove `pixi-needs-human` yourself. The step runs again (an agent step in a
   new sandbox).

### CI-fix limit

CI on acme/shop-api stays red after three CI-fix turns. You see:

```
🛑 **CI is still red after 3 fix attempts.**

- acme/shop-api#1: test

Please help (a fix or guidance in a comment), then remove the `pixi-needs-human` label and I will continue.
```

1. Open the failing check of acme/shop-api#1 on GitHub.
2. Push a fix to the pull request's branch (for example
   `mi-issue-forge/eng-123-0190a1b2`), or repair what makes CI fail (a runner, a secret,
   a service the tests need), or write guidance in a comment: the CI fixer's
   next turn gets the comments written since this help request.
3. Remove `pixi-needs-human`. Pixi reads the pull requests again (your push is
   the new head), waits for CI again, and the fix counter starts at 0: if CI is
   still red, the CI fixer gets up to three more turns. When CI is green,
   "🚦 **CI results**" follows and the review runs on the new state.

If the fixer pushes nothing and no re-run applies, you see "🛑 **I am stuck
in step “cifix”.**" with its question and a line such as
`acme/shop-api#1: test`.

1. Open the failing check of acme/shop-api#1.
2. Push a fix to the pull request branch or answer the question in a comment.
3. Remove `pixi-needs-human`; Pixi reads the pull requests again and waits for CI.

When the CI fixer finds no fault in the change, Pixi re-runs the failed jobs
once and says so: "🔁 The CI fixer found no fault in the change (flaky test or
infrastructure), so I re-ran the failed jobs once: acme/shop-api: test."
Nothing to do there.

### Security-fix limit

You see "🛑 **The security review still finds vulnerabilities after 2 fix
rounds.**" with one bullet per finding, for example "acme/shop-web:src/pages/order/OrderSummary.tsx
The estimate label is set with dangerouslySetInnerHTML".

1. Look at the finding in the pull request.
2. Push a fix to the branch, or write guidance in a comment (the security
   fixer reads the issue discussion; the reviewer gets the comments written
   since this help request).
3. Remove `pixi-needs-human`. The review runs again; if it still reports
   findings with confidence 8 or more, the security fixer gets up to two more
   rounds (the counter starts at 0).

### Model provider limit

ENG-123's implementer runs into the model provider's usage limit. When the
limit resets within what is left of the 15 minutes (one budget for the turn,
its retry and its repair; a wait for a reset is at least 30 seconds, cut to
what is left), or the provider
is only overloaded for a while, Pixi waits and lets the agent go on in the
same sandbox: you see no comment, and `pixi-working` stays on. Without a
reset time in the error, Pixi waits 30 seconds, then 1, 2, 4 and 7.5 minutes,
15 minutes in all. A turn the run stopped (at its time limit or cancelled), a
sandbox out of memory and a full context window are not provider errors: they
get the retry in a new sandbox.

When the limit resets later, Pixi does not wait. You see:

```
🛑 **The model provider stopped step “impl”.**

- The usage limit was reached. It resets at 2026-10-26 16:00 UTC.
- ContextRequestError: agent turn … ended with session.execution_failed: Claude AI usage limit reached|1793030400

Please help (a fix or guidance in a comment), then remove the `pixi-needs-human` label and I will continue.
```

When the error gave no reset time and the provider still failed after 15
minutes, the first bullet is, for example, "The model is at capacity. The
error gave no reset time, and Pixi waited 15 minutes in vain." When the reset
time it gave was already over, Pixi backs off the same way and then says so:
"The usage limit was reached. The reset time the error gave (2026-10-26 15:00
UTC) has already passed, and Pixi waited 15 minutes in vain."

1. Wait until the reset time (or raise the limit), or check the provider's
   status page when the error gave no reset time.
2. Remove `pixi-needs-human`. The step starts again in a new sandbox.

`pixi-working` is off while Pixi waits for you (the help request's
`pixi-needs-human` is out) and back on when the step runs again.

```mermaid
flowchart TD
  S[Agent turn starts] --> T[Turn in a new sandbox]
  T --> R{How did the turn end?}
  R -- answer --> V{The answer passes the check?}
  R -- "provider error: 429, 5xx, overload,<br/>dropped stream, model-API timeout" --> P{Wait left in the 15-minute budget<br/>of the turn, its retry and repair?}
  P -- "yes: until the reset, at least 30 s,<br/>or 30 s doubling, cut to what is left" --> W[Wait] --> C[Continue message in the<br/>same sandbox and thread] --> R
  P -- "no: the reset is farther,<br/>or the budget is used up" --> HP[pixi-needs-human with the reset time;<br/>pixi-working off while it waits]
  R -- "other failure, or no detail,<br/>first attempt" --> N[Once more, in a new sandbox] --> R
  R -- "other failure,<br/>second attempt" --> HT[pixi-needs-human: technical failure;<br/>pixi-working off while it waits]
  V -- yes --> D[The step goes on with the answer]
  V -- "no, first time" --> RP[Repair turn in the same sandbox:<br/>the errors and the previous answer] --> RR{How did the repair end?}
  RR -- "provider error: waited out as above;<br/>still failing when the budget is used up" --> HP
  RR -- answer --> V2{The repaired answer passes?}
  RR -- other failure --> HT
  V2 -- yes --> D
  V2 -- no --> INV{Risk classifier?}
  INV -- yes --> RK[No help request:<br/>high risk, Gate 2]
  INV -- no --> HI[pixi-needs-human: the answer failed<br/>the check twice; pixi-working off while it waits]
  HP -- "a person removes the label: the step again,<br/>its prompt with the newer comments" --> S
  HT -- "a person removes the label" --> S
  HI -- "a person removes the label" --> S
```

### Stuck merge

The comment shows the latest merge answer, when there is one, and the latest
GitHub mergeable value and state. After a refusal with `unknown`, Pixi makes
one merge call without waiting first, then at most 40 retry calls, each 15
seconds after the previous refusal. If no known round fits, Pixi asks for help.

ENG-127: GitHub refuses the merge of acme/shop-web#2:

1. You see "🛑 **Cannot merge acme/shop-web#2 (state: clean)**" with
   "Pull Request is not mergeable" and "GitHub reports mergeable: true,
   mergeable_state: clean".
2. Look at the pull request on GitHub, including its ruleset, required approval
   or merge queue, and fix what GitHub names.
3. Remove `pixi-needs-human`.
4. Pixi reads the pull request again and calls merge.

You see "🛑 **Could not resolve the merge conflicts of acme/shop-api#1 after 3 attempts.**":

1. Merge the base branch into the pull request's branch, resolve the conflicts
   yourself and push.
2. Remove `pixi-needs-human`. Pixi sees the new head and runs the whole loop
   again: CI, review, risk and, when needed, Gate 2. Without a push the
   conflict fixer gets up to three more tries.

### Unverified label or removal

Pixi checks the issue history and accepts only a person's gate-label change.
For a recorded nonhuman change, its comment names the actor and time when
available. If no matching change appears in the history, the comment says so.
The label is removed again after an unverified addition, or put back after an
unverified removal.

1. Make the change yourself in Linear.
2. The gate goes on as usual.

When a person takes off a label Pixi was about to remove (for example
`pixi-plan-check-failed`), Linear answers "Label not on issue"; the label is
already where Pixi wanted it, so the run goes on without a help request.

### Still waiting

You see "⏳ Still waiting for your decision (I saw a label change, but the
condition is not met)." One of the gate's own labels changed, for
example removed `pixi-plan-ready` at Gate 1, but the gate's condition still
does not hold. The comment names the decision labels it awaits. Nothing to do; decide when you are ready.

### Stop: `pixi-stop` and `pixi-skip`

Add `pixi-stop` to stop the run at once, or `pixi-skip` to stop it before
its next step. Only a label a person added stops the run (Linear's label
history). A label an app added, and one whose author cannot be read, lets the
run go on: Pixi says why, once per addition, and looks at the label again at
its next check. A label that comes off and goes on again is a new addition
and gets a new comment; when a later check reads a person, the run stops as
described below.

- an app added it: "⚠️ The `pixi-stop` label was added by an app, not a
  person, so I keep going. To stop the run, a person has to add it."
- who added it cannot be read: "⚠️ I could not read who added the `pixi-stop`
  label, so I keep going and check again at my next step." The comment includes
  the error. If history was read but has no addition, it says so instead.

With `pixi-skip` the comments carry that label's name.

- During the grace period, or while a new issue waits for a slot in Triage,
  the run ends silently after the grace period or the issue ring, respectively;
  the issue stays in Triage (to
  start it later, remove the label and move it out of Triage and back).
- Later the run stops: before its next step, or, for `pixi-stop`, at once,
  also in the middle of an agent turn (every turn declares `interrupt_on`
  for the issue's stop-signal prefix). The issue is deliberately read again
  immediately before each turn starts, including retry, repair and provider
  continuation: a signal sent before the turn starts cannot interrupt it.
  A waiting gate notices either label at once (the forge receiver rings the
  issue bell); a run that is not at a
  gate notices it at its next check. Pixi posts "⏹️ Stopped at once because
  of the `pixi-stop` label. Remove the label to continue from here." (or
  "⏹️ Stopped because of the `pixi-skip` label. Remove the label to continue
  from here."), takes `pixi-working` off and frees its slot. Every other
  label, the status, the pull requests and the branches stay as they are.
- Remove the label to continue: the forge receiver rings the issue bell, the
  run takes a slot again (at a gate it waits for the person without one, as
  before) and goes on from where it stopped, with the same pull requests and
  branches. For an interrupted turn, `ctx.thread_status(thread)` decides:
  when `exists` is true, the same thread receives the continue-after-stop
  prompt with the interrupted turn's own task; when false, a new thread gets
  that task unchanged. The task is the step prompt for a first turn, retry
  or provider continuation; for a repair it is the step prompt followed by a
  blank line and the repair request. This is not a failed try. A failed status
  read retries in process, then logs the failure inside the `thread.status.*`
  step before opening a help request; after help, it asks the platform again,
  repeating until it answers. If the sandbox is missing, Pixi posts a comment
  and starts a new thread. If the person already removed the stop label,
  every interrupted turn restarts immediately without waiting.
  Only removal of the stop label ends the wait, except for a newer run.
  When the label comes off, Canceled ends the run; other forbidden statuses
  are restored, and Triage is restored to its previous status first.

**ENG-123 stopped with pixi-stop**

1. You add `pixi-stop`; Pixi posts the stop comment, takes `pixi-working` off
   and frees its slot.
2. While the label is on, every change on the issue makes Pixi read it again.
3. You remove the label: Pixi reads the issue at once and goes on, or the
   status decides as described above.

Example: ENG-125's implementer has worked for 20 minutes when you add
`pixi-stop` at 11:20.

1. Pixi stops the turn and posts "⏹️ Stopped at once because of the
   `pixi-stop` label. Remove the label to continue from here.";
   `pixi-working` comes off, the slot goes to the next waiting issue.
2. You remove `pixi-stop` at 11:45. Pixi puts `pixi-working` back, takes a
   slot (or waits for one, with "⏳ **Waiting for a free slot.**") and
   asks about the interrupted thread. Its sandbox still exists, so the
   implementer continues there with the full task and instructions to check
   disk and remote history before carrying on. The branch and any pull
   request stay.

Example: ENG-125's implementer has worked for 20 minutes when you add
`pixi-stop` at 11:20. Its sandbox is cleaned up while the label is on.

1. Pixi stops the turn and posts "⏹️ Stopped at once because of the
   `pixi-stop` label. Remove the label to continue from here.";
   `pixi-working` comes off, the slot goes to the next waiting issue.
2. You remove `pixi-stop` at 11:45. Pixi puts `pixi-working` back, takes a
   slot (or waits for one, with "⏳ **Waiting for a free slot.**") and asks
   the platform whether the sandbox still exists. It does not, so Pixi starts
   the implementer in a new sandbox with its original task unchanged.
   Commits pushed before the stop stay; commits not pushed from the lost
   sandbox are gone. This is not a failed try.

Example: an automation adds `pixi-skip` to ENG-126 at 11:20, while Pixi
implements.

1. Pixi keeps going and posts "⚠️ The `pixi-skip` label was added by an app,
   not a person, so I keep going. To stop the run, a person has to add it."
   Nothing stops; the next check reads the label again and posts nothing.
2. If you really want to stop it, remove the automation's label first, then
   add `pixi-skip` yourself. Pixi stops at its next check with the ⏹️
   comment, as in the first example, and you remove your label to go on.

### A pull request merged by hand

You see "ℹ️ [acme/shop-api#1](…) was merged outside the workflow by @grace. The
workflow no longer changes it; reverting it, if needed, is up to a person."
Nothing to do. The pull request drops out of the run: no more CI wait, review,
fix, risk assessment or merge. When no pull request is left open, the run
ends with **Done** without Gate 2. If changes were asked for at Gate 2 and
every pull request was merged meanwhile, see the ⚠️ comment under
[Flow](#flow).

### After a mode switch

ENG-123 waited at Gate 2 when `MI_ISSUE_FORGE_MODE` went from `on` to `off`;
its run stopped without a comment. While the mode was `off`, Ada reviewed the
pull requests and added `pixi-review-approved`. When the mode goes back to
`on`, the forge receiver starts a `mode-resume` run, and you see "▶️ **Pixi is
continuing this issue.** The earlier run was stopped when mi-issue-forge's
mode changed; this run picks up where the issue is." Pixi waits at the old
Gate 2 without posting it again, takes Ada's approval and merges. Nothing to
do: a decision made while nothing ran counts. When the stopped run had saved
no state the new run may take over, the new run starts from the beginning at
once, without the grace period: "🤖 **Pixi started working on this issue.** I
will post a plan here for approval first.", the earlier pull requests closed
with the ♻️ comment, and a new plan at Gate 1 (see [Mode switch](#mode-switch)).

### Done, and the after-the-fact sample

With low risk and the auto merge on you see "⚖️ **Risk: low**", its reasons
and "Low risk: merging without human review.", then "✅ **Done, merged.**"
ending with "Risk: low. Approved: automatically, without human review (low)."
and the label `pixi-auto-merged`. A share of these issues
(`MI_ISSUE_FORGE_SAMPLE_RATE`, default 10%, picked by a hash of the issue id)
also gets `pixi-sampled` and the line "🔎 Selected for after-the-fact human
review (`pixi-sampled`). If it is wrong: revert PR and a new issue."

1. Review the merged pull requests on GitHub.
2. If something is wrong, revert the pull request on GitHub and open a new
   issue; Pixi does not revert.
3. Remove `pixi-sampled` after the review if you like; a new run on the issue
   removes it anyway.

### Triage on a started issue

A started issue cannot return to Triage. The forge receiver restores its previous status
while the mode is on or test; otherwise the forge does so at its next check or
resume. It comments why and the run goes on. For In Progress the comment is:

> This issue has already started, so it cannot go back to Triage. I moved it back to In Progress. Rollback is not supported: to start over, set this issue to Canceled and create a new issue.

To start over, set Canceled and create a new issue.

## Labels

The workflow looks up each label first in the issue's team, then in the
workspace. It never creates labels; see [Missing label](#missing-label).

| Label | Set by | Meaning |
|---|---|---|
| `pixi-skip` | person | Do not start, or stop before the next step; remove it to go on from there (see [Stop](#stop-pixi-stop-and-pixi-skip)). Only a person's label stops the run; an app's, or one whose author cannot be read, gets a ⚠️ comment and the run goes on. |
| `pixi-stop` | person | Stop at once, also a running agent turn; remove it to go on from there. Only a person's label stops the run; an app's, or one whose author cannot be read, gets a ⚠️ comment and the run goes on. |
| `pixi-plan-approved` | person | Gate 1: plan approved. Stays as a record until a new run starts. |
| `pixi-plan-changes` | person | Gate 1: re-plan from the comment next to it. Removed when the new plan is posted. It stays on a run closed at the gate limit. |
| `pixi-review-approved` | person | Gate 2: merge. Valid only for the current push. |
| `pixi-review-changes` | person | Gate 2: change the code as the comment says. Removed when the fixer has finished; if it pushed nothing (it only answered), a new Gate 2 follows without re-running CI, review and risk. Also removed when every PR had been merged by hand (see the paragraph on PRs merged by hand under [Flow](#flow)). |
| `pixi-human-review` | person | Always require human code review. |
| `pixi-priority` | person | Take a slot before other issues, also the slot of an issue waiting for CI or a person; the grace period stays unchanged (see [Priority](#priority-pixi-priority)). Stays on; no run removes it. |
| `pixi-needs-input` | workflow | A question is waiting; remove after answering. |
| `pixi-plan-ready` | workflow | The plan waits for approval. |
| `pixi-plan-check-failed` | workflow | The automatic plan check failed in every round (`MI_ISSUE_FORGE_PLAN_MAX_ROUNDS`, default 2); a person decides. |
| `pixi-needs-human` | workflow | At the plan gate limit this marks a closed run; removing it does not continue the run. Stuck; help, then remove the label. |
| `pixi-review-ready` | workflow | Pull requests wait for human review. |
| `pixi-risk-low` / `-medium` / `-high` | workflow | Risk level, exactly one at a time. |
| `pixi-auto-merged` | workflow | At least one PR merged by the workflow without human review. Stays until a new run starts on the issue, which removes it. |
| `pixi-sampled` | workflow | Picked for after-the-fact human review. A person may remove it after the review; a new run on the issue removes it in any case. |
| `pixi-working` | workflow | Pixi is working on the issue: on for the whole run, from **In Progress** to the end, also while it waits for CI, GitHub, a model provider or a slot. Off while Pixi waits for a person: while a human-gate label is out (`pixi-plan-ready`, `pixi-review-ready`, `pixi-needs-input`, `pixi-needs-human`) and during a comment request (`pixi-plan-changes` or `pixi-review-changes` without a comment), back on when the run goes on after the person's reaction; a help request opened while another gate waits keeps it off until the run goes on after both. Off at the end (before **Done**), while the run stops for `pixi-stop` or `pixi-skip` and when a closed issue ends it; after a stop or skip label comes off it goes back on, wherever the run stopped (a stop noticed at a gate, including a saved decision gate on resume, keeps it off until that gate's decision completes, though a saved Gate 2 the run leaves because a head moved is over, so its label goes on before the CI phase; a run that has not started yet, such as one still waiting for its first slot, gets it only when it starts); a failed removal there is logged (`mi_issue_forge_label_failed`) instead of asking a person. A run that a newer run superseded leaves it to that run. A run that dies leaves it on: the next run on the issue removes it with the other old `pixi-*` labels, a run resumed after a mode switch goes on with it, a resume that finds the issue closed takes it off, and one that finds a person's `pixi-stop` or `pixi-skip` takes it off while it waits before any clean-up or step of the saved phase; the issue holds no slot or queue place during that wait, including its predecessor's (see [Stop](#stop-pixi-stop-and-pixi-skip)). |

```mermaid
flowchart TD
  ST[Start: slot taken, In Progress] --> ON[pixi-working on]
  ON --> W[Agent turns, CI, review, risk,<br/>merge, waiting for a slot]
  W --> G{Waits for a person?<br/>plan-ready, review-ready,<br/>needs-input, needs-human<br/>or a comment request}
  G -- yes --> OFF[pixi-working off while the person is asked]
  OFF -- "the person reacts, the run goes on" --> ON
  G -- no --> W
  W -- "person adds pixi-stop: interrupt running turn" --> STOPPED[pixi-working off, slot freed]
  W -- "person adds pixi-skip: next step only" --> STOPPED
  STOPPED -- "label removed after a turn interrupt" --> TS{Thread sandbox exists?}
  TS -- yes --> SAME[Same thread: continue prompt with own task]
  TS -- no --> NEW[New thread: own task unchanged]
  SAME --> ON
  NEW --> ON
  STOPPED -- "label removed between steps" --> ON
  W -- "the end or a closed issue" --> END[pixi-working off]
```

The label follows the run as above. A help request inside a waiting gate
keeps it off; only when the run goes on after both does it come back.

Gate labels count only when a person changed them: the workflow checks the
issue history and rejects changes made by the workflow's own API key, apps or
bots. For Gate 1 and Gate 2 the person must have added the decision label
after the gate was posted (the workflow clears a gate's decision labels before
posting it); a bot's label is removed again. For questions and help requests
the person must have removed `pixi-needs-input` / `pixi-needs-human`; a bot's
removal is undone (the label is put back) with a comment.

## How the parts talk

```
Linear ──signed webhook──▶ forge receiver ──POST /api/workflows/runs[/{id}/cancel]─▶ api-rs ──▶ mi_issue_forge
                       │      ──POST /api/workflows/events (mi-issue-forge-signal)─▶   (wait_for_event)
                       │      ──POST /api/workflows/topics/ring (issue topic)─▶ (bell)
                       │      ──GET /api/workflows/runs?…&state=active (mode switch)─▶
                       ▼
             src/forge.ts: replace/start runs, gate signals, issue topic rings
             src/mode-sweep.ts: mode switch (stop, stopped list, resume)
GitHub ──signed webhook──▶ forge receiver ──POST /api/workflows/topics/ring (CI head topic)─▶ api-rs
```

- **Run marker.** Once a run starts it posts `` `mi-issue-forge-run:<run-id>` ``.
  Triage starts a run only for an issue that never started. A run that sees a
  newer run marker stops silently.
- **Gate marker.** A gate comment ends with `` `mi-issue-forge-gate:<run>:<kind>-<n>` ``. The forge receiver finds gates by their markers and emits `mi-issue-forge-signal`; the workflow instead subscribes a fresh bell to the issue topic before each read. The forge receiver rings that topic for every admitted state, label and comment change of a handled issue. The bell is a hint to read again. Markers count only on a comment's last line and never in a quote.
- **Known limit: 2,000 comments.** The forge receiver reads at most 20 pages of 100
  comments per webhook, in Linear's order, and logs
  `mi_issue_forge_comments_truncated` (warn) if there are more. The bell needs
  no marker, so this limit affects Triage handling: it may find an older run
  marker or none and stop an older run instead of the current one, which stops
  when it sees the new run's marker. The workflow itself reads up to 5,000
  comments; beyond that a comment read fails and asks a person.
- **Priority label.** The forge receiver rings the issue topic when `pixi-priority`
  changes, waking the slot wait to read the issue and its label history.
- **Lost webhooks.** Gates have no timed re-check; a lost issue ring leaves the
  gate waiting until another ring or its slot hold expires. The receiver can
  recover missed Linear changes from its checkpoint, subject to the recovery
  limits in its README. It requests replay of failed GitHub deliveries when
  configured; CI also falls back to an hourly read while running.
- **CI ring.** The forge receiver rings the head topic on every CI delivery. Pixi
  subscribes before reading the issue, head and checks; a ring prompts a new look.

The contract lives in `events.py` and in porta under
`services/mi-issue-forge-ingress/src/forge.ts` and `src/mode-sweep.ts`.

## Mode switch

Only a change of `MI_ISSUE_FORGE_MODE` is a switch; a changed
`MI_ISSUE_FORGE_TEST_ISSUES` or `MI_ISSUE_FORGE_TEAM_KEYS` is not, but the
current filters always decide what is resumed.

**Forge receiver (porta).** The receiver keeps the last mode it applied, a
switch number and a list of stopped issues in its own Postgres tables
`mi_issue_forge_mode` and `mi_issue_forge_suspended`. A switch is a receiver start with another
`MI_ISSUE_FORGE_MODE` than the stored one. Step by step
(`services/mi-issue-forge-ingress/src/mode-sweep.ts`):

1. It takes a database advisory lock first, so only one sweep runs at a time.
2. On the very first start (no stored mode) it only stores the mode: nothing
   is stopped or resumed. The same mode with no unfinished sweep: nothing to
   do, running runs go on.
3. Another mode: the switch number goes up and the start of the sweep is
   stored as the cutoff.
4. It lists the running `mi_issue_forge` runs
   (`GET /api/workflows/runs?workflow_name=mi_issue_forge&state=active&limit=1000`;
   api-rs lets the `mi-issue-forge-ingress` identity list only this workflow).
   Every run created before the cutoff is stopped, whatever its team or test
   list: its issue goes on the stopped list first (with the run's task id and
   its own `resume_owners`), then the run is cancelled. With two runs on one
   issue the newest is recorded and both are cancelled. A run this switch
   resumed is never stopped by it.
5. In mode `off` every stopped issue stays on the list; nothing is read from
   Linear. Otherwise each stopped issue is read from Linear: a finished,
   deleted or unknown issue leaves the list; one the current filters (test
   list and team keys) do not handle stays for a later switch; any other gets
   a `mode-resume` run (idempotency key
   `mi-issue-forge:linear:<issue id>:resume:<switch number>`, with the task ids
   of all the stopped runs that get a continuation as `resume_stopped`) and
   leaves the list.
6. Every api-rs call and Linear read has a 3-second limit. A failed or slow
   call ends the attempt (`mi_issue_forge_sweep_failed`, error level); one
   unreadable issue does not stop the others but keeps the switch unfinished.
   There is no retry timer: after the setup check succeeds, startup attempts a
   sweep; after a failure, the next signature-valid Linear or GitHub delivery
   triggers another attempt, and the attempt that succeeds finishes the
   switch. A completed switch logs `mi_issue_forge_sweep_done`.

A receiver restart attempts an interrupted sweep and can trigger Linear
recovery from its checkpoint; see the receiver README for recovery limits. A run whose issue the new
filters no longer handle, but that was created after the cutoff, keeps
running without issue rings. Its slot wait still wakes on slot writes and run
ends. Its gates notice a decision only when their slot
is due back; its CI wait still wakes on the forge receiver's rings and the hourly read.
A gate without a slot or a stop wait waits until the next mode
switch stops the run, which is not resumed while the issue is outside the
filters. The gate gives its slot back after 10 minutes. For example, if
ENG-123 waits at Gate 1 and is removed from `MI_ISSUE_FORGE_TEST_ISSUES`,
adding `pixi-plan-approved` sends no ring and it waits until the next switch. A
cancelled run does not give its slot back: a resumed run takes it over (and
keeps its yielded precedence and queue position, while an ordinary queue
entry goes). While the resumed run waits for a person's stop label, the
issue holds no slot or queue place, including its predecessor's. Otherwise
another run frees the slot or queue place when it
looks and finds the owner inactive, except that the other resumed runs of the
same switch leave it to the stopped run's continuation until its `continuing`
marker identifies an inactive run outside the switch's `resume_stopped` list
(see [Concurrency limit](#concurrency-limit)).

**The workflow.** A run saves its state in the workflow key-value store (key
`<tracker>:<issue id>`) at every phase boundary: `planning`, `plan_gate`,
`implementing`, `loop` (CI, review, risk), `review_gate` and `merging`,
together with the gate it waits at. The state is deleted when the issue is
done, and when the run finds the issue closed
(Done or canceled) at a gate, at the check before a step, while it waits for a slot, or when it resumes. State steps are counted apart from the other
steps, so a run started before state saving existed replays with the same step
names. The saved state names its owner: the task id of the run that saved it.
It also holds `implementer_checks`, the implementer's reported checks by
repository. The last round that reports a repository replaces its checks;
later implement turns replace only the repositories they report. Fixer and
reviewer checks do not enter this field.

```mermaid
flowchart TD
  A[Receiver starts after setup check] --> LK[Database lock: one replica sweeps]
  LK --> B{Stored mode?}
  B -- "none: the first start" --> B0[Only stores the mode]
  B -- "the same, no sweep interrupted" --> Z[Nothing to do: running runs go on]
  B -- "another mode, or a sweep interrupted" --> D[Every running mi_issue_forge run<br/>created before the cutoff: its issue<br/>goes on the stopped list, then it is cancelled]
  D --> OF{Current mode off?}
  OF -- yes --> K0[Every stopped issue stays on the list]
  OF -- no --> G{Stopped issue read from Linear:<br/>in the current filters, not finished?}
  G -- "finished, deleted or not found" --> J[Leaves the list]
  G -- not in the filters --> K[Stays for a later switch]
  G -- "read failed or over 3 s" --> RT[Stays; the switch stays unfinished;<br/>retry on the next start or signed delivery]
  G -- yes --> H[New run: trigger mode-resume,<br/>resume_task, resume_owners, resume_stopped]
  H --> I{What does the issue show?}
  I -- Done or canceled --> I1[Saved state deleted, nothing to do]
  I -- otherwise --> L{Saved state whose owner is<br/>resume_task or in resume_owners?}
  L -- no, never started in Triage --> I3[Fresh run with grace period]
  L -- no, started in Triage --> I4[Re-read, previous status and comment]
  I4 -- Done or Canceled --> I1
  I4 -- otherwise --> WN
  L -- no, otherwise --> WN[Waits out a person's pixi-stop or pixi-skip;<br/>no slot or queue place for this issue,<br/>including its predecessor's]
  WN --> N[Fresh start without the grace period:<br/>old labels removed, In Progress,<br/>start comment, cleanup, new plan, Gate 1]
  L -- yes --> O[State loaded;<br/>takes over the stopped run's slot, if it has one;<br/>continuing comment with its own run marker,<br/>state saved under its own task id]
  O --> IT[Triage on a started issue: re-read,<br/>previous status and comment; Canceled ends,<br/>forbidden status goes to In Progress with comment]
  IT -- Done or Canceled --> I1
  IT --> P[Open question, help request or<br/>comment request waited out]
  P --> I2[Waits out a person's pixi-stop or pixi-skip<br/>before any clean-up or step of the saved phase;<br/>no slot or queue place, including its predecessor's;<br/>at a decision gate that still waits, its decision puts pixi-working back on and takes the slot back]
  I2 --> Q[Goes on from the saved phase;<br/>a resumed Gate 2 whose head moved is over:<br/>pixi-working goes on before CI]
  Q --> ST{Saved stopped turn: matching role and base label<br/>during implementation, the first pass of loop,<br/>Gate 2 changes fix or merging conflict turn?}
  ST -- "no saved stopped turn" --> QN[The phase goes on as usual]
  ST -- yes --> SB{Interrupted turn's sandbox still exists?}
  SB -- yes --> SC[Same thread: continue-after-stop prompt<br/>with the turn's own task; implementation keeps its branch and PR]
  SB -- no --> SN[New thread: the turn's own task unchanged;<br/>implementation comments, drops its old branch and PR]
  SC --> SD[Only the matching turn clears its saved key,<br/>when that turn returns]
  SN --> SD
  ST -- "resumed Gate 2 or merge returns to loop: head moved" --> SX[Drop the saved stopped-turn key]
  ST -- "first pass ends without a matching turn" --> SX
```

A `mode-resume` run gets three inputs from the forge receiver:

- `resume_task`: the task id of the run the receiver stopped;
- `resume_owners`: a JSON array of the task ids whose saved state it may take
  over: the stopped run's task id first, then, when the stopped run was a
  `mode-resume` run itself, that run's own `resume_owners`;
- `resume_stopped`: a JSON array of the task ids of every run the switch
  stopped that gets a continuation. At a slot look their entries stay
  untouched unless the issue's `continuing` marker names an inactive run
  outside this list; then the owner is checked normally and the stale marker
  is removed. A marker that names a run of this list is a leftover from the
  switch before, so the listed entry stays protected.
  The marker is written before the continuation reads saved state and cleared
  when the run ends or leaves for good; giving its slot back at a gate keeps
  it.
  Missing or malformed, `resume_stopped` is empty, and the
  run asks about every other issue's owner.

It resumes only state whose owner is one of them, never state another run
saved. A resumed run takes the state over (saves it under its own task id)
right after its continuing comment, so the next switch stops it and names it
in `resume_task`. A resume run stopped before that leaves the state with its
predecessor, which the next resume run still finds through `resume_owners`.

The run first reads the issue: on Done or Canceled it finishes any pending
status comment from eligible saved state without changing the status, then
deletes the state and ends. If delivery fails, the help request keeps the
pending comment saved until it can be posted. It then loads state before handling Triage. With state, takeover
comes first, then the previous status and comment are restored. Without state,
history determines whether the issue started: a started issue is restored and
starts as a returning issue; one that never started gets a fresh grace period.
A person's
`pixi-stop` or `pixi-skip` makes it wait before any clean-up or step of the
saved phase (see [Stop](#stop-pixi-stop-and-pixi-skip)), so the stopped run's
branch and pull request stay. With saved state, this wait follows the state
load, `slot.adopt`, the continuing comment,
`state.save`, and any open question, help request or comment request being
waited out. Without saved state, it comes before the fresh start. While it
waits for the label, the issue holds no slot or queue place, including its
predecessor's; its continuing marker stays because the run is alive. At a
saved decision gate that still waits, `pixi-working` stays off when the stop
label comes off, and the gate's decision puts the label back on and then
takes a slot back. A saved Gate 2 whose heads moved is over: the run puts
the label on before its CI phase.

A mode-resume run that ends on a closed issue before it started
reports `skipped` with reason `finished` and takes the `pixi-working` label
off. Then it loads the saved state (a failed load asks a person with
`pixi-needs-human` and tries again). Without state it may take over (nothing
saved, a save that failed, or state another run saved) it starts from the
beginning after waiting out a person's stop label, without the grace period
after the Triage and history checks described above: it
waits for a slot as a returning issue (see [Concurrency
limit](#concurrency-limit)), removes the old `pixi-` labels (all except
`pixi-skip`, `pixi-stop`, `pixi-human-review` and `pixi-priority`), sets **In Progress**, posts the start comment,
cleans up after earlier runs (which also closes the stopped run's open pull
requests, see [Cleanup of an earlier run](#cleanup-of-an-earlier-run)) and
writes a new plan for Gate 1. With such state it goes on
with a `pixi-working` the stopped run left (a gate it waits at first takes it
off; otherwise it puts the label on, unless a person's `pixi-stop` or
`pixi-skip` is on the issue), then posts "▶️ **Pixi is
continuing this issue.** The earlier run was stopped when mi-issue-forge's
mode changed; this run picks up where the issue is." with its own run marker,
saves the state under its own task id, waits out any open question, help
request or comment request, then waits out a person's stop label as above
and continues from the saved phase.

A turn interrupted by a person's stop saves `{role, label, thread}` in the
state's top-level `stopped_turn`, before waiting. The restarted turn consumes
it only if its role and base label match the saved turn, and clears it when
that turn returns: a run a mode switch stops inside the restarted turn keeps
the key for its continuation.
A mode-resume run uses it only during the first pass of the resumed phase:
`implementing`, `loop`, the Gate 2 `changes` fix in `review_gate`, or the `merging` conflict
turn. On a matching turn, `thread_status` chooses the same-thread
continue-after-stop prompt or the turn's own task unchanged on a new thread.
Other turns do not consume or clear it, but a person's stop of another turn
replaces it with that turn's own key. The key is dropped when a resumed
Gate 2 or merge returns to the loop because a head moved, and after the first
pass if no matching turn came. Implementation takes a slot before asking; it keeps the stopped branch and PR if the sandbox exists, otherwise it comments and starts on a new branch. Phase behavior:

- an open question, help request or comment request is waited out first (an
  answer given while nothing ran counts), then the phase starts again. What the asking
  agent gets: the planner, the implementer, the security fixer and the
  change-request fixer read the answer in the discussion of the issue, which
  their prompts show. A question the re-planner of a failed plan check asked
  starts the planning phase over: a new planner reads the answer in the
  discussion. At Gate 2 the change-request fixer is treated like the
  re-planner below: when it asked and the run was resumed, the answers (the
  ones given before the stop and the one given while nothing ran) are its
  answers, not change requests (R1, R2, …). The CI
  fixer's and the conflict fixer's prompts show no issue discussion (only the
  comments since the run's latest help request), so they get the
  answers of the interrupted turn (the ones given before the stop and the one
  given while nothing ran) as the answers of their next turn, exactly like an
  answer given while the run waited. The answers are saved with the state and
  dropped at the end of the pass that resumed: when that pass needs no CI fix
  or conflict turn any more (a person fixed it meanwhile), they are not used.
  Only a question still open at the stop is waited out and answered this way:
  once a question or help request is over, the saved state no longer holds it,
  so a resume never waits for it again or hands its old answer to a later turn.
  The re-planner of Gate 1 (`pixi-plan-changes`) gets them the same way, as its
  answers: the resumed run goes back to the old Gate 1, where
  `pixi-plan-changes` still stands, and only the comments from before the
  question are the change requests, so the answer is not counted as one;
- at Gate 1 or Gate 2 it waits at the gate the stopped run posted, without
  posting it again, so a decision made while nothing ran counts (a
  `pixi-review-approved` added during `off` approves);
- a push to a pull request since its review sends the run through CI and
  review again; at Gate 2, `pixi-review-ready` comes off before it goes back to
  CI;
- during implementation, a saved key makes the run take a slot before asking
  whether the sandbox exists. If it does, the stopped branch and its pull
  request remain; if not, a comment announces a new sandbox and branch and
  the old branch and pull request are dropped. Without a saved key the old
  branch and pull request are dropped as before. A kept branch counts as a
  change only when it has commits ahead of its base. GitHub cleanup failures are
  retried and then sent to a person with `pixi-needs-human`;
- while merging it merges, provided the issue is still open. If the mode
  switch stopped it after the issue became Done, the forge receiver starts no
  continuation and `resume()` ends on a completed issue. Remaining pull
  requests stay open without a comment. Follow the numbered manual steps in
  [Merge](#merge) to merge or close them by hand. For an open issue, a merge
  the stopped run asked for counts as its own.
  That holds only while GitHub has not answered: once the request was refused
  or failed (the run then asks for help with `pixi-needs-human`), a merge a
  person makes by hand is recorded as merged outside the workflow, also after
  a stop at that help request. A stop between the saved marker and GitHub's
  answer cannot tell whether the request got through, so a merge found then
  counts as the workflow's own.

ENG-123 was stopped with pixi-stop during the implementation, then the mode changed:

1. You remove pixi-stop.
2. The run waits for a slot if none is free.
3. It asks whether the sandbox exists.
4. If it exists, the implementer continues on the same branch; nothing to do for you.
   If it is gone, you see "The sandbox is gone, so the implementation starts again in a new sandbox on a new branch.", the old pull request is closed, and there is nothing to do for you.

A run stopped while it finishes (after the last merge) is resumed too, because
the Done status is the last step: the labels `pixi-auto-merged` and
`pixi-sampled` come first, then the summary comment, which the resumed run does
not post again when the issue already has one since the newest run start, and
then the status and the end of the saved state.

What only the run knows (GitHub and the tracker do not show it) is saved at
once, so a stop does not lose it:

- an agent-resolved merge conflict: the state is saved when the conflict turn
  starts and when it ends, and a resumed run that finds a pull request head
  moved since a conflict turn started counts the conflict as resolved by the
  agent (no auto merge, a person checks it at Gate 2);
- the review's findings, the skipped correctness ones included: saved once per
  review turn, right after the turn ends (all its rounds together) and before
  the CI wait that follows the reviewer's push, so a stop during that CI wait
  does not lose them. The resumed review is asked about the earlier skipped
  findings again, and an unfixed one still rules out the auto merge. A round
  that ends blocked or with a push mismatch (the reviewer cannot ask a
  question) makes the turn wait at that help request before the turn ends, so
  its findings are not saved yet: a stop
  while the run waits there loses the skipped findings of the rounds of that
  turn, and the resumed review turn does not know them.

Examples: ENG-123 waits at Gate 2 (open PR, `pixi-review-ready`). `test` →
`on`: its run stops and a new one starts right away, waiting for the review at
Gate 2. `on` → `off`: the run stops and nothing starts. Later `off` → `on`:
ENG-123 continues at Gate 2 by itself, though nothing ran at the switch. `on`
→ `test` with `["ENG-123"]`: ENG-123 continues; ENG-130's run stops and stays
stopped, because it is not on the list. Slots: ENG-123 and ENG-130 each hold
a slot when `on` → `off` → `on` stops both runs, and both issues are handled
again. The forge receiver starts both `mode-resume` runs at almost the same moment and
gives each the task ids of both stopped runs as `resume_stopped`. ENG-130's
run looks at the slot record first and finds ENG-123's slot with a cancelled
owner: it neither asks about it nor drops it, because ENG-123's own run takes
it over a moment later. If ENG-123's run ends first without taking it over
(the issue was closed in those seconds), it removes the slot entries of its
issue that its stopped predecessor left.
If instead ENG-123's continuation writes its `continuing` marker and then
fails or is cancelled before adoption (including while it waits at a help
request), the task-end ring wakes ENG-130, which finds the continuation inactive, checks the
listed owner normally and drops its dead slot and the stale marker. Without
a marker, or while ENG-123's continuation is active, the slot stays protected.
A marker of an earlier switch is no continuation either: ENG-123's
continuation from the switch before took its slot over and wrote its marker,
then the next switch cancelled it, so the marker names a run that switch
lists. ENG-130's look keeps ENG-123's slot protected and drops only the stale
marker, until ENG-123's new continuation writes its own.

## Durability

The handler is replayed from the start after every suspension, so:

- every Linear, GitHub and agent call runs inside a checkpointed step with a
  deterministic name; a failure is checkpointed as a value (never raised out
  of the step), so a replay takes exactly the same path;
- waits with a timeout run inside a step, because the runtime does not record
  a timeout;
- the `MI_ISSUE_FORGE_*` configuration is snapshotted in the first step of the run, so
  changing a variable affects new runs only;
- wall-clock time is only read inside steps, and sampling hashes the issue id;
- the run's resumable state goes to the workflow key-value store
  (`ctx.kv_put`) inside a step, and a failed save is logged
  (`mi_issue_forge_state_failed`, error level) without stopping the run. The
  log call runs inside the step too, so it happens once, when the save fails,
  and not again each time the handler replays that step;
- the state saves and deletes (the state load of a `mode-resume` run uses the
  main numbering, which only such runs have), the `pixi-working` label steps
  (`working.run.*`; their name changed when the label started to follow the
  whole run, so a run started earlier does not take their checkpoints for its
  own),
  the reads of the comments since the latest help request (`help.comments.*`)
  and of the discussion read again for a step's next try (`help.discussion.*`),
  the stop-label author reads (`stop.actor.*`, who added a stop label),
  the slot steps (`slot.*`), the issue reads right before every agent turn
  (`stop.before_turn.*`) and the sandbox checks after an interrupt
  (`thread.status.*`) are numbered on their own, so adding
  them left the names of every other step unchanged and a run started before
  they existed replays with the names it checkpointed. Separate numbering
  does not guarantee the same path: a run started before this interrupt
  deploy has no `stop.before_turn.*` checkpoints, so replay reads the live
  issue before turns it already checkpointed and could leave its checkpointed
  path. Stop runs in flight with the mode switch before this deploy and
  resume them after it (see [Rollout](#rollout)). The slot steps also affect replay:
  a run started before the concurrency limit takes
  its first slot when it replays its start, and having to wait for one would
  change its path. Stop such runs with the mode switch before the deploy that
  brings the limit and resume them after it (see [Rollout](#rollout)). The continuing
  marker is the first slot step of a `mode-resume` run
  (`slot.continuing.set`), so a run started before it existed would replay its
  later slot steps under shifted names: a `mode-resume` run must not be in
  flight across that deploy either. The mode switch before the deploy stops
  every run, so its `off` step already ensures this.
  The review turn's CI reads (`ci.read.*`) are main-counter steps, so a run
  in flight across this deploy gets different names for every later step;
  this is another reason to stop runs with the mode switch around this deploy.
  Closing superseded pull requests (`github.pr.supersede.close.*`) adds
  main-counter steps: a run that closes one gets different names for every
  later step. This is another reason to stop runs with the mode switch
  around this deploy.

This deploy renames gate and stop waits, changes slot waits to `slot.wait.NNNN`
bell waits, removes the CI settling and re-run sleeps, and adds
`bell.subscribe.*` and `github.pr.head.*` steps;
stop runs in flight with the mode switch before deploying and resume them after it.

## Rollout

This forge needs a porta release with all of these capabilities:

- `ctx.subscribe_bell` and platform bell delivery are required; without them
  each gate or stop wait fails and asks a person. The forge receiver must ring the issue
  topic through `POST /api/workflows/topics/ring`.
- The forge receiver must ring the CI head topic for CI deliveries and request
  replay of failed GitHub deliveries when replay is configured.
- `ctx.run_status` is a hard requirement: without it, every slot lookup that
  finds another issue's entry fails and asks a person.
- Conditional `ctx.kv_put(..., expected=..., notify_slot=...)` in the Python workflow host
  and conditional `ctx.kv.put` in api-rs are required for slot writes. An
  older api-rs makes writes unconditional; an older host rejects `notify_slot`,
  so every slot step fails and asks a person.
- `ctx.thread_status` is required to inspect interrupted turns; without it,
  every interrupt opens a help request.
- The `interrupt_on` turn argument is required; without it, every turn fails
  because the platform rejects the unknown argument.
- The platform must ring `task_end` when a run ends. The forge receiver must send the
  `resume_stopped` input and stop events (including the `pixi-stop` turn interrupt).

Follow this sequence once for the deployment; [Durability](#durability)
explains why runs must be stopped:

1. Record the current `MI_ISSUE_FORGE_MODE` and follow the receiver README's
   one-time handoff: turn off the old sweep, confirm no run is active, and
   migrate the sweep state while both writers are stopped. Start the receiver
   in `off` and verify its health and migrated state.
2. Inspect open GitHub pull requests whose head branches use the configured
   `MI_ISSUE_FORGE_BRANCH_PREFIX` (default `mi-issue-forge/`) and check their linked
   issues. For each Done issue, merge or close the remaining pull request by
   hand. A run stopped after Done in the merge window gets no continuation
   or comment (see [Merge](#merge)).
3. Deploy the porta release with all the capabilities above.
4. Deploy this workflow branch.
5. Restore the previous mode by restarting the forge receiver with the recorded
   value. The stopped issues handled by that mode receive continuations;
   completed issues do not.

## Setup

The code lives in two repositories: this workflow in `mimukodik-overlay`, and
the forge receiver plus the api-rs permission change in `mimukodik/porta`.

1. **api-rs and the workflow host (porta).** Deploy with this change: the
   `MI_ISSUE_FORGE_INGRESS_API_KEY` identity `mi-issue-forge-ingress` may emit
   only `mi-issue-forge-signal`, ring only `linear_issue` and `github_ci`, and
   start, cancel and list runs of the `mi_issue_forge` workflow only (its ingress spec in `auth.rs` names it). Keep
   `apiRs.workflowHostSandbox=true` (default). The required porta release
   provides `ctx.run_status`, conditional `ctx.kv_put(..., expected=..., notify_slot=...)`,
   `ctx.subscribe_bell`, task-end rings, `ctx.thread_status` and the
   `interrupt_on` turn argument, plus the receiver's `resume_stopped` input and stop events.
   See [Rollout](#rollout) for each missing-capability consequence and the
   numbered deployment sequence; follow that sequence before continuing here.
2. **Workflow principal.** The host runs as `workflow-mi-issue-forge`. The
   code sends placeholders (`LINEAR_API_KEY`, `GITHUB_TOKEN`); iron-proxy puts
   the real credentials in.
   - **Linear.** Not the `linear` tool: give the principal the existing
     mi-issue-forge Linear app's OAuth credential (`LINEAR_MI_ISSUE_FORGE_OAUTH`,
     client credentials, host `api.linear.app`). The token never reaches the
     workflow host. How it gets into the request:
     1. The Linear client reads `secret("LINEAR_API_KEY", "")` from the SDK
        (`linear_tracker.py`, `LinearHttpClient`). The workflow host gets only
        a placeholder for that name, not the token.
     2. It sends that placeholder as the whole value of the `Authorization`
        header (no `Bearer` prefix) with every GraphQL request, a POST to
        `https://api.linear.app/graphql`.
     3. iron-proxy (`oauth_token`) sees the placeholder in the outgoing request
        and replaces it with `Authorization: Bearer <token>`, where `<token>` is
        the access token of the Linear app's OAuth credential.

     When `secret()` gives nothing for that name (its default is empty), the
     run fails right after its configuration step with
     `LINEAR_API_KEY is not available to the workflow`. The key belongs to the
     app, so label changes made by people count as human; only changes by the
     workflow's own key, by apps and by bots do not (see Gate labels above).
   - **GitHub.** The workflow calls GitHub as a mimukodik organization GitHub
     App; its pull requests are authored by `mi-issue-forge[bot]`. App
     permissions: Metadata read, Contents write, Pull requests write, Actions
     write (re-running failed jobs), Checks read, Commit statuses read; install
     it on the organization. In the Console, create a GitHub App broker
     credential (grant `github_app`, with its own fields: the App ID, the
     installation ID, and the App's PEM private key).
     The Console token broker renews the one-hour installation token before it
     expires. Then create a static secret with a `token_broker` source on that
     credential, in replace mode (`proxy_value` `GITHUB_TOKEN`, header
     `Authorization`), with the rule host `api.github.com`, path
     `/repos/<owner>/*`, methods GET, POST, PATCH, PUT and DELETE. With the App
     token the workflow reads the Checks API; a 403 there means the App lacks
     Checks read, and the workflow falls back to the GitHub Actions runs.

   Grant both secrets to the principal, in the Console or with
   `cargo run -p centaur-perms -- principals grant workflow-mi-issue-forge --secret <secret id>`.
   See `docs/pages/secrets/advanced-permissioning.mdx` for registering secrets.

3. **Agent principal.** Set `MI_ISSUE_FORGE_AGENT_PRINCIPAL` to a principal whose GitHub
   token can only push (Contents read/write, Actions read for CI logs) — no Pull
   requests or Issues write, so agents cannot comment on GitHub even by mistake.
   Without it, porta registers a new principal for every agent session, named
   after its thread key (`thread-<thread key>`), which has no grants, so the
   agents cannot clone private repositories or push.
   **Agent committer.** The sandbox sets the forge principal's author and
   committer to `mi-issue-forge[bot] <347982630+mi-issue-forge[bot]@users.noreply.github.com>`.
   The workflow's `MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL` default matches that
   address to identify the reviewer's own pushes. Pixi's sandboxes keep their
   own identity.
   **Sandbox tools for UI changes.** The agents' sandbox needs a browser, the
   `chrome-video-recorder` MCP, the `ux-verification` and
   `chrome-devtools-screencast` skills, and the `linear` CLI with Linear access
   (`linear upload <path> --json` puts the recordings into Linear). Without
   them a UI change still goes on, but its recordings are reported missing.
   **Sandbox Claude Code settings.** With `MI_ISSUE_FORGE_HARNESS=claudecode`
   the agents' Claude Code needs these settings in its `env` (on Berek the
   `env` block of `CLAUDE_CONFIG_OVERLAY` in `apps/berek/values.yaml`):
   `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, so Claude Code waits for every
   subagent: a turn runs in print mode and ends when the model stops to wait
   for background work, so the reviewer's finder results would arrive after
   the turn (the reply then reads "Waiting for ... results", and the
   workflow sends its repair prompt in the same sandbox);
   `BASH_DEFAULT_TIMEOUT_MS=600000`, 10 minutes for a command the model
   gives no timeout (without the background a command that reaches its
   timeout stops). The longest timeout the model may ask for
   (`BASH_MAX_TIMEOUT_MS`) is not set there: porta's api-rs writes it into the
   overlay from the platform's run limit (`SESSION_REQUESTER_MAX_DURATION_SECS`,
   24 hours on Berek), so a command may last as long as the agent turn, and
   the turn as long as that limit; the forge sets no time limit of its own.
4. **Forge receiver (CI webhook).** Install the forge GitHub App on the
   repositories and subscribe it to **Check run**, **Check suite**, **Workflow
   run** and **Status** events at `/api/webhooks/mi-issue-forge-github`.
   Set `MI_ISSUE_FORGE_CONSOLE_URL` and `MI_ISSUE_FORGE_REPLAY_API_KEY` to
   enable replay. The receiver requests a Console scan at startup and after
   each signature-valid GitHub delivery with a GUID. Console requests redelivery
   of failures from the last three days with no successful attempt and no
   previous redelivery request.
5. **Linear.** Enable Triage for the teams. Create the 19 `pixi-` labels
   before the first run, with the name, color and description below (the
   `LABEL_SPECS` of `labels.py`): in every team Pixi works in, or once as
   workspace labels, which every team sees (the workflow looks in the issue's
   team first, then in the workspace). The forge never creates labels. With
   the forge on or test, the forge receiver checks at its start that every configured
   team has all 19; setup errors are reported in health and stop Linear handoff.
   A label deleted later causes a help request (see [Missing label](#missing-label)). Use issue identifiers as
   usual; the PR title is `<KEY>: <title>` and the body references the issue
   with `Refs <KEY>`.

   | Name | Color | Description |
   |---|---|---|
   | `pixi-skip` | `#E2A03F` | Pixi: do not start, or stop before the next step; remove to continue. |
   | `pixi-stop` | `#E2A03F` | Pixi: stop at once, also a running agent; remove to continue. |
   | `pixi-plan-approved` | `#E2A03F` | Pixi gate 1: the plan is approved. |
   | `pixi-plan-changes` | `#E2A03F` | Pixi gate 1: change the plan (see comment). |
   | `pixi-review-approved` | `#E2A03F` | Pixi gate 2: the code is approved for merge. |
   | `pixi-review-changes` | `#E2A03F` | Pixi gate 2: change the code (see comment). |
   | `pixi-human-review` | `#E2A03F` | Pixi: always require human code review. |
   | `pixi-priority` | `#E2A03F` | Pixi: take a slot before other issues. |
   | `pixi-needs-input` | `#8A93A6` | Pixi asked a question; remove after answering. |
   | `pixi-plan-ready` | `#8A93A6` | Pixi: plan waits for approval. |
   | `pixi-plan-check-failed` | `#8A93A6` | Pixi: the automatic plan check failed in every round; a person decides. |
   | `pixi-needs-human` | `#8A93A6` | Pixi is stuck; remove after helping. |
   | `pixi-review-ready` | `#8A93A6` | Pixi: pull requests wait for human review. |
   | `pixi-risk-low` | `#8A93A6` | Pixi risk level: low. |
   | `pixi-risk-medium` | `#8A93A6` | Pixi risk level: medium. |
   | `pixi-risk-high` | `#8A93A6` | Pixi risk level: high. |
   | `pixi-auto-merged` | `#8A93A6` | Pixi merged without human code review. |
   | `pixi-sampled` | `#8A93A6` | Pixi: selected for after-the-fact human review. |
   | `pixi-working` | `#8A93A6` | Pixi: an agent is working on this issue right now. |
6. **GitHub.** Allow merge commits on the repositories. Branch protection is
   optional (GitHub Free private repositories do not have it); the workflow
   checks CI and approvals itself before merging.
7. **Workflow environment.** The workflow reads `MI_ISSUE_FORGE_*` variables at run time
   inside the workflow-host sandbox. Add the ones you set to
   `SESSION_SANDBOX_PASSTHROUGH_ENV` on api-rs. For the skill switch, deploy
   porta with the `sandbox_config` agent turn argument first (an older api-rs
   ignores it; with a harness other than Claude Code, porta must also have the
   sandbox's `CENTAUR_SKILLS_OFF` support), set `MI_ISSUE_FORGE_SKILLS_OFF` and
   `MI_ISSUE_FORGE_SKILLS_MODE`,
   and set `MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS` to the absolute path where the
   agent sandbox has `SYSTEM_PROMPT.forge.md` (see [Skills and system
   prompt](#mi-issue-forge)).
8. **Workflow code.** api-rs loads workflows from `WORKFLOW_DIRS`, the pod's
   repository cache of this repository. Merge the overlay pull request into
   `main` and refresh the pod's repository cache before the first run.
9. **Enable the workflow.** `WORKFLOW_ENABLE_MODE` and `WORKFLOW_ALLOWED_NAMES`
   decide which workflows api-rs runs. On Berek the mode is `all`; with an
   allowlist, add `mi_issue_forge` to `WORKFLOW_ALLOWED_NAMES`.
10. **Forge receiver (porta), last.** Only after steps 8 and 9 (the workflow
    code is in the pod's repository cache and the workflow is enabled): before
    that, an issue entering Triage would make the receiver ask for a run that
    api-rs cannot find. Configure the receiver using `forgeIngress.extraEnv`.
    Set `MI_ISSUE_FORGE_MODE` to
    `test` with `MI_ISSUE_FORGE_TEST_ISSUES=["ENG-123"]`, then `on`.
    Set `MI_ISSUE_FORGE_TEAM_KEYS` and all four status names in both modes.
    The Linear app sends **Issues** and **Comments** to
    `/api/webhooks/mi-issue-forge`; the receiver needs
    `MI_ISSUE_FORGE_DATABASE_URL`. Follow the receiver README's database
    migration, handoff and Linear recovery activation instructions. The
    `mi-issue-forge-ingress` api-rs identity permits only `mi_issue_forge`;
    changing the workflow name also requires changing its ingress spec.

## Configuration (`MI_ISSUE_FORGE_*`)

The forge receiver (porta) decides which issues get a run at all:

| Variable | Default | Meaning |
|---|---|---|
| `MI_ISSUE_FORGE_MODE` | `off` | `on`: every issue. `test`: only the issues in `MI_ISSUE_FORGE_TEST_ISSUES`; every other issue is skipped without a comment or label. `off`: no run starts and no signal is sent. A change of the mode stops every running run and resumes the stopped issues the new mode handles (see [Mode switch](#mode-switch)). |
| `MI_ISSUE_FORGE_TEST_ISSUES` | empty | JSON array of issue identifiers for `test`, for example `["ENG-123","ENG-456"]`. Empty or missing: `test` starts nothing. |
| `MI_ISSUE_FORGE_TEAM_KEYS` | empty | Comma-separated team keys whose issues the receiver handles; required in `on` and `test`. |
| `MI_ISSUE_FORGE_WORKFLOW_NAME` | `mi_issue_forge` | Workflow the forge receiver starts. |

The forge receiver reads these at startup. An invalid mode logs
`mi_issue_forge_config_invalid` at error level (`setting`, `value`, and
`error` with the reason and its consequence) and
keeps the ingress off; an invalid test issue list logs the same line and lists
no issue, so `test` starts nothing.

The workflow's own settings follow. An invalid value fails the run at its first step and writes an error-level
log line through `ctx.log`, for example `mi_issue_forge_config_invalid` with
`setting=MI_ISSUE_FORGE_PLAN_MAX_ROUNDS`, `value=két` and `error=invalid
MI_ISSUE_FORGE_PLAN_MAX_ROUNDS: 'két' is not an integer`. A durable wait that
fails for another reason than its timeout writes `mi_issue_forge_wait_failed`
(the wait, the event type, the correlation id and the error) before the step
fails.

| Variable | Default | Meaning |
|---|---|---|
| `MI_ISSUE_FORGE_HARNESS` / `MI_ISSUE_FORGE_MODEL` | `codex` / `gpt-6.1-sol` | Harness and model for every agent turn. |
| `MI_ISSUE_FORGE_EFFORT_<ROLE>` | high: planner, plan_check, implement, fix, review; medium: ci_fix, conflict, risk | Reasoning effort per role. The re-planner uses `PLANNER`, the security and change-request fixers use `FIX`. |
| `MI_ISSUE_FORGE_STATUS_TRIAGE` | required | Exact start, slot-wait and resume Triage status name. Required, no default: a missing or empty setting stops the run before it starts, with an error that names the variable. |
| `MI_ISSUE_FORGE_STATUS_IN_PROGRESS` | required | Exact team state written at start name. Required, no default: a missing or empty setting stops the run before it starts, with an error that names the variable. |
| `MI_ISSUE_FORGE_STATUS_DONE` | required | Exact team state written after merge name. Required, no default: a missing or empty setting stops the run before it starts, with an error that names the variable. |
| `MI_ISSUE_FORGE_STATUS_CANCELED` | required | Exact Canceled status setting name. Required, no default: a missing or empty setting stops the run before it starts, with an error that names the variable. |
| `MI_ISSUE_FORGE_AGENT_PRINCIPAL` | unset | Principal for agent turns. |
| `MI_ISSUE_FORGE_GRACE_SECONDS` | `600` | Wait before starting; also how long an issue keeps its slot at a human step, from the gate and from each human reaction. At least 0; `0` gives the slot back at the first look. |
| `MI_ISSUE_FORGE_REGULAR_SLOTS` | `2` | Issues worked on at the same time, shared by every handled team (see [Concurrency limit](#concurrency-limit)). At least 1. |
| `MI_ISSUE_FORGE_EXTRA_SLOTS` | `1` | Extra slots, only for an issue coming back from a person (or resumed after a mode switch) when every regular slot is taken. At least 0; `0` switches them off. |
| `MI_ISSUE_FORGE_PLAN_MAX_ROUNDS` | `2` | Plan check rounds before people decide. |
| `MI_ISSUE_FORGE_PLAN_MAX_GATES` | `3` | Maximum Gate 1 rounds per run; at least 1. |
| `MI_ISSUE_FORGE_CI_FIX_MAX_ATTEMPTS` | `3` | CI fixes in a row before `pixi-needs-human`. |
| `MI_ISSUE_FORGE_SECURITY_FIX_MAX_ROUNDS` | `2` | Security-fix rounds before `pixi-needs-human`. |
| `MI_ISSUE_FORGE_CI_POLL_SECONDS` | `60` | Interval between reads while no check exists yet, during the no-CI watch. |
| `MI_ISSUE_FORGE_CI_FALLBACK_POLL_SECONDS` | `3600` | Longest time between CI reads while CI runs. |
| `MI_ISSUE_FORGE_NO_CI_GRACE_SECONDS` | `600` | No checks after this long = no CI. |
| `MI_ISSUE_FORGE_CONFLICT_MAX_ATTEMPTS` | `3` | Merge-conflict agent tries before `pixi-needs-human`. |
| `MI_ISSUE_FORGE_MERGEABLE_POLL_SECONDS` | `15` | Wait between retries after a refused merge while GitHub computes the merge state. |
| `MI_ISSUE_FORGE_MERGEABLE_MAX_POLLS` | `40` | Retries of a refused merge while the state is unknown before `pixi-needs-human`. |
| `MI_ISSUE_FORGE_FAILURE_RETRY_SECONDS` | `300` | Wait before retrying when even reporting a failure fails. |
| `MI_ISSUE_FORGE_AUTO_MERGE_ENABLED` | `false` | Shadow mode when false: low risk still goes to people. |
| `MI_ISSUE_FORGE_SAMPLE_RATE` | `0.10` | Share of auto-merges marked `pixi-sampled`. |
| `MI_ISSUE_FORGE_MAX_CHANGED_LINES` / `MI_ISSUE_FORGE_MAX_CHANGED_FILES` | `400` / `15` | Size limits that force high risk. |
| `MI_ISSUE_FORGE_HIGH_RISK_PATTERNS` | see `config.py` | Replace the sensitive path globs (comma separated). |
| `MI_ISSUE_FORGE_EXTRA_HIGH_RISK_PATTERNS` | empty | Add globs to the defaults. |
| `MI_ISSUE_FORGE_MERGE_METHOD` | `merge` | `merge`, `squash` or `rebase`. |
| `MI_ISSUE_FORGE_AGENT_COMMITTER_EMAIL` | `347982630+mi-issue-forge[bot]@users.noreply.github.com` | Committer e-mail used to identify the reviewer's own pushes. |
| `MI_ISSUE_FORGE_BRANCH_PREFIX` | `mi-issue-forge/` | Branch name prefix. |
| `MI_ISSUE_FORGE_SKILLS_OFF` | empty | Skills switched off for every agent turn (comma separated folder names), with every harness. At most 256 skills, a name of at most 128 bytes; over that the configuration step fails. See [Skills and system prompt](#mi-issue-forge). |
| `MI_ISSUE_FORGE_SKILLS_MODE` | `merge` | Sent only together with `MI_ISSUE_FORGE_SKILLS_OFF`. `merge`: the forge's entries are added to the deployment's skill overrides; `replace`: the deployment's skill overrides are dropped and only the forge's entries apply. An unlisted skill keeps the deployment's setting with `merge` and is available with `replace`. Anything else fails the run's configuration step. |
| `MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS` | empty | System prompt files that replace the sandbox's system prompt in every agent turn (comma separated absolute paths inside the agent sandbox). At most 32 paths, a path of at most 1024 bytes. A relative path, one with `..` or `:` (which api-rs rejects), or a list over one of the limits fails the configuration step. |

Every whole-number setting must be at least 0, and these at least the value
given: `PLAN_MAX_ROUNDS`, `PLAN_MAX_GATES`, `CONFLICT_MAX_ATTEMPTS`, `MERGEABLE_POLL_SECONDS`,
`MERGEABLE_MAX_POLLS`, `MAX_CHANGED_LINES`, `MAX_CHANGED_FILES` and
`REGULAR_SLOTS` 1; `CI_POLL_SECONDS` 5; `CI_FALLBACK_POLL_SECONDS`,
`FAILURE_RETRY_SECONDS` 30 (each with the
`MI_ISSUE_FORGE_` prefix).
`MI_ISSUE_FORGE_SAMPLE_RATE` is between 0 and 1; `MI_ISSUE_FORGE_AUTO_MERGE_ENABLED`
accepts `1`, `true`, `yes`, `on` and `0`, `false`, `no`, `off`;
`MI_ISSUE_FORGE_MERGE_METHOD` is `merge`, `squash` or `rebase`. The committer
e-mail and the risk patterns are compared in lower case. The effort values are
passed to the harness as they are.

The configuration step also checks the platform's sandbox limits at the
run's start: at most 256 disabled skills, a skill name of at most 128 bytes,
at most 32 system prompt paths and a path of at most 1024 bytes. Over a limit
the run stops there, and the error names the setting and the limit, for
example `invalid MI_ISSUE_FORGE_SKILLS_OFF: '257' is more than the platform's
256 skills` (the `ctx.log` line carries the count as `value`), or `invalid
MI_ISSUE_FORGE_SYSTEM_PROMPT_PATHS: '/srv/…' has a path longer than the
platform's 1024 bytes` (the offending path as `value`).

Example: the deployment lists 300 skill folders in
`MI_ISSUE_FORGE_SKILLS_OFF`. Every run fails at its first step and logs
`mi_issue_forge_config_invalid` with `setting=MI_ISSUE_FORGE_SKILLS_OFF`,
`value=300` and the error above.

1. Cut the list to 256 distinct skills or fewer in the deployment's environment (or
   leave out a skill that is not needed).
2. The next run of the issue reads the new value at its first step and
   starts normally. Nothing in Linear has to be changed.

## Adding another tracker

1. Implement `IssueTracker` (`tracker.py`) for it and register it in
   `TRACKERS` in `workflow.py`.
2. Give it an ingress that starts runs with
   `{"tracker": "<name>", "issue_id": "...", "issue_key": "...", "trigger": "triage-create", "triage_key": "..."}`
   and an idempotency key per Triage entry; it restores a started issue on
   re-entry, and emits `mi-issue-forge-signal` events as described in `events.py`.
   A mode switch like the receiver's starts runs with `"trigger": "mode-resume"`,
   `"resume_task"`, `"resume_owners"` and `"resume_stopped"` (see [Mode
switch](#mode-switch)).
   Every trigger other than `mode-resume` starts a run from the beginning.
3. Let api-rs accept it: the ingress's spec in porta's `auth.rs` must name the
   workflow (`workflow_runs`) and allow events (`workflow_events: true`), or
   api-rs answers 403; `workflow_event_types` limits the event types it may
   emit (empty: any).
4. The adapter's `label_actor`, `last_human_activity` and `list_comments`
   (its `from_workflow` flag) must tell a person's change from the
   workflow's, an app's and a bot's, like `linear_tracker.py`: the gates and
   the slot hold depend on it.

## Tests

```bash
# mimukodik-overlay
uv run --with pytest --with pytest-cov --with openai --with httpx --with "pydantic>=2" \
  python -m pytest workflows/tests tests -q --cov=workflows/mi_issue_forge --cov-branch \
  --cov-report=term-missing --cov-fail-under=100
# after an intentional text change: regenerate, review the diff, rebuild the pages
UPDATE_GOLDEN=1 python -m pytest workflows/tests/test_mi_issue_forge_golden.py
python workflows/mi_issue_forge/docs/build_docs.py
# porta, from the repository root
(cd services/mi-issue-forge-ingress && bun run test && bun run check:types)   # bun run test includes the receiver coverage check
(cd services/api-rs && cargo test -p centaur-workflows --lib && cargo test -p centaur-session-runtime --lib && cargo test -p centaur-api-server --lib)
uv run --project services/workflow-python python -m unittest discover -s services/workflow-python/tests -p 'test_*.py'
```
