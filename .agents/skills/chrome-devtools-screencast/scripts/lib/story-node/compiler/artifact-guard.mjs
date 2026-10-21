// packages/story-node/src/compiler/artifact-guard.ts
import { isObject, arrayItems as items } from "../data.mjs";
var strings = (v, keys) => keys.every((k) => typeof v[k] === "string");
var optional = (v, key, guard) => v[key] === void 0 || guard(v[key]);
var numeric = (v) => typeof v === "number";
var step = isObject;
var effectCheck = (v) => isObject(v) && strings(v, ["selector", "text", "evidence"]);
var trusted = (v) => {
  if (!isObject(v) || typeof v["evidence"] !== "string" || !isObject(v["plan"]))
    return false;
  const p = v["plan"], end = p["end"];
  return items(
    p["actions"],
    (a) => isObject(a) && strings(a, ["tool", "expected"]) && isObject(a["args"])
  ) && isObject(end) && typeof end["function"] === "string" && typeof end["holdMs"] === "number";
};
var destination = (v) => {
  if (!isObject(v) || typeof v["actionIndex"] !== "number" || typeof v["compiledIndex"] !== "number" || ["effectIndex", "returnIndex", "remaining"].some(
    (k) => !optional(v, k, numeric)
  ))
    return false;
  const saved = v["saved"];
  return saved === void 0 || isObject(saved) && items(saved["steps"], step) && isObject(saved["opts"]) && typeof saved["opts"]["endWait"] === "number";
};
var keyboard = (v) => isObject(v) && typeof v["actionIndex"] === "number" && typeof v["compiledIndex"] === "number" && optional(v, "trusted", trusted) && optional(v, "effect", (x) => items(x, step)) && optional(v, "effectCheck", effectCheck);
var artifactGuard = (v) => {
  if (!isObject(v) || v["schema_version"] !== 1 || v["type"] !== "bug" && v["type"] !== "feature" || !strings(v, [
    "id",
    "preflightFunction",
    "outcomeFunction",
    "runFunction"
  ]) || !items(v["storyboard"], step) || !isObject(v["runOptions"]) || typeof v["runOptions"]["endWait"] !== "number")
    return false;
  const p = v["preparation"];
  if (!isObject(p) || !items(p["keyboard"], keyboard) || typeof p["requiresTrustedPacket"] !== "boolean")
    return false;
  const n = p["navigation"];
  return n === null || isObject(n) && typeof n["origin"] === "string" && items(n["destinations"], destination);
};
export {
  artifactGuard
};
