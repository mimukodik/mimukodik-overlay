// packages/contracts/src/json/input.ts
import {
  isOriginalText,
  originalTextFromPoints,
  originalTextPoints
} from "./text.mjs";
import { decodeUtf8Points } from "./utf8.mjs";
import { decodeUtf16Points } from "./utf16.mjs";
import { decodeUtf32Points } from "./utf32.mjs";
function detectJsonEncoding(bytes) {
  const starts = (...prefix) => prefix.every((point, index) => bytes[index] === point);
  if (starts(0, 0, 254, 255)) return { encoding: "utf-32-be", bomBytes: 4 };
  if (starts(255, 254, 0, 0)) return { encoding: "utf-32-le", bomBytes: 4 };
  if (starts(254, 255)) return { encoding: "utf-16-be", bomBytes: 2 };
  if (starts(255, 254)) return { encoding: "utf-16-le", bomBytes: 2 };
  if (starts(239, 187, 191)) return { encoding: "utf-8", bomBytes: 3 };
  if (bytes.length >= 4) {
    if (bytes[0] === 0)
      return {
        encoding: bytes[1] === 0 ? "utf-32-be" : "utf-16-be",
        bomBytes: 0
      };
    if (bytes[1] === 0)
      return {
        encoding: bytes[2] === 0 && bytes[3] === 0 ? "utf-32-le" : "utf-16-le",
        bomBytes: 0
      };
  } else if (bytes.length === 2) {
    if (bytes[0] === 0) return { encoding: "utf-16-be", bomBytes: 0 };
    if (bytes[1] === 0) return { encoding: "utf-16-le", bomBytes: 0 };
  }
  return { encoding: "utf-8", bomBytes: 0 };
}
function decodeOriginalJsonInput(input) {
  if (isOriginalText(input))
    return originalTextPoints(input)[0] === 65279 ? {
      ok: false,
      error: { kind: "text-bom", message: "unexpected text BOM" }
    } : { ok: true, value: input };
  if (!(input instanceof Uint8Array))
    return {
      ok: false,
      error: { kind: "input-type", message: "expected original text or bytes" }
    };
  const { encoding, bomBytes } = detectJsonEncoding(input), bytes = input.subarray(bomBytes);
  const decoded = encoding === "utf-8" ? decodeUtf8Points(bytes, true) : encoding.startsWith("utf-16") ? decodeUtf16Points(bytes, encoding === "utf-16-le") : decodeUtf32Points(bytes, encoding === "utf-32-le");
  if (!decoded.ok)
    return {
      ok: false,
      error: {
        kind: "encoding",
        message: decoded.error.message,
        encoding,
        byteOffset: bomBytes + decoded.error.byteOffset
      }
    };
  const text = originalTextFromPoints(decoded.value);
  return text.ok ? text : { ok: false, error: { kind: "encoding", message: text.error, encoding } };
}
export {
  decodeOriginalJsonInput,
  detectJsonEncoding
};
