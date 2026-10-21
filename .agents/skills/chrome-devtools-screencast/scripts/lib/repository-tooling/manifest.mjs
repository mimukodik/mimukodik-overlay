// packages/repository-tooling/src/build/manifest.ts
import {
  decode,
  decodeArray,
  isRecord
} from "../contracts/core.mjs";
import { sha256 } from "./digest.mjs";
var pin = (value) => isRecord(value) && typeof value["path"] === "string" && value["path"].length > 0 && !value["path"].split("/").includes("..") && !value["path"].startsWith("/") && typeof value["sha256"] === "string" && /^[a-f\d]{64}$/u.test(value["sha256"]) && typeof value["lines"] === "number" && Number.isSafeInteger(value["lines"]) && value["lines"] >= 0;
var isManifest = (value) => isRecord(value) && value["schema"] === 1 && value["generator"] === "typed-esbuild" && decodeArray(value["inputs"], pin).ok && decodeArray(value["outputs"], pin).ok;
function parseManifest(text) {
  try {
    const value = JSON.parse(text);
    return decode(value, isManifest);
  } catch {
    return { ok: false, error: "Malformed JSON manifest" };
  }
}
function validatePinnedBytes(manifest, bytes) {
  const verified = [];
  for (const entry of [...manifest.inputs, ...manifest.outputs]) {
    if (verified.includes(entry.path))
      return { ok: false, error: `Duplicate path: ${entry.path}` };
    const data = bytes.get(entry.path);
    if (data === void 0 || sha256(data) !== entry.sha256)
      return { ok: false, error: `Changed or missing: ${entry.path}` };
    verified.push(entry.path);
  }
  return { ok: true, value: verified };
}
export {
  isManifest,
  parseManifest,
  validatePinnedBytes
};
