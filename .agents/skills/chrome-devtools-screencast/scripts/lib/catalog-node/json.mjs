// packages/catalog-node/src/json.ts
import { encodeUtf8, parseJson } from "../contracts/json.mjs";
import {
  isNumberToken,
  formatNumberToken
} from "../contracts/numbers.mjs";
import { isRecord } from "../contracts/core.mjs";
import { CatalogError } from "./errors.mjs";
import { orderedKeys as keys, rememberOrder } from "./json-order.mjs";
function jsonArray(value) {
  return Array.isArray(value);
}
function jsonMap(value) {
  return value instanceof Map;
}
function materialize(value) {
  if (jsonMap(value)) {
    const result = Object.fromEntries(
      Array.from(value, ([key, item]) => [key, materialize(item)])
    );
    rememberOrder(result, Array.from(value.keys()));
    return result;
  }
  return jsonArray(value) ? value.map((item) => materialize(item)) : value;
}
function clone(value) {
  const result = structuredClone(value);
  function retain(original, copied) {
    if (Array.isArray(original) && Array.isArray(copied)) {
      for (let index = 0; index < original.length; index++)
        retain(original[index], copied[index]);
    } else if (isRecord(original) && isRecord(copied)) {
      rememberOrder(copied, keys(original));
      for (const key of keys(original)) retain(original[key], copied[key]);
    }
  }
  retain(value, result);
  return result;
}
function readJsonText(input, duplicateKeys = "last-wins") {
  const parsed = parseJson(input, "$", { duplicateKeys });
  if (!parsed.ok)
    throw new CatalogError(`${parsed.error.error} at ${parsed.error.path}`);
  return materialize(parsed.value);
}
function integer(value) {
  if (isNumberToken(value))
    return value.kind === "integer" ? value.value : void 0;
  if (typeof value === "bigint") return value;
  return typeof value === "number" && Number.isSafeInteger(value) ? BigInt(value) : void 0;
}
function finiteNumber(value) {
  const candidate = isNumberToken(value) ? Number(value.value) : typeof value === "bigint" ? Number(value) : value;
  return typeof candidate === "number" && Number.isFinite(candidate) ? candidate : void 0;
}
function quote(value) {
  const encoded = encodeUtf8(value);
  if (!encoded.ok) throw new CatalogError(encoded.error);
  return JSON.stringify(value);
}
function jsonText(value, indent, ascii = false, compact = false) {
  const active = /* @__PURE__ */ new Set();
  function write(item, depth) {
    if (item === null) return "null";
    if (typeof item === "string") {
      const text = quote(item);
      return ascii ? text.replaceAll(
        /[\u007F-\uFFFF]/g,
        (ch) => String.raw`\u${(ch.codePointAt(0) ?? 0).toString(16).padStart(4, "0")}`
      ) : text;
    }
    if (typeof item === "boolean") return item ? "true" : "false";
    if (typeof item === "bigint") return item.toString();
    if (isNumberToken(item)) {
      const formatted = formatNumberToken(item);
      if (!formatted.ok) throw new CatalogError(formatted.error);
      return formatted.value;
    }
    if (typeof item === "number") {
      if (!Number.isFinite(item))
        throw new CatalogError("catalog must contain finite JSON values");
      if (Number.isInteger(item))
        return Object.is(item, -0) ? "-0.0" : String(item);
      const formatted = formatNumberToken({ kind: "float", value: item });
      if (!formatted.ok) throw new CatalogError(formatted.error);
      return formatted.value;
    }
    if (!isRecord(item) && !Array.isArray(item))
      throw new CatalogError("catalog must contain finite JSON values");
    if (!Array.isArray(item) && Object.getPrototypeOf(item) !== Object.prototype && Object.getPrototypeOf(item) !== null)
      throw new CatalogError("catalog must contain finite JSON values");
    if (active.has(item))
      throw new CatalogError("catalog must contain finite JSON values");
    active.add(item);
    try {
      const array = Array.isArray(item);
      const entries = array ? Array.from(item, (child) => write(child, depth + 1)) : keys(item).map(
        (key) => `${write(key, depth + 1)}:${compact ? "" : " "}${write(item[key], depth + 1)}`
      );
      const open = array ? "[" : "{";
      const close = array ? "]" : "}";
      if (entries.length === 0) return open + close;
      if (indent === void 0)
        return open + entries.join(compact ? "," : ", ") + close;
      return `${open}
${" ".repeat((depth + 1) * indent)}${entries.join(`,
${" ".repeat((depth + 1) * indent)}`)}
${" ".repeat(depth * indent)}${close}`;
    } finally {
      active.delete(item);
    }
  }
  return write(value, 0);
}
function compareText(left, right) {
  const a = Array.from(left, (ch) => ch.codePointAt(0) ?? 0);
  const b = Array.from(right, (ch) => ch.codePointAt(0) ?? 0);
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const d = (a[i] ?? 0) - (b[i] ?? 0);
    if (d !== 0) return d;
  }
  return a.length - b.length;
}
function jsonIdentity(value) {
  if (value === null) return "null";
  if (typeof value === "boolean") return `boolean:${String(value)}`;
  if (typeof value === "string") return `string:${JSON.stringify(value)}`;
  if (typeof value === "number" || typeof value === "bigint" || isNumberToken(value)) {
    const n = isNumberToken(value) ? value.value : value;
    if (typeof n === "number" && !Number.isFinite(n))
      throw new CatalogError("metadata must contain finite JSON values");
    return `number:${typeof n === "bigint" ? n.toString() : Number.isInteger(n) ? BigInt(n).toString() : jsonText(n)}`;
  }
  if (Array.isArray(value))
    return `array:${JSON.stringify(Array.from(value, (item) => jsonIdentity(item)))}`;
  if (isRecord(value) && Object.getPrototypeOf(value) === Object.prototype)
    return `object:${JSON.stringify(
      Object.keys(value).toSorted(compareText).map((key) => [key, jsonIdentity(value[key])])
    )}`;
  throw new CatalogError("metadata must contain finite JSON values");
}
export {
  clone,
  compareText,
  finiteNumber,
  integer,
  jsonIdentity,
  jsonText,
  readJsonText
};
