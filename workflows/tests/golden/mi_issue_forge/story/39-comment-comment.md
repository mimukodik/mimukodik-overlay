👀 **Human code review needed**

- [acme/shop-api#1](https://github.com/acme/shop-api/pull/1)
- [acme/shop-web#2](https://github.com/acme/shop-web/pull/2)

**Notes for the reviewer**
- From the plan check (minor): The test plan could also cover an estimate in the past. (evidence: web/src/components/OrderSummary.tsx:41)
- Deviation from the plan: OrderSummary hides the line when the estimate is in the past; the plan did not say what to show then.
- Changed later by CI fix, attempt 1/3 in acme/shop-api: Fixed the fixture; the API returns a plain ISO date as planned.
- Changed later by Review in acme/shop-api: Fixed one correctness finding. (fixed: src/orders/serialize.ts:41 An order without `carrier_payload` throws instead of returning null)
- Changed later by Fixing security findings, round 1/2 in acme/shop-web: The label is plain text now; a test feeds markup and checks it is shown as text.

Approve with `pixi-review-approved`. Request changes with `pixi-review-changes` plus a comment.

`mi-issue-forge-gate:task0001abcd:review-1`