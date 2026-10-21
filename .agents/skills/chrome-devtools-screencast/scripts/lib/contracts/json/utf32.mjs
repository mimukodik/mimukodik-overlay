// packages/contracts/src/json/utf32.ts
function decodeUtf32Points(bytes, little) {
  if (bytes.length % 4 !== 0)
    return {
      ok: false,
      error: {
        message: "truncated UTF-32",
        byteOffset: bytes.length - bytes.length % 4
      }
    };
  const points = [];
  for (let index = 0; index < bytes.length; index += 4) {
    const point = little ? (bytes[index] ?? 0) + (bytes[index + 1] ?? 0) * 256 + (bytes[index + 2] ?? 0) * 65536 + (bytes[index + 3] ?? 0) * 16777216 : (bytes[index] ?? 0) * 16777216 + (bytes[index + 1] ?? 0) * 65536 + (bytes[index + 2] ?? 0) * 256 + (bytes[index + 3] ?? 0);
    if (point > 1114111)
      return {
        ok: false,
        error: { message: "invalid UTF-32 codepoint", byteOffset: index }
      };
    points.push(point);
  }
  return { ok: true, value: points };
}
export {
  decodeUtf32Points
};
