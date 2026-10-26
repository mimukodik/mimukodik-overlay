📝 **Plan**

Return the carrier's delivery estimate from the order API as `delivery_estimate` and show it as “Arrives <date>” on the order page, using the customer's locale.

**Context**

Customers ask support when their parcel arrives, although the carrier already sends an estimate that we store in `carrier_payload.eta`. Showing it on the order page answers the question without support.

**Repositories**

**acme/shop-api** — the order API reads the stored carrier payload
  - add `delivery_estimate` (ISO date or null) to the order response
  - read it from `carrier_payload.eta`, never compute it
  - `src/orders/serialize.ts`, `src/orders/serialize.test.ts`
**acme/shop-web** — the order page renders the order response
  - show “Arrives <date>” when `delivery_estimate` is set, in the customer's locale
  - render nothing when it is null
  - `src/pages/order/OrderSummary.tsx`, `src/pages/order/OrderSummary.test.tsx`

**Approach**

- shop-api: map `carrier_payload.eta` to `delivery_estimate` in the serializer
- shop-api: unit tests for an order with and without an estimate
- shop-web: render the estimate with the existing `formatDate` helper
- shop-web: component tests for both cases

**Acceptance criteria**

- GET /orders/:id returns `delivery_estimate` with the carrier's date, or null
- the order page shows “Arrives <date>” in the customer's locale when there is an estimate
- the order page shows nothing about delivery when there is no estimate

**Test plan**

- shop-api: serializer tests with an estimate, without one, and with an empty payload
- shop-web: OrderSummary tests with an estimate and with null

**Risks**

- older orders have no `carrier_payload`; the field must then be null

**Out of scope**

- estimates for orders that are not shipped yet
- email notifications

**Reuses**

- `src/lib/formatDate.ts` — formatDate(date, locale)

**UI**
The change touches the UI (static: a screenshot after the fix). The order page gets a new “Arrives <date>” line; nothing that exists changes, so there is nothing to record before.

**What changed since the previous plan**

- O1 (changed): Added tests without an estimate and with an empty payload.

✅ **Automatic plan check:** The plan covers the issue, both repositories and both cases.

- [minor] The test plan could also cover an estimate in the past. (web/src/components/OrderSummary.tsx:41)

Approve with `pixi-plan-approved`. Request changes with `pixi-plan-changes` plus a comment.

`mi-issue-forge-gate:task0001abcd:plan-1`