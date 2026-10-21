#!/usr/bin/env node
/** Measure actual computed catalog color contrast; Node26.10.0.
 * node catalog-contrast.mjs --endpoint http://127.0.0.1:PORT --url file:///PATH --out REPORT.json
 * Owned disposable Chrome only. HU/EN, grid/list, hover/focus/selected and original descriptions.
 * Current verified modal targets only; absent controls have explicit skips.
 * HTTP headers/body share one 20s deadline. Exit0 colors pass,1 contrast failures,2 input/browser errors.
 * Enhanced text targets7/4.5 and necessary nontext3; colors only, not full WCAG conformance.
 */

// packages/browser-audit-node/src/entries/contrast.ts
import { pathToFileURL } from "node:url";
import { run } from "./lib/browser-audit-node/contrast.mjs";
import { truthy, message } from "./lib/browser-audit-node/data.mjs";
import { run as run2 } from "./lib/browser-audit-node/contrast.mjs";
import {
  rgba,
  blend,
  luminance,
  contrast,
  threshold,
  evaluateColor
} from "./lib/browser-audit-node/colors.mjs";
import { probe } from "./lib/browser-audit-node/probe.mjs";
import { coverage } from "./lib/browser-audit-node/coverage.mjs";
import { exercise } from "./lib/browser-audit-node/exercise.mjs";
import { fetchJSON } from "./lib/browser-audit-node/http.mjs";
if (process.argv[1] !== void 0 && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const result = await run(process.argv.slice(2));
    console.log(JSON.stringify(result));
    process.exitCode = truthy(result["failures"]) ? 1 : 0;
  } catch (error) {
    console.log(JSON.stringify({ schema_version: 1, error: message(error) }));
    process.exitCode = 2;
  }
}
export {
  blend,
  contrast,
  coverage,
  evaluateColor,
  exercise,
  fetchJSON,
  luminance,
  probe,
  rgba,
  run2 as run,
  threshold
};
