// packages/catalog-node/src/errors.ts
var CatalogError = class extends Error {
  name = "CatalogError";
};
var SourceError = class extends Error {
  name = "SourceError";
};
function message(error) {
  return error instanceof Error ? error.message : String(error);
}
export {
  CatalogError,
  SourceError,
  message
};
