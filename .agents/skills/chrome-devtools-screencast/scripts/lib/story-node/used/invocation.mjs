// packages/story-node/src/used/invocation.ts
import fs from "node:fs";
import path from "node:path";
import { fail, same } from "../data.mjs";
import { packet } from "./calls.mjs";
import { checkNavigation, checkPage, checkTrustedPrevious } from "./checks.mjs";
import { payloadOf } from "./decoders.mjs";
import { readJSON, publishFile } from "./publication.mjs";
import { chain, receiptPaths, verifyReceipt } from "./receipts.mjs";
import { snapshotCore } from "./snapshot.mjs";
import { recoveryTake, takeOf } from "./take.mjs";
function checkedUsedCall(snapshotPath, callId, ingesting = false) {
  const s = snapshotCore(snapshotPath);
  if (!s.executionAvailable) fail(snapshotPath, "execution/save unavailable");
  const history = chain(s);
  let call = s.calls[callId], t;
  if (call === void 0) {
    t = takeOf(s);
    call = t.calls[callId];
  }
  if (call === void 0) fail("callId", "not prepared");
  if (history.some((x) => x.callId === callId))
    fail("callId", "already invoked; do not replay");
  const attemptPath = path.join(
    path.dirname(snapshotPath),
    `attempt-${callId}.json`
  );
  if (!ingesting && fs.existsSync(attemptPath))
    fail("callId", "prior invocation outcome is unknown; do not replay");
  if (ingesting && fs.existsSync(attemptPath) && !same(readJSON(attemptPath), { schema_version: 1, callId, call }))
    fail(attemptPath, "attempt binding changed");
  if (callId === "stop") recoveryTake(s);
  if (callId === "preflight") {
    if (history.length > 0) fail("preflight", "take already started");
  } else if (callId === "start") {
    const last = history.at(-1);
    if (last?.callId !== "preflight" || last.status !== "accepted" || payloadOf(verifyReceipt(s, receiptPaths(s, "preflight").receipt, null))["ok"] !== true)
      fail("start", "requires accepted empty-storage preflight");
  } else if (callId !== "stop") {
    t ??= takeOf(s);
    verifyReceipt(s, t.startReceipt, t);
    if (history.some((r) => r.callId === "stop" || r.status !== "accepted") || fs.readdirSync(path.dirname(snapshotPath)).some(
      (n) => /^attempt-[a-z]+(?:-\d+)?\.json$/.test(n) && n !== `attempt-${callId}.json` && !fs.existsSync(receiptPaths(s, n.slice(8, -5)).receipt)
    ))
      fail(
        "callId",
        "prior stop/error/unknown invocation leaves execution domain unknown"
      );
    const last = history.at(-1);
    const prior = () => verifyReceipt(
      s,
      receiptPaths(s, last?.callId ?? "invalid").receipt,
      t ?? null
    );
    switch (call.role) {
      case "page": {
        if (call.segmentStart === 0 && last?.callId !== "start")
          fail("page", "requires own start");
        if (call.segmentStart !== void 0 && call.segmentStart > 0)
          checkNavigation(s, prior(), call.segmentStart);
        break;
      }
      case "capture": {
        if (s.route !== "storyboard")
          fail("capture", "trusted route requires its packet");
        if (call.segmentStart === void 0) fail("capture", "segment missing");
        checkPage(s, t, prior(), call.segmentStart);
        break;
      }
      case "trusted": {
        if (callId.startsWith("check-")) {
          if (last?.callId !== `trusted-${String(call.operationIndex)}`)
            fail("trusted", "check requires its operation");
        } else if (call.operationIndex === 0) checkPage(s, t, prior(), 0);
        else {
          if (call.operationIndex === void 0)
            fail("trusted", "operation missing");
          checkTrustedPrevious(s, prior(), call.operationIndex - 1);
        }
        break;
      }
      case "end": {
        const plan = s.execution.trustedPlan;
        if (plan === void 0) fail("trusted", "plan missing");
        checkTrustedPrevious(s, prior(), plan.actions.length - 1);
        break;
      }
      case "start":
      case "stop":
        break;
    }
  }
  const filePath = call.args["filePath"];
  if (!ingesting && typeof filePath === "string" && filePath !== "" && call.tool === packet(s).evaluateTool && fs.existsSync(filePath))
    fail("filePath", "prepared fresh destination already exists");
  publishFile(attemptPath, { schema_version: 1, callId, call });
  return { ok: true, callId, tool: call.tool, args: call.args };
}
function usedCall(snapshotPath, callId) {
  return checkedUsedCall(snapshotPath, callId);
}
export {
  checkedUsedCall,
  usedCall
};
