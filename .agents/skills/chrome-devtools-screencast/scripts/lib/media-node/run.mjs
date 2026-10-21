// packages/media-node/src/run.ts
import { runChild, Deadline, Budget } from "./os/index.mjs";
import { FfmpegError, message } from "./errors.mjs";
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
export {
  environment,
  run
};
