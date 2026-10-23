import {
  isRecord
} from "./chunk-VLJG4HCQ.mjs";

// skill/contracts/src/numbers/index.ts
var isNumberToken = (value) => isRecord(value) && Object.keys(value).length === 2 && (value["kind"] === "integer" && typeof value["value"] === "bigint" || value["kind"] === "float" && typeof value["value"] === "number" && Number.isFinite(value["value"]));
function parseNumberToken(text) {
  if (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(text)) {
    return { ok: false, error: "invalid JSON number" };
  }
  if (!/[.eE]/.test(text))
    return { ok: true, value: { kind: "integer", value: BigInt(text) } };
  const value = Number(text);
  return Number.isFinite(value) ? { ok: true, value: { kind: "float", value } } : { ok: false, error: "nonfinite JSON number" };
}
function power(exponent) {
  return 10n ** BigInt(exponent);
}
function ratio(value) {
  const bytes = new DataView(new ArrayBuffer(8));
  bytes.setFloat64(0, value);
  const bits = bytes.getBigUint64(0);
  const field = Number(bits >> 52n & 2047n);
  const fraction = bits & (1n << 52n) - 1n;
  const mantissa = field === 0 ? fraction : fraction + (1n << 52n);
  const exponent = field === 0 ? -1074 : field - 1075;
  return exponent < 0 ? [mantissa, 1n << BigInt(-exponent)] : [mantissa << BigInt(exponent), 1n];
}
function rounded(numerator, denominator) {
  const quotient = numerator / denominator;
  const remainder = numerator % denominator;
  const comparison = remainder * 2n - denominator;
  return comparison > 0n || comparison === 0n && quotient % 2n !== 0n ? quotient + 1n : quotient;
}
function formatFloat(value) {
  if (!Number.isFinite(value))
    return { ok: false, error: "nonfinite JSON number" };
  if (value === 0)
    return { ok: true, value: Object.is(value, -0) ? "-0.0" : "0.0" };
  const sign = value < 0 ? "-" : "";
  const magnitude = Math.abs(value);
  const [numerator, denominator] = ratio(magnitude);
  let exponent = Math.floor(Math.log10(magnitude));
  const atLeast = (candidate) => candidate >= 0 ? numerator >= denominator * power(candidate) : numerator * power(-candidate) >= denominator;
  while (!atLeast(exponent)) exponent--;
  while (atLeast(exponent + 1)) exponent++;
  for (let precision = 1; precision <= 17; precision++) {
    const scale = precision - 1 - exponent;
    const nearest = scale >= 0 ? rounded(numerator * power(scale), denominator) : rounded(numerator, denominator * power(-scale));
    let coefficient;
    for (const candidate of [nearest, nearest - 1n, nearest + 1n]) {
      if (candidate > 0n && Number(`${candidate.toString()}e${String(-scale)}`) === magnitude) {
        coefficient = candidate;
        break;
      }
    }
    if (coefficient === void 0) continue;
    let digits = coefficient.toString();
    let decimalExponent = digits.length - 1 - scale;
    while (digits.endsWith("0")) digits = digits.slice(0, -1);
    let output;
    if (decimalExponent < -4 || decimalExponent >= 16) {
      const fraction = digits.length > 1 ? `.${digits.slice(1)}` : "";
      output = `${digits[0] ?? ""}${fraction}e${decimalExponent < 0 ? "-" : "+"}${String(Math.abs(decimalExponent)).padStart(2, "0")}`;
    } else {
      decimalExponent++;
      output = decimalExponent <= 0 ? `0.${"0".repeat(-decimalExponent)}${digits}` : decimalExponent >= digits.length ? `${digits}${"0".repeat(decimalExponent - digits.length)}.0` : `${digits.slice(0, decimalExponent)}.${digits.slice(decimalExponent)}`;
    }
    return { ok: true, value: sign + output };
  }
  return { ok: false, error: "no roundtripping binary64 representation" };
}
function formatNumberToken(value) {
  return value.kind === "integer" ? { ok: true, value: value.value.toString() } : formatFloat(value.value);
}

// skill/contracts/src/json/text.ts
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

// skill/contracts/src/json/cursor.ts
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

// skill/contracts/src/json/utf8.ts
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

