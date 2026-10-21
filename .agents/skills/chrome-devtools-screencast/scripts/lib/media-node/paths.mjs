// packages/media-node/src/paths.ts
import { realpath, stat } from "node:fs/promises";
import path from "node:path";
import { UsageError } from "./errors.mjs";
var { resolve } = path;
async function physical(path2) {
  try {
    return await realpath(path2);
  } catch {
    return resolve(path2);
  }
}
async function sameFile(a, b) {
  return await physical(a) === await physical(b);
}
async function requireFile(path2) {
  let present;
  try {
    present = (await stat(path2)).isFile();
  } catch {
    present = false;
  }
  if (!present) throw new UsageError(`input file not found: ${path2}`);
}
export {
  requireFile,
  sameFile
};
