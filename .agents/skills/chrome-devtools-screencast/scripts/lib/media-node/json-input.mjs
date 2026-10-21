// packages/media-node/src/json-input.ts
import { isRecord } from "../contracts/core.mjs";
import { isNumberToken } from "../contracts/numbers.mjs";
function materialize(value) {
  if (value instanceof Map) {
    const output = {};
    for (const [key, item] of value) {
      if (typeof key !== "string")
        throw new TypeError("invalid JSON object key");
      Object.defineProperty(output, key, {
        value: materialize(item),
        enumerable: true,
        writable: false,
        configurable: false
      });
    }
    return output;
  }
  if (Array.isArray(value)) {
    const items = value;
    return items.map(materialize);
  }
  return value;
}
function isMediaData(value) {
  if (value === null || typeof value === "boolean" || typeof value === "string" || isNumberToken(value))
    return true;
  if (Array.isArray(value)) {
    for (const item of value) if (!isMediaData(item)) return false;
    return true;
  }
  if (isRecord(value)) {
    for (const item of Object.values(value))
      if (!isMediaData(item)) return false;
    return true;
  }
  return false;
}
function pythonTruthy(value) {
  if (value === null) return false;
  if (typeof value === "boolean") return value;
  if (typeof value === "string") return value.length !== 0;
  if (isNumberToken(value)) return value.value !== 0n && value.value !== 0;
  return (Array.isArray(value) ? value.length : Object.keys(value).length) !== 0;
}
export {
  isMediaData,
  materialize,
  pythonTruthy
};
