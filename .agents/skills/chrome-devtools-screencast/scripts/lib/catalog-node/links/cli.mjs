// packages/catalog-node/src/links/cli.ts
import { mkdirSync, writeFileSync } from "node:fs";
import nodePath from "node:path";
import { argumentsFor, option, optional } from "../arguments.mjs";
import { message } from "../errors.mjs";
import { atomicWrite, readJson } from "../io.mjs";
import { integer, jsonText } from "../json.mjs";
import { objectValue } from "../fields.mjs";
import { audit } from "./http-audit.mjs";
import { applyReport } from "./import.mjs";
import { LINKS_HELP } from "../help.mjs";
async function linksMain(argv, scriptsRoot, stdout = (text) => process.stdout.write(text + "\n"), fetch) {
  if (argv.includes("--help") || argv.includes("-h")) {
    stdout(LINKS_HELP);
    return 0;
  }
  try {
    const { values, positionals } = argumentsFor(argv, {
      strings: ["catalog", "source", "out", "import-report"],
      booleans: ["apply"]
    });
    if (positionals.length !== 0) throw new Error("unrecognized arguments");
    const catalogPath = option(
      values,
      "catalog",
      nodePath.resolve(scriptsRoot, "../assets/catalog/catalog.json")
    );
    const output = option(values, "out");
    const source = optional(values, "source");
    const data = readJson(catalogPath);
    const incoming = optional(values, "import-report");
    const report = objectValue(
      incoming === null ? await audit(data, source, fetch) : readJson(incoming),
      "audit report"
    );
    const updated = applyReport(data, report, source);
    mkdirSync(nodePath.dirname(output), { recursive: true });
    writeFileSync(output, jsonText(report, 2) + "\n");
    const applied = values["apply"] === true;
    if (applied) atomicWrite(catalogPath, updated);
    const rows = Array.isArray(report["results"]) ? report["results"] : [];
    const counts = Object.fromEntries(
      ["verified", "invalid", "unverified", "restricted"].map((status) => [
        status,
        rows.filter((row) => objectValue(row, "audit row")["status"] === status).length
      ])
    );
    stdout(
      jsonText(
        {
          schema_version: 1,
          command: "audit-links",
          records: integer(report["records"]),
          unique_targets: integer(report["unique_targets"]),
          counts,
          details: nodePath.resolve(output),
          applied
        },
        void 0,
        true
      )
    );
    return 0;
  } catch (error) {
    stdout(
      jsonText(
        {
          schema_version: 1,
          error: Array.from(message(error)).slice(0, 1e3).join("")
        },
        void 0,
        true
      )
    );
    return 2;
  }
}
export {
  linksMain
};
