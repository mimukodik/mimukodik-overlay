# From the issue to acceptance

Use this flow for mimukodik delivery, in a local lane and in Pixi. Portal
keeps `portal-delivery`'s stage, body and publication procedure. The
[principles review](../../engineering-principles/references/review.md)
remains the procedure for checking code against the engineering principles.

## 1. Declare what closes the issue

The issue has a numbered done-when list. Each item states the proof that
fits it: a test that fails without the change, a probe, a live check or a
recording. State the risk and the limit on fix rounds. Do not treat a local
implementation as proof of a post-merge outcome.

## 2. Keep evidence while working

Keep one evidence file with an entry per done-when item. Use this heading
and these field names; `pr-open` puts each heading's GitHub anchor in its
machine block. Include post-merge items as not performed, with their owner
or next step. Full commit ids, commands and their last lines belong here.

```markdown
## Done when 1

Claim: the behaviour this item needs, and its exact candidate commit.
Command: the repeatable command and its last output lines.
Without: the result on base, or with the fix/check removed; name that revision or mutation.
With: the result with the change, including exit status, failures and skips.
Where: cwd, environment, runtime and the actual path exercised.
Limits: mocked boundaries, omitted checks and what the result does not prove.
```

The instruction to the implementer is:

> Give irrefutable proof, proportional to the risk. Tie it to the exact commit. Show what fails without the change, or say why nothing can. Run it on the real path, or name the gap. Make it repeatable by someone else. Cover each done-when item.

For a guard, remove its check in a scratch copy and show that its test then
fails (`every-guardrail-names-its-failure`). Keep both results. For an
inherited failure, keep the head and merge-base receipts under SKILL.md
step 5's red-baseline rule. Apply [receipt preflight](receipt-preflight.md)
before review. A skipped check is never a pass.

## 3. Finish the work, then write for the reader

In a sandbox pod, run the work CI would select before the PR, so the
shared Turbo cache fills and CI replays it instead of running it again.
For mimukodik repositories whose root `package.json` defines `ci:fill`,
`pr-open` runs it in the repository root before its one push, including on
`--update`, only inside a sandbox pod (the `KUBERNETES_SERVICE_HOST` name is
present). The root `packageManager` determines whether it uses `pnpm ci:fill`
or `bun run ci:fill`. Without a declaration, it uses pnpm. On a laptop it skips
fill and leaves every Turbo task to CI. It streams output and, on fill failure, prints
its last 40 lines unchanged and publishes with a **Fill failures** list in
Verification: each failed Turbo task id and its error line, or `ci:fill` and
its last output line if no Turbo summary printed. CI runs the cache misses.
Publication stops if the checkout head differs, the declared manager is
unsupported, its executable is missing, or `package.json` is unreadable.
Fill needs the sandbox's `TURBO_API`,
`TURBO_TEAM` and `TURBO_TOKEN` (names only), a real
install, and the branch committed. Budget for fill as [checks](checks.md)
describes.
There is no skip flag, and a repeat fill of the same head is not free: it
replays hits for cacheable tasks only, so a task in the fill that declares
`cache: false` costs its full time again. Do not fill before `pr-open`;
[checks](checks.md) has the measurement.
`--dry-run` does not run fill. Repositories without `ci:fill` keep their
existing checks and publication behavior. Work not covered by fill still
runs as the repository guide or [checks](checks.md) says.

On success or failure, `pr-open` copies jobs from the fill's comma-separated
`Left to CI:` line into the body (`none` means no jobs), without a fixed-list
check, and merges them without duplicates with the Left-to-CI file. If a failed
fill prints no such line, it adds `every Turbo task (fill failed)`. That file lists
any other check left to CI for one of two reasons only, one job per line:

- the repository's guide (or, until it names its own, [checks](checks.md))
  says the check never runs in this environment;
- a tool the check needs is still missing after the repository's setup and a
  re-check (SKILL.md, "Implementation preflight"); its evidence says
  `image gap: <tool>`.

A workflow's shape (`services:`, `container:`) is not a reason on its own:
run the check when its tools are present. List these jobs and open the PR
without asking first. They are never recorded as local passes. An empty file
means no job is left. Do not list ordinary unfinished work here: finish it
first. CI verifies the cache and runs the jobs left to it.

Only now write the English brief and its full Hungarian mirror. Write about
80% ASD-STE100: short sentences, one idea each, active voice, common words
and the same word for the same thing. Explain behaviour in the visible part;
put exact names, ids, numbers, commands and principle ids in the fold.

