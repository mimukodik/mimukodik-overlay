// packages/media-node/src/verify.ts
import { readFile as readFile2, mkdir, mkdtemp, writeFile, readdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import path2 from "node:path";
import { isRecord as isRecord2 } from "../contracts/core.mjs";
import { runChild, Deadline, Budget } from "./os/index.mjs";
import { jsonText } from "./json-output.mjs";

// packages/media-node/src/verify-anchors.ts
import { readFile } from "node:fs/promises";
import path from "node:path";
import { isRecord } from "../contracts/core.mjs";
async function verifyMediaAnchors(root, names) {
  const input = JSON.parse(
    await readFile(
      path.join(root, "packages/media-node/test/parity.json"),
      "utf8"
    )
  );
  if (!isRecord(input) || !Array.isArray(input["rows"]))
    throw new Error("invalid original method inventory");
  const rows = input["rows"];
  for (const value of rows) {
    if (!isRecord(value)) throw new Error("invalid assertion anchor");
    const method = value["method"];
    if (typeof method !== "string" || !names.includes(method))
      throw new Error("missing original method observer");
    const target = value["target"], line = value["line"], assertionLine = value["assertionLine"];
    if (typeof target !== "string" || typeof line !== "number" || typeof assertionLine !== "number")
      throw new TypeError("invalid assertion anchor");
    const lines = (await readFile(path.join(root, target), "utf8")).split("\n");
    const registration = lines[line - 1], assertion = lines[assertionLine - 1];
    if (registration === void 0 || !registration.includes(`it(${JSON.stringify(method)}`) || assertion === void 0 || !assertion.includes("expect("))
      throw new Error("stale original method assertion anchor");
  }
  return rows.length;
}

// packages/media-node/src/verify.ts
var { resolve, join } = path2;
function record(value) {
  if (!isRecord2(value)) throw new Error("expected observer object");
  return value;
}
function array(value) {
  if (!Array.isArray(value)) throw new Error("expected observer array");
  const items = value;
  return items;
}
async function verify(kind2, root, out) {
  await mkdir(out, { recursive: true });
  const tests = join(root, "packages/media-node/test");
  const paths = (await readdir(tests)).filter(
    (name) => name.endsWith(".test.ts") && (kind2 === "os" ? name === "os.test.ts" : name !== "os.test.ts")
  ).map((name) => join(tests, name));
  const reportPath = join(out, "vitest.json");
  const node = process.versions["bun"] === void 0 ? process.execPath : "node";
  const child = await runChild(
    [
      node,
      join(root, "node_modules/vitest/vitest.mjs"),
      "run",
      "--maxWorkers=1",
      ...paths,
      "--reporter=json",
      `--outputFile=${reportPath}`
    ],
    {
      deadline: Deadline.seconds(240),
      stdoutCap: 8n * 1024n * 1024n,
      stderrCap: 4n * 1024n * 1024n,
      budget: new Budget(96n * 1024n * 1024n),
      cwd: root
    }
  );
  try {
    const stdout = Buffer.from(child.stdout).toString("utf8"), stderr = Buffer.from(child.stderr).toString("utf8");
    await writeFile(
      join(out, "child.json"),
      jsonText({ receipt: child.receipt, stdout, stderr }) + "\n"
    );
    if (child.receipt.exit !== 0)
      throw new Error(`observer child failed: ${String(child.receipt.exit)}`);
    const raw = JSON.parse(await readFile2(reportPath, "utf8"));
    const report = record(raw);
    const assertions = array(report["testResults"]).flatMap((value) => array(record(value)["assertionResults"])).map(record);
    if (assertions.length === 0 || assertions.some((row) => row["status"] !== "passed"))
      throw new Error("required observer failed or skipped");
    const names = assertions.map((row) => row["title"]);
    if (kind2 === "media") await verifyMediaAnchors(root, names);
    const summary = {
      ok: true,
      kind: kind2,
      runtime: process.versions,
      platform: process.platform,
      observers: names,
      nativeLinuxAcceptance: false,
      child: child.receipt
    };
    await writeFile(join(out, "report.json"), jsonText(summary) + "\n");
    console.log(
      JSON.stringify({ ok: true, kind: kind2, observers: names.length, out })
    );
  } finally {
    child.release();
  }
}
var kind = process.argv[2];
if (kind !== "media" && kind !== "os") throw new Error("expected media or os");
var flag = process.argv.indexOf("--out");
var selected = flag === -1 ? void 0 : process.argv[flag + 1];
var output = selected === void 0 ? await mkdtemp(join(tmpdir(), `screencast-verify-${kind}-`)) : resolve(selected);
await verify(kind, process.cwd(), output);
export {
  verify
};
