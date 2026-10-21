// packages/story-node/src/paths.ts
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";
var here = path.dirname(fileURLToPath(import.meta.url));
var HERE = path.resolve(here, "../..");
var SKILL = path.dirname(HERE);
function resolved(p) {
  let abs = path.resolve(p);
  const suffix = [];
  while (!fs.existsSync(abs)) {
    const parent = path.dirname(abs);
    if (parent === abs) break;
    suffix.unshift(path.basename(abs));
    abs = parent;
  }
  return path.join(fs.realpathSync(abs), ...suffix);
}
function inside(p, root) {
  const rel = path.relative(root, p);
  return rel === "" || !rel.startsWith(`..${path.sep}`) && rel !== ".." && !path.isAbsolute(rel);
}
function gitRoot(p) {
  let dir = fs.existsSync(p) && fs.statSync(p).isDirectory() ? p : path.dirname(p);
  for (; ; ) {
    if (fs.existsSync(path.join(dir, ".git"))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
}
export {
  HERE,
  SKILL,
  gitRoot,
  inside,
  resolved
};
