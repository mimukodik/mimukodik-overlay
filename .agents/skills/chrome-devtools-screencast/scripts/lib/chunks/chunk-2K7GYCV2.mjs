import {
  COMPATIBILITY,
  CatalogError,
  KINDS,
  VIDEO_ROLES,
  argumentsFor,
  catalogHelp,
  clone,
  compareText,
  jsonText,
  message,
  option,
  optional,
  readJson,
  strip,
  usableRecord,
  validate
} from "./chunk-KJLOEYC2.mjs";

// skill/catalog-node/src/cli.ts
import nodePath2 from "node:path";

// skill/catalog-node/src/upstream/records.ts
function rawBase(source, revision) {
  return `https://raw.githubusercontent.com/${source.repository}/${revision}/`;
}

// skill/catalog-node/src/search.ts
function terms(value) {
  return value.normalize("NFD").replaceAll(/[^\p{ASCII}]/gu, "").toLowerCase().match(/[a-z0-9]+/g) ?? [];
}
function search(value, options = {}) {
  const data = validate(value);
  const query = options.query ?? "";
  const limit = options.limit ?? 5;
  const used = options.used ?? "any";
  if (typeof query !== "string" || Array.from(query).length > 500 || strip(query) !== "" && terms(query).length === 0)
    throw new CatalogError(
      "query must contain Latin words/numbers and be at most 500 characters"
    );
  const sources = new Map(data.sources.map((source) => [source.id, source]));
  const filters = {
    source: options.source ?? null,
    kind: options.kind ?? null,
    tag: options.tag ?? null,
    used,
    license_access: options.license_access ?? null,
    compatibility: options.compatibility ?? null,
    role: options.role ?? null
  };
  const choices = [
    [filters.source, new Set(sources.keys()), "source"],
    [filters.kind, KINDS, "kind"],
    [used, /* @__PURE__ */ new Set(["any", "yes", "no"]), "used"],
    [
      filters.license_access,
      /* @__PURE__ */ new Set(["permissive", "conditional"]),
      "license access"
    ],
    [filters.compatibility, COMPATIBILITY, "compatibility"],
    [filters.role, VIDEO_ROLES, "video role"]
  ];
  for (const [entry, allowed, label] of choices)
    if (entry !== null && (typeof entry !== "string" || !allowed.has(entry)))
      throw new CatalogError(
        `unknown ${label} filter: ${typeof entry === "string" ? entry : jsonText(entry)}`
      );
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1 || limit > 50)
    throw new CatalogError("limit must be between 1 and 50");
  if (filters.tag !== null && strip(filters.tag) === "")
    throw new CatalogError("tag must be nonempty");
  const needle = new Set(terms(query));
  const matches = [];
  for (const record of data.records) {
    const source = sources.get(record.source_id);
    if (source === void 0)
      throw new CatalogError("invalid record source/kind");
    if (!record.available || filters.source !== null && record.source_id !== filters.source || filters.kind !== null && record.kind !== filters.kind || filters.tag !== null && !record.tags.includes(filters.tag) || used !== "any" && record.usage.length !== 0 !== (used === "yes") || filters.license_access !== null && source.license.access !== filters.license_access || filters.compatibility !== null && record.compatibility !== filters.compatibility || filters.role !== null && !record.video_roles.includes(filters.role))
      continue;
    const revision = data.revisions[record.source_id] ?? "";
    const presentation = usableRecord(record, revision);
    const fields = [
      [record.name, 8],
      [record.title, 5],
      [record.tags.join(" "), 3],
      [record.description, 1],
      [record.notes.join(" "), 1],
      [record.video_reason, 1],
      [
        Object.values(presentation.localization ?? {}).map((value2) => value2.description).join(" "),
        1
      ]
    ];
    const score = fields.reduce(
      (sum, [text2, weight]) => sum + weight * new Set(terms(text2).filter((term) => needle.has(term))).size,
      0
    );
    if (needle.size !== 0 && score === 0) continue;
    matches.push(
      Object.assign(presentation, {
        score,
        matched_terms: Array.from(
          new Set(
            terms(fields.map(([text2]) => text2).join(" ")).filter(
              (term) => needle.has(term)
            )
          )
        ).toSorted(compareText),
        source: {
          id: source.id,
          name: source.name,
          scope: source.scope,
          compatibility_note: source.compatibility_note,
          revision
        },
        license: Object.assign(clone(source.license), {
          url: rawBase(source, revision) + source.license_path
        })
      })
    );
  }
  const sortedMatches = matches.toSorted(
    (a, b) => a.score === b.score ? compareText(a.id, b.id) : b.score - a.score
  );
  return {
    schema_version: 1,
    command: "search",
    ranking: "latin-words-v1",
    query,
    filters,
    total: matches.length,
    limit,
    truncated: matches.length > limit,
    results: sortedMatches.slice(0, limit)
  };
}

