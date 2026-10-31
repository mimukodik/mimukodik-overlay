🛠️ **Fixing security findings, round 1/2**

**acme/shop-web** — `mi-issue-forge/ber-1042-task0001`
head [`sha0005`](https://github.com/acme/shop-web/commit/sha0005) (GitHub)
- [`sha0005`](https://github.com/acme/shop-web/commit/sha0005) fix(order): render the estimate as text
Pixi: The label is plain text now; a test feeds markup and checks it is shown as text.

Check (pass): npm test

**Responses**

- S1 — fixed — Rendered the label as text instead of HTML. — OrderSummary.test.tsx: shows markup in eta as text