import {
  encodeUtf8,
  formatNumberToken,
  isNumberToken,
  parseJson
} from "./chunk-4QLN7LVI.mjs";
import {
  isRecord
} from "./chunk-VLJG4HCQ.mjs";

// skill/catalog-node/src/errors.ts
var CatalogError = class extends Error {
  name = "CatalogError";
};
function message(error) {
  return error instanceof Error ? error.message : String(error);
}

// skill/catalog-node/src/arguments.ts
import { parseArgs } from "node:util";
function argumentsFor(argv, spec) {
  const options = {};
  for (const key of spec.strings) options[key] = { type: "string" };
  for (const key of spec.booleans ?? []) options[key] = { type: "boolean" };
  for (const key of spec.multiple ?? [])
    options[key] = { type: "string", multiple: true };
  try {
    return parseArgs({
      args: [...argv],
      options,
      strict: true,
      allowPositionals: true
    });
  } catch (error) {
    throw new CatalogError(message(error));
  }
}
function option(values, name, fallback) {
  const value = values[name];
  if (typeof value === "string") return value;
  if (fallback !== void 0) return fallback;
  throw new CatalogError(`the following arguments are required: --${name}`);
}
function optional(values, name) {
  const value = values[name];
  return typeof value === "string" ? value : null;
}

// skill/catalog-node/src/json-order.ts
var inputOrder = /* @__PURE__ */ new WeakMap();
function rememberOrder(value, keys) {
  inputOrder.set(value, keys);
}
function orderedKeys(value) {
  const original = inputOrder.get(value) ?? [];
  return [
    ...original.filter((key) => Object.hasOwn(value, key)),
    ...Object.keys(value).filter((key) => !original.includes(key))
  ];
}

