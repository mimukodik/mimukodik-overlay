🔍 **Automatic review** (code review, then security review)

**acme/shop-api**
- [fixed] src/orders/serialize.ts:41 (correctness) An order without `carrier_payload` throws instead of returning null
Failure scenario: GET /orders/:id for an order created before 2024 returns 500
Security review: no vulnerabilities.

**acme/shop-web**
- [skipped] src/pages/order/OrderSummary.tsx:18 (simplification) The date formatting duplicates formatDate's locale fallback — skipped: the verifier concluded CONFIRMED, but it is not fixed here because the duplicate is outside the reviewed diff, and the duplication existed before this change
Failure scenario: two places to change when the fallback locale changes
- [security medium] src/pages/order/OrderSummary.tsx:24 (xss) The estimate label is set with dangerouslySetInnerHTML
Exploit scenario: a carrier payload with `<img onerror=…>` in eta runs script in the customer's browser
Recommendation: render the label as text

**Review fixes pushed**

**acme/shop-api** — `mi-issue-forge/ber-1042-task0001`
head [`sha0004`](https://github.com/acme/shop-api/commit/sha0004) (GitHub)
- [`sha0004`](https://github.com/acme/shop-api/commit/sha0004) fix(orders): null estimate without a carrier payload