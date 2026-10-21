// packages/catalog-node/src/presentation.ts
import { createHash } from "node:crypto";
import { clone, jsonText } from "./json.mjs";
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
export {
  contentHash,
  integrationState,
  usableRecord,
  visualFingerprint
};
