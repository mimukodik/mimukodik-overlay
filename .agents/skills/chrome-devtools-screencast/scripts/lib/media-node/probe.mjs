// packages/media-node/src/probe.ts
import { materialize } from "./json-input.mjs";
import { stat } from "node:fs/promises";
import { isRecord } from "../contracts/core.mjs";
import { parseJson } from "../contracts/json.mjs";
import { isNumberToken } from "../contracts/numbers.mjs";
import { round } from "../contracts/rational.mjs";
import { fractionRate, finiteFloat } from "./numeric-input.mjs";
import { PROBE_TIMEOUT, MAX_FPS, DEFAULT_FPS } from "./constants.mjs";
import { FfmpegError } from "./errors.mjs";
import { isFaststart, faststartFromAtoms, readTopLevelAtoms } from "./atoms.mjs";
import { run } from "./run.mjs";
function rateToNumber(rate) {
  try {
    if (typeof rate === "string") return round(fractionRate(rate), 3);
    const value = isNumberToken(rate) ? Number(rate.value) : typeof rate === "boolean" ? Number(rate) : rate;
    return typeof value === "number" && Number.isFinite(value) ? round(value, 3) : null;
  } catch {
    return null;
  }
}
function text(value) {
  return typeof value === "string" ? value : null;
}
function numeric(value) {
  if (isRecord(value) && value["kind"] === "integer" && typeof value["value"] === "bigint")
    return Number(value["value"]);
  return isRecord(value) && value["kind"] === "float" && typeof value["value"] === "number" ? value["value"] : null;
}
function durationNumber(value) {
  if (typeof value !== "string" && typeof value !== "number") return null;
  try {
    return typeof value === "number" ? Number.isFinite(value) ? value : null : finiteFloat(value);
  } catch {
    return null;
  }
}
async function probe(path, options = {}) {
  const [stdout] = await (options.runner ?? run)(
    [
      "ffprobe",
      "-v",
      "error",
      "-select_streams",
      "v:0",
      "-show_entries",
      "stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,duration:format=duration",
      "-of",
      "json",
      path
    ],
    PROBE_TIMEOUT
  );
  const parsed = parseJson(stdout);
  if (!parsed.ok) throw new FfmpegError(`ffprobe printed no JSON for ${path}`);
  const data = materialize(parsed.value);
  if (!isRecord(data))
    throw new FfmpegError(`ffprobe printed no JSON for ${path}`);
  const streams = data["streams"];
  if (!Array.isArray(streams) || streams.length === 0)
    throw new FfmpegError(`no video stream in ${path}`);
  const stream = streams[0];
  if (!isRecord(stream))
    throw new FfmpegError(`invalid video stream in ${path}`);
  const format = data["format"];
  const duration = durationNumber(isRecord(format) ? format["duration"] : void 0) ?? durationNumber(stream["duration"]);
  if (duration === null)
    throw new FfmpegError(`cannot determine the duration of ${path}`);
  let faststart;
  if (options.reader === void 0) faststart = await isFaststart(path);
  else {
    const atoms = await readTopLevelAtoms(options.reader);
    options.observeAtoms?.(atoms);
    faststart = faststartFromAtoms(atoms);
  }
  return {
    codec: text(stream["codec_name"]),
    profile: text(stream["profile"]),
    pix_fmt: text(stream["pix_fmt"]),
    width: numeric(stream["width"]),
    height: numeric(stream["height"]),
    fps: rateToNumber(stream["r_frame_rate"]),
    duration: round(duration, 3),
    size: options.reader?.size ?? (await stat(path, { bigint: true })).size,
    faststart
  };
}
async function outputFps(path) {
  const fps = (await probe(path)).fps;
  return fps === null || fps === 0 || Number.isNaN(fps) ? DEFAULT_FPS : Math.min(fps, MAX_FPS);
}
export {
  outputFps,
  probe,
  rateToNumber
};
