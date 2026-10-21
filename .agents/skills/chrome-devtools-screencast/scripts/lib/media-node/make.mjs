// packages/media-node/src/make.ts
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { round } from "../contracts/rational.mjs";
import { DEFAULT_FPS, END_MIN_S, KEY_MIN_GAP } from "./constants.mjs";
import { encode } from "./encode.mjs";
import { probe, outputFps } from "./probe.mjs";
import { trimVideo } from "./trim.mjs";
import { addSound } from "./sound.mjs";
import { loadEventLog } from "./events.mjs";
import { endTime } from "./event-placement.mjs";
import { qaMoments } from "./qa.mjs";
import { makeSheet, extractFrames } from "./frames.mjs";
import { jsonText } from "./json-output.mjs";
var { join } = path;
async function makeVideo(raw, events, outDir, maxHold, noise, passes, headKeep, endHold) {
  await mkdir(outDir, { recursive: true });
  const h264 = join(outDir, "rec-h264.mp4"), trimmed = join(outDir, "rec-trim.mp4"), final = join(outDir, "rec-final.mp4"), qaDir = join(outDir, "qa");
  await encode(raw, h264, await outputFps(raw), 18, null, true);
  const trim = await trimVideo(h264, trimmed, maxHold, noise, passes, {
    events,
    headKeep,
    endHold
  });
  const sound = await addSound(
    h264,
    trimmed,
    final,
    events,
    null,
    { click: 1, key: 1 },
    KEY_MIN_GAP,
    "128k",
    false,
    trim.sync_video_t
  );
  const info = await probe(final);
  const fps = info.fps === null || info.fps === 0 ? DEFAULT_FPS : info.fps;
  const end = endTime(
    await loadEventLog(events),
    sound.sync.video_t,
    trim.passes,
    fps
  );
  const moments = qaMoments(sound, end, info.duration), sheet = join(qaDir, "sheet.png");
  await makeSheet(final, 0, info.duration, sheet, 1, 6, 480);
  const paths = await extractFrames(
    final,
    moments.map(([, t]) => t),
    qaDir
  );
  const endCard = end === null ? null : round(info.duration - end, 3);
  const checks = [
    {
      name: "freezes",
      ok: trim.remaining_freezes.length === 0,
      value: trim.remaining_freezes
    },
    { name: "unsnapped", ok: sound.unsnapped === 0, value: sound.unsnapped },
    {
      name: "end_card_s",
      ok: endCard !== null && endCard >= END_MIN_S,
      value: endCard
    }
  ];
  const frames = moments.map(([label, t], i) => ({
    label,
    t,
    path: paths[i] ?? ""
  }));
  const summary = {
    raw,
    events,
    outputs: { h264, trimmed, final, sheet },
    trim: {
      input_duration: trim.input_duration,
      output_duration: trim.output_duration,
      head_cut: trim.head_cut,
      end_cut: trim.end_cut,
      click_cuts: trim.click_cuts,
      remaining_freezes: trim.remaining_freezes
    },
    sound: {
      sync: sound.sync,
      placed: sound.placed,
      dropped: sound.dropped,
      unsnapped: sound.unsnapped,
      snaps: sound.snaps,
      glyph_snaps: sound.glyph_snaps
    },
    final: info,
    frames,
    checks,
    ok: checks.every((check) => check.ok)
  };
  await writeFile(join(outDir, "make.json"), jsonText(summary) + "\n");
  return summary;
}
export {
  makeVideo
};
