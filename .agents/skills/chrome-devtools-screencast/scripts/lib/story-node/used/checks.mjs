// packages/story-node/src/used/checks.ts
import { hasText, at, fail, isObject, same } from "../data.mjs";
import { expectedPending } from "./functions.mjs";
import { payloadOf } from "./decoders.mjs";
function checkPage(s, t, r, start) {
  if (r.role !== "page" || r.segmentStart !== start)
    fail("pageReceipt", "wrong page check");
  const p = payloadOf(r);
  if (p["ok"] !== true || p["takeId"] !== s.takeId || p["contentId"] !== s.contentId || p["pageId"] !== s.execution.pageId || p["rawPath"] !== t.rawPath || p["origin"] !== s.execution.origin || p["segmentStart"] !== start)
    fail("pageReceipt", "page identity or source check failed");
  let pending;
  try {
    pending = JSON.parse(
      typeof p["pendingRaw"] === "string" && p["pendingRaw"] !== "" ? p["pendingRaw"] : "null"
    );
  } catch {
    fail("pageReceipt", "malformed storage");
  }
  if (start === 0 && p["pendingRaw"] !== null)
    fail("pageReceipt", "startup storage must be absent");
  const prior = start === 0 ? void 0 : at(s.steps, start - 1);
  if (!same(pending, expectedPending(s, start)) || !same(p["pending"], pending) || start !== 0 && (prior === void 0 || !("navigate" in prior) || p["url"] !== prior["navigate"]))
    fail("pageReceipt", "destination/suffix/options mismatch");
}
function checkNavigation(s, r, start) {
  const next = r?.segmentStart, nav = typeof next === "number" ? s.steps.findIndex((x, i) => i >= next && "navigate" in x) : -1, p = r !== void 0 && isObject(r.payload) ? r.payload : void 0, v = p !== void 0 && isObject(p["result"]) ? p["result"] : void 0, step = s.steps[nav];
  if (r?.role !== "capture" || Boolean(p?.["error"]) || !Number.isInteger(next) || typeof next !== "number" || nav < 0 || step === void 0 || !("navigate" in step) || v?.["navigated"] !== step["navigate"] || v?.["at"] !== nav - next || v["remaining"] !== s.steps.length - nav - 1 || start !== void 0 && start !== nav + 1)
    fail("navigation", "navigation result mismatch");
  return nav;
}
function checkTrustedResult(s, r, index) {
  const p = r !== void 0 && isObject(r.payload) ? r.payload : void 0, result = p !== void 0 && isObject(p["result"]) ? p["result"] : void 0;
  if (r?.callId !== `check-${String(index)}` || p?.["takeId"] !== s.takeId || p["contentId"] !== s.contentId || p["operationIndex"] !== index || result?.["ok"] !== true)
    fail("trusted", "required trusted assertion failed");
}
function checkTrustedPrevious(s, r, index) {
  const plan = s.execution.trustedPlan;
  if (plan === void 0) fail("trusted", "missing plan");
  const required = hasText(at(plan.actions, index).checkFunction);
  if (r?.callId !== `${required ? "check" : "trusted"}-${String(index)}`)
    fail("trusted", "required ordered trusted operation/check missing");
  if (required) checkTrustedResult(s, r, index);
}
export {
  checkNavigation,
  checkPage,
  checkTrustedPrevious,
  checkTrustedResult
};
