// packages/media-node/src/sync.ts
import { FFMPEG_TIMEOUT, STEP_MIN_DROP, STEP_MAX_RATIO } from "./constants.mjs";
import { run } from "./run.mjs";
function parseMetadata(text, field) {
  const series = [];
  let time;
  const expression = new RegExp(
    String.raw`lavfi\.signalstats\.${field}=([0-9.eE+-]+)`
  );
  for (const line of text.split(/\r?\n/)) {
    const pts = /pts_time:(-?[0-9.]+)/.exec(line);
    if (pts !== null) {
      time = Number(pts[1]);
      continue;
    }
    const value = expression.exec(line);
    if (value !== null && time !== void 0) {
      series.push([time, Number(value[1])]);
      time = void 0;
    }
  }
  return series;
}
function parseLuma(text) {
  return parseMetadata(text, "YAVG");
}
function parseYdif(text) {
  return parseMetadata(text, "YDIF");
}
function findStep(series) {
  let previous;
  for (const [time, value] of series) {
    if (previous !== void 0 && previous - value >= STEP_MIN_DROP && value <= previous * STEP_MAX_RATIO)
      return time;
    previous = value;
  }
  return null;
}
async function lumaSeries(path, options = {}) {
  const [stdout] = await (options.runner ?? run)(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-v",
      "error",
      "-i",
      path,
      "-vf",
      "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
      "-f",
      "null",
      "-"
    ],
    FFMPEG_TIMEOUT
  );
  return parseLuma(stdout);
}
export {
  findStep,
  lumaSeries,
  parseLuma,
  parseMetadata,
  parseYdif
};
