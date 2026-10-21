/** Audit saved visual targets: [--catalog PATH] [--source ID] --out DETAILS.json
 * [--apply] [--import-report REPORT.json]. JSON summary stdout; full evidence in out.
 * Validate the complete imported report before writing, even without apply. Exit0audited/2invalid.
 */

// packages/catalog-node/src/entries/links.ts
import { fileURLToPath } from "node:url";
import { linksMain } from "./lib/catalog-node/links/cli.mjs";
process.exitCode = await linksMain(
  process.argv.slice(2),
  fileURLToPath(new URL(".", import.meta.url))
);
