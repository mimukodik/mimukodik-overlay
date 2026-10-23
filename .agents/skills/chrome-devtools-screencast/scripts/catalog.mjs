/** Metadata-only offline catalog, Node26+. JSON stdout; exits0success/2invalid.
 * --catalog PATH before search|show|sources|validate|html.
 * search: --query '' --source --kind --tag --used any --license-access --compatibility --limit5 --role.
 * show ID; html --out PATH [--source ID].
 * Defaults travel with this installed script.
 */
import {
  catalogMain
} from "./lib/chunks/chunk-2K7GYCV2.mjs";
import "./lib/chunks/chunk-KJLOEYC2.mjs";
import "./lib/chunks/chunk-4QLN7LVI.mjs";
import "./lib/chunks/chunk-VLJG4HCQ.mjs";

// skill/catalog-node/src/entries/catalog.ts
import { fileURLToPath } from "node:url";
process.exitCode = catalogMain(process.argv.slice(2), {
  scriptsRoot: fileURLToPath(new URL(".", import.meta.url))
});
