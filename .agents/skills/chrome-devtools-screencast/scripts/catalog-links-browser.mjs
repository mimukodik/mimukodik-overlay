#!/usr/bin/env node
/** Browser verification for catalog demos; Node26.10.0.
 * node catalog-links-browser.mjs --catalog PATH --audit HTTP_REPORT.json --endpoint http://127.0.0.1:PORT --out BROWSER_REPORT.json
 * [--limit1..1000] [--status all|unverified] [--mode native|embed] [--html GENERATED.html]
 * Endpoint MUST be an owned disposable Chrome, never the shared recorder/profile.
 * Exact title/payload, ready positive-duration advancing playback or nested exact-content motion is required.
 * Source-bound disposable modal probes never mark production preview evidence verified provisionally.
 */

// packages/browser-audit-node/src/entries/links.ts
import { pathToFileURL } from "node:url";
import { run } from "./lib/browser-audit-node/links.mjs";
import { message } from "./lib/browser-audit-node/data.mjs";
import { assessBrowser, assessEmbed } from "./lib/browser-audit-node/assessment.mjs";
import { connect, nestedClient } from "./lib/browser-audit-node/cdp.mjs";
import { inspect, inspectEmbed } from "./lib/browser-audit-node/inspect.mjs";
import { auditBindings } from "./lib/browser-audit-node/bindings.mjs";
import { installAuditProbe } from "./lib/browser-audit-node/audit-probe.mjs";
import { embedReport, run as run2 } from "./lib/browser-audit-node/links.mjs";
import { embeddedObservation } from "./lib/browser-audit-node/program.mjs";
if (process.argv[1] !== void 0 && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    console.log(JSON.stringify(await run(process.argv.slice(2))));
  } catch (error) {
    console.log(JSON.stringify({ schema_version: 1, error: message(error) }));
    process.exitCode = 2;
  }
}
export {
  assessBrowser,
  assessEmbed,
  auditBindings,
  connect,
  embedReport,
  embeddedObservation,
  inspect,
  inspectEmbed,
  installAuditProbe,
  nestedClient,
  run2 as run
};
