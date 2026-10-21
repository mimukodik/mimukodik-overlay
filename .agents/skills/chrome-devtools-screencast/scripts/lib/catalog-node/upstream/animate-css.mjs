// packages/catalog-node/src/upstream/animate-css.ts
import { CatalogError } from "../errors.mjs";
import { relativeFile } from "../fields.mjs";
import { fetchText } from "../http.mjs";
import { rawBase, recordFrom } from "./records.mjs";
import { qualifyVideo } from "./qualification.mjs";
async function refreshAnimate(source, revision, fetch = fetchText) {
  const manifest = await fetch(rawBase(source, revision) + source.manifest);
  const imports = Array.from(
    manifest.matchAll(/@import\s+['"]([^'"]+)['"]\s*;/g),
    (match) => match[1] ?? ""
  );
  if (imports.length === 0)
    throw new CatalogError("Animate.css index contains no imports");
  const records = [];
  const seen = /* @__PURE__ */ new Set();
  for (const path of imports) {
    relativeFile(path);
    if (path.startsWith("_")) continue;
    if (!/^[a-z_]+\/[A-Za-z0-9]+\.css$/.test(path))
      throw new CatalogError("unknown Animate.css import: " + path);
    if (seen.has(path)) continue;
    seen.add(path);
    const [category = "", filename = ""] = path.split("/", 2);
    const name = filename.slice(0, -4);
    const phrase = name.replaceAll(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
    const item = {
      name,
      title: phrase.replaceAll(/\b[a-z]/g, (ch) => ch.toUpperCase()),
      description: `${category.replaceAll("_", " ")} animation: ${phrase}. Animate one page element with CSS keyframes.`,
      tags: [category.replaceAll("_", "-"), ...phrase.split(/\s+/)],
      files: [{ path }]
    };
    const record = recordFrom(
      source,
      revision,
      item,
      "css",
      source.manifest,
      "source/",
      "derived-from-import-name"
    );
    record.source_url = `https://github.com/${source.repository}/blob/${revision}/source/${path}`;
    record.catalog_url = "https://animate.style/";
    record.metadata["demo_instruction"] = "Use See animations, then select " + name + " in the animation picker.";
    records.push(record);
  }
  if (records.length === 0)
    throw new CatalogError("Animate.css index contains no animations");
  return records.filter(qualifyVideo);
}
export {
  refreshAnimate
};
