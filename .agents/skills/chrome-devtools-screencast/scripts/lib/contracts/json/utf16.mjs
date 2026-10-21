// packages/contracts/src/json/utf16.ts
function decodeUtf16Points(bytes, little) {
  if (bytes.length % 2 !== 0)
    return {
      ok: false,
      error: { message: "truncated UTF-16", byteOffset: bytes.length - 1 }
    };
  const points = [];
  const unit = (index) => little ? (bytes[index] ?? 0) + (bytes[index + 1] ?? 0) * 256 : (bytes[index] ?? 0) * 256 + (bytes[index + 1] ?? 0);
  for (let index = 0; index < bytes.length; index += 2) {
    const high = unit(index), low = index + 2 < bytes.length ? unit(index + 2) : void 0;
    if (high >= 55296 && high <= 56319 && low !== void 0 && low >= 56320 && low <= 57343) {
      points.push(65536 + (high - 55296) * 1024 + low - 56320);
      index += 2;
    } else points.push(high);
  }
  return { ok: true, value: points };
}
export {
  decodeUtf16Points
};
