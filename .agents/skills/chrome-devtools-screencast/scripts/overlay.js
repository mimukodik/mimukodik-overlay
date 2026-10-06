() => {
  /*
   * overlay 2.5.0: a visible mouse cursor, click ripple, key badge, captions, text highlight and hand-drawn circle
   * callout, all drawn in the DOM of the page being recorded.
   * Why: chrome-devtools-mcp records with CDP Page.startScreencast, which captures page pixels only, so the real
   * mouse never shows in a recording. This overlay draws one, and it listens to the real (trusted) pointer and key
   * input of the MCP click and press_key tools, so the ripple and the key badge appear at the exact moment the real
   * input lands.
   *
   * Install: paste this whole file's content as the `function` parameter of evaluate_script (one call). It returns
   *   { installed: true, version: '2.5.0', reused: false }   (reused: true when the same version is already there).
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
   *   inside the MCP's workspace roots); trim.py sound mixes the sounds in from it. A 'click' also carries x, y (the ripple
   *   centre) and vw, vh (the viewport), in CSS px: trim.py sound puts the click sound on the ripple's first frame.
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
  const VERSION = '2.5.0';
  const MOVE_BASE_MS = 400, MOVE_PER_PX_MS = 0.8, MOVE_MIN_MS = 500, MOVE_MAX_MS = 1500;
  const SELECT_BASE_MS = 300, SELECT_PER_CHAR_MS = 25, SELECT_MIN_MS = 600, SELECT_MAX_MS = 2500;
  const CLICK_MS = 150, CLICK_SCALE = 0.85, RIPPLE_MS = 600, FADE_MS = 200, KEY_POP_MS = 360, KEY_MS = 1400;
  const CLICK_DWELL_MS = 180; // click() rests the cursor this long before its ripple (see click() below)
  const SNAP_PX = 6; // real click further than this from the cursor tip: the cursor snaps to it first
  const KEY_GAP_PX = 6; // key badge below the focused element
  const KEY_STAGGER_MS = 90, KEY_PRESS_MS = 180, KEY_RING_MS = 520; // each cap presses KEY_STAGGER_MS after the previous one
  // Reading pace of a spoken caption, a default to tune per recording, not a measured value.
  const KARAOKE_WORD_MS = 280, KARAOKE_FADE_MS = 100, KARAOKE_OFF = '#A6A6A6', KARAOKE_ON = '#1C1E1D';
  const HL_MS = 550, HL_STAGGER_MS = 120, HL_HEIGHT = 0.38;
  const HL_MERGE_GAP_PX = 6; // rects of one line closer than this (inline padding, margins) become one band
  // Luminance below which a background counts as dark: the point where black and white text have equal contrast.
  const DARK_LUMA = 0.179;
  const CIRCLE_MS = 700, CIRCLE_PAD = 14, CIRCLE_W = 5, CONN_W = 4, POP_MS = 300;
  const BOIL_MS = 100, BOIL_AMP = 1.6, BOIL_ROT = 0.5; // the 'calm' preset of HyperFrames hw-boil
  const SIZE = 30, TIP_X = (4 * SIZE) / 24, TIP_Y = (2 * SIZE) / 24;
  const NS = 'http://www.w3.org/2000/svg';

  const prev = window.__demoCursor;
  if (prev && prev.version === VERSION) return { installed: true, version: VERSION, reused: true };
  if (prev && typeof prev.uninstall === 'function') prev.uninstall();

  let dead = false, speed = 1, scale = 1, autoOn = false, hlSeq = 0, coSeq = 0, queued = false;
  let x = innerWidth * 0.6, y = innerHeight * 0.6;
  const slots = { cap: null, key: null };
  const items = new Map(); // id -> { kind, nodes, update, stop }: highlights and circles
  const ivals = new Set();
  const timers = new Map(), frames = new Map(); // handle -> reject fn (or undefined), so uninstall can settle waiters
  const gone = () => new Error('demo-cursor: uninstalled');

  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const ease = (t) => 0.5 - Math.cos(t * Math.PI) / 2;
  const after = (ms, fn, rej) => {
    const h = setTimeout(() => { timers.delete(h); fn(); }, ms);
    timers.set(h, rej);
    return h;
  };
  const clear = (h) => { clearTimeout(h); timers.delete(h); };
  const wait = (ms) => new Promise((res, rej) => after(ms, res, rej));
  // Event log for trim.py sound (see the header): epoch ms of the frame each change is painted in.
  const epochMs = (ts) => Math.round((performance.timeOrigin + ts) * 10) / 10;
  const eventLog = () => {
    let ev = window.__demoEvents;
    if (!ev || typeof ev !== 'object' || !Array.isArray(ev.events)) {
      ev = null;
      try { ev = JSON.parse(sessionStorage.getItem('__demoEvents') || 'null'); } catch (_) { ev = null; }
      if (!ev || typeof ev !== 'object' || !Array.isArray(ev.events)) ev = { clock: 'epoch_ms', sync: null, events: [] };
      window.__demoEvents = ev;
    }
    return ev;
  };
  const saveLog = (ev) => { try { sessionStorage.setItem('__demoEvents', JSON.stringify(ev)); } catch (_) { /* storage blocked */ } };
  const logEvent = (kind, ts, extra) => { const ev = eventLog(); ev.events.push({ t_ms: epochMs(ts), kind, ...extra }); saveLog(ev); };
  const raf = (fn, rej) => {
    const h = requestAnimationFrame((ts) => { frames.delete(h); fn(ts); });
    frames.set(h, rej);
  };
  const nextFrame = () => new Promise((res, rej) => raf(res, rej));
  // Runs step(t) with t in 0..1 from elapsed wall time, so speed does not depend on the frame rate.
  const run = (ms, step) => new Promise((res, rej) => {
    const t0 = performance.now();
    const tick = () => {
      const t = ms > 0 ? Math.min(1, (performance.now() - t0) / ms) : 1;
      step(t);
      if (t >= 1) res(); else raf(tick, rej);
    };
    tick();
  });
  // Web Animations API; where it is missing the element just jumps to the last keyframe.
  const anim = (el, keyframes, opts) => {
    if (typeof el.animate === 'function') {
      try { return el.animate(keyframes, opts); } catch (_) { /* fall through to the static end state */ }
    }
    const { offset, ...css } = keyframes[keyframes.length - 1];
    Object.assign(el.style, css);
    return null;
  };

  const mk = (cls, tag = 'div') => {
    const el = document.createElement(tag);
    el.className = cls;
    el.setAttribute('data-demo-cursor', '');
    el.style.pointerEvents = 'none';
    return el;
  };
  // Built with createElementNS, not innerHTML, so pages that enforce Trusted Types do not block it.
  const svgEl = (tag, attrs = {}) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    return el;
  };

  const style = mk('', 'style');
  style.removeAttribute('class');
  /*
   * Adapted from HyperFrames (https://github.com/heygen-com/hyperframes) registry/components/caption-pill-karaoke,
   * Copyright 2026 HeyGen, Inc., Apache License 2.0. Changes: the .demo-pill look (background #e7e5e7, text #1C1E1D,
   * radius 22px, shadow 0 2px 8px rgba(0,0,0,.12), bold) and the .demo-kw colours (#A6A6A6 to #1C1E1D over 100 ms)
   * are taken from .caption-pill and the COLOR_* constants; the 1920px stage, Poppins and GSAP are replaced by a
   * viewport-relative clamp() size, a system-ui font stack (Hungarian ő and ű render) and a CSS colour transition.
   */
  style.textContent = `
[data-demo-cursor]{pointer-events:none}
.demo-cursor{position:fixed;left:0;top:0;width:${SIZE}px;height:${SIZE}px;z-index:2147483000;transition:none;transform-origin:${TIP_X}px ${TIP_Y}px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))}
.demo-cursor svg{display:block}
.demo-ripple{position:fixed;z-index:2147482999;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #fff;background:rgba(37,99,235,.22);box-shadow:0 0 0 3px rgba(37,99,235,.95),inset 0 0 0 3px rgba(37,99,235,.95);box-sizing:border-box;animation:demo-ripple ${RIPPLE_MS}ms ease-out forwards}
@keyframes demo-ripple{from{transform:scale(.3);opacity:1}to{transform:scale(1.5);opacity:0}}
.demo-toast{position:fixed;left:50%;bottom:32px;transform:translateX(-50%);width:max-content;max-width:80vw;background:#111c;color:#fff;font:18px/1.4 system-ui;padding:10px 18px;border-radius:10px;z-index:2147483001;transition:opacity ${FADE_MS}ms}
.demo-pill{position:fixed;left:50%;bottom:clamp(20px,5vh,56px);transform:translateX(-50%);width:max-content;max-width:80vw;box-sizing:border-box;background:#e7e5e7;color:#1C1E1D;border-radius:22px;padding:.6em 1.6em;box-shadow:0 2px 8px rgba(0,0,0,.12);font:700 clamp(18px,2.2vw,34px)/1.25 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;text-align:center;z-index:2147483001;transition:opacity ${FADE_MS}ms}
.demo-kw{color:${KARAOKE_OFF};transition:color ${KARAOKE_FADE_MS}ms linear}
.demo-kw.on{color:${KARAOKE_ON}}
.demo-toast .demo-kw.on{color:#fff}
.demo-keys{position:fixed;z-index:2147483001;display:flex;align-items:center;gap:.36em;font:700 clamp(18px,1.6vw,30px)/1 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;white-space:nowrap;transition:opacity ${FADE_MS}ms;transform-origin:left top}
.demo-cap{position:relative;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-width:1.9em;height:1.9em;padding:0 .55em;color:#1C1E1D;background:linear-gradient(180deg,#ffffff 0%,#eceae4 100%);border:1px solid rgba(0,0,0,.18);border-radius:.32em;box-shadow:0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff}
.demo-cap-ring{position:absolute;left:50%;top:50%;width:100%;height:100%;box-sizing:border-box;border:2px solid rgba(37,99,235,.95);border-radius:.4em;transform:translate(-50%,-50%) scale(1);opacity:0;pointer-events:none}
.demo-hl{position:fixed;z-index:2147482990;pointer-events:none}
.demo-callout{position:fixed;width:0;height:0;z-index:2147482998;pointer-events:none}
.demo-co-boil{position:absolute;left:0;top:0;width:0;height:0}
.demo-callout svg{position:absolute;left:0;top:0;display:block;overflow:visible;filter:drop-shadow(0 1px 2px rgba(0,0,0,.35))}
.demo-co-label{position:absolute;white-space:nowrap;font:700 clamp(28px,2.4vw,40px)/1.1 'Caveat','Segoe Print','Bradley Hand','Comic Sans MS',cursive,system-ui;background:rgba(17,17,17,.78);padding:.04em .32em .1em;border-radius:8px;text-shadow:0 1px 3px rgba(0,0,0,.6),0 0 12px rgba(0,0,0,.4)}`;

  const cursor = mk('demo-cursor');
  const svg = svgEl('svg', { viewBox: '0 0 24 24', width: SIZE, height: SIZE });
  // Both drawings share the (4, 2) tip: style changes leave placement and press scaling untouched.
  const cursorStyles = {
    mac: { d: 'M4 2L4 19L8.6 14.7L12 22L15 20.6L11.5 13.4L18 13.4Z', fill: '#000', stroke: '#fff', 'stroke-width': '1.2' },
    current: { d: 'M4 2l16 9-7 2-3 7z', fill: '#fff', stroke: '#111', 'stroke-width': '1.4' },
  };
  const cursorPath = svgEl('path', { ...cursorStyles.mac, 'stroke-linejoin': 'round' });
  svg.appendChild(cursorPath);
  cursor.appendChild(svg);

  const place = (nx, ny) => {
    x = nx; y = ny;
    cursor.style.transform = `translate(${x - TIP_X}px,${y - TIP_Y}px) scale(${scale})`;
  };
  // Re-attaches any overlay node the page removed; every API call starts here.
  const ensure = () => {
    if (dead) throw gone();
    const root = document.documentElement;
    const nodes = [style, cursor, slots.cap && slots.cap.el, slots.key && slots.key.el];
    for (const it of items.values()) nodes.push(...it.nodes);
    for (const n of nodes) if (n && n.parentNode !== root) root.appendChild(n);
  };

  // One caption and one key badge at a time: put() replaces, drop() removes (optionally fading out).
  const drop = (name, fade) => {
    const s = slots[name];
    if (!s) return;
    slots[name] = null;
    clear(s.h);
    if (fade) { s.el.style.opacity = '0'; after(FADE_MS, () => s.el.remove()); } else s.el.remove();
  };
  const put = (name, el, ms) => {
    drop(name, false);
    slots[name] = { el, h: ms == null ? undefined : after(ms, () => drop(name, true)) };
    document.documentElement.appendChild(el);
  };

  const toEl = (t) => {
    if (typeof t === 'string') {
      const el = document.querySelector(t);
      if (!el) throw new Error(`demo-cursor: no element matches selector ${JSON.stringify(t)}`);
      return el;
    }
    if (t instanceof Element) return t;
    throw new TypeError('demo-cursor: target must be a CSS selector, an Element or [x, y]');
  };
  const outside = (r) => r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth;
  const rectKey = (r) => [r.left, r.top, r.width, r.height].join();
  // Scrolls an element that is entirely outside the viewport into view and waits until it stops moving.
  const reveal = async (el, opts) => {
    if (opts.scroll === false || !outside(el.getBoundingClientRect())) return;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    let key = rectKey(el.getBoundingClientRect()), still = 0;
    const t0 = performance.now();
    while (still < 3 && performance.now() - t0 < 1500) {
      await nextFrame();
      const k = rectKey(el.getBoundingClientRect());
      still = k === key ? still + 1 : 0;
      key = k;
    }
  };
  const pointOf = async (target, opts) => {
    if (Array.isArray(target)) {
      if (target.length !== 2 || !target.every(Number.isFinite)) throw new TypeError('demo-cursor: coordinates must be [x, y] numbers');
      return target;
    }
    const el = toEl(target);
    await reveal(el, opts);
    const r = el.getBoundingClientRect(), [fx, fy] = opts.at || [0.5, 0.5];
    return [r.left + r.width * fx, r.top + r.height * fy];
  };

  const moveTo = async (target, opts = {}) => {
    ensure();
    const [tx, ty] = await pointOf(target, opts);
    const x0 = x, y0 = y;
    const dist = Math.hypot(tx - x0, ty - y0);
    const ms = opts.ms ?? clamp(MOVE_BASE_MS + dist * MOVE_PER_PX_MS, MOVE_MIN_MS, MOVE_MAX_MS) / speed;
    await run(ms, (t) => { const e = ease(t); place(x0 + (tx - x0) * e, y0 + (ty - y0) * e); });
    logEvent('arrive', performance.now()); // run() ends inside the rAF tick that painted the last glide frame
  };

  const fire = (type, el, px, py) => {
    const init = { bubbles: true, cancelable: true, composed: true, clientX: px, clientY: py, button: 0 };
    el.dispatchEvent(type.startsWith('pointer')
      ? new PointerEvent(type, { ...init, pointerType: 'mouse', isPrimary: true })
      : new MouseEvent(type, init));
  };
  const under = (px, py) => document.elementFromPoint(px, py) || document.documentElement;

  const ripple = (px, py) => {
    const rip = mk('demo-ripple');
    rip.style.left = px + 'px';
    rip.style.top = py + 'px';
    document.documentElement.appendChild(rip);
    // The ripple is painted in the next frame: that is when the click sound plays. Its centre and the viewport
    // size let trim.py sound find the ripple in the video and put the sound on its first frame.
    const root = document.documentElement;
    const at = { x: Math.round(px), y: Math.round(py), vw: root.clientWidth, vh: root.clientHeight };
    raf((ts) => logEvent('click', ts, at));
    after(RIPPLE_MS + 50, () => rip.remove());
  };
  // The 150 ms press scale of the cursor.
  const press = () => run(CLICK_MS, (t) => {
    scale = 1 - (1 - CLICK_SCALE) * Math.sin(t * Math.PI);
    place(x, y);
  });

  /*
   * click(target, { ms, at, scroll, noEvent, after }): moveTo, a CLICK_DWELL_MS rest, ripple, press, then (unless noEvent) the synthetic
   * event sequence pointerdown, mousedown, pointerup, mouseup, click on the element under the tip, then waits
   * `after` ms (default 250). Synthetic events are untrusted, so they never trigger the real-input listener.
   * While autoInput is on, click() with noEvent: true draws NO ripple: it is meant to be followed by the trusted MCP
   * click, whose pointerdown draws the ripple, so one physical click never shows two ripples. With autoInput off,
   * click() always draws its own ripple, exactly as in 1.2.0.
   * The rest is the hold a moveTo plus a separate MCP click shows once trim.py has cut it (CLICK_LEAD 0.15 s
   * plus CLICK_TAIL 0.03 s), and it gives trim.py sound still frames right before the ripple, so its click snap
   * finds the ripple rather than the cursor's last glide frames. No rest when no ripple is drawn here.
   */
  const click = async (target, opts = {}) => {
    await moveTo(target, opts);
    ensure();
    if (!(opts.noEvent === true && autoOn)) {
      await wait(CLICK_DWELL_MS);
      ripple(x, y);
    }
    await press();
    if (opts.noEvent !== true) {
      const el = under(x, y);
      for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) fire(type, el, x, y);
    }
    await wait(opts.after ?? 250);
  };

  // Finds the first occurrence of `text` in the concatenated text nodes under `root`; throws if there is none.
  const locate = (root, text, where) => {
    const nodes = [];
    let full = '';
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n; (n = tw.nextNode());) { nodes.push({ n, s: full.length }); full += n.data; }
    const i0 = full.indexOf(text);
    if (i0 < 0) throw new Error(`demo-cursor: text ${JSON.stringify(text)} not found in ${where}`);
    // Character index in the concatenated text -> [text node, offset]; end = boundary after a character.
    const loc = (i, end) => {
      for (const { n, s } of nodes) if (end ? i > s && i <= s + n.length : i >= s && i < s + n.length) return [n, i - s];
    };
    return { nodes, i0, len: text.length, loc };
  };

  const selectText = async (opts = {}) => {
    ensure();
    if (opts.within == null) throw new Error('demo-cursor: selectText needs opts.within');
    if (typeof opts.text !== 'string' || !opts.text) throw new Error('demo-cursor: selectText needs a non-empty opts.text');
    const { i0, len, loc } = locate(toEl(opts.within), opts.text, typeof opts.within === 'string' ? opts.within : 'the given element');
    const charRect = (i) => {
      const [n, o] = loc(i), r = document.createRange();
      r.setStart(n, o);
      r.setEnd(n, o + 1);
      const b = r.getBoundingClientRect();
      return b.width || b.height ? b : null; // collapsed whitespace has no box
    };
    let first = null;
    for (let i = i0; i < i0 + len && !first; i++) first = charRect(i);
    if (!first) throw new Error('demo-cursor: the text has no visible box');
    await reveal(loc(i0)[0].parentElement, opts);
    const start = charRect(i0) || first;
    const sx = start.left, sy = start.top + start.height / 2;
    await moveTo([sx, sy], opts);
    const events = opts.noEvent !== true;
    if (events) { const el = under(sx, sy); fire('pointerdown', el, sx, sy); fire('mousedown', el, sx, sy); }
    const [sn, so] = loc(i0);
    const sel = getSelection();
    const ms = opts.ms ?? clamp(SELECT_BASE_MS + len * SELECT_PER_CHAR_MS, SELECT_MIN_MS, SELECT_MAX_MS) / speed;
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
      for (let j = i0 + k - 1; j >= i0 && !last; j--) last = charRect(j);
      if (last) place(last.right, last.top + last.height / 2);
    });
    if (events) { const el = under(x, y); fire('pointerup', el, x, y); fire('mouseup', el, x, y); }
    return sel.toString();
  };

  /*
   * caption(text, { ms, style, karaoke, msPerWord }): one caption at a time, bottom centre. style 'pill' (default) is
   * the light rounded pill, 'dark' is the 1.2.0 look. karaoke: true colours the words one after another (grey to
   * dark in 'pill', grey to white in 'dark'), msPerWord ms each (default 280 ms, a reading pace); the promise then
   * resolves after the last word. Without karaoke it resolves once the caption has faded in. The caption stays
   * until replaced or caption(null), unless `ms` is given.
   */
  const caption = async (text, opts = {}) => {
    ensure();
    if (text == null) { drop('cap', true); return wait(FADE_MS); }
    const st = opts.style ?? 'pill';
    if (st !== 'pill' && st !== 'dark') throw new Error(`demo-cursor: caption style must be 'pill' or 'dark', got ${JSON.stringify(st)}`);
    const el = mk(st === 'dark' ? 'demo-toast' : 'demo-pill');
    const spans = [];
    if (opts.karaoke === true) {
      String(text).split(/\s+/).filter(Boolean).forEach((word, i) => {
        const s = document.createElement('span');
        s.className = 'demo-kw';
        s.textContent = word;
        if (i) el.appendChild(document.createTextNode(' '));
        el.appendChild(s);
        spans.push(s);
      });
    }
    if (!spans.length) el.textContent = String(text);
    el.style.opacity = '0';
    put('cap', el, opts.ms);
    void el.offsetWidth; // commit opacity 0 so the fade-in transitions
    el.style.opacity = '1';
    await wait(FADE_MS);
    const per = opts.msPerWord ?? KARAOKE_WORD_MS / speed;
    for (const s of spans) {
      if (!slots.cap || slots.cap.el !== el) return; // replaced or removed meanwhile
      s.classList.add('on');
      await wait(per);
    }
  };

  // Badge for `label`: near the focused element (real key input) or near the cursor (key()).
  // Key badge motion adapted from HyperFrames (https://github.com/heygen-com/hyperframes), Apache-2.0, registry
  // components spring-pop (the group's entrance) and press-ripple (each cap's press and its two rings).
  const showKey = (label, ms, nearFocus) => {
    const group = mk('demo-keys');
    const caps = String(label).split(' ').filter(Boolean).map((part) => {
      const cap = mk('demo-cap', 'span');
      cap.textContent = part;
      const rings = [mk('demo-cap-ring', 'span'), mk('demo-cap-ring', 'span')];
      for (const r of rings) cap.appendChild(r);
      group.appendChild(cap);
      return { cap, rings };
    });
    let left = x + 22, top = y + 30;
    const f = nearFocus ? document.activeElement : null;
    if (f && f !== document.body && f !== document.documentElement && typeof f.getBoundingClientRect === 'function') {
      const r = f.getBoundingClientRect();
      if (r.width || r.height) { left = r.left; top = r.bottom + KEY_GAP_PX; }
    }
    group.style.left = left + 'px';
    group.style.top = top + 'px';
    put('key', group, ms);
    { // left-aligned, clamped into the viewport
      const w = group.offsetWidth, h = group.offsetHeight;
      group.style.left = clamp(left, 4, innerWidth - w - 4) + 'px';
      group.style.top = clamp(top, 4, innerHeight - h - 4) + 'px';
    }
    const REST = '0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff';
    const DOWN = '0 .06em 0 #b9b5aa,0 .2em .5em rgba(0,0,0,.22),inset 0 1px 0 #fff';
    // 'backwards', not 'both': a held end keyframe would override drop()'s inline opacity 0, so the badge could not fade out
    anim(group, [{ opacity: 0, transform: 'scale(.6)' }, { opacity: 1, transform: 'scale(1.08)', offset: .62 }, { opacity: 1, transform: 'scale(1)' }], { duration: KEY_POP_MS, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards' });
    let keySoundAt = 0;
    caps.forEach(({ cap, rings }, i) => {
      const delay = KEY_POP_MS * .5 + i * KEY_STAGGER_MS;
      anim(cap, [{ transform: 'translateY(0)', boxShadow: REST }, { transform: 'translateY(.16em)', boxShadow: DOWN, offset: .45 }, { transform: 'translateY(0)', boxShadow: REST }], { duration: KEY_PRESS_MS, delay, easing: 'ease-out', fill: 'both' });
      const ringDelay = delay + KEY_PRESS_MS * .45;
      rings.forEach((ring, k) => {
        anim(ring, [{ opacity: .95, transform: 'translate(-50%,-50%) scale(1)' }, { opacity: 0, transform: 'translate(-50%,-50%) scale(' + (k === 0 ? 1.55 : 1.9) + ')' }], { duration: KEY_RING_MS, delay: ringDelay + k * 90, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' });
      });
      if (i === caps.length - 1) keySoundAt = ringDelay; // the key itself, not its modifiers
    });
    if (caps.length) after(Math.round(keySoundAt), () => raf((ts) => logEvent('key', ts, { line: 'solution' })));
  };
  const key = async (label, opts = {}) => {
    ensure();
    showKey(label, opts.ms ?? KEY_MS, false);
    await wait(KEY_POP_MS);
  };

  // Layout tracking: scroll (any scroller, capture) and resize re-read the geometry of every highlight and circle
  // once per animation frame.
  const schedule = () => {
    if (queued || dead || !items.size) return;
    queued = true;
    raf(() => {
      queued = false;
      for (const it of items.values()) { try { it.update(); } catch (_) { /* a broken item must not stop the others */ } }
    });
  };
  // Elements from `el` upwards that clip their content (overflow other than visible), so a band or circle whose
  // target scrolled out of an inner scroller does not float outside it.
  const clipChain = (el) => {
    const list = [], html = document.documentElement;
    const viewportScrolls = getComputedStyle(html).overflowX !== 'visible' || getComputedStyle(html).overflowY !== 'visible';
    for (; el && el !== html; el = el.parentElement) {
      if (el === document.body && !viewportScrolls) continue; // body overflow is propagated to the viewport
      const cs = getComputedStyle(el);
      if ((cs.overflowX !== 'visible' || cs.overflowY !== 'visible') && cs.display !== 'inline' && cs.display !== 'contents') list.push(el);
    }
    return list;
  };
  const clipRect = (list) => {
    let l = 0, t = 0, r = innerWidth, b = innerHeight;
    for (const el of list) {
      const q = el.getBoundingClientRect();
      l = Math.max(l, q.left + el.clientLeft);
      t = Math.max(t, q.top + el.clientTop);
      r = Math.min(r, q.left + el.clientLeft + el.clientWidth);
      b = Math.min(b, q.top + el.clientTop + el.clientHeight);
    }
    return { l, t, r, b };
  };
  const addItem = (id, kind, nodes, update, stop) => {
    items.set(id, { kind, nodes, update, stop });
    for (const n of nodes) if (n.parentNode !== document.documentElement) document.documentElement.appendChild(n); // newBand and circle append before measuring
  };
  const removeItem = (id, kind) => {
    const it = items.get(id);
    if (!it || (kind && it.kind !== kind)) return false;
    items.delete(id);
    it.stop();
    for (const n of it.nodes) n.remove();
    return true;
  };
  const removeKind = (kind) => {
    for (const [id, it] of [...items]) if (it.kind === kind) removeItem(id, kind);
  };

  // Relative luminance of the background behind `node`: the computed background-color layers are composited from
  // the nearest ancestor outwards until opaque, over white (the default canvas). Gradients and images are ignored.
  const parseColor = (s) => {
    if (/^rgba?\(/i.test(s)) {
      const n = s.match(/-?\d*\.?\d+/g);
      if (n && n.length >= 3) return [+n[0], +n[1], +n[2], n.length > 3 ? +n[3] : 1];
    }
    try { // colour spaces the rgb() parse does not know (oklch, color-mix, ...): let a canvas convert it
      const ctx = document.createElement('canvas').getContext('2d');
      ctx.fillStyle = s;
      ctx.fillRect(0, 0, 1, 1);
      const d = ctx.getImageData(0, 0, 1, 1).data;
      return [d[0], d[1], d[2], d[3] / 255];
    } catch (_) { return null; }
  };
  const backdrop = (node) => {
    let r = 0, g = 0, b = 0, a = 0;
    for (let el = node && node.nodeType === 1 ? node : node && node.parentElement; el && a < 0.99; el = el.parentElement) {
      const c = parseColor(getComputedStyle(el).backgroundColor);
      if (!c || !(c[3] > 0)) continue;
      const w = (1 - a) * c[3];
      r += c[0] * w; g += c[1] * w; b += c[2] * w; a += w;
    }
    const rest = 1 - a;
    return [r + 255 * rest, g + 255 * rest, b + 255 * rest];
  };
  const luminance = ([r, g, b]) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };

  /*
   * Adapted from HyperFrames (https://github.com/heygen-com/hyperframes) registry/components/inline-highlight,
   * Copyright 2026 HeyGen, Inc., Apache License 2.0. Changes: the ::after marker band (height 0.38 of the text,
   * #fff06a, scaleX 0 to 1 from the left, 550 ms ease-out, 120 ms stagger) becomes one fixed-position band per line
   * rect of the matched text, animated with the Web Animations API instead of GSAP, with a multiply or screen blend
   * chosen from the background luminance, and re-positioned on scroll and resize.
   *
   * highlight(within, text, { color, height, origin, ms, blend }): marks the first occurrence of `text` inside
   * `within` (selector or Element, across inline elements) like a marker pen. The page DOM and the selection are not
   * touched. height is a fraction of the line height (default 0.38), origin 'left' (default), 'right', 'center' or a
   * CSS transform-origin, ms the draw time of one band (default 550), blend a mix-blend-mode. Light backgrounds get
   * #fff06a with multiply, dark ones rgba(255,240,106,0.85) with screen; color and blend override either. Resolves
   * with the highlight id once drawn; remove it with clearHighlight(id) or clearHighlights().
   */
  const highlight = async (within, text, opts = {}) => {
    ensure();
    if (within == null) throw new Error('demo-cursor: highlight needs a `within` selector or Element');
    if (typeof text !== 'string' || !text) throw new Error('demo-cursor: highlight needs a non-empty text');
    const { nodes, i0, len, loc } = locate(toEl(within), text, typeof within === 'string' ? within : 'the given element');
    // One Range per text node of the match: Range.getClientRects() of a range spanning several elements also
    // returns the border boxes of the whole elements inside it, which would double the bands.
    const parts = [];
    for (const { n, s } of nodes) {
      const a = Math.max(i0, s), z = Math.min(i0 + len, s + n.length);
      if (z <= a) continue;
      const r = document.createRange();
      r.setStart(n, a - s);
      r.setEnd(n, z - s);
      parts.push(r);
    }
    const startNode = loc(i0)[0];
    const dark = luminance(backdrop(startNode)) < DARK_LUMA;
    const color = opts.color ?? (dark ? 'rgba(255,240,106,0.85)' : '#fff06a');
    const blend = opts.blend ?? (dark ? 'screen' : 'multiply');
    const frac = typeof opts.height === 'number' && opts.height > 0 ? opts.height : HL_HEIGHT;
    const origin = { left: 'left center', right: 'right center', center: 'center' }[opts.origin] || (typeof opts.origin === 'string' ? opts.origin : 'left center');
    const chain = clipChain(startNode.parentElement);
    const bands = [];

    const lines = () => {
      const rects = [];
      for (const r of parts) for (const q of r.getClientRects()) if (q.width > 0.5 && q.height > 0.5) rects.push(q);
      rects.sort((p, q) => p.top - q.top || p.left - q.left);
      const out = [];
      for (const q of rects) {
        const ln = out.find((l) => Math.min(l.bottom, q.bottom) - Math.max(l.top, q.top) >= 0.5 * Math.min(l.bottom - l.top, q.height)
          && q.left <= l.right + HL_MERGE_GAP_PX && q.right >= l.left - HL_MERGE_GAP_PX);
        if (ln) {
          ln.left = Math.min(ln.left, q.left); ln.top = Math.min(ln.top, q.top);
          ln.right = Math.max(ln.right, q.right); ln.bottom = Math.max(ln.bottom, q.bottom);
        } else out.push({ left: q.left, top: q.top, right: q.right, bottom: q.bottom });
      }
      return out;
    };
    const newBand = () => {
      const b = mk('demo-hl');
      b.style.background = color;
      b.style.mixBlendMode = blend;
      b.style.transformOrigin = origin;
      bands.push(b);
      document.documentElement.appendChild(b);
      return b;
    };
    // Positions one band per line (clipped by the scroll containers around the text), hides the unused ones.
    const layout = () => {
      const ls = lines(), c = clipRect(chain);
      ls.forEach((l, i) => {
        const h = (l.bottom - l.top) * frac;
        const left = Math.max(l.left, c.l), right = Math.min(l.right, c.r);
        const top = Math.max(l.bottom - h, c.t), bottom = Math.min(l.bottom, c.b);
        const b = bands[i] || newBand();
        if (right <= left || bottom <= top) { b.style.display = 'none'; return; }
        b.style.display = '';
        b.style.left = left + 'px';
        b.style.top = top + 'px';
        b.style.width = right - left + 'px';
        b.style.height = bottom - top + 'px';
      });
      for (let i = ls.length; i < bands.length; i++) bands[i].style.display = 'none';
      return ls.length;
    };

    const id = 'h' + (++hlSeq);
    const n = layout();
    if (!n) throw new Error('demo-cursor: the text has no visible box');
    const dur = opts.ms ?? HL_MS / speed, gap = HL_STAGGER_MS / speed;
    const drawn = [];
    bands.forEach((b, i) => {
      b.style.transform = 'scaleX(0)';
      const a = anim(b, [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: dur, delay: i * gap, easing: 'ease-out', fill: 'both' });
      if (a && a.finished) drawn.push(a.finished.catch(() => {}));
    });
    addItem(id, 'h', bands, layout, () => {});
    // The timer keeps the reject-on-uninstall behaviour; the finished promises make sure the last band is fully drawn.
    await Promise.all([wait(dur + (n - 1) * gap), ...drawn]);
    return id;
  };

  /*
   * Adapted from HyperFrames (https://github.com/heygen-com/hyperframes) registry/components/hw-callout-circle,
   * Copyright 2026 HeyGen, Inc., Apache License 2.0. Changes: window.hwHash and window.hwWobbleEllipse are ported
   * unchanged in behaviour (renamed hash and wobbleEllipse, no window globals).
   */
  const hash = (n, seed) => {
    const v = Math.sin(n * 127.1 + (seed || 1) * 311.7) * 43758.5453;
    return (v - Math.floor(v)) * 2 - 1;
  };
  const wobbleEllipse = (cx, cy, rx, ry, seed, wobblePct) => {
    wobblePct = wobblePct === undefined ? 3 : wobblePct;
    const N = 14, pts = [];
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2;
      const wr = 1 + hash(i * 13 + 5, seed) * (wobblePct / 100);
      pts.push([cx + Math.cos(a) * rx * wr, cy + Math.sin(a) * ry * wr]);
    }
    const mx = (pts[0][0] + pts[N - 1][0]) / 2, my = (pts[0][1] + pts[N - 1][1]) / 2;
    let d = 'M' + mx.toFixed(1) + ' ' + my.toFixed(1);
    for (let j = 0; j < N; j++) {
      const p = pts[j], q = pts[(j + 1) % N];
      d += ' Q' + p[0].toFixed(1) + ' ' + p[1].toFixed(1) + ' ' + ((p[0] + q[0]) / 2).toFixed(1) + ' ' + ((p[1] + q[1]) / 2).toFixed(1);
    }
    return d;
  };

  /*
   * Adapted from HyperFrames (https://github.com/heygen-com/hyperframes) registry/components/hw-callout-circle,
   * Copyright 2026 HeyGen, Inc., Apache License 2.0. Changes: the wobbled ellipse outline, the curved connector
   * (start point, sweep and end offsets of hwCalloutBuild), the draw-on order outline then connector then label pop,
   * the 700 ms ease-in-out draw and the 'calm' boil (1.6 px, 0.5 deg, every 100 ms, seeded hash) are kept; GSAP, the
   * scribble fill, the stroke matrix, the spring squash and the bundled Caveat subset are dropped, the draw-on and
   * the label pop use the Web Animations API, and the callout follows its target on scroll and resize.
   *
   * circle(target, { label, labelAt, seed, pad, color, ms, boil }): draws a hand-drawn ellipse around the bounding
   * rect of `target` (selector or Element) plus `pad` px (default 14), in `color` (default #ffb020, width 5, round
   * caps). ms is the draw-on time of the ellipse (default 700, ease-in-out). label adds a handwriting label on a short
   * curved connector, labelAt 'right' (default), 'left' or 'below'. boil: true jitters the callout every 100 ms.
   * seed defaults to a counter, so two callouts differ. Resolves with the circle id once drawn; remove it with
   * clearCircle(id) or clearCircles().
   * Fonts: the overlay ships none. The label uses 'Caveat', 'Segoe Print', 'Bradley Hand', 'Comic Sans MS', cursive,
   * system-ui. HyperFrames' bundled Caveat subset has no ő or ű, so a Hungarian label falls back to whatever the
   * system offers for those two letters.
   */
  const circle = async (target, opts = {}) => {
    ensure();
    const el = toEl(target);
    const id = 'c' + (++coSeq);
    const seed = opts.seed ?? coSeq;
    const pad = typeof opts.pad === 'number' ? opts.pad : CIRCLE_PAD;
    const color = opts.color ?? '#ffb020';
    const text = opts.label == null || opts.label === '' ? null : String(opts.label);
    let at = opts.labelAt ?? 'right';
    if (at !== 'left' && at !== 'right' && at !== 'below') {
      console.warn(`demo-cursor: unknown labelAt ${JSON.stringify(at)}, using "right"`);
      at = 'right';
    }
    const root = mk('demo-callout'), boil = mk('demo-co-boil'), sv = svgEl('svg', { width: 1, height: 1 });
    const stroke = { fill: 'none', stroke: color, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
    const outline = svgEl('path', { ...stroke, 'stroke-width': CIRCLE_W });
    const conn = text ? svgEl('path', { ...stroke, 'stroke-width': CONN_W }) : null;
    sv.appendChild(outline);
    if (conn) sv.appendChild(conn);
    boil.appendChild(sv);
    let label = null;
    if (text) {
      label = document.createElement('div');
      label.className = 'demo-co-label';
      label.style.color = color;
      label.textContent = text;
      boil.appendChild(label);
    }
    root.appendChild(boil);

    let w0 = 0, h0 = 0, tip = [0, 0];
    // Ellipse through the corners of the target rect plus pad, then the connector and the label position.
    const build = (w, h) => {
      w0 = w; h0 = h;
      // Through the corners of the rect plus pad, clamped so the wobbled outline (up to +4 %) and its stroke stay in
      // the viewport, but never tighter than the rect plus pad/2. Measured when the callout is built.
      const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const roomX = (Math.min(cx, innerWidth - cx) - CIRCLE_W) / 1.04, roomY = (Math.min(cy, innerHeight - cy) - CIRCLE_W) / 1.04;
      const rx = Math.max(w / 2 + pad / 2, Math.min((w / 2 + pad) * Math.SQRT2, roomX));
      const ry = Math.max(h / 2 + pad / 2, Math.min((h / 2 + pad) * Math.SQRT2, roomY));
      outline.setAttribute('d', wobbleEllipse(0, 0, rx, ry, seed, 4));
      if (!conn) return;
      const sx = at === 'below' ? 0 : (at === 'left' ? -1 : 1) * rx * Math.sqrt(1 - 0.35 * 0.35);
      const sy = at === 'below' ? ry : ry * 0.35;
      const ex = at === 'left' ? sx - 70 : at === 'below' ? sx + 40 : sx + 70, ey = sy + 55;
      conn.setAttribute('d', `M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${((sx + ex) / 2 + hash(21, seed) * 14).toFixed(1)} ${(sy + 46).toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`);
      const lw = label.offsetWidth, lh = label.offsetHeight;
      const lx = at === 'left' ? ex - 12 - lw : at === 'below' ? ex - lw / 2 : ex + 12;
      const ly = at === 'below' ? ey + 4 : ey - lh / 2;
      label.style.left = lx + 'px';
      label.style.top = ly + 'px';
      tip = [ex - lx, ey - ly]; // the label pops out of the connector tip
    };
    const where = () => {
      const r = el.getBoundingClientRect();
      root.style.left = r.left + r.width / 2 + 'px';
      root.style.top = r.top + r.height / 2 + 'px';
      return r;
    };

    document.documentElement.appendChild(root); // in the document before measuring path length and label size
    const r0 = where();
    build(r0.width, r0.height);

    const dur = opts.ms ?? CIRCLE_MS / speed, popMs = POP_MS / speed;
    const tConn = dur * 0.85, dConn = dur * 0.5, tPop = tConn + dConn * 0.85;
    const anims = [];
    // Draw-on by stroke-dashoffset; the extra opacity step keeps the round-cap dot of an unstarted dash hidden.
    const drawOn = (path, delay, ms) => {
      const len = typeof path.getTotalLength === 'function' ? path.getTotalLength() : 0;
      if (!(len > 0)) return;
      path.setAttribute('stroke-dasharray', `${len} ${len}`);
      const a = anim(path, [
        { strokeDashoffset: len, opacity: 0 },
        { strokeDashoffset: len, opacity: 1, offset: 0.02 },
        { strokeDashoffset: 0, opacity: 1 },
      ], { duration: ms, delay, easing: 'ease-in-out', fill: 'both' });
      if (a) anims.push(a);
    };
    drawOn(outline, 0, dur);
    if (conn) drawOn(conn, tConn, dConn);
    if (label) {
      label.style.transformOrigin = `${tip[0]}px ${tip[1]}px`;
      const a = anim(label, [{ transform: 'scale(0.6)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }], { duration: popMs, delay: tPop, easing: 'ease-out', fill: 'both' });
      if (a) anims.push(a);
    }
    const total = label ? tPop + popMs : dur;
    let done = false;
    after(total + 50, () => { // settle: drop the animations and the dash, so a later resize can redraw the path
      for (const a of anims) { try { a.cancel(); } catch (_) { /* already gone */ } }
      outline.removeAttribute('stroke-dasharray');
      if (conn) conn.removeAttribute('stroke-dasharray');
      done = true;
    });

    let boilTimer = null;
    if (opts.boil === true) {
      let step = 0;
      boilTimer = setInterval(() => {
        step++;
        boil.style.transform = `translate(${(hash(step * 3, seed) * BOIL_AMP).toFixed(2)}px,${(hash(step * 3 + 1, seed) * BOIL_AMP).toFixed(2)}px) rotate(${(hash(step * 3 + 2, seed) * BOIL_ROT).toFixed(2)}deg)`;
      }, BOIL_MS);
      ivals.add(boilTimer);
    }

    const chain = clipChain(el.parentElement);
    const update = () => {
      if (!el.isConnected) { root.style.visibility = 'hidden'; return; }
      const r = where(), c = clipRect(chain);
      const visible = r.right > c.l && r.left < c.r && r.bottom > c.t && r.top < c.b;
      root.style.visibility = visible ? '' : 'hidden';
      if (visible) {
        const o = root.getBoundingClientRect(); // a 0x0 box at the root's origin
        root.style.clipPath = chain.length ? `inset(${c.t - o.top}px ${o.left - c.r}px ${o.top - c.b}px ${c.l - o.left}px)` : '';
      }
      if (done && (Math.abs(r.width - w0) > 0.5 || Math.abs(r.height - h0) > 0.5)) build(r.width, r.height);
    };
    addItem(id, 'c', [root], update, () => { if (boilTimer != null) { clearInterval(boilTimer); ivals.delete(boilTimer); } });
    update(); // clip and hide from the first frame, not only after the next scroll
    await wait(total);
    return id;
  };

  /*
   * Real input. A trusted pointerdown (the MCP click tool) draws the ripple at the pointer and presses the cursor;
   * a trusted keydown (the MCP press_key tool) draws the key badge. Synthetic events (isTrusted false), such as the
   * ones click() fires itself, are ignored, so nothing is drawn twice. Capture phase on window, so a page that stops
   * propagation still triggers them.
   */
  const KEY_NAMES = { Escape: 'Esc', Enter: 'Enter', Tab: 'Tab', Backspace: '⌫', ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→', ' ': 'Space' };
  const KEY_IGNORED = ['Shift', 'Control', 'Alt', 'AltGraph', 'Meta', 'Dead', 'Process', 'Unidentified'];
  const keyLabel = (e) => {
    const k = e.key;
    if (typeof k !== 'string' || !k || KEY_IGNORED.includes(k)) return null; // a bare modifier shows no badge
    const named = KEY_NAMES[k];
    const single = !named && [...k].length === 1;
    const parts = [];
    if (e.metaKey) parts.push('⌘');
    if (e.ctrlKey) parts.push('⌃');
    if (e.altKey) parts.push('⌥');
    if (e.shiftKey && !single) parts.push('⇧'); // shift shows only with a non-character key
    parts.push(named || (single ? k.toUpperCase() : k));
    return parts.join(' ');
  };
  const onPointerDown = (e) => {
    if (dead || !e.isTrusted) return;
    try {
      ensure();
      if (Math.hypot(e.clientX - x, e.clientY - y) > SNAP_PX) place(e.clientX, e.clientY);
      ripple(e.clientX, e.clientY);
      press().catch(() => {});
    } catch (_) { /* never break the page's own handlers */ }
  };
  const onKeyDown = (e) => {
    if (dead || !e.isTrusted) return;
    try {
      const label = keyLabel(e);
      if (label == null) return;
      ensure();
      showKey(label, KEY_MS, true);
    } catch (_) { /* never break the page's own handlers */ }
  };
  const LISTEN = { capture: true, passive: true };
  const autoInput = (on) => {
    if (on === undefined) return autoOn;
    ensure();
    on = !!on;
    if (on !== autoOn) {
      autoOn = on;
      const op = on ? 'addEventListener' : 'removeEventListener';
      window[op]('pointerdown', onPointerDown, LISTEN);
      window[op]('keydown', onKeyDown, LISTEN);
    }
    return autoOn;
  };

  const uninstall = () => {
    dead = true;
    const errs = [...timers.values(), ...frames.values()];
    for (const h of timers.keys()) clearTimeout(h);
    for (const h of frames.keys()) cancelAnimationFrame(h);
    for (const h of ivals) clearInterval(h);
    timers.clear();
    frames.clear();
    ivals.clear();
    items.clear();
    window.removeEventListener('pointerdown', onPointerDown, LISTEN);
    window.removeEventListener('keydown', onKeyDown, LISTEN);
    window.removeEventListener('scroll', schedule, LISTEN);
    window.removeEventListener('resize', schedule, LISTEN);
    autoOn = false;
    for (const n of [...document.querySelectorAll('[data-demo-cursor]')]) n.remove();
    if (window.__demoCursor === api) delete window.__demoCursor;
    for (const rej of errs) if (rej) rej(gone());
  };

  const api = {
    version: VERSION,
    moveTo, click, selectText, caption, key, highlight, circle, autoInput,
    clearHighlight(id) { ensure(); return removeItem(id, 'h'); },
    clearHighlights() { ensure(); removeKind('h'); },
    clearCircle(id) { ensure(); return removeItem(id, 'c'); },
    clearCircles() { ensure(); removeKind('c'); },
    setSpeed(f) {
      ensure();
      if (typeof f !== 'number' || !(f > 0) || !Number.isFinite(f)) throw new Error('demo-cursor: speed must be a number > 0');
      speed = f;
    },
    setStyle(name) {
      ensure();
      if (name !== 'mac' && name !== 'current') throw new TypeError("demo-cursor: style must be 'mac' or 'current'");
      for (const [key, value] of Object.entries(cursorStyles[name])) cursorPath.setAttribute(key, value);
    },
    hide() { ensure(); cursor.style.visibility = 'hidden'; },
    show() { ensure(); cursor.style.visibility = 'visible'; },
    position() { ensure(); return { x, y }; },
    sleep(ms) { ensure(); return wait(ms); },
    uninstall,
  };

  window.__demoCursor = api;
  eventLog();
  window.addEventListener('scroll', schedule, LISTEN);
  window.addEventListener('resize', schedule, LISTEN);
  autoInput(true);
  ensure();
  place(x, y);
  return { installed: true, version: VERSION, reused: false };
}
