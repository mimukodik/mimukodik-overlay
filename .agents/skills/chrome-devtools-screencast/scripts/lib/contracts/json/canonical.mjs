// packages/contracts/src/json/canonical.ts
import { formatNumberToken, isNumberToken } from "../numbers.mjs";
import { isJsonValue, isOriginalJsonValue } from "./value.mjs";
import { encodeUtf8 } from "./utf8.mjs";
import {
  isOriginalText,
  joinOriginalText,
  originalTextPoints,
  originalTextUtf8,
  quoteOriginalText
} from "./text.mjs";
function canonicalJsonWithText(input, policy) {
  if (!policy.isValue(input))
    return { ok: false, error: "invalid lossless JSON value" };
  function compare(left, right) {
    const a = policy.points(left), b = policy.points(right);
    for (let index = 0; index < Math.min(a.length, b.length); index++) {
      const difference = (a[index] ?? 0) - (b[index] ?? 0);
      if (difference !== 0) return difference;
    }
    return a.length - b.length;
  }
  function write(value) {
    if (value === null) return policy.ascii("null");
    if (typeof value === "boolean")
      return policy.ascii(value ? "true" : "false");
    if (policy.isText(value)) return policy.quote(value);
    if (isNumberToken(value)) {
      const formatted = formatNumberToken(value);
      if (!formatted.ok) throw new Error(formatted.error);
      return policy.ascii(formatted.value);
    }
    const parts = [];
    if (isObject(value)) {
      for (const key of Array.from(value.keys()).toSorted(compare)) {
        if (parts.length > 0) parts.push(policy.ascii(","));
        parts.push(
          policy.quote(key),
          policy.ascii(":"),
          write(value.get(key) ?? null)
        );
      }
      return policy.join([policy.ascii("{"), ...parts, policy.ascii("}")]);
    }
    if (isArray(value)) {
      for (const item of value) {
        if (parts.length > 0) parts.push(policy.ascii(","));
        parts.push(write(item));
      }
      return policy.join([policy.ascii("["), ...parts, policy.ascii("]")]);
    }
    throw new Error("invalid lossless JSON container");
  }
  try {
    return { ok: true, value: write(input) };
  } catch (error) {
    if (error instanceof RangeError)
      return { ok: false, error: "JSON nesting exceeds runtime capacity" };
    throw error;
  }
}
function compareCodePoints(left, right) {
  const a = Array.from(left, (character) => character.codePointAt(0) ?? 0);
  const b = Array.from(right, (character) => character.codePointAt(0) ?? 0);
  for (let index = 0; index < Math.min(a.length, b.length); index++) {
    const difference = (a[index] ?? 0) - (b[index] ?? 0);
    if (difference !== 0) return difference;
  }
  return a.length - b.length;
}
function quote(value) {
  let output = '"';
  for (const character of value) {
    const code = character.codePointAt(0) ?? 0;
    switch (character) {
      case '"':
      case "\\": {
        output += `\\${character}`;
        break;
      }
      case "\b": {
        output += String.raw`\b`;
        break;
      }
      case "\f": {
        output += String.raw`\f`;
        break;
      }
      case "\n": {
        output += String.raw`\n`;
        break;
      }
      case "\r": {
        output += String.raw`\r`;
        break;
      }
      case "	": {
        output += String.raw`\t`;
        break;
      }
      default:
        if (code < 32)
          output += String.raw`\u${code.toString(16).padStart(4, "0")}`;
        else output += character;
    }
  }
  return output + '"';
}
var original = {
  isText: isOriginalText,
  isValue: isOriginalJsonValue,
  points: originalTextPoints,
  quote: quoteOriginalText,
  join: joinOriginalText,
  ascii: (value) => value
};
function canonicalJsonText(input) {
  if (!isJsonValue(input))
    return { ok: false, error: "invalid lossless JSON value" };
  function write(value) {
    if (value === null) return "null";
    if (typeof value === "boolean") return value ? "true" : "false";
    if (typeof value === "string") return quote(value);
    if (isNumberToken(value)) {
      const formatted = formatNumberToken(value);
      if (!formatted.ok) throw new Error(formatted.error);
      return formatted.value;
    }
    if (isObject(value)) {
      return `{${Array.from(value.keys()).toSorted(compareCodePoints).map((key) => `${quote(key)}:${write(value.get(key) ?? null)}`).join(",")}}`;
    }
    if (isArray(value))
      return `[${value.map((item) => write(item)).join(",")}]`;
    throw new Error("invalid lossless JSON container");
  }
  try {
    return { ok: true, value: write(input) };
  } catch (error) {
    if (error instanceof RangeError)
      return { ok: false, error: "JSON nesting exceeds runtime capacity" };
    throw error;
  }
}
function canonicalOriginalJsonText(input) {
  return canonicalJsonWithText(input, original);
}
function canonicalJsonBytes(input) {
  const text = canonicalJsonText(input);
  return text.ok ? encodeUtf8(text.value) : text;
}
function canonicalOriginalJsonBytes(input) {
  const text = canonicalOriginalJsonText(input);
  if (!text.ok) return text;
  const projected = originalTextUtf8(text.value);
  return projected.ok ? encodeUtf8(projected.value) : projected;
}
function isArray(value) {
  return Array.isArray(value);
}
function isObject(value) {
  return value instanceof Map;
}
export {
  canonicalJsonBytes,
  canonicalJsonText,
  canonicalJsonWithText,
  canonicalOriginalJsonBytes,
  canonicalOriginalJsonText
};
