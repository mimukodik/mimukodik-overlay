// packages/story-node/src/verification/bindings.ts
import fs from "node:fs";
import path from "node:path";
import { array, record, str, integer, digest, same } from "../data.mjs";
var PINS = {
  "method-map": "6fd6a9b29665aad49d2db9b500618a6eb8f19566508a143f9b3cd1484a272b3a",
  "observer-bindings": "71aaaa8c68ff0e63cb7fc379ef5860dc677d5efea15df2cc7a5aeee0e4f7ad0b",
  "additional-observers": "1da630d7d576a6b52b6604336ae55fddbdb3c24964ef30f4440e0b0d3be1ae91",
  "expected-observers": "068216d33a10efab0c5221345bf0d2e9195d4d2ebc17e70a42b8e2e2a05e12b2"
};
function read(root, file) {
  const resolved = path.resolve(root, file);
  if (!resolved.startsWith(path.resolve(root) + path.sep))
    throw new TypeError("Unsafe binding path");
  return fs.readFileSync(resolved, "utf8");
}
function pinned(root, name) {
  const text = read(root, `packages/story-node/test/${name}.json`);
  if (digest(text) !== PINS[name])
    throw new TypeError(`Changed reviewed story ${name}`);
  const value = JSON.parse(text);
  return value;
}
function verifyBindings(root) {
  const document = record(pinned(root, "observer-bindings"), "bindings");
  pinned(root, "method-map");
  const expected = pinned(root, "expected-observers");
  const additional = pinned(root, "additional-observers");
  const sources = /* @__PURE__ */ new Map();
  for (const value of array(document["sources"], "sources")) {
    const source = record(value, "source"), file = str(source["file"], "file"), text = read(root, file);
    if (digest(text) !== str(source["sha256"], "sha256"))
      throw new TypeError(`Changed reviewed source: ${file}`);
    sources.set(file, text);
  }
  const range = (value) => {
    const row = record(value, "range"), file = str(row["file"], "file"), text = sources.get(file);
    const start = integer(row["start"], "start"), end = integer(row["end"], "end");
    if (text === void 0 || end <= start || text.slice(start, end) !== row["text"] || digest(text) !== row["sha256"] || text.slice(0, start).split("\n").length !== row["line"])
      throw new TypeError(`Changed source range: ${file}`);
    str(row["nodeKind"], "node kind");
    return { file, start, end };
  };
  const owners = /* @__PURE__ */ new Map();
  for (const value of array(document["owners"], "owners")) {
    const row = record(value, "owner"), id = str(row["id"], "owner id");
    if (owners.has(id)) throw new TypeError("Duplicate owner");
    owners.set(id, range(row["range"]));
  }
  const checkOwned = (value, field) => {
    const row = record(value, "binding"), selected = range(row[field]), owner = owners.get(str(row["owner"], "owner"));
    if (owner === void 0 || owner.file !== selected.file || owner.start > selected.start || owner.end < selected.end)
      throw new TypeError("Misowned story binding");
  };
  const observers = array(document["observers"], "observers"), retained = array(document["retained"], "retained");
  if (observers.length !== 407 || retained.length !== 459)
    throw new TypeError("Incomplete story binding inventory");
  for (const value of observers) checkOwned(value, "range");
  for (const value of retained) checkOwned(value, "after");
  const runtime = record(document["runtime"], "runtime");
  const originals = array(runtime["original"], "original");
  if (originals.length !== 151 || !same(
    originals.map((value) => str(record(value, "identity")["fullName"], "fullName")).toSorted((a, b) => a === b ? 0 : a < b ? -1 : 1),
    array(expected, "expected").map((value) => str(value, "expected name")).toSorted((a, b) => a === b ? 0 : a < b ? -1 : 1)
  ) || !same(runtime["additional"], additional))
    throw new TypeError("Changed original/additional story inventory");
  return { methods: 66, assertions: observers.length, runtime };
}
function verifyRuntime(root, raw, inventory) {
  const runtime = record(inventory, "runtime"), originals = array(runtime["original"], "original"), additional = array(runtime["additional"], "additional");
  const key = (value) => {
    const row = record(value, "identity");
    return JSON.stringify([
      str(row["file"], "file"),
      str(row["fullName"], "fullName")
    ]);
  };
  const expected = [...originals, ...additional].map(key);
  if (originals.length !== 151 || additional.length !== 37 || new Set(expected).size !== 188)
    throw new TypeError("Overlapping or incomplete runtime inventories");
  const observed = [], names = [];
  const report = record(raw, "vitest");
  if (report["success"] !== true || report["numFailedTests"] !== 0 || report["numPendingTests"] !== 0)
    throw new TypeError("Story report did not pass completely");
  for (const value of array(report["testResults"], "results")) {
    const result = record(value, "result"), file = path.relative(root, str(result["name"], "result file")).split(path.sep).join("/");
    for (const assertion of array(result["assertionResults"], "assertions")) {
      const row = record(assertion, "assertion"), fullName = str(row["fullName"], "fullName");
      if (row["status"] !== "passed")
        throw new TypeError(`Story case did not pass: ${fullName}`);
      observed.push(key({ file, fullName }));
      names.push(fullName);
    }
  }
  if (observed.length !== 188 || new Set(observed).size !== 188 || expected.some((identity) => !observed.includes(identity)))
    throw new TypeError("Exact story runtime identities differ");
  return names;
}
export {
  verifyBindings,
  verifyRuntime
};
