// packages/story-node/src/used/trusted-report.ts
import fs from "node:fs";
import path from "node:path";
import { hasText, at, array, fail, message, record, str } from "../data.mjs";
import { checkPage, checkTrustedResult } from "./checks.mjs";
import { receiptPaths, verifyReceipt } from "./receipts.mjs";
function missingTrustedRow(s, row, id) {
  const attempt = path.join(path.dirname(s.snapshot), `attempt-${id}.json`);
  if (fs.existsSync(attempt) || fs.existsSync(receiptPaths(s, id).receipt)) {
    row.state = "unknown";
    row.verification = "missing-result";
  } else {
    row.state = "not-run";
    row.verification = "not-invoked";
  }
}
function reduceTrusted(s, t, evidence, p, rows, errors) {
  const startReceipt = str(evidence["startReceipt"], p), pageReceipt = str(evidence["pageReceipt"], p);
  verifyReceipt(s, startReceipt, t);
  if (startReceipt !== t.startReceipt) fail(p, "wrong start");
  const page = verifyReceipt(s, pageReceipt, t);
  checkPage(s, t, page, 0);
  const plan = s.execution.trustedPlan;
  if (plan === void 0) fail(p, "missing trusted plan");
  const actions = plan.actions, operations = array(evidence["operations"], p);
  for (const row of rows)
    if (row.state === "unknown")
      missingTrustedRow(
        s,
        row,
        row.action === "end" ? "end" : `trusted-${String(row.index)}`
      );
  let previous = pageReceipt, checked = 0;
  for (const [i, value] of operations.entries()) {
    const a = actions[i], op = record(value, p), row = at(rows, i);
    if (a === void 0 || op["operationIndex"] !== i)
      fail(p, "operations reordered");
    const toolReceipt = str(op["toolReceipt"], p), r = verifyReceipt(s, toolReceipt, t, /* @__PURE__ */ new Set(), true);
    if (r.callId !== `trusted-${String(i)}` || r.previousReceipt !== previous)
      fail(p, "operation chain mismatch");
    previous = toolReceipt;
    if (r.status === "error") {
      row.state = "failed";
      row.verification = "tool-error";
      errors.push({
        path: toolReceipt,
        error: "Trusted tool response failed",
        operationIndex: i
      });
      return "error";
    }
    if (hasText(a.checkFunction)) {
      row.state = "pending";
      row.verification = "missing-check";
      if (!Boolean(op["checkReceipt"])) break;
      const checkReceipt = str(op["checkReceipt"], p), c = verifyReceipt(s, checkReceipt, t, /* @__PURE__ */ new Set(), true);
      if (c.callId !== `check-${String(i)}` || c.previousReceipt !== previous)
        fail(p, "trusted checker chain mismatch");
      try {
        checkTrustedResult(s, c, i);
      } catch (error) {
        row.state = "failed";
        row.verification = "failed-check";
        errors.push({
          path: checkReceipt,
          error: message(error),
          operationIndex: i
        });
        return "error";
      }
      previous = checkReceipt;
    }
    row.state = "completed";
    row.verification = "verified";
    checked++;
  }
  for (let i = operations.length; i < actions.length; i++)
    missingTrustedRow(s, at(rows, i), `trusted-${String(i)}`);
  const endRow = at(rows, actions.length);
  if (checked !== actions.length || !Boolean(evidence["endReceipt"])) {
    missingTrustedRow(s, endRow, "end");
    return "partial";
  }
  const endReceipt = str(evidence["endReceipt"], p), end = verifyReceipt(s, endReceipt, t, /* @__PURE__ */ new Set(), true);
  if (end.callId !== "end" || end.previousReceipt !== previous)
    fail(p, "end missing");
  if (end.status === "error") {
    endRow.state = "failed";
    endRow.verification = "tool-error";
    errors.push({ path: endReceipt, error: "Prepared end response failed" });
    return "error";
  }
  endRow.state = "completed";
  endRow.verification = "verified";
  return "complete";
}
export {
  missingTrustedRow,
  reduceTrusted
};
