// packages/contracts/src/json/cursor.ts
import {
  isOriginalText,
  joinOriginalText,
  originalFieldPath,
  originalTextFromPoints,
  originalTextIdentity,
  originalTextPoints
} from "./text.mjs";
function pointsCursor(points) {
  const snapshot = [...points];
  return {
    length: snapshot.length,
    pointAt: (index) => snapshot[index],
    ascii: (start, end) => snapshot.slice(start, end).map((point) => String.fromCodePoint(point)).join(""),
    matches: (literal, index) => Array.from(literal).every(
      (character, offset) => snapshot[index + offset] === character.codePointAt(0)
    )
  };
}
function stringCursor(text) {
  return {
    length: text.length,
    pointAt: (index) => index >= 0 && index < text.length ? text.charAt(index).codePointAt(0) : void 0,
    ascii: (start, end) => text.slice(start, end),
    matches: (literal, index) => text.startsWith(literal, index)
  };
}
function fieldPath(path, key) {
  return /^[A-Za-z_][A-Za-z0-9_]*$/.test(key) ? `${path}.${key}` : `${path}[${JSON.stringify(key)}]`;
}
var stringTextPolicy = {
  isText: (value) => typeof value === "string",
  decodeString(cursor, start, end) {
    const value = JSON.parse(cursor.ascii(start, end));
    return typeof value === "string" ? { ok: true, value } : { ok: false, error: "expected string" };
  },
  identity: (value) => value,
  field: fieldPath,
  index: (path, index) => `${path}[${String(index)}]`
};
var originalTextPolicy = {
  isText: isOriginalText,
  identity: originalTextIdentity,
  field: originalFieldPath,
  index: (path, index) => joinOriginalText([path, `[${String(index)}]`]),
  decodeString(cursor, start, end) {
    const points = [];
    const unit = (offset) => Number.parseInt(cursor.ascii(offset, offset + 4), 16);
    for (let offset = start + 1; offset < end - 1; offset++) {
      const point = cursor.pointAt(offset);
      if (point === void 0)
        return { ok: false, error: "unterminated string" };
      if (point !== 92) {
        points.push(point);
        continue;
      }
      const escape = cursor.pointAt(++offset);
      if (escape === 117) {
        let decoded = unit(offset + 1);
        offset += 4;
        if (decoded >= 55296 && decoded <= 56319 && cursor.matches(String.raw`\u`, offset + 1)) {
          const low = unit(offset + 3);
          if (low >= 56320 && low <= 57343) {
            decoded = 65536 + (decoded - 55296) * 1024 + low - 56320;
            offset += 6;
          }
        }
        points.push(decoded);
      } else {
        const decoded = (/* @__PURE__ */ new Map([
          [34, 34],
          [92, 92],
          [47, 47],
          [98, 8],
          [102, 12],
          [110, 10],
          [114, 13],
          [116, 9]
        ])).get(escape ?? -1);
        if (decoded === void 0)
          return { ok: false, error: "invalid escape" };
        points.push(decoded);
      }
    }
    return originalTextFromPoints(points);
  }
};
function originalCursor(text) {
  return pointsCursor(originalTextPoints(text));
}
export {
  fieldPath,
  originalCursor,
  originalTextPolicy,
  pointsCursor,
  stringCursor,
  stringTextPolicy
};