// skill/catalog-node/src/json.ts
function jsonArray(value) {
  return Array.isArray(value);
}
function jsonMap(value) {
  return value instanceof Map;
}
function materialize(value) {
  if (jsonMap(value)) {
    const result = Object.fromEntries(
      Array.from(value, ([key, item]) => [key, materialize(item)])
    );
    rememberOrder(result, Array.from(value.keys()));
    return result;
  }
  return jsonArray(value) ? value.map((item) => materialize(item)) : value;
}
function clone(value) {
  const result = structuredClone(value);
  function retain(original, copied) {
    if (Array.isArray(original) && Array.isArray(copied)) {
      for (let index = 0; index < original.length; index++)
        retain(original[index], copied[index]);
    } else if (isRecord(original) && isRecord(copied)) {
      rememberOrder(copied, orderedKeys(original));
      for (const key of orderedKeys(original)) retain(original[key], copied[key]);
    }
  }
  retain(value, result);
  return result;
}
function readJsonText(input, duplicateKeys = "last-wins") {
  const parsed = parseJson(input, "$", { duplicateKeys });
  if (!parsed.ok)
    throw new CatalogError(`${parsed.error.error} at ${parsed.error.path}`);
  return materialize(parsed.value);
}
function integer(value) {
  if (isNumberToken(value))
    return value.kind === "integer" ? value.value : void 0;
  if (typeof value === "bigint") return value;
  return typeof value === "number" && Number.isSafeInteger(value) ? BigInt(value) : void 0;
}
function finiteNumber(value) {
  const candidate = isNumberToken(value) ? Number(value.value) : typeof value === "bigint" ? Number(value) : value;
  return typeof candidate === "number" && Number.isFinite(candidate) ? candidate : void 0;
}
function quote(value) {
  const encoded = encodeUtf8(value);
  if (!encoded.ok) throw new CatalogError(encoded.error);
  return JSON.stringify(value);
}
function jsonText(value, indent, ascii = false, compact = false) {
  const active = /* @__PURE__ */ new Set();
  function write(item, depth) {
    if (item === null) return "null";
    if (typeof item === "string") {
      const text2 = quote(item);
      return ascii ? text2.replaceAll(
        /[\u007F-\uFFFF]/g,
        (ch) => String.raw`\u${(ch.codePointAt(0) ?? 0).toString(16).padStart(4, "0")}`
      ) : text2;
    }
    if (typeof item === "boolean") return item ? "true" : "false";
    if (typeof item === "bigint") return item.toString();
    if (isNumberToken(item)) {
      const formatted = formatNumberToken(item);
      if (!formatted.ok) throw new CatalogError(formatted.error);
      return formatted.value;
    }
    if (typeof item === "number") {
      if (!Number.isFinite(item))
        throw new CatalogError("catalog must contain finite JSON values");
      if (Number.isInteger(item))
        return Object.is(item, -0) ? "-0.0" : String(item);
      const formatted = formatNumberToken({ kind: "float", value: item });
      if (!formatted.ok) throw new CatalogError(formatted.error);
      return formatted.value;
    }
    if (!isRecord(item) && !Array.isArray(item))
      throw new CatalogError("catalog must contain finite JSON values");
    if (!Array.isArray(item) && Object.getPrototypeOf(item) !== Object.prototype && Object.getPrototypeOf(item) !== null)
      throw new CatalogError("catalog must contain finite JSON values");
    if (active.has(item))
      throw new CatalogError("catalog must contain finite JSON values");
    active.add(item);
    try {
      const array = Array.isArray(item);
      const entries = array ? Array.from(item, (child) => write(child, depth + 1)) : orderedKeys(item).map(
        (key) => `${write(key, depth + 1)}:${compact ? "" : " "}${write(item[key], depth + 1)}`
      );
      const open = array ? "[" : "{";
      const close = array ? "]" : "}";
      if (entries.length === 0) return open + close;
      if (indent === void 0)
        return open + entries.join(compact ? "," : ", ") + close;
      return `${open}
${" ".repeat((depth + 1) * indent)}${entries.join(`,
${" ".repeat((depth + 1) * indent)}`)}
${" ".repeat(depth * indent)}${close}`;
    } finally {
      active.delete(item);
    }
  }
  return write(value, 0);
}
function compareText(left, right) {
  const a = Array.from(left, (ch) => ch.codePointAt(0) ?? 0);
  const b = Array.from(right, (ch) => ch.codePointAt(0) ?? 0);
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const d = (a[i] ?? 0) - (b[i] ?? 0);
    if (d !== 0) return d;
  }
  return a.length - b.length;
}
function jsonIdentity(value) {
  if (value === null) return "null";
  if (typeof value === "boolean") return `boolean:${String(value)}`;
  if (typeof value === "string") return `string:${JSON.stringify(value)}`;
  if (typeof value === "number" || typeof value === "bigint" || isNumberToken(value)) {
    const n = isNumberToken(value) ? value.value : value;
    if (typeof n === "number" && !Number.isFinite(n))
      throw new CatalogError("metadata must contain finite JSON values");
    return `number:${typeof n === "bigint" ? n.toString() : Number.isInteger(n) ? BigInt(n).toString() : jsonText(n)}`;
  }
  if (Array.isArray(value))
    return `array:${JSON.stringify(Array.from(value, (item) => jsonIdentity(item)))}`;
  if (isRecord(value) && Object.getPrototypeOf(value) === Object.prototype)
    return `object:${JSON.stringify(
      Object.keys(value).toSorted(compareText).map((key) => [key, jsonIdentity(value[key])])
    )}`;
  throw new CatalogError("metadata must contain finite JSON values");
}

