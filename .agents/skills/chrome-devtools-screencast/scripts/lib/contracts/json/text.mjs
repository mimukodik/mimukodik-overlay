// packages/contracts/src/json/text.ts
function surrogate(point) {
  return point >= 55296 && point <= 57343;
}
function valid(point) {
  return typeof point === "number" && Number.isInteger(point) && point >= 0 && point <= 1114111;
}
var CodePointText = class _CodePointText {
  #points;
  constructor(points) {
    this.#points = Object.freeze([...points]);
    Object.freeze(this);
  }
  static create(points) {
    return new _CodePointText(points);
  }
  points() {
    return [...this.#points];
  }
  static is(value) {
    return value instanceof _CodePointText && #points in value && value.#points.every(valid) && value.#points.some(surrogate);
  }
};
var isOriginalText = (value) => typeof value === "string" || CodePointText.is(value);
function originalTextFromPoints(input) {
  if (!Array.isArray(input))
    return { ok: false, error: "expected codepoint array" };
  const points = [];
  for (const point of input) {
    if (!valid(point))
      return { ok: false, error: "expected exact codepoint 0..0x10FFFF" };
    points.push(point);
  }
  return {
    ok: true,
    value: points.some(surrogate) ? CodePointText.create(points) : points.map((point) => String.fromCodePoint(point)).join("")
  };
}
function originalTextPoints(value) {
  return typeof value === "string" ? Array.from(value, (character) => character.codePointAt(0) ?? 0) : value.points();
}
function originalTextIdentity(value) {
  return originalTextPoints(value).map((point) => point.toString(16).padStart(6, "0")).join("");
}
function originalTextUtf8(value) {
  const points = originalTextPoints(value);
  if (points.some(surrogate))
    return { ok: false, error: "unpaired Unicode surrogate" };
  return {
    ok: true,
    value: points.map((point) => String.fromCodePoint(point)).join("")
  };
}
function joinOriginalText(parts) {
  const result = originalTextFromPoints(parts.flatMap(originalTextPoints));
  if (!result.ok) throw new TypeError(result.error);
  return result.value;
}
function quoteOriginalText(value, ascii = false) {
  const parts = ['"'];
  for (const point of originalTextPoints(value)) {
    switch (point) {
      case 34:
      case 92:
        parts.push("\\" + String.fromCodePoint(point));
        continue;
      case 8:
        parts.push(String.raw`\b`);
        continue;
      case 12:
        parts.push(String.raw`\f`);
        continue;
      case 10:
        parts.push(String.raw`\n`);
        continue;
      case 13:
        parts.push(String.raw`\r`);
        continue;
      case 9:
        parts.push(String.raw`\t`);
        continue;
    }
    if (point < 32 || ascii && point >= 127) {
      const escaped = (unit) => String.raw`\u` + unit.toString(16).padStart(4, "0");
      parts.push(
        point <= 65535 ? escaped(point) : escaped(55296 + (point - 65536 >> 10)) + escaped(56320 + (point - 65536 & 1023))
      );
    } else {
      const one = originalTextFromPoints([point]);
      if (!one.ok) throw new TypeError(one.error);
      parts.push(one.value);
    }
  }
  return joinOriginalText([...parts, '"']);
}
function originalFieldPath(path, key) {
  return joinOriginalText(
    typeof key === "string" && /^[A-Za-z_][A-Za-z0-9_]*$/.test(key) ? [path, ".", key] : [path, "[", quoteOriginalText(key), "]"]
  );
}
function originalKeyGet(map, key) {
  const identity = originalTextIdentity(key);
  for (const [candidate, value] of map)
    if (originalTextIdentity(candidate) === identity) return value;
  return void 0;
}
function originalKeyHas(map, key) {
  const identity = originalTextIdentity(key);
  for (const candidate of map.keys())
    if (originalTextIdentity(candidate) === identity) return true;
  return false;
}
export {
  isOriginalText,
  joinOriginalText,
  originalFieldPath,
  originalKeyGet,
  originalKeyHas,
  originalTextFromPoints,
  originalTextIdentity,
  originalTextPoints,
  originalTextUtf8,
  quoteOriginalText
};
