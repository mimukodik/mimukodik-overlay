/*
 * overlay 2.6.0: a visible mouse cursor, click ripple, key badge, captions, text highlight and hand-drawn circle
 * callout, all drawn in the DOM of the page being recorded.
 * Why: chrome-devtools-mcp records with CDP Page.startScreencast, which captures page pixels only, so the real
 * mouse never shows in a recording. This overlay draws one, and it listens to the real (trusted) pointer and key
 * input of the MCP click and press_key tools, so the ripple and the key badge appear at the exact moment the real
 * input lands.
 *
 * Install: paste this whole file's content as the `function` parameter of evaluate_script (one call). It returns
 *   { installed: true, version: '2.6.0', reused: false }   (reused: true when the same version is already there).
 * An older version found on the page (window.__demoCursor) is uninstalled first.
 * A full page reload or navigation removes the overlay and window.__demoCursor: install again afterwards.
 * A fresh install draws the Mac cursor (black arrow, white outline). Same-version reuse keeps the chosen style;
 * a fresh install after navigation returns to Mac. setStyle('current') selects the original white arrow.
 * Start the screencast after installing, so the first frame already shows the cursor.
 *
 * Recommended recorded flow (real input draws its own ripple and key badge):
 *   1. evaluate_script:  await __demoCursor.moveTo('#save');   // the glide
 *   2. MCP click on that element's uid                           // trusted pointerdown -> ripple + press
 *   3. MCP press_key                                             // trusted keydown -> key badge
 *
 * Event log: the page keeps window.__demoEvents = { clock: 'epoch_ms', sync: { kind: 'step', t_ms } | null,
 *   events: [{ t_ms, kind }] }, mirrored to sessionStorage['__demoEvents'] so a same-origin reload keeps it.
 *   t_ms is performance.timeOrigin plus the requestAnimationFrame timestamp of the frame in which the change is
 *   painted, rounded to 0.1 ms. This file writes 'click' (a ripple was drawn) and 'arrive' (a moveTo glide
 *   ended); it also writes 'key' (line: 'solution') in the frame a key badge's last cap bottoms out, for a real
 *   press_key and for key() alike, so a shortcut is heard as well as seen; intro.js writes the sync mark and 'key'
 *   (a typed grapheme, with its line). intro.play() starts a fresh
 *   log, and a recording starts with the intro. Save the log before screencast_stop with evaluate_script, function
 *   () => window.__demoEvents and filePath <the events file> (the tool writes the object as JSON; the file has to be
 *   inside the MCP's workspace roots); trim.mjs sound mixes the sounds in from it. A 'click' also carries x, y (the ripple
 *   centre) and vw, vh (the client viewport) and iw, ih (the layout viewport with scrollbars), in CSS px: trim.mjs
 *   sound puts the click sound on the ripple's first frame.
 *
 * API (window.__demoCursor; every method returns a Promise that resolves when the animation has finished,
 * except the ones marked sync). Examples, each inside an async evaluate_script function:
 *   await __demoCursor.moveTo('#save', { at: [0.5, 0.5], ms: 800, scroll: true });  // selector, Element or [x, y]
 *   await __demoCursor.click('button.primary', { noEvent: false, after: 250 });      // move, rest, ripple, event sequence
 *   await __demoCursor.selectText({ within: 'p.lead', text: 'exact words', ms: 1200 }); // resolves with the string
 *   await __demoCursor.caption('Step 1: open the menu', { ms: 2500, style: 'pill', karaoke: true, msPerWord: 280 });
 *                                                                                      // caption(null) removes it
 *   await __demoCursor.key('⌘ Enter', { ms: 1400 });                                   // 3D keycaps that pop and press; logs a 'key' event (a keystroke sound)
 *   const id = await __demoCursor.highlight('p.lead', 'exact words', { color, height, origin, ms, blend });
 *   __demoCursor.clearHighlight(id); __demoCursor.clearHighlights();                   // sync
 *   const cid = await __demoCursor.circle('#save', { label: 'here', labelAt: 'right', seed, pad, color, ms, boil });
 *   __demoCursor.clearCircle(cid); __demoCursor.clearCircles();                        // sync
 *   __demoCursor.autoInput(false);                                                     // sync, real-input listeners
 *   __demoCursor.setSpeed(1.5);                                                        // sync, factor > 0, 1 = default
 *   __demoCursor.setStyle('current');                                                  // sync, 'mac' (default) or 'current'; other values throw TypeError without changing the graphic
 *   __demoCursor.hide(); __demoCursor.show();                                          // sync
 *   __demoCursor.position();                                                           // sync, { x, y } of the tip
 *   await __demoCursor.sleep(500);                                                     // plain delay
 *   __demoCursor.uninstall();                                                          // sync, removes everything
 *
 * Every overlay element carries [data-demo-cursor], is a child of <html>, has pointer-events none and z-index
 * 2147483000 or just below it, and is re-attached by ensure() if the page removes it.
 */
