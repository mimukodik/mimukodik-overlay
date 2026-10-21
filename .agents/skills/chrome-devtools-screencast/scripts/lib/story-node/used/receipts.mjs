// packages/story-node/src/used/receipts.ts
import fs from "node:fs";
import path from "node:path";
import { hasText, fail, record, same, StoryError } from "../data.mjs";
import { absolute, readJSON } from "./publication.mjs";
import { receiptOf } from "./admission.mjs";
import { decodeCall } from "./decoders.mjs";
import { packet } from "./calls.mjs";
import { checkNavigation, checkPage, checkTrustedPrevious } from "./checks.mjs";
function receiptPaths(s, id) {
  if (!/^[a-z]+(?:-\d+)?$/.test(id)) fail("callId", "invalid call ID");
  const dir = path.join(path.dirname(s.snapshot), `receipt-${id}`);
  return {
    dir,
    receipt: path.join(dir, "receipt.json"),
    toolResultFile: path.join(dir, "tool-result.json"),
    payloadFile: path.join(dir, "payload.json")
  };
}
function chain(s) {
  const root = path.dirname(s.snapshot), entries = fs.readdirSync(root).filter((n) => /^receipt-[a-z]+(?:-\d+)?$/.test(n)).map((n) => receiptOf(readJSON(path.join(root, n, "receipt.json"))));
  const ordered = [], remaining = entries.slice();
  let previous;
  while (remaining.length > 0) {
    const matches = remaining.filter((r2) => r2.previousReceipt === previous), r = matches[0];
    if (matches.length !== 1 || r === void 0)
      fail("receipts", "conflicting or missing receipt chain");
    remaining.splice(remaining.indexOf(r), 1);
    ordered.push(r);
    previous = receiptPaths(s, r.callId).receipt;
  }
  return ordered;
}
function verifyReceipt(s, p, t, seen = /* @__PURE__ */ new Set(), allowError = false) {
  absolute(p, "receipt");
  if (seen.has(p)) fail(p, "receipt chain cycle");
  seen.add(p);
  const r = receiptOf(readJSON(p)), paths = receiptPaths(s, r.callId);
  if (p !== paths.receipt || r.takeId !== s.takeId || r.contentId !== s.contentId)
    fail(p, "foreign receipt");
  const call = t?.calls[r.callId] ?? s.calls[r.callId];
  if (call === void 0 || !same(
    readJSON(path.join(path.dirname(s.snapshot), `attempt-${r.callId}.json`)),
    { schema_version: 1, callId: r.callId, call }
  ) || r.tool !== call.tool || !same(r.args, call.args) || r.functionHash !== call.functionHash || r.role !== call.role || r.segmentStart !== call.segmentStart || r.operationIndex !== call.operationIndex || r.toolResultFile !== paths.toolResultFile)
    fail(p, "receipt not a prepared invocation");
  const raw = readJSON(r.toolResultFile), filePath = typeof call.args["filePath"] === "string" ? call.args["filePath"] : void 0;
  if (r.status !== "accepted") {
    if (!allowError) fail(p, "nonpositive receipt");
    try {
      decodeCall(s, call, raw, filePath);
      fail(p, "error receipt contains positive response");
    } catch (error) {
      if (error instanceof StoryError && error.path === p) throw error;
    }
    if (hasText(r.previousReceipt))
      verifyReceipt(s, r.previousReceipt, t, seen, true);
    return { ...r, raw };
  }
  const decoded = decodeCall(
    s,
    call,
    raw,
    hasText(filePath) && call.tool === packet(s).evaluateTool ? filePath : void 0
  );
  if (r.payloadFile !== paths.payloadFile || !same(readJSON(r.payloadFile), decoded.payload) || !same(r.checks, decoded.checks))
    fail(p, "normalized payload differs from actual tool response");
  const prior = hasText(r.previousReceipt) ? verifyReceipt(s, r.previousReceipt, t, seen, allowError) : null;
  if (r.callId === "preflight") {
    const payload = record(decoded.payload, "payload");
    if (prior !== null || payload["ok"] !== true || payload["pendingRaw"] !== null || payload["origin"] !== s.execution.origin)
      fail(p, "startup check failed");
  } else if (r.callId === "start") {
    if (prior?.callId !== "preflight") fail(p, "start lacks preflight");
  } else
    switch (r.role) {
      case "page": {
        if (prior?.status !== "accepted" || prior.callId === "stop")
          fail(p, "unknown page execution domain");
        if (r.segmentStart === 0 && prior.callId !== "start")
          fail(p, "page must follow own start");
        if (r.segmentStart !== void 0 && r.segmentStart > 0)
          checkNavigation(s, prior, r.segmentStart);
        break;
      }
      case "capture": {
        if (t === null || prior?.role !== "page" || r.segmentStart === void 0)
          fail(p, "capture lacks page/start domain");
        checkPage(s, t, prior, r.segmentStart);
        break;
      }
      case "trusted": {
        if (r.callId.startsWith("check-")) {
          if (prior?.callId !== `trusted-${String(r.operationIndex)}`)
            fail(p, "trusted checker order mismatch");
        } else if (r.operationIndex === 0) {
          if (t === null || prior?.role !== "page")
            fail(p, "trusted lacks page domain");
          checkPage(s, t, prior, 0);
        } else {
          if (r.operationIndex === void 0)
            fail(p, "trusted operation missing");
          checkTrustedPrevious(s, prior ?? void 0, r.operationIndex - 1);
        }
        break;
      }
      case "end": {
        const plan = s.execution.trustedPlan;
        if (plan === void 0) fail(p, "missing trusted plan");
        checkTrustedPrevious(s, prior ?? void 0, plan.actions.length - 1);
        break;
      }
      case "start":
      case "stop":
        break;
    }
  return { ...r, payload: decoded.payload };
}
export {
  chain,
  receiptPaths,
  verifyReceipt
};
