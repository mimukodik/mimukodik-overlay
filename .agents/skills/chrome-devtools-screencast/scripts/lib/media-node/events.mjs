// packages/media-node/src/events.ts
import { materialize, isMediaData } from "./json-input.mjs";
import { readFile } from "node:fs/promises";
import { isRecord } from "../contracts/core.mjs";
import { parseJson } from "../contracts/json.mjs";
import { isNumberToken } from "../contracts/numbers.mjs";
import { compare, numberToken } from "../contracts/rational.mjs";
import { UsageError, SyncMissing, message } from "./errors.mjs";
function finite(value) {
  if (!isNumberToken(value)) return null;
  const n = Number(value.value);
  return Number.isFinite(n) ? n : null;
}
function deltaSeconds(a, b) {
  return (a.kind === "integer" && b.kind === "integer" ? Number(a.value - b.value) : Number(a.value) - Number(b.value)) / 1e3;
}
function eventOrder(a, b) {
  if (a.t_ms.kind === "integer" && b.t_ms.kind === "integer")
    return a.t_ms.value < b.t_ms.value ? -1 : a.t_ms.value > b.t_ms.value ? 1 : 0;
  return compare(numberToken(a.t_ms), numberToken(b.t_ms));
}
function decodeGlyph(value, path, at) {
  if (value === void 0 || value === null) return null;
  if (!isRecord(value))
    throw new UsageError(
      `event ${String(at)} in ${path} has a glyph that is not an object`
    );
  const x = finite(value["x"]), y = finite(value["y"]), w = finite(value["w"]), h = finite(value["h"]), index = finite(value["index"]);
  if (x === null || y === null || w === null || h === null || index === null)
    throw new UsageError(
      `event ${String(at)} in ${path} has a glyph with a non-numeric field`
    );
  if (!Number.isInteger(index) || index < 0)
    throw new UsageError(
      `event ${String(at)} in ${path} has a glyph index that is not a whole count`
    );
  if (w <= 0 || h <= 0)
    throw new UsageError(
      `event ${String(at)} in ${path} has a glyph cell with no area`
    );
  return { x, y, w, h, index };
}
function decodeEventLog(input, path) {
  const value = materialize(input);
  if (!isRecord(value) || value["clock"] !== "epoch_ms" || !Array.isArray(value["events"]))
    throw new UsageError(
      `the event log is not {clock: 'epoch_ms', sync, events: [...]}: ${path}`
    );
  const events = [];
  for (const raw of value["events"]) {
    const candidate = raw;
    if (!isRecord(candidate) || !isNumberToken(candidate["t_ms"]) || finite(candidate["t_ms"]) === null)
      throw new UsageError(
        `event ${String(events.length)} in ${path} has no numeric t_ms`
      );
    const line = candidate["line"] ?? null;
    if (!isMediaData(line))
      throw new UsageError(
        `event ${String(events.length)} in ${path} has invalid line data`
      );
    events.push({
      t_ms: candidate["t_ms"],
      kind: typeof candidate["kind"] === "string" ? candidate["kind"] : null,
      line,
      x: finite(candidate["x"]),
      y: finite(candidate["y"]),
      vw: finite(candidate["vw"]),
      vh: finite(candidate["vh"]),
      video_t: finite(candidate["video_t"]),
      glyph: decodeGlyph(candidate["glyph"], path, events.length)
    });
  }
  const sync = value["sync"];
  if (!isRecord(sync) || !("t_ms" in sync))
    throw new SyncMissing(
      "the event log has no sync mark (run intro.js play() at the start of the recording)"
    );
  if (!isNumberToken(sync["t_ms"]) || finite(sync["t_ms"]) === null)
    throw new UsageError(`the sync mark in ${path} has no numeric t_ms`);
  return { clock: "epoch_ms", sync: { t_ms: sync["t_ms"] }, events };
}
async function loadEventLog(path) {
  try {
    const bytes = await readFile(path);
    let parsed = parseJson(
      new TextDecoder("utf-8", { fatal: true }).decode(bytes)
    );
    if (!parsed.ok) throw new UsageError(parsed.error.error);
    if (typeof parsed.value === "string") parsed = parseJson(parsed.value);
    if (!parsed.ok) throw new UsageError(parsed.error.error);
    return decodeEventLog(parsed.value, path);
  } catch (error) {
    if (error instanceof SyncMissing) throw error;
    throw new UsageError(
      `cannot read the event log ${path}: ${message(error)}`
    );
  }
}
export {
  decodeEventLog,
  deltaSeconds,
  eventOrder,
  finite,
  loadEventLog
};