(...args) => {
return (() => {
"use strict";
var Factory = (() => {
  var __defProp = Object.defineProperty;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };
  var __copyProps = (to, from, except, desc) => {
    if (from && typeof from === "object" || typeof from === "function") {
      for (let key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(to, key) && key !== except)
          __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
    }
    return to;
  };
  var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);

  // tooling/skill/effects-browser/src/overlay.ts
  var overlay_exports = {};
  __export(overlay_exports, {
    default: () => installOverlay
  });

  // tooling/skill/effects-browser/src/dom.ts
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

  // tooling/skill/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  // tooling/skill/effects-browser/src/events.ts
  var epochMs = (ts) => Math.round((performance.timeOrigin + ts) * 10) / 10;
  var isPlainNumber = (value) => typeof value === "number" && Number.isFinite(value);
  var GLYPH_FIELDS = ["x", "y", "w", "h", "index"];
  var allPlain = (value, fields) => fields.every((k) => isPlainNumber(value[k]));
  function glyphCell(value) {
    if (value === void 0 || value === null) return null;
    if (!isRecord(value) || !allPlain(value, GLYPH_FIELDS) || !Number.isInteger(value["index"]) || Number(value["index"]) < 0 || Number(value["w"]) <= 0 || Number(value["h"]) <= 0)
      throw new TypeError(
        "logEvent: glyph must be {x, y, w > 0, h > 0, index >= 0} of finite numbers"
      );
    return {
      x: Number(value["x"]),
      y: Number(value["y"]),
      w: Number(value["w"]),
      h: Number(value["h"]),
      index: Number(value["index"])
    };
  }
  function event(value) {
    if (!isRecord(value) || !isPlainNumber(value["t_ms"]) || typeof value["kind"] !== "string" || !(value["line"] === void 0 || value["line"] === "problem" || value["line"] === "solution") || ["x", "y", "vw", "vh", "iw", "ih", "dpr"].some(
      (k) => value[k] !== void 0 && typeof value[k] !== "number"
    ))
      return false;
    const glyph = value["glyph"];
    return glyph === void 0 || isRecord(glyph) && allPlain(glyph, GLYPH_FIELDS) && Number.isInteger(glyph["index"]) && Number(glyph["index"]) >= 0 && Number(glyph["w"]) > 0 && Number(glyph["h"]) > 0;
  }
  function isEventLog(value) {
    if (!isRecord(value) || typeof value["clock"] !== "string" || !Array.isArray(value["events"]) || !value["events"].every(event))
      return false;
    const sync = value["sync"];
    return sync === null || isRecord(sync) && typeof sync["kind"] === "string" && typeof sync["t_ms"] === "number" && Number.isFinite(sync["t_ms"]);
  }
  function eventLog() {
    const current = window.__demoEvents;
    if (isEventLog(current)) return current;
    let saved = null;
    try {
      const raw = sessionStorage.getItem("__demoEvents");
      saved = JSON.parse(raw === null || raw === "" ? "null" : raw);
    } catch {
    }
    const log = isEventLog(saved) ? saved : { clock: "epoch_ms", sync: null, events: [] };
    window.__demoEvents = log;
    return log;
  }
  function saveLog(log) {
    try {
      sessionStorage.setItem("__demoEvents", JSON.stringify(log));
    } catch {
    }
  }
  function logEvent(kind, ts, extra = {}) {
    const glyph = glyphCell(extra.glyph);
    const log = eventLog();
    log.events.push({
      t_ms: epochMs(ts),
      kind,
      ...extra.line === void 0 ? {} : { line: extra.line },
      ...extra.x === void 0 ? {} : { x: extra.x },
      ...extra.y === void 0 ? {} : { y: extra.y },
      ...extra.vw === void 0 ? {} : { vw: extra.vw },
      ...extra.vh === void 0 ? {} : { vh: extra.vh },
      ...extra.iw === void 0 ? {} : { iw: extra.iw },
      ...extra.ih === void 0 ? {} : { ih: extra.ih },
      ...extra.dpr === void 0 ? {} : { dpr: extra.dpr },
      ...glyph === null ? {} : { glyph }
    });
    saveLog(log);
  }

  // tooling/skill/effects-browser/src/constants.ts
  var MOVE_BASE_MS = 400;
  var MOVE_PER_PX_MS = 0.8;
  var MOVE_MIN_MS = 500;
  var MOVE_MAX_MS = 1500;
  var SELECT_BASE_MS = 300;
  var SELECT_PER_CHAR_MS = 25;
  var SELECT_MIN_MS = 600;
  var SELECT_MAX_MS = 2500;
  var CLICK_MS = 150;
  var CLICK_SCALE = 0.85;
  var RIPPLE_MS = 600;
  var FADE_MS = 200;
  var KEY_POP_MS = 360;
  var KEY_MS = 1400;
  var CLICK_DWELL_MS = 180;
  var SNAP_PX = 6;
  var KEY_GAP_PX = 6;
  var KEY_STAGGER_MS = 90;
  var KEY_PRESS_MS = 180;
  var KEY_RING_MS = 520;
  var KARAOKE_WORD_MS = 280;
  var KARAOKE_FADE_MS = 100;
  var KARAOKE_OFF = "#A6A6A6";
  var KARAOKE_ON = "#1C1E1D";
  var HL_MS = 550;
  var HL_STAGGER_MS = 120;
  var HL_HEIGHT = 0.38;
  var HL_MERGE_GAP_PX = 6;
  var DARK_LUMA = 0.179;
  var CIRCLE_MS = 700;
  var CIRCLE_PAD = 14;
  var CIRCLE_W = 5;
  var CONN_W = 4;
  var POP_MS = 300;
  var BOIL_MS = 100;
  var BOIL_AMP = 1.6;
  var BOIL_ROT = 0.5;
  var SIZE = 30;
  var TIP_X = 4 * SIZE / 24;
  var TIP_Y = 2 * SIZE / 24;

  // tooling/skill/effects-browser/src/styles.ts
  var overlayCSS = `
[data-demo-cursor]{pointer-events:none}
.demo-cursor{position:fixed;left:0;top:0;width:${String(SIZE)}px;height:${String(SIZE)}px;z-index:2147483000;transition:none;transform-origin:${String(TIP_X)}px ${String(TIP_Y)}px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))}
.demo-cursor svg{display:block}
.demo-ripple{position:fixed;z-index:2147482999;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #fff;background:rgba(37,99,235,.22);box-shadow:0 0 0 3px rgba(37,99,235,.95),inset 0 0 0 3px rgba(37,99,235,.95);box-sizing:border-box;animation:demo-ripple ${String(RIPPLE_MS)}ms ease-out forwards}
@keyframes demo-ripple{from{transform:scale(.3);opacity:1}to{transform:scale(1.5);opacity:0}}
.demo-toast{position:fixed;left:50%;bottom:32px;transform:translateX(-50%);width:max-content;max-width:80vw;background:#111c;color:#fff;font:18px/1.4 system-ui;padding:10px 18px;border-radius:10px;z-index:2147483001;transition:opacity ${String(FADE_MS)}ms}
.demo-pill{position:fixed;left:50%;bottom:clamp(20px,5vh,56px);transform:translateX(-50%);width:max-content;max-width:80vw;box-sizing:border-box;background:#e7e5e7;color:#1C1E1D;border-radius:22px;padding:.6em 1.6em;box-shadow:0 2px 8px rgba(0,0,0,.12);font:700 clamp(18px,2.2vw,34px)/1.25 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;text-align:center;z-index:2147483001;transition:opacity ${String(FADE_MS)}ms}
.demo-kw{color:${KARAOKE_OFF};transition:color ${String(KARAOKE_FADE_MS)}ms linear}
.demo-kw.on{color:${KARAOKE_ON}}
.demo-toast .demo-kw.on{color:#fff}
.demo-keys{position:fixed;z-index:2147483001;display:flex;align-items:center;gap:.36em;font:700 clamp(18px,1.6vw,30px)/1 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;white-space:nowrap;transition:opacity ${String(FADE_MS)}ms;transform-origin:left top}
.demo-cap{position:relative;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-width:1.9em;height:1.9em;padding:0 .55em;color:#1C1E1D;background:linear-gradient(180deg,#ffffff 0%,#eceae4 100%);border:1px solid rgba(0,0,0,.18);border-radius:.32em;box-shadow:0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff}
.demo-cap-ring{position:absolute;left:50%;top:50%;width:100%;height:100%;box-sizing:border-box;border:2px solid rgba(37,99,235,.95);border-radius:.4em;transform:translate(-50%,-50%) scale(1);opacity:0;pointer-events:none}
.demo-hl{position:fixed;z-index:2147482990;pointer-events:none}
.demo-callout{position:fixed;width:0;height:0;z-index:2147482998;pointer-events:none}
.demo-co-boil{position:absolute;left:0;top:0;width:0;height:0}
.demo-callout svg{position:absolute;left:0;top:0;display:block;overflow:visible;filter:drop-shadow(0 1px 2px rgba(0,0,0,.35))}
.demo-co-label{position:absolute;white-space:nowrap;font:700 clamp(28px,2.4vw,40px)/1.1 'Caveat','Segoe Print','Bradley Hand','Comic Sans MS',cursive,system-ui;background:rgba(17,17,17,.78);padding:.04em .32em .1em;border-radius:8px;text-shadow:0 1px 3px rgba(0,0,0,.6),0 0 12px rgba(0,0,0,.4)}`;
  var cursorStyles = {
    mac: {
      d: "M4 2L4 19L8.6 14.7L12 22L15 20.6L11.5 13.4L18 13.4Z",
      fill: "#000",
      stroke: "#fff",
      "stroke-width": "1.2"
    },
    current: {
      d: "M4 2l16 9-7 2-3 7z",
      fill: "#fff",
      stroke: "#111",
      "stroke-width": "1.4"
    }
  };

  // tooling/skill/effects-browser/src/runtime.ts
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
    function mk2(cls, tag = "div") {
      const node = mk("data-demo-cursor", cls, tag);
      node.style.pointerEvents = "none";
      return node;
    }
    const style = mk2("", "style");
    style.removeAttribute("class");
    style.textContent = overlayCSS;
    const cursor = mk2("demo-cursor", "div");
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
      mk: mk2,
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

  // tooling/skill/effects-browser/src/geometry.ts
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

  // tooling/skill/effects-browser/src/cursor.ts
  function createCursor(s, isAutoOn) {
    const { ensure, clamp: clamp2, ease: ease2, place, run, logEvent: logEvent2, mk: mk2, raf, after, wait } = s;
    const moveTo = async (target, opts = {}) => {
      ensure();
      const [tx, ty] = await pointOf(target, opts, s);
      const x0 = s.x, y0 = s.y;
      const dist = Math.hypot(tx - x0, ty - y0);
      const ms = opts.ms ?? clamp2(MOVE_BASE_MS + dist * MOVE_PER_PX_MS, MOVE_MIN_MS, MOVE_MAX_MS) / s.speed;
      await run(ms, (t) => {
        const e = ease2(t);
        place(x0 + (tx - x0) * e, y0 + (ty - y0) * e);
      });
      logEvent2("arrive", performance.now());
    };
    const fire = (type, el, px, py) => {
      const init = {
        bubbles: true,
        cancelable: true,
        composed: true,
        clientX: px,
        clientY: py,
        button: 0
      };
      el.dispatchEvent(
        type.startsWith("pointer") ? new PointerEvent(type, {
          ...init,
          pointerType: "mouse",
          isPrimary: true
        }) : new MouseEvent(type, init)
      );
    };
    const under = (px, py) => document.elementFromPoint(px, py) ?? document.documentElement;
    const ripple = (px, py) => {
      const rip = mk2("demo-ripple");
      rip.style.left = String(px) + "px";
      rip.style.top = String(py) + "px";
      document.documentElement.appendChild(rip);
      const root = document.documentElement;
      const at = {
        x: Math.round(px),
        y: Math.round(py),
        vw: root.clientWidth,
        vh: root.clientHeight,
        iw: innerWidth,
        ih: innerHeight,
        dpr: devicePixelRatio
      };
      raf((ts) => {
        logEvent2("click", ts, at);
      });
      after(RIPPLE_MS + 50, () => {
        rip.remove();
      });
    };
    const press = () => run(CLICK_MS, (t) => {
      s.scale = 1 - (1 - CLICK_SCALE) * Math.sin(t * Math.PI);
      place(s.x, s.y);
    });
    const click = async (target, opts = {}) => {
      await moveTo(target, opts);
      ensure();
      if (!(opts.noEvent === true && isAutoOn())) {
        await wait(CLICK_DWELL_MS);
        ripple(s.x, s.y);
      }
      await press();
      if (opts.noEvent !== true) {
        const el = under(s.x, s.y);
        for (const type of [
          "pointerdown",
          "mousedown",
          "pointerup",
          "mouseup",
          "click"
        ])
          fire(type, el, s.x, s.y);
      }
      await wait(opts.after ?? 250);
    };
    const selectText = async (opts = {}) => {
      ensure();
      if (isLooseNull(opts.within))
        throw new Error("demo-cursor: selectText needs opts.within");
      if (typeof opts.text !== "string" || opts.text === "")
        throw new Error("demo-cursor: selectText needs a non-empty opts.text");
      const { i0, len, loc } = locate(
        toEl(opts.within),
        opts.text,
        typeof opts.within === "string" ? opts.within : "the given element"
      );
      const charRect = (i) => {
        const [n, o] = loc(i), r = document.createRange();
        r.setStart(n, o);
        r.setEnd(n, o + 1);
        const b = r.getBoundingClientRect();
        return Math.abs(b.width) > 0 || Math.abs(b.height) > 0 ? b : null;
      };
      let first = null;
      for (let i = i0; i < i0 + len && first === null; i++) first = charRect(i);
      if (first === null)
        throw new Error("demo-cursor: the text has no visible box");
      await reveal(required(loc(i0)[0].parentElement), opts, s);
      const start = charRect(i0) ?? first;
      const sx = start.left, sy = start.top + start.height / 2;
      await moveTo([sx, sy], opts);
      const events = opts.noEvent !== true;
      if (events) {
        const el = under(sx, sy);
        fire("pointerdown", el, sx, sy);
        fire("mousedown", el, sx, sy);
      }
      const [sn, so] = loc(i0);
      const sel = required(getSelection());
      const ms = opts.ms ?? clamp2(
        SELECT_BASE_MS + len * SELECT_PER_CHAR_MS,
        SELECT_MIN_MS,
        SELECT_MAX_MS
      ) / s.speed;
      let shown = 0;
      await run(ms, (t) => {
        const k = Math.round(t * len);
        if (k === shown || k === 0) return;
        shown = k;
        const range = document.createRange();
        range.setStart(sn, so);
        range.setEnd(...loc(i0 + k, true));
        sel.removeAllRanges();
        sel.addRange(range);
        let last = null;
        for (let j = i0 + k - 1; j >= i0 && last === null; j--)
          last = charRect(j);
        if (last !== null) place(last.right, last.top + last.height / 2);
      });
      if (events) {
        const el = under(s.x, s.y);
        fire("pointerup", el, s.x, s.y);
        fire("mouseup", el, s.x, s.y);
      }
      return sel.toString();
    };
    return { moveTo, click, selectText, ripple, press };
  }

  // tooling/skill/effects-browser/src/input.ts
  var pageText = (value) => String(value);

  // tooling/skill/effects-browser/src/caption.ts
  function createCaptions(s) {
    const {
      ensure,
      drop,
      wait,
      mk: mk2,
      put,
      slots,
      clamp: clamp2,
      anim,
      after,
      raf,
      logEvent: logEvent2
    } = s;
    const caption = async (text, opts = {}) => {
      ensure();
      if (isLooseNull(text)) {
        drop("cap", true);
        return wait(FADE_MS);
      }
      const st = opts.style ?? "pill";
      if (st !== "pill" && st !== "dark")
        throw new Error(
          `demo-cursor: caption style must be 'pill' or 'dark', got ${JSON.stringify(st)}`
        );
      const el = mk2(st === "dark" ? "demo-toast" : "demo-pill");
      const spans = [];
      if (opts.karaoke === true) {
        for (const [i, word] of pageText(text).split(/\s+/).filter(Boolean).entries()) {
          const s2 = document.createElement("span");
          s2.className = "demo-kw";
          s2.textContent = word;
          if (i !== 0) el.appendChild(document.createTextNode(" "));
          el.appendChild(s2);
          spans.push(s2);
        }
      }
      if (spans.length === 0) el.textContent = pageText(text);
      el.style.opacity = "0";
      put("cap", el, opts.ms);
      el.getBoundingClientRect();
      el.style.opacity = "1";
      await wait(FADE_MS);
      const per = opts.msPerWord ?? KARAOKE_WORD_MS / s.speed;
      for (const s2 of spans) {
        if (slots.cap === null || slots.cap.el !== el) return;
        s2.classList.add("on");
        await wait(per);
      }
    };
    const showKey = (label, ms, nearFocus) => {
      const group = mk2("demo-keys");
      const caps = pageText(label).split(" ").filter(Boolean).map((part) => {
        const cap = mk2("demo-cap", "span");
        cap.textContent = part;
        const rings = [
          mk2("demo-cap-ring", "span"),
          mk2("demo-cap-ring", "span")
        ];
        for (const r of rings) cap.appendChild(r);
        group.appendChild(cap);
        return { cap, rings };
      });
      let left = s.x + 22, top = s.y + 30;
      const f = nearFocus ? document.activeElement : null;
      if (f !== null && f !== document.body && f !== document.documentElement && typeof f.getBoundingClientRect === "function") {
        const r = f.getBoundingClientRect();
        if (Math.abs(r.width) > 0 || Math.abs(r.height) > 0) {
          left = r.left;
          top = r.bottom + KEY_GAP_PX;
        }
      }
      group.style.left = String(left) + "px";
      group.style.top = String(top) + "px";
      put("key", group, ms);
      {
        const w = group.offsetWidth, h = group.offsetHeight;
        group.style.left = String(clamp2(left, 4, innerWidth - w - 4)) + "px";
        group.style.top = String(clamp2(top, 4, innerHeight - h - 4)) + "px";
      }
      const REST = "0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff";
      const DOWN = "0 .06em 0 #b9b5aa,0 .2em .5em rgba(0,0,0,.22),inset 0 1px 0 #fff";
      anim(
        group,
        [
          { opacity: 0, transform: "scale(.6)" },
          { opacity: 1, transform: "scale(1.08)", offset: 0.62 },
          { opacity: 1, transform: "scale(1)" }
        ],
        {
          duration: KEY_POP_MS,
          easing: "cubic-bezier(.2,.8,.2,1)",
          fill: "backwards"
        }
      );
      let keySoundAt = 0;
      for (const [i, { cap, rings }] of caps.entries()) {
        const delay = KEY_POP_MS * 0.5 + i * KEY_STAGGER_MS;
        anim(
          cap,
          [
            { transform: "translateY(0)", boxShadow: REST },
            { transform: "translateY(.16em)", boxShadow: DOWN, offset: 0.45 },
            { transform: "translateY(0)", boxShadow: REST }
          ],
          { duration: KEY_PRESS_MS, delay, easing: "ease-out", fill: "both" }
        );
        const ringDelay = delay + KEY_PRESS_MS * 0.45;
        for (const [k, ring] of rings.entries()) {
          anim(
            ring,
            [
              { opacity: 0.95, transform: "translate(-50%,-50%) scale(1)" },
              {
                opacity: 0,
                transform: "translate(-50%,-50%) scale(" + String(k === 0 ? 1.55 : 1.9) + ")"
              }
            ],
            {
              duration: KEY_RING_MS,
              delay: ringDelay + k * 90,
              easing: "cubic-bezier(.2,.8,.2,1)",
              fill: "both"
            }
          );
        }
        if (i === caps.length - 1) keySoundAt = ringDelay;
      }
      if (caps.length !== 0)
        after(Math.round(keySoundAt), () => {
          raf((ts) => {
            logEvent2("key", ts, { line: "solution" });
          });
        });
    };
    const key = async (label, opts = {}) => {
      ensure();
      showKey(label, opts.ms ?? KEY_MS, false);
      await wait(KEY_POP_MS);
    };
    return { caption, key, showKey };
  }

  // tooling/skill/effects-browser/src/highlight.ts
  function createHighlights(s) {
    const { ensure, mk: mk2, anim, addItem, wait } = s;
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
        const b = mk2("demo-hl");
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

  // tooling/skill/effects-browser/src/circle.ts
  function createCircles(s) {
    const { ensure, mk: mk2, svgEl: svgEl2, anim, after, ivals, addItem, wait } = s;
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
      const root = mk2("demo-callout"), boil = mk2("demo-co-boil"), sv = svgEl2("svg", { width: 1, height: 1 });
      const stroke = {
        fill: "none",
        stroke: color,
        "stroke-linecap": "round",
        "stroke-linejoin": "round"
      };
      const outline = svgEl2("path", { ...stroke, "stroke-width": CIRCLE_W });
      const conn = (text ?? "") === "" ? null : svgEl2("path", { ...stroke, "stroke-width": CONN_W });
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

  // tooling/skill/effects-browser/src/overlay.ts
  var VERSION = "2.6.0";
  function installOverlay() {
    const prev = window.__demoCursor;
    if (prev?.version === VERSION)
      return { installed: true, version: VERSION, reused: true };
    const hasPrevious = Boolean(prev);
    if (hasPrevious && typeof prev?.uninstall === "function") prev.uninstall();
    const s = createRuntime();
    let autoOn = false;
    const cursor = createCursor(s, () => autoOn), captions = createCaptions(s);
    const highlight = createHighlights(s), circle = createCircles(s);
    const names = {
      Escape: "Esc",
      Enter: "Enter",
      Tab: "Tab",
      Backspace: "\u232B",
      ArrowUp: "\u2191",
      ArrowDown: "\u2193",
      ArrowLeft: "\u2190",
      ArrowRight: "\u2192",
      " ": "Space"
    };
    const ignored = /* @__PURE__ */ new Set([
      "Shift",
      "Control",
      "Alt",
      "AltGraph",
      "Meta",
      "Dead",
      "Process",
      "Unidentified"
    ]);
    const keyLabel = (e) => {
      const k = e.key;
      if (k === "" || ignored.has(k)) return null;
      const named = names[k], single = (named ?? "") === "" && Array.from(k).length === 1, parts = [];
      if (e.metaKey) parts.push("\u2318");
      if (e.ctrlKey) parts.push("\u2303");
      if (e.altKey) parts.push("\u2325");
      if (e.shiftKey && !single) parts.push("\u21E7");
      parts.push(named ?? (single ? k.toUpperCase() : k));
      return parts.join(" ");
    };
    const onPointerDown = (e) => {
      if (s.dead || !e.isTrusted) return;
      try {
        s.ensure();
        if (Math.hypot(e.clientX - s.x, e.clientY - s.y) > SNAP_PX)
          s.place(e.clientX, e.clientY);
        cursor.ripple(e.clientX, e.clientY);
        void cursor.press().catch(() => {
        });
      } catch {
      }
    };
    const onKeyDown = (e) => {
      if (s.dead || !e.isTrusted) return;
      try {
        const label = keyLabel(e);
        if (label === null) return;
        s.ensure();
        captions.showKey(label, KEY_MS, true);
      } catch {
      }
    };
    const LISTEN = { capture: true, passive: true };
    const autoInput = (on) => {
      if (on === void 0) return autoOn;
      s.ensure();
      const enabled = Boolean(on);
      if (enabled !== autoOn) {
        autoOn = enabled;
        if (enabled) {
          window.addEventListener("pointerdown", onPointerDown, LISTEN);
          window.addEventListener("keydown", onKeyDown, LISTEN);
        } else {
          window.removeEventListener("pointerdown", onPointerDown, LISTEN);
          window.removeEventListener("keydown", onKeyDown, LISTEN);
        }
      }
      return autoOn;
    };
    const uninstall = () => {
      s.release();
      window.removeEventListener("pointerdown", onPointerDown, LISTEN);
      window.removeEventListener("keydown", onKeyDown, LISTEN);
      window.removeEventListener("scroll", s.schedule, LISTEN);
      window.removeEventListener("resize", s.schedule, LISTEN);
      autoOn = false;
      if (window.__demoCursor === api) delete window.__demoCursor;
    };
    const api = {
      version: VERSION,
      moveTo: cursor.moveTo,
      click: cursor.click,
      selectText: cursor.selectText,
      caption: captions.caption,
      key: captions.key,
      highlight,
      circle,
      autoInput,
      clearHighlight(id) {
        s.ensure();
        return s.removeItem(id, "h");
      },
      clearHighlights() {
        s.ensure();
        s.removeKind("h");
      },
      clearCircle(id) {
        s.ensure();
        return s.removeItem(id, "c");
      },
      clearCircles() {
        s.ensure();
        s.removeKind("c");
      },
      setSpeed(f) {
        s.ensure();
        if (typeof f !== "number" || !(f > 0) || !Number.isFinite(f))
          throw new Error("demo-cursor: speed must be a number > 0");
        s.speed = f;
      },
      setStyle(name) {
        s.ensure();
        if (name !== "mac" && name !== "current")
          throw new TypeError("demo-cursor: style must be 'mac' or 'current'");
        for (const [key, value] of Object.entries(cursorStyles[name]))
          s.cursorPath.setAttribute(key, value);
      },
      hide() {
        s.ensure();
        s.cursor.style.visibility = "hidden";
      },
      show() {
        s.ensure();
        s.cursor.style.visibility = "visible";
      },
      position() {
        s.ensure();
        return { x: s.x, y: s.y };
      },
      sleep(ms) {
        s.ensure();
        return s.wait(ms);
      },
      uninstall
    };
    window.__demoCursor = api;
    s.eventLog();
    window.addEventListener("scroll", s.schedule, LISTEN);
    window.addEventListener("resize", s.schedule, LISTEN);
    autoInput(true);
    s.ensure();
    s.place(s.x, s.y);
    return { installed: true, version: VERSION, reused: false };
  }
  return __toCommonJS(overlay_exports);
})();
return Factory.default(...args);
})();
}