// skill/contracts/src/json/parser.ts
var ParseFailure = class extends Error {
  constructor(error, offset) {
    super(error);
    this.error = error;
    this.offset = offset;
  }
  error;
  offset;
};
var Pairs = class {
  constructor(entries) {
    this.entries = entries;
  }
  entries;
};
var Nonfinite = class {
  kind = "nonfinite";
};
var Sequence = class {
  constructor(items) {
    this.items = items;
  }
  items;
};
function parseJson(input, path = "$", options = {}) {
  let decodedText;
  if (typeof input === "string") decodedText = input;
  else if (input instanceof Uint8Array) {
    const decoded = decodeUtf8(input);
    if (!decoded.ok)
      return {
        ok: false,
        error: { path, error: `invalid JSON: ${decoded.error}` }
      };
    decodedText = decoded.value;
  } else
    return {
      ok: false,
      error: { path, error: "invalid JSON: expected string or UTF-8 bytes" }
    };
  return parseJsonWithText(
    stringCursor(decodedText),
    stringTextPolicy,
    path,
    options
  );
}
function parseJsonWithText(cursor, text, path, options = {}, numbers) {
  function characterAt(index) {
    const point = cursor.pointAt(index);
    return point === void 0 ? "" : String.fromCodePoint(point);
  }
  let offset = 0;
  function fail(message) {
    throw new ParseFailure(`invalid JSON: ${message}`, offset);
  }
  function space() {
    while (/[\t\n\r ]/.test(characterAt(offset)) && offset < cursor.length)
      offset++;
  }
  function string() {
    const start = offset++;
    while (offset < cursor.length) {
      const character = characterAt(offset++);
      if (character === '"') {
        const decoded = text.decodeString(cursor, start, offset);
        return decoded.ok ? decoded.value : fail(decoded.error);
      }
      if (character === "\\") {
        const escape = characterAt(offset++);
        if (escape === "u") {
          if (!/^[\da-fA-F]{4}$/.test(cursor.ascii(offset, offset + 4)))
            return fail("invalid Unicode escape");
          offset += 4;
        } else if (!String.raw`"\/bfnrt`.includes(escape) || escape === "")
          return fail("invalid escape");
      } else if (character.charCodeAt(0) < 32)
        return fail("invalid control character");
    }
    return fail("unterminated string");
  }
  function value() {
    space();
    const character = characterAt(offset);
    if (character === '"') return string();
    if (character === "{") {
      offset++;
      space();
      const entries = [];
      if (characterAt(offset) === "}") {
        offset++;
        return new Pairs(entries);
      }
      while (offset < cursor.length) {
        space();
        if (characterAt(offset) !== '"') return fail("expected property name");
        const key = string();
        space();
        if (characterAt(offset++) !== ":") return fail("expected colon");
        entries.push([key, value()]);
        space();
        const separator = characterAt(offset++);
        if (separator === "}") return new Pairs(entries);
        if (separator !== ",") return fail("expected comma");
      }
      return fail("unterminated object");
    }
    if (character === "[") {
      offset++;
      space();
      const values = [];
      if (characterAt(offset) === "]") {
        offset++;
        return new Sequence(values);
      }
      while (offset < cursor.length) {
        values.push(value());
        space();
        const separator = characterAt(offset++);
        if (separator === "]") return new Sequence(values);
        if (separator !== ",") return fail("expected comma");
      }
      return fail("unterminated array");
    }
    for (const [literal, result] of [
      ["true", true],
      ["false", false],
      ["null", null]
    ]) {
      if (cursor.matches(literal, offset)) {
        offset += literal.length;
        return result;
      }
    }
    for (const literal of ["NaN", "Infinity", "-Infinity"]) {
      if (cursor.matches(literal, offset)) {
        offset += literal.length;
        return new Nonfinite();
      }
    }
    const token = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/.exec(
      cursor.ascii(offset, cursor.length)
    );
    if (token === null) return fail("expected value");
    offset += token[0].length;
    const integer = !/[.eE]/.test(token[0]);
    const parsed = integer && numbers !== void 0 ? numbers.integer(token[0]) : parseNumberToken(token[0]);
    if (integer && numbers !== void 0 && !parsed.ok)
      return fail(parsed.error);
    return parsed.ok ? parsed.value : new Nonfinite();
  }
  let semantic;
  function reject(here, error) {
    semantic = { path: here, error };
    throw new ParseFailure(error);
  }
  function walk(raw, here) {
    if (raw instanceof Nonfinite) return reject(here, "nonfinite JSON number");
    if (raw instanceof Pairs) {
      const object = /* @__PURE__ */ new Map(), identities = /* @__PURE__ */ new Set();
      const collapsed = /* @__PURE__ */ new Map();
      const lastWins = options.duplicateKeys === "last-wins";
      if (lastWins)
        for (const [key, item] of raw.entries) {
          const identity = text.identity(key), previous = collapsed.get(identity);
          collapsed.set(identity, [
            previous === void 0 ? key : previous[0],
            item
          ]);
        }
      const entries = lastWins ? collapsed.values() : raw.entries;
      for (const [key, item] of entries) {
        const child = text.field(here, key), identity = text.identity(key);
        if (identities.has(identity))
          return reject(child, "duplicate JSON key");
        identities.add(identity);
        object.set(key, walk(item, child));
      }
      return object;
    }
    if (raw instanceof Sequence) {
      const output = [];
      for (const item of raw.items)
        output.push(walk(item, text.index(here, output.length)));
      return output;
    }
    return raw;
  }
  try {
    const parsed = value();
    space();
    if (offset !== cursor.length) fail("extra data");
    return { ok: true, value: walk(parsed, path) };
  } catch (error) {
    if (error instanceof ParseFailure)
      return {
        ok: false,
        error: semantic ?? {
          path,
          error: error.error,
          ...error.offset === void 0 ? {} : { offset: error.offset }
        }
      };
    if (error instanceof RangeError)
      return {
        ok: false,
        error: {
          path,
          error: "invalid JSON: nesting exceeds runtime capacity"
        }
      };
    throw error;
  }
}

// skill/contracts/src/json/value.ts
function jsonValueGuard(isText) {
  return (candidate) => {
    const active = /* @__PURE__ */ new Set();
    function visit(value) {
      if (value === null || isText(value) || typeof value === "boolean" || isNumberToken(value))
        return true;
      if (active.has(value)) return false;
      active.add(value);
      try {
        if (Array.isArray(value)) {
          for (const item of value) if (!visit(item)) return false;
          return true;
        }
        if (value instanceof Map) {
          for (const [key, item] of value)
            if (!isText(key) || !visit(item)) return false;
          return true;
        }
        return false;
      } finally {
        active.delete(value);
      }
    }
    try {
      return visit(candidate);
    } catch (error) {
      if (error instanceof RangeError) return false;
      throw error;
    }
  };
}
var isJsonValue = jsonValueGuard(
  (value) => typeof value === "string"
);
var isOriginalJsonValue = jsonValueGuard(isOriginalText);

export {
  isNumberToken,
  formatFloat,
  formatNumberToken,
  encodeUtf8,
  parseJson
};
