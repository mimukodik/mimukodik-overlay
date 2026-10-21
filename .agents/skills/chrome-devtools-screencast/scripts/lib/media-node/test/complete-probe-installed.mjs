// packages/media-node/test/fixtures/complete-probe-installed.ts
import { ChildProcess } from "node:child_process";
import {
  openSync,
  closeSync,
  fstatSync,
  readSync,
  readFileSync,
  writeFileSync,
  unlinkSync
} from "node:fs";
import { createHash } from "node:crypto";
import { performance } from "node:perf_hooks";
import { setTimeout, setImmediate } from "node:timers/promises";
import {
  runOriginalProbeChild,
  OriginalProbeChildFailure
} from "../original-probe-child.mjs";
import { Deadline } from "../os/deadline.mjs";
function record(value) {
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new TypeError("public-name module is not a record");
  return Object.fromEntries(Object.entries(value));
}
function sameCallable(value) {
  return value === runOriginalProbeChild;
}
function digest(value) {
  return createHash("sha256").update(value).digest("hex");
}
function alive(pid) {
  if (pid === void 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "ESRCH")
      throw error;
    return false;
  }
}
function closed(fd) {
  try {
    fstatSync(fd);
    return false;
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "EBADF")
      throw error;
    return true;
  }
}
async function present(name) {
  for (let i = 0; i < 500; i++) {
    try {
      return readFileSync(name, "utf8");
    } catch (error) {
      if (!(error instanceof Error) || !("code" in error) || error.code !== "ENOENT")
        throw error;
    }
    await setTimeout(5);
  }
  throw new Error(`installed readiness missing ${name}`);
}
function identity(fd) {
  const value = fstatSync(fd);
  return { dev: value.dev, ino: value.ino, size: value.size };
}
async function main() {
  const mode = process.argv[2], input = process.argv[3], report = process.argv[4];
  if (mode === void 0 || input === void 0 || report === void 0)
    throw new TypeError("missing installed arguments");
  const publicName = "@screencast/media-node/original-probe-child";
  const imported = await import(publicName);
  const module = record(imported);
  if (module["runOriginalProbeChild"] !== runOriginalProbeChild || module["OriginalProbeChildFailure"] !== OriginalProbeChildFailure)
    throw new Error("public-name callable or failure identity mismatch");
  const callable = module["runOriginalProbeChild"];
  if (!sameCallable(callable)) throw new Error("public-name callable missing");
  const controller = new AbortController(), sentinel = new Error(`installed ${mode} sentinel`);
  const observed = [], readiness = /* @__PURE__ */ new Set(), unhandled = [];
  const observeUnhandled = (value2) => {
    unhandled.push(String(value2));
  };
  process.on("unhandledRejection", observeUnhandled);
  const prototype = ChildProcess.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(prototype, "emit");
  const original = Reflect.get(prototype, "emit");
  if (typeof original !== "function") throw new TypeError("missing child emit");
  let beforeExit, descendant;
  const deadline = mode.startsWith("late-") ? Deadline.seconds(0.3) : Deadline.seconds(
    mode === "normal" || mode === "resistant" || mode === "descendant" ? 0.5 : 5
  );
  ChildProcess.prototype.emit = function(event, ...args) {
    if (event === "spawn") {
      observed.push(this);
      this.stderr?.on("data", (value3) => {
        if (!(value3 instanceof Uint8Array && Buffer.from(value3).toString() === "READY\n")) {
          return;
        }
        readiness.add(this);
        if (mode.startsWith("stream-")) {
          const stream = mode === "stream-stdout" ? this.stdout : this.stderr;
          stream?.destroy(sentinel);
          globalThis.setImmediate(() => {
            controller.abort(new Error("later installed abort"));
          });
        } else if (mode === "abort") controller.abort(sentinel);
      });
      if (mode.startsWith("late-"))
        this.prependOnceListener("close", () => {
          while (performance.now() <= deadline.at + 20) {
          }
        });
      if (mode === "abort-after-close")
        this.prependOnceListener("close", () => {
          controller.abort(sentinel);
        });
      this.once("exit", () => {
        if (mode === "descendant")
          beforeExit = {
            exit: this.exitCode,
            stdoutClosed: this.stdout?.closed,
            settled: false
          };
      });
    }
    const value2 = Reflect.apply(original, this, [event, ...args]);
    if (typeof value2 !== "boolean") throw new TypeError("invalid emit result");
    return value2;
  };
  const fdInput = mode.startsWith("descriptor") ? `${report}.owned-input` : input;
  if (mode.startsWith("descriptor"))
    writeFileSync(fdInput, "0123456789abcdefghijklmnopqrstuvwxyz");
  const fd = openSync(fdInput, "r"), otherFd = openSync(`${report}.prior`, "r");
  const missingFd = 1e6;
  const expectedFd = identity(fd), otherIdentity = identity(otherFd);
  let value;
  let failure, fdOpen, next = "", descendantAlive = false;
  let missingFdAbsentBefore = false;
  try {
    if (mode === "descriptor") {
      readSync(fd, Buffer.alloc(5), 0, 5, null);
      unlinkSync(fdInput);
    }
    if (mode === "descriptor-eof")
      readSync(fd, Buffer.alloc(expectedFd.size), 0, expectedFd.size, null);
    if (mode === "preaborted") controller.abort(sentinel);
    try {
      missingFdAbsentBefore = closed(missingFd);
      if (mode === "descriptor-missing" && !missingFdAbsentBefore)
        throw new Error("missing descriptor control is open");
      value = await callable(
        mode === "descriptor-missing" ? missingFd : mode === "descriptor-wrong" ? otherFd : fd,
        mode === "preexpired" ? new Deadline(0) : deadline,
        controller.signal
      );
      if (mode === "after-return") {
        controller.abort(sentinel);
        await setImmediate();
      }
    } catch (error) {
      failure = error;
    }
    fdOpen = fstatSync(fd).ino === expectedFd.ino;
    if (mode === "descriptor") {
      const buffer = Buffer.alloc(9);
      readSync(fd, buffer, 0, buffer.length, null);
      next = buffer.toString();
    }
    if (mode === "descendant") {
      const pids = JSON.parse(await present(`${report}.peer.ready`));
      const holder = record(pids)["descendant"];
      if (typeof holder !== "number")
        throw new TypeError("missing installed descendant PID");
      descendant = holder;
      await present(`${report}.peer.holder`);
      descendantAlive = alive(descendant);
    }
  } finally {
    closeSync(fd);
    closeSync(otherFd);
    if (descriptor === void 0) Reflect.deleteProperty(prototype, "emit");
    else Object.defineProperty(prototype, "emit", descriptor);
    process.removeListener("unhandledRejection", observeUnhandled);
  }
  const atSettlement = observed.map((child) => ({
    pid: child.pid,
    exit: child.exitCode,
    signal: child.signalCode,
    absent: !alive(child.pid),
    pipes: [child.stdin?.closed, child.stdout?.closed, child.stderr?.closed],
    argv: child.spawnargs
  }));
  if (descendant !== void 0) {
    for (let i = 0; i < 600 && alive(descendant); i++) await setTimeout(5);
    if (alive(descendant))
      throw new Error("finite installed descendant failed to expire");
  }
  const stdout = value?.stdout ?? new Uint8Array(), stderr = value?.stderr ?? new Uint8Array();
  writeFileSync(`${report}.stdout`, stdout);
  writeFileSync(`${report}.stderr`, stderr);
  const receipt = {
    mode,
    publicName,
    publicImport: true,
    callableIdentity: true,
    failureIdentity: true,
    runtime: {
      name: process.versions["bun"] === void 0 ? "node" : "bun",
      version: process.versions["bun"] ?? process.versions.node,
      execPath: process.execPath,
      argv: process.argv,
      cwd: process.cwd(),
      platform: process.platform,
      arch: process.arch
    },
    peerRuntime: mode === "real" ? "ffprobe" : "node-shebang",
    ownedPath: process.env["PATH"],
    adapterFd: mode === "descriptor-missing" ? missingFd : mode === "descriptor-wrong" ? otherFd : fd,
    missingFdAbsentBefore,
    missingFdAbsentAfter: closed(missingFd),
    expectedFd,
    otherIdentity,
    fdOpenDuringSettlement: fdOpen,
    callerFdClosed: closed(fd),
    unrelatedFdClosed: closed(otherFd),
    next,
    children: atSettlement,
    unhandled,
    observerRestored: ChildProcess.prototype.emit === original,
    kind: failure instanceof OriginalProbeChildFailure ? failure.kind : failure === void 0 ? null : "unexpected",
    cause: failure instanceof Error ? failure.message : null,
    sentinelPreserved: failure instanceof Error && failure.cause === sentinel,
    complete: value?.receipt,
    stdoutSha256: digest(stdout),
    stderrSha256: digest(stderr),
    beforeExit,
    descendant,
    descendantAliveAtSettlement: descendantAlive,
    descendantExpired: descendant !== void 0 && !alive(descendant),
    peerReady: observed.map((child) => readiness.has(child)),
    aborted: controller.signal.aborted
  };
  writeFileSync(
    report,
    JSON.stringify(
      receipt,
      (_key, item) => typeof item === "bigint" ? String(item) : item
    )
  );
}
await main();
