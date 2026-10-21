// packages/catalog-node/src/search.ts
import { CatalogError } from "./errors.mjs";
import { COMPATIBILITY, KINDS, VIDEO_ROLES, strip } from "./fields.mjs";
import { clone, compareText, jsonText } from "./json.mjs";
import { usableRecord } from "./presentation.mjs";
import { validate } from "./schema.mjs";
import { rawBase } from "./upstream/records.mjs";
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
      (sum, [text, weight]) => sum + weight * new Set(terms(text).filter((term) => needle.has(term))).size,
      0
    );
    if (needle.size !== 0 && score === 0) continue;
    matches.push(
      Object.assign(presentation, {
        score,
        matched_terms: Array.from(
          new Set(
            terms(fields.map(([text]) => text).join(" ")).filter(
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
export {
  search,
  terms
};
