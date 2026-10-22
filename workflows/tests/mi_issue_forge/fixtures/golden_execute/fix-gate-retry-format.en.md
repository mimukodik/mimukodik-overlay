@pixi

Fix pull request https://github.com/mimukodik/mi-bolt/pull/526 for this issue; this is fix 2. Resolve the findings below; if you change the code, push to the pull request's existing branch. Don't open another branch or pull request, don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply, and a new review in a new thread checks your fix. You may change the pull request's description, but only the part a finding is about; every other part stays word for word (for example a Rollout section, which the program reads to decide merging). For each such change of the description, post one comment on the pull request that names the finding and gives the old text and the new text. Comment on the pull request for nothing else.

Findings to resolve:
- None

1. Reproduce each finding before you fix it. If a finding is wrong, change nothing for it, and say why in your reply.
2. Fix it with the smallest change that resolves it, within the description's Scope; where a finding is about a test, add or correct the test.
3. Run the repository's checks, and verify on the running app the fixed behavior and every acceptance criterion your change touches. Verify on the preview, https://bolt-pr-526.mimukodik.hu; first make sure it serves the pull request's last commit, using the repository's wait command where it has one. If the preview can't be deployed, reply Needs human.
4. If you changed the code, push, and wait for CI on the new last commit as your drill does.

Reply in exactly one of these formats, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment on this issue: Linear posts your reply as a comment.

In Translation-only, write yes only if every changed file of the pull request, after your fix, changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; if anything else changed, or the project has no such check, write no.

If you pushed your fix, or everything turned out to need no change, reply:

```json
{
  "Fixes": [
    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, one per finding,
    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, only if there is a request above
  ],
  "CI": "<green | red: <the failing checks>>",
  "Preview": "<preview URL | None: <why this repository has no preview>>",
  "Translation-only": "<yes: <the check's command> → <its output> | no>"
}
```

In every other case, reply:

```json
{"Needs human": "<what stops you>"}
```

Fix this first (try 3 of 3): pull request mi-bolt#526 cannot be merged: it has a merge conflict with main. Bring its branch up to date with main as your drill does and resolve the conflicts within the description's Scope; push, and wait for CI on the new last commit; if it is red, find the cause and fix it within the Scope. Reply in the fix format above, with no F entry in Fixes (there is no finding to answer); the program checks that the head moved. Also: your previous reply could not be read: CI is missing. Reply again in exactly the format above.
