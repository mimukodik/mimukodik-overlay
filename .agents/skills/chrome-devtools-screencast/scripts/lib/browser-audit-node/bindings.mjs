// packages/browser-audit-node/src/bindings.ts
import { createHash } from "node:crypto";
import { object, text, list } from "./data.mjs";
function fingerprint(raw) {
  const record = object(raw);
  return createHash("sha256").update(
    JSON.stringify([record["catalog_url"] ?? null, record["preview_urls"]])
  ).digest("hex");
}
function auditBindings(rawCatalog, rawPayload, jobs) {
  const catalog = object(rawCatalog), payload = object(rawPayload), records = list(catalog["records"]).map(object), renderedRecords = list(payload["records"]).map(object), revisions = object(catalog["revisions"]), renderedRevisions = object(payload["revisions"]);
  return jobs.map((raw) => {
    const row = object(raw), record = records.find((item) => item["id"] === row["id"]), rendered = renderedRecords.find((item) => item["id"] === row["id"]);
    if (record === void 0 || rendered === void 0 || row["source_id"] !== record["source_id"] || row["revision"] !== revisions[text(record["source_id"])] || row["target_fingerprint"] !== fingerprint(record) || row["url"] !== record["catalog_url"] || rendered["source_id"] !== record["source_id"] || rendered["id"] !== String(record["source_id"]) + ":" + String(record["kind"]) + ":" + String(record["name"]) || renderedRevisions[text(record["source_id"])] !== row["revision"] || fingerprint(rendered) !== row["target_fingerprint"])
      throw new Error("audit does not match generated source/targets");
    const url = new URL(text(row["url"]));
    if (url.protocol !== "https:" || url.username !== "" || url.password !== "")
      throw new Error("audit needs HTTPS target");
    return {
      id: row["id"],
      source_id: row["source_id"],
      revision: row["revision"],
      target_fingerprint: row["target_fingerprint"],
      url: row["url"]
    };
  });
}
export {
  auditBindings,
  fingerprint
};
