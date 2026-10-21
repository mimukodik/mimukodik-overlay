// packages/media-node/src/original-probe-child.ts
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { performance } from "node:perf_hooks";
import { buffer } from "node:stream/consumers";
import { Deadline } from "./os/deadline.mjs";
import { runProcessLifecycle } from "./os/process-lifecycle.mjs";
var OriginalProbeChildFailure = class extends Error {
  constructor(kind, cause) {
    super(cause.message, { cause });
    this.kind = kind;
    this.name = "OriginalProbeChildFailure";
  }
  kind;
};
async function runOriginalProbeChild(parentFd, deadline, cancellation) {
  if (cancellation?.aborted === true) {
    const reason = cancellation.reason;
    throw new OriginalProbeChildFailure(
      "aborted",
      reason instanceof Error ? reason : new Error("operation aborted")
    );
  }
  const remaining = () => Deadline.prototype.remaining.call(deadline);
  try {
    remaining();
  } catch (error) {
    throw new OriginalProbeChildFailure(
      "deadline",
      error instanceof Error ? error : new Error(String(error))
    );
  }
  const started = performance.now();
  const argv = [
    "ffprobe",
    "-v",
    "error",
    "-show_streams",
    "-show_format",
    "-of",
    "json",
    "/dev/fd/3"
  ];
  return runProcessLifecycle({
    launch: () => spawn("ffprobe", argv.slice(1), {
      stdio: ["pipe", "pipe", "pipe", parentFd],
      shell: false
    }),
    remaining,
    processInterruption: false,
    ...cancellation === void 0 ? {} : { cancellation },
    failure: (origin, cause) => new OriginalProbeChildFailure(
      origin === "interrupted" ? "aborted" : origin,
      cause
    ),
    collect(child, fail, _failed, supervise) {
      const out = child.stdout, err = child.stderr;
      if (out === null || err === null) throw new Error("missing child pipes");
      let stdout, stderr;
      const drain = async (stream, kind) => {
        try {
          const value = await buffer(stream);
          if (kind === "stdout") stdout = value;
          else stderr = value;
        } catch (error) {
          fail(error instanceof Error ? error : new Error(String(error)));
        }
      };
      const outPending = drain(out, "stdout");
      supervise(outPending);
      const errPending = drain(err, "stderr");
      supervise(errPending);
      const pending = [outPending, errPending];
      child.stdin?.on("error", fail);
      child.stdin?.end();
      return {
        pending,
        result() {
          if (stdout === void 0 || stderr === void 0)
            throw new Error("incomplete child streams");
          return {
            stdout,
            stderr,
            receipt: {
              argv,
              pid: child.pid,
              exit: child.exitCode,
              signal: child.signalCode,
              elapsedMs: performance.now() - started,
              stdoutBytes: BigInt(stdout.length),
              stderrBytes: BigInt(stderr.length),
              stdoutSha256: createHash("sha256").update(stdout).digest("hex"),
              stderrSha256: createHash("sha256").update(stderr).digest("hex"),
              descriptor: { parentFd, childFd: 3 },
              waited: true,
              streamsClosed: true
            }
          };
        }
      };
    }
  });
}
export {
  OriginalProbeChildFailure,
  runOriginalProbeChild
};
