// packages/effects-browser/src/highlight.ts
import { locate, toEl, clipChain, clipRect } from "./geometry.mjs";
import { required, isLooseNull } from "./dom.mjs";
import {
  DARK_LUMA,
  HL_HEIGHT,
  HL_MERGE_GAP_PX,
  HL_MS,
  HL_STAGGER_MS
} from "./constants.mjs";
function createHighlights(s) {
  const { ensure, mk, anim, addItem, wait } = s;
  let hlSeq = 0;
  const parseColor = (s2) => {
    if (/^rgba?\(/i.test(s2)) {
      const n = s2.match(/-?\d*\.?\d+/g);
      if (n !== null && n.length >= 3)
        return [
          Number(n[0]),
          Number(n[1]),
          Number(n[2]),
          n.length > 3 ? Number(n[3]) : 1
        ];
    }
    try {
      const ctx = required(document.createElement("canvas").getContext("2d"));
      ctx.fillStyle = s2;
      ctx.fillRect(0, 0, 1, 1);
      const d = ctx.getImageData(0, 0, 1, 1).data;
      return [
        required(d[0]),
        required(d[1]),
        required(d[2]),
        required(d[3]) / 255
      ];
    } catch {
      return null;
    }
  };
  const backdrop = (node) => {
    let r = 0, g = 0, b = 0, a = 0;
    for (let el = node instanceof Element ? node : node.parentElement; el !== null && a < 0.99; el = el.parentElement) {
      const c = parseColor(getComputedStyle(el).backgroundColor);
      if (c === null || !(c[3] > 0)) continue;
      const w = (1 - a) * c[3];
      r += c[0] * w;
      g += c[1] * w;
      b += c[2] * w;
      a += w;
    }
    const rest = 1 - a;
    return [r + 255 * rest, g + 255 * rest, b + 255 * rest];
  };
  const luminance = ([r, g, b]) => {
    const f = (v) => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const highlight = async (within, text, opts = {}) => {
    ensure();
    if (isLooseNull(within))
      throw new Error(
        "demo-cursor: highlight needs a `within` selector or Element"
      );
    if (typeof text !== "string" || text === "")
      throw new Error("demo-cursor: highlight needs a non-empty text");
    const { nodes, i0, len, loc } = locate(
      toEl(within),
      text,
      typeof within === "string" ? within : "the given element"
    );
    const parts = [];
    for (const { n: n2, s: s2 } of nodes) {
      const a = Math.max(i0, s2), z = Math.min(i0 + len, s2 + n2.length);
      if (z <= a) continue;
      const r = document.createRange();
      r.setStart(n2, a - s2);
      r.setEnd(n2, z - s2);
      parts.push(r);
    }
    const startNode = loc(i0)[0];
    const dark = luminance(backdrop(startNode)) < DARK_LUMA;
    const color = opts.color ?? (dark ? "rgba(255,240,106,0.85)" : "#fff06a");
    const blend = opts.blend ?? (dark ? "screen" : "multiply");
    const frac = typeof opts.height === "number" && opts.height > 0 ? opts.height : HL_HEIGHT;
    const origins = {
      left: "left center",
      right: "right center",
      center: "center"
    };
    const mappedOrigin = origins[opts.origin ?? ""];
    const hasMappedOrigin = Boolean(mappedOrigin);
    const origin = hasMappedOrigin ? required(mappedOrigin) : typeof opts.origin === "string" ? opts.origin : "left center";
    const chain = clipChain(startNode.parentElement);
    const bands = [];
    const lines = () => {
      const rects = [];
      for (const r of parts)
        for (const q of r.getClientRects())
          if (q.width > 0.5 && q.height > 0.5) rects.push(q);
      rects.sort((p, q) => {
        const vertical = p.top - q.top;
        return vertical === 0 || Number.isNaN(vertical) ? p.left - q.left : vertical;
      });
      const out = [];
      for (const q of rects) {
        const ln = out.find(
          (l) => Math.min(l.bottom, q.bottom) - Math.max(l.top, q.top) >= 0.5 * Math.min(l.bottom - l.top, q.height) && q.left <= l.right + HL_MERGE_GAP_PX && q.right >= l.left - HL_MERGE_GAP_PX
        );
        if (ln === void 0) {
          out.push({
            left: q.left,
            top: q.top,
            right: q.right,
            bottom: q.bottom
          });
        } else {
          ln.left = Math.min(ln.left, q.left);
          ln.top = Math.min(ln.top, q.top);
          ln.right = Math.max(ln.right, q.right);
          ln.bottom = Math.max(ln.bottom, q.bottom);
        }
      }
      return out;
    };
    const newBand = () => {
      const b = mk("demo-hl");
      b.style.background = color;
      b.style.mixBlendMode = blend;
      b.style.transformOrigin = origin;
      bands.push(b);
      document.documentElement.appendChild(b);
      return b;
    };
    const layout = () => {
      const ls = lines(), c = clipRect(chain);
      for (const [i, l] of ls.entries()) {
        const h = (l.bottom - l.top) * frac;
        const left = Math.max(l.left, c.l), right = Math.min(l.right, c.r);
        const top = Math.max(l.bottom - h, c.t), bottom = Math.min(l.bottom, c.b);
        const b = bands[i] ?? newBand();
        if (right <= left || bottom <= top) {
          b.style.display = "none";
          continue;
        }
        b.style.display = "";
        b.style.left = String(left) + "px";
        b.style.top = String(top) + "px";
        b.style.width = String(right - left) + "px";
        b.style.height = String(bottom - top) + "px";
      }
      for (let i = ls.length; i < bands.length; i++)
        required(bands[i]).style.display = "none";
      return ls.length;
    };
    const id = "h" + String(++hlSeq);
    const n = layout();
    if (!(Math.abs(n) > 0))
      throw new Error("demo-cursor: the text has no visible box");
    const dur = opts.ms ?? HL_MS / s.speed, gap = HL_STAGGER_MS / s.speed;
    const drawn = [];
    for (const [i, b] of bands.entries()) {
      b.style.transform = "scaleX(0)";
      const a = anim(
        b,
        [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }],
        { duration: dur, delay: i * gap, easing: "ease-out", fill: "both" }
      );
      if (a !== null) drawn.push(a.finished.catch(() => {
      }));
    }
    addItem(id, "h", bands, layout, () => {
    });
    await Promise.all([wait(dur + (n - 1) * gap), ...drawn]);
    return id;
  };
  return highlight;
}
export {
  createHighlights
};
