// packages/catalog-node/src/links/http-audit.ts
import { CatalogError, message } from "../errors.mjs";
import { concurrentMap, httpRead } from "../http.mjs";
import { compareText } from "../json.mjs";
import { visualFingerprint } from "../presentation.mjs";
import { validate } from "../schema.mjs";
import { document } from "./document.mjs";
var LIMIT = 2 * 1024 * 1024;
async function getTarget(link, request = globalThis.fetch) {
  try {
    const response = await httpRead(
      link,
      LIMIT,
      15e3,
      {
        "User-Agent": "Mozilla/5.0 (screencast-catalog-link-audit)",
        Accept: "text/html,image/*,video/*"
      },
      request
    );
    return {
      status: response.status,
      url: response.url,
      content_type: response.status >= 400 ? "" : response.contentType,
      body: response.status >= 400 ? new Uint8Array() : response.body,
      bounded: !(response.status >= 400) && response.bounded
    };
  } catch (error) {
    return {
      status: 0,
      url: link,
      content_type: "",
      body: new Uint8Array(),
      bounded: false,
      error: Array.from(message(error)).slice(0, 1e3).join("")
    };
  }
}
function starts(body, bytes) {
  return bytes.every((value, index) => body[index] === value);
}
function sliceText(body, start, end) {
  return new TextDecoder().decode(body.subarray(start, end));
}
function assess(record, link, response) {
  const status = response.status;
  const mime = response.content_type.split(";", 1)[0] ?? "";
  const body = response.body;
  let kind = link === record.catalog_url ? "demo" : "image";
  let state = "unverified";
  let evidence;
  if ([401, 403, 429].includes(status)) {
    state = "restricted";
    evidence = `HTTP ${String(status)}: automated access restricted; not verified.`;
  } else if (status !== 200) {
    state = status === 0 || Number.isNaN(status) ? "unverified" : "invalid";
    evidence = `HTTP ${String(status)}; target not validated.`;
  } else if (mime.startsWith("image/")) {
    const image = starts(body, [137, 80, 78, 71, 13, 10, 26, 10]) || starts(body, [255, 216, 255]) || ["GIF87a", "GIF89a"].includes(sliceText(body, 0, 6)) || sliceText(body, 0, 4) === "RIFF" && sliceText(body, 8, 12) === "WEBP";
    kind = "image";
    state = image && link.toLowerCase().includes(record.name.toLowerCase()) ? "verified" : "unverified";
    evidence = state === "verified" ? "Image bytes and exact source-assigned item name in URL." : "Image identity or bytes not established.";
  } else if (mime.startsWith("video/")) {
    kind = "video";
    const video = sliceText(body, 4, 8) === "ftyp" || starts(body, [26, 69, 223, 163]);
    state = video && link.toLowerCase().includes(record.name.toLowerCase()) ? "verified" : "unverified";
    evidence = state === "verified" ? "Video container and exact source-assigned item name in URL." : "Video identity or container not established.";
  } else if (mime === "text/html") {
    const doc = document(
      new TextDecoder("utf-8", { ignoreBOM: true }).decode(body)
    );
    const visible = doc.text.join(" ").toLowerCase();
    const title = doc.title.toLowerCase();
    const matched = title.includes(record.title.toLowerCase()) || title.includes(record.name.toLowerCase().replaceAll("-", " "));
    if (["404", "not found", "access denied", "sign in", "just a moment"].some(
      (text) => title.includes(text)
    )) {
      state = "invalid";
      evidence = "Soft error/login/challenge title: " + Array.from(doc.title).slice(0, 180).join("");
    } else if (record.source_id === "animate-css") {
      const picker = doc.tags.some(
        ({ attributes }) => attributes["data-animation"] === record.name
      );
      state = picker && visible.includes("see animations") ? "verified" : "unverified";
      kind = "picker";
      evidence = state === "verified" ? "Official named animation picker entry and visible See animations control." : "Named picker entry not present.";
    } else if (!matched) {
      state = "invalid";
      evidence = "Page title does not identify requested item: " + Array.from(doc.title).slice(0, 180).join("");
    } else if (record.source_id === "motion-primitives") {
      const preview = doc.tags.some(
        ({ attributes }) => attributes["data-state"] === "active" && attributes["role"] === "tabpanel"
      );
      state = preview && visible.includes("examples") && visible.includes("preview") ? "verified" : "unverified";
      evidence = state === "verified" ? "Exact item title and rendered active preview example panel." : "Exact item title, but rendered interactive demo not established.";
    } else
      evidence = "Exact item title; matching ready player and advancing playback require browser verification.";
  } else {
    state = "invalid";
    evidence = "Expected visual target, received " + (mime === "" ? "unknown content type" : mime);
  }
  return {
    url: link,
    final_url: response.url,
    kind,
    status: state,
    http_status: status,
    evidence,
    target_fingerprint: visualFingerprint(record)
  };
}
function targets(record) {
  return [
    ...record.catalog_url === void 0 ? [] : [record.catalog_url],
    ...record.preview_urls
  ];
}
async function audit(data, source = null, fetch = getTarget) {
  const catalog = validate(data);
  if ((source ?? "") !== "" && catalog.sources.every((value) => value.id !== source))
    throw new CatalogError("unknown source");
  const records = catalog.records.filter(
    (record) => record.available && ((source ?? "") === "" || record.source_id === source)
  );
  const links = Array.from(new Set(records.flatMap(targets))).toSorted(
    compareText
  );
  const replies = await concurrentMap(
    links,
    6,
    async (link) => [link, await fetch(link)]
  );
  const responses = new Map(replies);
  const results = records.flatMap(
    (record) => targets(record).map((link) => {
      const response = responses.get(link);
      if (response === void 0)
        throw new CatalogError("missing target response");
      return {
        id: record.id,
        source_id: record.source_id,
        revision: catalog.revisions[record.source_id] ?? "",
        ...assess(record, link, response)
      };
    })
  );
  return {
    schema_version: 1,
    records: records.length,
    unique_targets: links.length,
    results
  };
}
export {
  LIMIT,
  assess,
  audit,
  getTarget,
  targets
};
