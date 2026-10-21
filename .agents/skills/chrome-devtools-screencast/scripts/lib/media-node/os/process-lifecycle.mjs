// packages/media-node/src/os/process-lifecycle.ts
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
    closed = new Promise((resolve) => {
      owned.once("error", (error) => {
        failure ??= { origin: "spawn", error };
      });
      owned.once("close", () => {
        lifecycle.settled = true;
        resolve();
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
export {
  runProcessLifecycle
};
