// packages/effects-browser/src/circle.ts
import { pageText } from "./input.mjs";
import { toEl, clipChain, clipRect } from "./geometry.mjs";
import { required, isLooseNull } from "./dom.mjs";
import {
  CIRCLE_PAD,
  CIRCLE_W,
  CONN_W,
  CIRCLE_MS,
  POP_MS,
  BOIL_MS,
  BOIL_AMP,
  BOIL_ROT
} from "./constants.mjs";
function createCircles(s) {
  const { ensure, mk, svgEl, anim, after, ivals, addItem, wait } = s;
  let coSeq = 0;
  const hash = (n, seed) => {
    const v = Math.sin(n * 127.1 + (Math.abs(seed) > 0 ? seed : 1) * 311.7) * 43758.5453;
    return (v - Math.floor(v)) * 2 - 1;
  };
  const wobbleEllipse = (cx, cy, rx, ry, seed, wobblePct) => {
    wobblePct = wobblePct === void 0 ? 3 : wobblePct;
    const N = 14, pts = [];
    for (let i = 0; i < N; i++) {
      const a = i / N * Math.PI * 2;
      const wr = 1 + hash(i * 13 + 5, seed) * (wobblePct / 100);
      pts.push([cx + Math.cos(a) * rx * wr, cy + Math.sin(a) * ry * wr]);
    }
    const mx = (required(pts[0])[0] + required(pts[N - 1])[0]) / 2, my = (required(pts[0])[1] + required(pts[N - 1])[1]) / 2;
    let d = "M" + mx.toFixed(1) + " " + my.toFixed(1);
    for (let j = 0; j < N; j++) {
      const p = required(pts[j]), q = required(pts[(j + 1) % N]);
      d += " Q" + p[0].toFixed(1) + " " + p[1].toFixed(1) + " " + ((p[0] + q[0]) / 2).toFixed(1) + " " + ((p[1] + q[1]) / 2).toFixed(1);
    }
    return d;
  };
  const circle = async (target, opts = {}) => {
    ensure();
    const el = toEl(target);
    const id = "c" + String(++coSeq);
    const seed = opts.seed ?? coSeq;
    const pad = typeof opts.pad === "number" ? opts.pad : CIRCLE_PAD;
    const color = opts.color ?? "#ffb020";
    const text = isLooseNull(opts.label) || opts.label === "" ? null : pageText(opts.label);
    let at = opts.labelAt ?? "right";
    if (at !== "left" && at !== "right" && at !== "below") {
      console.warn(
        `demo-cursor: unknown labelAt ${JSON.stringify(at)}, using "right"`
      );
      at = "right";
    }
    const root = mk("demo-callout"), boil = mk("demo-co-boil"), sv = svgEl("svg", { width: 1, height: 1 });
    const stroke = {
      fill: "none",
      stroke: color,
      "stroke-linecap": "round",
      "stroke-linejoin": "round"
    };
    const outline = svgEl("path", { ...stroke, "stroke-width": CIRCLE_W });
    const conn = (text ?? "") === "" ? null : svgEl("path", { ...stroke, "stroke-width": CONN_W });
    sv.appendChild(outline);
    if (conn !== null) sv.appendChild(conn);
    boil.appendChild(sv);
    let label = null;
    if ((text ?? "") !== "") {
      label = document.createElement("div");
      label.className = "demo-co-label";
      label.style.color = color;
      label.textContent = text;
      boil.appendChild(label);
    }
    root.appendChild(boil);
    let w0 = 0, h0 = 0, tip = [0, 0];
    const build = (w, h) => {
      w0 = w;
      h0 = h;
      const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const roomX = (Math.min(cx, innerWidth - cx) - CIRCLE_W) / 1.04, roomY = (Math.min(cy, innerHeight - cy) - CIRCLE_W) / 1.04;
      const rx = Math.max(
        w / 2 + pad / 2,
        Math.min((w / 2 + pad) * Math.SQRT2, roomX)
      );
      const ry = Math.max(
        h / 2 + pad / 2,
        Math.min((h / 2 + pad) * Math.SQRT2, roomY)
      );
      outline.setAttribute("d", wobbleEllipse(0, 0, rx, ry, seed, 4));
      if (conn === null || label === null) return;
      const sx = at === "below" ? 0 : (at === "left" ? -1 : 1) * rx * Math.sqrt(1 - 0.35 * 0.35);
      const sy = at === "below" ? ry : ry * 0.35;
      const ex = at === "left" ? sx - 70 : sx + (at === "below" ? 40 : 70), ey = sy + 55;
      conn.setAttribute(
        "d",
        `M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${((sx + ex) / 2 + hash(21, seed) * 14).toFixed(1)} ${(sy + 46).toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`
      );
      const lw = label.offsetWidth, lh = label.offsetHeight;
      const lx = at === "left" ? ex - 12 - lw : at === "below" ? ex - lw / 2 : ex + 12;
      const ly = at === "below" ? ey + 4 : ey - lh / 2;
      label.style.left = String(lx) + "px";
      label.style.top = String(ly) + "px";
      tip = [ex - lx, ey - ly];
    };
    const where = () => {
      const r = el.getBoundingClientRect();
      root.style.left = String(r.left + r.width / 2) + "px";
      root.style.top = String(r.top + r.height / 2) + "px";
      return r;
    };
    document.documentElement.appendChild(root);
    const r0 = where();
    build(r0.width, r0.height);
    const dur = opts.ms ?? CIRCLE_MS / s.speed, popMs = POP_MS / s.speed;
    const tConn = dur * 0.85, dConn = dur * 0.5, tPop = tConn + dConn * 0.85;
    const anims = [];
    const drawOn = (path, delay, ms) => {
      const len = typeof path.getTotalLength === "function" ? path.getTotalLength() : 0;
      if (!(len > 0)) return;
      path.setAttribute("stroke-dasharray", `${String(len)} ${String(len)}`);
      const a = anim(
        path,
        [
          { strokeDashoffset: len, opacity: 0 },
          { strokeDashoffset: len, opacity: 1, offset: 0.02 },
          { strokeDashoffset: 0, opacity: 1 }
        ],
        { duration: ms, delay, easing: "ease-in-out", fill: "both" }
      );
      if (a !== null) anims.push(a);
    };
    drawOn(outline, 0, dur);
    if (conn !== null) drawOn(conn, tConn, dConn);
    if (label !== null) {
      label.style.transformOrigin = `${String(tip[0])}px ${String(tip[1])}px`;
      const a = anim(
        label,
        [
          { transform: "scale(0.6)", opacity: 0 },
          { transform: "scale(1)", opacity: 1 }
        ],
        { duration: popMs, delay: tPop, easing: "ease-out", fill: "both" }
      );
      if (a !== null) anims.push(a);
    }
    const total = label === null ? dur : tPop + popMs;
    let done = false;
    after(total + 50, () => {
      for (const a of anims) {
        try {
          a.cancel();
        } catch {
        }
      }
      outline.removeAttribute("stroke-dasharray");
      if (conn !== null) conn.removeAttribute("stroke-dasharray");
      done = true;
    });
    let boilTimer = null;
    if (opts.boil === true) {
      let step = 0;
      boilTimer = window.setInterval(() => {
        step++;
        boil.style.transform = `translate(${(hash(step * 3, seed) * BOIL_AMP).toFixed(2)}px,${(hash(step * 3 + 1, seed) * BOIL_AMP).toFixed(2)}px) rotate(${(hash(step * 3 + 2, seed) * BOIL_ROT).toFixed(2)}deg)`;
      }, BOIL_MS);
      ivals.add(boilTimer);
    }
    const chain = clipChain(el.parentElement);
    const update = () => {
      if (!el.isConnected) {
        root.style.visibility = "hidden";
        return;
      }
      const r = where(), c = clipRect(chain);
      const visible = r.right > c.l && r.left < c.r && r.bottom > c.t && r.top < c.b;
      root.style.visibility = visible ? "" : "hidden";
      if (visible) {
        const o = root.getBoundingClientRect();
        root.style.clipPath = chain.length === 0 ? "" : `inset(${String(c.t - o.top)}px ${String(o.left - c.r)}px ${String(o.top - c.b)}px ${String(c.l - o.left)}px)`;
      }
      if (done && (Math.abs(r.width - w0) > 0.5 || Math.abs(r.height - h0) > 0.5))
        build(r.width, r.height);
    };
    addItem(id, "c", [root], update, () => {
      if (boilTimer === null) {
        return;
      }
      clearInterval(boilTimer);
      ivals.delete(boilTimer);
    });
    update();
    await wait(total);
    return id;
  };
  return circle;
}
export {
  createCircles
};
