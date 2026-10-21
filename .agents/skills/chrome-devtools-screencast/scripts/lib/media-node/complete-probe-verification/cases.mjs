// packages/media-node/src/complete-probe-verification/cases.ts
import { spawn } from "node:child_process";
import { buffer } from "node:stream/consumers";
import { readFile, open } from "node:fs/promises";
import path from "node:path";
import {
  complete,
  equal,
  hash,
  json,
  record,
  requireValue,
  rows,
  publicName,
  settled
} from "./receipts.mjs";
var referenceArgv = [
  "-v",
  "error",
  "-show_streams",
  "-show_format",
  "-of",
  "json",
  "/dev/fd/3"
];
function equalBytes(actual, expected, label) {
  const view = (value) => Buffer.isBuffer(value) ? value : Buffer.from(value.buffer, value.byteOffset, value.byteLength);
  equal(actual.length, expected.length, `${label} byte length`);
  requireValue(view(actual).equals(view(expected)), `${label} raw bytes`);
}
async function captureFfprobeReference(input) {
  const handle = await open(input, "r");
  try {
    const child = spawn("ffprobe", [...referenceArgv], {
      stdio: ["pipe", "pipe", "pipe", handle.fd],
      shell: false
    });
    if (child.stdout === null || child.stderr === null)
      throw new Error("missing reference pipes");
    const failure = {};
    child.once("error", (value) => {
      failure.error = value instanceof Error ? value : new Error(String(value));
    });
    const closed = new Promise((resolve) => {
      child.once("close", () => {
        resolve();
      });
    });
    const out = buffer(child.stdout), err = buffer(child.stderr);
    child.stdin?.end();
    const [stdout, stderr] = await Promise.all([out, err]);
    await closed;
    if (failure.error !== void 0) throw failure.error;
    return { stdout, stderr, exit: child.exitCode, signal: child.signalCode };
  } finally {
    await handle.close();
  }
}
async function validateCase(value, mode, report, expectedRuntime, inputData) {
  const row = record(value), runtime = record(row["runtime"]);
  equal(row["mode"], mode, "installed case identity");
  equal(runtime["name"], expectedRuntime["name"], "wrong installed runtime");
  equal(
    runtime["version"],
    expectedRuntime["version"],
    "wrong installed version"
  );
  equal(
    runtime["platform"],
    expectedRuntime["platform"],
    "wrong installed platform"
  );
  equal(row["publicName"], publicName, "public-name raw specifier");
  equal(
    row["peerRuntime"],
    mode === "real" ? "ffprobe" : "node-shebang",
    "honest peer runtime"
  );
  for (const key of [
    "publicImport",
    "callableIdentity",
    "failureIdentity",
    "fdOpenDuringSettlement",
    "callerFdClosed",
    "unrelatedFdClosed",
    "observerRestored"
  ])
    equal(row[key], true, `installed ${key}`);
  equal(row["unhandled"], [], "installed unhandled rejection");
  equal(
    row["aborted"],
    [
      "abort",
      "preaborted",
      "abort-after-close",
      "after-return",
      "stream-stdout",
      "stream-stderr"
    ].includes(mode),
    "caller AbortSignal ownership"
  );
  const children = rows(row["children"]);
  for (const child of children) settled(child);
  if (mode === "descriptor-missing") {
    equal(row["adapterFd"], 1e6, "high positive missing descriptor");
    equal(
      row["missingFdAbsentBefore"],
      true,
      "missing descriptor not independently EBADF before call"
    );
    equal(
      row["missingFdAbsentAfter"],
      true,
      "missing descriptor not independently EBADF after call"
    );
  }
  const noChild = mode === "preexpired" || mode === "preaborted";
  equal(
    children.length,
    noChild || mode === "descriptor-missing" || mode === "missing" ? 0 : 1,
    "actual installed child inventory"
  );
  const stdout = await readFile(`${report}.stdout`), stderr = await readFile(`${report}.stderr`);
  const failure = [
    "normal",
    "resistant",
    "descendant",
    "late-success",
    "late-nonzero",
    "preexpired"
  ].includes(mode) ? "deadline" : ["abort", "preaborted", "abort-after-close"].includes(mode) ? "aborted" : mode.startsWith("stream-") ? "stream" : mode === "missing" || mode === "descriptor-missing" ? "spawn" : null;
  equal(row["kind"], failure, `installed ${mode} failure origin`);
  if (failure === null) {
    complete(row["complete"], stdout, stderr);
    const receipt = record(row["complete"]);
    equal(
      record(receipt["descriptor"])["parentFd"],
      row["adapterFd"],
      "actual borrowed parent FD"
    );
    equal(
      receipt["exit"],
      mode === "nonzero" ? 7 : 0,
      "installed complete status"
    );
    equal(receipt["signal"], null, "unexpected complete child signal");
    switch (mode) {
      case "real": {
        const reference = await captureFfprobeReference(
          path.join(inputData, "large-tag.mp4")
        );
        requireValue(
          reference.exit === 0 && reference.signal === null,
          "reference ffprobe status"
        );
        requireValue(reference.stderr.length === 0, "reference ffprobe stderr");
        requireValue(
          reference.stdout.length > 1024 * 1024,
          "reference ffprobe output below 1 MiB"
        );
        equalBytes(stdout, reference.stdout, "independent current ffprobe");
        equal(
          stdout.length,
          reference.stdout.length,
          "independent large ffprobe length"
        );
        equal(
          hash(stdout),
          hash(reference.stdout),
          "independent large ffprobe hash"
        );
        equal(stderr.length, 0, "real ffprobe stderr");
        break;
      }
      case "nonzero": {
        equal(
          stdout,
          await readFile(path.join(inputData, "nonzero-peer.stdout")),
          "independent nonzero stdout"
        );
        equal(
          stderr,
          await readFile(path.join(inputData, "nonzero-peer.stderr")),
          "independent nonzero stderr"
        );
        const suffix = Array.from(stderr.toString("utf8")).slice(-2e3).join("");
        equal(
          Buffer.from(suffix),
          await readFile(path.join(inputData, "stderr-suffix.txt")),
          "independent Unicode suffix"
        );
        equal(
          Buffer.from(`ffprobe failed: ${suffix}`),
          await readFile(path.join(inputData, "stderr-diagnostic.txt")),
          "independent diagnostic"
        );
        break;
      }
      case "malformed": {
        equal(
          stdout,
          Buffer.concat([
            Buffer.from(
              String.raw`{"duplicate":1,"duplicate":2,"nan":NaN,"surrogate":"\ud800","pad":"`
            ),
            Buffer.alloc(11e5, 120),
            Buffer.from('"} trailing')
          ]),
          "independent large trailing malformed stdout"
        );
        equal(
          stderr,
          Buffer.alloc(11e5, 101),
          "independent large trailing malformed stderr"
        );
        break;
      }
      default:
        if (mode.startsWith("descriptor")) {
          const decoded = JSON.parse(stdout.toString("utf8")), actual = record(decoded);
          const identity = record(
            row[mode === "descriptor-wrong" ? "otherIdentity" : "expectedFd"]
          );
          for (const key of ["dev", "ino", "size"])
            equal(actual[key], identity[key], `actual FD ${key}`);
          equal(
            actual["first"],
            mode === "descriptor" ? Buffer.from("56789ab").toString("hex") : mode === "descriptor-eof" ? "" : Buffer.from("prior i").toString("hex"),
            "actual FD sequential offset"
          );
          if (mode === "descriptor") {
            equal(row["next"], "cdefghijk", "shared FD next offset");
            requireValue(
              !rows(actual["inodes"]).includes(
                `${String(record(row["otherIdentity"])["dev"])}:${String(record(row["otherIdentity"])["ino"])}`
              ),
              "unrelated FD inherited"
            );
          }
        } else if (mode === "after-return")
          equal(
            stdout.toString(),
            "late stdout sentinel",
            "after-return immutable success"
          );
        else if (mode.startsWith("raw-") || mode.startsWith("control-")) {
          const group = mode.startsWith("raw-") ? "vectors" : "controls", index = Number(mode.split("-", 2)[1]);
          const vectors = record(
            await json(path.join(inputData, "raw-vectors.json"))
          );
          equal(
            stdout.toString("hex"),
            record(rows(vectors[group])[index])["hex"],
            "independent raw vector bytes"
          );
        }
    }
  } else {
    equal(row["complete"], void 0, "failure fabricated complete receipt");
    if (mode.startsWith("stream-"))
      equal(row["sentinelPreserved"], true, "first stream sentinel provenance");
    if (["resistant", "stream-stdout", "stream-stderr"].includes(mode))
      equal(record(children[0])["signal"], "SIGKILL", "actual resistant KILL");
    if (mode === "descendant") {
      equal(
        row["beforeExit"],
        { exit: 0, stdoutClosed: false, settled: false },
        "exit-before-EOF boundary"
      );
      equal(
        row["descendantAliveAtSettlement"],
        true,
        "descendant falsely reaped"
      );
      equal(row["descendantExpired"], true, "finite descendant expiry");
    }
  }
}
export {
  captureFfprobeReference,
  equalBytes,
  referenceArgv,
  validateCase
};