// skill/catalog-node/src/html.ts
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import nodePath from "node:path";
function writeHtml(data, output, sourceId = null, scriptsRoot) {
  const catalog = validate(data);
  if (sourceId !== null && catalog.sources.every((source) => source.id !== sourceId))
    throw new CatalogError("unknown source filter: " + sourceId);
  const records = catalog.records.filter(
    (record) => record.available && (sourceId === null || record.source_id === sourceId)
  ).map(
    (record) => usableRecord(record, catalog.revisions[record.source_id] ?? "")
  );
  const embedded = jsonText({
    records,
    sources: catalog.sources,
    revisions: catalog.revisions
  }).replaceAll("<", String.raw`\u003c`).replaceAll(">", String.raw`\u003e`).replaceAll("&", String.raw`\u0026`);
  const script = readFileSync(
    nodePath.resolve(scriptsRoot, "catalog-ui.js"),
    "utf8"
  );
  const style = readFileSync(
    nodePath.resolve(scriptsRoot, "catalog-ui.css"),
    "utf8"
  );
  const page = `<!doctype html><html lang="hu"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'unsafe-inline' https:; connect-src https://hyperframes.heygen.com; img-src https: data:; frame-src https: about:; media-src https: blob:; font-src https: data:"><title>Anim\xE1ci\xF3katal\xF3gus</title><style>${style}</style></head><body><div id="app"></div><noscript>A katal\xF3gusn\xE9z\u0151h\xF6z JavaScript sz\xFCks\xE9ges. / JavaScript is required for the catalog viewer.</noscript><script id="catalog-data" type="application/json">${embedded}</script><script>${script}</script></body></html>`;
  const out = nodePath.resolve(output);
  try {
    mkdirSync(nodePath.dirname(out), { recursive: true });
    writeFileSync(out, page, "utf8");
  } catch (error) {
    throw new CatalogError("cannot write HTML: " + message(error));
  }
  return {
    schema_version: 1,
    command: "html",
    path: out,
    records: records.length,
    categories: new Set(records.flatMap((record) => record.video_roles)).size
  };
}

// skill/catalog-node/src/cli.ts
function catalogMain(argv, context) {
  const print = context.stdout ?? ((text2) => process.stdout.write(text2 + "\n"));
  try {
    const args = [...argv];
    if (args[0] === "--help" || args[0] === "-h") {
      print(catalogHelp());
      return 0;
    }
    let catalogPath = nodePath2.resolve(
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
      html: ["out", "source"]
    };
    const strings2 = command !== void 0 && Object.hasOwn(specs, command) ? specs[command] : void 0;
    if (strings2 === void 0 || command === void 0 || command === "")
      throw new CatalogError(
        command === void 0 ? "invalid or missing command" : `argument command: invalid choice: '${command}' (choose from 'search', 'show', 'sources', 'validate', 'html')`
      );
    if (args.includes("--help") || args.includes("-h")) {
      print(catalogHelp(command));
      return 0;
    }
    const { values, positionals } = argumentsFor(args, { strings: strings2 });
    const needsId = command === "show";
    if (positionals.length !== (needsId ? 1 : 0))
      throw new CatalogError(
        needsId ? "expected exactly one ID" : "unrecognized arguments"
      );
    const id = positionals[0] ?? "";
    const data = validate(readJson(catalogPath));
    let result;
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
      default: {
        result = {
          schema_version: 1,
          command,
          valid: true,
          records: data.records.length
        };
      }
    }
    print(jsonText(result));
    return 0;
  } catch (error) {
    if (!(error instanceof CatalogError)) throw error;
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
    return 2;
  }
}

export {
  catalogMain
};
