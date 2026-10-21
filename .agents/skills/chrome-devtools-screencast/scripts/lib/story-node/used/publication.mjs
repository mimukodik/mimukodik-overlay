// packages/story-node/src/used/publication.ts
import fs from "node:fs";
import path from "node:path";
import { hasText, bytes, fail, str, message } from "../data.mjs";
import { gitRoot, inside, SKILL } from "../paths.mjs";
var USED_LIMIT = 64 * 1024;
function bounded(v, p) {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  if (typeof s !== "string") fail(p, "must be JSON data");
  if (Buffer.byteLength(s) > USED_LIMIT) fail(p, "exceeds 64 KiB limit");
  return s;
}
function absolute(v, p) {
  const s = str(v, p);
  if (!path.isAbsolute(s)) fail(p, "must be absolute");
  return s;
}
function readJSON(p) {
  absolute(p, "path");
  try {
    if (fs.statSync(p).size > USED_LIMIT) fail(p, "exceeds 64 KiB limit");
    const value = JSON.parse(fs.readFileSync(p, "utf8"));
    return value;
  } catch (error) {
    fail(p, `cannot read JSON: ${message(error)}`);
  }
}
function protectDirectory(dest, inputs = [], keepProject = false) {
  absolute(dest, "--out");
  if (fs.existsSync(dest) || fs.existsSync(path.resolve(dest)))
    fail("--out", "destination already exists");
  const parent = path.dirname(dest);
  if (!fs.existsSync(parent)) fail("--out", "parent directory missing");
  if (fs.realpathSync(parent) !== path.resolve(parent))
    fail("--out", "directory aliases/symlinks forbidden");
  const skill = fs.realpathSync(SKILL);
  if (inside(dest, skill)) fail("--out", "installed source is protected");
  const roots = [
    gitRoot(path.resolve(".")),
    gitRoot(skill),
    gitRoot(dest),
    ...inputs.map(gitRoot)
  ].filter((r) => r !== null);
  if (!keepProject && roots.some((r) => inside(dest, r)))
    fail("--out", "project output requires --keep-project");
}
function publishDirectory(dest, files) {
  let stage, fd;
  try {
    stage = fs.mkdtempSync(path.join(path.dirname(dest), ".used-story-"));
    for (const [name, value] of Object.entries(files)) {
      const b = Buffer.isBuffer(value) ? value : Buffer.from(bounded(bytes(value), name));
      if (b.length > USED_LIMIT) fail(name, "exceeds 64 KiB limit");
      fd = fs.openSync(path.join(stage, name), "wx", 384);
      fs.writeFileSync(fd, b);
      fs.fsyncSync(fd);
      fs.closeSync(fd);
      fd = void 0;
    }
    if (fs.existsSync(dest))
      fail(dest, "destination appeared during publication");
    fs.renameSync(stage, dest);
    stage = void 0;
  } finally {
    if (fd !== void 0) fs.closeSync(fd);
    if (hasText(stage)) fs.rmSync(stage, { recursive: true, force: true });
  }
}
function publishFile(dest, value) {
  const b = bounded(bytes(value), dest);
  if (fs.existsSync(dest)) {
    if (fs.lstatSync(dest).isSymbolicLink() || fs.statSync(dest).nlink !== 1 || fs.readFileSync(dest, "utf8") !== b)
      fail(dest, "conflicting existing result");
    return;
  }
  let stage, fd;
  try {
    stage = fs.mkdtempSync(path.join(path.dirname(dest), ".used-story-"));
    fd = fs.openSync(path.join(stage, "value.json"), "wx", 384);
    fs.writeFileSync(fd, b);
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = void 0;
    if (fs.existsSync(dest))
      fail(dest, "destination appeared during publication");
    fs.renameSync(path.join(stage, "value.json"), dest);
  } finally {
    if (fd !== void 0) fs.closeSync(fd);
    if (hasText(stage)) fs.rmSync(stage, { recursive: true, force: true });
  }
}
export {
  USED_LIMIT,
  absolute,
  bounded,
  protectDirectory,
  publishDirectory,
  publishFile,
  readJSON
};
