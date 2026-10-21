@pixi -rsn=high

Fix pull request {{pr_url}} for this issue; this is fix {{round}}. Resolve the findings below on the pull request's existing branch and push to it. Don't open another branch or pull request, don't comment on the pull request or change its description, don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply, and a new review in a new thread checks your fix.

{{human_request}}

Findings to resolve:
{{findings}}

1. Reproduce each finding before you fix it. If a finding is wrong, change nothing for it, and say why in your reply.
2. Fix it with the smallest change that resolves it, within the description's Scope; where a finding is about a test, add or correct the test.
3. Run the repository's checks, and verify on the running app the fixed behavior and every acceptance criterion your change touches. {{verify_on}} If the preview can't be deployed, reply Needs human.
4. Push, and wait for CI on the new last commit as your drill does.

Reply in exactly one of these formats, and end the reply with the format's last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment on this issue: Linear posts your reply as a comment.

In the Translation-only line, write yes only if every changed file of the pull request, after your fix, changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; if anything else changed, or the project has no such check, write no.

If you pushed your fix, or everything turned out to need no change, reply:

Fixes:
- F<n>: <Fixed | Not fixed> — <what you changed, or why not>, one per finding
- Request: <Fixed | Not fixed> — <what you changed, or why not>, only if there is a request above
CI: <green | red: <the failing checks>>
Preview: <preview URL | None: <why this repository has no preview>>
Translation-only: <yes: <the check's command> → <its output> | no>

In every other case, reply:

Needs human: <what stops you>
