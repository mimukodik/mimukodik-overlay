// packages/catalog-node/src/translations.ts
import { CatalogError } from "./errors.mjs";
import { objectValue, text } from "./fields.mjs";
import { clone, integer } from "./json.mjs";
import { contentHash } from "./presentation.mjs";
import { validate } from "./schema.mjs";
function importTranslations(data, value) {
  const updated = clone(validate(data));
  const translations = objectValue(value, "translations");
  if (integer(translations["schema_version"]) !== 1n || !Array.isArray(translations["translations"]))
    throw new CatalogError("expected version-1 translations array");
  const byId = new Map(updated.records.map((record) => [record.id, record]));
  const seen = /* @__PURE__ */ new Set();
  for (const value2 of translations["translations"]) {
    const row = objectValue(value2, "translation");
    const id = row["id"];
    const record = typeof id === "string" ? byId.get(id) : void 0;
    if (record === void 0 || typeof id !== "string" || seen.has(id))
      throw new CatalogError("unknown or duplicate translation ID");
    const hash = row["source_hash"];
    if (hash !== contentHash(record))
      throw new CatalogError("translation source text changed: " + id);
    const description = text(
      row["description"],
      "Hungarian source description"
    );
    record.localization = {
      hu: { description, source_hash: hash },
      en: { description: record.description, source_hash: hash }
    };
    seen.add(id);
  }
  if (seen.size === 0) throw new CatalogError("empty translation import");
  return { data: validate(updated), count: seen.size };
}
export {
  importTranslations
};
