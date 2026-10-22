@pixi -rsn=high

Fix pull request {{pr_url}} for this issue; this is fix {{round}}. Resolve the findings below on the pull request's existing branch and push to it. Don't open another branch or pull request, don't comment on the pull request or change its description, don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply, and a new review in a new thread checks your fix.

{{human_request}}

Findings to resolve:
{{findings}}

1. Reproduce each finding before you fix it. If a finding is wrong, change nothing for it, and say why in your reply.
2. {{develop_guide}}Fix it with the smallest change that resolves it, within the description's Scope; where a finding is about a test, add or correct the test.
3. Run the repository's checks, and verify on the running app the fixed behavior and every acceptance criterion your change touches. {{verify_on}} {{verify_stop}}
4. Push, and wait for CI on the new last commit as your drill does.

Reply in exactly one of the formats in {{reply_format}}: read that file before you reply. Reply as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. Post no other comment: Linear posts your reply as a comment on the issue.

{{preview_rule}}
