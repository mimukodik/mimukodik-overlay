// packages/contracts/src/numbers/index.ts
import { isRecord } from "./core.mjs";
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
export {
  formatFloat,
  formatNumberToken,
  isNumberToken,
  parseNumberToken
};
