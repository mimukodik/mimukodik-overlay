// packages/story-node/src/used/evidence.ts
import path from "node:path";
import { hasText, fail } from "../data.mjs";
import { receiptOf } from "./admission.mjs";
import { readJSON, publishFile } from "./publication.mjs";
import { receiptPaths, verifyReceipt } from "./receipts.mjs";
import { snapshotCore } from "./snapshot.mjs";
import { takeOf, recoveryTake } from "./take.mjs";
import { str } from "../data.mjs";
function recordFor(s, t, receipt, history) {
  const r = receiptOf(readJSON(receipt)), root = path.dirname(s.snapshot), page = history.findLast(
    (x) => x.role === "page" && x.segmentStart === r.segmentStart
  ), prior = history.findLast((x) => x.role === "capture");
  if (r.role === "capture" && r.status === "accepted") {
    const record = {
      schema_version: 1,
      kind: "segment",
      takeId: s.takeId,
      contentId: s.contentId,
      segmentStart: r.segmentStart,
      captureReceipt: receipt,
      pageReceipt: page === void 0 ? void 0 : receiptPaths(s, page.callId).receipt,
      startReceipt: t.startReceipt,
      ...prior === void 0 ? {} : { previousSegmentReceipt: receiptPaths(s, prior.callId).receipt },
      ...r.segmentStart !== void 0 && r.segmentStart > 0 ? {
        continuationReceipt: path.join(
          root,
          `continuation-${String(r.segmentStart)}.json`
        )
      } : {}
    };
    const dest = path.join(root, `segment-${String(r.segmentStart)}.json`);
    publishFile(dest, record);
    return dest;
  }
  if (r.role === "page" && r.segmentStart !== void 0 && r.segmentStart > 0 && r.status === "accepted" && prior !== void 0) {
    const c = {
      schema_version: 1,
      kind: "continuation",
      takeId: s.takeId,
      contentId: s.contentId,
      segmentStart: r.segmentStart,
      previousSegmentStart: prior.segmentStart,
      captureReceipt: receiptPaths(s, prior.callId).receipt,
      pageReceipt: receipt,
      startReceipt: t.startReceipt
    };
    const dest = path.join(root, `continuation-${String(r.segmentStart)}.json`);
    publishFile(dest, c);
    return dest;
  }
  if ((r.role === "trusted" || r.callId === "end") && r.status === "accepted") {
    const plan = s.execution.trustedPlan;
    if (plan === void 0) fail("trusted", "plan missing");
    const observed = [...history, r];
    const operations = plan.actions.flatMap(
      (a, i) => observed.some((x) => x.callId === `trusted-${String(i)}`) ? [
        {
          operationIndex: i,
          toolReceipt: receiptPaths(s, `trusted-${String(i)}`).receipt,
          ...hasText(a.checkFunction) && observed.some((x) => x.callId === `check-${String(i)}`) ? {
            checkReceipt: receiptPaths(s, `check-${String(i)}`).receipt
          } : {}
        }
      ] : []
    );
    const c = {
      schema_version: 1,
      kind: "trusted",
      takeId: s.takeId,
      contentId: s.contentId,
      pageReceipt: receiptPaths(s, "page-0").receipt,
      startReceipt: t.startReceipt,
      operations,
      ...r.callId === "end" ? { endReceipt: receipt } : {}
    }, dest = path.join(root, `trusted-${r.callId}.json`);
    publishFile(dest, c);
    return dest;
  }
  return void 0;
}
function interruptUsedStory(snapshotPath, resultReceipt, reason) {
  const s = snapshotCore(snapshotPath);
  str(reason, "reason");
  let t;
  try {
    t = takeOf(s);
  } catch {
    t = recoveryTake(s);
  }
  const r = verifyReceipt(s, resultReceipt, t, /* @__PURE__ */ new Set(), true);
  if (r.callId !== "stop" && r.status !== "error")
    fail(resultReceipt, "interruption needs actual stop/tool failure");
  const evidence = path.join(
    path.dirname(snapshotPath),
    `interrupted-${r.callId}.json`
  );
  publishFile(evidence, {
    schema_version: 1,
    kind: "interrupted",
    takeId: s.takeId,
    contentId: s.contentId,
    reason,
    resultReceipt
  });
  return { ok: true, status: "retained", evidence };
}
export {
  interruptUsedStory,
  recordFor
};
