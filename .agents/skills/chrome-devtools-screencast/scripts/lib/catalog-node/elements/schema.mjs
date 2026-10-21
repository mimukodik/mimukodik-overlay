// packages/catalog-node/src/elements/schema.ts
import { isRecord } from "../../contracts/core.mjs";
import { statSync } from "node:fs";
import nodePath from "node:path";
import { CatalogError } from "../errors.mjs";
import { integer } from "../json.mjs";
import { text } from "../fields.mjs";
import { inside, resolved } from "../usage.mjs";
var FIELDS = [
  "id",
  "name",
  "category",
  "variant",
  "status",
  "description",
  "content_fields",
  "call",
  "sources"
];
function exactFields(value, fields) {
  return isRecord(value) && Object.keys(value).length === fields.length && fields.every((key) => Object.hasOwn(value, key));
}
function stringList(value, context) {
  if (!Array.isArray(value))
    throw new CatalogError(context + " must be a list");
  const result = value.map((item) => text(item, context + " item"));
  if (result.length !== new Set(result).size)
    throw new CatalogError(context + " must contain unique values");
  return result;
}
function isElement(value, index, root) {
  const context = "element " + String(index);
  if (!exactFields(value, FIELDS))
    throw new CatalogError(context + " has missing or unknown fields");
  for (const key of ["id", "name", "category", "variant", "description"])
    text(value[key], `${context}.${key}`);
  if (typeof value["id"] !== "string" || !/^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+$/.test(value["id"]))
    throw new CatalogError(
      context + ".id must be a lowercase dotted identifier"
    );
  if (!["available", "planned"].includes(
    typeof value["status"] === "string" ? value["status"] : ""
  ))
    throw new CatalogError(context + ".status must be available or planned");
  const fields = stringList(
    value["content_fields"],
    context + ".content_fields"
  );
  if (fields.some((field) => !/^[A-Za-z_][A-Za-z0-9_]*$/.test(field)))
    throw new CatalogError(
      context + ".content_fields must contain parameter names"
    );
  const sources = stringList(value["sources"], context + ".sources");
  for (const source of sources) {
    if (nodePath.posix.isAbsolute(source) || source.split("/").includes("..") || source.includes("\\"))
      throw new CatalogError(context + ".sources must stay within the skill");
    const path = resolved(nodePath.resolve(root, source));
    let file = false;
    try {
      file = statSync(path).isFile();
    } catch {
    }
    if (!inside(root, path) || !file)
      throw new CatalogError(
        context + ".sources file is missing or outside the skill: " + source
      );
  }
  if (value["status"] === "available") {
    text(value["call"], context + ".call");
    if (sources.length === 0)
      throw new CatalogError(context + ": available elements need a source");
  } else if (value["call"] !== null)
    throw new CatalogError(
      context + ": planned elements cannot claim a current call"
    );
  return true;
}
function validateElements(data, skillRoot) {
  if (!exactFields(data, ["schema_version", "elements"]))
    throw new CatalogError("root fields must be schema_version and elements");
  if (integer(data["schema_version"]) !== 1n)
    throw new CatalogError("schema_version must be integer 1");
  const values = data["elements"];
  if (!Array.isArray(values) || values.length === 0)
    throw new CatalogError("elements must be a nonempty list");
  const elements = [];
  const seen = /* @__PURE__ */ new Set();
  const root = resolved(skillRoot);
  for (const [index, item] of values.entries()) {
    if (!isElement(item, index, root))
      throw new CatalogError("invalid element");
    if (seen.has(item.id))
      throw new CatalogError("duplicate element id: " + item.id);
    seen.add(item.id);
    elements.push(item);
  }
  return elements;
}
export {
  validateElements
};
