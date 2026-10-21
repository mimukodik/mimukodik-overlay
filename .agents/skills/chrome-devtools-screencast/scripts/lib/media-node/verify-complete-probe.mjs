// packages/media-node/src/verify-complete-probe.ts
import {
  chmod,
  mkdir,
  mkdtemp,
  readFile,
  writeFile,
  symlink,
  realpath
} from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import {
  command,
  installed
} from "./complete-probe-verification/installed.mjs";
import {
  equal,
  files,
  hash,
  json,
  observerIdentities,
  observers,
  pin,
  platform,
  preserve,
  provenance,
  record,
  requireValue,
  scriptRoot,
  testFiles,
  text
} from "./complete-probe-verification/receipts.mjs";
async function tools(out) {
  const result = {};
  for (const runtime of ["node", "bun"]) {
    const observed = await command(
      runtime,
      [
        "-e",
        'console.log(JSON.stringify({name:process.versions.bun===undefined?"node":"bun",version:process.versions.bun??process.versions.node,execPath:process.execPath,platform:process.platform,arch:process.arch}))'
      ],
      process.cwd(),
      path.join(out, `${runtime}-identity.json`)
    );
    equal(observed.exit, 0, `missing actual ${runtime}`);
    const value = JSON.parse(observed.stdout), row = record(value);
    equal(row["name"], runtime, "wrong actual runtime");
    platform(row["platform"], process.platform);
    const executable2 = await realpath(text(row["execPath"]));
    result[runtime] = {
      ...row,
      executable: executable2,
      sha256: hash(await readFile(executable2))
    };
  }
  const ffprobe = await command(
    "ffprobe",
    ["-version"],
    process.cwd(),
    path.join(out, "ffprobe-identity.json")
  );
  equal(ffprobe.exit, 0, "missing actual ffprobe");
  const located = await command(
    "/usr/bin/which",
    ["ffprobe"],
    process.cwd(),
    path.join(out, "ffprobe-path.json")
  );
  equal(located.exit, 0, "ffprobe executable identity");
  const executable = await realpath(located.stdout.trim());
  result["ffprobe"] = {
    version: ffprobe.stdout.split("\n", 1)[0],
    executable,
    sha256: hash(await readFile(executable))
  };
  return result;
}
async function stage(root, source) {
  const target = await realpath(
    await mkdtemp(path.join(tmpdir(), "complete probe \xE9 installed "))
  );
  const selected = new Set(
    [
      "test/complete-probe-installed.mjs",
      "test/complete-probe-child.mjs",
      "test/complete-probe-signal-entry.mjs"
    ].map((file) => `${scriptRoot}/lib/media-node/${file}`)
  );
  const queue = [...selected];
  while (queue.length > 0) {
    const from = queue.shift();
    for (const edge of source.edges.filter((edge2) => edge2.from === from))
      if (!selected.has(edge.to)) {
        selected.add(edge.to);
        queue.push(edge.to);
      }
  }
  const prefix = `${scriptRoot}/`;
  for (const file of selected) {
    requireValue(
      source.outputs.some((item) => item.path === file),
      `unmanifested installed module ${file}`
    );
    const local = file.slice(prefix.length), destination = path.join(target, local);
    await mkdir(path.dirname(destination), { recursive: true });
    await writeFile(destination, await readFile(path.join(root, file)));
  }
  const data = path.join(target, "data");
  await mkdir(data);
  for (const input of source.inputs.filter(
    (item) => item.path.includes("/complete-probe-data/")
  ))
    await writeFile(
      path.join(data, path.basename(input.path)),
      await readFile(path.join(root, input.path))
    );
  const exported = source.outputs.find(
    (item) => item.path === `${scriptRoot}/lib/media-node/original-probe-child.mjs`
  );
  requireValue(
    exported !== void 0 && selected.has(exported.path),
    "public-name emitted closure"
  );
  await writeFile(
    path.join(target, "package.json"),
    JSON.stringify({
      name: "@screencast/media-node",
      type: "module",
      exports: {
        "./original-probe-child": "./lib/media-node/original-probe-child.mjs"
      }
    })
  );
  const peer = path.join(
    target,
    "lib/media-node/test/complete-probe-child.mjs"
  );
  requireValue(
    (await readFile(peer, "utf8")).startsWith("#!/usr/bin/env node\n"),
    "missing executable peer shebang"
  );
  await chmod(peer, 493);
  const inventory = await Promise.all(
    (await files(target)).map(
      (file) => pin(target, path.relative(target, file))
    )
  );
  requireValue(
    inventory.every(
      (item) => item.path.split(path.sep).every(
        (part) => !["node_modules", "packages", "src", "oracle"].includes(part)
      )
    ),
    "source-free stage inventory"
  );
  const bin = path.join(target, "owned-bin");
  await mkdir(bin);
  await symlink(peer, path.join(bin, "ffprobe"));
  return {
    root: target,
    data,
    peer,
    bin,
    inventory,
    entry: path.join(
      target,
      "lib/media-node/test/complete-probe-installed.mjs"
    ),
    signalEntry: path.join(
      target,
      "lib/media-node/test/complete-probe-signal-entry.mjs"
    )
  };
}
async function verify(root, out, phase, requiredPlatform) {
  platform(process.platform, requiredPlatform);
  requireValue(
    ["all", "source", "installed"].includes(phase),
    "unsupported complete-probe phase"
  );
  await mkdir(out, { recursive: true });
  const before = await provenance(root);
  await writeFile(
    path.join(out, "provenance.json"),
    JSON.stringify(before, null, 2)
  );
  const identities = await tools(out);
  const expected = await observerIdentities(root);
  let observed = [];
  if (phase !== "installed") {
    const report = path.join(out, "vitest.json");
    const node = identities["node"];
    if (node === void 0) throw new Error("missing actual Node");
    const result = await command(
      text(node["executable"]),
      [
        path.join(root, "node_modules/vitest/vitest.mjs"),
        "run",
        "--maxWorkers=1",
        ...testFiles.map(
          (name) => path.join(root, "packages/media-node/test", name)
        ),
        "--reporter=json",
        `--outputFile=${report}`
      ],
      root,
      path.join(out, "observers-command.json")
    );
    equal(result.exit, 0, "complete-probe observers failed");
    observed = observers(await json(report), expected);
  }
  const actual = phase === "source" ? null : await installed(await stage(root, before), out, identities);
  await preserve(root, before);
  for (const identity of Object.values(identities))
    equal(
      hash(await readFile(text(identity["executable"]))),
      identity["sha256"],
      "runtime/tool binary changed"
    );
  await writeFile(
    path.join(out, "report.json"),
    JSON.stringify(
      {
        ok: true,
        phase,
        platform: process.platform,
        identities,
        observers: observed,
        installed: actual,
        preservation: true,
        nativeLinuxAcceptance: false,
        localLinux: "UNEXECUTED BY USER POLICY"
      },
      null,
      2
    )
  );
  console.log(
    JSON.stringify({ ok: true, phase, observers: observed.length, out })
  );
}
async function main() {
  const argument = (name) => {
    const index = process.argv.indexOf(name), value = index === -1 ? void 0 : process.argv[index + 1];
    if (value === void 0) throw new TypeError(`missing ${name}`);
    return value;
  };
  await verify(
    process.cwd(),
    path.resolve(argument("--out")),
    argument("--phase"),
    argument("--require-platform")
  );
}
if (import.meta.main) await main();
export {
  stage,
  tools,
  verify
};
