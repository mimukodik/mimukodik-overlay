// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}

// packages/catalog-browser/src/preview/binding.ts
import {
  object,
  isMeasuredNativeProof
} from "../../contracts/catalog.mjs";
function httpsURL(value) {
  if (typeof value !== "string" || !truthy(value.trim())) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !truthy(url.username) && !truthy(url.password) ? url : null;
  } catch {
    return null;
  }
}
async function previewBound(record, link, revisions) {
  if (!object(link) || link.status !== "verified" || record.id !== record.source_id + ":" + record.kind + ":" + record.name || typeof link.revision !== "string" || !/^[a-f0-9]{40}$/.test(link.revision) || link.revision !== revisions[record.source_id] || !truthy(httpsURL(link.url)) || !Array.isArray(record.preview_urls) || record.preview_urls.some((url) => typeof url !== "string") || !(record.preview_urls.some((url) => url === link.url) || record.catalog_url === link.url))
    return false;
  const bytes = new TextEncoder().encode(
    JSON.stringify([record.catalog_url ?? null, record.preview_urls])
  );
  const fingerprint = [
    ...new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256", bytes))
  ].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  if (link.target_fingerprint !== fingerprint) return false;
  if (link.kind === "image" || link.kind === "video") return true;
  if (record.source_id === "hyperframes") {
    const proof2 = link.browser;
    if (link.kind !== "demo" || !isMeasuredNativeProof(proof2)) return false;
    let url;
    try {
      url = new URL(proof2.payload, "https://hyperframes.heygen.com");
    } catch {
      return false;
    }
    return url.origin === "https://hyperframes.heygen.com" && !truthy(url.username) && !truthy(url.password) && url.pathname === "/public/catalog/" + record.kind + "s/" + record.name + ".json" && !truthy(url.search) && !truthy(url.hash);
  }
  if (!["animate-css", "motion-primitives"].includes(record.source_id) || link.kind !== "demo" && link.kind !== "picker")
    return false;
  const embed = link.embed, proof = object(embed) ? embed["proof"] : void 0;
  if (!object(embed) || embed["status"] !== "verified" || embed["method"] !== "iframe" || "url" in embed && embed["url"] !== link.url || !object(proof) || proof["moving"] !== true || !truthy(httpsURL(proof["url"])))
    return false;
  const proofURL = proof["url"];
  if (typeof proofURL !== "string" || typeof link.url !== "string" || proofURL.split("#", 1)[0] !== link.url.split("#", 1)[0])
    return false;
  return record.source_id === "animate-css" ? proof["named"] === record.name : typeof proof["heading"] === "string" && proof["heading"].toLowerCase().replaceAll("-", " ").includes(record.name.replaceAll("-", " ")) && Number.isInteger(proof["example_panels"]) && Number(proof["example_panels"]) > 0;
}
export {
  httpsURL,
  previewBound
};
