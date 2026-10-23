// skill/contracts/src/core/index.ts
function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function decode(candidate, guard) {
  return guard(candidate) ? { ok: true, value: candidate } : { ok: false, error: "Input does not satisfy the required structure" };
}

export {
  isRecord,
  decode
};
