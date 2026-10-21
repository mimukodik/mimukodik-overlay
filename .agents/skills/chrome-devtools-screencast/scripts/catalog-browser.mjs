/** On explicit request: [--catalog PATH] [--out PATH] [--source ID].
 * Generate offline categorized HTML, then call macOS open with one literal absolute argument.
 * Default output lives in an owned temporary directory. No network metadata fetch or shell evaluation.
 */

// packages/catalog-node/src/entries/launch.ts
import { fileURLToPath } from "node:url";
import { launchMain } from "./lib/catalog-node/launch.mjs";
process.exitCode = await launchMain(
  process.argv.slice(2),
  fileURLToPath(new URL(".", import.meta.url))
);
