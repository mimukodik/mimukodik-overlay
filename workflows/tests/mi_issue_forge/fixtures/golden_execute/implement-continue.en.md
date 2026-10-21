@pixi -rsn=high

Implement this issue: deliver the change its description describes as one pull request that is ready for review, following your delivery drill (berek-delivery). The description is approved; its Scope, Acceptance criteria and Proof are the contract. Don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply.

The previous implement step stopped on this: Pixi replied "Needs human: I need the staging login to check the form.". The request below answers it.

Answered by Gábor Harangozó on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:

> The staging login is qa@mimukodik.hu, the password is in the team vault under staging-qa.

1. Before you change anything, check that the description still holds: the repository under Context › Repository, the code the description cites, every decision under Assumptions, and the recommended option of every open question. If the description no longer matches the code, contradicts itself, needs more than the one repository it names, or needs access you don't have, don't improvise: change nothing, and reply Needs human.
2. If an open pull request for this issue already exists, continue on its branch instead of opening another one.
3. Implement exactly the Scope, with the tests the description names.
4. Verify on the running app that every acceptance criterion holds, the way its "Verified by" says. Where the repository has a preview, deploy the pull request's preview as your drill describes and verify there; where it has none, run the app and the tests in your sandbox. For a change to an API, make real requests and keep each request with its response. For a change to the UI, test it in a browser: screenshots before and after at the same window size, and a 10–30 second video of each changed flow. Otherwise, show that the app starts and the affected pages or endpoints work. Attach the screenshots and videos to this issue as attachments, not in a comment, each titled with the criterion it proves. If the preview can't be deployed (for example every preview slot is taken), reply Needs human.
5. Finish the pull request as your drill does: its description written when you open it, with the preview link added once the preview runs; green CI on its last commit; the internal fresh-context review; then ready for review. Skip the visual recap comment on the pull request. Once it is ready for review, don't comment on the pull request and don't change its description.

Reply in exactly one of these formats, and end the reply with the format's last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment on this issue: Linear posts your reply as a comment.

If the pull request is ready for review and every acceptance criterion held on the running app, reply:

PR: <pull request URL>
Preview: <preview URL | None: <why this repository has no preview>>

In every other case, including a pull request left as a draft, reply:

Needs human: <what stops you, with the pull request URL if there is one>
