// packages/story-node/src/compiler/file.ts
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { compile } from "./authoring.mjs";
import { hasText, fail, message } from "../data.mjs";
import { gitRoot, HERE, inside, resolved, SKILL } from "../paths.mjs";
function buildFile(input, {
  out,
  keepProject = false
} = {}) {
  const src = fs.realpathSync(input);
  let data;
  try {
    data = JSON.parse(fs.readFileSync(src, "utf8"));
  } catch (error) {
    fail("$", `cannot read JSON: ${message(error)}`);
  }
  const artifact = compile(data);
  let tempDir, stage, fd;
  try {
    if (!hasText(out)) {
      tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "story-build-"));
      out = path.join(tempDir, "packet.json");
    }
    const dest = resolved(out), skill = fs.realpathSync(SKILL), script = fs.realpathSync(HERE);
    if (dest === src) fail("--out", "cannot overwrite input or its alias");
    if (fs.existsSync(dest)) {
      const a = fs.statSync(src), b = fs.statSync(dest);
      if (a.dev === b.dev && a.ino === b.ino)
        fail("--out", "cannot overwrite input hardlink");
      if (inside(dest, skill))
        fail("--out", "cannot overwrite installed skill source");
      if (fs.lstatSync(path.resolve(out)).isSymbolicLink())
        fail("--out", "output symlink is forbidden");
    }
    const roots = [
      gitRoot(src),
      gitRoot(script),
      gitRoot(path.resolve(".")),
      gitRoot(dest),
      skill
    ].filter((r) => r !== null);
    if (!keepProject && roots.some((root) => inside(dest, root)))
      fail("--out", "project/skill output requires --keep-project");
    if (inside(dest, script))
      fail("--out", "cannot write into installed scripts");
    stage = fs.mkdtempSync(path.join(path.dirname(dest), ".story-build-"));
    const staged = path.join(stage, "packet.json");
    fd = fs.openSync(staged, "wx");
    fs.writeFileSync(fd, JSON.stringify(artifact, null, 2) + "\n", "utf8");
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = void 0;
    fs.renameSync(staged, dest);
    try {
      fs.rmdirSync(stage);
    } catch {
    }
    stage = void 0;
    return {
      ok: true,
      status: "syntax-valid",
      path: dest,
      type: artifact.type,
      id: artifact.id.slice(0, 200),
      steps: artifact.storyboard.length,
      requiresTrustedPacket: artifact.preparation.requiresTrustedPacket
    };
  } catch (error) {
    if (fd !== void 0) fs.closeSync(fd);
    if (hasText(stage)) fs.rmSync(stage, { recursive: true, force: true });
    if (hasText(tempDir)) fs.rmSync(tempDir, { recursive: true, force: true });
    throw error;
  }
}
export {
  buildFile
};
