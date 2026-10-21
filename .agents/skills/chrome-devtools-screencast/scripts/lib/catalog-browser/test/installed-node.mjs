// packages/catalog-browser/src/ordering.ts
function compareText(left, right) {
  if (left === right) return 0;
  if (left === void 0) return 1;
  if (right === void 0) return -1;
  return left < right ? -1 : 1;
}

// packages/catalog-browser/test/installed-node.ts
import { readFileSync } from "node:fs";
import * as ui from "../api.mjs";
import { isViewerPayload } from "../../contracts/catalog.mjs";
var input = JSON.parse(
  readFileSync(new URL("catalog.json", import.meta.url), "utf8")
);
if (!isViewerPayload(input)) throw new Error("Invalid installed fixture");
var selected = ui.select(input.records, ui.createState());
if (selected.total !== 491) throw new Error("Installed selection incomplete");
var routes = ["all"];
for (const role of ui.tree(input.records, input.sources)) {
  routes.push(role.id);
  for (const source of role.sources) {
    routes.push(source.id, ...source.groups.map((group) => group.id));
  }
}
for (const category of routes) {
  const state = { ...ui.createState(), category };
  const actual = ui.select(input.records, state);
  if (actual.total !== actual.records.length)
    throw new Error("Installed route count mismatch");
}
var query = ui.transition(ui.createState(), {
  type: "query",
  value: "kiemeles"
});
if (ui.transition(query, { type: "language", value: "en" }).query !== "kiemeles")
  throw new Error("Installed query lost");
if (!ui.validPlayback({
  ready: true,
  duration: 4,
  first_time: 0,
  second_time: 0.1
}))
  throw new Error("Installed proof failed");
console.log(
  JSON.stringify({
    records: selected.total,
    routes: routes.length,
    keys: Object.keys(ui).toSorted(compareText),
    runtime: process.version,
    sourceAbsent: true
  })
);
