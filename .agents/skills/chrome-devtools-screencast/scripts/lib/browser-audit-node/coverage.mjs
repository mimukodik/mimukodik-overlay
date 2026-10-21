// packages/browser-audit-node/src/coverage.ts
import { createHash } from "node:crypto";
import { truthy, object, text, list } from "./data.mjs";
function coverage(rawRecords, rawRevisions) {
  const available = list(rawRecords).map(object).filter((row) => truthy(row["available"])), revisions = object(rawRevisions), samples = [];
  const predicates = [
    [
      "implemented-native",
      (row) => row["source_id"] === "hyperframes" && list(row["usage"] ?? []).some(
        (usage) => object(usage)["relationship"] === "adapted"
      )
    ],
    [
      "inspired-native",
      (row) => list(row["usage"] ?? []).length > 0 && list(row["usage"] ?? []).every(
        (usage) => object(usage)["relationship"] !== "adapted"
      )
    ],
    ["related-react", (row) => row["source_id"] === "motion-primitives"],
    ["related-css", (row) => row["source_id"] === "animate-css"],
    [
      "unverified-preview",
      (row) => list(row["visual_links"] ?? []).map(object).every(
        (link) => link["status"] !== "verified" || link["kind"] === "image" || link["revision"] !== revisions[text(row["source_id"])]
      )
    ]
  ];
  for (const [name, predicate] of predicates) {
    const record = available.find(predicate);
    if (record !== void 0)
      samples.push({ name, query: text(record["name"]) });
  }
  const previews = [];
  for (const modality of ["image", "video", "native", "foreign"]) {
    for (const record of available) {
      const fingerprint = createHash("sha256").update(
        JSON.stringify([record["catalog_url"], record["preview_urls"]])
      ).digest("hex"), links = list(record["visual_links"] ?? []).map(object).filter((link2) => link2["status"] === "verified");
      const index = links.findIndex(
        (link2) => link2["revision"] === revisions[text(record["source_id"])] && link2["target_fingerprint"] === fingerprint && (modality === "image" ? link2["kind"] === "image" : modality === "video" ? link2["kind"] === "video" : modality === "native" ? record["source_id"] === "hyperframes" && link2["kind"] === "demo" && truthy(
          link2["browser"] !== void 0 && object(link2["browser"])["payload"]
        ) : ["demo", "picker"].includes(text(link2["kind"])) && link2["embed"] !== void 0 && object(link2["embed"])["status"] === "verified")
      );
      const link = links[index];
      if (link !== void 0) {
        previews.push({
          modality,
          id: text(record["id"]),
          index,
          url: text(link["url"])
        });
        break;
      }
    }
  }
  const category = available.find(
    (row) => list(row["video_roles"] ?? []).length > 0
  );
  return {
    samples,
    category: category === void 0 ? "all" : text(list(category["video_roles"])[0]),
    previews
  };
}
export {
  coverage
};
