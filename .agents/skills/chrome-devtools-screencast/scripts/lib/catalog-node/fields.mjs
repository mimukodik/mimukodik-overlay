// packages/catalog-node/src/fields.ts
import { isRecord } from "../contracts/core.mjs";
import { isNumberToken } from "../contracts/numbers.mjs";
import { CatalogError } from "./errors.mjs";
var NAME = /^[A-Za-z0-9][A-Za-z0-9-]*$/;
var SHA = /^[0-9a-f]{40}$/;
var HASH = /^[0-9a-f]{64}$/;
var KINDS = /* @__PURE__ */ new Set(["block", "component", "example", "css", "react"]);
var COMPATIBILITY = /* @__PURE__ */ new Set(["adapt-live", "css-live", "port-react"]);
var VIDEO_ROLES = /* @__PURE__ */ new Set([
  "caption",
  "title",
  "opening",
  "background",
  "transition",
  "highlight",
  "callout",
  "data",
  "overlay",
  "cursor",
  "scene"
]);
function strip(value) {
  return value.replaceAll(
    /^[\u{9}-\u{D}\u{1C}-\u{20}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\u{9}-\u{D}\u{1C}-\u{20}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu,
    ""
  );
}
function text(value, label) {
  if (typeof value !== "string" || strip(value) === "")
    throw new CatalogError(`${label} must be a nonempty string`);
  return value;
}
function objectValue(value, label) {
  if (!isRecord(value) || isNumberToken(value))
    throw new CatalogError(`${label} must be an object`);
  return value;
}
function choice(value, allowed, label) {
  if (typeof value !== "string" || !allowed.has(value))
    throw new CatalogError(`invalid ${label}`);
  return value;
}
function isStrings(value) {
  return Array.isArray(value) && value.every((item) => typeof item === "string" && strip(item) !== "");
}
function strings(value, label) {
  if (!isStrings(value))
    throw new CatalogError(`${label} must be an array of nonempty strings`);
  return value;
}
function url(value) {
  const link = text(value, "URL");
  let parsed;
  try {
    parsed = new URL(link);
  } catch {
    throw new CatalogError(`invalid URL: ${link}`);
  }
  const structural = link.replace(/^[\u{0}-\u{20}]+/u, "").replaceAll(/[\t\n\r]/g, "");
  if (!/^https:\/\//i.test(structural) || parsed.protocol !== "https:" || parsed.hostname === "" || parsed.username !== "" || parsed.password !== "")
    throw new CatalogError(`expected an HTTPS URL: ${link}`);
  return link;
}
function relativeFile(value) {
  const path = text(value, "file path");
  const parts = path.split("/");
  if (path.startsWith("/") || path.includes("\\") || parts.some((part) => ["", ".", ".."].includes(part)))
    throw new CatalogError(`unsafe file path: ${path}`);
  return path;
}
function hasPattern(value, pattern, error) {
  if (typeof value !== "string" || !pattern.test(value))
    throw new CatalogError(error);
  return value;
}
export {
  COMPATIBILITY,
  HASH,
  KINDS,
  NAME,
  SHA,
  VIDEO_ROLES,
  choice,
  hasPattern,
  isStrings,
  objectValue,
  relativeFile,
  strings,
  strip,
  text,
  url
};
