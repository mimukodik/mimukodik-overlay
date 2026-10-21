/** Node >=26.10.0. probe/convert/trim/verify/frames/sheet/sound/make/serve.
 * Exit 0 success, 1 findings/sync missing, 2 usage/input, 3 external media IO.
 * FFmpeg and ffprobe are external argv-array processes; no Python runtime.
 */

// packages/media-node/src/cli.ts
import path from "node:path";
import { fileURLToPath } from "node:url";
import { mkdir } from "node:fs/promises";
import {
  parseArguments,
  text,
  optional,
  positive,
  integer,
  defaults,
  helpText
} from "./lib/media-node/arguments.mjs";
import {
  FfmpegError,
  UsageError,
  SyncMissing,
  UnhashableLine,
  message
} from "./lib/media-node/errors.mjs";
import { requireFile, sameFile } from "./lib/media-node/paths.mjs";
import { probe, outputFps } from "./lib/media-node/probe.mjs";
import { encode } from "./lib/media-node/encode.mjs";
import { trimVideo } from "./lib/media-node/trim.mjs";
import { detectFreezes } from "./lib/media-node/freeze.mjs";
import { longFreezes, freezeDicts } from "./lib/media-node/ranges.mjs";
import { extractFrames, makeSheet } from "./lib/media-node/frames.mjs";
import { addSound } from "./lib/media-node/sound.mjs";
import { makeVideo } from "./lib/media-node/make.mjs";
import { serve } from "./lib/media-node/serve.mjs";
import { jsonText } from "./lib/media-node/json-output.mjs";
var { dirname, resolve, join } = path;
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
        await mkdir(dirname(resolve(output)), { recursive: true });
        await encode(
          input,
          output,
          fps ?? await outputFps(input),
          integer(text(args, "crf", "18"), 0, 51),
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
      for (const path2 of await extractFrames(
        input,
        times,
        text(args, "out", "")
      ))
        console.log(path2);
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
    if (await sameFile(input, join(out, "rec-h264.mp4")))
      throw new UsageError("the raw input must not be --out/rec-h264.mp4");
    const result = await makeVideo(
      input,
      events,
      out,
      options.maxHold,
      options.noise,
      options.passes,
      options.headKeep,
      options.endHold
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
    dirname(fileURLToPath(import.meta.url))
  );
export {
  main
};
