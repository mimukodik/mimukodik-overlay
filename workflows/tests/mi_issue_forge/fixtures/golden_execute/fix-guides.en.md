@pixi -rsn=high

Fix pull request https://github.com/mimukodik/agent-native/pull/270 for this issue; this is fix 1. Resolve the findings below on the pull request's existing branch and push to it. Don't open another branch or pull request, don't comment on the pull request or change its description, don't merge, and leave the issue's labels as they are: the program moves the issue on from your reply, and a new review in a new thread checks your fix.

Findings to resolve:
- F1 [blocking] frontend/src/cart/CartButton.tsx:42 — The checkout button overflows the card below 375 px width — Evidence: Chrome at 360×740 on the preview, screenshot cart-360.png
- F2 [blocking] backend/services/commerce/src/test/java/CartPriceTest.java:1 — The test named under Proof, CartPriceTest › appliesScheduledPrice, is missing — Evidence: rg appliesScheduledPrice → no match

1. Reproduce each finding before you fix it. If a finding is wrong, change nothing for it, and say why in your reply.
2. Read .agents/guides/HOW_TO_DEVELOP.md first and work as it says. Fix it with the smallest change that resolves it, within the description's Scope; where a finding is about a test, add or correct the test.
3. Run the repository's checks, and verify on the running app the fixed behavior and every acceptance criterion your change touches. Verify without a preview: start and check the app, in a browser too, as .agents/guides/HOW_TO_TEST.md says. If .agents/guides/HOW_TO_TEST.md is missing, or the app does not start as it says, reply Needs human.
4. Push, and wait for CI on the new last commit as your drill does.

Reply in exactly one of the formats in ~/github/mimukodik/mi-issue-forge-prompts/en/reply-fix.md: read that file before you reply. Reply as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. Post no other comment: Linear posts your reply as a comment on the issue.

In Preview, write "None: verified locally as HOW_TO_TEST says".
