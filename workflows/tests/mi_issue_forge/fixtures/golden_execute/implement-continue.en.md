@pixi

Implement this issue: deliver the change its description describes as one pull request that is ready for review, following your delivery drill (berek-delivery). The description is approved; its Scope, Acceptance criteria and Proof are the contract. Don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply.

The previous implement step stopped on this: Pixi replied "Needs human: I need the staging login to check the form.". The request below answers it.

Answered by Gábor Harangozó on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:

> The staging login is qa@mimukodik.hu, the password is in the team vault under staging-qa.

1. Before you change anything, check the description against the code. The description cites code at the commit under Context › Code read at. Check whether the default branch has moved since: open every cited file on the default branch now, find each quoted line, and work from where it is now; where a quote is gone, the code decides. What it says about the code (what a line refers to, which function runs, the root cause) is a hypothesis: trace everything your change rests on yourself, along the path the test or the user actually takes, on the current default branch. Check as well the repository under Context › Repository, every decision under Assumptions, and the recommended option of every open question. If your trace differs only in a fact (a wrong function name or line) and the goal and the Scope stay the same, work by the code, and name every difference in the pull request's description and in your reply, above its last lines. If it changes the Scope or the root cause, or the description contradicts itself, needs more than the one repository it names, or needs access you don't have, don't improvise: change nothing, and reply Needs human.
2. If an open pull request for this issue already exists, continue on its branch instead of opening another one.
3. Implement exactly the Scope, with the tests the description names.
4. Verify that every acceptance criterion holds, the way its "Verified by" says; for a Trace, follow the named path in the code yourself and quote file:line for every step of it. If the change has no runtime effect (only comments or docs), skip the preview and the browser: for every claim you changed, show the command whose output proves it (for example a search that finds the named function, or a test run with temporary logging that shows the named function runs), and take the temporary logging out before you push. Verify any other change on the running app. Where the repository has a preview, deploy the pull request's preview as your drill describes and verify there; where it has none, run the app and the tests in your sandbox. For a change to an API, make real requests and keep each request with its response. For a change to the UI, test it in a browser: screenshots before and after at the same window size, and a 10–30 second video of each changed flow. For a change that is neither, show that the app starts and the affected pages or endpoints work. Attach the screenshots and videos to this issue as attachments, not in a comment, each titled with the criterion it proves. If the preview can't be deployed (for example every preview slot is taken), reply Needs human.
5. Open the pull request as a draft only when its CI has to run on it: the work and the local checks come first, and the draft is opened at the point where the CI must run. Finish the pull request as your drill does: its description written when you open it, with the preview link added once the preview runs; green CI on its last commit; the internal fresh-context review; then ready for review. Skip the visual recap comment on the pull request. Once it is ready for review, don't comment on the pull request and don't change its description.

Reply in exactly one of these formats, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment on this issue: Linear posts your reply as a comment.

In Translation-only, write yes only if every changed file of the pull request changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; if anything else changed, or the project has no such check, write no.

If the pull request is ready for review and every acceptance criterion held, verified as step 4 says, reply:

```json
{
  "PR": "<pull request URL>",
  "Preview": "<preview URL | None: <why this repository has no preview>>",
  "Translation-only": "<yes: <the check's command> → <its output> | no>"
}
```

In every other case, including a pull request left as a draft, reply:

```json
{"Needs human": "<what stops you, with the pull request URL if there is one>"}
```
