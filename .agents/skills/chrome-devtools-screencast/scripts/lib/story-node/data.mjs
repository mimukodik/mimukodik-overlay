// packages/story-node/src/data.ts
import { createHash } from "node:crypto";
var StoryError = class extends Error {
  path;
  receipt;
  constructor(p, why) {
    super(why);
    this.path = p;
  }
};
function fail(p, why) {
  throw new StoryError(p, why);
}
function message(error) {
  return error instanceof Error ? error.message : String(error);
}
var isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
var isData = (v) => {
  if (v === null || typeof v === "string" || typeof v === "boolean")
    return true;
  if (typeof v === "number") return Number.isFinite(v);
  if (Array.isArray(v)) return arrayItems(v, isData);
  if (!isObject(v)) return false;
  const prototype = Object.getPrototypeOf(v);
  return (prototype === Object.prototype || prototype === null) && arrayItems(Object.values(v), isData);
};
function decode(v, guard, p) {
  return guard(v) ? { ok: true, value: v } : { ok: false, error: new StoryError(p, "must be finite JSON data") };
}
function jsonValue(v, p = "$") {
  if (v === null || typeof v === "string" || typeof v === "boolean") return;
  if (typeof v === "number" && Number.isFinite(v)) return;
  if (Array.isArray(v)) {
    const length = v.length;
    for (let i = 0; i < length; i++)
      if (i in v) jsonValue(v[i], p + "[" + String(i) + "]");
    return;
  }
  if (isObject(v)) {
    const prototype = Object.getPrototypeOf(v);
    if (prototype === Object.prototype || prototype === null) {
      for (const [k, x] of Object.entries(v)) jsonValue(x, p + "." + k);
      return;
    }
  }
  fail(p, "must be finite JSON data");
}
function obj(v, p, allowed, required = allowed) {
  if (!isObject(v)) fail(p, "must be an object");
  for (const k of Object.keys(v))
    if (!allowed.includes(k)) fail(`${p}.${k}`, "unknown field");
  for (const k of required)
    if (!Object.hasOwn(v, k)) fail(`${p}.${k}`, "required field");
  return v;
}
function record(v, p) {
  if (!isObject(v)) fail(p, "must be an object");
  return v;
}
function str(v, p) {
  if (typeof v !== "string" || v.trim() === "")
    fail(p, "must be a nonempty string");
  return v;
}
function list(v, p) {
  if (!Array.isArray(v) || v.length === 0) fail(p, "must be a nonempty array");
  return v;
}
function array(v, p) {
  if (!Array.isArray(v)) fail(p, "must be array");
  return v;
}
function number(v, p) {
  if (typeof v !== "number" || !Number.isFinite(v))
    fail(p, "must be finite number");
  return v;
}
function integer(v, p) {
  const n = number(v, p);
  if (!Number.isInteger(n) || n < 0) fail(p, "must be an integer >=0");
  return n;
}
function canonical(v) {
  if (Array.isArray(v)) return v.map(canonical);
  return isObject(v) ? Object.fromEntries(
    Object.keys(v).toSorted((a, b) => a === b ? 0 : a < b ? -1 : 1).map((k) => [k, canonical(v[k])])
  ) : v;
}
function interpolate(v) {
  if (typeof v === "symbol")
    throw new TypeError("Cannot convert a Symbol value to a string");
  return String(v);
}
function encoded(v) {
  const s = JSON.stringify(canonical(v));
  if (typeof s !== "string") fail("$", "cannot encode undefined");
  return s;
}
function bytes(v) {
  return JSON.stringify(v, null, 2) + "\n";
}
function digest(x) {
  return createHash("sha256").update(x).digest("hex");
}
function same(a, b) {
  return encoded(a) === encoded(b);
}
function todo(v, p = "$", seen = /* @__PURE__ */ new Set()) {
  if (typeof v === "string" && v.includes("TODO"))
    fail(p, "replace TODO placeholder");
  if (v === null || typeof v !== "object") return;
  if (seen.has(v)) fail(p, "cyclic data is not JSON");
  seen.add(v);
  for (const [k, x] of Object.entries(v)) todo(x, `${p}.${k}`, seen);
  seen.delete(v);
}
function url(v, p) {
  const s = str(v, p);
  let u;
  try {
    u = new URL(s);
  } catch {
    fail(p, "must be an absolute URL");
  }
  if (!["http:", "https:"].includes(u.protocol))
    fail(p, "requires http(s) URL");
  return u;
}
function at(items, index, p = "index") {
  const v = items[index];
  if (v === void 0) fail(p, "out of range");
  return v;
}
function hasText(value) {
  return typeof value === "string" && value.length > 0;
}
function arrayItems(value, guard) {
  if (!Array.isArray(value)) return false;
  const length = value.length;
  for (let index = 0; index < length; index++)
    if (index in value && !guard(value[index])) return false;
  return true;
}
export {
  StoryError,
  array,
  arrayItems,
  at,
  bytes,
  canonical,
  decode,
  digest,
  encoded,
  fail,
  hasText,
  integer,
  interpolate,
  isData,
  isObject,
  jsonValue,
  list,
  message,
  number,
  obj,
  record,
  same,
  str,
  todo,
  url
};
