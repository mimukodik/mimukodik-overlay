// packages/media-node/test/fixtures/complete-probe-signal-entry.ts
import { ChildProcess } from "node:child_process";
import {
  openSync,
  closeSync,
  fstatSync,
  readFileSync,
  writeFileSync
} from "node:fs";
import { setTimeout } from "node:timers/promises";
import {
  runOriginalProbeChild,
  OriginalProbeChildFailure
} from "../original-probe-child.mjs";
import { Deadline } from "../os/deadline.mjs";
function absent(pid) {
  if (pid === void 0) return false;
  try {
    process.kill(pid, 0);
    return false;
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "ESRCH")
      throw error;
    return true;
  }
}
function badFd(fd) {
  try {
    fstatSync(fd);
    return false;
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "EBADF")
      throw error;
    return true;
  }
}
async function present(path) {
  for (let i = 0; i < 400; i++) {
    try {
      readFileSync(path);
      return;
    } catch (error) {
      if (!(error instanceof Error) || !("code" in error) || error.code !== "ENOENT")
        throw error;
    }
    await setTimeout(5);
  }
  throw new Error(`readiness missing: ${path}`);
}
async function outcome(action) {
  try {
    return await action;
  } catch (error) {
    return error;
  }
}
async function main() {
  const mode = process.argv[2], report = process.argv[3], input = process.argv[4];
  if (mode === void 0 || report === void 0 || input === void 0)
    throw new TypeError("missing caller fixture arguments");
  const embedded = mode.startsWith("embedded"), late = mode.includes("late");
  const onceOnly = mode.endsWith("once"), onOnly = mode.endsWith("on");
  const first = new AbortController(), second = new AbortController();
  let signal;
  const foreignOwnership = { seen: false };
  const signalReceived = Promise.withResolvers();
  const calls = [], signals = [], unhandled = [];
  const onUnhandled = (error) => {
    unhandled.push(String(error));
  };
  process.on("unhandledRejection", onUnhandled);
  const userOnce = () => {
    calls.push("once");
    first.abort(new Error("user first signal"));
  };
  const userOn = () => {
    calls.push("on");
    first.abort(new Error("user first signal"));
  };
  const installUser = () => {
    if (!onOnly) process.once("SIGTERM", userOnce);
    if (!onceOnly) process.on("SIGTERM", userOn);
  };
  const ownTerm = () => {
    signals.push("SIGTERM");
    foreignOwnership.seen ||= process.listeners("SIGTERM").some((value) => value !== ownTerm);
    signal ??= "SIGTERM";
    signalReceived.resolve(void 0);
    first.abort(new Error("external SIGTERM"));
  };
  const ownInt = () => {
    signals.push("SIGINT");
    signal ??= "SIGINT";
    signalReceived.resolve(void 0);
    first.abort(new Error("external SIGINT"));
  };
  if (embedded && !late) installUser();
  if (!embedded) {
    process.on("SIGTERM", ownTerm);
    process.on("SIGINT", ownInt);
  }
  const baselineInt = process.listeners("SIGINT").filter((value) => value !== ownInt);
  const baselineTerm = process.listeners("SIGTERM").filter((value) => value !== ownTerm);
  const observed = [];
  const peerReady = /* @__PURE__ */ new Set();
  const prototype = ChildProcess.prototype;
  const originalDescriptor = Object.getOwnPropertyDescriptor(prototype, "emit");
  const originalEmit = Reflect.get(prototype, "emit");
  if (typeof originalEmit !== "function")
    throw new TypeError("missing actual emit");
  ChildProcess.prototype.emit = function(event, ...args) {
    if (event === "spawn") {
      observed.push(this);
      this.stderr?.on("data", (value2) => {
        if (value2 instanceof Uint8Array && Buffer.from(value2).toString() === "READY\n")
          peerReady.add(this);
      });
    }
    const value = Reflect.apply(originalEmit, this, [event, ...args]);
    if (typeof value !== "boolean")
      throw new TypeError("invalid actual emit result");
    return value;
  };
  const fds = [];
  let failure, other;
  let identity;
  try {
    const fd = openSync(input, "r");
    fds.push(fd);
    const stat = fstatSync(fd);
    identity = { dev: stat.dev, ino: stat.ino, size: stat.size };
    process.env["COMPLETE_PROBE_MARKER"] = `${report}.first`;
    process.env["COMPLETE_PROBE_MODE"] = mode.includes("resistant") || mode === "stream-first" || embedded || late ? "resistant" : "normal";
    const pending = outcome(
      runOriginalProbeChild(fd, Deadline.seconds(5), first.signal)
    );
    let otherPending;
    if (embedded) {
      const otherFd = openSync(input, "r");
      fds.push(otherFd);
      process.env["COMPLETE_PROBE_MARKER"] = `${report}.second`;
      process.env["COMPLETE_PROBE_MODE"] = "finish";
      otherPending = outcome(
        runOriginalProbeChild(otherFd, Deadline.seconds(5), second.signal)
      );
      await present(`${report}.second.ready`);
    }
    await present(`${report}.first.ready`);
    for (let i = 0; i < 400 && observed.some((child) => !peerReady.has(child)); i++)
      await setTimeout(5);
    if (observed.length === 0 || observed.some((child) => !peerReady.has(child)))
      throw new Error("actual pipe readiness missing");
    if (late) installUser();
    if (mode === "stream-first") {
      const child = observed[0];
      if (child === void 0) throw new Error("actual stream child missing");
      child.stdout?.destroy(new Error("stream sentinel before external TERM"));
      await setTimeout(0);
    }
    writeFileSync(
      `${report}.ready`,
      JSON.stringify({
        pid: process.pid,
        children: observed.map((child) => child.pid)
      })
    );
    failure = await pending;
    if (mode === "stream-first") {
      const received = await Promise.race([
        signalReceived.promise,
        setTimeout(2e3, "missing-signal")
      ]);
      if (received === "missing-signal")
        throw new Error("external signal handshake missing");
    }
    if (otherPending !== void 0) other = await otherPending;
    if ((embedded || late) && !onceOnly) {
      const expectedCalls = onOnly ? 2 : 3;
      writeFileSync(`${report}.again`, "awaiting second real SIGTERM");
      for (let i = 0; i < 400 && calls.length < expectedCalls; i++)
        await setTimeout(5);
      if (calls.length !== expectedCalls)
        throw new Error("second real signal missing");
    }
  } finally {
    for (const fd of fds) closeSync(fd);
    if (originalDescriptor === void 0)
      Reflect.deleteProperty(prototype, "emit");
    else Object.defineProperty(prototype, "emit", originalDescriptor);
    if (!embedded) {
      process.removeListener("SIGTERM", ownTerm);
      process.removeListener("SIGINT", ownInt);
    }
  }
  const currentTerm = process.listeners("SIGTERM"), currentInt = process.listeners("SIGINT");
  const hasUser = embedded || late;
  const foreignTerm = foreignOwnership.seen || currentTerm.length > 0;
  const before = JSON.parse(
    readFileSync(`${report}.first.ready`, "utf8")
  );
  const receipt = {
    runtime: process.versions["bun"] ?? process.versions.node,
    platform: process.platform,
    mode,
    signal,
    signals,
    kind: failure instanceof OriginalProbeChildFailure ? failure.kind : "unexpected-success",
    cause: failure instanceof Error ? failure.message : null,
    children: observed.map((child) => ({
      pid: child.pid,
      exit: child.exitCode,
      signal: child.signalCode,
      absent: absent(child.pid),
      pipes: [child.stdin?.closed, child.stdout?.closed, child.stderr?.closed],
      argv: child.spawnargs
    })),
    callerFdClosed: fds.map((fd) => badFd(fd)),
    firstAborted: first.signal.aborted,
    secondAborted: second.signal.aborted,
    otherSucceeded: typeof other === "object" && other !== null && !(other instanceof Error),
    calls,
    onIdentity: onceOnly || !hasUser || currentTerm.includes(userOn),
    foreignTermSeen: foreignOwnership.seen,
    onceRemoved: !currentTerm.includes(userOnce),
    handlerCounts: { term: currentTerm.length, int: currentInt.length },
    baselinePreserved: baselineInt.every((value) => currentInt.includes(value)) && baselineTerm.filter((value) => value !== userOnce).every((value) => currentTerm.includes(value)),
    observerRestored: ChildProcess.prototype.emit === originalEmit,
    peerReady: observed.map((child) => peerReady.has(child)),
    identity,
    childFd3: before,
    unhandled
  };
  writeFileSync(report, JSON.stringify(receipt));
  process.removeListener("SIGTERM", userOn);
  process.removeListener("SIGTERM", userOnce);
  process.removeListener("unhandledRejection", onUnhandled);
  if (!embedded && signal === "SIGTERM" && !foreignTerm)
    process.kill(process.pid, "SIGTERM");
  else if (!embedded && signal === "SIGINT") {
    process.stdout.write(JSON.stringify({ exitCode: 3, kind: receipt.kind }));
    process.exitCode = 3;
  }
}
await main();
