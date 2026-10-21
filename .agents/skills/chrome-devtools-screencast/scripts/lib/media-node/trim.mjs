// packages/media-node/src/trim.ts
import { mkdir, mkdtemp, rename, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { round } from "../contracts/rational.mjs";
import { HEAD_KEEP, END_HOLD, CLICK_MIN_CUT } from "./constants.mjs";
import { probe, outputFps } from "./probe.mjs";
import { loadEventLog } from "./events.mjs";
import { findStep, lumaSeries } from "./sync.mjs";
import { detectFreezes } from "./freeze.mjs";
import {
  clickWindows,
  headCut,
  endCut,
  stillParts
} from "./event-placement.mjs";
import {
  buildSelectExpr,
  mergeRanges,
  longFreezes,
  cutRanges,
  freezeDicts
} from "./ranges.mjs";
import { encode } from "./encode.mjs";
import { jsonText } from "./json-output.mjs";
import { SyncMissing } from "./errors.mjs";
var { dirname, resolve, join } = path;
function cuts(ranges) {
  return ranges.map(([start, end]) => ({ start, end }));
}
async function eventCuts(src, path2, noise, duration, keep, hold) {
  const log = await loadEventLog(path2);
  const step = findStep(await lumaSeries(src));
  if (step === null) throw new SyncMissing(`no sync step found in ${src}`);
  const still = await detectFreezes(src, CLICK_MIN_CUT, noise, duration);
  const head = headCut(step, keep), end = endCut(log, step, hold, duration);
  return [
    mergeRanges([
      ...stillParts(clickWindows(log, step), still, CLICK_MIN_CUT),
      ...head,
      ...end
    ]),
    head,
    end,
    step
  ];
}
async function trimVideo(src, dst, maxHold, noise, passes, options = {}) {
  const inDuration = (await probe(src)).duration, fps = options.fps ?? await outputFps(src);
  const [extra, head, end, step] = options.events === void 0 ? [[], [], [], null] : await eventCuts(
    src,
    options.events,
    noise,
    inDuration,
    options.headKeep ?? HEAD_KEEP,
    options.endHold ?? END_HOLD
  );
  const outDir = dirname(resolve(dst));
  await mkdir(outDir, { recursive: true });
  const tmp = await mkdtemp(join(outDir, ".trim-"));
  const reports = [];
  let remaining;
  try {
    let current = src, currentDuration = inDuration;
    for (let n = 1; n <= passes; n++) {
      const found = longFreezes(
        await detectFreezes(current, maxHold, noise, currentDuration),
        maxHold
      );
      const passExtra = n === 1 ? extra : [];
      if (found.length === 0 && passExtra.length === 0) {
        remaining = [];
        break;
      }
      const ranges = mergeRanges([...cutRanges(found, maxHold), ...passExtra]);
      const next = join(tmp, `pass${String(n)}.mp4`);
      await encode(
        current,
        next,
        fps,
        options.crf ?? 18,
        buildSelectExpr(ranges)
      );
      reports.push({
        pass: n,
        input_duration: round(currentDuration, 3),
        cuts: cuts(ranges)
      });
      current = next;
      currentDuration = (await probe(next)).duration;
    }
    remaining ??= longFreezes(
      await detectFreezes(current, maxHold, noise, currentDuration),
      maxHold
    );
    if (current === src) await encode(src, dst, fps, options.crf ?? 18);
    else await rename(current, dst);
  } finally {
    await rm(tmp, { recursive: true, force: true });
  }
  const report = {
    input: src,
    output: dst,
    max_hold: maxHold,
    noise,
    input_duration: inDuration,
    output_duration: (await probe(dst)).duration,
    passes: reports,
    click_cuts: cuts(extra),
    head_cut: cuts(head)[0] ?? null,
    end_cut: cuts(end)[0] ?? null,
    sync_video_t: step,
    remaining_freezes: freezeDicts(remaining)
  };
  await writeFile(`${dst}.trim.json`, jsonText(report) + "\n");
  return report;
}
export {
  eventCuts,
  trimVideo
};
