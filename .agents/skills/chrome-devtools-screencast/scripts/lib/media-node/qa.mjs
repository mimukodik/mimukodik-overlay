// packages/media-node/src/qa.ts
import { round } from "../contracts/rational.mjs";
import { QA_CLICK_LAG, END_IN_S, END_LAST_S } from "./constants.mjs";
import { extractFrames, makeSheet, sheetRows, frameName } from "./frames.mjs";
function qaMoments(sound, end, duration) {
  const moments = [];
  let clicks = 0;
  for (const event of sound.events)
    if (event.kind === "click")
      moments.push([`click-${String(++clicks)}`, event.t + QA_CLICK_LAG]);
  for (const line of ["problem", "solution"]) {
    const first = sound.events.find((e) => e.kind === "key" && e.line === line);
    if (first !== void 0) moments.push([`key-${line}`, first.t]);
  }
  if (end !== null) moments.push(["end-in", end + END_IN_S]);
  moments.push(["end-last", duration - END_LAST_S]);
  return moments.map(([label, t]) => [
    label,
    round(Math.max(0, Math.min(t, duration - 0.05)), 3)
  ]);
}
export {
  extractFrames,
  frameName,
  makeSheet,
  qaMoments,
  sheetRows
};
