// packages/story-node/test/fixtures/fault-child.ts
import fs from "node:fs";
import { pathToFileURL } from "node:url";
import { isObject, str } from "../data.mjs";
var apiGuard = (value) => isObject(value) && typeof value["buildFile"] === "function" && typeof value["prepareUsedStory"] === "function";
var script = str(process.argv[2], "script");
var mode = str(process.argv[3], "mode");
var input = str(process.argv[4], "input");
var out = str(process.argv[5], "out");
var loaded = await import(pathToFileURL(script).href);
if (!apiGuard(loaded)) throw new Error("installed API missing");
fs.renameSync = () => {
  process.kill(process.pid, "SIGTERM");
};
if (mode === "build") loaded.buildFile(input, { out });
else if (mode === "prepare") {
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  loaded.prepareUsedStory(data, { out });
} else throw new Error("unknown fault mode");
