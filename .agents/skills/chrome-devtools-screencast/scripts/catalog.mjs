/** Metadata-only offline catalog, Node26+. JSON stdout; exits0success/2invalid/3network.
 * --catalog PATH before search|show|sources|refresh|validate|check-usage|html|import-translations|mark-used.
 * search: --query '' --source --kind --tag --used any --license-access --compatibility --limit5 --role.
 * show ID; refresh [--source ID ...]; html --out PATH [--source ID]; check-usage [--root PATH].
 * import-translations --file PATH; mark-used ID --file PATH --function NAME --relationship adapted|inspired --detail TEXT [--root PATH].
 * Defaults travel with this installed script. Refresh pins metadata reads to one commit and publishes atomically.
 */

// packages/catalog-node/src/entries/catalog.ts
import { fileURLToPath } from "node:url";
import { catalogMain } from "./lib/catalog-node/cli.mjs";
process.exitCode = await catalogMain(process.argv.slice(2), {
  scriptsRoot: fileURLToPath(new URL(".", import.meta.url))
});
