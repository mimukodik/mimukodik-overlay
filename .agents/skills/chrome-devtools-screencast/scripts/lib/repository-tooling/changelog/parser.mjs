// packages/repository-tooling/src/changelog/parser.ts
import { createRequire } from "node:module";
import nodePath from "node:path";
import { isRecord } from "../../contracts/core.mjs";
var { resolve } = nodePath;
function callable(value) {
  return typeof value === "function";
}
function constructible(value) {
  return typeof value === "function";
}
function loadParser(directory) {
  const require2 = createRequire(import.meta.url);
  const parser = require2(
    resolve(directory, "node_modules/release-please/build/src/commit.js")
  );
  const writer = require2(
    resolve(
      directory,
      "node_modules/release-please/build/src/changelog-notes/default.js"
    )
  );
  if (!isRecord(parser) || !callable(parser["parseConventionalCommits"]) || !isRecord(writer) || !constructible(writer["DefaultChangelogNotes"]))
    throw new TypeError(
      "Invalid release-please parser or changelog writer exports"
    );
  const parse = parser["parseConventionalCommits"];
  const builder = new writer["DefaultChangelogNotes"]();
  if (!isRecord(builder) || !callable(builder["buildNotes"]))
    throw new TypeError("Invalid release-please notes builder");
  const build = builder["buildNotes"].bind(builder);
  return {
    parse(message) {
      let parsed;
      try {
        parsed = parse([{ sha: "probe", message }]);
      } catch {
        return [];
      }
      if (!Array.isArray(parsed)) throw new TypeError("Invalid parsed commits");
      return parsed.map((value) => {
        if (!isRecord(value) || typeof value["message"] !== "string")
          throw new TypeError("Invalid parsed commit message");
        return { message: value["message"], value };
      });
    },
    async notes(commits) {
      const value = await build(
        commits.map((commit) => commit.value),
        {
          host: "https://github.com",
          owner: "o",
          repository: "r",
          version: "0.0.0",
          previousTag: "v0.0.0",
          currentTag: "v0.0.0"
        }
      );
      if (typeof value !== "string")
        throw new TypeError("Invalid release-please notes response");
      return value;
    }
  };
}
export {
  loadParser
};
