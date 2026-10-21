// packages/media-node/src/complete-probe-verification/installed.ts
import { spawn } from "node:child_process";
import { once } from "node:events";
import { buffer } from "node:stream/consumers";
import { mkdir, readFile, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import { setTimeout } from "node:timers/promises";
import { validateCase } from "./cases.mjs";
import {
  equal,
  hash,
  json,
  record,
  requireValue,
  rows,
  signalReceipt,
  text,
  checkPins,
  files,
  compare,
  scalars
} from "./receipts.mjs";
async function command(executable, argv, cwd, out, env = process.env, interact) {
  const child = spawn(executable, [...argv], {
    cwd,
    env,
    stdio: ["ignore", "pipe", "pipe"],
    timeout: 24e4,
    killSignal: "SIGKILL"
  });
  const closed = once(child, "close"), stdout = buffer(child.stdout), stderr = buffer(child.stderr);
  try {
    if (interact !== void 0) await interact(child);
    await closed;
    const result = {
      exit: child.exitCode,
      signal: child.signalCode,
      stdout: (await stdout).toString("utf8"),
      stderr: (await stderr).toString("utf8")
    };
    await writeFile(
      out,
      JSON.stringify({ executable, argv, cwd, ...result }, null, 2)
    );
    return result;
  } catch (error) {
    child.kill("SIGKILL");
    await Promise.allSettled([closed, stdout, stderr]);
    throw error;
  }
}
async function present(file) {
  for (let i = 0; i < 600; i++) {
    try {
      await readFile(file);
      return;
    } catch (error) {
      if (!(error instanceof Error) || !("code" in error) || error.code !== "ENOENT")
        throw error;
    }
    await setTimeout(5);
  }
  throw new Error(`installed handshake missing ${file}`);
}
async function checkStage(owned) {
  await checkPins(owned.root, owned.inventory);
  equal(
    (await files(path.join(owned.root, "lib"))).map(
      (file) => path.relative(owned.root, file)
    ),
    owned.inventory.filter((row) => row.path.startsWith("lib/")).map((row) => row.path).toSorted(compare),
    "extra installed output"
  );
}
async function installed(owned, evidence, identities) {
  const observations = [];
  await writeFile(
    path.join(evidence, "installed-inventory.json"),
    JSON.stringify(owned, null, 2)
  );
  const vectorFile = record(
    await json(path.join(owned.data, "raw-vectors.json"))
  );
  const modes = [
    "malformed",
    "real",
    "nonzero",
    "descriptor",
    "descriptor-wrong",
    "descriptor-eof",
    "descriptor-missing",
    "normal",
    "resistant",
    "abort",
    "late-success",
    "late-nonzero",
    "stream-stdout",
    "stream-stderr",
    "descendant",
    "preexpired",
    "preaborted",
    "abort-after-close",
    "after-return",
    "missing",
    ...rows(vectorFile["vectors"]).map((_row, index) => `raw-${String(index)}`),
    ...rows(vectorFile["controls"]).map(
      (_row, index) => `control-${String(index)}`
    )
  ];
  try {
    for (const name of ["node", "bun"]) {
      const runtime = identities[name];
      if (runtime === void 0) throw new Error("missing runtime identity");
      for (const mode of modes) {
        const dir = path.join(evidence, name, mode);
        await mkdir(dir, { recursive: true });
        const report = path.join(dir, "receipt.json"), input = path.join(owned.data, "large-tag.mp4");
        await writeFile(`${report}.prior`, "prior inode marker");
        await writeFile(`${report}.output`, "output preservation marker");
        const preserved = await Promise.all(
          [input, `${report}.prior`, `${report}.output`].map(async (file) => ({
            file,
            hash: hash(await readFile(file)),
            scalars: await scalars(file)
          }))
        );
        const selected = mode.startsWith("raw-") ? "raw" : mode.startsWith("control-") ? "control" : mode.startsWith("descriptor") ? "descriptor" : mode.startsWith("stream-") || mode === "abort" ? "resistant" : mode === "abort-after-close" || mode === "after-return" ? "late-success" : mode;
        const env = {
          ...process.env,
          PATH: mode === "real" ? process.env["PATH"] : mode === "missing" ? path.join(owned.root, "empty-bin") : `${owned.bin}:${process.env["PATH"] ?? ""}`,
          COMPLETE_PROBE_MODE: selected,
          COMPLETE_PROBE_DATA: owned.data,
          COMPLETE_PROBE_MARKER: `${report}.peer`,
          COMPLETE_PROBE_INDEX: mode.split("-", 2)[1] ?? "0",
          COMPLETE_PROBE_MAXIMUM: "256"
        };
        const result = await command(
          text(runtime["executable"]),
          [owned.entry, mode, input, report],
          owned.root,
          path.join(dir, "command.json"),
          env
        );
        equal(
          result.exit,
          0,
          `installed ${name}/${mode} entry failed: ${result.stderr}`
        );
        equal(result.stdout, "", "unexpected installed stdout");
        equal(result.stderr, "", "unexpected installed stderr");
        const receipt = await json(report);
        const observedRuntime = record(record(receipt)["runtime"]);
        equal(observedRuntime["cwd"], owned.root, "unrelated installed cwd");
        equal(
          rows(observedRuntime["argv"])[1],
          owned.entry,
          "actual emitted entry argv"
        );
        await validateCase(receipt, mode, report, runtime, owned.data);
        for (const before of preserved) {
          equal(
            hash(await readFile(before.file)),
            before.hash,
            "source/prior/output bytes changed"
          );
          equal(
            await scalars(before.file),
            before.scalars,
            "source/prior/output scalars changed"
          );
        }
        observations.push({
          name,
          mode,
          receipt,
          command: result,
          preservation: preserved
        });
      }
      const signalModes = [
        "normal",
        "resistant",
        "interrupt",
        "repeat",
        "stream-first",
        "embedded-pre",
        "embedded-late",
        "default-late",
        "default-late-once",
        "default-late-on"
      ];
      for (const mode of signalModes)
        for (let repeat = 0; repeat < (mode === "normal" || mode === "resistant" ? 3 : 1); repeat++) {
          const dir = path.join(
            evidence,
            name,
            `signal-${mode}-${String(repeat)}`
          );
          await mkdir(dir, { recursive: true });
          const report = path.join(dir, "receipt.json");
          const input = path.join(owned.data, "large-tag.mp4");
          await writeFile(`${report}.prior`, "prior inode marker");
          await writeFile(`${report}.output`, "output preservation marker");
          const preserved = await Promise.all(
            [input, `${report}.prior`, `${report}.output`].map(
              async (file) => ({
                file,
                hash: hash(await readFile(file)),
                scalars: await scalars(file)
              })
            )
          );
          const entryMode = mode === "interrupt" || mode === "repeat" ? "resistant" : mode;
          const result = await command(
            text(runtime["executable"]),
            [
              owned.signalEntry,
              entryMode,
              report,
              path.join(owned.data, "large-tag.mp4")
            ],
            owned.root,
            path.join(dir, "command.json"),
            {
              ...process.env,
              PATH: `${owned.bin}:${process.env["PATH"] ?? ""}`,
              COMPLETE_PROBE_DATA: owned.data
            },
            async (child) => {
              await present(`${report}.ready`);
              requireValue(
                child.kill(mode === "interrupt" ? "SIGINT" : "SIGTERM"),
                "actual external signal delivery"
              );
              if (mode === "repeat") {
                await setTimeout(30);
                requireValue(
                  child.kill("SIGTERM"),
                  "second external TERM delivery"
                );
              }
              if (!(mode.startsWith("embedded") || mode.startsWith("default")) || mode.endsWith("once")) {
                return;
              }
              await present(`${report}.again`);
              requireValue(
                child.kill("SIGTERM"),
                "second foreign signal delivery"
              );
            }
          );
          const receipt = record(await json(report));
          signalReceipt(
            receipt,
            entryMode,
            result,
            mode === "interrupt" ? "SIGINT" : "SIGTERM",
            mode === "repeat" ? 2 : 1
          );
          equal(
            receipt["runtime"],
            runtime["version"],
            "wrong actual signal runtime"
          );
          for (const before of preserved) {
            equal(
              hash(await readFile(before.file)),
              before.hash,
              "signal source/prior/output bytes changed"
            );
            equal(
              await scalars(before.file),
              before.scalars,
              "signal source/prior/output scalars changed"
            );
          }
          observations.push({
            name,
            mode,
            repeat,
            receipt,
            command: result,
            preservation: preserved
          });
        }
    }
    await checkStage(owned);
    return { stage: owned, observations };
  } finally {
    await rm(owned.root, { recursive: true, force: true });
  }
}
export {
  checkStage,
  command,
  installed
};
