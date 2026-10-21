// packages/media-node/src/frames.ts
import { mkdir, stat } from "node:fs/promises";
import path from "node:path";
import { round, general } from "../contracts/rational.mjs";
import { FFMPEG_TIMEOUT } from "./constants.mjs";
import { FfmpegError } from "./errors.mjs";
import { run } from "./run.mjs";
import { num } from "./ranges.mjs";
var { dirname, resolve, join } = path;
function frameName(index, t) {
  return `frame-${String(index).padStart(2, "0")}-t${general(t)}.png`;
}
async function exists(path2) {
  try {
    return (await stat(path2)).isFile();
  } catch {
    return false;
  }
}
async function extractFrames(src, times, outDir) {
  await mkdir(outDir, { recursive: true });
  const paths = [];
  for (const t of times) {
    const dst = join(outDir, frameName(paths.length + 1, t));
    await run(
      [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-y",
        "-ss",
        num(t),
        "-i",
        src,
        "-frames:v",
        "1",
        "-update",
        "1",
        dst
      ],
      FFMPEG_TIMEOUT
    );
    if (!await exists(dst))
      throw new FfmpegError(`no frame at t=${num(t)} in ${src}`);
    paths.push(dst);
  }
  return paths;
}
function sheetRows(start, end, fps, cols) {
  return Math.max(
    1,
    Math.ceil(Math.max(1, Math.ceil(round((end - start) * fps, 6))) / cols)
  );
}
async function makeSheet(src, start, end, out, fps, cols, width) {
  const rows = sheetRows(start, end, fps, cols);
  await mkdir(dirname(resolve(out)), { recursive: true });
  await run(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-y",
      "-ss",
      num(start),
      "-t",
      num(end - start),
      "-i",
      src,
      "-vf",
      `fps=${general(fps)},scale=${String(width)}:-2,tile=${String(cols)}x${String(rows)}`,
      "-frames:v",
      "1",
      "-update",
      "1",
      out
    ],
    FFMPEG_TIMEOUT
  );
  if (!await exists(out))
    throw new FfmpegError(`no contact sheet written for ${src}`);
  return rows;
}
export {
  extractFrames,
  frameName,
  makeSheet,
  sheetRows
};
