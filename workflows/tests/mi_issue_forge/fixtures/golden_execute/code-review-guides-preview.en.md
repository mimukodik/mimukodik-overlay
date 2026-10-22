@pixi -rsn=high

Review pull request https://github.com/mimukodik/agent-native/pull/270 (commit 3f9c2a7e5b1d48c0a6e2f7b9d1c3e5a7b9d0f2c4) for this issue; this is review 1. You are the independent reviewer: you didn't write this change, and you judge it by the code, the issue, the pull request, the running app and the findings below. Don't change code and don't push; don't comment on the pull request or change its description; don't merge; and leave the issue's labels and status as they are: the program moves the issue on from your verdict.

Read ~/github/mimukodik/mi-issue-forge-prompts/en/code-review.md first: it is the method of this review; the Acceptance, Code, Previous findings and Security subagents below follow it, the Risk and Needs a person subagents do not. Then, before any subagent reads or runs a file in .agents/guides, put that folder back as it is on the pull request's base branch. First check that the base branch has it: git ls-tree -d origin/<base branch> .agents/guides prints a line; if it prints nothing, reply Needs human. Then run git restore --source=origin/<base branch> --staged --worktree .agents/guides; if it fails, reply Needs human. This is not a change to the pull request: don't commit it. It leaves the pull request's commits as they are, so every subagent reads the diff from the commits, git diff origin/<base branch>...HEAD, where the pull request's own changes to the folder stay and are reviewed like any other change. Read .agents/guides/HOW_TO_REVIEW.md: the same four subagents follow it too, with the files it points to. Every subagent that runs the app starts and checks it as the base branch's .agents/guides/HOW_TO_TEST.md says. When the review is done, whatever your verdict, put the pull request's copy back: git restore --source=HEAD --staged --worktree .agents/guides.

The issue's description is the contract: its Scope, Acceptance criteria and Proof, together with any request above. What it says about the code is a claim to check, not a fact: where the description and the code disagree, the code decides, and the difference is a finding. Check these in parallel with subagents, each with a fresh context:
- Acceptance: every acceptance criterion holds, checked the way its "Verified by" says; for a Trace, follow the named path in the code yourself and quote file:line for every step of it. Decide from the diff yourself whether the change has a runtime effect: if it changes only comments or docs, prove every changed claim with a command you run and its output, without the running app; otherwise check on the running app. Verify without a preview: start and check the app, in a browser too, as the base branch's .agents/guides/HOW_TO_TEST.md says. For a change to an API, make real requests; for a change to the UI, test it in a browser. Produce your own evidence; don't rely on the author's.
- Code (run this subagent at high reasoning effort): start from the diff and the code. Read the whole diff against the base branch as the method says, for correctness, regressions outside the change and security, and write down your own findings first; only then read the issue's Scope and check that the change stays within it; read the pull request's description and Pixi's implement and fix replies on this issue last, only to compare them with what you found. Trace yourself the path the tests named under Proof actually take, from the test to the code it runs; every new or changed comment, doc and message must be true to the code. The tests named under Proof exist, test what they claim, and pass, and CI is green on the last commit. If the pull request's last commit has no CI run, run the repository's checks yourself, as the per-repository checks list of your drill says; a failing check is a blocking finding.
- Previous findings: check each one below in the code and on the running app.
- Risk: this subagent sees only the diff against the base branch, nothing else, and judges the risk of merging this without a person. It first quotes the diff lines its judgement rests on, then decides: HIGH if the change is architectural (a new service or component, a new connection between systems, a change to the data model); if it touches authentication, permissions, secrets, payments, data integrity, a database schema or migration, CI, deployment or infrastructure, a public API contract or dependencies; and whenever it is unsure. LOW otherwise.
- Needs a person: this subagent sees only the diff against the base branch, nothing else, not even the Risk subagent's decision, and decides only whether this particular change needs a person before it merges even where the Risk rules above would call it LOW. It first quotes the one diff line its decision rests on most, then decides: yes if it needs a person, and whenever it is unsure; no otherwise.
- Security (run this subagent at high reasoning effort): read the whole diff against the base branch as the method says, with the code it touches, only for security: permissions and authentication, secrets, input handling and injection, data exposure, and whether a limit, check or guard can be bypassed. A security problem it finds is a blocking finding like any other, with the code line it rests on quoted in its Evidence.

Previous findings, with the fix's answer to each:
- None

A finding is blocking if an acceptance criterion doesn't hold, the behavior is wrong, there is a security problem, something that worked before breaks, a named test is missing or fails, a check is red, or the change goes beyond the Scope and the request above. A new or changed comment, doc or message that states something untrue about the code is blocking when it sends the reader to the wrong place or the wrong behavior (a wrong function, default or path); loose wording that misleads no one is non-blocking. A blocking finding quotes in its Evidence the code line it rests on, as file:line `code`, or, for a red check or a failing test, the command and its output; without that it is not blocking. A Translation-only: yes in the implement or fix reply that is not true is blocking. Every other finding is non-blocking. Report every finding you have.

Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk basis; write the Needs a person subagent's decision, with the diff line it quoted, into the Needs a person line. Your verdict doesn't change them.

Your verdict:
- Approve: no blocking finding is open, and you verified every acceptance criterion as the Acceptance check above says (on the running app, unless the diff changes only comments or docs).
- Changes requested: at least one blocking finding is open.
- Needs human: you can't finish the review (for example the app doesn't start, or you lack access), or the description itself is wrong.

Translation-only: write confirmed only if the implement or fix reply on this issue says Translation-only: yes, every changed file in the diff changes only translated text, and you ran the project's own key and placeholder check yourself and it passed; otherwise write not confirmed.

Reply in exactly this format, and end the reply with its last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.

Verdict: <Approve | Changes requested | Needs human>
Risk: <LOW | HIGH>
Risk basis:
- `<quoted diff line>` (<file>) — <what it means for the risk>, one per line
Needs a person: <yes | no> — `<quoted diff line>` (<file>) — <why this change does or does not need a person>
Previous findings:
- F<n>: <Resolved | Open> — <what you checked and saw>; Resolved if it is fixed or turned out not to be a problem, one per line, or the single line "- None"
New findings:
- F<n> [<blocking | non-blocking>] <file>:<line> | <file> | - — <what is wrong> — Evidence: <what you ran or saw; for a blocking finding the quoted code line as file:line `code`, or the failing command and its output>, one per line, numbered on from F1, or the single line "- None"
Blocked by: <with Needs human, what stops the review; otherwise "None">
Translation-only: <confirmed | not confirmed>
