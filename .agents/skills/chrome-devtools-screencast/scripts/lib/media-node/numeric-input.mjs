// packages/media-node/src/numeric-input.ts
import { rational, nearest } from "../contracts/rational.mjs";
var decimalStarts = [
  48,
  1632,
  1776,
  1984,
  2406,
  2534,
  2662,
  2790,
  2918,
  3046,
  3174,
  3302,
  3430,
  3558,
  3664,
  3792,
  3872,
  4160,
  4240,
  6112,
  6160,
  6470,
  6608,
  6784,
  6800,
  6992,
  7088,
  7232,
  7248,
  42528,
  43216,
  43264,
  43472,
  43504,
  43600,
  44016,
  65296,
  66720,
  68912,
  68928,
  69734,
  69872,
  69942,
  70096,
  70384,
  70736,
  70864,
  71248,
  71360,
  71376,
  71386,
  71472,
  71904,
  72016,
  72688,
  72784,
  73040,
  73120,
  73552,
  90416,
  92768,
  92864,
  93008,
  93552,
  118e3,
  120782,
  120792,
  120802,
  120812,
  120822,
  123200,
  123632,
  124144,
  124401,
  125264,
  130032
];
var whitespace = /^[\t\n\v\f\r \u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\t\n\v\f\r \u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu;
var fractionWhitespace = /^[\t\n\v\f\r \u{1C}-\u{1F}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+|[\t\n\v\f\r \u{1C}-\u{1F}\u{85}\u{A0}\u{1680}\u{2000}-\u{200A}\u{2028}\u{2029}\u{202F}\u{205F}\u{3000}]+$/gu;
function normalized(text) {
  let result = "";
  for (const char of text) {
    const code = char.codePointAt(0);
    const start = code === void 0 ? void 0 : decimalStarts.find((zero) => code >= zero && code < zero + 10);
    result += start === void 0 || code === void 0 ? char : String(code - start);
  }
  return result;
}
var digit = "[0-9](?:_?[0-9])*";
var floatGrammar = new RegExp(
  String.raw`^[+-]?(?:${digit}(?:\.(?:${digit})?)?|\.${digit})(?:[eE][+-]?${digit})?$`,
  "u"
);
var integerGrammar = new RegExp(`^[+-]?${digit}$`, "u");
function finiteFloat(text) {
  const source = normalized(text).replaceAll(whitespace, "");
  if (!floatGrammar.test(source)) throw new RangeError("invalid float literal");
  const value = Number(source.replaceAll("_", ""));
  if (!Number.isFinite(value)) throw new RangeError("nonfinite float literal");
  return value;
}
function decimalInteger(text) {
  const source = normalized(text).replaceAll(whitespace, "");
  if (!integerGrammar.test(source))
    throw new RangeError("invalid integer literal");
  return BigInt(source.replaceAll("_", ""));
}
function fractionRate(text) {
  const source = normalized(text).replaceAll(fractionWhitespace, "");
  const ratio = new RegExp(
    String.raw`^([+-]?${digit})[\t\n\v\f\r \u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*/[\t\n\v\f\r \u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*(${digit})$`,
    "u"
  ).exec(source);
  if (ratio !== null) {
    const numerator = ratio[1], denominator = ratio[2];
    if (numerator === void 0 || denominator === void 0)
      throw new RangeError("invalid fraction literal");
    return nearest(
      rational(
        BigInt(numerator.replaceAll("_", "")),
        BigInt(denominator.replaceAll("_", ""))
      )
    );
  }
  const value = finiteFloat(source);
  return value === 0 ? 0 : value;
}
export {
  decimalInteger,
  finiteFloat,
  fractionRate
};
