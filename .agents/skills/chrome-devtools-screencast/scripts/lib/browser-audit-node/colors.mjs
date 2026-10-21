// packages/browser-audit-node/src/colors.ts
function rgba(value) {
  const match = value.match(/rgba?\(([^)]+)\)/u), body = match?.[1];
  if (body === void 0)
    throw new Error("unsupported computed color: " + value);
  const parts = body.split(/[\s,/]+/u).filter(Boolean).map(Number);
  const [r, g, b, a = 1] = parts;
  if (r === void 0 || g === void 0 || b === void 0 || parts.some((n) => !Number.isFinite(n)))
    throw new Error("invalid color");
  return [r, g, b, a];
}
function blend(foreground, background, alpha = foreground[3] ?? 1) {
  return [
    foreground[0] * alpha + background[0] * (1 - alpha),
    foreground[1] * alpha + background[1] * (1 - alpha),
    foreground[2] * alpha + background[2] * (1 - alpha)
  ];
}
function luminance(rgb) {
  const channel = (value) => {
    const n = value / 255;
    return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
  };
  return channel(rgb[0]) * 0.2126 + channel(rgb[1]) * 0.7152 + channel(rgb[2]) * 0.0722;
}
function contrast(a, b) {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
function threshold(size, weight, nontext = false) {
  return nontext ? 3 : size >= 24 || size >= 14 * 96 / 72 && weight >= 700 ? 4.5 : 7;
}
function evaluateColor(foreground, background, size = 14, weight = 400, nontext = false) {
  const ratio = contrast(foreground, background), required = threshold(size, weight, nontext);
  return { ratio, required, pass: ratio >= required };
}
export {
  blend,
  contrast,
  evaluateColor,
  luminance,
  rgba,
  threshold
};
