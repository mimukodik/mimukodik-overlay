// packages/media-node/src/freeze.ts
import { FFMPEG_TIMEOUT } from "./constants.mjs";
import { run } from "./run.mjs";
import { num } from "./ranges.mjs";
function parseFreezedetect(stderr, duration) {
  const freezes = [];
  let open;
  for (const line of stderr.split(/\r?\n/)) {
    const start = /lavfi\.freezedetect\.freeze_start:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)/.exec(
      line
    );
    if (start !== null) {
      if (open !== void 0) freezes.push([open, duration]);
      open = Number(start[1]);
      continue;
    }
    const end = /lavfi\.freezedetect\.freeze_end:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)/.exec(
      line
    );
    if (end !== null && open !== void 0) {
      freezes.push([open, Number(end[1])]);
      open = void 0;
    }
  }
  if (open !== void 0) freezes.push([open, duration]);
  return freezes;
}
async function detectFreezes(path, maxHold, noise, duration) {
  const [, stderr] = await run(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-i",
      path,
      "-map",
      "0:v:0",
      "-vf",
      `freezedetect=n=${noise}:d=${num(maxHold)}`,
      "-an",
      "-f",
      "null",
      "-"
    ],
    FFMPEG_TIMEOUT
  );
  return parseFreezedetect(stderr, duration);
}
export {
  detectFreezes,
  parseFreezedetect
};
