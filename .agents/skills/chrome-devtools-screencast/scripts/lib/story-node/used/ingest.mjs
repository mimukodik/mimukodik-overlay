// packages/story-node/src/used/ingest.ts
import fs from "node:fs";
import {
  hasText,
  fail,
  jsonValue,
  same,
  StoryError,
  message,
  isObject
} from "../data.mjs";
import { packet } from "./calls.mjs";
import { decodeCall, payloadOf } from "./decoders.mjs";
import {
  bounded,
  absolute,
  publishDirectory,
  readJSON
} from "./publication.mjs";
import { receiptOf } from "./admission.mjs";
import { chain, receiptPaths, verifyReceipt } from "./receipts.mjs";
import { checkedUsedCall } from "./invocation.mjs";
import { snapshotCore } from "./snapshot.mjs";
import { bindUsedTake, recoveryTake, takeOf } from "./take.mjs";
import { recordFor } from "./evidence.mjs";
function ingestUsedResult(snapshotPath, callId, toolResult, { savedPayloadPath } = {}) {
  jsonValue(toolResult);
  bounded(toolResult, "toolResult");
  const s = snapshotCore(snapshotPath);
  if (!s.executionAvailable) fail(snapshotPath, "execution unavailable");
  let t;
  const call = s.calls[callId] ?? (t = takeOf(s)).calls[callId];
  if (call === void 0) fail("callId", "not prepared");
  const paths = receiptPaths(s, callId);
  if (fs.existsSync(paths.dir)) {
    const r2 = receiptOf(readJSON(paths.receipt));
    if (!same(readJSON(paths.toolResultFile), toolResult))
      fail(paths.receipt, "conflicting repeat");
    if (r2.status !== "accepted") fail(paths.receipt, "prior error receipt");
    verifyReceipt(
      s,
      paths.receipt,
      t ?? (callId === "preflight" || callId === "start" ? null : takeOf(s))
    );
    const binding2 = callId === "start" ? bindUsedTake(snapshotPath, paths.receipt) : void 0, history2 = chain(s), index = history2.findIndex((x) => x.callId === callId);
    const evidence2 = ["preflight", "start"].includes(callId) ? void 0 : recordFor(
      s,
      t ?? (callId === "stop" ? recoveryTake(s) : takeOf(s)),
      paths.receipt,
      history2.slice(0, index)
    );
    return {
      ok: true,
      status: "accepted",
      receipt: paths.receipt,
      callId,
      ...binding2 === void 0 ? {} : { binding: binding2 },
      ...hasText(evidence2) ? { evidence: evidence2 } : {}
    };
  }
  checkedUsedCall(snapshotPath, callId, true);
  const history = chain(s), previous = history.at(-1);
  let decoded, error;
  const filePath = call.args["filePath"], expectedFile = call.tool === packet(s).evaluateTool && typeof filePath === "string" ? filePath : void 0;
  if (savedPayloadPath !== expectedFile)
    fail("savedPayloadPath", "must equal prepared filePath");
  try {
    if (hasText(expectedFile)) {
      absolute(expectedFile, "savedPayloadPath");
      if (fs.lstatSync(expectedFile).isSymbolicLink() || fs.statSync(expectedFile).nlink !== 1)
        fail("savedPayloadPath", "aliases forbidden");
    }
    decoded = decodeCall(s, call, toolResult, expectedFile);
    if (call.role === "start" && hasText(s.execution.rawPath) && payloadOf(decoded)["rawPath"] !== s.execution.rawPath)
      fail("rawPath", "explicit path mismatch");
    if (call.role === "stop" && payloadOf(decoded)["rawPath"] !== recoveryTake(s).rawPath)
      fail("rawPath", "stop path mismatch");
  } catch (caught) {
    error = caught instanceof StoryError ? caught : new StoryError(
      isObject(caught) && typeof caught["path"] === "string" ? caught["path"] : "",
      message(caught)
    );
  }
  const r = {
    schema_version: 1,
    kind: "receipt",
    callId,
    takeId: s.takeId,
    contentId: s.contentId,
    tool: call.tool,
    args: call.args,
    ...hasText(call.functionHash) ? { functionHash: call.functionHash } : {},
    role: call.role,
    ...call.segmentStart === void 0 ? {} : { segmentStart: call.segmentStart },
    ...call.operationIndex === void 0 ? {} : { operationIndex: call.operationIndex },
    ...previous === void 0 ? {} : { previousReceipt: receiptPaths(s, previous.callId).receipt },
    toolResultFile: paths.toolResultFile,
    ...decoded === void 0 ? {} : { payloadFile: paths.payloadFile },
    checks: decoded?.checks ?? [],
    status: error === void 0 ? "accepted" : "error"
  };
  publishDirectory(paths.dir, {
    "tool-result.json": toolResult,
    ...decoded === void 0 ? {} : { "payload.json": decoded.payload },
    "receipt.json": r
  });
  if (error !== void 0) {
    error.receipt = paths.receipt;
    throw error;
  }
  const binding = callId === "start" ? bindUsedTake(snapshotPath, paths.receipt) : void 0, evidence = callId === "preflight" || callId === "start" ? void 0 : recordFor(
    s,
    t ?? (callId === "stop" ? recoveryTake(s) : takeOf(s)),
    paths.receipt,
    history
  );
  return {
    ok: true,
    status: "accepted",
    receipt: paths.receipt,
    callId,
    ...binding === void 0 ? {} : { binding },
    ...hasText(evidence) ? { evidence } : {}
  };
}
export {
  ingestUsedResult
};
