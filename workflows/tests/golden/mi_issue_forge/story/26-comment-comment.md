🔍 **Automatic review** (code review, then security review)

**acme/shop-api**
- [fixed] src/orders/serialize.ts:41 (correctness) An order without `carrier_payload` throws instead of returning null
Security review: no vulnerabilities.

**acme/shop-web**
- [skipped] src/pages/order/OrderSummary.tsx:18 (simplification) The date formatting duplicates formatDate's locale fallback — skipped: the duplicate is outside the reviewed diff
- [security medium] src/pages/order/OrderSummary.tsx:24 (xss) The estimate label is set with dangerouslySetInnerHTML

**Review fixes pushed**

**acme/shop-api** — `pixi/ber-1042-task0001`
head [`sha0004`](https://github.com/acme/shop-api/commit/sha0004) (GitHub)
- [`sha0004`](https://github.com/acme/shop-api/commit/sha0004) fix(orders): null estimate without a carrier payload