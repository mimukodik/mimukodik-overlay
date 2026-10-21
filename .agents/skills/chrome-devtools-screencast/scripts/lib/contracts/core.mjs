// packages/contracts/src/core/index.ts
function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
var isString = (value) => typeof value === "string";
function decode(candidate, guard) {
  return guard(candidate) ? { ok: true, value: candidate } : { ok: false, error: "Input does not satisfy the required structure" };
}
function decodeArray(candidate, guard) {
  if (!Array.isArray(candidate))
    return { ok: false, error: "Expected an array" };
  const values = [];
  for (const item of candidate) {
    if (!guard(item))
      return {
        ok: false,
        error: `Invalid item at index ${String(values.length)}`
      };
    values.push(item);
  }
  return { ok: true, value: values };
}
export {
  decode,
  decodeArray,
  isRecord,
  isString
};
