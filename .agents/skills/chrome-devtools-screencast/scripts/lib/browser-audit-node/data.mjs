// packages/browser-audit-node/src/data.ts
import { isRecord } from "../contracts/core.mjs";
function object(value) {
  if (!isRecord(value)) throw new TypeError("Expected object");
  return value;
}
function text(value) {
  if (typeof value !== "string") throw new TypeError("Expected string");
  return value;
}
function list(value) {
  if (!Array.isArray(value)) throw new TypeError("Expected array");
  return value;
}
function finite(value) {
  return typeof value === "number" && Number.isFinite(value);
}
var fallback = (value, otherwise) => truthy(value) ? value : otherwise;
var message = (error) => error instanceof Error ? error.message : String(error);
var wait = async (ms) => new Promise((resolve) => {
  setTimeout(resolve, ms);
});
function truthy(value) {
  const result = Boolean(value);
  return result;
}
export {
  fallback,
  finite,
  list,
  message,
  object,
  text,
  truthy,
  wait
};
