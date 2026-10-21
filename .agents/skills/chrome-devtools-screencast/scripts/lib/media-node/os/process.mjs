// packages/media-node/src/os/process.ts
import { performance } from "node:perf_hooks";
import { spawn } from "node:child_process";
import { Deadline } from "./deadline.mjs";
import { Budget } from "./budget.mjs";
import { BoundedCollector } from "./process-bounded.mjs";
import { runProcessLifecycle } from "./process-lifecycle.mjs";
async function runChild(argv, options) {
  const started = performance.now();
  const request = [...argv];
  const deadline = options.deadline, stdoutCap = options.stdoutCap, stderrCap = options.stderrCap, budget = options.budget, passedFds = [...options.passedFds ?? []];
  if (stdoutCap < 0n || stderrCap < 0n)
    throw new RangeError("negative stream cap");
  const executable = request[0];
  if (executable === void 0) throw new Error("empty child argv");
  const remaining = () => Deadline.prototype.remaining.call(deadline);
  const reserve = (bytes) => Budget.prototype.reserve.call(budget, bytes);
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
export {
  runChild
};
