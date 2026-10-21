// packages/catalog-node/src/html.ts
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import nodePath from "node:path";
import { CatalogError, message } from "./errors.mjs";
import { jsonText } from "./json.mjs";
import { usableRecord } from "./presentation.mjs";
import { validate } from "./schema.mjs";
function writeHtml(data, output, sourceId = null, scriptsRoot) {
  const catalog = validate(data);
  if (sourceId !== null && catalog.sources.every((source) => source.id !== sourceId))
    throw new CatalogError("unknown source filter: " + sourceId);
  const records = catalog.records.filter(
    (record) => record.available && (sourceId === null || record.source_id === sourceId)
  ).map(
    (record) => usableRecord(record, catalog.revisions[record.source_id] ?? "")
  );
  const embedded = jsonText({
    records,
    sources: catalog.sources,
    revisions: catalog.revisions
  }).replaceAll("<", String.raw`\u003c`).replaceAll(">", String.raw`\u003e`).replaceAll("&", String.raw`\u0026`);
  const script = readFileSync(
    nodePath.resolve(scriptsRoot, "catalog-ui.js"),
    "utf8"
  );
  const style = readFileSync(
    nodePath.resolve(scriptsRoot, "catalog-ui.css"),
    "utf8"
  );
  const page = `<!doctype html><html lang="hu"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'unsafe-inline' https:; connect-src https://hyperframes.heygen.com; img-src https: data:; frame-src https: about:; media-src https: blob:; font-src https: data:"><title>Anim\xE1ci\xF3katal\xF3gus</title><style>${style}</style></head><body><div id="app"></div><noscript>A katal\xF3gusn\xE9z\u0151h\xF6z JavaScript sz\xFCks\xE9ges. / JavaScript is required for the catalog viewer.</noscript><script id="catalog-data" type="application/json">${embedded}</script><script>${script}</script></body></html>`;
  const out = nodePath.resolve(output);
  try {
    mkdirSync(nodePath.dirname(out), { recursive: true });
    writeFileSync(out, page, "utf8");
  } catch (error) {
    throw new CatalogError("cannot write HTML: " + message(error));
  }
  return {
    schema_version: 1,
    command: "html",
    path: out,
    records: records.length,
    categories: new Set(records.flatMap((record) => record.video_roles)).size
  };
}
export {
  writeHtml
};
