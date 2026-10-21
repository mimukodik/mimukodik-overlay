// packages/effects-browser/src/geometry.ts
function toEl(target) {
  if (typeof target === "string") {
    const el = document.querySelector(target);
    if (el === null)
      throw new Error(
        `demo-cursor: no element matches selector ${JSON.stringify(target)}`
      );
    return el;
  }
  if (target instanceof Element) return target;
  throw new TypeError(
    "demo-cursor: target must be a CSS selector, an Element or [x, y]"
  );
}
var outside = (r) => r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth;
var rectKey = (r) => [r.left, r.top, r.width, r.height].join(",");
async function reveal(el, opts, s) {
  if (opts.scroll === false || !outside(el.getBoundingClientRect())) return;
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  let key = rectKey(el.getBoundingClientRect()), still = 0;
  const t0 = performance.now();
  while (still < 3 && performance.now() - t0 < 1500) {
    await s.nextFrame();
    const k = rectKey(el.getBoundingClientRect());
    still = k === key ? still + 1 : 0;
    key = k;
  }
}
async function pointOf(target, opts, s) {
  if (Array.isArray(target)) {
    const [x, y] = target;
    if (target.length !== 2 || typeof x !== "number" || typeof y !== "number" || !Number.isFinite(x) || !Number.isFinite(y))
      throw new TypeError("demo-cursor: coordinates must be [x, y] numbers");
    return [x, y];
  }
  const el = toEl(target);
  await reveal(el, opts, s);
  const r = el.getBoundingClientRect(), [fx, fy] = opts.at ?? [0.5, 0.5];
  return [r.left + r.width * fx, r.top + r.height * fy];
}
function locate(root, text, where) {
  const nodes = [];
  let full = "";
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const textNode = (node) => node.nodeType === 3;
  for (let n = tw.nextNode(); n !== null; n = tw.nextNode()) {
    if (textNode(n)) {
      nodes.push({ n, s: full.length });
      full += n.data;
    }
  }
  const i0 = full.indexOf(text);
  if (i0 === -1)
    throw new Error(
      `demo-cursor: text ${JSON.stringify(text)} not found in ${where}`
    );
  const loc = (i, end = false) => {
    for (const { n, s } of nodes)
      if (end ? i > s && i <= s + n.length : i >= s && i < s + n.length)
        return [n, i - s];
    throw new Error("demo-cursor: text boundary is missing");
  };
  return { nodes, i0, len: text.length, loc };
}
function clipChain(initial) {
  const list = [], html = document.documentElement;
  const viewportScrolls = getComputedStyle(html).overflowX !== "visible" || getComputedStyle(html).overflowY !== "visible";
  for (let el = initial; el !== null && el !== html; el = el.parentElement) {
    if (el === document.body && !viewportScrolls) continue;
    const cs = getComputedStyle(el);
    if ((cs.overflowX !== "visible" || cs.overflowY !== "visible") && cs.display !== "inline" && cs.display !== "contents")
      list.push(el);
  }
  return list;
}
function clipRect(list) {
  let l = 0, t = 0, r = innerWidth, b = innerHeight;
  for (const el of list) {
    const q = el.getBoundingClientRect();
    l = Math.max(l, q.left + el.clientLeft);
    t = Math.max(t, q.top + el.clientTop);
    r = Math.min(r, q.left + el.clientLeft + el.clientWidth);
    b = Math.min(b, q.top + el.clientTop + el.clientHeight);
  }
  return { l, t, r, b };
}
export {
  clipChain,
  clipRect,
  locate,
  pointOf,
  reveal,
  toEl
};
