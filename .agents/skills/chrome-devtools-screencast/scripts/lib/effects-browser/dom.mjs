// packages/effects-browser/src/dom.ts
function required(value, message = "demo: required DOM value is missing") {
  if (value === null || value === void 0) throw new Error(message);
  return value;
}
function mk(attribute, cls, tag) {
  const el = document.createElement(tag);
  el.className = cls;
  el.setAttribute(attribute, "");
  return el;
}
function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}
var clamp = (value, low, high) => Math.min(high, Math.max(low, value));
var ease = (t) => 0.5 - Math.cos(t * Math.PI) / 2;
var isLooseNull = (value) => value === null || typeof value === "undefined";
export {
  clamp,
  ease,
  isLooseNull,
  mk,
  required,
  svgEl
};
