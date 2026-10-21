// packages/media-node/src/sound.ts
import { pythonTruthy } from "./json-input.mjs";
import { materialize } from "./json-input.mjs";
import { readFile, writeFile, mkdir, mkdtemp, rm } from "node:fs/promises";
import path from "node:path";
import { isRecord } from "../contracts/core.mjs";
import { parseJson } from "../contracts/json.mjs";
import { round as round2 } from "../contracts/rational.mjs";
import { KEY_VOICES, FFMPEG_TIMEOUT as FFMPEG_TIMEOUT2, DEFAULT_FPS } from "./constants.mjs";
import { finite, loadEventLog } from "./events.mjs";
import { findStep, lumaSeries } from "./sync.mjs";
import { snapClicks } from "./ripple.mjs";

// packages/media-node/src/key-glyph.ts
import { round } from "../contracts/rational.mjs";
import {
  FFMPEG_TIMEOUT,
  KEY_LUMA_STABLE,
  KEY_SETTLE_S,
  KEY_SNAP_CONTEXT,
  KEY_SNAP_LEAD,
  KEY_SNAP_TAIL
} from "./constants.mjs";
import { deltaSeconds } from "./events.mjs";
import { probe } from "./probe.mjs";
import { num } from "./ranges.mjs";
import { run } from "./run.mjs";
import { parseLuma } from "./sync.mjs";
function glyphBox(cell, vw, vh, width, height) {
  const sx = width / vw, sy = height / vh;
  const x0 = round(cell.x * sx), x1 = round((cell.x + cell.w) * sx), y0 = round(cell.y * sy), y1 = round((cell.y + cell.h) * sy);
  const w = Math.max(1, Math.min(width, x1 - x0)), h = Math.max(1, Math.min(height, y1 - y0));
  return [
    w,
    h,
    Math.max(0, Math.min(width - w, x0)),
    Math.max(0, Math.min(height - h, y0))
  ];
}
function pickGlyphOnset(series, start) {
  const reach = KEY_SETTLE_S - 5e-4;
  const first = start - 5e-4;
  for (let index = 0; index < series.length; index += 1) {
    const at = series[index]?.[0];
    const level = series[index]?.[1];
    if (at === void 0 || level === void 0 || at < first) continue;
    const was = series[index - 1]?.[1];
    if (was === void 0 || Math.abs(level - was) < KEY_LUMA_STABLE) continue;
    let before = -1, after = -1;
    for (let i = index; i >= 0; i -= 1)
      if ((series[i]?.[0] ?? at) - at <= -reach) {
        before = i;
        break;
      }
    for (let j = index; j < series.length; j += 1)
      if ((series[j]?.[0] ?? at) - at >= reach) {
        after = j;
        break;
      }
    const earlier = before < 0 ? void 0 : series[before]?.[1];
    const later = after < 0 ? void 0 : series[after]?.[1];
    if (earlier === void 0 || later === void 0 || Math.abs(level - earlier) < KEY_LUMA_STABLE || Math.abs(later - level) > KEY_LUMA_STABLE)
      continue;
    return at;
  }
  return null;
}
async function glyphOnset(src, pred, box, options = {}) {
  const origin = options.videoOriginS ?? 0;
  if (!Number.isFinite(origin) || !Number.isFinite(pred))
    throw new RangeError("expected finite nonboolean origin and prediction");
  const start = Math.max(origin, pred - KEY_SNAP_LEAD), ctx = Math.max(origin, start - KEY_SNAP_CONTEXT);
  const seek = Math.max(0, ctx - origin);
  const duration = pred + KEY_SNAP_TAIL - ctx;
  if (!Number.isFinite(seek) || !Number.isFinite(duration) || duration <= 0)
    throw new RangeError("invalid media-relative glyph window");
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
      // `exact=1` keeps crop on the rectangle this box names. Without it ffmpeg aligns a yuv420p
      // output down to even, so the odd x and w a fractional CSS cell scales into (a recorded take's
      // boxes run 44 to 60 px on both axes and are odd more often than not) sample one row or column
      // of the neighbouring cell as well. That neighbour's caret bar steps when its own grapheme is
      // painted, so a cell could report its neighbour's frame as its own onset and place the key
      // sound before the character it belongs to.
      `crop=${String(w)}:${String(h)}:${String(x)}:${String(y)}:exact=1,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-`,
      "-f",
      "null",
      "-"
    ],
    FFMPEG_TIMEOUT
  );
  return pickGlyphOnset(parseLuma(stdout), start);
}
async function snapGlyphs(src, log, step, options = {}) {
  const origin = options.videoOriginS ?? 0;
  if (!Number.isFinite(origin) || !Number.isFinite(step))
    throw new RangeError("expected finite nonboolean origin and sync");
  const events = [], snaps = [];
  let info;
  for (const ev of log.events) {
    let event = ev;
    const cell = ev.glyph;
    if (ev.kind === "key" && cell !== null && ev.vw !== null && ev.vh !== null && ev.vw > 0 && ev.vh > 0) {
      info ??= await probe(src, options);
      if (info.width === null || info.height === null)
        throw new Error("missing video dimensions");
      const pred = step + deltaSeconds(ev.t_ms, log.sync.t_ms);
      const onset = pred + KEY_SNAP_TAIL > origin ? await glyphOnset(
        src,
        pred,
        glyphBox(cell, ev.vw, ev.vh, info.width, info.height),
        options
      ) : null;
      snaps.push({
        index: cell.index,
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

// packages/media-node/src/sound.ts
import { placeEvents } from "./event-placement.mjs";
import { probe as probe2 } from "./probe.mjs";
import { synthSound, synthKey } from "./voices.mjs";
import { readWav, writeTrack } from "./pcm.mjs";
import { run as run2 } from "./run.mjs";
import { sameFile } from "./paths.mjs";
import { jsonText } from "./json-output.mjs";
import { UsageError, SyncMissing, message } from "./errors.mjs";
import { loadEventLog as loadEventLog2, decodeEventLog } from "./events.mjs";
import { KEY_MIN_GAP } from "./constants.mjs";
var { dirname, resolve, join } = path;
async function loadPasses(path2) {
  try {
    const parsed = parseJson(await readFile(path2));
    if (!parsed.ok) throw new Error(parsed.error.error);
    const data = materialize(parsed.value);
    if (!isRecord(data) || !Array.isArray(data["passes"]))
      throw new Error("missing passes");
    const result = [];
    for (const item of data["passes"]) {
      const pass = item;
      if (!isRecord(pass)) throw new Error("invalid pass");
      const input = finite(pass["input_duration"]);
      if (input === null || !Array.isArray(pass["cuts"]))
        throw new Error("invalid pass scalars");
      const cuts = [];
      for (const entry of pass["cuts"]) {
        const cut = entry;
        if (!isRecord(cut)) throw new Error("invalid cut");
        const start = finite(cut["start"]), end = finite(cut["end"]);
        if (start === null || end === null)
          throw new Error("invalid cut scalars");
        cuts.push({ start, end });
      }
      result.push({ input_duration: input, cuts });
    }
    return result;
  } catch (error) {
    throw new UsageError(
      `cannot read the trim report ${path2}: ${message(error)}`
    );
  }
}
async function addSound(src, trimmed, out, eventsPath, reportPath, gains, keyMinGap, bitrate, dryRun, knownStep = null) {
  let log = await loadEventLog(eventsPath);
  const passes = await sameFile(src, trimmed) ? [] : await loadPasses(reportPath ?? `${trimmed}.trim.json`);
  const step = knownStep ?? findStep(await lumaSeries(src));
  if (step === null) throw new SyncMissing(`no sync step found in ${src}`);
  const snapped = await snapClicks(src, log, step);
  log = snapped[0];
  const snaps = snapped[1];
  const glyphed = await snapGlyphs(src, log, step);
  log = glyphed[0];
  const glyphSnaps = glyphed[1];
  const info = await probe2(trimmed);
  const duration = info.duration;
  const fps = info.fps === null || info.fps === 0 ? DEFAULT_FPS : info.fps;
  const [placed, counts] = placeEvents(
    log,
    step,
    passes,
    duration,
    keyMinGap,
    fps
  );
  const events = placed.map((ev) => ({
    t: round2(ev.t, 3),
    kind: ev.kind,
    ...pythonTruthy(ev.line) ? { line: ev.line } : {}
  }));
  const report = {
    input: src,
    trimmed,
    output: out,
    sync: { page_t_ms: log.sync.t_ms, video_t: step },
    duration,
    placed: {
      click: placed.filter((e) => e.kind === "click").length,
      key: placed.filter((e) => e.kind === "key").length
    },
    dropped: {
      in_cut: counts.in_cut,
      out_of_range: counts.out_of_range,
      key_gap: counts.key_gap
    },
    ignored: counts.ignored,
    events,
    snaps,
    glyph_snaps: glyphSnaps,
    unsnapped: log.events.filter(
      (e) => e.kind === "click" && e.video_t === null || // An annotated key asked to be found and was not; an unannotated one never asked.
      e.kind === "key" && e.glyph !== null && e.video_t === null
    ).length
  };
  if (dryRun) return report;
  const outDir = dirname(resolve(out));
  await mkdir(outDir, { recursive: true });
  const tmp = await mkdtemp(join(outDir, ".sound-"));
  try {
    const clickPath = join(tmp, "click.wav");
    await synthSound("click", clickPath);
    const track = join(tmp, "track.wav");
    await writeTrack(
      track,
      placed,
      duration,
      {
        click: await readWav(clickPath),
        key: {
          problem: synthKey(...KEY_VOICES.problem),
          solution: synthKey(...KEY_VOICES.solution)
        }
      },
      gains
    );
    await run2(
      [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-i",
        trimmed,
        "-i",
        track,
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        bitrate,
        "-movflags",
        "+faststart",
        out
      ],
      FFMPEG_TIMEOUT2
    );
  } finally {
    await rm(tmp, { recursive: true, force: true });
  }
  await writeFile(`${out}.sound.json`, jsonText(report) + "\n");
  return report;
}
export {
  KEY_MIN_GAP,
  addSound,
  decodeEventLog,
  loadEventLog2 as loadEventLog,
  loadPasses
};
