// packages/media-node/src/voices.ts
import { round } from "../contracts/rational.mjs";
import { PythonRandom } from "./random.mjs";
import { KEY_SEED, SAMPLE_RATE, FFMPEG_TIMEOUT } from "./constants.mjs";
import { run } from "./run.mjs";
import {
  KEY_SEED as KEY_SEED2,
  KEY_VOICES,
  KEY_GAINS,
  KEY_MIN_GAP,
  STEP_MIN_DROP,
  STEP_MAX_RATIO,
  SNAP_LEAD,
  SNAP_CONTEXT,
  SNAP_TAIL
} from "./constants.mjs";
var SOUND_RECIPES = {
  click: [
    "anoisesrc=d=0.08:c=pink:r=48000:a=0.9:s=7,highpass=f=1200,lowpass=f=7000,afade=t=in:d=0.001,afade=t=out:st=0.004:d=0.076:curve=exp",
    "sine=f=140:d=0.08:r=48000,afade=t=out:d=0.05,volume=0.7"
  ]
};
async function synthSound(name, outPath, options) {
  const [noise, tone] = SOUND_RECIPES[name];
  if (noise === void 0 || tone === void 0)
    throw new Error("missing sound recipe");
  const argv = [
    "ffmpeg",
    "-hide_banner",
    "-nostdin",
    "-y",
    "-v",
    "error",
    "-f",
    "lavfi",
    "-i",
    noise,
    "-f",
    "lavfi",
    "-i",
    tone,
    "-filter_complex",
    "[0:a][1:a]amix=inputs=2:normalize=0,aformat=sample_fmts=s16:channel_layouts=mono",
    "-c:a",
    "pcm_s16le",
    ...options?.outputFormat === void 0 ? [] : ["-f", options.outputFormat],
    outPath
  ];
  if (options?.runner !== void 0)
    return options.runner(argv, FFMPEG_TIMEOUT);
  await run(argv, FFMPEG_TIMEOUT);
}
function synthKey(thumpHz, centreHz, options = {}) {
  const n = Math.trunc(0.05 * SAMPLE_RATE);
  const out = [];
  for (let i = 0; i < n; i++) {
    if (i % 256 === 0) options.checkpoint?.();
    const t = i / SAMPLE_RATE;
    out.push(Math.sin(2 * Math.PI * thumpHz * t) * Math.exp(-t / 0.012));
  }
  const rng = new PythonRandom(BigInt(KEY_SEED + Math.trunc(centreHz)));
  let noise = Array.from({ length: n }, () => rng.uniform(-1, 1));
  const a = 1 - Math.exp(-2 * Math.PI * centreHz / SAMPLE_RATE);
  for (let pass = 0; pass < 2; pass++) {
    let y = 0;
    const filtered = [];
    for (const x of noise) {
      y += a * (x - y);
      filtered.push(y);
    }
    noise = filtered;
  }
  for (let i = 0; i < n; i++) {
    if (i % 256 === 0) options.checkpoint?.();
    const v = out[i];
    const x = noise[i];
    if (v === void 0 || x === void 0) throw new Error("key voice index");
    out[i] = v + 0.7 * x * Math.exp(-(i / SAMPLE_RATE) / 6e-3);
  }
  const g = 0.5 / Math.max(...out.map(Math.abs));
  for (let i = 0; i < n; i++) {
    const v = out[i];
    if (v !== void 0) out[i] = v * g;
  }
  const fadeIn = round(5e-4 * SAMPLE_RATE), fadeOut = round(4e-3 * SAMPLE_RATE);
  for (let i = 0; i < fadeIn; i++) {
    const v = out[i];
    if (v !== void 0) out[i] = v * (i / fadeIn);
  }
  for (let i = 0; i < fadeOut; i++) {
    const at = n - 1 - i;
    const v = out[at];
    if (v !== void 0) out[at] = v * (i / fadeOut);
  }
  return Int16Array.from(out.map((x) => round(x * 32767)));
}
export {
  KEY_GAINS,
  KEY_MIN_GAP,
  KEY_SEED2 as KEY_SEED,
  KEY_VOICES,
  PythonRandom,
  SNAP_CONTEXT,
  SNAP_LEAD,
  SNAP_TAIL,
  SOUND_RECIPES,
  STEP_MAX_RATIO,
  STEP_MIN_DROP,
  synthKey,
  synthSound
};