Start with one to three short paragraphs: what changes, why it matters and
the risk class. Include `**Proof:**` with the decisive observations in words.
Include `**Known failure:**`, `**Your call:**` and `**After merge:**` only when
there is a failure, an actual decision or accepted risk, or a later deploy
step/live check. The Hungarian uses these labels, never the English ones
(`pr-open` warns on an English label left in the mirror): **Proof** →
**Bizonyíték**, **Known failure** → **Ismert hiba**, **Known limit** →
**Ismert korlát**, **Your call** → **A te döntésed**, **After merge** →
**Beolvasztás után**. Keep material limits visible. Aim for about 120, 250 or
400 words by impact. These are editing targets, never a hard limit.

The Hungarian mirrors the whole brief, including risks, proof, failures and
actions, with no extra claims. Let the script generate Review, Left to CI,
Missing, the CI change line, the issue link, both folds and attribution; do not copy those lines
into the input briefs. Optional preview and visual recap files must have
matching links/captions in the Hungarian input. Use
[visual-recap.md](visual-recap.md) for capture and attachment verification;
its legacy body headings apply only to Portal/non-mimukodik bodies.

## 4. Review the finished candidate

Give a fresh-context reviewer the current issue, whole diff, evidence file,
English brief and Hungarian mirror. Name the full candidate commit and the
rendered body when available. The reviewer writes no fixes.

Give the reviewer the repository's own review guide at the candidate
commit when the repository has one. Follow the path from `AGENTS.md` or
`CLAUDE.md`, including any guide it points to. If those files give no path,
look for `.agents/guides/references/review.md`. The reviewer reads the guide
and applies its relevant checks alongside the
[principles review](../../engineering-principles/references/review.md).
For checks assigned to the implementer, the reviewer reads the command output.

The reviewer also judges:

- Is the proof enough for the risk and the whole affected path?
- Does either brief claim more than the receipts show?
- Does a Missing gap matter for this risk?

