// packages/media-node/src/pcm.ts
import { isNumberToken } from "../contracts/numbers.mjs";
import { readFile, writeFile } from "node:fs/promises";
import { round } from "../contracts/rational.mjs";
import { PythonRandom } from "./random.mjs";
import { SAMPLE_RATE, KEY_SEED, KEY_GAINS } from "./constants.mjs";
import { FfmpegError, UnhashableLine } from "./errors.mjs";
import { SAMPLE_RATE as SAMPLE_RATE2 } from "./constants.mjs";
function decodeWav(raw, path = "WAV") {
  const bytes = Buffer.from(raw);
  if (bytes.toString("ascii", 0, 4) !== "RIFF" || bytes.toString("ascii", 8, 12) !== "WAVE")
    throw new FfmpegError(`unexpected sample format in ${path}`);
  let format = false;
  let payload;
  for (let at = 12; at + 8 <= bytes.length; ) {
    const kind = bytes.toString("ascii", at, at + 4);
    const size = bytes.readUInt32LE(at + 4);
    const end = at + 8 + size;
    if (end > bytes.length)
      throw new FfmpegError(`unexpected sample format in ${path}`);
    if (kind === "fmt ") {
      format = size >= 16 && bytes.readUInt16LE(at + 8) === 1 && bytes.readUInt16LE(at + 10) === 1 && bytes.readUInt32LE(at + 12) === SAMPLE_RATE && bytes.readUInt16LE(at + 22) === 16;
    }
    if (kind === "data") payload = bytes.subarray(at + 8, end);
    at = end + size % 2;
  }
  if (!format || payload === void 0 || payload.length % 2 !== 0)
    throw new FfmpegError(`unexpected sample format in ${path}`);
  const samples = new Int16Array(payload.length / 2);
  for (let i = 0; i < samples.length; i++)
    samples[i] = payload.readInt16LE(i * 2);
  return samples;
}
async function readWav(path) {
  return decodeWav(await readFile(path), path);
}
function encodeWav(samples) {
  const out = Buffer.alloc(44 + samples.length * 2);
  out.write("RIFF");
  out.writeUInt32LE(out.length - 8, 4);
  out.write("WAVEfmt ", 8);
  out.writeUInt32LE(16, 16);
  out.writeUInt16LE(1, 20);
  out.writeUInt16LE(1, 22);
  out.writeUInt32LE(SAMPLE_RATE, 24);
  out.writeUInt32LE(SAMPLE_RATE * 2, 28);
  out.writeUInt16LE(2, 32);
  out.writeUInt16LE(16, 34);
  out.write("data", 36);
  out.writeUInt32LE(samples.length * 2, 40);
  for (let i = 0; i < samples.length; i++)
    out.writeInt16LE(samples[i] ?? 0, 44 + i * 2);
  return out;
}
function renderTrack(placed, totalSamples, samples, gains, options = {}) {
  if (totalSamples < 0n || totalSamples > BigInt(Number.MAX_SAFE_INTEGER))
    throw new RangeError("invalid sample count");
  const starts = options.starts ?? placed.map((event) => BigInt(round(event.t * SAMPLE_RATE)));
  if (starts.length !== placed.length || starts.some((start) => start < 0n))
    throw new RangeError("invalid placed sample indices");
  options.checkpoint?.();
  const n = Number(totalSamples);
  const acc = new Int32Array(n);
  const rng = new PythonRandom(BigInt(KEY_SEED));
  const applied = [];
  for (let at = 0; at < placed.length; at++) {
    options.checkpoint?.();
    const event = placed[at];
    const exactStart = starts[at];
    if (event === void 0 || exactStart === void 0)
      throw new RangeError("invalid placed sample indices");
    if (event.kind === "key" && event.line !== null && typeof event.line === "object" && !isNumberToken(event.line))
      throw new UnhashableLine(
        `unhashable type: '${Array.isArray(event.line) ? "list" : "dict"}'`
      );
    const voice = event.kind === "key" ? samples.key[event.line === "problem" ? "problem" : "solution"] : samples.click;
    const g = event.kind === "key" ? gains.key * rng.uniform(...KEY_GAINS) : gains.click;
    applied.push(g);
    const start = exactStart > totalSamples ? n : Number(exactStart);
    for (let i = 0; i < Math.min(voice.length, n - start); i++) {
      if (i % 256 === 0) options.checkpoint?.();
      const value = (acc[start + i] ?? 0) + Math.trunc((voice[i] ?? 0) * g);
      if (value < -2147483648 || value > 2147483647)
        throw new RangeError("signed integer is greater than maximum");
      acc[start + i] = value;
    }
  }
  const pcm = new Uint8Array(n * 2);
  const view = new DataView(pcm.buffer);
  let clipped = 0n;
  let peak = 0n;
  for (let i = 0; i < n; i++) {
    if (i % 4096 === 0) options.checkpoint?.();
    const value = acc[i] ?? 0;
    if (value < -32768 || value > 32767) clipped++;
    const magnitude = BigInt(Math.abs(value));
    if (magnitude > peak) peak = magnitude;
    view.setInt16(i * 2, Math.max(-32768, Math.min(32767, value)), true);
  }
  options.checkpoint?.();
  return {
    pcm,
    applied,
    clipping: { samples: clipped, peak_accumulator: peak }
  };
}
function mixTrack(placed, duration, samples, gains) {
  const n = round(duration * SAMPLE_RATE);
  if (!Number.isSafeInteger(n) || n < 0)
    throw new RangeError("invalid sample count");
  const { pcm } = renderTrack(placed, BigInt(n), samples, gains);
  const view = new DataView(pcm.buffer, pcm.byteOffset, pcm.byteLength);
  return Int16Array.from({ length: n }, (_, i) => view.getInt16(i * 2, true));
}
async function writeTrack(path, placed, duration, samples, gains) {
  await writeFile(path, encodeWav(mixTrack(placed, duration, samples, gains)));
}
export {
  SAMPLE_RATE2 as SAMPLE_RATE,
  decodeWav,
  encodeWav,
  mixTrack,
  readWav,
  renderTrack,
  writeTrack
};
