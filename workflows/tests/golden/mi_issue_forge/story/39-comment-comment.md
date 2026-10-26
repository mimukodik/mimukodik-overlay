👀 **Human code review needed**

- [acme/shop-api#1](https://github.com/acme/shop-api/pull/1)
- [acme/shop-web#2](https://github.com/acme/shop-web/pull/2)

**Notes for the reviewer**
- From the plan check (minor): The test plan could also cover an estimate in the past. (evidence: web/src/components/OrderSummary.tsx:41)
- Deviation from the plan: OrderSummary hides the line when the estimate is in the past; the plan did not say what to show then.

Approve with `pixi-review-approved`. Request changes with `pixi-review-changes` plus a comment.

`mi-issue-forge-gate:task0001abcd:review-1`