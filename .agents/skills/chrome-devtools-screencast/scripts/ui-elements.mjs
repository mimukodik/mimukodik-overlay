/** Generate own-element Markdown from JSON: [--input PATH] [--out PATH] [--skill-root PATH] [--check].
 * Defaults travel with this script: assets/ui-elements.json -> references/ui-elements.md.
 * Validate exact schema1 fields, distinct IDs/parameters/references and available/planned calls before atomic replacement.
 * --check compares exact UTF-8 bytes without writing. JSON stdout; exit0generated/current,1stale/missing,2invalid/IO.
 * --help and argument syntax errors use human output. Element IDs never contain recording-time text values.
 */

// packages/catalog-node/src/entries/elements.ts
import { fileURLToPath } from "node:url";
import { elementsMain } from "./lib/catalog-node/elements/cli.mjs";
process.exitCode = elementsMain(
  process.argv.slice(2),
  fileURLToPath(new URL(".", import.meta.url))
);
