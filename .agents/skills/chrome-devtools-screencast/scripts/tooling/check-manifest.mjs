/** check-manifest.mjs MANIFEST: validate untrusted manifest shape; exit 2 on invalid input. */

// packages/repository-tooling/src/build/inspect-cli.ts
import { readFile } from "node:fs/promises";
import { parseManifest } from "../lib/repository-tooling/manifest.mjs";
var file = process.argv[2];
if (file === void 0 || process.argv.length !== 3) {
  process.stderr.write("Usage: check-manifest.mjs MANIFEST\n");
  process.exitCode = 2;
} else {
  try {
    const result = parseManifest(await readFile(file, "utf8"));
    if (!result.ok) throw new Error(result.error);
    process.stdout.write(
      `${JSON.stringify({ inputs: result.value.inputs.length, outputs: result.value.outputs.length })}
`
    );
  } catch (error) {
    process.stderr.write(
      `${error instanceof Error ? error.message : "Invalid manifest"}
`
    );
    process.exitCode = 2;
  }
}
