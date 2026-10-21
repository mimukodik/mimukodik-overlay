// packages/media-node/src/json-output.ts
import { isRecord } from "../contracts/core.mjs";
import {
  isNumberToken,
  formatNumberToken,
  formatFloat
} from "../contracts/numbers.mjs";
function jsonText(value, indent = 2) {
  function quote(text) {
    return JSON.stringify(text).replaceAll(
      /[\u0080-\uFFFF]/g,
      (char) => String.raw`\u${(char.codePointAt(0) ?? 0).toString(16).padStart(4, "0")}`
    );
  }
  const floatFields = /* @__PURE__ */ new Set([
    "fps",
    "duration",
    "max_hold",
    "input_duration",
    "output_duration",
    "start",
    "end",
    "t",
    "video_t",
    "sync_video_t",
    "pred",
    "onset"
  ]);
  function encode(item, depth, floating = false) {
    if (item === null) return "null";
    if (typeof item === "boolean") return String(item);
    if (typeof item === "string") return quote(item);
    if (typeof item === "bigint") return item.toString();
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError("nonfinite JSON output");
      if (floating || !Number.isInteger(item)) {
        const formatted = formatFloat(item);
        if (!formatted.ok) throw new TypeError(formatted.error);
        return formatted.value;
      }
      return JSON.stringify(item);
    }
    if (isNumberToken(item)) {
      const formatted = formatNumberToken(item);
      if (!formatted.ok) throw new TypeError(formatted.error);
      return formatted.value;
    }
    const pad = " ".repeat(indent * (depth + 1)), close = " ".repeat(indent * depth);
    if (Array.isArray(item)) {
      const entries = item;
      return entries.length === 0 ? "[]" : `[
${entries.map((x) => pad + encode(x, depth + 1)).join(",\n")}
${close}]`;
    }
    if (isRecord(item)) {
      const entries = Object.entries(item);
      return entries.length === 0 ? "{}" : `{
${entries.map(([key, x]) => `${pad}${quote(key)}: ${encode(x, depth + 1, floatFields.has(key) || key === "value" && item["name"] === "end_card_s")}`).join(",\n")}
${close}}`;
    }
    throw new TypeError("unsupported JSON output");
  }
  return encode(value, 0);
}
export {
  jsonText
};
