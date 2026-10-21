// packages/contracts/src/json/parser.ts
import { parseNumberToken } from "../numbers.mjs";
import { stringCursor, stringTextPolicy } from "./cursor.mjs";
import { fieldPath } from "./cursor.mjs";
import { decodeUtf8 } from "./utf8.mjs";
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
export {
  fieldPath,
  parseJson,
  parseJsonWithText
};
