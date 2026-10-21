// packages/catalog-node/src/upstream/motion-primitives.ts
import { isRecord } from "../../contracts/core.mjs";
import { CatalogError } from "../errors.mjs";
import { objectValue, relativeFile, text } from "../fields.mjs";
import { fetchText } from "../http.mjs";
import {
  canonicalItems,
  fetchJson,
  itemsOf,
  rawBase,
  recordFrom
} from "./records.mjs";
import { qualifyVideo } from "./qualification.mjs";
async function refreshMotion(source, revision, fetch = fetchText) {
  const manifest = await fetchJson(
    rawBase(source, revision) + source.manifest,
    fetch
  );
  const tree = await fetchJson(
    `https://api.github.com/repos/${source.repository}/git/trees/${revision}?recursive=1`,
    fetch
  );
  if (!isRecord(tree) || "truncated" in tree && typeof tree["truncated"] !== "boolean" || Boolean(tree["truncated"]) || !Array.isArray(tree["tree"]))
    throw new CatalogError(
      "Motion Primitives documentation tree is incomplete"
    );
  const docs = new Set(
    tree["tree"].map(
      (entry) => relativeFile(
        objectValue(entry, "Motion Primitives documentation tree entry")["path"]
      )
    )
  );
  const records = [];
  for (const item of canonicalItems(itemsOf(manifest))) {
    if (!["registry:ui", "registry:hook"].includes(
      text(item["type"], "item.type")
    ))
      throw new CatalogError("unsupported Motion Primitives item type");
    const record = recordFrom(source, revision, item, "react", source.manifest);
    const files = item["files"];
    if (!Array.isArray(files))
      throw new CatalogError("item.files must be nonempty");
    record.source_url = `https://github.com/${source.repository}/blob/${revision}/${relativeFile(objectValue(files[0], "item file")["path"])}`;
    if (docs.has(`app/docs/${record.name}/page.mdx`))
      record.catalog_url = "https://motion-primitives.com/docs/" + record.name;
    records.push(record);
  }
  return records.filter(qualifyVideo);
}
export {
  refreshMotion
};
