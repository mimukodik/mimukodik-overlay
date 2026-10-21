// packages/catalog-node/src/usage.ts
import { readFileSync, realpathSync, existsSync } from "node:fs";
import nodePath from "node:path";
import { CatalogError } from "./errors.mjs";
import { clone, compareText, jsonText } from "./json.mjs";
import { validate } from "./schema.mjs";
function resolved(path) {
  const absolute = nodePath.resolve(path);
  if (existsSync(absolute)) return realpathSync(absolute);
  const parent = nodePath.dirname(absolute);
  return parent === absolute ? absolute : nodePath.resolve(resolved(parent), nodePath.relative(parent, absolute));
}
function inside(root, path) {
  const suffix = nodePath.relative(root, path);
  return suffix !== "" && !suffix.startsWith("../") && suffix !== ".." && !nodePath.isAbsolute(suffix);
}
function checkUsage(data, repoRoot) {
  const catalog = validate(data);
  const root = resolved(repoRoot);
  let checked = 0;
  const missing = [];
  for (const record of catalog.records)
    for (const use of record.usage) {
      checked++;
      const path = resolved(nodePath.resolve(root, use.file));
      if (!inside(root, path))
        throw new CatalogError("usage path escapes repository: " + use.file);
      let source = "";
      try {
        source = readFileSync(path, "utf8");
      } catch {
      }
      const escaped = use.function.replaceAll(
        /[.*+?^${}()|[\]\\]/g,
        String.raw`\$&`
      );
      if (!new RegExp(
        String.raw`(?:const|let|var|function)\s+${escaped}\s*(?:=|\()`
      ).test(source))
        missing.push({ id: record.id, file: use.file, function: use.function });
    }
  if (missing.length !== 0)
    throw new CatalogError(
      "missing usage references: " + jsonText(missing, void 0, true)
    );
  return { schema_version: 1, command: "check-usage", valid: true, checked };
}
function markUsed(data, recordId, filename, functionName, relationship, detail, repoRoot) {
  const updated = clone(validate(data));
  const record = updated.records.find((record2) => record2.id === recordId);
  if (record === void 0)
    throw new CatalogError("unknown record ID: " + recordId);
  const use = { file: filename, function: functionName, relationship, detail };
  record.usage = [
    ...record.usage.filter(
      (old) => old.file !== filename || old.function !== functionName
    ),
    use
  ].toSorted(
    (a, b) => a.file === b.file ? compareText(a.function, b.function) : compareText(a.file, b.file)
  );
  validate(updated);
  const check = clone(updated);
  for (const other of check.records)
    other.usage = other.id === recordId ? [use] : [];
  checkUsage(check, repoRoot);
  return updated;
}
export {
  checkUsage,
  inside,
  markUsed,
  resolved
};
