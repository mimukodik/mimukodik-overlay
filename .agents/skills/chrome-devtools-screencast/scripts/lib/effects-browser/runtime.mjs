// packages/effects-browser/src/runtime.ts
import {
  mk as make,
  svgEl,
  clamp,
  ease,
  required,
  isLooseNull
} from "./dom.mjs";
import { eventLog, logEvent } from "./events.mjs";
import { overlayCSS, cursorStyles } from "./styles.mjs";
function createRuntime() {
  let dead = false, speed = 1, scale = 1, queued = false;
  let x = innerWidth * 0.6, y = innerHeight * 0.6;
  const slots = { cap: null, key: null };
  const items = /* @__PURE__ */ new Map(), ivals = /* @__PURE__ */ new Set();
  const timers = /* @__PURE__ */ new Map(), frames = /* @__PURE__ */ new Map();
  const gone = () => new Error("demo-cursor: uninstalled");
  const after = (ms, fn, rej) => {
    const h = window.setTimeout(() => {
      timers.delete(h);
      fn();
    }, ms);
    timers.set(h, rej);
    return h;
  };
  const clear = (h) => {
    window.clearTimeout(h);
    if (h !== void 0) timers.delete(h);
  };
  const wait = (ms) => new Promise((res, rej) => {
    after(ms, res, rej);
  });
  const raf = (fn, rej) => {
    const h = requestAnimationFrame((ts) => {
      frames.delete(h);
      fn(ts);
    });
    frames.set(h, rej);
  };
  const nextFrame = () => new Promise((res, rej) => {
    raf(res, rej);
  });
  const run = (ms, step) => new Promise((res, rej) => {
    const t0 = performance.now();
    const tick = () => {
      const t = ms > 0 ? Math.min(1, (performance.now() - t0) / ms) : 1;
      step(t);
      if (t >= 1) res();
      else raf(tick, rej);
    };
    tick();
  });
  const anim = (el, keyframes, opts) => {
    if (typeof el.animate === "function") {
      try {
        return el.animate(keyframes, opts);
      } catch {
      }
    }
    const css = { ...required(keyframes.at(-1)) };
    delete css.offset;
    Object.assign(el.style, css);
    return null;
  };
  function mk(cls, tag = "div") {
    const node = make("data-demo-cursor", cls, tag);
    node.style.pointerEvents = "none";
    return node;
  }
  const style = mk("", "style");
  style.removeAttribute("class");
  style.textContent = overlayCSS;
  const cursor = mk("demo-cursor", "div");
  const svg = svgEl("svg", { viewBox: "0 0 24 24", width: 30, height: 30 });
  const cursorPath = svgEl("path", {
    ...cursorStyles.mac,
    "stroke-linejoin": "round"
  });
  svg.appendChild(cursorPath);
  cursor.appendChild(svg);
  const place = (nx, ny) => {
    x = nx;
    y = ny;
    cursor.style.transform = `translate(${String(x - 5)}px,${String(y - 2.5)}px) scale(${String(scale)})`;
  };
  const ensure = () => {
    if (dead) throw gone();
    const root = document.documentElement;
    const nodes = [
      style,
      cursor,
      slots.cap?.el ?? null,
      slots.key?.el ?? null
    ];
    for (const item of items.values()) nodes.push(...item.nodes);
    for (const node of nodes)
      if (node !== null && node.parentNode !== root) root.appendChild(node);
  };
  const drop = (name, fade) => {
    const slot = slots[name];
    if (slot === null) return;
    slots[name] = null;
    clear(slot.h);
    if (fade) {
      slot.el.style.opacity = "0";
      after(200, () => {
        slot.el.remove();
      });
    } else slot.el.remove();
  };
  const put = (name, el, ms) => {
    drop(name, false);
    slots[name] = {
      el,
      h: isLooseNull(ms) ? void 0 : after(required(ms), () => {
        drop(name, true);
      })
    };
    document.documentElement.appendChild(el);
  };
  const schedule = () => {
    if (queued || dead || items.size === 0) return;
    queued = true;
    raf(() => {
      queued = false;
      for (const item of items.values()) {
        try {
          item.update();
        } catch {
        }
      }
    });
  };
  const addItem = (id, kind, nodes, update, stop) => {
    items.set(id, { kind, nodes, update, stop });
    for (const node of nodes)
      if (node.parentNode !== document.documentElement)
        document.documentElement.appendChild(node);
  };
  const removeItem = (id, kind) => {
    const item = items.get(id);
    if (item === void 0 || (kind ?? "") !== "" && item.kind !== kind)
      return false;
    items.delete(id);
    item.stop();
    for (const node of item.nodes) node.remove();
    return true;
  };
  const removeKind = (kind) => {
    for (const [id, item] of [...items])
      if (item.kind === kind) removeItem(id, kind);
  };
  const release = () => {
    dead = true;
    const errors = [...timers.values(), ...frames.values()];
    for (const handle of timers.keys()) window.clearTimeout(handle);
    for (const handle of frames.keys()) cancelAnimationFrame(handle);
    for (const handle of ivals) window.clearInterval(handle);
    timers.clear();
    frames.clear();
    ivals.clear();
    items.clear();
    for (const node of document.querySelectorAll("[data-demo-cursor]"))
      node.remove();
    for (const reject of errors) if (reject !== void 0) reject(gone());
  };
  return {
    get dead() {
      return dead;
    },
    get speed() {
      return speed;
    },
    set speed(v) {
      speed = v;
    },
    get scale() {
      return scale;
    },
    set scale(v) {
      scale = v;
    },
    get x() {
      return x;
    },
    get y() {
      return y;
    },
    slots,
    items,
    ivals,
    after,
    wait,
    raf,
    nextFrame,
    run,
    anim,
    mk,
    cursor,
    cursorPath,
    place,
    ensure,
    drop,
    put,
    schedule,
    addItem,
    removeItem,
    removeKind,
    release,
    clamp,
    ease,
    svgEl,
    logEvent,
    eventLog
  };
}
export {
  createRuntime
};
