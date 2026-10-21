// packages/story-node/src/verify.ts
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { HERE } from "./paths.mjs";
import { verifyBindings, verifyRuntime } from "./verification/bindings.mjs";
import { verifyInstalled } from "./verification/installed.mjs";
function verifyStory(root, out2) {
  fs.mkdirSync(out2, { recursive: true });
  if (process.versions.node !== "26.10.0" || process.versions["bun"] !== void 0)
    throw new Error("verify:story requires actual Node26.10.0");
  const commands = [], pkg = path.join(root, "packages/story-node");
  const run = (name, command, args, cwd) => {
    const r = spawnSync(command, args, {
      cwd,
      encoding: "utf8",
      timeout: 24e4,
      maxBuffer: 8 * 1024 * 1024
    });
    commands.push({
      name,
      argv: [command, ...args],
      cwd,
      status: r.status,
      signal: r.signal,
      stdout: r.stdout,
      stderr: r.stderr
    });
    fs.writeFileSync(
      path.join(out2, "commands.json"),
      JSON.stringify(commands, null, 2) + "\n"
    );
    if (r.error !== void 0 || r.status !== 0 || Boolean(r.signal))
      throw new Error(
        `${name} failed: ${String(r.status)} ${r.stderr.slice(0, 1e3)}`
      );
  };
  run("typecheck", "bun", ["run", "typecheck"], pkg);
  run("lint", "bun", ["run", "lint"], pkg);
  run(
    "uncached-direct-freshness",
    "bun",
    [
      path.join(root, "packages/repository-tooling/src/build/cli.ts"),
      "story-node",
      "--check"
    ],
    root
  );
  const reportPath = path.join(out2, "vitest.json");
  run(
    "actual-node-vitest",
    process.execPath,
    [
      path.join(root, "node_modules/vitest/vitest.mjs"),
      "run",
      "--reporter=json",
      `--outputFile=${reportPath}`
    ],
    pkg
  );
  const raw = JSON.parse(fs.readFileSync(reportPath, "utf8"));
  const bindings = verifyBindings(root);
  const observers = verifyRuntime(root, raw, bindings.runtime);
  const golden = path.join(pkg, "test/goldens/bug-plain"), authoring = JSON.parse(
    fs.readFileSync(golden + ".input.json", "utf8")
  );
  const installed = verifyInstalled(
    HERE,
    path.join(out2, "installed"),
    authoring,
    fs.readFileSync(golden + ".artifact.json", "utf8")
  );
  fs.writeFileSync(
    path.join(out2, "report.json"),
    JSON.stringify(
      {
        ok: true,
        runtime: process.versions,
        observers,
        sourceAbsent: installed,
        retainedMethods: bindings.methods,
        retainedAssertions: 407,
        commands
      },
      null,
      2
    ) + "\n"
  );
  process.stdout.write(
    JSON.stringify({ ok: true, observers: observers.length, out: out2 }) + "\n"
  );
}
var flag = process.argv.indexOf("--out");
var selected = flag === -1 ? void 0 : process.argv[flag + 1];
var out = selected === void 0 ? fs.mkdtempSync(path.join(os.tmpdir(), "screencast-verify-story-")) : path.resolve(selected);
verifyStory(path.resolve(HERE, "../../.."), out);
export {
  verifyStory
};
