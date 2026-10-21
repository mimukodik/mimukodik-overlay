// packages/effects-browser/src/overlay.ts
import { createRuntime } from "./runtime.mjs";
import { createCursor } from "./cursor.mjs";
import { createCaptions } from "./caption.mjs";
import { createHighlights } from "./highlight.mjs";
import { createCircles } from "./circle.mjs";
import { cursorStyles } from "./styles.mjs";
import { SNAP_PX, KEY_MS } from "./constants.mjs";
var VERSION = "2.5.0";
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
export {
  installOverlay as default
};
