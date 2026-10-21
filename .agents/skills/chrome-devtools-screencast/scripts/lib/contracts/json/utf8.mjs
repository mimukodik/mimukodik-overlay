// packages/contracts/src/json/utf8.ts
function decodeUtf8Points(bytes, surrogatepass = false) {
  const points = [];
  for (let index = 0; index < bytes.length; ) {
    const start = index, first = bytes[index++];
    const invalid = () => ({
      ok: false,
      error: { message: "invalid UTF-8", byteOffset: start }
    });
    if (first === void 0) return invalid();
    if (first < 128) {
      points.push(first);
      continue;
    }
    const width = first >= 194 && first <= 223 ? 2 : first >= 224 && first <= 239 ? 3 : first >= 240 && first <= 244 ? 4 : 0;
    if (width === 0) return invalid();
    let point = first & 127 >> width;
    for (let continuation = 1; continuation < width; continuation++) {
      const next = bytes[index++];
      if (next === void 0 || next < 128 || next > 191) return invalid();
      point = point * 64 + (next & 63);
    }
    if (point < (width === 2 ? 128 : width === 3 ? 2048 : 65536) || point > 1114111 || !surrogatepass && point >= 55296 && point <= 57343)
      return invalid();
    points.push(point);
  }
  return { ok: true, value: points };
}
function decodeUtf8(bytes) {
  const result = decodeUtf8Points(bytes);
  return result.ok ? {
    ok: true,
    value: result.value.map((point) => String.fromCodePoint(point)).join("")
  } : { ok: false, error: result.error.message };
}
function encodeUtf8(text) {
  const bytes = [];
  for (const character of text) {
    const point = character.codePointAt(0);
    if (point === void 0 || point >= 55296 && point <= 57343)
      return { ok: false, error: "unpaired Unicode surrogate" };
    if (point < 128) bytes.push(point);
    else if (point < 2048) bytes.push(192 | point >> 6, 128 | point & 63);
    else if (point < 65536)
      bytes.push(
        224 | point >> 12,
        128 | point >> 6 & 63,
        128 | point & 63
      );
    else
      bytes.push(
        240 | point >> 18,
        128 | point >> 12 & 63,
        128 | point >> 6 & 63,
        128 | point & 63
      );
  }
  return { ok: true, value: new Uint8Array(bytes) };
}
export {
  decodeUtf8,
  decodeUtf8Points,
  encodeUtf8
};
