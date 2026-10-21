// packages/catalog-node/src/refresh.ts
import { CatalogError } from "./errors.mjs";
import { SHA } from "./fields.mjs";
import { clone, compareText } from "./json.mjs";
import { fetchText } from "./http.mjs";
import {
  contentHash,
  usableRecord,
  visualFingerprint
} from "./presentation.mjs";
import { validate } from "./schema.mjs";
import { objectValue } from "./fields.mjs";
import { fetchJson, rawBase } from "./upstream/records.mjs";
import { refreshHyperframes } from "./upstream/hyperframes.mjs";
import { refreshAnimate } from "./upstream/animate-css.mjs";
import { refreshMotion } from "./upstream/motion-primitives.mjs";
var ADAPTERS = /* @__PURE__ */ new Map([
  ["hyperframes", refreshHyperframes],
  ["animate-css", refreshAnimate],
  ["motion-primitives", refreshMotion]
]);
async function refresh(value, selected, fetch = fetchText) {
  const data = validate(value);
  const fresh = clone(data);
  const byId = new Map(data.records.map((record) => [record.id, record]));
  const selectedIds = new Set(selected);
  const available = new Set(data.sources.map((source) => source.id));
  if (selectedIds.size === 0 || Array.from(selectedIds).some((id) => !available.has(id)))
    throw new CatalogError("unknown or empty source selection");
  const retained = fresh.records.filter(
    (record) => !selectedIds.has(record.source_id)
  );
  for (const source of fresh.sources) {
    if (!selectedIds.has(source.id)) continue;
    const commit = objectValue(
      await fetchJson(
        `https://api.github.com/repos/${source.repository}/commits/main`,
        fetch
      ),
      "commit response"
    );
    const revision = commit["sha"];
    if (typeof revision !== "string" || !SHA.test(revision))
      throw new CatalogError("commit response missing SHA");
    if (!(await fetch(rawBase(source, revision) + source.license_path)).includes(
      source.license.check
    ))
      throw new CatalogError(
        "source license changed; review it before refresh"
      );
    const adapter = ADAPTERS.get(source.adapter);
    if (adapter === void 0) throw new CatalogError("unknown adapter");
    const records = await adapter(source, revision, fetch);
    const newIds = new Set(records.map((record) => record.id));
    for (const record of records) {
      const old = byId.get(record.id);
      if (old === void 0) continue;
      record.usage = clone(old.usage);
      record.notes = clone(old.notes);
      const presentation = usableRecord(old, revision);
      record.localization = Object.fromEntries(
        Object.entries(presentation.localization ?? {}).filter(
          ([, value2]) => value2.source_hash === contentHash(record)
        )
      );
      record.visual_links = (presentation.visual_links ?? []).filter(
        (link) => link.target_fingerprint === visualFingerprint(record)
      );
    }
    for (const old of byId.values())
      if (old.source_id === source.id && !newIds.has(old.id) && (old.usage.length !== 0 || old.notes.length !== 0)) {
        const retired = clone(old);
        retired.available = false;
        records.push(retired);
      }
    retained.push(...records);
    fresh.revisions[source.id] = revision;
  }
  fresh.records = retained.toSorted((a, b) => compareText(a.id, b.id));
  return validate(fresh);
}
export {
  ADAPTERS,
  refresh
};
