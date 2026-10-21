// packages/repository-tooling/src/changelog/dependency.ts
import { readFile } from "node:fs/promises";
import nodePath from "node:path";
import { execFileSync } from "node:child_process";
import { isRecord } from "../../contracts/core.mjs";
var { resolve } = nodePath;
function releaseRef(workflow) {
  const ref = /googleapis\/release-please-action@([^\s]+)/.exec(workflow)?.[1];
  if (ref === void 0 || ref === "")
    throw new TypeError(
      "No googleapis/release-please-action ref in release.yml"
    );
  return ref;
}
function releaseVersion(value) {
  if (!isRecord(value) || !isRecord(value["packages"]))
    throw new TypeError("Invalid action lockfile packages");
  const entry = value["packages"]["node_modules/release-please"];
  if (!isRecord(entry) || typeof entry["version"] !== "string" || !/^\d+\.\d+\.\d+(?:[-+][\w.-]+)?$/.test(entry["version"]))
    throw new TypeError("Missing release-please version in action lockfile");
  return entry["version"];
}
async function installRelease(root, directory) {
  const ref = releaseRef(
    await readFile(resolve(root, ".github/workflows/release.yml"), "utf8")
  );
  const url = `https://raw.githubusercontent.com/googleapis/release-please-action/${ref}/package-lock.json`;
  const response = await fetch(url, { signal: AbortSignal.timeout(6e4) });
  if (!response.ok)
    throw new Error(`Could not fetch ${url}: ${String(response.status)}`);
  const lock = await response.json();
  const version = releaseVersion(lock);
  execFileSync(
    "npm",
    [
      "install",
      "--no-save",
      "--ignore-scripts",
      "--cache",
      resolve(directory, ".npm-cache"),
      "--prefix",
      directory,
      `release-please@${version}`
    ],
    { encoding: "utf8", timeout: 18e4 }
  );
  return { url, version };
}
export {
  installRelease,
  releaseRef,
  releaseVersion
};
