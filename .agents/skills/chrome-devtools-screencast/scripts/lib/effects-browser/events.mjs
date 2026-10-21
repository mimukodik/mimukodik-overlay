// packages/effects-browser/src/events.ts
import { isRecord } from "../contracts/core.mjs";
var epochMs = (ts) => Math.round((performance.timeOrigin + ts) * 10) / 10;
var isPlainNumber = (value) => typeof value === "number" && Number.isFinite(value);
var GLYPH_FIELDS = ["x", "y", "w", "h", "index"];
var allPlain = (value, fields) => fields.every((k) => isPlainNumber(value[k]));
function glyphCell(value) {
  if (value === void 0 || value === null) return null;
  if (!isRecord(value) || !allPlain(value, GLYPH_FIELDS) || !Number.isInteger(value["index"]) || Number(value["index"]) < 0 || Number(value["w"]) <= 0 || Number(value["h"]) <= 0)
    throw new TypeError(
      "logEvent: glyph must be {x, y, w > 0, h > 0, index >= 0} of finite numbers"
    );
  return {
    x: Number(value["x"]),
    y: Number(value["y"]),
    w: Number(value["w"]),
    h: Number(value["h"]),
    index: Number(value["index"])
  };
}
function event(value) {
  if (!isRecord(value) || !isPlainNumber(value["t_ms"]) || typeof value["kind"] !== "string" || !(value["line"] === void 0 || value["line"] === "problem" || value["line"] === "solution") || ["x", "y", "vw", "vh"].some(
    (k) => value[k] !== void 0 && typeof value[k] !== "number"
  ))
    return false;
  const glyph = value["glyph"];
  return glyph === void 0 || isRecord(glyph) && allPlain(glyph, GLYPH_FIELDS) && Number.isInteger(glyph["index"]) && Number(glyph["index"]) >= 0 && Number(glyph["w"]) > 0 && Number(glyph["h"]) > 0;
}
function isEventLog(value) {
  if (!isRecord(value) || typeof value["clock"] !== "string" || !Array.isArray(value["events"]) || !value["events"].every(event))
    return false;
  const sync = value["sync"];
  return sync === null || isRecord(sync) && typeof sync["kind"] === "string" && typeof sync["t_ms"] === "number" && Number.isFinite(sync["t_ms"]);
}
function eventLog() {
  const current = window.__demoEvents;
  if (isEventLog(current)) return current;
  let saved = null;
  try {
    const raw = sessionStorage.getItem("__demoEvents");
    saved = JSON.parse(raw === null || raw === "" ? "null" : raw);
  } catch {
  }
  const log = isEventLog(saved) ? saved : { clock: "epoch_ms", sync: null, events: [] };
  window.__demoEvents = log;
  return log;
}
function saveLog(log) {
  try {
    sessionStorage.setItem("__demoEvents", JSON.stringify(log));
  } catch {
  }
}
function logEvent(kind, ts, extra = {}) {
  const glyph = glyphCell(extra.glyph);
  const log = eventLog();
  log.events.push({
    t_ms: epochMs(ts),
    kind,
    ...extra.line === void 0 ? {} : { line: extra.line },
    ...extra.x === void 0 ? {} : { x: extra.x },
    ...extra.y === void 0 ? {} : { y: extra.y },
    ...extra.vw === void 0 ? {} : { vw: extra.vw },
    ...extra.vh === void 0 ? {} : { vh: extra.vh },
    ...glyph === null ? {} : { glyph }
  });
  saveLog(log);
}
export {
  epochMs,
  eventLog,
  glyphCell,
  isEventLog,
  logEvent,
  saveLog
};