An unhandled error in any run is a finding, even when every test passes.
Quote the error and name the run. For example, the isolation report for
[agent-native #1073](https://github.com/mimukodik/agent-native/pull/1073)
showed `ModuleGraph has been disposed` with zero failing tests
(`every-guardrail-names-its-failure`).

The reviewer writes a small JSON verdict file. The **single format definition
is `Verdict` in `scripts/pr-open`**; both a Codex pane and Pixi's reviewer
write that format. This example documents it:

```json
{
  "reviewer": "review pane or reviewer name",
  "model": "actual model",
  "effort": "actual effort",
  "accepted_commit": "0123456789abcdef0123456789abcdef01234567",
  "verdict": "ACCEPT",
  "scope": "whole diff, or the actual limited question",
  "findings": []
}
```

Use `REJECT` for changes requested. Start each finding string with
`class: <kebab-case-slug>;`, then give the principle id, file:line and
evidence. Name the failure kind, for example `class: stale-read;`, so the
class applies across files and reviews. `pr-open` warns about findings
without a valid class prefix and still publishes an otherwise valid verdict.
Only exact `ACCEPT` authorizes a ready
publication; a draft without it publishes as Review: pending (section 6). String accepted commits are trimmed and lowercased, then
checked as full 40-character hexadecimal commits and stored in that canonical
form. Short ids, other commits and non-string values are refused.
A verdict is a named review record, not an attestation
that a model ran or proof that a receipt is true. A reviewer may accept a
formal gap proportional to risk and must state its limits.

## 5. Fix before publication

Before fixing a rejected review, record the commit and classified findings
on the issue as required by the
[repeated finding stop rule](../../../../services/sandbox/run-stop-rules.md#turn-budget-and-pushed-checkpoints).
Fix rounds commit on top and push the checkpoint per SKILL.md. Update
affected evidence and both briefs, then get a new review on the new head
(`evidence-bound-to-the-exact-version`).
Do not amend the verdict to a new commit without review. Respect the issue's
fix-round limit. A limit calls in a person and never approves the change.

## 6. Compose, push once, open

Call `pr-open` with the files from steps 2–4. First inspect `--dry-run`;
it performs the same verdict check and prints the push, command and complete
body without a push or PR write. It reads the base branch through the API
(and, for `--update`, the PR's base) and may fetch that one base commit by
SHA, writing no ref. With no dry-run flag, the
helper uses one canonical repository identity for `[HOST/]OWNER/NAME`,
including case variants. It retains that explicit host in every create/edit
argument, so GH_HOST cannot redirect publication away from the host checked
by the actor and target APIs. It checks the expected actor for that host and
the effective origin push URL (https, ssh or scp form). Only
`ssh://git@ssh.github.com:443/OWNER/REPO.git` maps the alternate SSH endpoint
to github.com. Other aliases are not collapsed; unknown transport ports
are refused, while standard HTTPS/443 and SSH/22 keep their normal identity. The push destination must
be that same repository; forks and multiple push URLs are not supported.
For an update it also reads the named PR and requires that head repository
and ref before pushing. It rechecks the selected local branch head and runs
a plain `git push -u origin <head>` once. A refused push stops publication.
After the push it reads the branch in the named repository through `gh api`
and requires the accepted full commit before create/edit. An update also
rechecks the PR's repository, ref and head SHA before editing. Failed or
unreadable target checks refuse the next publication step as
`AcceptedCommitNotHead`, never as a Missing gap. A post-push refusal means
the branch was pushed but no PR was created or body edited. Dry-run does
not perform these remote publication checks. A draft may open before the
review: with `--draft`, or `--update` on a PR that GitHub reports as a
draft, a missing, rejecting or stale verdict becomes **Review: pending**
(JSON `verdict` `PENDING`, review fields null) and the PR still publishes.
The CI change line, label and Pixi request run whatever the verdict. Once
an accepting verdict names the head, `pr-open --update <N>` replaces the
pending line; only then mark the PR ready. Do not add a dependency on `hold`.
On agent-native, publish ready instead of opening through this path whenever
you can: the merge queue admits only non-drafts, so a draft needs a later flip
and a run that finishes without it leaves work that never lands. A task whose
brief requires publishing before its verdict still opens a draft there — this
path is the only one that publishes without one — and a draft already open
reaches ready this way unchanged.

A Pixi `CHANGES_REQUESTED` counts as resolved only if every finding is red
CI, with no code finding; the failed job has a named cause; and CI is green
on the same sha after one rerun. Record it on the PR in one comment carrying
the job, the cause, the green run id, and Pixi's own words that the code is
fine. Any code finding still needs a new head and a new review. No empty
commits as an answer to a flake.

The body starts with a Linear link, then the CI change line when the diff
touches a CI workflow or gate script, the closed Hungarian mirror (which
starts with that line's translation), the English brief, a one-sentence
Review line naming the reviewer and head (or pending), and a closed
evidence/context fold. That fold starts with JSON: issue, full head, target
base branch, reviewer, model, effort, accepted commit, verdict, scope,
findings, done-when anchors, Left-to-CI jobs, Missing gap codes, CI gate
files and execution path. pr-open compares the head with the base commit
the target repository's API names (for `--update`, the PR's own base); an
unestablished base is the Missing gap `changed_files`. Replace refs are
ignored; other state planted in the author's own checkout is trusted, not
checked. All evidence text follows, then optional
context. The last line credits the requester and Pixi or the lane name.

Typed review refusals are `NoAcceptingVerdict` (absent, unreadable, malformed
or non-accepting JSON) and `AcceptedCommitNotHead` (the full accepted commit
is not the selected local head). For a ready PR nothing is pushed or created
in either case; a draft publishes as Review: pending instead. A refusal
means stop and ask in the thread; never publish another way. Repository/PR target identity checks, Portal stage rules and partial-outcome
closure safety still apply. A missing body part warns, appears in **Missing** and
**Hiányzik** and in the JSON, and allows publication
(`rigor-scales-with-reversibility`). This includes the Hungarian mirror,
Proof line, empty/thin evidence and a branch without the identifier. The
issue line still links Linear. Over 400 visible words warns only.
`HeadUnavailable` means Git could not resolve the branch, and `PushFailed`
means publication did not start. Neither is a body completeness rule.

## 7. Wait for CI; red starts a normal round

Run `ci-wait` on the PR's head. Preserve the result, including unread or
unfinished CI; never claim it passed. On red, read its printed job logs,
commit the fix on top, push the checkpoint, update the evidence and briefs,
and get a new verdict on the new head. A red your change did not cause is
still this round, without asking whether a second push is allowed. The
default branch moving triggers
nothing by itself. Merge it in, re-check, take a new verdict and push again
only for a conflict, a merge queue rejection, or red CI in a job that passes
at the default branch's tip; SKILL.md's "default branch moving" paragraph
gives the proof that needs and what applies without a merge queue.
Then call `pr-open --update <PR>` with the same file inputs.
It checks acceptance and target identity, pushes once, verifies the published
branch and PR head, then edits the body. No refresh step or CI
status line is added. A ready PR has no separate ready transition. A draft
opened before its review goes: open as pending, get an accepting verdict on
the exact head, `pr-open --update <PR>` with it, then `gh pr ready <PR>`. A
pending update refuses once GitHub reports the PR ready. On agent-native, do
not open a draft just to reach this sequence: publish ready instead, as above.
The sequence itself is unchanged for a draft that must open before its verdict,
and for one already open.
Do not rerun a flaky check until green. Proven baseline failures keep both
receipts and their limits. Respect the issue's fix-round budget.

## 8. Map acceptance after merge

The issue's acceptance comment maps each done-when item to its proof: the
PR and, where needed, the live check. Name post-merge items not yet proved;
merge alone does not prove them. Follow SKILL.md's attribution and authority
rules for comments, closure, merge and deployment. This flow grants none
of those permissions by itself.
