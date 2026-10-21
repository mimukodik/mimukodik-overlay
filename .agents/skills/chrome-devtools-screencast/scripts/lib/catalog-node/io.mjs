// packages/catalog-node/src/io.ts
import {
  closeSync,
  existsSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  unlinkSync,
  writeFileSync,
  chmodSync
} from "node:fs";
import nodePath from "node:path";
import { randomUUID } from "node:crypto";
import { CatalogError, message } from "./errors.mjs";
import { jsonText, readJsonText } from "./json.mjs";
import { validate } from "./schema.mjs";
function readStrictJson(path) {
  try {
    return readJsonText(readFileSync(path), "reject");
  } catch (error) {
    throw new CatalogError(`cannot read JSON ${path}: ${message(error)}`);
  }
}
function readJson(path) {
  try {
    return readJsonText(readFileSync(path));
  } catch (error) {
    throw new CatalogError(`cannot read JSON ${path}: ${message(error)}`);
  }
}
function writeAtomic(output, content, prefix, mode, operations = defaultOperations()) {
  const temporary = `${nodePath.dirname(output)}/${prefix}${randomUUID()}`;
  let fd;
  try {
    fd = openSync(temporary, "wx", 384);
    writeFileSync(fd, content, "utf8");
    closeSync(fd);
    fd = void 0;
    chmodSync(temporary, mode);
    operations.rename(temporary, output);
  } finally {
    if (fd !== void 0) closeSync(fd);
    if (existsSync(temporary)) unlinkSync(temporary);
  }
}
function atomicWrite(path, data) {
  const payload = jsonText(validate(data), 2) + "\n";
  mkdirSync(nodePath.dirname(path), { recursive: true });
  writeAtomic(path, payload, `.${nodePath.basename(path)}.`, 384);
}
function defaultOperations() {
  return { rename: renameSync };
}
export {
  atomicWrite,
  readJson,
  readStrictJson,
  writeAtomic
};
