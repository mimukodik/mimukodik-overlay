/** On explicit request: [--catalog PATH] [--out PATH] [--source ID].
 * Generate offline categorized HTML, then call macOS open with one literal absolute argument.
 * Default output lives in an owned temporary directory. No network metadata fetch or shell evaluation.
 */
import {
  catalogMain
} from "./lib/chunks/chunk-2K7GYCV2.mjs";
import {
  CatalogError
} from "./lib/chunks/chunk-KJLOEYC2.mjs";
import "./lib/chunks/chunk-4QLN7LVI.mjs";
import "./lib/chunks/chunk-VLJG4HCQ.mjs";

// skill/catalog-node/src/entries/launch.ts
import { fileURLToPath } from "node:url";

// skill/catalog-node/src/launch.ts
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import nodePath from "node:path";
import { spawnSync } from "node:child_process";
function launchMain(argv, scriptsRoot) {
  let catalog = nodePath.resolve(scriptsRoot, "../assets/catalog/catalog.json");
  let output = "";
  let source = "";
  try {
    for (let index = 0; index < argv.length; index += 2) {
      const flag = argv[index];
      if (!["--catalog", "--out", "--source"].includes(flag ?? ""))
        throw new CatalogError("unknown option");
      const value = argv[index + 1];
      if (value === void 0) throw new CatalogError("option needs a value");
      if (flag === "--catalog") catalog = value;
      else if (flag === "--out") output = value;
      else source = value;
    }
  } catch (error) {
    if (!(error instanceof CatalogError)) throw error;
    process.stdout.write(
      JSON.stringify({ schema_version: 1, error: error.message }) + "\n"
    );
    return 2;
  }
  if (output === "")
    output = nodePath.join(
      mkdtempSync(nodePath.join(tmpdir(), "screencast-catalog.")),
      "catalog.html"
    );
  output = nodePath.resolve(output);
  const args = ["--catalog", catalog, "html", "--out", output];
  if (source !== "") args.push("--source", source);
  const code = catalogMain(args, { scriptsRoot });
  if (code !== 0 && !Number.isNaN(code)) return code;
  const opened = spawnSync("open", [output], {
    stdio: "inherit",
    shell: false
  });
  if (opened.error !== void 0) {
    process.stderr.write(opened.error.message + "\n");
    return 1;
  }
  return opened.status ?? 1;
}

// skill/catalog-node/src/entries/launch.ts
process.exitCode = launchMain(
  process.argv.slice(2),
  fileURLToPath(new URL(".", import.meta.url))
);
