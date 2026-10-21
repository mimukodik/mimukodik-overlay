// packages/story-node/src/used/snapshot.ts
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { decodeSteps } from "../../story-browser/validation.mjs";
import {
  bounded,
  USED_LIMIT,
  absolute,
  protectDirectory,
  publishDirectory,
  readJSON
} from "./publication.mjs";
import {
  descriptionsOf,
  executionOf,
  identityOf,
  requestOf
} from "./packet.mjs";
import { callsFrom } from "./admission.mjs";
import { callsOf, fileChecksAvailable } from "./calls.mjs";
import {
  hasText,
  digest,
  encoded,
  fail,
  isObject,
  jsonValue,
  message,
  number,
  obj,
  record,
  same,
  str,
  bytes
} from "../data.mjs";
import { inside, resolved, HERE } from "../paths.mjs";
import { transferFunction } from "./transfer.mjs";
function prepareUsedStory(input, {
  out,
  keepProject = false
} = {}) {
  jsonValue(input);
  bounded(input, "$");
  const c = obj(
    input,
    "$",
    [
      "schema_version",
      "story",
      "runOptions",
      "identity",
      "execution",
      "request",
      "descriptions"
    ],
    ["schema_version", "story", "execution"]
  );
  if (c["schema_version"] !== 1) fail("$.schema_version", "must be 1");
  const source = obj(c["story"], "$.story", ["steps", "file", "artifact"], []), keys = Object.keys(source), sourceKey = keys[0];
  if (keys.length !== 1 || !hasText(sourceKey))
    fail("$.story", "requires exactly one source");
  const inputs = [];
  let stepInput, original, artifact, artifactBytes;
  if (sourceKey === "steps") {
    stepInput = structuredClone(source["steps"]);
    original = Buffer.from(bytes(stepInput));
  } else {
    const src = absolute(source[sourceKey], `$.story.${sourceKey}`);
    inputs.push(src);
    if (fs.statSync(src).size > USED_LIMIT) fail(src, "exceeds 64 KiB limit");
    original = fs.readFileSync(src);
    const data = readJSON(src);
    if (sourceKey === "file") stepInput = data;
    else {
      artifact = obj(data, "artifact", [
        "schema_version",
        "type",
        "id",
        "storyboard",
        "preparation",
        "runOptions",
        "preflightFunction",
        "outcomeFunction",
        "runFunction"
      ]);
      artifactBytes = original;
      if (artifact["schema_version"] !== 1 || !["bug", "feature"].includes(String(artifact["type"])) || typeof artifact["id"] !== "string" || !isObject(artifact["preparation"]))
        fail("artifact", "invalid current artifact");
      stepInput = structuredClone(artifact["storyboard"]);
      original = Buffer.from(bytes(stepInput));
    }
  }
  let steps;
  try {
    steps = decodeSteps(stepInput);
  } catch (error) {
    fail("$.story", message(error));
  }
  const originalOptions = structuredClone(
    c["runOptions"] === void 0 ? artifact?.["runOptions"] ?? {} : c["runOptions"]
  );
  jsonValue(originalOptions);
  const options = record(originalOptions, "$.runOptions");
  if (artifact !== void 0 && !same(options, artifact["runOptions"]))
    fail("$.runOptions", "conflicts with artifact");
  const endWait = options["endWait"] === void 0 ? 3700 : options["endWait"];
  if (typeof endWait !== "number" || !Number.isFinite(endWait) || endWait < 0)
    fail("$.runOptions.endWait", "must be finite >=0");
  const execution = executionOf(structuredClone(c["execution"]), steps.length), identity = identityOf(
    c["identity"] === void 0 ? artifact === void 0 ? { kind: "custom", label: "Anonymous custom story" } : { kind: "compiled", label: artifact["type"], id: artifact["id"] } : c["identity"]
  );
  const descriptions = descriptionsOf(
    c["descriptions"] === void 0 ? [] : c["descriptions"],
    steps.length
  );
  if (!hasText(out)) {
    const parent = fs.realpathSync(os.tmpdir());
    out = path.join(
      parent,
      `used-story-${digest(String(process.pid) + String(process.hrtime.bigint())).slice(0, 16)}`
    );
  }
  protectDirectory(out, inputs, keepProject);
  const preparation = artifact === void 0 ? null : record(artifact["preparation"], "artifact.preparation");
  const snapshot = path.join(out, "used.json"), storyPath = path.join(out, "used-story.json");
  const s = {
    schema_version: 1,
    snapshot,
    storyPath,
    takeId: execution.takeId,
    contentId: digest(encoded({ steps, options })),
    sourceHash: digest(original),
    sourceKind: sourceKey,
    identity: structuredClone(identity),
    originalOptions: options,
    effectiveOptions: { endWait },
    execution,
    request: requestOf(c["request"]),
    descriptions: structuredClone(descriptions),
    steps,
    route: execution.trustedPlan !== void 0 || Boolean(preparation?.["requiresTrustedPacket"]) ? "trusted" : "storyboard",
    preparation,
    executionAvailable: false,
    calls: {},
    transferFunction: null,
    snapshotHash: ""
  };
  const packet = execution.evidencePacket;
  if (packet?.save.mode === "filePath" && packet.save.mcpRoots !== null && packet.save.mcpRoots.every((r) => !inside(out, resolved(r))))
    fail(
      "save.mode",
      "filePath workdir is outside actual MCP roots; prepare inline before invoking"
    );
  const roles = ["page", "start", "stop", "capture"];
  const available = packet !== null && packet.save.localWritable && (s.route !== "trusted" || execution.trustedPlan !== void 0) && roles.every(
    (role) => packet.receipts.some(
      (c2) => c2.role === role && c2.tool === (role === "start" ? packet.startTool : role === "stop" ? packet.stopTool : packet.evaluateTool)
    )
  ) && fileChecksAvailable(s) && (s.route !== "trusted" || execution.trustedPlan !== void 0 && execution.trustedPlan.actions.every(
    (a) => packet.receipts.some(
      (c2) => c2.role === "trusted" && c2.tool === a.tool
    )
  ) && packet.receipts.some(
    (c2) => c2.role === "end" && c2.tool === packet.evaluateTool
  ));
  s.executionAvailable = available;
  s.calls = available ? callsOf(s, null) : {};
  s.transferFunction = available ? transferFunction(path.join(HERE, "story-build.mjs")) : null;
  const core = Object.fromEntries(
    Object.entries(s).filter(([k]) => k !== "snapshotHash")
  );
  s.snapshotHash = digest(encoded(core));
  publishDirectory(out, {
    "used-story.json": original,
    "used.json": s,
    ...artifact === void 0 ? {} : { "compiled.json": artifactBytes }
  });
  return {
    ok: true,
    status: "prepared",
    snapshot,
    storyPath,
    takeId: s.takeId,
    contentId: s.contentId,
    steps: steps.length,
    route: s.route,
    execution: { available }
  };
}
var snapshotGuard = (value) => {
  if (!isObject(value)) return false;
  try {
    for (const k of [
      "snapshot",
      "storyPath",
      "takeId",
      "contentId",
      "sourceHash",
      "sourceKind",
      "snapshotHash"
    ])
      str(value[k], k);
    if (value["schema_version"] !== 1 || typeof value["executionAvailable"] !== "boolean" || value["route"] !== "storyboard" && value["route"] !== "trusted" || value["transferFunction"] !== null && typeof value["transferFunction"] !== "string")
      return false;
    const steps = decodeSteps(value["steps"]);
    identityOf(value["identity"]);
    requestOf(value["request"]);
    descriptionsOf(value["descriptions"], steps.length);
    record(value["originalOptions"], "originalOptions");
    const e = record(value["execution"], "execution");
    executionOf(
      {
        ...e,
        evidencePacket: e["evidencePacket"] === null ? void 0 : e["evidencePacket"]
      },
      steps.length
    );
    const options = record(value["effectiveOptions"], "effectiveOptions");
    if (number(options["endWait"], "endWait") < 0) return false;
    callsFrom(value["calls"]);
    if (value["preparation"] !== null)
      record(value["preparation"], "preparation");
    jsonValue(value);
    return true;
  } catch {
    return false;
  }
};
function readUsedStory(snapshotPath) {
  const value = readJSON(snapshotPath);
  if (!snapshotGuard(value)) fail(snapshotPath, "corrupt snapshot");
  const s = value, { snapshotHash, ...core } = s;
  if (snapshotHash !== digest(encoded(core)) || s.snapshot !== snapshotPath)
    fail(snapshotPath, "corrupt snapshot");
  let storyError, storyBytes, steps;
  try {
    if (fs.statSync(s.storyPath).size > USED_LIMIT)
      fail(s.storyPath, "exceeds 64 KiB limit");
    storyBytes = fs.readFileSync(s.storyPath);
    if (digest(storyBytes) !== s.sourceHash)
      fail(s.storyPath, "source bytes changed");
    const parsed = JSON.parse(storyBytes.toString("utf8"));
    steps = decodeSteps(parsed);
    if (!same(steps, s.steps) || digest(encoded({ steps, options: s.originalOptions })) !== s.contentId)
      fail(s.storyPath, "source/options binding changed");
  } catch (error) {
    storyError = { path: s.storyPath, error: message(error).slice(0, 1e3) };
  }
  return {
    ...s,
    steps: storyError === void 0 ? steps ?? null : null,
    storyBytes: storyError === void 0 ? storyBytes ?? null : null,
    storyError
  };
}
function snapshotCore(snapshotPath) {
  const s = readUsedStory(snapshotPath);
  if (s.storyError !== void 0) fail(s.storyError.path, s.storyError.error);
  if (s.steps === null) fail(snapshotPath, "source unavailable");
  const core = Object.fromEntries(
    Object.entries(s).filter(([k]) => k !== "storyBytes" && k !== "storyError")
  );
  if (!snapshotGuard(core)) fail(snapshotPath, "corrupt snapshot");
  return core;
}
export {
  prepareUsedStory,
  readUsedStory,
  snapshotCore
};
