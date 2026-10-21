// packages/catalog-node/src/upstream/records.ts
import { CatalogError, SourceError } from "../errors.mjs";
import {
  NAME,
  objectValue,
  relativeFile,
  strings,
  text,
  url
} from "../fields.mjs";
import { compareText, jsonIdentity, readJsonText } from "../json.mjs";
function rawBase(source, revision) {
  return `https://raw.githubusercontent.com/${source.repository}/${revision}/`;
}
async function fetchJson(link, fetch) {
  const payload = await fetch(link);
  try {
    return readJsonText(payload);
  } catch (error) {
    if (error instanceof CatalogError && /nonfinite|duplicate JSON key/.test(error.message))
      throw error;
    throw new SourceError("invalid source JSON: " + link);
  }
}
function itemsOf(value) {
  const manifest = objectValue(value, "manifest");
  const items = manifest["items"];
  if (!Array.isArray(items) || items.length === 0)
    throw new CatalogError("manifest needs a nonempty items array");
  return items;
}
function canonicalItems(items) {
  const result = /* @__PURE__ */ new Map();
  for (const value of items) {
    const item = objectValue(value, "manifest item");
    const name = text(item["name"], "item.name");
    const kind = text(item["type"], "item.type");
    if (!NAME.test(name)) throw new CatalogError("invalid source item name");
    const key = JSON.stringify([kind, name]);
    const identity = jsonIdentity(item);
    const old = result.get(key);
    if (old !== void 0 && old.identity !== identity)
      throw new CatalogError("conflicting duplicate item: " + name);
    result.set(key, { kind, name, item, identity });
  }
  return Array.from(result.values()).toSorted(
    (a, b) => a.kind === b.kind ? compareText(a.name, b.name) : compareText(a.kind, b.kind)
  ).map((row) => row.item);
}
function uniqueSorted(values) {
  return Array.from(new Set(values)).toSorted(compareText);
}
function quotePath(path) {
  return encodeURIComponent(path).replaceAll("%2F", "/").replaceAll(
    /[!'()*]/g,
    (ch) => `%${(ch.codePointAt(0) ?? 0).toString(16).toUpperCase()}`
  );
}
function recordFrom(source, revision, item, kind, manifestPath, filePrefix = "", descriptionOrigin = "upstream") {
  const base = rawBase(source, revision);
  const name = text(item["name"], "item.name");
  const title = text(item["title"], "item.title");
  const description = text(item["description"], "item.description");
  const files = item["files"];
  if (!Array.isArray(files) || files.length === 0)
    throw new CatalogError("item.files must be nonempty: " + name);
  const paths = files.map(
    (file) => relativeFile(objectValue(file, "item file")["path"])
  );
  const tags = strings(
    "tags" in item ? item["tags"] : "categories" in item ? item["categories"] : [],
    "item.tags"
  );
  const dependencies = [];
  for (const key of ["dependencies", "registryDependencies", "devDependencies"])
    dependencies.push(...strings(key in item ? item[key] : [], "item." + key));
  const previews = objectValue(
    "preview" in item ? item["preview"] : {},
    "item.preview"
  );
  const previewUrls = [];
  for (const key of ["poster", "video"])
    if (key in previews) previewUrls.push(url(previews[key]));
  const metadata = Object.fromEntries(
    ["duration", "dimensions", "minCliVersion", "deprecated", "variables"].filter((key) => key in item).map((key) => [key, item[key]])
  );
  const directory = filePrefix.replace(/\/+$/, "");
  return {
    id: `${source.id}:${kind}:${name}`,
    source_id: source.id,
    name,
    kind,
    title,
    description,
    description_origin: descriptionOrigin,
    tags: uniqueSorted(tags),
    metadata_url: base + manifestPath,
    source_url: `https://github.com/${source.repository}/tree/${revision}/${directory === "" ? "source" : directory}`,
    download_urls: paths.map((path) => base + filePrefix + quotePath(path)),
    preview_urls: uniqueSorted(previewUrls),
    dependencies: uniqueSorted(dependencies),
    compatibility: kind === "css" ? "css-live" : kind === "react" ? "port-react" : "adapt-live",
    metadata,
    available: true,
    usage: [],
    notes: [],
    localization: {},
    visual_links: []
  };
}
export {
  canonicalItems,
  fetchJson,
  itemsOf,
  quotePath,
  rawBase,
  recordFrom,
  uniqueSorted
};
