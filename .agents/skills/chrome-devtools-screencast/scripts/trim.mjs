/** Node >=26.10.0. probe/convert/trim/verify/frames/sheet/sound/make/serve.
 * Exit 0 success, 1 findings/sync missing, 2 usage/input, 3 external media IO.
 * FFmpeg and ffprobe are external argv-array processes; no Python runtime.
 */
import {
  formatFloat,
  formatNumberToken,
  isNumberToken,
  parseJson
} from "./lib/chunks/chunk-4QLN7LVI.mjs";
import {
  isRecord
} from "./lib/chunks/chunk-VLJG4HCQ.mjs";

// skill/media-node/src/cli.ts
import path7 from "node:path";
import { fileURLToPath } from "node:url";
import { mkdir as mkdir5 } from "node:fs/promises";

// skill/media-node/src/errors.ts
var UsageError = class extends Error {
  name = "UsageError";
};
var FfmpegError = class extends Error {
  name = "FfmpegError";
};
var SyncMissing = class extends Error {
  name = "SyncMissing";
};
function message(error) {
  return error instanceof Error ? error.message : String(error);
}
var UnhashableLine = class extends TypeError {
};

// skill/contracts/src/rational/index.ts
function rational(numerator, denominator = 1n) {
  if (denominator === 0n) throw new RangeError("zero rational denominator");
  if (denominator < 0n) return rational(-numerator, -denominator);
  let a = numerator < 0n ? -numerator : numerator;
  let b = denominator;
  while (b !== 0n) {
    const next = a % b;
    a = b;
    b = next;
  }
  return { numerator: numerator / a, denominator: denominator / a };
}
function multiply(a, b) {
  return rational(a.numerator * b.numerator, a.denominator * b.denominator);
}
function compare(a, b) {
  const d = a.numerator * b.denominator - b.numerator * a.denominator;
  return d < 0n ? -1 : d > 0n ? 1 : 0;
}
function roundEven(value) {
  const sign = value.numerator < 0n ? -1n : 1n;
  const n = value.numerator * sign;
  const q = n / value.denominator;
  const d = n % value.denominator * 2n - value.denominator;
  return sign * (d > 0n || d === 0n && q % 2n !== 0n ? q + 1n : q);
}
function binary64(value) {
  if (!Number.isFinite(value)) throw new RangeError("expected finite binary64");
  const bytes2 = new DataView(new ArrayBuffer(8));
  bytes2.setFloat64(0, value);
  const bits = bytes2.getBigUint64(0);
  const field = Number(bits >> 52n & 2047n);
  const mantissa = (bits & (1n << 52n) - 1n) + (field === 0 ? 0n : 1n << 52n);
  const exponent = field === 0 ? -1074 : field - 1075;
  const signed = bits >> 63n === 0n ? mantissa : -mantissa;
  return exponent < 0 ? rational(signed, 1n << BigInt(-exponent)) : rational(signed << BigInt(exponent));
}
function numberToken(value) {
  return value.kind === "integer" ? rational(value.value) : binary64(value.value);
}
function fixed(value, places) {
  if (!Number.isInteger(places) || places < 0 || places > 1e3)
    throw new RangeError("invalid decimal places");
  const n = roundEven(
    multiply(binary64(value), rational(10n ** BigInt(places)))
  );
  const sign = value < 0 || Object.is(value, -0) ? "-" : "";
  const digits = (n < 0n ? -n : n).toString().padStart(places + 1, "0");
  return sign + (places === 0 ? digits : `${digits.slice(0, -places)}.${digits.slice(-places)}`);
}
function round(value, places = 0) {
  return Number(fixed(value, places));
}
function general(value, precision = 6) {
  if (value === 0) return Object.is(value, -0) ? "-0" : "0";
  let exponent = Math.floor(Math.log10(Math.abs(value)));
  const r = binary64(value);
  const scale = precision - 1 - exponent;
  const factor = scale >= 0 ? rational(10n ** BigInt(scale)) : rational(1n, 10n ** BigInt(-scale));
  let digits = (roundEven(multiply(r, factor)) < 0n ? -roundEven(multiply(r, factor)) : roundEven(multiply(r, factor))).toString();
  if (digits.length > precision) {
    exponent++;
    digits = digits.slice(0, -1);
  }
  const sign = value < 0 ? "-" : "";
  if (exponent < -4 || exponent >= precision) {
    digits = digits.replace(/0+$/, "");
    return `${sign}${digits[0] ?? ""}${digits.length > 1 ? `.${digits.slice(1)}` : ""}e${exponent < 0 ? "-" : "+"}${String(Math.abs(exponent)).padStart(2, "0")}`;
  }
  const point = exponent + 1;
  let out = point <= 0 ? `0.${"0".repeat(-point)}${digits}` : point >= digits.length ? digits.padEnd(point, "0") : `${digits.slice(0, point)}.${digits.slice(point)}`;
  if (out.includes(".")) out = out.replace(/0+$/, "").replace(/\.$/, "");
  return sign + out;
}
function nearest(value) {
  if (value.numerator === 0n) return 0;
  const sign = value.numerator < 0n ? -1 : 1;
  const n = value.numerator < 0n ? -value.numerator : value.numerator, d = value.denominator;
  let exponent = n.toString(2).length - d.toString(2).length;
  const atLeast = (e) => e >= 0 ? n >= d * (1n << BigInt(e)) : n * (1n << BigInt(-e)) >= d;
  if (!atLeast(exponent)) exponent--;
  if (exponent > 1023) throw new RangeError("rational projection overflow");
  const shift = exponent < -1022 ? 1074 : 52 - exponent;
  const mantissa = roundEven(
    shift >= 0 ? rational(n << BigInt(shift), d) : rational(n, d << BigInt(-shift))
  );
  const result = sign * Number(mantissa) * 2 ** -shift;
  if (!Number.isFinite(result))
    throw new RangeError("rational projection overflow");
  return result;
}

