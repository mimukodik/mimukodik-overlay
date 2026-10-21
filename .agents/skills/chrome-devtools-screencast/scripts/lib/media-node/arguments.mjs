// packages/media-node/src/arguments.ts
import { UsageError } from "./errors.mjs";
import { finiteFloat, decimalInteger } from "./numeric-input.mjs";
import {
  DEFAULT_MAX_HOLD,
  DEFAULT_NOISE,
  HEAD_KEEP,
  END_HOLD,
  KEY_MIN_GAP
} from "./constants.mjs";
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
    "end-hold"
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
    keyMinGap: positive(text(args, "key-min-gap", String(KEY_MIN_GAP)), true)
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
  fps: "positive output frame rate (convert/trim: input rate, at most 60; sheet: 4)",
  crf: "H.264 quality 0..51 (default: 18)",
  "max-hold": "positive hold in seconds (default: 2.5)",
  noise: "number with optional dB suffix (default: -90dB)",
  passes: "positive pass count (default: 3)",
  events: "saved window.__demoEvents JSON",
  "head-keep": "seconds before intro (default: 0.5)",
  "end-hold": "seconds after end event (default: 3.5)",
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
export {
  defaults,
  helpText,
  integer,
  optional,
  parseArguments,
  positive,
  text
};
