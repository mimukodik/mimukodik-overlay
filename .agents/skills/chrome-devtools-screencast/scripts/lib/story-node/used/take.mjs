// packages/story-node/src/used/take.ts
import path from "node:path";
import { hasText, fail, record, same, str } from "../data.mjs";
import { callsOf } from "./calls.mjs";
import { payloadOf } from "./decoders.mjs";
import { readJSON, publishFile } from "./publication.mjs";
import { receiptPaths, verifyReceipt } from "./receipts.mjs";
import { snapshotCore } from "./snapshot.mjs";
function takeOf(s) {
  const raw = readJSON(path.join(path.dirname(s.snapshot), "take.json")), t = record(raw, "take.json"), rawPath = str(t["rawPath"], "rawPath"), startReceipt = str(t["startReceipt"], "startReceipt");
  const expected = {
    schema_version: 1,
    takeId: s.takeId,
    contentId: s.contentId,
    pageId: s.execution.pageId,
    rawPath,
    startReceipt,
    calls: callsOf(s, rawPath)
  };
  if (!same(raw, expected))
    fail("take.json", "binding or generated invocations changed");
  return expected;
}
function recoveryTake(s) {
  const startReceipt = receiptPaths(s, "start").receipt, r = verifyReceipt(s, startReceipt, null), p = payloadOf(r);
  if (r.callId !== "start" || !Boolean(p["rawPath"]) || hasText(s.execution.rawPath) && p["rawPath"] !== s.execution.rawPath)
    fail("stop", "own positive start is unknown");
  const rawPath = str(p["rawPath"], "rawPath");
  return {
    schema_version: 1,
    takeId: s.takeId,
    contentId: s.contentId,
    pageId: s.execution.pageId,
    rawPath,
    startReceipt,
    calls: callsOf(s, rawPath)
  };
}
function bindUsedTake(snapshotPath, startReceipt) {
  const s = snapshotCore(snapshotPath);
  if (!s.executionAvailable) fail(snapshotPath, "execution unavailable");
  const r = verifyReceipt(s, startReceipt, null);
  if (r.callId !== "start") fail(startReceipt, "requires accepted start");
  const rawPath = str(payloadOf(r)["rawPath"], "rawPath");
  if (hasText(s.execution.rawPath) && rawPath !== s.execution.rawPath)
    fail(startReceipt, "native path differs from explicit path");
  const t = {
    schema_version: 1,
    takeId: s.takeId,
    contentId: s.contentId,
    pageId: s.execution.pageId,
    rawPath,
    startReceipt,
    calls: callsOf(s, rawPath)
  };
  const dest = path.join(path.dirname(snapshotPath), "take.json");
  publishFile(dest, t);
  return { ok: true, status: "bound", path: dest, rawPath };
}
export {
  bindUsedTake,
  recoveryTake,
  takeOf
};
