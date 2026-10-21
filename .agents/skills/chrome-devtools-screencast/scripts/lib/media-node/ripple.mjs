// packages/media-node/src/ripple.ts
import { round } from "../contracts/rational.mjs";
import {
  SNAP_BOX,
  SNAP_MIN_YDIF,
  SNAP_RESUME_S,
  SNAP_STILL_FRAMES,
  SNAP_LEAD,
  SNAP_CONTEXT,
  SNAP_TAIL,
  FFMPEG_TIMEOUT
} from "./constants.mjs";
import { num } from "./ranges.mjs";
import { run } from "./run.mjs";
import { parseYdif } from "./sync.mjs";
import { probe } from "./probe.mjs";
import { deltaSeconds } from "./events.mjs";
function snapBox(x, y, vw, vh, width, height) {
  const sx = width / vw, sy = height / vh;
  const w = Math.min(width, round(SNAP_BOX * sx)), h = Math.min(height, round(SNAP_BOX * sy));
  return [
    w,
    h,
    Math.max(0, Math.min(width - w, round(x * sx - w / 2))),
    Math.max(0, Math.min(height - h, round(y * sy - h / 2)))
  ];
}
function motionResumes(series, index) {
  const onset = series[index];
  if (onset === void 0) return true;
  const deadline = onset[0] + SNAP_RESUME_S;
  for (let j = index + 1; j < series.length; j += 1) {
    const frame = series[j];
    if (frame === void 0) return true;
    if (frame[0] > deadline) break;
    if (frame[1] >= SNAP_MIN_YDIF) return true;
  }
  const last = series.at(-1);
  return last !== void 0 && last[0] < deadline;
}
function pickOnset(series, start) {
  let still = 0, first = null;
  let i = 0;
  for (const [t, diff] of series) {
    const moving = diff >= SNAP_MIN_YDIF;
    if (moving && t >= start - 5e-4) {
      if (still >= SNAP_STILL_FRAMES && motionResumes(series, i)) return t;
      first ??= t;
    }
    still = moving || i === 0 ? 0 : still + 1;
    i++;
  }
  return first;
}
async function rippleOnset(src, pred, box, options = {}) {
  const origin = options.videoOriginS ?? 0;
  if (!Number.isFinite(origin) || !Number.isFinite(pred))
    throw new RangeError("expected finite nonboolean origin and prediction");
  const start = Math.max(origin, pred - SNAP_LEAD), ctx = Math.max(origin, start - SNAP_CONTEXT);
  const seek = Math.max(0, ctx - origin);
  const duration = pred + SNAP_TAIL - ctx;
  if (!Number.isFinite(seek) || !Number.isFinite(duration) || duration <= 0)
    throw new RangeError("invalid media-relative snap window");
  const [w, h, x, y] = box;
  const [stdout] = await (options.runner ?? run)(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-v",
      "error",
      "-ss",
      num(seek),
      "-t",
      num(duration),
      "-copyts",
      "-i",
      src,
      "-vf",
      `crop=${String(w)}:${String(h)}:${String(x)}:${String(y)},signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-`,
      "-f",
      "null",
      "-"
    ],
    FFMPEG_TIMEOUT
  );
  return pickOnset(parseYdif(stdout), start);
}
async function snapClicks(src, log, step, options = {}) {
  const origin = options.videoOriginS ?? 0;
  if (!Number.isFinite(origin) || !Number.isFinite(step))
    throw new RangeError("expected finite nonboolean origin and sync");
  const events = [], snaps = [];
  let info;
  for (const ev of log.events) {
    let event = ev;
    if (ev.kind === "click" && ev.x !== null && ev.y !== null && ev.vw !== null && ev.vh !== null && Number.isFinite(ev.x) && Number.isFinite(ev.y) && Number.isFinite(ev.vw) && Number.isFinite(ev.vh) && ev.vw > 0 && ev.vh > 0) {
      info ??= await probe(src, options);
      if (info.width === null || info.height === null)
        throw new Error("missing video dimensions");
      const pred = step + deltaSeconds(ev.t_ms, log.sync.t_ms);
      const onset = pred + SNAP_TAIL > origin ? await rippleOnset(
        src,
        pred,
        snapBox(ev.x, ev.y, ev.vw, ev.vh, info.width, info.height),
        options
      ) : null;
      snaps.push({
        pred: round(pred, 3),
        onset: onset === null ? null : round(onset, 3),
        snap_ms: onset === null ? null : round((onset - pred) * 1e3)
      });
      if (onset !== null) event = { ...ev, video_t: onset };
    }
    events.push(event);
  }
  return [{ ...log, events }, snaps];
}
export {
  pickOnset,
  rippleOnset,
  snapBox,
  snapClicks
};
