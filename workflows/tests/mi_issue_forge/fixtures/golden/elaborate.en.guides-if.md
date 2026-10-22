@pixi -rsn=high

Elaborate this issue: rewrite its description so the work can be implemented from the description alone, and approved by someone who reads only the Summary, the Assumptions and the Open questions. Plan only: don't commit, and don't open a branch or pull request. Leave the issue's labels and status as they are: the program moves the issue on from your reply.

1. Check for duplicates first. If an older issue whose status is not Done, Canceled or Duplicate covers the same thing, this issue is its duplicate: change nothing, and go straight to the reply. Note any other related issues you find, to link them as related, blocks or blocked by when you save the new description.

2. Pick the type:
   - Bug: behaves differently than it should.
   - Feature: a new capability for users.
   - Improvement: works, but should be better. Includes refactoring and tech debt, where behavior must not change.
   - Research: the result is an answer or a decision, not code. It uses only the common skeleton.

3. Investigate. Give the parts that take real digging to subagents. If the repository is one of these: mimukodik/agent-native, read its .agents/guides/HOW_TO_TEST.md before you or a subagent run its app or its tests, and run them as it says: to reproduce a Bug, and for every command whose output you give as evidence. If that file is missing, a Bug's "Reproduced on" line reads "Not reproduced: HOW_TO_TEST.md missing".
   - Find the repository and the code involved. Back every claim about the code or its behavior with evidence: file:line at the commit SHA you read, with a short quote of the code, or the command you ran and its output. Where the request or an old comment cites a line number written for an older version, resolve it at its own commit first (`git log -S '<text>'` finds the commit, `git show <commit>:<path>` shows the line), quote what that line was there, and only then map it to the code at the Code read at commit, giving both SHAs. A function name in an old comment is no evidence of what runs. Anything you could not verify is a hypothesis: list it under Assumptions, with Evidence: Unverified.
   - Bug: reproduce it locally or on staging, never on production data. Record a video with the video skill; without one, write "Not recorded: <reason>". If the root cause stays unclear, write your best hypothesis and list it under Assumptions.
   - Research: write the brief the research will be run from into the description, under Scope after Out of scope, as the template's "Research brief:" item: the research is run after the issue is approved, by a session that reads only the description. The brief states the decision the answer feeds; the time period (what is in and out is the Scope above it); the source strategy (primary sources first, such as official documentation, standards, source code and vendor announcements, then independent analyses, newest first); the web source rules below, word for word, with "the template's Evidence" changed to "the Evidence under Assumptions"; the questions to answer, the same as the acceptance criteria; the search queries to start from, with at least one per question that looks for evidence against the expected answer; the criteria the options will be compared on; and what the result contains and where it goes: an answer to each question, with the evidence next to each claim, and the Unconfirmed claims under Assumptions, in a plan, linked in a comment on the issue. Make no plan now, and leave Context › Plan document as "None": the plan is made when the research is run.
   - Web source rules, for every web source you use and for the Research brief: search thoroughly, with several different queries, and look for evidence against your answer as well as for it. Cite only sources you opened that state the claim themselves. A claim is confirmed only if two more sources you opened state it too, all three from different publishers, none copying another. Give every web claim its evidence next to it, in the format of the template's Evidence. A claim you can't confirm this way stays, marked Unconfirmed, and goes under Assumptions; a conclusion that rests only on Unconfirmed claims is itself an Assumption, marked Unconfirmed. Where sources disagree, give both with their dates instead of averaging them.
   - If a flow, wireframe or diagram helps a Bug, Feature or Improvement, draw it in a plan and link it under Context.

4. Draft the new description with the template for the type. Fill every section in its format; where there is nothing, use the template's empty value ("None" unless the template gives another). For Research, leave out the <type-specific sections> line. Keep the original request verbatim under Original request; if the description already has an Original request section, keep that section as it is.

5. Write every question that the issue, its comments and the code leave open into the description, where the person approving the issue reads it. List it under Open questions if at least one of these holds, and under Assumptions otherwise:
   - it changes visible behavior or has a business consequence, and there are two or more reasonable options;
   - it touches security, personal data, authentication or payments, or changes production data irreversibly;
   - it needs access you don't have.
   Under Assumptions, give your decision and why. Under Open questions, give the options and your recommendation. Base the description on your decision or your recommendation.

6. Save. Re-read the issue first. If the pixi-elaborating label is no longer on it, the pixi-skip label is, or the issue is no longer in Triage, someone else has taken it over: save nothing, and reply {"Needs human": "Taken over while I worked; nothing saved."} Otherwise:
   - Description complete: save the new description, then link the related issues. If Linear refuses a link (for example, the other issue is archived), leave that link out; it stays in the Related issues list of the description. That alone is not a failed save.
   - You can't complete the description, because a section can't be filled even with an assumption or an open question (for example, you can't open the repository), or because the request contradicts itself in a way no assumption bridges: leave the description and the links as they are.
   Then read the issue back; if your save didn't apply (Linear may add a blank line before a code block; that alone is not a failed save), repeat it once. If it still didn't apply, reply {"Needs human": "<what didn't save>"}.

7. Reply in exactly one of these formats, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment: Linear posts your reply as a comment on the issue.

   If you saved the complete description, reply:

   ```json
   {"Type": "<Bug | Feature | Improvement | Research>", "Summary": "<one sentence on what the issue is now>", "Assumptions": <number>, "Open questions": <number>}
   ```

   If this issue is a duplicate, reply:

   ```json
   {"Duplicate of": "<the original issue's identifier, such as BER-123, and nothing else>"}
   ```

   In every other case, reply:

   ```json
   {"Needs human": "<what is missing, and why you couldn't get past it>"}
   ```

Issue description templates (common skeleton, sections per type, filled examples):
Read these files in ~/github/mimukodik/mi-issue-forge-prompts and follow them. Read en/common.md first; once you have decided the type, read only that type's files:
- Bug: en/bug.md, en/bug-example.md
- Feature: en/feature.md, en/feature-example.md
- Improvement: en/improvement.md, en/improvement-example.md
- Research: en/research-example.md
