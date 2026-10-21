// packages/catalog-node/src/proof.ts
import { CatalogError } from "./errors.mjs";
import {
  choice,
  hasPattern,
  objectValue,
  SHA,
  HASH,
  text,
  url
} from "./fields.mjs";
import { finiteNumber, integer, jsonIdentity } from "./json.mjs";
import { visualFingerprint } from "./presentation.mjs";
function optionalProofFields(value, label) {
  const proof = objectValue(value, label);
  for (const key of ["title", "payload", "url", "heading", "named"])
    if (key in proof && typeof proof[key] !== "string")
      throw new CatalogError(`${label}.${key} must be a string`);
  for (const key of ["moving", "identity", "ready", "advancing"])
    if (key in proof && typeof proof[key] !== "boolean")
      throw new CatalogError(`${label}.${key} must be boolean`);
  for (const key of ["duration", "first_time", "second_time"])
    if (key in proof && finiteNumber(proof[key]) === void 0)
      throw new CatalogError(`${label}.${key} must be finite numeric`);
  if ("example_panels" in proof) {
    const count = integer(proof["example_panels"]);
    if (count === void 0 || count < 0n || finiteNumber(proof["example_panels"]) === void 0)
      throw new CatalogError(
        `${label}.example_panels must be a nonnegative integer`
      );
  }
  if ("url" in proof) url(proof["url"]);
  return proof;
}
function nativePayload(record, value) {
  const payload = text(value, "browser.payload");
  let parsed;
  try {
    parsed = new URL(payload, "https://hyperframes.heygen.com");
  } catch {
    throw new CatalogError("invalid native payload URL");
  }
  const structural = payload.replace(/^[\u{0}-\u{20}]+/u, "").replaceAll(/[\t\n\r]/g, "");
  const authority = /^(?:https:)?\/\/([^/?#]*)/i.exec(structural)?.[1];
  if (authority !== void 0 && authority !== "hyperframes.heygen.com" || parsed.protocol !== "https:" || parsed.host !== "hyperframes.heygen.com" || parsed.username !== "" || parsed.password !== "" || parsed.pathname !== `/public/catalog/${record.kind}s/${record.name}.json` || parsed.search !== "" || parsed.hash !== "")
    throw new CatalogError("native demo needs exact official item payload");
  return payload;
}
function isVisual(value, record, revision) {
  const visual = objectValue(value, "visual link");
  choice(
    visual["status"],
    /* @__PURE__ */ new Set(["verified", "invalid", "unverified", "restricted"]),
    "visual link status"
  );
  choice(
    visual["kind"],
    /* @__PURE__ */ new Set(["image", "video", "demo", "picker"]),
    "visual link kind"
  );
  hasPattern(
    visual["target_fingerprint"],
    HASH,
    "visual link needs target_fingerprint"
  );
  const target = url(visual["url"]);
  text(visual["evidence"], "visual evidence");
  if ("final_url" in visual) url(visual["final_url"]);
  if (visual["revision"] === revision && visual["target_fingerprint"] === visualFingerprint(record) && ![
    ...record.catalog_url === void 0 ? [] : [record.catalog_url],
    ...record.preview_urls
  ].includes(target))
    throw new CatalogError("visual URL is not a record target");
  if ("browser" in visual)
    optionalProofFields(visual["browser"], "browser proof");
  if (record.source_id === "hyperframes" && visual["kind"] === "demo" && visual["status"] === "verified") {
    const proof = optionalProofFields(visual["browser"] ?? {}, "browser proof");
    nativePayload(record, proof["payload"]);
    const duration = finiteNumber(proof["duration"]);
    if (duration === void 0 || duration <= 0 || !("first_time" in proof) || !("second_time" in proof) || jsonIdentity(proof["first_time"]) === jsonIdentity(proof["second_time"]))
      throw new CatalogError(
        "native demo needs matching browser playback proof"
      );
  }
  if ("embed" in visual) {
    const embed = objectValue(visual["embed"], "embed");
    choice(
      embed["status"],
      /* @__PURE__ */ new Set(["verified", "unverified", "restricted"]),
      "embed status"
    );
    if (embed["method"] !== "iframe")
      throw new CatalogError("invalid embed method");
    text(embed["evidence"], "embed evidence");
    if ("url" in embed && url(embed["url"]) !== target)
      throw new CatalogError("embed URL must equal audited visual URL");
    if ("proof" in embed) optionalProofFields(embed["proof"], "embed proof");
    if (embed["status"] === "verified") {
      const proof = optionalProofFields(embed["proof"], "embed proof");
      const proofUrl = url(proof["url"]);
      if (proof["moving"] !== true || proofUrl.split("#", 1)[0] !== target.split("#", 1)[0])
        throw new CatalogError("embed needs matching nested motion proof");
      if (record.source_id === "animate-css" && proof["named"] !== record.name)
        throw new CatalogError("embed needs exact named picker proof");
      if (record.source_id === "motion-primitives") {
        const heading = typeof proof["heading"] === "string" ? proof["heading"].toLowerCase().replaceAll("-", " ") : "";
        const count = integer(proof["example_panels"]);
        if (!heading.includes(record.name.replaceAll("-", " ")) || count === void 0 || count < 1n)
          throw new CatalogError("embed needs exact component example proof");
      }
    }
  }
  hasPattern(visual["revision"], SHA, "visual link needs revision");
  return true;
}
export {
  isVisual,
  nativePayload,
  optionalProofFields
};
