// packages/contracts/src/rational/index.ts
function rational(numerator, denominator = 1n) {
  if (denominator === 0n) throw new RangeError("zero rational denominator");
  if (denominator < 0n) return rational(-numerator, -denominator);
  let a = numerator < 0n ? -numerator : numerator;
  let b = denominator;
  while (b !== 0n) {
    const next = a % b;
    a = b;
    b = next;
  }
  return { numerator: numerator / a, denominator: denominator / a };
}
function add(a, b) {
  return rational(
    a.numerator * b.denominator + b.numerator * a.denominator,
    a.denominator * b.denominator
  );
}
function subtract(a, b) {
  return add(a, rational(-b.numerator, b.denominator));
}
function multiply(a, b) {
  return rational(a.numerator * b.numerator, a.denominator * b.denominator);
}
function divide(a, b) {
  return rational(a.numerator * b.denominator, a.denominator * b.numerator);
}
function compare(a, b) {
  const d = a.numerator * b.denominator - b.numerator * a.denominator;
  return d < 0n ? -1 : d > 0n ? 1 : 0;
}
function roundEven(value) {
  const sign = value.numerator < 0n ? -1n : 1n;
  const n = value.numerator * sign;
  const q = n / value.denominator;
  const d = n % value.denominator * 2n - value.denominator;
  return sign * (d > 0n || d === 0n && q % 2n !== 0n ? q + 1n : q);
}
function binary64(value) {
  if (!Number.isFinite(value)) throw new RangeError("expected finite binary64");
  const bytes = new DataView(new ArrayBuffer(8));
  bytes.setFloat64(0, value);
  const bits = bytes.getBigUint64(0);
  const field = Number(bits >> 52n & 2047n);
  const mantissa = (bits & (1n << 52n) - 1n) + (field === 0 ? 0n : 1n << 52n);
  const exponent = field === 0 ? -1074 : field - 1075;
  const signed = bits >> 63n === 0n ? mantissa : -mantissa;
  return exponent < 0 ? rational(signed, 1n << BigInt(-exponent)) : rational(signed << BigInt(exponent));
}
function decimal(text) {
  const match = /^([+-]?)(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(text);
  if (match === null) throw new RangeError("invalid decimal rational");
  const fraction = match[3] ?? "";
  const exponent = Number(match[4] ?? 0) - fraction.length;
  if (!Number.isSafeInteger(exponent))
    throw new RangeError("invalid decimal exponent");
  const n = BigInt(
    `${match[1] === "-" ? "-" : ""}${match[2] ?? ""}${fraction}`
  );
  return exponent >= 0 ? rational(n * 10n ** BigInt(exponent)) : rational(n, 10n ** BigInt(-exponent));
}
function numberToken(value) {
  return value.kind === "integer" ? rational(value.value) : binary64(value.value);
}
function fixed(value, places) {
  if (!Number.isInteger(places) || places < 0 || places > 1e3)
    throw new RangeError("invalid decimal places");
  const n = roundEven(
    multiply(binary64(value), rational(10n ** BigInt(places)))
  );
  const sign = value < 0 || Object.is(value, -0) ? "-" : "";
  const digits = (n < 0n ? -n : n).toString().padStart(places + 1, "0");
  return sign + (places === 0 ? digits : `${digits.slice(0, -places)}.${digits.slice(-places)}`);
}
function round(value, places = 0) {
  return Number(fixed(value, places));
}
function general(value, precision = 6) {
  if (value === 0) return Object.is(value, -0) ? "-0" : "0";
  let exponent = Math.floor(Math.log10(Math.abs(value)));
  const r = binary64(value);
  const scale = precision - 1 - exponent;
  const factor = scale >= 0 ? rational(10n ** BigInt(scale)) : rational(1n, 10n ** BigInt(-scale));
  let digits = (roundEven(multiply(r, factor)) < 0n ? -roundEven(multiply(r, factor)) : roundEven(multiply(r, factor))).toString();
  if (digits.length > precision) {
    exponent++;
    digits = digits.slice(0, -1);
  }
  const sign = value < 0 ? "-" : "";
  if (exponent < -4 || exponent >= precision) {
    digits = digits.replace(/0+$/, "");
    return `${sign}${digits[0] ?? ""}${digits.length > 1 ? `.${digits.slice(1)}` : ""}e${exponent < 0 ? "-" : "+"}${String(Math.abs(exponent)).padStart(2, "0")}`;
  }
  const point = exponent + 1;
  let out = point <= 0 ? `0.${"0".repeat(-point)}${digits}` : point >= digits.length ? digits.padEnd(point, "0") : `${digits.slice(0, point)}.${digits.slice(point)}`;
  if (out.includes(".")) out = out.replace(/0+$/, "").replace(/\.$/, "");
  return sign + out;
}
function nearest(value) {
  if (value.numerator === 0n) return 0;
  const sign = value.numerator < 0n ? -1 : 1;
  const n = value.numerator < 0n ? -value.numerator : value.numerator, d = value.denominator;
  let exponent = n.toString(2).length - d.toString(2).length;
  const atLeast = (e) => e >= 0 ? n >= d * (1n << BigInt(e)) : n * (1n << BigInt(-e)) >= d;
  if (!atLeast(exponent)) exponent--;
  if (exponent > 1023) throw new RangeError("rational projection overflow");
  const shift = exponent < -1022 ? 1074 : 52 - exponent;
  const mantissa = roundEven(
    shift >= 0 ? rational(n << BigInt(shift), d) : rational(n, d << BigInt(-shift))
  );
  const result = sign * Number(mantissa) * 2 ** -shift;
  if (!Number.isFinite(result))
    throw new RangeError("rational projection overflow");
  return result;
}
function outward(value) {
  if (value.numerator < 0n)
    throw new RangeError("expected nonnegative duration");
  let result = nearest(value);
  if (value.numerator > 0n && result === 0)
    throw new RangeError("positive duration underflow");
  if (compare(binary64(result), value) < 0) {
    const bytes = new DataView(new ArrayBuffer(8));
    bytes.setFloat64(0, result);
    bytes.setBigUint64(0, bytes.getBigUint64(0) + 1n);
    result = bytes.getFloat64(0);
  }
  if (!Number.isFinite(result))
    throw new RangeError("outward projection overflow");
  return result;
}
export {
  add,
  binary64,
  compare,
  decimal,
  divide,
  fixed,
  general,
  multiply,
  nearest,
  numberToken,
  outward,
  rational,
  round,
  roundEven,
  subtract
};
