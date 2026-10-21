// packages/contracts/src/catalog/browser.ts
import { isString } from "../core.mjs";
function property(value, key) {
  if (value === null || value === void 0) return void 0;
  const result = Reflect.get(Object(value), key);
  return result;
}
function object(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function finite(value) {
  return typeof value === "number" && Number.isFinite(value);
}
function validPlayback(value) {
  return property(value, "ready") === true && ["duration", "first_time", "second_time"].every(
    (key) => typeof property(value, key) === "number" && Number.isFinite(property(value, key))
  ) && Number(property(value, "duration")) > 0 && property(value, "first_time") !== property(value, "second_time");
}
function isMeasuredNativeProof(value) {
  return object(value) && validPlayback({ ...value, ready: true }) && typeof value["payload"] === "string";
}
function arrayOf(value, guard) {
  if (!Array.isArray(value)) return false;
  const length = value.length;
  for (let index = 0; index < length; index++)
    if (!guard(value[index])) return false;
  return true;
}
function isViewerUsage(value) {
  return object(value) && typeof value["file"] === "string";
}
function isViewerRecord(value) {
  if (!object(value)) return false;
  for (const key of [
    "id",
    "source_id",
    "kind",
    "name",
    "title",
    "description",
    "video_reason",
    "source_url",
    "metadata_url",
    "compatibility"
  ])
    if (typeof value[key] !== "string") return false;
  for (const key of ["tags", "video_roles"])
    if (!arrayOf(value[key], isString)) return false;
  if (!arrayOf(value["usage"], isViewerUsage)) return false;
  const links = value["visual_links"];
  if (links !== void 0 && !arrayOf(links, object)) return false;
  const locales = value["localization"];
  return locales === void 0 || object(locales) && Object.values(locales).every(object);
}
function isViewerSource(value) {
  return object(value) && ["id", "name", "repository", "license_path"].every(
    (key) => typeof value[key] === "string"
  ) && object(value["license"]) && typeof value["license"]["id"] === "string";
}
function isViewerPayload(value) {
  return object(value) && arrayOf(value["records"], isViewerRecord) && arrayOf(value["sources"], isViewerSource) && object(value["revisions"]);
}
function stringValue(value) {
  const result = Reflect.apply(String, void 0, [value]);
  if (typeof result !== "string")
    throw new TypeError("Native String returned non-string");
  return result;
}
function joinText(values, separator) {
  const result = Reflect.apply(Array.prototype.join, values, [
    separator
  ]);
  if (typeof result !== "string")
    throw new TypeError("Native join returned non-string");
  return result;
}
export {
  finite,
  isMeasuredNativeProof,
  isViewerPayload,
  isViewerRecord,
  isViewerSource,
  joinText,
  object,
  property,
  stringValue,
  validPlayback
};
