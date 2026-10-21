// packages/effects-browser/src/cursor.ts
import { pointOf, locate, reveal, toEl } from "./geometry.mjs";
import { required, isLooseNull } from "./dom.mjs";
import {
  MOVE_BASE_MS,
  MOVE_PER_PX_MS,
  MOVE_MIN_MS,
  MOVE_MAX_MS,
  RIPPLE_MS,
  CLICK_MS,
  CLICK_SCALE,
  CLICK_DWELL_MS,
  SELECT_BASE_MS,
  SELECT_PER_CHAR_MS,
  SELECT_MIN_MS,
  SELECT_MAX_MS
} from "./constants.mjs";
function createCursor(s, isAutoOn) {
  const { ensure, clamp, ease, place, run, logEvent, mk, raf, after, wait } = s;
  const moveTo = async (target, opts = {}) => {
    ensure();
    const [tx, ty] = await pointOf(target, opts, s);
    const x0 = s.x, y0 = s.y;
    const dist = Math.hypot(tx - x0, ty - y0);
    const ms = opts.ms ?? clamp(MOVE_BASE_MS + dist * MOVE_PER_PX_MS, MOVE_MIN_MS, MOVE_MAX_MS) / s.speed;
    await run(ms, (t) => {
      const e = ease(t);
      place(x0 + (tx - x0) * e, y0 + (ty - y0) * e);
    });
    logEvent("arrive", performance.now());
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
    const rip = mk("demo-ripple");
    rip.style.left = String(px) + "px";
    rip.style.top = String(py) + "px";
    document.documentElement.appendChild(rip);
    const root = document.documentElement;
    const at = {
      x: Math.round(px),
      y: Math.round(py),
      vw: root.clientWidth,
      vh: root.clientHeight
    };
    raf((ts) => {
      logEvent("click", ts, at);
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
    const ms = opts.ms ?? clamp(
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
export {
  createCursor
};