// skill/media-node/src/numeric-input.ts
var decimalStarts = [
  48,
  1632,
  1776,
  1984,
  2406,
  2534,
  2662,
  2790,
  2918,
  3046,
  3174,
  3302,
  3430,
  3558,
  3664,
  3792,
  3872,
  4160,
  4240,
  6112,
  6160,
  6470,
  6608,
  6784,
  6800,
  6992,
  7088,
  7232,
  7248,
  42528,
  43216,
  43264,
  43472,
  43504,
  43600,
  44016,
  65296,
  66720,
  68912,
  68928,
  69734,
  69872,
  69942,
  70096,
  70384,
  70736,
  70864,
  71248,
  71360,
  71376,
  71386,
  71472,
  71904,
  72016,
  72688,
  72784,
  73040,
  73120,
  73552,
  90416,
  92768,
  92864,
  93008,
  93552,
  118e3,
  120782,
  120792,
  120802,
  120812,
  120822,
  123200,
  123632,
  124144,
  124401,
  125264,
  130032
];
var whitespace = /^[\t\n\v\f\r \u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\t\n\v\f\r \u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu;
var fractionWhitespace = /^[\t\n\v\f\r \u{1C}-\u{1F}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\t\n\v\f\r \u{1C}-\u{1F}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu;
function normalized(text3) {
  let result = "";
  for (const char of text3) {
    const code = char.codePointAt(0);
    const start = code === void 0 ? void 0 : decimalStarts.find((zero) => code >= zero && code < zero + 10);
    result += start === void 0 || code === void 0 ? char : String(code - start);
  }
  return result;
}
var digit = "[0-9](?:_?[0-9])*";
var floatGrammar = new RegExp(
  String.raw`^[+-]?(?:${digit}(?:\.(?:${digit})?)?|\.${digit})(?:[eE][+-]?${digit})?$`,
  "u"
);
var integerGrammar = new RegExp(`^[+-]?${digit}$`, "u");
function finiteFloat(text3) {
  const source = normalized(text3).replaceAll(whitespace, "");
  if (!floatGrammar.test(source)) throw new RangeError("invalid float literal");
  const value = Number(source.replaceAll("_", ""));
  if (!Number.isFinite(value)) throw new RangeError("nonfinite float literal");
  return value;
}
function decimalInteger(text3) {
  const source = normalized(text3).replaceAll(whitespace, "");
  if (!integerGrammar.test(source))
    throw new RangeError("invalid integer literal");
  return BigInt(source.replaceAll("_", ""));
}
function fractionRate(text3) {
  const source = normalized(text3).replaceAll(fractionWhitespace, "");
  const ratio = new RegExp(
    String.raw`^([+-]?${digit})[\t\n\v\f\r \u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*/[\t\n\v\f\r \u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*(${digit})$`,
    "u"
  ).exec(source);
  if (ratio !== null) {
    const numerator = ratio[1], denominator = ratio[2];
    if (numerator === void 0 || denominator === void 0)
      throw new RangeError("invalid fraction literal");
    return nearest(
      rational(
        BigInt(numerator.replaceAll("_", "")),
        BigInt(denominator.replaceAll("_", ""))
      )
    );
  }
  const value = finiteFloat(source);
  return value === 0 ? 0 : value;
}

// skill/media-node/src/constants.ts
var DEFAULT_MAX_HOLD = 2.5;
var DEFAULT_NOISE = "-90dB";
var EVEN_SIZE = "scale=trunc(iw/2)*2:trunc(ih/2)*2";
var HOLD_MARGIN = 0.1;
var MAX_FPS = 60;
var DEFAULT_FPS = 30;
var PROBE_TIMEOUT = 60;
var FFMPEG_TIMEOUT = 900;
var SAMPLE_RATE = 48e3;
var STEP_MIN_DROP = 6;
var STEP_MAX_RATIO = 0.8;
var KEY_MIN_GAP = 0.06;
var HEAD_KEEP = 0.5;
var END_HOLD = 3.5;
var END_MIN_S = 3;
var QA_CLICK_LAG = 0.05;
var END_IN_S = 0.3;
var END_LAST_S = 0.2;
var SNAP_LEAD = 0.07;
var SNAP_TAIL = 0.4;
var SNAP_BOX = 160;
var SNAP_MIN_YDIF = 0.1;
var SNAP_CONTEXT = 0.1;
var SNAP_STILL_FRAMES = 4;
var CONVERT_CRF = 0;
var QUALITY_CRF = {
  standard: 30,
  high: 20,
  lossless: 0
};
var SNAP_RESUME_S = 0.1;
var KEY_SNAP_LEAD = 0.12;
var KEY_SNAP_TAIL = 0.4;
var KEY_SNAP_CONTEXT = 0.1;
var KEY_SETTLE_S = 0.1;
var KEY_LUMA_STABLE = 4;
var KEY_SEED = 20260930;
var KEY_GAINS = Object.freeze([0.22, 0.36]);
var CLICK_LEAD = 0.15;
var CLICK_TAIL = 0.03;
var CLICK_MIN_CUT = 0.2;
var KEY_VOICES = { problem: [110, 2200], solution: [150, 3400] };

// skill/media-node/src/arguments.ts
var specifications = {
  probe: [],
  convert: ["fps", "crf"],
  trim: [
    "max-hold",
    "noise",
    "passes",
    "fps",
    "events",
    "head-keep",
    "end-hold"
  ],
  verify: ["max-hold", "noise"],
  frames: ["at", "out"],
  sheet: ["start", "end", "out", "fps", "cols", "width"],
  sound: [
    "events",
    "report",
    "click-gain",
    "key-gain",
    "key-min-gap",
    "bitrate",
    "dry-run"
  ],
  make: [
    "events",
    "out",
    "max-hold",
    "noise",
    "passes",
    "head-keep",
    "end-hold",
    "scale",
    "fps",
    "quality"
  ],
  serve: ["host", "port", "timeout"]
};
function command(value) {
  return typeof value === "string" && Object.hasOwn(specifications, value);
}
function parseArguments(argv) {
  const first = argv[0];
  if (!command(first))
    throw new UsageError(
      first === void 0 ? "a command is required" : `unknown command: ${first}`
    );
  const options = /* @__PURE__ */ new Map(), positional = [];
  let help = false;
  for (let i = 1; i < argv.length; i++) {
    const token = argv[i];
    if (token === void 0) continue;
    if (token === "--help" || token === "-h") {
      help = true;
      continue;
    }
    if (!token.startsWith("--")) {
      positional.push(token);
      continue;
    }
    const equal = token.indexOf("=");
    const key = token.slice(2, equal === -1 ? void 0 : equal);
    if (!specifications[first].includes(key))
      throw new UsageError(`unrecognized argument: --${key}`);
    if (key === "dry-run") {
      if (equal !== -1) throw new UsageError("--dry-run accepts no value");
      options.set(key, []);
      continue;
    }
    const values = equal === -1 ? [] : [token.slice(equal + 1)];
    if (values.length === 0) {
      while (i + 1 < argv.length) {
        const value = argv[i + 1];
        if (value === void 0 || value.startsWith("--")) break;
        values.push(value);
        i++;
        if (key !== "at") break;
      }
    }
    if (values.length === 0)
      throw new UsageError(`argument --${key}: expected a value`);
    options.set(key, values);
  }
  const counts = {
    probe: 1,
    convert: 2,
    trim: 2,
    verify: 1,
    frames: 1,
    sheet: 1,
    sound: 3,
    make: 1,
    serve: 0
  };
  if (!help && positional.length !== counts[first])
    throw new UsageError(
      `command ${first} requires ${String(counts[first])} positional arguments`
    );
  const required = first === "frames" ? ["at", "out"] : first === "sheet" ? ["start", "end", "out"] : first === "sound" ? ["events"] : first === "make" ? ["events", "out"] : [];
  if (!help) {
    for (const key of required)
      if (!options.has(key))
        throw new UsageError(`the following argument is required: --${key}`);
  }
  return { command: first, positional, options, help };
}
function text(args, key, fallback) {
  return args.options.get(key)?.[0] ?? fallback;
}
function optional(args, key) {
  return args.options.get(key)?.[0];
}
function positive(textValue, allowZero = false) {
  let value;
  try {
    value = finiteFloat(textValue);
  } catch {
    throw new UsageError(`not a number: ${JSON.stringify(textValue)}`);
  }
  if (allowZero ? value < 0 : value <= 0)
    throw new UsageError(
      `must be ${allowZero ? ">= 0" : "> 0"}: ${JSON.stringify(textValue)}`
    );
  return value;
}
function integer(value, minimum, maximum = Number.MAX_SAFE_INTEGER) {
  let exact;
  try {
    exact = decimalInteger(value);
  } catch {
    throw new UsageError(`not an integer: ${JSON.stringify(value)}`);
  }
  const n = Number(exact);
  if (!Number.isSafeInteger(n) || n < minimum || n > maximum)
    throw new UsageError(`integer out of range: ${JSON.stringify(value)}`);
  return n;
}
function makeFps(value) {
  return integer(value, DEFAULT_FPS, MAX_FPS);
}
function quality(value) {
  if (value === "standard" || value === "high" || value === "lossless")
    return value;
  throw new UsageError(
    `expected standard, high or lossless: ${JSON.stringify(value)}`
  );
}
function defaults(args) {
  const noise = text(args, "noise", DEFAULT_NOISE);
  if (!/^-?[0-9]+(\.[0-9]+)?(dB)?$/.test(noise))
    throw new UsageError(
      `expected a number with an optional dB suffix, e.g. -80dB: ${JSON.stringify(noise)}`
    );
  return {
    maxHold: positive(text(args, "max-hold", String(DEFAULT_MAX_HOLD))),
    noise,
    passes: integer(text(args, "passes", "3"), 1),
    headKeep: positive(text(args, "head-keep", String(HEAD_KEEP)), true),
    endHold: positive(text(args, "end-hold", String(END_HOLD)), true),
    keyMinGap: positive(text(args, "key-min-gap", String(KEY_MIN_GAP)), true),
    scale: positive(text(args, "scale", "1"))
  };
}
var descriptions = {
  probe: "print stream facts as JSON",
  convert: "re-encode to H.264 with faststart; near-identical frames become exact repeats",
  trim: "cut the middle of long frozen stretches",
  verify: "list freezes longer than max-hold + 0.1 s",
  frames: "extract one PNG per time",
  sheet: "contact sheet over a time range",
  sound: "add click and typing sounds from the page event log",
  make: "convert, trim, sound and QA frames in one go",
  serve: "serve the installed scripts read-only"
};
var optionHelp = {
  fps: "positive output frame rate (convert/trim: input rate, at most 60; sheet: 4; make: an integer from 30 to 60, default 30)",
  crf: "H.264 quality 0..51 (default: 0, lossless)",
  "max-hold": "positive hold in seconds (default: 2.5)",
  noise: "number with optional dB suffix (default: -90dB)",
  passes: "positive pass count (default: 3)",
  events: "saved window.__demoEvents JSON",
  "head-keep": "seconds before intro (default: 0.5)",
  "end-hold": "seconds after end event (default: 3.5)",
  scale: "recorded frame scale, frame height over screen height: 1 for fullhd (default), 2 for 4k, tablet, tablet-landscape and mobile",
  quality: "make: standard (CRF 30, default), high (CRF 20) or lossless (CRF 0)",
  at: "one or more nonnegative frame times",
  out: "output path or directory",
  start: "nonnegative range start",
  end: "positive range end",
  cols: "positive sheet columns (default: 4)",
  width: "positive sheet frame width (default: 480)",
  report: "trim report (default: TRIMMED.trim.json)",
  "click-gain": "nonnegative click gain (default: 1.0)",
  "key-gain": "nonnegative key gain (default: 1.0)",
  "key-min-gap": "nonnegative key gap seconds (default: 0.06)",
  bitrate: "AAC bitrate (default: 128k)",
  "dry-run": "print placement report without writing",
  host: "listen host (default: 127.0.0.1)",
  port: "listen port (default: 8765)",
  timeout: "positive server lifetime in seconds (default: 3600)"
};
function helpText(selected) {
  if (selected === void 0)
    return [
      "Usage: trim.mjs COMMAND [options]",
      "Probe, convert, trim and inspect screencast videos.",
      "",
      ...Object.entries(descriptions).map(
        ([name, description]) => `  ${name.padEnd(10)} ${description}`
      ),
      "",
      "Use COMMAND --help for its arguments."
    ].join("\n");
  const positional = selected === "serve" ? "" : selected === "sound" ? " INPUT TRIMMED OUTPUT" : selected === "convert" || selected === "trim" ? " INPUT OUTPUT" : " INPUT";
  return [
    `Usage: trim.mjs ${selected}${positional} [options]`,
    descriptions[selected],
    "",
    "  --help        show this help",
    ...specifications[selected].map(
      (name) => `  --${name.padEnd(12)} ${optionHelp[name] ?? ""}`
    )
  ].join("\n");
}

// skill/media-node/src/paths.ts
import { realpath, stat } from "node:fs/promises";
import path from "node:path";
var { resolve } = path;
async function physical(path8) {
  try {
    return await realpath(path8);
  } catch {
    return resolve(path8);
  }
}
async function sameFile(a, b) {
  return await physical(a) === await physical(b);
}
async function requireFile(path8) {
  let present;
  try {
    present = (await stat(path8)).isFile();
  } catch {
    present = false;
  }
  if (!present) throw new UsageError(`input file not found: ${path8}`);
}

// skill/media-node/src/json-input.ts
function materialize(value) {
  if (value instanceof Map) {
    const output = {};
    for (const [key, item] of value) {
      if (typeof key !== "string")
        throw new TypeError("invalid JSON object key");
      Object.defineProperty(output, key, {
        value: materialize(item),
        enumerable: true,
        writable: false,
        configurable: false
      });
    }
    return output;
  }
  if (Array.isArray(value)) {
    const items = value;
    return items.map(materialize);
  }
  return value;
}
function isMediaData(value) {
  if (value === null || typeof value === "boolean" || typeof value === "string" || isNumberToken(value))
    return true;
  if (Array.isArray(value)) {
    for (const item of value) if (!isMediaData(item)) return false;
    return true;
  }
  if (isRecord(value)) {
    for (const item of Object.values(value))
      if (!isMediaData(item)) return false;
    return true;
  }
  return false;
}
function pythonTruthy(value) {
  if (value === null) return false;
  if (typeof value === "boolean") return value;
  if (typeof value === "string") return value.length !== 0;
  if (isNumberToken(value)) return value.value !== 0n && value.value !== 0;
  return (Array.isArray(value) ? value.length : Object.keys(value).length) !== 0;
}

// skill/media-node/src/probe.ts
import { stat as stat2 } from "node:fs/promises";

// skill/media-node/src/atoms.ts
import { open } from "node:fs/promises";
async function readTopLevelAtoms(reader, options = {}) {
  const atoms = [];
  let pos = 0n;
  while (pos + 8n <= reader.size) {
    options.checkpoint?.();
    const header = await reader.read(pos, 8);
    if (header.length < 8) break;
    const view = new DataView(
      header.buffer,
      header.byteOffset,
      header.byteLength
    );
    let size = BigInt(view.getUint32(0));
    const kind = String.fromCodePoint(...header.subarray(4, 8));
    if (size === 1n) {
      options.checkpoint?.();
      const ext = await reader.read(pos + 8n, 8);
      if (ext.length < 8) break;
      size = new DataView(
        ext.buffer,
        ext.byteOffset,
        ext.byteLength
      ).getBigUint64(0);
    } else if (size === 0n) size = reader.size - pos;
    if (size < 8n) break;
    atoms.push([kind, pos, size]);
    options.checkpoint?.();
    pos += size;
  }
  return atoms;
}
function faststartFromAtoms(atoms) {
  const moov = atoms.find(([kind]) => kind === "moov");
  const mdat = atoms.find(([kind]) => kind === "mdat");
  return moov !== void 0 && (mdat === void 0 || moov[1] < mdat[1]);
}
async function isFaststart(path8) {
  const file = await open(path8, "r");
  try {
    const stat5 = await file.stat({ bigint: true });
    return faststartFromAtoms(
      await readTopLevelAtoms({
        size: stat5.size,
        async read(offset, length) {
          const block = Buffer.alloc(length);
          const result = await file.read(block, 0, length, offset);
          return block.subarray(0, result.bytesRead);
        }
      })
    );
  } finally {
    await file.close();
  }
}

// skill/media-node/src/os/budget.ts
var Budget = class {
  #used = 0n;
  #peak = 0n;
  #closed = false;
  #maximum;
  get maximum() {
    return this.#maximum;
  }
  constructor(maximum) {
    if (maximum <= 0n) throw new RangeError("budget must be positive");
    this.#maximum = maximum;
    Object.freeze(this);
  }
  get used() {
    return this.#used;
  }
  get peak() {
    return this.#peak;
  }
  reserve(bytes2) {
    if (this.#closed || bytes2 < 0n || this.#used + bytes2 > this.#maximum)
      throw new RangeError("allocation budget exceeded or closed");
    this.#used += bytes2;
    if (this.#used > this.#peak) this.#peak = this.#used;
    return new Lease(bytes2, () => {
      this.#used -= bytes2;
    });
  }
  close() {
    this.#closed = true;
  }
};
var Lease = class {
  constructor(bytes2, release) {
    this.bytes = bytes2;
    this.#release = release;
  }
  bytes;
  #release;
  release() {
    const release = this.#release;
    this.#release = void 0;
    release?.();
  }
};

// skill/media-node/src/os/deadline.ts
import { performance } from "node:perf_hooks";
var Deadline = class _Deadline {
  #at;
  get at() {
    return this.#at;
  }
  constructor(at) {
    if (!Number.isFinite(at))
      throw new RangeError("expected finite monotonic deadline");
    this.#at = at;
    Object.freeze(this);
  }
  static seconds(seconds) {
    return new _Deadline(performance.now() + seconds * 1e3);
  }
  remaining() {
    const left = this.#at - performance.now();
    if (left <= 0) throw new Error("operation deadline expired");
    return left;
  }
};

// skill/media-node/src/os/process.ts
import { performance as performance3 } from "node:perf_hooks";
import { spawn } from "node:child_process";

// skill/media-node/src/os/process-bounded.ts
import { createHash } from "node:crypto";
import { performance as performance2 } from "node:perf_hooks";
function bytes(value) {
  return value instanceof Uint8Array;
}
var BoundedCollector = class {
  constructor(stdoutCap, stderrCap, reserve) {
    this.stdoutCap = stdoutCap;
    this.stderrCap = stderrCap;
    this.reserve = reserve;
  }
  stdoutCap;
  stderrCap;
  reserve;
  #leases = [];
  #out = [];
  #err = [];
  #outHash = createHash("sha256");
  #errHash = createHash("sha256");
  #outCount = 0n;
  #errCount = 0n;
  bootstrap() {
    this.#leases.push(this.reserve(2n * 65536n + 2n * 4096n + 1024n));
  }
  copyInput(input) {
    if (input === void 0) return void 0;
    this.#leases.push(this.reserve(BigInt(input.length)));
    return Uint8Array.from(input);
  }
  accept(value, kind, remaining) {
    if (!bytes(value)) throw new Error("non-byte child stream");
    remaining();
    const count = BigInt(value.length);
    const next = (kind === "stdout" ? this.#outCount : this.#errCount) + count;
    if (next > (kind === "stdout" ? this.stdoutCap : this.stderrCap))
      throw new Error(`bounded ${kind} cap exceeded`);
    this.#leases.push(this.reserve(count * 2n + 64n));
    const copy = Uint8Array.from(value);
    if (kind === "stdout") {
      this.#outCount = next;
      this.#outHash.update(copy);
      this.#out.push(copy);
    } else {
      this.#errCount = next;
      this.#errHash.update(copy);
      this.#err.push(copy);
    }
  }
  result(owned, request, passedFds, started) {
    const outputLease = this.reserve(this.#outCount + this.#errCount);
    const stdout = Buffer.concat(this.#out);
    const stderr = Buffer.concat(this.#err);
    return {
      stdout,
      stderr,
      release() {
        outputLease.release();
      },
      receipt: {
        elapsedMs: performance2.now() - started,
        stderrTail: stderr.subarray(-4096).toString("utf8"),
        argv: request,
        pid: owned.pid,
        exit: owned.exitCode,
        signal: owned.signalCode,
        stdoutBytes: this.#outCount,
        stderrBytes: this.#errCount,
        stdoutSha256: this.#outHash.digest("hex"),
        stderrSha256: this.#errHash.digest("hex"),
        passedFds: [...passedFds],
        waited: true,
        streamsClosed: true
      }
    };
  }
  release() {
    for (const lease of this.#leases) lease.release();
  }
};

// skill/media-node/src/os/process-lifecycle.ts
import { Readable, Writable } from "node:stream";
function destroyStreams(child) {
  for (const value of child.stdio)
    if (value instanceof Readable || value instanceof Writable) value.destroy();
}
async function runProcessLifecycle(options) {
  let failure;
  let timer;
  let killer;
  let child;
  let interrupt;
  let abort;
  let closed;
  const lifecycle = { settled: false };
  try {
    try {
      child = options.launch();
    } catch (error) {
      const cause = error instanceof Error ? error : new Error(String(error));
      throw options.failure?.("spawn", cause) ?? cause;
    }
    const owned = child;
    closed = new Promise((resolve7) => {
      owned.once("error", (error) => {
        failure ??= { origin: "spawn", error };
      });
      owned.once("close", () => {
        lifecycle.settled = true;
        resolve7();
      });
    });
    const fail = (error, origin) => {
      if (failure !== void 0) return;
      failure = { origin, error };
      destroyStreams(owned);
      if (owned.exitCode !== null || owned.signalCode !== null) return;
      owned.kill("SIGTERM");
      killer = setTimeout(() => owned.kill("SIGKILL"), 200);
    };
    if (options.processInterruption) {
      interrupt = () => {
        fail(new Error("operation interrupted"), "interrupted");
      };
      process.on("SIGINT", interrupt);
      process.on("SIGTERM", interrupt);
    }
    if (options.cancellation !== void 0) {
      const signal = options.cancellation;
      abort = () => {
        const reason = signal.reason;
        fail(
          reason instanceof Error ? reason : new Error("operation aborted"),
          "aborted"
        );
      };
      signal.addEventListener("abort", abort, { once: true });
      if (signal.aborted) abort();
    }
    let collector;
    const drains = [];
    const supervise = (pending2) => {
      const observed = async () => {
        try {
          await pending2;
        } catch (error) {
          fail(
            error instanceof Error ? error : new Error(String(error)),
            "stream"
          );
        }
      };
      drains.push(observed());
    };
    try {
      timer = setTimeout(() => {
        fail(new Error("operation deadline expired"), "deadline");
      }, options.remaining());
    } catch (error) {
      fail(
        error instanceof Error ? error : new Error(String(error)),
        "deadline"
      );
    }
    try {
      collector = options.collect(
        owned,
        (error) => {
          fail(error, "stream");
        },
        () => failure !== void 0,
        supervise
      );
    } catch (error) {
      fail(error instanceof Error ? error : new Error(String(error)), "stream");
    }
    await closed;
    const pending = [...drains, ...collector?.pending ?? []];
    if (pending.length > 0) await Promise.allSettled(pending);
    if (failure === void 0) {
      try {
        options.remaining();
      } catch (error) {
        fail(
          error instanceof Error ? error : new Error(String(error)),
          "deadline"
        );
      }
    }
    if (failure !== void 0)
      throw options.failure?.(failure.origin, failure.error) ?? failure.error;
    if (collector === void 0) throw new Error("missing child collector");
    try {
      return collector.result();
    } catch (error) {
      const cause = error instanceof Error ? error : new Error(String(error));
      throw options.failure?.("stream", cause) ?? cause;
    }
  } finally {
    if (abort !== void 0)
      options.cancellation?.removeEventListener("abort", abort);
    if (interrupt !== void 0) {
      process.removeListener("SIGINT", interrupt);
      process.removeListener("SIGTERM", interrupt);
    }
    if (timer !== void 0) clearTimeout(timer);
    if (killer !== void 0) clearTimeout(killer);
    if (child !== void 0 && !lifecycle.settled && closed !== void 0) {
      destroyStreams(child);
      child.kill("SIGTERM");
      const pending = child;
      const cleanupTimer = setTimeout(() => pending.kill("SIGKILL"), 200);
      try {
        await closed;
      } finally {
        clearTimeout(cleanupTimer);
      }
    }
    if (child !== void 0) destroyStreams(child);
  }
}

// skill/media-node/src/os/process.ts
async function runChild(argv, options) {
  const started = performance3.now();
  const request = [...argv];
  const deadline = options.deadline, stdoutCap = options.stdoutCap, stderrCap = options.stderrCap, budget = options.budget, passedFds = [...options.passedFds ?? []];
  if (stdoutCap < 0n || stderrCap < 0n)
    throw new RangeError("negative stream cap");
  const executable = request[0];
  if (executable === void 0) throw new Error("empty child argv");
  const remaining = () => Deadline.prototype.remaining.call(deadline);
  const reserve = (bytes2) => Budget.prototype.reserve.call(budget, bytes2);
  remaining();
  const collector = new BoundedCollector(stdoutCap, stderrCap, reserve);
  const stdio = ["pipe", "pipe", "pipe", ...passedFds];
  try {
    collector.bootstrap();
    const input = options.stdin;
    const payload = collector.copyInput(input);
    return await runProcessLifecycle({
      launch: () => spawn(executable, request.slice(1), {
        stdio,
        env: options.environment ?? process.env,
        ...options.cwd === void 0 ? {} : { cwd: options.cwd },
        shell: false
      }),
      remaining,
      processInterruption: true,
      collect(owned, fail, failed) {
        const drain = (value, kind) => {
          if (failed()) return;
          try {
            collector.accept(value, kind, remaining);
          } catch (error) {
            fail(error instanceof Error ? error : new Error(String(error)));
          }
        };
        owned.stdout?.on("data", (value) => {
          drain(value, "stdout");
        });
        owned.stderr?.on("data", (value) => {
          drain(value, "stderr");
        });
        owned.stdin?.on("error", fail);
        if (payload === void 0) owned.stdin?.end();
        else owned.stdin?.end(payload);
        return {
          pending: [],
          result: () => collector.result(owned, request, passedFds, started)
        };
      }
    });
  } finally {
    collector.release();
  }
}

// skill/media-node/src/run.ts
function environment() {
  return { ...process.env, LC_ALL: "C" };
}
async function run(argv, timeout) {
  const executable = argv[0] ?? "";
  try {
    const result = await runChild(argv, {
      deadline: Deadline.seconds(timeout),
      stdoutCap: 64n * 1024n * 1024n,
      stderrCap: 64n * 1024n * 1024n,
      budget: new Budget(512n * 1024n * 1024n),
      environment: environment()
    });
    let stdout, stderr;
    try {
      stdout = Buffer.from(result.stdout).toString("utf8");
      stderr = Buffer.from(result.stderr).toString("utf8");
    } finally {
      result.release();
    }
    if (result.receipt.exit !== 0)
      throw new FfmpegError(
        `${executable} exited ${String(result.receipt.exit)}:
${stderr.trim().split(/\r?\n/).slice(-10).join("\n")}`
      );
    return [stdout, stderr];
  } catch (error) {
    if (error instanceof FfmpegError) throw error;
    const detail = message(error);
    if (detail.includes("ENOENT"))
      throw new FfmpegError(`${executable} not found on PATH`);
    if (detail.includes("deadline"))
      throw new FfmpegError(
        `${executable} timed out after ${String(timeout)} s`
      );
    throw new FfmpegError(`${executable}: ${detail}`);
  }
}

// skill/media-node/src/probe.ts
function rateToNumber(rate) {
  try {
    if (typeof rate === "string") return round(fractionRate(rate), 3);
    const value = isNumberToken(rate) ? Number(rate.value) : typeof rate === "boolean" ? Number(rate) : rate;
    return typeof value === "number" && Number.isFinite(value) ? round(value, 3) : null;
  } catch {
    return null;
  }
}
function text2(value) {
  return typeof value === "string" ? value : null;
}
function numeric(value) {
  if (isRecord(value) && value["kind"] === "integer" && typeof value["value"] === "bigint")
    return Number(value["value"]);
  return isRecord(value) && value["kind"] === "float" && typeof value["value"] === "number" ? value["value"] : null;
}
function durationNumber(value) {
  if (typeof value !== "string" && typeof value !== "number") return null;
  try {
    return typeof value === "number" ? Number.isFinite(value) ? value : null : finiteFloat(value);
  } catch {
    return null;
  }
}
async function probe(path8, options = {}) {
  const [stdout] = await (options.runner ?? run)(
    [
      "ffprobe",
      "-v",
      "error",
      "-select_streams",
      "v:0",
      "-show_entries",
      "stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,duration:format=duration",
      "-of",
      "json",
      path8
    ],
    PROBE_TIMEOUT
  );
  const parsed = parseJson(stdout);
  if (!parsed.ok) throw new FfmpegError(`ffprobe printed no JSON for ${path8}`);
  const data = materialize(parsed.value);
  if (!isRecord(data))
    throw new FfmpegError(`ffprobe printed no JSON for ${path8}`);
  const streams = data["streams"];
  if (!Array.isArray(streams) || streams.length === 0)
    throw new FfmpegError(`no video stream in ${path8}`);
  const stream = streams[0];
  if (!isRecord(stream))
    throw new FfmpegError(`invalid video stream in ${path8}`);
  const format = data["format"];
  const duration = durationNumber(isRecord(format) ? format["duration"] : void 0) ?? durationNumber(stream["duration"]);
  if (duration === null)
    throw new FfmpegError(`cannot determine the duration of ${path8}`);
  let faststart;
  if (options.reader === void 0) faststart = await isFaststart(path8);
  else {
    const atoms = await readTopLevelAtoms(options.reader);
    options.observeAtoms?.(atoms);
    faststart = faststartFromAtoms(atoms);
  }
  return {
    codec: text2(stream["codec_name"]),
    profile: text2(stream["profile"]),
    pix_fmt: text2(stream["pix_fmt"]),
    width: numeric(stream["width"]),
    height: numeric(stream["height"]),
    fps: rateToNumber(stream["r_frame_rate"]),
    duration: round(duration, 3),
    size: options.reader?.size ?? (await stat2(path8, { bigint: true })).size,
    faststart
  };
}
async function outputFps(path8) {
  const fps = (await probe(path8)).fps;
  return fps === null || fps === 0 || Number.isNaN(fps) ? DEFAULT_FPS : Math.min(fps, MAX_FPS);
}

// skill/media-node/src/encode.ts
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

// skill/media-node/src/trim.ts
import { mkdir, mkdtemp, rename, rm, writeFile } from "node:fs/promises";
import path2 from "node:path";

// skill/media-node/src/events.ts
import { readFile } from "node:fs/promises";
function finite(value) {
  if (!isNumberToken(value)) return null;
  const n = Number(value.value);
  return Number.isFinite(n) ? n : null;
}
function deltaSeconds(a, b) {
  return (a.kind === "integer" && b.kind === "integer" ? Number(a.value - b.value) : Number(a.value) - Number(b.value)) / 1e3;
}
function eventOrder(a, b) {
  if (a.t_ms.kind === "integer" && b.t_ms.kind === "integer")
    return a.t_ms.value < b.t_ms.value ? -1 : a.t_ms.value > b.t_ms.value ? 1 : 0;
  return compare(numberToken(a.t_ms), numberToken(b.t_ms));
}
function decodeGlyph(value, path8, at) {
  if (value === void 0 || value === null) return null;
  if (!isRecord(value))
    throw new UsageError(
      `event ${String(at)} in ${path8} has a glyph that is not an object`
    );
  const x = finite(value["x"]), y = finite(value["y"]), w = finite(value["w"]), h = finite(value["h"]), index = finite(value["index"]);
  if (x === null || y === null || w === null || h === null || index === null)
    throw new UsageError(
      `event ${String(at)} in ${path8} has a glyph with a non-numeric field`
    );
  if (!Number.isInteger(index) || index < 0)
    throw new UsageError(
      `event ${String(at)} in ${path8} has a glyph index that is not a whole count`
    );
  if (w <= 0 || h <= 0)
    throw new UsageError(
      `event ${String(at)} in ${path8} has a glyph cell with no area`
    );
  return { x, y, w, h, index };
}
function decodeEventLog(input, path8) {
  const value = materialize(input);
  if (!isRecord(value) || value["clock"] !== "epoch_ms" || !Array.isArray(value["events"]))
    throw new UsageError(
      `the event log is not {clock: 'epoch_ms', sync, events: [...]}: ${path8}`
    );
  const events = [];
  for (const raw of value["events"]) {
    const candidate = raw;
    if (!isRecord(candidate) || !isNumberToken(candidate["t_ms"]) || finite(candidate["t_ms"]) === null)
      throw new UsageError(
        `event ${String(events.length)} in ${path8} has no numeric t_ms`
      );
    const line = candidate["line"] ?? null;
    if (!isMediaData(line))
      throw new UsageError(
        `event ${String(events.length)} in ${path8} has invalid line data`
      );
    events.push({
      t_ms: candidate["t_ms"],
      kind: typeof candidate["kind"] === "string" ? candidate["kind"] : null,
      line,
      x: finite(candidate["x"]),
      y: finite(candidate["y"]),
      vw: finite(candidate["vw"]),
      vh: finite(candidate["vh"]),
      iw: finite(candidate["iw"]),
      ih: finite(candidate["ih"]),
      dpr: finite(candidate["dpr"]),
      video_t: finite(candidate["video_t"]),
      glyph: decodeGlyph(candidate["glyph"], path8, events.length)
    });
  }
  const sync = value["sync"];
  if (!isRecord(sync) || !("t_ms" in sync))
    throw new SyncMissing(
      "the event log has no sync mark (run intro.js play() at the start of the recording)"
    );
  if (!isNumberToken(sync["t_ms"]) || finite(sync["t_ms"]) === null)
    throw new UsageError(`the sync mark in ${path8} has no numeric t_ms`);
  return { clock: "epoch_ms", sync: { t_ms: sync["t_ms"] }, events };
}
async function loadEventLog(path8) {
  try {
    const bytes2 = await readFile(path8);
    let parsed = parseJson(
      new TextDecoder("utf-8", { fatal: true }).decode(bytes2)
    );
    if (!parsed.ok) throw new UsageError(parsed.error.error);
    if (typeof parsed.value === "string") parsed = parseJson(parsed.value);
    if (!parsed.ok) throw new UsageError(parsed.error.error);
    return decodeEventLog(parsed.value, path8);
  } catch (error) {
    if (error instanceof SyncMissing) throw error;
    throw new UsageError(
      `cannot read the event log ${path8}: ${message(error)}`
    );
  }
}

// skill/media-node/src/sync.ts
function parseMetadata(text3, field) {
  const series = [];
  let time;
  const expression = new RegExp(
    String.raw`lavfi\.signalstats\.${field}=([0-9.eE+-]+)`
  );
  for (const line of text3.split(/\r?\n/)) {
    const pts = /pts_time:(-?[0-9.]+)/.exec(line);
    if (pts !== null) {
      time = Number(pts[1]);
      continue;
    }
    const value = expression.exec(line);
    if (value !== null && time !== void 0) {
      series.push([time, Number(value[1])]);
      time = void 0;
    }
  }
  return series;
}
function parseLuma(text3) {
  return parseMetadata(text3, "YAVG");
}
function parseYdif(text3) {
  return parseMetadata(text3, "YDIF");
}
function findStep(series) {
  let previous;
  for (const [time, value] of series) {
    if (previous !== void 0 && previous - value >= STEP_MIN_DROP && value <= previous * STEP_MAX_RATIO)
      return time;
    previous = value;
  }
  return null;
}
async function lumaSeries(path8, options = {}) {
  const [stdout] = await (options.runner ?? run)(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-v",
      "error",
      "-i",
      path8,
      "-vf",
      "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
      "-f",
      "null",
      "-"
    ],
    FFMPEG_TIMEOUT
  );
  return parseLuma(stdout);
}

// skill/media-node/src/ranges.ts
function num(value) {
  return fixed(value, 3);
}
function longFreezes(freezes, maxHold) {
  return freezes.filter(([s, e]) => e - s > maxHold + HOLD_MARGIN);
}
function cutRanges(freezes, maxHold) {
  return freezes.filter(([s, e]) => e > s + maxHold).map(([s, e]) => [s + maxHold, e]);
}
function mergeRanges(ranges) {
  const sorted = ranges.filter(([a, b]) => b > a).map(([a, b]) => [Number(num(a)), Number(num(b))]).sort(([a, b], [c, d]) => {
    const start = a - c;
    return start === 0 || Number.isNaN(start) ? b - d : start;
  });
  const merged = [];
  for (const [a, b] of sorted) {
    const last = merged.at(-1);
    if (last !== void 0 && a <= last[1])
      merged[merged.length - 1] = [last[0], Math.max(last[1], b)];
    else merged.push([a, b]);
  }
  return merged;
}
function buildSelectExpr(ranges) {
  const terms = mergeRanges(ranges).map(
    ([a, b]) => `gte(t,${num(a)})*lt(t,${num(b)})`
  );
  return terms.length === 0 ? "1" : `not(${terms.join("+")})`;
}
function freezeDicts(freezes) {
  return freezes.map(([s, e]) => ({
    start: Number(num(s)),
    end: Number(num(e)),
    duration: Number(num(e - s))
  }));
}

// skill/media-node/src/freeze.ts
function parseFreezedetect(stderr, duration) {
  const freezes = [];
  let open2;
  for (const line of stderr.split(/\r?\n/)) {
    const start = /lavfi\.freezedetect\.freeze_start:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)/.exec(
      line
    );
    if (start !== null) {
      if (open2 !== void 0) freezes.push([open2, duration]);
      open2 = Number(start[1]);
      continue;
    }
    const end = /lavfi\.freezedetect\.freeze_end:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)/.exec(
      line
    );
    if (end !== null && open2 !== void 0) {
      freezes.push([open2, Number(end[1])]);
      open2 = void 0;
    }
  }
  if (open2 !== void 0) freezes.push([open2, duration]);
  return freezes;
}
async function detectFreezes(path8, maxHold, noise, duration) {
  const [, stderr] = await run(
    [
      "ffmpeg",
      "-hide_banner",
      "-nostdin",
      "-i",
      path8,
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

// skill/media-node/src/event-placement.ts
function cutFrames(cut, inputFrames, fps) {
  return Math.min(Math.ceil(cut.end * fps), inputFrames) - Math.ceil(cut.start * fps);
}
function mapThrough(time, passes, fps) {
  let t = time;
  for (const pass of passes) {
    const inputFrames = Math.round(pass.input_duration * fps);
    let removed = 0;
    for (const cut of [...pass.cuts].toSorted((a, b) => {
      const start = a.start - b.start;
      return start === 0 || Number.isNaN(start) ? a.end - b.end : start;
    })) {
      if (t < cut.start) break;
      if (t < cut.end) return null;
      removed += cutFrames(cut, inputFrames, fps);
    }
    t -= removed / fps;
  }
  return t;
}
function placeEvents(log, step, passes, duration, keyMinGap, fps, options = {}) {
  const counts = {
    in_cut: 0,
    out_of_range: 0,
    key_gap: 0,
    ignored: 0
  };
  const placed = [];
  let lastKey;
  for (const [eventIndex, ev] of log.events.map((event, index) => [index, event]).toSorted((a, b) => eventOrder(a[1], b[1]))) {
    options.checkpoint?.();
    if (ev.kind !== "key" && ev.kind !== "click") {
      counts.ignored++;
      continue;
    }
    const source = ev.video_t ?? step + deltaSeconds(ev.t_ms, log.sync.t_ms);
    const t = mapThrough(source, passes, fps);
    if (t === null) {
      counts.in_cut++;
      continue;
    }
    if (t < 0 || t >= duration) {
      counts.out_of_range++;
      continue;
    }
    if (ev.kind === "key") {
      if (lastKey !== void 0 && t - lastKey < keyMinGap) {
        counts.key_gap++;
        continue;
      }
      lastKey = t;
    }
    placed.push({ t, kind: ev.kind, line: ev.kind === "key" ? ev.line : null });
    options.eventIndices?.push(eventIndex);
  }
  return [placed, counts];
}
function clickWindows(log, step) {
  const windows = [];
  let arrive;
  for (const ev of [...log.events].toSorted(eventOrder)) {
    const t = step + deltaSeconds(ev.t_ms, log.sync.t_ms);
    if (ev.kind === "arrive") arrive = t;
    else if (ev.kind === "click") {
      if (arrive !== void 0 && t - CLICK_TAIL - (arrive + CLICK_LEAD) >= CLICK_MIN_CUT)
        windows.push([arrive + CLICK_LEAD, t - CLICK_TAIL]);
      arrive = void 0;
    }
  }
  return windows;
}
function headCut(step, keep) {
  const end = step - keep;
  return end >= CLICK_MIN_CUT ? [[0, end]] : [];
}
function endCut(log, step, hold, duration) {
  const last = [...log.events].toSorted(eventOrder).filter((e) => e.kind === "end").at(-1);
  if (last === void 0) return [];
  const start = step + deltaSeconds(last.t_ms, log.sync.t_ms) + hold;
  return duration - start >= CLICK_MIN_CUT ? [[start, duration]] : [];
}
function stillParts(windows, freezes, minimum) {
  const result = [];
  for (const [a, b] of windows)
    for (const [s, e] of freezes) {
      const lo = Math.max(a, s), hi = Math.min(b, e);
      if (hi - lo >= minimum) result.push([lo, hi]);
    }
  return result;
}
function endTime(log, step, passes, fps) {
  const end = [...log.events].toSorted(eventOrder).filter((e) => e.kind === "end").at(-1);
  return end === void 0 ? null : mapThrough(step + deltaSeconds(end.t_ms, log.sync.t_ms), passes, fps);
}

// skill/media-node/src/json-output.ts
function jsonText(value, indent = 2) {
  function quote(text3) {
    return JSON.stringify(text3).replaceAll(
      /[\u0080-\uFFFF]/g,
      (char) => String.raw`\u${(char.codePointAt(0) ?? 0).toString(16).padStart(4, "0")}`
    );
  }
  const floatFields = /* @__PURE__ */ new Set([
    "fps",
    "duration",
    "max_hold",
    "input_duration",
    "output_duration",
    "start",
    "end",
    "t",
    "video_t",
    "sync_video_t",
    "pred",
    "onset"
  ]);
  function encode2(item, depth, floating = false) {
    if (item === null) return "null";
    if (typeof item === "boolean") return String(item);
    if (typeof item === "string") return quote(item);
    if (typeof item === "bigint") return item.toString();
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError("nonfinite JSON output");
      if (floating || !Number.isInteger(item)) {
        const formatted = formatFloat(item);
        if (!formatted.ok) throw new TypeError(formatted.error);
        return formatted.value;
      }
      return JSON.stringify(item);
    }
    if (isNumberToken(item)) {
      const formatted = formatNumberToken(item);
      if (!formatted.ok) throw new TypeError(formatted.error);
      return formatted.value;
    }
    const pad = " ".repeat(indent * (depth + 1)), close = " ".repeat(indent * depth);
    if (Array.isArray(item)) {
      const entries = item;
      return entries.length === 0 ? "[]" : `[
${entries.map((x) => pad + encode2(x, depth + 1)).join(",\n")}
${close}]`;
    }
    if (isRecord(item)) {
      const entries = Object.entries(item);
      return entries.length === 0 ? "{}" : `{
${entries.map(([key, x]) => `${pad}${quote(key)}: ${encode2(x, depth + 1, floatFields.has(key) || key === "value" && item["name"] === "end_card_s")}`).join(",\n")}
${close}}`;
    }
    throw new TypeError("unsupported JSON output");
  }
  return encode2(value, 0);
}

// skill/media-node/src/trim.ts
var { dirname, resolve: resolve2, join } = path2;
function cuts(ranges) {
  return ranges.map(([start, end]) => ({ start, end }));
}
async function eventCuts(src, path8, noise, duration, keep, hold) {
  const log = await loadEventLog(path8);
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
  const outDir = dirname(resolve2(dst));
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

// skill/media-node/src/frames.ts
import { mkdir as mkdir2, stat as stat3 } from "node:fs/promises";
import path3 from "node:path";
var { dirname: dirname2, resolve: resolve3, join: join2 } = path3;
function frameName(index, t) {
  return `frame-${String(index).padStart(2, "0")}-t${general(t)}.png`;
}
async function exists(path8) {
  try {
    return (await stat3(path8)).isFile();
  } catch {
    return false;
  }
}
async function extractFrames(src, times, outDir) {
  await mkdir2(outDir, { recursive: true });
  const paths = [];
  for (const t of times) {
    const dst = join2(outDir, frameName(paths.length + 1, t));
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
  await mkdir2(dirname2(resolve3(out)), { recursive: true });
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

// skill/media-node/src/sound.ts
import { readFile as readFile3, writeFile as writeFile3, mkdir as mkdir3, mkdtemp as mkdtemp2, rm as rm2 } from "node:fs/promises";
import path4 from "node:path";

// skill/media-node/src/viewport.ts
function videoViewport(vw, vh, iw, ih, width, height) {
  if (iw === null || ih === null || !Number.isFinite(iw) || !Number.isFinite(ih) || !(iw > 0) || !(ih > 0))
    return [vw, vh];
  const frame = width / height;
  const layout = Math.abs(Math.log(iw / ih / frame));
  const client = Math.abs(Math.log(vw / vh / frame));
  return layout <= client ? [iw, ih] : [vw, vh];
}

// skill/media-node/src/ripple.ts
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
      const [vw, vh] = videoViewport(
        ev.vw,
        ev.vh,
        ev.iw,
        ev.ih,
        info.width,
        info.height
      );
      const onset = pred + SNAP_TAIL > origin ? await rippleOnset(
        src,
        pred,
        snapBox(ev.x, ev.y, vw, vh, info.width, info.height),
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

// skill/media-node/src/key-glyph.ts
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
      const [vw, vh] = videoViewport(
        ev.vw,
        ev.vh,
        ev.iw,
        ev.ih,
        info.width,
        info.height
      );
      const onset = pred + KEY_SNAP_TAIL > origin ? await glyphOnset(
        src,
        pred,
        glyphBox(cell, vw, vh, info.width, info.height),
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

// skill/media-node/src/random.ts
var PythonRandom = class {
  #state = new Uint32Array(624);
  #index = 624;
  #get(i) {
    const x = this.#state[i];
    if (x === void 0) throw new RangeError("MT state index");
    return x;
  }
  constructor(seed) {
    const key = [];
    let n = seed < 0n ? -seed : seed;
    do {
      key.push(Number(n & 0xffffffffn));
      n >>= 32n;
    } while (n !== 0n);
    this.#state[0] = 19650218;
    for (let i2 = 1; i2 < 624; i2++) {
      const previous = this.#get(i2 - 1);
      this.#state[i2] = Math.imul(1812433253, previous ^ previous >>> 30) + i2 >>> 0;
    }
    let i = 1, j = 0;
    for (let k = Math.max(624, key.length); k > 0; k--) {
      const prev = this.#get(i - 1);
      const item = key[j];
      if (item === void 0) throw new RangeError("MT seed index");
      this.#state[i] = (this.#get(i) ^ Math.imul(prev ^ prev >>> 30, 1664525)) + item + j >>> 0;
      i++;
      j++;
      if (i >= 624) {
        this.#state[0] = this.#get(623);
        i = 1;
      }
      if (j >= key.length) j = 0;
    }
    for (let k = 623; k > 0; k--) {
      const prev = this.#get(i - 1);
      this.#state[i] = (this.#get(i) ^ Math.imul(prev ^ prev >>> 30, 1566083941)) - i >>> 0;
      i++;
      if (i >= 624) {
        this.#state[0] = this.#get(623);
        i = 1;
      }
    }
    this.#state[0] = 2147483648;
  }
  uint32() {
    if (this.#index >= 624) {
      for (let i = 0; i < 624; i++) {
        const y2 = this.#get(i) & 2147483648 | this.#get((i + 1) % 624) & 2147483647;
        this.#state[i] = (this.#get((i + 397) % 624) ^ y2 >>> 1 ^ ((y2 & 1) === 0 ? 0 : 2567483615)) >>> 0;
      }
      this.#index = 0;
    }
    let y = this.#get(this.#index++);
    y ^= y >>> 11;
    y ^= y << 7 & 2636928640;
    y ^= y << 15 & 4022730752;
    y ^= y >>> 18;
    return y >>> 0;
  }
  random() {
    const a = this.uint32() >>> 5;
    const b = this.uint32() >>> 6;
    return (a * 67108864 + b) * (1 / 9007199254740992);
  }
  uniform(a, b) {
    return a + (b - a) * this.random();
  }
};

// skill/media-node/src/voices.ts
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

// skill/media-node/src/pcm.ts
import { readFile as readFile2, writeFile as writeFile2 } from "node:fs/promises";
function decodeWav(raw, path8 = "WAV") {
  const bytes2 = Buffer.from(raw);
  if (bytes2.toString("ascii", 0, 4) !== "RIFF" || bytes2.toString("ascii", 8, 12) !== "WAVE")
    throw new FfmpegError(`unexpected sample format in ${path8}`);
  let format = false;
  let payload;
  for (let at = 12; at + 8 <= bytes2.length; ) {
    const kind = bytes2.toString("ascii", at, at + 4);
    const size = bytes2.readUInt32LE(at + 4);
    const end = at + 8 + size;
    if (end > bytes2.length)
      throw new FfmpegError(`unexpected sample format in ${path8}`);
    if (kind === "fmt ") {
      format = size >= 16 && bytes2.readUInt16LE(at + 8) === 1 && bytes2.readUInt16LE(at + 10) === 1 && bytes2.readUInt32LE(at + 12) === SAMPLE_RATE && bytes2.readUInt16LE(at + 22) === 16;
    }
    if (kind === "data") payload = bytes2.subarray(at + 8, end);
    at = end + size % 2;
  }
  if (!format || payload === void 0 || payload.length % 2 !== 0)
    throw new FfmpegError(`unexpected sample format in ${path8}`);
  const samples = new Int16Array(payload.length / 2);
  for (let i = 0; i < samples.length; i++)
    samples[i] = payload.readInt16LE(i * 2);
  return samples;
}
async function readWav(path8) {
  return decodeWav(await readFile2(path8), path8);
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
async function writeTrack(path8, placed, duration, samples, gains) {
  await writeFile2(path8, encodeWav(mixTrack(placed, duration, samples, gains)));
}

// skill/media-node/src/sound.ts
var { dirname: dirname3, resolve: resolve4, join: join3 } = path4;
async function loadPasses(path8) {
  try {
    const parsed = parseJson(await readFile3(path8));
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
      const cuts2 = [];
      for (const entry of pass["cuts"]) {
        const cut = entry;
        if (!isRecord(cut)) throw new Error("invalid cut");
        const start = finite(cut["start"]), end = finite(cut["end"]);
        if (start === null || end === null)
          throw new Error("invalid cut scalars");
        cuts2.push({ start, end });
      }
      result.push({ input_duration: input, cuts: cuts2 });
    }
    return result;
  } catch (error) {
    throw new UsageError(
      `cannot read the trim report ${path8}: ${message(error)}`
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
  const info = await probe(trimmed);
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
    t: round(ev.t, 3),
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
  const outDir = dirname3(resolve4(out));
  await mkdir3(outDir, { recursive: true });
  const tmp = await mkdtemp2(join3(outDir, ".sound-"));
  try {
    const clickPath = join3(tmp, "click.wav");
    await synthSound("click", clickPath);
    const track = join3(tmp, "track.wav");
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
    await run(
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
      FFMPEG_TIMEOUT
    );
  } finally {
    await rm2(tmp, { recursive: true, force: true });
  }
  await writeFile3(`${out}.sound.json`, jsonText(report) + "\n");
  return report;
}

// skill/media-node/src/make.ts
import { mkdir as mkdir4, writeFile as writeFile4 } from "node:fs/promises";
import path5 from "node:path";

// skill/media-node/src/qa.ts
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

// skill/media-node/src/make.ts
var { join: join4 } = path5;
async function makeVideo(raw, events, outDir, maxHold, noise, passes, headKeep, endHold, scale, fps, quality2) {
  await mkdir4(outDir, { recursive: true });
  const h264 = join4(outDir, "rec-h264.mp4"), trimmed = join4(outDir, "rec-trim.mp4"), final = join4(outDir, "rec-final.mp4"), qaDir = join4(outDir, "qa");
  const crf = QUALITY_CRF[quality2];
  await encode(raw, h264, fps, CONVERT_CRF, null, true);
  const trim = await trimVideo(h264, trimmed, maxHold, noise, passes, {
    fps,
    crf,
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
  const log = await loadEventLog(events);
  const end = endTime(log, sound.sync.video_t, trim.passes, fps);
  const moments = qaMoments(sound, end, info.duration), sheet = join4(qaDir, "sheet.png");
  await makeSheet(final, 0, info.duration, sheet, 1, 6, 480);
  const paths = await extractFrames(
    final,
    moments.map(([, t]) => t),
    qaDir
  );
  const endCard = end === null ? null : round(info.duration - end, 3);
  const viewportHeight = log.events.find((e) => e.ih !== null && e.ih > 0)?.ih ?? log.events.find((e) => e.vh !== null && e.vh > 0)?.vh ?? null;
  const recordedScale = viewportHeight === null || info.height === null ? null : round(info.height / viewportHeight, 3);
  const screens = [];
  for (const e of log.events)
    if (e.iw !== null && e.ih !== null && e.dpr !== null && e.iw > 0 && e.ih > 0 && e.dpr > 0) {
      const screen = `${String(e.iw)}x${String(e.ih)}@${String(e.dpr)}`;
      if (!screens.includes(screen)) screens.push(screen);
    }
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
    },
    {
      name: "record_scale",
      ok: recordedScale === null || Math.abs(recordedScale - scale) <= 0.02 * scale,
      value: recordedScale
    },
    { name: "screen_stable", ok: screens.length <= 1, value: screens }
  ];
  const frames = moments.map(([label, t], i) => ({
    label,
    t,
    path: paths[i] ?? ""
  }));
  const summary = {
    raw,
    events,
    encoding: { fps, quality: quality2, crf },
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
  await writeFile4(join4(outDir, "make.json"), jsonText(summary) + "\n");
  return summary;
}

// skill/media-node/src/compare-text.ts
function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

// skill/media-node/src/serve.ts
import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { stat as stat4, readdir } from "node:fs/promises";
import path6 from "node:path";
var { resolve: resolve5, join: join5, extname } = path6;
function status(response, code, body = "") {
  response.writeHead(code, { "Content-Length": Buffer.byteLength(body) });
  response.end(body);
}
async function makeServer(root, host, port) {
  const server = createServer((request, response) => {
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Access-Control-Allow-Private-Network", "true");
    response.setHeader("Cache-Control", "no-store");
    if (request.method === "OPTIONS") {
      response.setHeader("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS");
      response.setHeader("Access-Control-Allow-Headers", "*");
      status(response, 204);
      return;
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.setHeader("Allow", "GET, HEAD, OPTIONS");
      status(response, 405);
      return;
    }
    void (async () => {
      let parts;
      try {
        parts = decodeURIComponent(
          (request.url ?? "/").split(/[?#]/, 1)[0] ?? "/"
        ).split("/").filter((x) => x !== "" && x !== "." && x !== "..");
      } catch {
        status(response, 400);
        return;
      }
      let path8 = join5(resolve5(root), ...parts);
      let info = await stat4(path8).catch(() => null);
      if (info === null) {
        status(response, 404);
        return;
      }
      if (info.isDirectory()) {
        if (!(request.url ?? "").endsWith("/")) {
          response.setHeader("Location", (request.url ?? "/") + "/");
          status(response, 301);
          return;
        }
        const index = join5(path8, "index.html");
        const candidate = await stat4(index).catch(() => null);
        if (candidate?.isFile() === true) {
          path8 = index;
          info = candidate;
        } else {
          const names = await readdir(path8);
          const body = `<!DOCTYPE HTML>
<html><body><ul>${names.toSorted(compareText).map(
            (name) => `<li><a href="${encodeURIComponent(name)}">${name.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</a></li>`
          ).join("")}</ul></body></html>
`;
          response.setHeader("Content-Type", "text/html; charset=utf-8");
          status(response, 200, request.method === "HEAD" ? "" : body);
          return;
        }
      }
      const extension = extname(path8);
      response.setHeader(
        "Content-Type",
        extension === ".js" || extension === ".mjs" ? "text/javascript; charset=utf-8" : extension === ".json" ? "application/json" : extension === ".html" ? "text/html" : extension === ".css" ? "text/css" : "application/octet-stream"
      );
      response.setHeader("Content-Length", info.size);
      if (request.method === "HEAD") {
        response.writeHead(200);
        response.end();
        return;
      }
      const file = createReadStream(path8);
      file.once("error", () => {
        if (response.headersSent) {
          response.destroy();
        } else {
          status(response, 404);
        }
      });
      response.once("close", () => file.destroy());
      file.pipe(response);
    })().catch(() => {
      if (response.headersSent) {
        response.destroy();
      } else {
        status(response, 500);
      }
    });
  });
  await new Promise((resolveReady, reject) => {
    server.once("error", reject);
    server.listen(port, host, () => {
      server.removeListener("error", reject);
      resolveReady();
    });
  }).catch((error) => {
    throw new UsageError(
      `cannot listen on ${host}:${String(port)}: ${message(error)}`
    );
  });
  const address = server.address();
  if (address === null || typeof address === "string")
    throw new UsageError("server address unavailable");
  return {
    server,
    port: address.port,
    close: () => new Promise((resolveClosed, reject) => {
      server.close((error) => {
        if (error === void 0) resolveClosed();
        else reject(error);
      });
      server.closeAllConnections();
    })
  };
}
async function serve(root, host, port, timeout, print = console.log) {
  const bound = await makeServer(root, host, port);
  try {
    print(
      JSON.stringify({
        serving: `http://${host}:${String(bound.port)}/`,
        root: resolve5(root),
        timeout
      })
    );
    await new Promise(
      (resolveTimeout) => setTimeout(resolveTimeout, timeout * 1e3)
    );
  } finally {
    await bound.close();
  }
  return 0;
}

// skill/media-node/src/cli.ts
var { dirname: dirname4, resolve: resolve6, join: join6 } = path7;
async function main(argv, scriptRoot) {
  try {
    if (argv.length === 1 && (argv[0] === "--help" || argv[0] === "-h")) {
      console.log(helpText());
      return 0;
    }
    const args = parseArguments(argv);
    if (args.help) {
      console.log(helpText(args.command));
      return 0;
    }
    if (args.command === "serve")
      return await serve(
        scriptRoot,
        text(args, "host", "127.0.0.1"),
        integer(text(args, "port", "8765"), 1, 65535),
        positive(text(args, "timeout", "3600"))
      );
    const input = args.positional[0];
    if (input === void 0) throw new UsageError("input is required");
    await requireFile(input);
    if (args.command === "probe") {
      console.log(jsonText(await probe(input)));
      return 0;
    }
    const output = args.positional[1];
    const options = defaults(args);
    if (args.command === "convert" || args.command === "trim") {
      if (output === void 0) throw new UsageError("output is required");
      if (await sameFile(input, output))
        throw new UsageError("output must differ from input");
      const rate = optional(args, "fps");
      const fps = rate === void 0 ? void 0 : positive(rate);
      if (args.command === "convert") {
        await mkdir5(dirname4(resolve6(output)), { recursive: true });
        await encode(
          input,
          output,
          fps ?? await outputFps(input),
          integer(text(args, "crf", String(CONVERT_CRF)), 0, 51),
          null,
          true
        );
        return 0;
      }
      const events2 = optional(args, "events");
      if (events2 !== void 0) await requireFile(events2);
      const report = await trimVideo(
        input,
        output,
        options.maxHold,
        options.noise,
        options.passes,
        {
          ...fps === void 0 ? {} : { fps },
          ...events2 === void 0 ? {} : { events: events2 },
          headKeep: options.headKeep,
          endHold: options.endHold
        }
      );
      console.log(jsonText(report));
      if (report.remaining_freezes.length > 0)
        console.error(
          `warning: ${String(report.remaining_freezes.length)} freeze(s) longer than max-hold remain after ${String(options.passes)} pass(es)`
        );
      return 0;
    }
    if (args.command === "verify") {
      const duration = (await probe(input)).duration;
      const found = longFreezes(
        await detectFreezes(input, options.maxHold, options.noise, duration),
        options.maxHold
      );
      console.log(
        jsonText({
          max_hold: options.maxHold,
          noise: options.noise,
          freezes: freezeDicts(found)
        })
      );
      return found.length > 0 ? 1 : 0;
    }
    if (args.command === "frames") {
      const times = (args.options.get("at") ?? []).map(
        (t) => positive(t, true)
      );
      for (const path8 of await extractFrames(
        input,
        times,
        text(args, "out", "")
      ))
        console.log(path8);
      return 0;
    }
    if (args.command === "sheet") {
      const start = positive(text(args, "start", ""), true), end = positive(text(args, "end", ""));
      if (end <= start)
        throw new UsageError("--end must be greater than --start");
      const out2 = text(args, "out", "");
      await makeSheet(
        input,
        start,
        end,
        out2,
        positive(text(args, "fps", "4")),
        integer(text(args, "cols", "4"), 1),
        integer(text(args, "width", "480"), 1)
      );
      console.log(out2);
      return 0;
    }
    const events = text(args, "events", "");
    await requireFile(events);
    if (args.command === "sound") {
      const final = args.positional[2];
      if (output === void 0 || final === void 0)
        throw new UsageError("sound requires both inputs and output");
      await requireFile(output);
      const dry = args.options.has("dry-run");
      if (!dry && (await sameFile(input, final) || await sameFile(output, final)))
        throw new UsageError("output must differ from both inputs");
      const report = await addSound(
        input,
        output,
        final,
        events,
        optional(args, "report") ?? null,
        {
          click: positive(text(args, "click-gain", "1"), true),
          key: positive(text(args, "key-gain", "1"), true)
        },
        options.keyMinGap,
        text(args, "bitrate", "128k"),
        dry
      );
      console.log(jsonText(report));
      return 0;
    }
    const out = text(args, "out", "");
    if (await sameFile(input, join6(out, "rec-h264.mp4")))
      throw new UsageError("the raw input must not be --out/rec-h264.mp4");
    const result = await makeVideo(
      input,
      events,
      out,
      options.maxHold,
      options.noise,
      options.passes,
      options.headKeep,
      options.endHold,
      options.scale,
      makeFps(text(args, "fps", String(DEFAULT_FPS))),
      quality(text(args, "quality", "standard"))
    );
    console.log(jsonText(result));
    return result.ok ? 0 : 1;
  } catch (error) {
    if (error instanceof UnhashableLine) {
      console.error(`${error.name}: ${error.message}`);
      return 1;
    }
    if (error instanceof SyncMissing) {
      console.error(`sync error: ${error.message}`);
      return 1;
    }
    if (error instanceof UsageError) {
      console.error(`error: ${error.message}`);
      return 2;
    }
    console.error(
      `ffmpeg error: ${error instanceof FfmpegError ? error.message : message(error)}`
    );
    return 3;
  }
}
if (import.meta.main)
  process.exitCode = await main(
    process.argv.slice(2),
    dirname4(fileURLToPath(import.meta.url))
  );
export {
  main
};