// skill/catalog-node/src/presentation.ts
import { createHash } from "node:crypto";
function contentHash(record) {
  return createHash("sha256").update(
    jsonText(
      [record.description, record.video_reason],
      void 0,
      false,
      true
    )
  ).digest("hex");
}
function visualFingerprint(record) {
  return createHash("sha256").update(
    jsonText(
      [record.catalog_url ?? null, record.preview_urls],
      void 0,
      false,
      true
    )
  ).digest("hex");
}
function integrationState(record) {
  return record.usage.some((use) => use.relationship === "adapted") ? "adapted" : record.usage.length === 0 ? "none" : "inspired";
}
function usableRecord(record, revision) {
  const result = clone(record);
  result["integration_state"] = integrationState(record);
  result["description_hash"] = contentHash(record);
  result.localization = Object.fromEntries(
    Object.entries(result.localization ?? {}).filter(
      ([, value]) => value.source_hash === contentHash(record)
    )
  );
  for (const link of result.visual_links ?? []) {
    if (link.revision !== revision || link.target_fingerprint !== visualFingerprint(record)) {
      link.status = "unverified";
      link.evidence = "Target or source revision changed; repeat link audit.";
      if (link.embed !== void 0) {
        link.embed.status = "unverified";
        link.embed.evidence = "Target or source revision changed; repeat nested embed audit.";
      }
    }
  }
  return result;
}

