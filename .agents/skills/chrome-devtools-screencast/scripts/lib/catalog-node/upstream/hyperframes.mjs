// packages/catalog-node/src/upstream/hyperframes.ts
import { CatalogError } from "../errors.mjs";
import { objectValue, text, url } from "../fields.mjs";
import { jsonIdentity } from "../json.mjs";
import { concurrentMap, fetchText } from "../http.mjs";
import {
  canonicalItems,
  fetchJson,
  itemsOf,
  rawBase,
  recordFrom,
  uniqueSorted
} from "./records.mjs";
import { qualifyVideo } from "./qualification.mjs";
async function refreshHyperframes(source, revision, fetch = fetchText) {
  const base = rawBase(source, revision);
  const summaries = canonicalItems(
    itemsOf(await fetchJson(base + source.manifest, fetch))
  );
  const index = await fetchJson(base + "docs/public/catalog-index.json", fetch);
  if (!Array.isArray(index))
    throw new CatalogError("HyperFrames preview index must be an array");
  const previews = /* @__PURE__ */ new Map();
  const identities = /* @__PURE__ */ new Map();
  for (const value of index) {
    const entry = objectValue(value, "HyperFrames preview index entry");
    const kind = text(entry["type"], "preview index.type");
    const name = text(entry["name"], "preview index.name");
    if ("preview" in entry) url(entry["preview"]);
    if ("href" in entry) {
      const href = text(entry["href"], "preview index.href");
      if (!href.startsWith("/catalog/") || href.includes("..") || href.includes("\\"))
        throw new CatalogError("invalid catalog page path");
    }
    const key = JSON.stringify([kind, name]);
    const identity = jsonIdentity(entry);
    if (identities.has(key) && identities.get(key) !== identity)
      throw new CatalogError(
        `conflicting duplicate preview index item: ${kind}:${name}`
      );
    previews.set(key, entry);
    identities.set(key, identity);
  }
  const records = await concurrentMap(summaries, 8, async (summary) => {
    const summaryKind = text(summary["type"], "item.type");
    const kind = summaryKind.startsWith("hyperframes:") ? summaryKind.slice(12) : summaryKind;
    if (!["block", "component", "example"].includes(kind))
      throw new CatalogError("unsupported HyperFrames item type");
    const name = text(summary["name"], "item.name");
    const prefix = `registry/${kind}s/${name}/`;
    const manifestPath = prefix + "registry-item.json";
    const item = objectValue(
      await fetchJson(base + manifestPath, fetch),
      "item manifest"
    );
    if (item["name"] !== name || item["type"] !== summary["type"])
      throw new CatalogError("item manifest disagrees with registry summary");
    const record = recordFrom(
      source,
      revision,
      item,
      kind,
      manifestPath,
      prefix
    );
    const preview = previews.get(JSON.stringify([kind, name])) ?? {};
    if ("preview" in preview)
      record.preview_urls = uniqueSorted([
        ...record.preview_urls,
        url(preview["preview"])
      ]);
    if ("href" in preview)
      record.catalog_url = url(
        "https://hyperframes.heygen.com" + text(preview["href"], "preview index.href")
      );
    return record;
  });
  return records.filter(qualifyVideo);
}
export {
  refreshHyperframes
};
