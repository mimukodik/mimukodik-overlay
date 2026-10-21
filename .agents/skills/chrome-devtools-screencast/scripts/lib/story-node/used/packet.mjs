// packages/story-node/src/used/packet.ts
import {
  array,
  fail,
  integer,
  isObject,
  jsonValue,
  list,
  number,
  obj,
  str,
  url
} from "../data.mjs";
import { absolute } from "./publication.mjs";
function roleOf(v, p = "check.role") {
  if (v !== "page" && v !== "start" && v !== "stop" && v !== "capture" && v !== "trusted" && v !== "end")
    fail(p, "unknown role");
  return v;
}
function decoderOf(v) {
  if (v !== "evaluate-json" && v !== "single-text" && v !== "native-start" && v !== "native-stop")
    fail("check.decoder", "unknown decoder");
  return v;
}
function requestOf(value = {}) {
  const r = obj(value, "$.request", ["name", "file", "steps"], []), q = { name: false, file: false, steps: false };
  for (const k of Object.keys(r)) {
    const v = r[k];
    if (typeof v !== "boolean") fail(`$.request.${k}`, "must be boolean");
    if (k === "name" || k === "file" || k === "steps") q[k] = v;
  }
  return q;
}
function packetOf(value) {
  if (value === void 0) return null;
  const p = obj(value, "$.execution.evidencePacket", [
    "evaluateTool",
    "startTool",
    "stopTool",
    "save",
    "receipts"
  ]);
  const evaluateTool = str(
    p["evaluateTool"],
    "$.execution.evidencePacket.evaluateTool"
  ), startTool = str(p["startTool"], "$.execution.evidencePacket.startTool"), stopTool = str(p["stopTool"], "$.execution.evidencePacket.stopTool");
  const s = obj(p["save"], "$.execution.evidencePacket.save", [
    "mode",
    "mcpRoots",
    "localWritable"
  ]);
  const mode = s["mode"];
  if (mode !== "inline" && mode !== "filePath")
    fail("$.execution.evidencePacket.save.mode", "must be inline or filePath");
  const localWritable = s["localWritable"];
  if (typeof localWritable !== "boolean")
    fail("$.execution.evidencePacket.save.localWritable", "must be boolean");
  const mcpRoots = s["mcpRoots"] === null ? null : array(s["mcpRoots"], "$.execution.evidencePacket.save.mcpRoots").map(
    (x) => absolute(x, "mcpRoot")
  );
  const ids = /* @__PURE__ */ new Set();
  const receipts = array(
    p["receipts"],
    "$.execution.evidencePacket.receipts"
  ).map((v) => {
    const c = obj(v, "receipt check", [
      "id",
      "role",
      "tool",
      "decoder",
      "checks"
    ]), id = str(c["id"], "check.id");
    if (ids.has(id)) fail("check.id", "duplicate");
    ids.add(id);
    const tool = str(c["tool"], "check.tool"), role = roleOf(c["role"]), decoder = decoderOf(c["decoder"]);
    const checks = list(c["checks"], "check.checks").map((v2) => {
      const a = obj(v2, "assertion", ["source", "path", "equals"]), source = a["source"];
      if (source !== "payload" && source !== "rawTool" && source !== "invocation")
        fail("assertion", "invalid extraction path");
      const path = array(a["path"], "assertion").map((x) => {
        if (typeof x === "string") return x;
        if (typeof x === "number" && Number.isInteger(x) && x >= 0) return x;
        fail("assertion", "invalid extraction path");
      });
      jsonValue(a["equals"]);
      return { source, path, equals: a["equals"] };
    });
    return { id, tool, role, decoder, checks };
  });
  return {
    evaluateTool,
    startTool,
    stopTool,
    save: { mode, mcpRoots, localWritable },
    receipts
  };
}
function planOf(value, length) {
  const t = obj(value, "trustedPlan", ["actions", "end"]);
  const actions = list(t["actions"], "trustedPlan.actions").map((v, i) => {
    const a = obj(
      v,
      `trustedPlan.actions[${String(i)}]`,
      ["sourceIndex", "tool", "args", "expected", "checkFunction"],
      ["sourceIndex", "tool", "args", "expected"]
    );
    const sourceIndex = integer(a["sourceIndex"], "sourceIndex");
    if (sourceIndex >= length) fail("sourceIndex", "out of range");
    const tool = str(a["tool"], "tool"), args = obj(
      a["args"],
      "args",
      Object.keys(isObject(a["args"]) ? a["args"] : {}),
      []
    ), expected = str(a["expected"], "expected");
    return {
      sourceIndex,
      tool,
      args,
      expected,
      ...a["checkFunction"] === void 0 ? {} : { checkFunction: str(a["checkFunction"], "checkFunction") }
    };
  });
  const e = obj(t["end"], "trustedPlan.end", ["function", "holdMs"]), fn = str(e["function"], "end.function"), holdMs = number(e["holdMs"], "end.holdMs");
  if (holdMs < 3700) fail("end.holdMs", "requires verified >=3700 ms");
  return { actions, end: { function: fn, holdMs } };
}
function executionOf(value, length) {
  const e = obj(
    value,
    "$.execution",
    [
      "takeId",
      "pageId",
      "origin",
      "rawPath",
      "scriptBase",
      "trustedPlan",
      "evidencePacket"
    ],
    ["takeId", "pageId", "origin"]
  );
  const takeId = str(e["takeId"], "$.execution.takeId"), pageId = pageIdOf(e["pageId"]), origin = str(e["origin"], "$.execution.origin");
  if (url(origin, "$.execution.origin").origin !== origin)
    fail("$.execution.origin", "must be exact origin");
  const rawPath = e["rawPath"] === void 0 ? void 0 : absolute(e["rawPath"], "$.execution.rawPath");
  const scriptBase = e["scriptBase"] === void 0 ? void 0 : str(e["scriptBase"], "$.execution.scriptBase");
  if (scriptBase !== void 0) {
    url(scriptBase, "$.execution.scriptBase");
    if (!scriptBase.endsWith("/"))
      fail("$.execution.scriptBase", "must end in /");
  }
  return {
    takeId,
    pageId,
    origin,
    ...rawPath === void 0 ? {} : { rawPath },
    ...scriptBase === void 0 ? {} : { scriptBase },
    ...e["trustedPlan"] === void 0 ? {} : { trustedPlan: planOf(e["trustedPlan"], length) },
    evidencePacket: packetOf(e["evidencePacket"])
  };
}
function identityOf(value) {
  const v = obj(
    value,
    "$.identity",
    ["kind", "label", "id"],
    ["kind", "label"]
  ), kind = v["kind"];
  if (kind !== "builtin" && kind !== "custom" && kind !== "compiled")
    fail("$.identity.kind", "unknown kind");
  return {
    kind,
    label: str(v["label"], "$.identity.label"),
    ...v["id"] === void 0 ? {} : { id: str(v["id"], "$.identity.id") }
  };
}
function descriptionsOf(value, length) {
  const seen = /* @__PURE__ */ new Set();
  return array(value, "$.descriptions").map((v) => {
    const d = obj(v, "description", ["index", "text"]), index = integer(d["index"], "description.index");
    if (index >= length || seen.has(index))
      fail("description.index", "duplicate/out of range");
    seen.add(index);
    return { index, text: str(d["text"], "description.text") };
  });
}
function pageIdOf(v) {
  if (typeof v !== "number" || !Number.isInteger(v) || v < 0)
    fail("$.execution.pageId", "must be numeric page ID");
  return v;
}
export {
  decoderOf,
  descriptionsOf,
  executionOf,
  identityOf,
  packetOf,
  planOf,
  requestOf,
  roleOf
};
