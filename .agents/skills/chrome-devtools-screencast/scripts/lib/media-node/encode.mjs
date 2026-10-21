// packages/media-node/src/encode.ts
import { general } from "../contracts/rational.mjs";
import { FFMPEG_TIMEOUT, EVEN_SIZE } from "./constants.mjs";
import { run } from "./run.mjs";
async function encode(src, dst, fps, crf, selectExpr = null, dedupe = false) {
  const rate = general(fps);
  const filter = selectExpr === null ? dedupe ? `mpdecimate,fps=${rate},${EVEN_SIZE}` : EVEN_SIZE : `fps=${rate},select='${selectExpr}',setpts=N/(${rate}*TB),${EVEN_SIZE}`;
  await run(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-y",
      "-i",
      src,
      "-vf",
      filter,
      "-c:v",
      "libx264",
      "-pix_fmt",
      "yuv420p",
      "-r",
      rate,
      "-crf",
      String(crf),
      "-movflags",
      "+faststart",
      "-an",
      dst
    ],
    FFMPEG_TIMEOUT
  );
}
export {
  encode
};
