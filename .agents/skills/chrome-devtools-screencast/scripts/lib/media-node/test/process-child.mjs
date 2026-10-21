// packages/media-node/test/fixtures/process-child.ts
import { writeFileSync, readSync } from "node:fs";
import { spawn } from "node:child_process";
var mode = process.argv[2];
switch (mode) {
  case "echo": {
    process.stdin.pipe(process.stdout);
    process.stderr.write("error stream \xE9");
    break;
  }
  case "overflow": {
    process.stdout.write(Buffer.alloc(2e5, 65));
    break;
  }
  case "failure": {
    process.stderr.write("deliberate failure");
    process.exitCode = 7;
    break;
  }
  case "descriptor": {
    const block = Buffer.alloc(64);
    const n = readSync(3, block, 0, 64, 0);
    process.stdout.write(block.subarray(0, n));
    break;
  }
  case "deadline": {
    const path = process.argv[3];
    if (path === void 0) throw new Error("PID path required");
    writeFileSync(path, String(process.pid));
    process.on("SIGTERM", () => {
      process.stderr.write("ignored terminate");
    });
    setInterval(() => process.stdout.write("tick"), 5);
    break;
  }
  case "pipe-holder": {
    if (process.argv[3] === "cap")
      setTimeout(() => process.stdout.write("exceeds-cap"), 200);
    setTimeout(() => {
    }, 1400);
    break;
  }
  case "descendant": {
    const path = process.argv[3];
    if (path === void 0) throw new Error("PID path required");
    const child = spawn(
      process.execPath,
      [process.argv[1] ?? "", "pipe-holder", process.argv[4] ?? ""],
      { stdio: ["ignore", 1, 2] }
    );
    writeFileSync(
      path,
      JSON.stringify({ direct: process.pid, descendant: child.pid })
    );
    child.unref();
    break;
  }
  case void 0:
  default:
    throw new Error("unknown process fixture mode");
}
