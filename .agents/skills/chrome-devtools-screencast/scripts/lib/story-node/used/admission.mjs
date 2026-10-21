// packages/story-node/src/used/admission.ts
import { decodeSteps } from "../../story-browser/validation.mjs";
import {
  array,
  fail,
  integer,
  jsonValue,
  number,
  obj,
  record,
  str
} from "../data.mjs";
import { roleOf } from "./packet.mjs";
function callOf(v) {
  const c = record(v, "call"), args = record(c["args"], "call.args"), checkIds = array(c["checkIds"], "call.checkIds").map(
    (x) => str(x, "checkId")
  );
  const role = roleOf(c["role"]), tool = str(c["tool"], "call.tool"), takeId = str(c["takeId"], "call.takeId"), contentId = str(c["contentId"], "call.contentId"), pageId = integer(c["pageId"], "call.pageId");
  jsonValue(args);
  let source;
  if (c["source"] !== void 0) {
    const value = obj(c["source"], "call.source", [
      "steps",
      "originalOptions",
      "effectiveOptions"
    ]), suppliedSteps = array(value["steps"], "call.source.steps"), steps = suppliedSteps.length === 0 ? [] : decodeSteps(suppliedSteps), originalOptions = record(value["originalOptions"], "originalOptions"), effective = record(value["effectiveOptions"], "effectiveOptions"), endWait = number(effective["endWait"], "endWait");
    if (endWait < 0) fail("endWait", "must be finite >=0");
    jsonValue(originalOptions);
    source = { steps, originalOptions, effectiveOptions: { endWait } };
  }
  return {
    tool,
    args,
    role,
    checkIds,
    takeId,
    contentId,
    pageId,
    ...source === void 0 ? {} : { source },
    ...c["functionHash"] === void 0 ? {} : { functionHash: str(c["functionHash"], "functionHash") },
    ...c["segmentStart"] === void 0 ? {} : { segmentStart: integer(c["segmentStart"], "segmentStart") },
    ...c["operationIndex"] === void 0 ? {} : { operationIndex: integer(c["operationIndex"], "operationIndex") },
    ...c["sourceIndex"] === void 0 ? {} : { sourceIndex: integer(c["sourceIndex"], "sourceIndex") }
  };
}
function callsFrom(v) {
  return Object.fromEntries(
    Object.entries(record(v, "calls")).map(([k, c]) => [k, callOf(c)])
  );
}
function receiptOf(v) {
  const r = record(v, "receipt");
  if (r["schema_version"] !== 1 || r["kind"] !== "receipt")
    fail("receipt", "invalid receipt envelope");
  const status = r["status"];
  if (status !== "accepted" && status !== "error")
    fail("receipt", "invalid status");
  const checks = array(r["checks"], "receipt.checks").map((v2) => {
    const c = record(v2, "receipt.check");
    if (typeof c["ok"] !== "boolean") fail("receipt.check", "invalid status");
    return { id: str(c["id"], "receipt.check.id"), ok: c["ok"] };
  });
  return {
    schema_version: 1,
    kind: "receipt",
    callId: str(r["callId"], "receipt.callId"),
    takeId: str(r["takeId"], "receipt.takeId"),
    contentId: str(r["contentId"], "receipt.contentId"),
    tool: str(r["tool"], "receipt.tool"),
    args: record(r["args"], "receipt.args"),
    role: roleOf(r["role"]),
    toolResultFile: str(r["toolResultFile"], "receipt.toolResultFile"),
    status,
    checks,
    ...r["functionHash"] === void 0 ? {} : { functionHash: str(r["functionHash"], "functionHash") },
    ...r["segmentStart"] === void 0 ? {} : { segmentStart: integer(r["segmentStart"], "segmentStart") },
    ...r["operationIndex"] === void 0 ? {} : { operationIndex: integer(r["operationIndex"], "operationIndex") },
    ...r["previousReceipt"] === void 0 ? {} : { previousReceipt: str(r["previousReceipt"], "previousReceipt") },
    ...r["payloadFile"] === void 0 ? {} : { payloadFile: str(r["payloadFile"], "payloadFile") }
  };
}
export {
  callOf,
  callsFrom,
  receiptOf
};
