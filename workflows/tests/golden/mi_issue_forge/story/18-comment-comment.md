🛠️ **Implementation**

**acme/shop-api** — `mi-issue-forge/ber-1042-task0001`
head [`sha0001`](https://github.com/acme/shop-api/commit/sha0001) (GitHub)
- [`sha0001`](https://github.com/acme/shop-api/commit/sha0001) feat(orders): return the delivery estimate
Pixi: The order response has `delivery_estimate` from `carrier_payload.eta`.

Check (pass): npm test

**acme/shop-web** — `mi-issue-forge/ber-1042-task0001`
head [`sha0002`](https://github.com/acme/shop-web/commit/sha0002) (GitHub)
- [`sha0002`](https://github.com/acme/shop-web/commit/sha0002) feat(order): show the delivery estimate
Pixi: OrderSummary shows “Arrives <date>” with formatDate.

Check (pass): npm test

**Deviations from the plan**

- OrderSummary hides the line when the estimate is in the past; the plan did not say what to show then.