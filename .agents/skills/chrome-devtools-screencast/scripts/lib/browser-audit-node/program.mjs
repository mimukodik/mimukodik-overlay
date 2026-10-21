// packages/browser-audit-node/src/program.ts
import { readFile } from "node:fs/promises";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { evaluate } from "./cdp.mjs";
function programPath() {
  const here = fileURLToPath(import.meta.url), source = path.join("packages", "browser-audit-node", "src", "program.ts");
  return here.endsWith(source) ? path.resolve(
    path.dirname(here),
    "../../../skills/chrome-devtools-screencast/scripts/lib/browser-audit-node/page/api.js"
  ) : fileURLToPath(new URL("page/api.js", import.meta.url));
}
async function expression(operation, data) {
  const code = await readFile(programPath(), "utf8");
  return invocation(code, operation, data);
}
function invocation(code, operation, data) {
  return "(" + code + ")(" + JSON.stringify(operation) + "," + (data === void 0 ? "null" : JSON.stringify(data)) + ")";
}
function embeddedObservation(record) {
  return invocation(readFileSync(programPath(), "utf8"), "embedded", record);
}
async function page(client, operation, data) {
  return evaluate(client, await expression(operation, data), true);
}
export {
  embeddedObservation,
  expression,
  page,
  programPath
};
