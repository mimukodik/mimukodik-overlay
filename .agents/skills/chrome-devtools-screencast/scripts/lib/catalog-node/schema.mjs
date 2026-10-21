// packages/catalog-node/src/schema.ts
import { isRecord } from "../contracts/core.mjs";
import { CatalogError } from "./errors.mjs";
import {
  COMPATIBILITY,
  KINDS,
  VIDEO_ROLES,
  NAME,
  SHA,
  HASH,
  choice,
  hasPattern,
  objectValue,
  relativeFile,
  strings,
  text,
  url
} from "./fields.mjs";
import { finiteNumber, integer, jsonText } from "./json.mjs";
import { isVisual } from "./proof.mjs";
function isLicense(value) {
  const license = objectValue(value, "source.license");
  for (const key of ["id", "notice", "check"])
    text(license[key], `license.${key}`);
  choice(
    license["access"],
    /* @__PURE__ */ new Set(["permissive", "conditional"]),
    "license access"
  );
  return true;
}
function isSource(value) {
  const source = objectValue(value, "source");
  for (const key of [
    "id",
    "name",
    "repository",
    "manifest",
    "license_path",
    "adapter",
    "scope",
    "compatibility_note"
  ])
    text(source[key], `source.${key}`);
  hasPattern(source["id"], NAME, "duplicate or invalid source ID");
  choice(
    source["adapter"],
    /* @__PURE__ */ new Set(["hyperframes", "animate-css", "motion-primitives"]),
    "adapter"
  );
  hasPattern(
    source["repository"],
    /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/,
    "invalid repository"
  );
  relativeFile(source["manifest"]);
  relativeFile(source["license_path"]);
  for (const alias of strings(source["aliases"], "aliases")) url(alias);
  return isLicense(source["license"]);
}
function validateSources(value) {
  if (!Array.isArray(value) || value.length === 0)
    throw new CatalogError("sources must be a nonempty array");
  const sources = [];
  const seen = /* @__PURE__ */ new Set();
  for (const source of value) {
    if (!isSource(source)) throw new CatalogError("source must be an object");
    if (seen.has(source.id))
      throw new CatalogError("duplicate or invalid source ID");
    seen.add(source.id);
    sources.push(source);
  }
  return sources;
}
function isUsage(value) {
  const use = objectValue(value, "usage entry");
  relativeFile(use["file"]);
  for (const key of ["function", "relationship", "detail"])
    text(use[key], `usage.${key}`);
  choice(
    use["relationship"],
    /* @__PURE__ */ new Set(["adapted", "inspired"]),
    "usage relationship"
  );
  return true;
}
function isTranslation(value) {
  const translation = objectValue(value, "localization");
  text(translation["description"], "localized description");
  hasPattern(
    translation["source_hash"],
    HASH,
    "localization needs source_hash"
  );
  return true;
}
function isBaseRecord(value) {
  const record = objectValue(value, "record");
  for (const key of [
    "id",
    "source_id",
    "name",
    "kind",
    "title",
    "description",
    "description_origin",
    "compatibility"
  ])
    text(record[key], `record.${key}`);
  hasPattern(record["name"], NAME, "invalid record name");
  choice(record["kind"], KINDS, "record source/kind");
  choice(record["compatibility"], COMPATIBILITY, "compatibility/availability");
  if (typeof record["available"] !== "boolean")
    throw new CatalogError("invalid compatibility/availability");
  for (const key of ["tags", "dependencies", "notes", "video_roles"])
    strings(record[key], key);
  const roles = strings(record["video_roles"], "video_roles");
  if (roles.length === 0 || roles.some((role) => !VIDEO_ROLES.has(role)))
    throw new CatalogError("record needs valid video roles");
  text(record["video_reason"], "video_reason");
  for (const key of ["metadata_url", "source_url"]) url(record[key]);
  if ("catalog_url" in record) url(record["catalog_url"]);
  for (const key of ["download_urls", "preview_urls"])
    for (const link of strings(record[key], key)) url(link);
  if (strings(record["download_urls"], "download_urls").length === 0)
    throw new CatalogError("record needs a download URL");
  if (!Array.isArray(record["usage"]) || !record["usage"].every(isUsage))
    throw new CatalogError("usage must be an array");
  if ("localization" in record) {
    const translations = objectValue(record["localization"], "localization");
    if (Object.keys(translations).some((key) => !["hu", "en"].includes(key)))
      throw new CatalogError("invalid localization languages");
    for (const value2 of Object.values(translations)) isTranslation(value2);
  }
  const metadata = objectValue(record["metadata"], "metadata");
  if ("duration" in metadata) {
    const duration = finiteNumber(metadata["duration"]);
    if (duration === void 0 || duration < 0)
      throw new CatalogError("invalid duration");
  }
  if ("dimensions" in metadata) {
    const dimensions = objectValue(metadata["dimensions"], "dimensions");
    for (const key of ["width", "height"]) {
      const size = finiteNumber(dimensions[key]);
      if (size === void 0 || size <= 0)
        throw new CatalogError("invalid dimensions");
    }
  }
  return true;
}
function isRevisions(value) {
  const revisions = objectValue(value, "revisions");
  for (const revision of Object.values(revisions))
    hasPattern(revision, SHA, "source revision must be a Git SHA");
  return true;
}
var isCatalog = (value) => {
  jsonText(value);
  if (!isRecord(value) || integer(value["schema_version"]) !== 1n)
    throw new CatalogError("expected schema_version 1");
  const sources = validateSources(value["sources"]);
  const ids = new Set(sources.map((source) => source.id));
  const revisions = value["revisions"];
  if (!isRevisions(revisions) || Object.keys(revisions).length !== ids.size || Object.keys(revisions).some((id) => !ids.has(id)))
    throw new CatalogError("revisions must cover exactly the catalog sources");
  if (!Array.isArray(value["records"]))
    throw new CatalogError("records must be an array");
  const seen = /* @__PURE__ */ new Set();
  for (const record of value["records"]) {
    if (!isBaseRecord(record) || !ids.has(record.source_id))
      throw new CatalogError("invalid record source/kind");
    if (record.id !== `${record.source_id}:${record.kind}:${record.name}` || seen.has(record.id))
      throw new CatalogError("duplicate or inconsistent stable ID");
    seen.add(record.id);
    if ("visual_links" in record && (!Array.isArray(record.visual_links) || record.visual_links.some(
      (link) => !isVisual(link, record, revisions[record.source_id] ?? "")
    )))
      throw new CatalogError("visual_links must be an array");
  }
  return true;
};
function validate(value) {
  if (!isCatalog(value)) throw new CatalogError("invalid catalog");
  return value;
}
export {
  isCatalog,
  isSource,
  validate,
  validateSources
};
