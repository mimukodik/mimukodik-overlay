// packages/catalog-node/src/arguments.ts
import { parseArgs } from "node:util";
import { CatalogError, message } from "./errors.mjs";
function argumentsFor(argv, spec) {
  const options = {};
  for (const key of spec.strings) options[key] = { type: "string" };
  for (const key of spec.booleans ?? []) options[key] = { type: "boolean" };
  for (const key of spec.multiple ?? [])
    options[key] = { type: "string", multiple: true };
  try {
    return parseArgs({
      args: [...argv],
      options,
      strict: true,
      allowPositionals: true
    });
  } catch (error) {
    throw new CatalogError(message(error));
  }
}
function option(values, name, fallback) {
  const value = values[name];
  if (typeof value === "string") return value;
  if (fallback !== void 0) return fallback;
  throw new CatalogError(`the following arguments are required: --${name}`);
}
function optional(values, name) {
  const value = values[name];
  return typeof value === "string" ? value : null;
}
export {
  argumentsFor,
  option,
  optional
};
