// packages/catalog-node/src/cli.ts
import nodePath from "node:path";
import { CatalogError, SourceError, message } from "./errors.mjs";
import { argumentsFor, option, optional } from "./arguments.mjs";
import { atomicWrite, readJson } from "./io.mjs";
import { clone, jsonText } from "./json.mjs";
import { validate } from "./schema.mjs";
import { usableRecord } from "./presentation.mjs";
import { rawBase } from "./upstream/records.mjs";
import { search } from "./search.mjs";
import { refresh } from "./refresh.mjs";
import { importTranslations } from "./translations.mjs";
import { checkUsage, markUsed } from "./usage.mjs";
import { writeHtml } from "./html.mjs";
import { catalogHelp } from "./help.mjs";
async function catalogMain(argv, context) {
  const print = context.stdout ?? ((text) => process.stdout.write(text + "\n"));
  try {
    const args = [...argv];
    if (args[0] === "--help" || args[0] === "-h") {
      print(catalogHelp());
      return 0;
    }
    let catalogPath = nodePath.resolve(
      context.scriptsRoot,
      "../assets/catalog/catalog.json"
    );
    if (args[0] === "--catalog") {
      if (args[1] === void 0 || args[1] === "")
        throw new CatalogError("argument --catalog: expected one argument");
      catalogPath = args[1];
      args.splice(0, 2);
    }
    if (args[0] === "--help" || args[0] === "-h") {
      print(catalogHelp());
      return 0;
    }
    const command = args.shift();
    const specs = {
      search: [
        "query",
        "source",
        "kind",
        "tag",
        "used",
        "license-access",
        "compatibility",
        "limit",
        "role"
      ],
      show: [],
      sources: [],
      validate: [],
      "check-usage": ["root"],
      html: ["out", "source"],
      "import-translations": ["file"],
      "mark-used": ["file", "function", "relationship", "detail", "root"],
      refresh: []
    };
    const strings = command !== void 0 && Object.hasOwn(specs, command) ? specs[command] : void 0;
    if (strings === void 0 || command === void 0 || command === "")
      throw new CatalogError(
        command === void 0 ? "invalid or missing command" : `argument command: invalid choice: '${command}' (choose from 'search', 'show', 'import-translations', 'mark-used', 'sources', 'validate', 'html', 'check-usage', 'refresh')`
      );
    if (args.includes("--help") || args.includes("-h")) {
      print(catalogHelp(command));
      return 0;
    }
    const { values, positionals } = argumentsFor(args, {
      strings,
      multiple: command === "refresh" ? ["source"] : []
    });
    const needsId = command === "show" || command === "mark-used";
    if (positionals.length !== (needsId ? 1 : 0))
      throw new CatalogError(
        needsId ? "expected exactly one ID" : "unrecognized arguments"
      );
    const id = positionals[0] ?? "";
    const data = validate(readJson(catalogPath));
    let result;
    const root = option(
      values,
      "root",
      nodePath.resolve(context.scriptsRoot, "../../..")
    );
    switch (command) {
      case "search": {
        const rawLimit = option(values, "limit", "5");
        if (!/^[+-]?\d+$/.test(rawLimit))
          throw new CatalogError(
            "argument --limit: invalid int value: " + rawLimit
          );
        result = search(data, {
          query: option(values, "query", ""),
          source: optional(values, "source"),
          kind: optional(values, "kind"),
          tag: optional(values, "tag"),
          used: option(values, "used", "any"),
          license_access: optional(values, "license-access"),
          compatibility: optional(values, "compatibility"),
          limit: Number(rawLimit),
          role: optional(values, "role")
        });
        break;
      }
      case "import-translations": {
        const imported = importTranslations(
          data,
          readJson(option(values, "file"))
        );
        atomicWrite(catalogPath, imported.data);
        result = { schema_version: 1, command, imported: imported.count };
        break;
      }
      case "mark-used": {
        const updated = markUsed(
          data,
          id,
          option(values, "file"),
          option(values, "function"),
          option(values, "relationship"),
          option(values, "detail"),
          root
        );
        atomicWrite(catalogPath, updated);
        result = {
          schema_version: 1,
          command,
          id,
          usage: updated.records.find((record) => record.id === id)?.usage ?? []
        };
        break;
      }
      case "show": {
        const record = data.records.find((record2) => record2.id === id);
        if (record === void 0)
          throw new CatalogError("unknown record ID: " + id);
        const source = data.sources.find(
          (source2) => source2.id === record.source_id
        );
        if (source === void 0)
          throw new CatalogError("invalid record source/kind");
        const revision = data.revisions[source.id] ?? "";
        result = {
          schema_version: 1,
          command,
          record: usableRecord(record, revision),
          source,
          revision,
          license: Object.assign(clone(source.license), {
            url: rawBase(source, revision) + source.license_path
          })
        };
        break;
      }
      case "sources": {
        result = {
          schema_version: 1,
          command,
          sources: data.sources,
          revisions: data.revisions
        };
        break;
      }
      case "html": {
        result = writeHtml(
          data,
          option(values, "out"),
          optional(values, "source"),
          context.scriptsRoot
        );
        break;
      }
      case "check-usage": {
        result = checkUsage(data, root);
        break;
      }
      case "validate": {
        result = {
          schema_version: 1,
          command,
          valid: true,
          records: data.records.length
        };
        break;
      }
      default: {
        const selected = values["source"];
        const ids = Array.isArray(selected) ? selected.filter((id2) => typeof id2 === "string") : data.sources.map((source) => source.id);
        const updated = await refresh(data, ids, context.fetch);
        atomicWrite(catalogPath, updated);
        result = {
          schema_version: 1,
          command,
          records: updated.records.length,
          revisions: updated.revisions,
          counts: Object.fromEntries(
            updated.sources.map((source) => [
              source.id,
              updated.records.filter(
                (record) => record.source_id === source.id && record.available
              ).length
            ])
          )
        };
      }
    }
    print(jsonText(result));
    return 0;
  } catch (error) {
    if (!(error instanceof CatalogError) && !(error instanceof SourceError))
      throw error;
    print(
      jsonText(
        {
          schema_version: 1,
          error: Array.from(message(error)).slice(0, 1e3).join(""),
          error_type: error.name
        },
        void 0,
        true
      )
    );
    return error instanceof SourceError ? 3 : 2;
  }
}
export {
  catalogMain
};
