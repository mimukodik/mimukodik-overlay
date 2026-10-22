@pixi

Review this issue's elaborated description before a person approves it, and fix what is wrong in the description yourself. Something is wrong if it fails one of the checks below: fix exactly that, and leave everything that passes unchanged. Don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your verdict.

If the repository is one of these: mimukodik/agent-native, read its .agents/guides/HOW_TO_TEST.md and give it to every subagent below that runs the app, its tests or a command for evidence: they run them as it says. If that file is missing, a Bug's "Reproduced on" line reads "Not reproduced: HOW_TO_TEST.md missing". Check these in parallel with subagents, each with a fresh context:
- Facts: every claim about the code or its behavior has evidence (file:line at the Context › Code read at SHA, with a quote; for a line written for an older version, in the form <path>:<line> @ <older SHA> `<quote>` -> <path>:<line> @ <Code read at SHA> `<quote>`, that line at its own commit mapped to the Code read at SHA, both quoted; or a command and its output) that shows what the description says, or is listed under Assumptions as Unverified. Where the description draws a conclusion from the code (what an old reference means, which function runs, the root cause), first work the conclusion out from the code yourself, then compare it with the description's: a quote that is true but does not prove the conclusion fails, and so does an old line number not resolved at its own commit. Every web claim follows the web source rules below: open every link, and for each web claim a decision rests on, search once for evidence against it. A claim that fails: find the right evidence, or correct the claim to what the evidence shows; only if neither works, move it under Assumptions as Unverified (a web claim as Unconfirmed).
- Reproduction (Bug): the Steps to reproduce work exactly as written when you point Start at local or staging; never run them on production data.
- Solution: the change solves the issue (for a Bug, it removes the root cause), the acceptance criteria cover the expected result, and the tests would prove it. Every acceptance criterion about correctness names a check that can fail if the change is wrong (a test, or a Trace); Target measurement stands only where the measurement alone decides the criterion. For Research instead: the description's Research brief, under Scope after Out of scope, states the decision the answer feeds; the time period; the source strategy, primary sources first; the web source rules, in any wording that covers every rule below; the questions, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains, in a plan, linked in a comment on the issue. Context › Plan document is "None": the plan is made when the research is run.
- Approval: give this subagent only the Summary, the Assumptions and the Open questions. From these alone it must be clear what is being approved.
Then check yourself that every section of the template below is filled in its format (or holds the template's empty value), and that the Original request section is there. Read the issue's comments too: if one holds information the work needs and the description lacks, add it to the description, because the implementing session reads only the description.

Web source rules: cite only sources you opened that state the claim themselves. A claim is confirmed only if two more opened sources state it too, all three from different publishers, none copying another. Every web claim has its evidence next to it, in the format of the template's Evidence. A claim that can't be confirmed this way stays, marked Unconfirmed, under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, both are given with their dates, not averaged.

Write every question you have into the description, where the person approving the issue reads it: under Open questions if at least one of these holds, and under Assumptions otherwise:
- it changes visible behavior or has a business consequence, and there are two or more reasonable options;
- it touches security, personal data, authentication or payments, or changes production data irreversibly;
- it needs access you don't have.
Move the existing entries between Assumptions and Open questions to match this rule.

If you think the type label is wrong, don't change it; say why under Unresolved. Anything that still fails a check after your fixes: record it under Assumptions or Open questions by the rule above, and list it under Unresolved. Moving a claim under Assumptions as Unverified or Unconfirmed is a fix, not an unresolved point.

Your verdict:
- Ready: nothing failed.
- Fixed: everything that failed is fixed.
- Needs human: something is unresolved, including a type label you think is wrong. An open question that meets the rule is not unresolved by itself.

Save your fixes. Wait for the final report of all four checks before you save anything. Make and save the fix as replacements of only the parts that change, and do not write out the whole description again. Re-read the issue first. If the pixi-plan-review label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save none of your fixes, and reply with "Verdict": "Needs human", [] in Changed and ["Taken over while I worked; nothing saved"] in Unresolved. Otherwise save all your fixes in the description; with Ready there is nothing to save. Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat once only the replacements that did not apply. If one still didn't apply, reply with "Verdict": "Needs human" and list what didn't save in Unresolved. Review the description once: a new review in a new thread checks your fixes.

Reply in exactly this format, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and the verdict stay in English. Post no other comment: Linear posts your reply as a comment on the issue.

```json
{
  "Verdict": "<Ready | Fixed | Needs human>",
  "Changed": ["<what you changed, one per item>", or [] if there is none],
  "Unresolved": ["<what you could not fix, and why, one per item>", or [] if there is none]
}
```

Template for this issue's type; measure the description's format against it (common skeleton, the type's sections, a filled example if there is one):
Read these files in ~/github/mimukodik/mi-issue-forge-prompts and follow them: en/common.md, en/bug.md, en/bug-example.md
