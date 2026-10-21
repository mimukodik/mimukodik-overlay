// packages/story-node/src/used/calls.ts
import path from "node:path";
import { hasText, digest, fail } from "../data.mjs";
import {
  envelopeFunction,
  pageFunction,
  checkerFunction
} from "./functions.mjs";
function packet(s) {
  const p = s.execution.evidencePacket;
  if (p === null || p === void 0) fail("packet", "execution unavailable");
  return p;
}
function checkIdsOf(p, id, tool, role) {
  const candidates = p.receipts.filter(
    (c) => c.role === role && c.tool === tool
  ), specific = candidates.filter((c) => c.id === id);
  return (specific.length > 0 ? specific : candidates.filter(
    (c) => !/^(?:preflight|page-\d+|run-\d+|resume-\d+|installer-\d+|trusted-\d+|check-\d+)$/.test(
      c.id
    )
  )).map((c) => c.id);
}
function fileChecksAvailable(s) {
  const p = packet(s);
  if (p.save.mode !== "filePath") return true;
  const calls = [
    ["preflight", "page"],
    ["page-0", "page"],
    ["run-0", "capture"]
  ];
  for (const [i, step] of s.steps.entries())
    if ("navigate" in step) {
      calls.push(
        [`page-${String(i + 1)}`, "page"],
        [`resume-${String(i + 1)}`, "capture"]
      );
      if (hasText(s.execution.scriptBase))
        calls.push([`installer-${String(i + 1)}`, "capture"]);
    }
  if (s.execution.trustedPlan !== void 0) {
    calls.push(["end", "end"]);
    for (const [i, a] of s.execution.trustedPlan.actions.entries())
      if (hasText(a.checkFunction))
        calls.push([`check-${String(i)}`, "trusted"]);
  }
  return calls.every(
    ([id, role]) => checkIdsOf(p, id, p.evaluateTool, role).some(
      (cid) => p.receipts.find((c) => c.id === cid)?.checks.some(
        (a) => a.source === "rawTool" && typeof a.equals === "string" && a.equals.includes(
          path.join(path.dirname(s.snapshot), `payload-${id}.json`)
        )
      ) ?? false
    )
  );
}
function callsOf(s, rawPath) {
  const p = s.execution.evidencePacket;
  if (p === null || p === void 0) return {};
  const calls = {};
  const make = (id, tool, args, role, extra = {}) => {
    calls[id] = {
      tool,
      args,
      role,
      checkIds: checkIdsOf(p, id, tool, role),
      takeId: s.takeId,
      contentId: s.contentId,
      pageId: s.execution.pageId,
      ...extra,
      ...typeof args["function"] === "string" && args["function"] !== "" ? { functionHash: digest(args["function"]) } : {}
    };
  };
  const evaluate = (id, fn, role, extra = {}) => {
    const args = {
      pageId: s.execution.pageId,
      function: fn
    };
    if (p.save.mode === "filePath")
      args["filePath"] = path.join(
        path.dirname(s.snapshot),
        `payload-${id}.json`
      );
    make(id, p.evaluateTool, args, role, extra);
  };
  evaluate("preflight", pageFunction(s, 0, null), "page", { segmentStart: 0 });
  make(
    "start",
    p.startTool,
    {
      pageId: s.execution.pageId,
      ...hasText(s.execution.rawPath) ? { filePath: s.execution.rawPath } : {}
    },
    "start"
  );
  make("stop", p.stopTool, { pageId: s.execution.pageId }, "stop");
  if (!hasText(rawPath)) return calls;
  const starts = [
    0,
    ...s.steps.flatMap((x, i) => "navigate" in x ? [i + 1] : [])
  ];
  for (const start of starts) {
    evaluate(`page-${String(start)}`, pageFunction(s, start, rawPath), "page", {
      segmentStart: start
    });
    const source = {
      steps: s.steps.slice(start),
      originalOptions: s.originalOptions,
      effectiveOptions: s.effectiveOptions
    };
    evaluate(
      `${start === 0 ? "run" : "resume"}-${String(start)}`,
      envelopeFunction(s, start, rawPath),
      "capture",
      { segmentStart: start, source }
    );
    if (start !== 0 && hasText(s.execution.scriptBase))
      evaluate(
        `installer-${String(start)}`,
        envelopeFunction(s, start, rawPath, true),
        "capture",
        { segmentStart: start, source }
      );
  }
  if (s.execution.trustedPlan !== void 0) {
    for (const [i, a] of s.execution.trustedPlan.actions.entries()) {
      make(`trusted-${String(i)}`, a.tool, a.args, "trusted", {
        operationIndex: i,
        sourceIndex: a.sourceIndex
      });
      if (hasText(a.checkFunction))
        evaluate(
          `check-${String(i)}`,
          checkerFunction(s.takeId, s.contentId, i, a.checkFunction),
          "trusted",
          { operationIndex: i, sourceIndex: a.sourceIndex }
        );
    }
    evaluate("end", s.execution.trustedPlan.end.function, "end");
  }
  return calls;
}
export {
  callsOf,
  checkIdsOf,
  fileChecksAvailable,
  packet
};
