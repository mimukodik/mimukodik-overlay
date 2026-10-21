// packages/media-node/src/atoms.ts
import { open } from "node:fs/promises";
async function readTopLevelAtoms(reader, options = {}) {
  const atoms = [];
  let pos = 0n;
  while (pos + 8n <= reader.size) {
    options.checkpoint?.();
    const header = await reader.read(pos, 8);
    if (header.length < 8) break;
    const view = new DataView(
      header.buffer,
      header.byteOffset,
      header.byteLength
    );
    let size = BigInt(view.getUint32(0));
    const kind = String.fromCodePoint(...header.subarray(4, 8));
    if (size === 1n) {
      options.checkpoint?.();
      const ext = await reader.read(pos + 8n, 8);
      if (ext.length < 8) break;
      size = new DataView(
        ext.buffer,
        ext.byteOffset,
        ext.byteLength
      ).getBigUint64(0);
    } else if (size === 0n) size = reader.size - pos;
    if (size < 8n) break;
    atoms.push([kind, pos, size]);
    options.checkpoint?.();
    pos += size;
  }
  return atoms;
}
function faststartFromAtoms(atoms) {
  const moov = atoms.find(([kind]) => kind === "moov");
  const mdat = atoms.find(([kind]) => kind === "mdat");
  return moov !== void 0 && (mdat === void 0 || moov[1] < mdat[1]);
}
async function isFaststart(path) {
  const file = await open(path, "r");
  try {
    const stat = await file.stat({ bigint: true });
    return faststartFromAtoms(
      await readTopLevelAtoms({
        size: stat.size,
        async read(offset, length) {
          const block = Buffer.alloc(length);
          const result = await file.read(block, 0, length, offset);
          return block.subarray(0, result.bytesRead);
        }
      })
    );
  } finally {
    await file.close();
  }
}
export {
  faststartFromAtoms,
  isFaststart,
  readTopLevelAtoms
};
