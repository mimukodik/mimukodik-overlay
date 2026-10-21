/** Push-event guard. Event range and dependency installation are owned typed logic. */

// packages/repository-tooling/src/ci/changelog-guard.ts
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import nodePath from "node:path";
import { installRelease } from "../lib/repository-tooling/changelog/dependency.mjs";
import { loadParser } from "../lib/repository-tooling/changelog/parser.mjs";
import { guard } from "../lib/repository-tooling/changelog/runtime.mjs";

// packages/repository-tooling/src/ci/push-range.ts
function pushRange(before, after) {
  if (before === void 0 || after === void 0 || !/^[a-f0-9]{40}$/.test(before) || !/^[a-f0-9]{40}$/.test(after))
    throw new TypeError("Expected before and after commit SHAs");
  return /^0+$/.test(before) ? after : `${before}..${after}`;
}

// packages/repository-tooling/src/ci/changelog-guard.ts
var { resolve } = nodePath;
var directory = await mkdtemp(resolve(tmpdir(), "changelog-release-"));
try {
  const range = pushRange(
    process.env["GUARD_BEFORE"],
    process.env["GUARD_AFTER"]
  );
  await installRelease(process.cwd(), directory);
  process.exitCode = await guard(
    range,
    loadParser(directory),
    process.cwd(),
    console.log
  );
} catch (error) {
  console.error(
    `::error title=changelog-guard setup failed::${error instanceof Error ? error.message : String(error)}`
  );
  process.exitCode = 1;
} finally {
  await rm(directory, { recursive: true, force: true });
}
