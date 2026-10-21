#!/usr/bin/env node

// packages/media-node/test/fixtures/complete-probe-child.ts
import {
  readFileSync,
  fstatSync,
  readSync,
  writeFileSync,
  renameSync
} from "node:fs";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { setTimeout } from "node:timers/promises";
import {
  runOriginalProbeChild,
  OriginalProbeChildFailure
} from "../original-probe-child.mjs";
import { Deadline } from "../os/deadline.mjs";
function record(value) {
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new TypeError("expected fixture record");
  return Object.fromEntries(Object.entries(value));
}
function rows(data, group) {
  const decoded = JSON.parse(
    readFileSync(`${data}/raw-vectors.json`, "utf8")
  );
  const values = record(decoded)[group];
  if (!Array.isArray(values)) throw new TypeError("expected raw vector array");
  return values.map((value) => record(value));
}
async function write(stream, value) {
  if (!stream.write(value)) await once(stream, "drain");
}
function publishMarker(file, value) {
  const pending = `${file}.${String(process.pid)}.tmp`;
  writeFileSync(pending, value);
  renameSync(pending, file);
}
async function main() {
  const mode = process.env["COMPLETE_PROBE_MODE"] ?? process.argv[2];
  const data = process.env["COMPLETE_PROBE_DATA"] ?? process.argv[3];
  if (data === void 0) throw new TypeError("missing owned fixture data");
  if (process.env["COMPLETE_PROBE_MODE"] !== void 0 && JSON.stringify(process.argv.slice(2)) !== JSON.stringify([
    "-v",
    "error",
    "-show_streams",
    "-show_format",
    "-of",
    "json",
    "/dev/fd/3"
  ]))
    throw new Error("unexpected original ffprobe argv");
  switch (mode) {
    case "nonzero": {
      await Promise.all([
        write(process.stdout, readFileSync(`${data}/nonzero-peer.stdout`)),
        write(process.stderr, readFileSync(`${data}/nonzero-peer.stderr`))
      ]);
      process.exitCode = 7;
      break;
    }
    case "raw":
    case "control": {
      const index = Number(
        process.env["COMPLETE_PROBE_INDEX"] ?? process.argv[4]
      );
      const row = rows(data, mode === "raw" ? "vectors" : "controls")[index];
      if (row === void 0 || typeof row["hex"] !== "string")
        throw new TypeError("missing raw hex");
      await write(process.stdout, Buffer.from(row["hex"], "hex"));
      break;
    }
    case "malformed": {
      await write(
        process.stdout,
        Buffer.from(
          String.raw`{"duplicate":1,"duplicate":2,"nan":NaN,"surrogate":"\ud800","pad":"`
        )
      );
      await write(process.stderr, Buffer.alloc(11e5, 101));
      await write(process.stdout, Buffer.alloc(11e5, 120));
      await write(process.stdout, Buffer.from('"} trailing'));
      break;
    }
    case "descriptor": {
      const identity = fstatSync(3);
      const first = Buffer.alloc(7);
      const read = readSync(3, first, 0, first.length, null);
      const inodes = [];
      const maximum = Number(
        process.env["COMPLETE_PROBE_MAXIMUM"] ?? process.argv[4]
      );
      for (let fd = 3; fd <= maximum; fd++) {
        try {
          const info = fstatSync(fd);
          if (info.isFile())
            inodes.push(`${String(info.dev)}:${String(info.ino)}`);
        } catch (error) {
          if (!(error instanceof Error) || !("code" in error) || error.code !== "EBADF")
            throw error;
        }
      }
      await write(
        process.stdout,
        Buffer.from(
          JSON.stringify({
            dev: identity.dev,
            ino: identity.ino,
            size: identity.size,
            first: first.subarray(0, read).toString("hex"),
            inodes
          })
        )
      );
      break;
    }
    case "normal":
    case "resistant":
    case "finish": {
      const marker = process.env["COMPLETE_PROBE_MARKER"] ?? process.argv[4];
      if (marker === void 0) throw new TypeError("missing lifecycle marker");
      if (mode === "resistant")
        process.on("SIGTERM", () => {
          publishMarker(`${marker}.term`, String(process.pid));
        });
      const info = fstatSync(3);
      publishMarker(
        `${marker}.ready`,
        JSON.stringify({
          pid: process.pid,
          dev: info.dev,
          ino: info.ino,
          size: info.size
        })
      );
      await write(process.stderr, Buffer.from("READY\n"));
      await setTimeout(mode === "finish" ? 500 : 1e4);
      await write(process.stdout, Buffer.from("finished"));
      break;
    }
    case "late-success":
    case "late-nonzero": {
      await write(process.stdout, Buffer.from("late stdout sentinel"));
      await write(process.stderr, Buffer.from("late stderr sentinel"));
      process.exitCode = mode === "late-nonzero" ? 7 : 0;
      break;
    }
    case "pipe-holder": {
      const marker = process.env["COMPLETE_PROBE_MARKER"] ?? process.argv[4];
      if (marker === void 0)
        throw new TypeError("missing descendant marker");
      publishMarker(`${marker}.holder`, String(process.pid));
      await setTimeout(1600);
      break;
    }
    case "descendant": {
      const marker = process.env["COMPLETE_PROBE_MARKER"] ?? process.argv[4];
      if (marker === void 0)
        throw new TypeError("missing descendant marker");
      const child = spawn(
        process.execPath,
        [process.argv[1] ?? "", "pipe-holder", data, marker],
        {
          stdio: ["ignore", 1, 2],
          env: Object.fromEntries(
            Object.entries(process.env).filter(
              ([key]) => key !== "COMPLETE_PROBE_MODE"
            )
          )
        }
      );
      publishMarker(
        `${marker}.ready`,
        JSON.stringify({ direct: process.pid, descendant: child.pid })
      );
      child.unref();
      break;
    }
    case "ready": {
      await write(process.stderr, Buffer.from("READY\n"));
      await setTimeout(1e4);
      break;
    }
    case "missing-entry": {
      try {
        await runOriginalProbeChild(3, Deadline.seconds(2));
        throw new Error("unexpected missing executable success");
      } catch (error) {
        if (!(error instanceof OriginalProbeChildFailure)) throw error;
        const cause = error.cause;
        await write(
          process.stdout,
          Buffer.from(
            JSON.stringify({
              kind: error.kind,
              cause: cause instanceof Error ? cause.message : null,
              openSize: fstatSync(3).size
            })
          )
        );
      }
      break;
    }
    case void 0:
      throw new TypeError("missing fixture mode");
    default:
      throw new TypeError(`unknown fixture mode: ${mode}`);
  }
}
await main();
