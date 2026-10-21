// packages/catalog-node/src/links/import.ts
import { isRecord } from "../../contracts/core.mjs";
import { CatalogError } from "../errors.mjs";
import { omitOwn } from "../json-order.mjs";
import { clone, integer } from "../json.mjs";
import { visualFingerprint } from "../presentation.mjs";
import { validate } from "../schema.mjs";
import { targets } from "./http-audit.mjs";
function applyReport(value, report, source = null) {
  const data = clone(validate(value));
  if (!isRecord(report) || integer(report["schema_version"]) !== 1n)
    throw new CatalogError("audit report needs schema_version 1");
  for (const key of ["records", "unique_targets"]) {
    const count = integer(report[key]);
    if (count === void 0 || count < 0n)
      throw new CatalogError("audit report needs nonnegative " + key);
  }
  if (source !== null && data.sources.every((value2) => value2.id !== source))
    throw new CatalogError("unknown source");
  const rows = report["results"];
  if (!Array.isArray(rows))
    throw new CatalogError("audit report needs results");
  const byId = new Map(data.records.map((record) => [record.id, record]));
  const grouped = /* @__PURE__ */ new Map();
  for (const row of rows) {
    if (!isRecord(row) || typeof row["id"] !== "string")
      throw new CatalogError("unknown audit record");
    const id = row["id"];
    const record = byId.get(id);
    if (record === void 0) throw new CatalogError("unknown audit record");
    if (row["source_id"] !== record.source_id || row["revision"] !== data.revisions[record.source_id] || row["target_fingerprint"] !== visualFingerprint(record) || typeof row["url"] !== "string" || !targets(record).includes(row["url"]))
      throw new CatalogError("audit does not match current source/targets");
    if ((source ?? "") !== "" && source !== record.source_id)
      throw new CatalogError("audit contains another source");
    const group = grouped.get(id) ?? [];
    if (group.some((old) => old["url"] === row["url"]))
      throw new CatalogError("duplicate audit target");
    group.push(omitOwn(row, ["id", "source_id"]));
    grouped.set(id, group);
  }
  const candidate = clone(data);
  candidate["records"] = data.records.map((record) => {
    const copied = clone(record);
    const findings = grouped.get(record.id);
    if (findings !== void 0) copied["visual_links"] = findings;
    return copied;
  });
  return validate(candidate);
}
export {
  applyReport
};
