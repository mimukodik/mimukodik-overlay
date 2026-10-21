// packages/story-node/src/verification/installed.ts
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawnSync } from "node:child_process";
import { digest, record, str } from "../data.mjs";
function verifyInstalled(scripts, out, authoring, expectedArtifact) {
  fs.mkdirSync(out, { recursive: true });
  const work = fs.realpathSync(
    fs.mkdtempSync(path.join(os.tmpdir(), "story-installed-"))
  );
  const installed = path.join(work, "installed skill"), other = path.join(work, "other cwd");
  fs.mkdirSync(other);
  fs.cpSync(path.dirname(scripts), installed, { recursive: true });
  const copiedScripts = path.join(installed, "scripts"), cli = path.join(copiedScripts, "story-build.mjs");
  if (fs.existsSync(path.join(installed, "packages")) || fs.existsSync(path.join(installed, "node_modules")))
    throw new Error("source tree leaked into installed copy");
  const children = [];
  const run = (name, argv, expected) => {
    const r = spawnSync(process.execPath, argv, {
      cwd: other,
      encoding: "utf8",
      timeout: 3e4,
      maxBuffer: 2 * 1024 * 1024
    });
    const child = {
      name,
      argv,
      status: r.status,
      signal: r.signal,
      stdout: r.stdout,
      stderr: r.stderr
    };
    children.push(child);
    fs.writeFileSync(
      path.join(out, "children.json"),
      JSON.stringify(children, null, 2) + "\n"
    );
    if (r.error !== void 0 || r.status !== expected || Boolean(r.signal))
      throw new Error(
        `${name}: unexpected child outcome ${String(r.status)} ${r.stderr.slice(0, 1e3)} ${r.stdout.slice(0, 1e3)}`
      );
    if (expected !== 0) return {};
    if (r.stderr !== "") throw new Error(`${name}: unexpected stderr`);
    const value = JSON.parse(r.stdout);
    return record(value, name);
  };
  const runtime = run(
    "actual-node-runtime",
    [path.join(copiedScripts, "lib/story-node/test/runtime-proof.mjs")],
    0
  );
  if (runtime["node"] !== "26.10.0" || runtime["bun"] !== null)
    throw new Error("required actual Node runtime missing");
  const example = run(
    "source-absent-example",
    [cli, "example", "--type", "bug"],
    0
  );
  if (example["type"] !== "bug") throw new Error("example mismatch");
  const input = path.join(work, "old author input.json"), compiled = path.join(work, "persisted compiled.json");
  fs.writeFileSync(input, JSON.stringify(authoring));
  const build = run(
    "source-absent-build",
    [cli, "build", "--input", input, "--out", compiled],
    0
  );
  if (build["status"] !== "syntax-valid" || fs.readFileSync(compiled, "utf8") !== expectedArtifact)
    throw new Error("persisted compiler bytes changed");
  const compiledOriginal = fs.readFileSync(compiled), original = path.join(work, "literal source.json"), literal = '[\n {"click":"#\u03BA", "after":-0}, {"wait":1e-7}\n]\n';
  fs.writeFileSync(original, literal);
  const prepareFile = path.join(work, "prepare.json"), snapshotRoot = path.join(work, "used-file");
  fs.writeFileSync(
    prepareFile,
    JSON.stringify({
      schema_version: 1,
      story: { file: original },
      runOptions: { endWait: 0, retained: '\u{1F642}\n"$() `data`' },
      execution: { takeId: "isolated", pageId: 3, origin: "https://app.test" }
    })
  );
  const prepared = run(
    "source-absent-prepare-file",
    [cli, "prepare", "--input", prepareFile, "--out", snapshotRoot],
    0
  ), snapshot = str(prepared["snapshot"], "snapshot");
  if (fs.readFileSync(str(prepared["storyPath"], "storyPath"), "utf8") !== literal)
    throw new Error("original source bytes changed");
  const reportFile = path.join(work, "report.json");
  fs.writeFileSync(
    reportFile,
    JSON.stringify({
      schema_version: 1,
      snapshot,
      request: { name: true, file: true, steps: true }
    })
  );
  const report = run(
    "source-absent-report",
    [cli, "report", "--input", reportFile],
    0
  );
  if (report["status"] !== "unverified")
    throw new Error("missing evidence completed");
  fs.writeFileSync(
    prepareFile,
    JSON.stringify({
      schema_version: 1,
      story: { artifact: compiled },
      execution: {
        takeId: "persisted-main-artifact",
        pageId: 3,
        origin: "https://app.test"
      }
    })
  );
  const artifactRoot = path.join(work, "used-artifact");
  run(
    "source-absent-persisted-artifact",
    [cli, "prepare", "--input", prepareFile, "--out", artifactRoot],
    0
  );
  if (!fs.readFileSync(path.join(artifactRoot, "compiled.json")).equals(compiledOriginal))
    throw new Error("persisted artifact rewritten");
  fs.writeFileSync(input, "{ broken");
  run(
    "source-absent-failure-preserves-output",
    [cli, "build", "--input", input, "--out", compiled],
    2
  );
  if (!fs.readFileSync(compiled).equals(compiledOriginal) || fs.readFileSync(input, "utf8") !== "{ broken")
    throw new Error("failure destroyed input/output");
  const program = fs.readFileSync(cli), originalHash = digest(program);
  fs.writeFileSync(
    cli,
    Buffer.concat([program, Buffer.from("\nexport const = ;\n")])
  );
  const tamper = spawnSync(
    process.execPath,
    [cli, "example", "--type", "bug"],
    {
      cwd: other,
      encoding: "utf8",
      timeout: 3e4,
      maxBuffer: 2 * 1024 * 1024
    }
  );
  children.push({
    name: "actual-installed-tamper-rejected",
    argv: [cli, "example", "--type", "bug"],
    status: tamper.status,
    signal: tamper.signal,
    stdout: tamper.stdout,
    stderr: tamper.stderr
  });
  if (tamper.status === 0 || digest(fs.readFileSync(cli)) === originalHash)
    throw new Error("tampered installed output accepted");
  fs.writeFileSync(cli, program);
  run("restored-installed-output", [cli, "example", "--type", "feature"], 0);
  if (digest(fs.readFileSync(cli)) !== originalHash)
    throw new Error("copied program not restored");
  const receipt = {
    sourceAbsent: true,
    work,
    installed,
    other,
    originalSourceSha256: digest(Buffer.from(literal)),
    compiledSha256: digest(compiledOriginal),
    programSha256: originalHash,
    runtime,
    children
  };
  fs.writeFileSync(
    path.join(out, "source-absent.json"),
    JSON.stringify(receipt, null, 2) + "\n"
  );
  return receipt;
}
export {
  verifyInstalled
};