// skill/catalog-node/src/fields.ts
var NAME = /^[A-Za-z0-9][A-Za-z0-9-]*$/;
var SHA = /^[0-9a-f]{40}$/;
var HASH = /^[0-9a-f]{64}$/;
var KINDS = /* @__PURE__ */ new Set(["block", "component", "example", "css", "react"]);
var COMPATIBILITY = /* @__PURE__ */ new Set(["adapt-live", "css-live", "port-react"]);
var VIDEO_ROLES = /* @__PURE__ */ new Set([
  "caption",
  "title",
  "opening",
  "background",
  "transition",
  "highlight",
  "callout",
  "data",
  "overlay",
  "cursor",
  "scene"
]);
function strip(value) {
  return value.replaceAll(
    /^[\u{9}-\u{D}\u{1C}-\u{20}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\u{9}-\u{D}\u{1C}-\u{20}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu,
    ""
  );
}
function text(value, label) {
  if (typeof value !== "string" || strip(value) === "")
    throw new CatalogError(`${label} must be a nonempty string`);
  return value;
}
function objectValue(value, label) {
  if (!isRecord(value) || isNumberToken(value))
    throw new CatalogError(`${label} must be an object`);
  return value;
}
function choice(value, allowed, label) {
  if (typeof value !== "string" || !allowed.has(value))
    throw new CatalogError(`invalid ${label}`);
  return value;
}
function isStrings(value) {
  return Array.isArray(value) && value.every((item) => typeof item === "string" && strip(item) !== "");
}
function strings(value, label) {
  if (!isStrings(value))
    throw new CatalogError(`${label} must be an array of nonempty strings`);
  return value;
}
function url(value) {
  const link = text(value, "URL");
  let parsed;
  try {
    parsed = new URL(link);
  } catch {
    throw new CatalogError(`invalid URL: ${link}`);
  }
  const structural = link.replace(/^[\u{0}-\u{20}]+/u, "").replaceAll(/[\t\n\r]/g, "");
  if (!/^https:\/\//i.test(structural) || parsed.protocol !== "https:" || parsed.hostname === "" || parsed.username !== "" || parsed.password !== "")
    throw new CatalogError(`expected an HTTPS URL: ${link}`);
  return link;
}
function relativeFile(value) {
  const path = text(value, "file path");
  const parts = path.split("/");
  if (path.startsWith("/") || path.includes("\\") || parts.some((part) => ["", ".", ".."].includes(part)))
    throw new CatalogError(`unsafe file path: ${path}`);
  return path;
}
function hasPattern(value, pattern, error) {
  if (typeof value !== "string" || !pattern.test(value))
    throw new CatalogError(error);
  return value;
}

// skill/catalog-node/src/proof.ts
function optionalProofFields(value, label) {
  const proof = objectValue(value, label);
  for (const key of ["title", "payload", "url", "heading", "named"])
    if (key in proof && typeof proof[key] !== "string")
      throw new CatalogError(`${label}.${key} must be a string`);
  for (const key of ["moving", "identity", "ready", "advancing"])
    if (key in proof && typeof proof[key] !== "boolean")
      throw new CatalogError(`${label}.${key} must be boolean`);
  for (const key of ["duration", "first_time", "second_time"])
    if (key in proof && finiteNumber(proof[key]) === void 0)
      throw new CatalogError(`${label}.${key} must be finite numeric`);
  if ("example_panels" in proof) {
    const count = integer(proof["example_panels"]);
    if (count === void 0 || count < 0n || finiteNumber(proof["example_panels"]) === void 0)
      throw new CatalogError(
        `${label}.example_panels must be a nonnegative integer`
      );
  }
  if ("url" in proof) url(proof["url"]);
  return proof;
}
function nativePayload(record, value) {
  const payload = text(value, "browser.payload");
  let parsed;
  try {
    parsed = new URL(payload, "https://hyperframes.heygen.com");
  } catch {
    throw new CatalogError("invalid native payload URL");
  }
  const structural = payload.replace(/^[\u{0}-\u{20}]+/u, "").replaceAll(/[\t\n\r]/g, "");
  const authority = /^(?:https:)?\/\/([^/?#]*)/i.exec(structural)?.[1];
  if (authority !== void 0 && authority !== "hyperframes.heygen.com" || parsed.protocol !== "https:" || parsed.host !== "hyperframes.heygen.com" || parsed.username !== "" || parsed.password !== "" || parsed.pathname !== `/public/catalog/${record.kind}s/${record.name}.json` || parsed.search !== "" || parsed.hash !== "")
    throw new CatalogError("native demo needs exact official item payload");
  return payload;
}
function isVisual(value, record, revision) {
  const visual = objectValue(value, "visual link");
  choice(
    visual["status"],
    /* @__PURE__ */ new Set(["verified", "invalid", "unverified", "restricted"]),
    "visual link status"
  );
  choice(
    visual["kind"],
    /* @__PURE__ */ new Set(["image", "video", "demo", "picker"]),
    "visual link kind"
  );
  hasPattern(
    visual["target_fingerprint"],
    HASH,
    "visual link needs target_fingerprint"
  );
  const target = url(visual["url"]);
  text(visual["evidence"], "visual evidence");
  if ("final_url" in visual) url(visual["final_url"]);
  if (visual["revision"] === revision && visual["target_fingerprint"] === visualFingerprint(record) && ![
    ...record.catalog_url === void 0 ? [] : [record.catalog_url],
    ...record.preview_urls
  ].includes(target))
    throw new CatalogError("visual URL is not a record target");
  if ("browser" in visual)
    optionalProofFields(visual["browser"], "browser proof");
  if (record.source_id === "hyperframes" && visual["kind"] === "demo" && visual["status"] === "verified") {
    const proof = optionalProofFields(visual["browser"] ?? {}, "browser proof");
    nativePayload(record, proof["payload"]);
    const duration = finiteNumber(proof["duration"]);
    if (duration === void 0 || duration <= 0 || !("first_time" in proof) || !("second_time" in proof) || jsonIdentity(proof["first_time"]) === jsonIdentity(proof["second_time"]))
      throw new CatalogError(
        "native demo needs matching browser playback proof"
      );
  }
  if ("embed" in visual) {
    const embed = objectValue(visual["embed"], "embed");
    choice(
      embed["status"],
      /* @__PURE__ */ new Set(["verified", "unverified", "restricted"]),
      "embed status"
    );
    if (embed["method"] !== "iframe")
      throw new CatalogError("invalid embed method");
    text(embed["evidence"], "embed evidence");
    if ("url" in embed && url(embed["url"]) !== target)
      throw new CatalogError("embed URL must equal audited visual URL");
    if ("proof" in embed) optionalProofFields(embed["proof"], "embed proof");
    if (embed["status"] === "verified") {
      const proof = optionalProofFields(embed["proof"], "embed proof");
      const proofUrl = url(proof["url"]);
      if (proof["moving"] !== true || proofUrl.split("#", 1)[0] !== target.split("#", 1)[0])
        throw new CatalogError("embed needs matching nested motion proof");
      if (record.source_id === "animate-css" && proof["named"] !== record.name)
        throw new CatalogError("embed needs exact named picker proof");
      if (record.source_id === "motion-primitives") {
        const heading = typeof proof["heading"] === "string" ? proof["heading"].toLowerCase().replaceAll("-", " ") : "";
        const count = integer(proof["example_panels"]);
        if (!heading.includes(record.name.replaceAll("-", " ")) || count === void 0 || count < 1n)
          throw new CatalogError("embed needs exact component example proof");
      }
    }
  }
  hasPattern(visual["revision"], SHA, "visual link needs revision");
  return true;
}

// skill/catalog-node/src/schema.ts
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

// skill/catalog-node/src/io.ts
import {
  closeSync,
  existsSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  unlinkSync,
  writeFileSync,
  chmodSync
} from "node:fs";
import nodePath from "node:path";
import { randomUUID } from "node:crypto";
function readStrictJson(path) {
  try {
    return readJsonText(readFileSync(path), "reject");
  } catch (error) {
    throw new CatalogError(`cannot read JSON ${path}: ${message(error)}`);
  }
}
function readJson(path) {
  try {
    return readJsonText(readFileSync(path));
  } catch (error) {
    throw new CatalogError(`cannot read JSON ${path}: ${message(error)}`);
  }
}
function writeAtomic(output, content, prefix, mode, operations = defaultOperations()) {
  const temporary = `${nodePath.dirname(output)}/${prefix}${randomUUID()}`;
  let fd;
  try {
    fd = openSync(temporary, "wx", 384);
    writeFileSync(fd, content, "utf8");
    closeSync(fd);
    fd = void 0;
    chmodSync(temporary, mode);
    operations.rename(temporary, output);
  } finally {
    if (fd !== void 0) closeSync(fd);
    if (existsSync(temporary)) unlinkSync(temporary);
  }
}
function defaultOperations() {
  return { rename: renameSync };
}

// skill/catalog-node/src/help.ts
function catalogHelp(command) {
  const usage = {
    search: "[--query QUERY] [--source SOURCE] [--kind KIND] [--tag TAG] [--used USED] [--license-access LICENSE_ACCESS] [--compatibility COMPATIBILITY] [--limit LIMIT] [--role ROLE]",
    show: "id",
    sources: "",
    validate: "",
    html: "--out OUT [--source SOURCE]"
  };
  return command !== void 0 && command !== "" && Object.hasOwn(usage, command) ? `usage: catalog.mjs ${command} [-h] ${usage[command] ?? ""}

options:
  -h, --help  show this help message and exit
` : "usage: catalog.mjs [-h] [--catalog CATALOG] {search,show,sources,validate,html} ...\n\nMetadata-only animation catalog. Search is bounded and offline.\n\noptions:\n  -h, --help         show this help message and exit\n  --catalog CATALOG catalog snapshot path\n";
}
var ELEMENTS_USAGE = "usage: ui-elements.mjs [-h] [--input INPUT] [--out OUT] [--skill-root SKILL_ROOT] [--check]";
var ELEMENTS_HELP = ELEMENTS_USAGE + "\n\nGenerate the own-element Markdown inventory from JSON.\n\noptions:\n  -h, --help            show this help message and exit\n  --input INPUT         JSON inventory\n  --out OUT             Markdown output\n  --skill-root SKILL_ROOT\n  --check               compare exact bytes without writing\n";

export {
  CatalogError,
  message,
  argumentsFor,
  option,
  optional,
  clone,
  integer,
  jsonText,
  compareText,
  KINDS,
  COMPATIBILITY,
  VIDEO_ROLES,
  strip,
  text,
  usableRecord,
  validate,
  readStrictJson,
  readJson,
  writeAtomic,
  catalogHelp,
  ELEMENTS_USAGE,
  ELEMENTS_HELP
};
