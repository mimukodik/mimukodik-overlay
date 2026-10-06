(opts = {}) => {
  /*
   * panels 1.0.3: a Network panel and a Console panel drawn in the DOM of the page being recorded.
   * Why: a screencast captures page pixels only (CDP Page.startScreencast), so the real DevTools panels can
   * never show up in a recording. This file draws both as ordinary elements of the page, in the mimukodik.hu
   * dark palette, tilted a few degrees at the right edge of the viewport.
   *
   * Install: call this file's content as a function with { base }, the URL of the directory this file is served
   *   from (vendor/ is loaded from there), in the same evaluate_script call that loads overlay.js:
   *     (0, eval)('(' + source + ')')({ base: 'http://127.0.0.1:8765/' })
   *   It returns { installed: true, version: '1.0.3', reused: false }   (reused: true when the same version is
   *   already there; an older version is uninstalled first). Without base the footer shows the wordmark alone.
   *   The panels install hidden, so the head of a recording stays still and trim can cut it; show() brings
   *   them in. A reload or navigation removes them with the document: install again afterwards.
   *
   * API (window.__demoPanels):
   *   version      '1.0.3', the version of this file
   *   show()       fades the panels in, one after the other; resolves when they are in
   *   hide()       fades the panels out and hides them; resolves when they are hidden; a later show() or hide()
   *                cancels the rest of an earlier one
   *   clear()      empties both panels, sets every counter back to 0 without animation and shows the empty
   *                states again
   *   counts()     { net, log }: the rows logged since the install or the last clear()
   *   uninstall()  restores every hook below, removes the panels and releases the footer sculptures' WebGL
   *
   * Hooks, installed when the file runs: window.fetch; XMLHttpRequest open and send; console.log, console.info,
   *   console.warn and console.error; the window error and unhandledrejection events. Only requests and console
   *   lines made after the install show up. Requests to base (the installer's own script fetches) are not listed.
   *   The panel code itself never calls a console method, so a row can never recurse through the hook that made it.
   *
   * Adapted from HyperFrames (https://github.com/heygen-com/hyperframes), Apache License 2.0, registry
   * components line-by-line-slide (the row entrance), badge-pop (the counter pop and its bump) and
   * shimmer-sweep (a pending row and the footer wordmarks). They are GSAP timelines there; here they are CSS keyframes
   * and Web Animations API calls, sized for the panels.
   *
   * Footer: each panel ends in a slim bar with the MI működik wordmark and the mimukodik.hu sculpture. vendor/work-sculpture.js is the site's own module (https://mimukodik.hu/_astro/work-sculpture.DNTyAS7g.js), copied byte for byte; it bundles three.js r186 (MIT License, https://github.com/mrdoob/three.js/blob/dev/LICENSE) and is loaded with a dynamic import from base, so the page must allow a module from that origin; when it cannot load, the bar shows the wordmark alone.
   */
  const VERSION = '1.0.3';
  const prev = window.__demoPanels;
  if (prev && prev.version === VERSION) return { installed: true, version: VERSION, reused: true };
  if (prev && typeof prev.uninstall === 'function') prev.uninstall();
  const BASE = typeof opts.base === 'string' ? opts.base : '';
  // The installer fetches the skill's own scripts from base; those requests are not the page's, so no row shows them.
  const ownScript = (url) => BASE !== '' && url.href.startsWith(BASE);
  const MONO = '"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace';
  const SANS = '"Inter Variable", Inter, ui-sans-serif, system-ui, sans-serif';
  const SHIMMER =
    "linear-gradient(120deg, transparent 0%, transparent calc(var(--shimmer-pos) - 10%), " +
    "rgba(237,230,212,.35) var(--shimmer-pos), transparent calc(var(--shimmer-pos) + 10%), transparent 100%)";

  // Durations and easings of the motions that JS drives, so every one of them is named once.
  const POP_MS = 420, BUMP_MS = 240, HOLD_MS = 450, ERROR_PULSE_MS = 900, EMPTY_OUT_MS = 200;
  const PANEL_IN_MS = 520, PANEL_STAGGER_MS = 120, SWEEP_DELAY_MS = 300, HIDE_MS = 400;
  const POP_EASE = 'cubic-bezier(.34,1.8,.64,1)';
  const EMPTY_NET = 'Még nincs kérés';
  const EMPTY_CON = 'Még nincs üzenet';
  const GLYPH = { log: '›', info: '●', warn: '▲', error: '✕' };

  const CSS = `
@property --shimmer-pos { syntax: '<percentage>'; inherits: false; initial-value: 0%; }
.dp-root { position: fixed; right: 48px; top: 40px; bottom: 40px; width: 640px; z-index: 2147482000; pointer-events: none; display: flex; flex-direction: column; gap: 20px; font-family: ${MONO}; font-size: 12px; color: #ede6d4; -webkit-font-smoothing: antialiased; perspective: 1800px; perspective-origin: 50% 50%; visibility: hidden; transition: opacity ${HIDE_MS}ms ease; }
/* The tilt uses rotate, never transform: the individual transform property composes with the entrance's transform instead of replacing it. */
.dp-panel { position: relative; display: flex; flex-direction: column; border-radius: 14px; border: 1px solid #3b382e; overflow: hidden; background: linear-gradient(180deg, #25231c 0%, #1b1a15 100%); box-shadow: -18px 40px 90px -24px rgba(0,0,0,.6), inset 0 1px 0 rgba(237,230,212,.06); opacity: 0; transform: translateY(18px); filter: blur(6px); transition: opacity 520ms cubic-bezier(.2,.8,.2,1), transform 520ms cubic-bezier(.2,.8,.2,1), filter 520ms cubic-bezier(.2,.8,.2,1); rotate: 0.05 1 0 3deg; }
.dp-panel.in { opacity: 1; transform: none; filter: none; }
.dp-net { flex: 0 0 auto; height: 300px; }
.dp-con { flex: 1 1 auto; min-height: 0; }
.dp-accent { flex: 0 0 auto; height: 2px; opacity: .8; background: linear-gradient(90deg, transparent, #94cc0a 30%, #b3e334 50%, #94cc0a 70%, transparent); }
.dp-head { flex: 0 0 auto; height: 44px; padding: 0 16px; border-bottom: 1px solid #3b382e; display: flex; align-items: center; gap: 10px; position: relative; }
.dp-title { font-family: ${SANS}; font-size: 13px; font-weight: 600; letter-spacing: .02em; color: #ede6d4; }
.dp-dot { flex: none; width: 8px; height: 8px; border-radius: 50%; background: #94cc0a; animation: dp-ring 1.6s linear infinite; }
@keyframes dp-ring { 0% { box-shadow: 0 0 0 0 rgba(148,204,10,.45); } 70%, 100% { box-shadow: 0 0 0 6px rgba(148,204,10,0); } }
.dp-counters { margin-left: auto; display: flex; align-items: center; gap: 6px; }
.dp-count { font-size: 11px; color: #a49d87; white-space: nowrap; }
.dp-count .num { display: inline-block; }
.dp-count.bad { color: #e56a58; }
.dp-body { position: relative; flex: 1 1 auto; min-height: 0; overflow: auto; scrollbar-width: none; background-image: radial-gradient(rgba(237,230,212,.035) 1px, transparent 1px); background-size: 6px 6px; background-position: 0 0; }
.dp-body::-webkit-scrollbar { width: 0; height: 0; }
.dp-empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 11px; color: #a49d87; opacity: 1; transition: opacity 200ms linear; }
.dp-empty.out { opacity: 0; }
.dp-row { position: relative; display: grid; grid-template-columns: 56px 1fr 64px 60px; align-items: center; height: 34px; padding: 0 16px; border-bottom: 1px solid rgba(59,56,46,.6); overflow: hidden; animation: dp-slide-in 280ms cubic-bezier(.2,.8,.2,1); }
@keyframes dp-slide-in { from { opacity: 0; transform: translateX(-14px); filter: blur(4px); } to { opacity: 1; transform: none; filter: blur(0); } }
.dp-method { justify-self: start; padding: 2px 7px; border-radius: 6px; font-size: 10px; font-weight: 600; letter-spacing: .02em; }
.dp-method.get { color: #94cc0a; background: rgba(148,204,10,.12); }
.dp-method.other { color: #e0b85a; background: rgba(224,184,90,.12); }
.dp-path { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #ede6d4; }
.dp-status { justify-self: start; padding: 2px 7px; border-radius: 6px; font-size: 10px; font-weight: 600; }
.dp-status.wait { color: #a49d87; }
.dp-status.pos { color: #3aa79c; background: rgba(58,167,156,.16); }
.dp-status.warn { color: #e0b85a; background: rgba(224,184,90,.16); }
.dp-status.neg { color: #e56a58; background: rgba(229,106,88,.16); }
.dp-dur { text-align: right; color: #a49d87; }
.dp-fall { position: absolute; left: 0; bottom: 0; height: 3px; width: 0; transition: width 600ms cubic-bezier(.2,.8,.2,1); }
.dp-fall.pos { background: #3aa79c; }
.dp-fall.warn { background: #e0b85a; }
.dp-fall.neg { background: #e56a58; }
.dp-row.bad { box-shadow: inset 3px 0 0 #e56a58; }
.dp-row.pending::after { content: ''; position: absolute; inset: 0; pointer-events: none; opacity: 1; mix-blend-mode: overlay; background: ${SHIMMER}; animation: dp-shimmer 1.2s ease-in-out infinite; }
@keyframes dp-shimmer { from { --shimmer-pos: -20%; } to { --shimmer-pos: 120%; } }
.dp-word { position: relative; padding: 1px 3px; margin: 0 -3px; font-size: 8px; letter-spacing: .06em; font-weight: 600; color: #ede6d4; white-space: nowrap; }
.dp-word .u { color: #94cc0a; animation: dp-blink 1s steps(1) infinite; }
@keyframes dp-blink { 0%, 49.9% { opacity: 1; } 50%, 100% { opacity: 0; } }
.dp-word::after { content: ''; position: absolute; inset: 0; border-radius: 4px; opacity: 0; pointer-events: none; mix-blend-mode: overlay; background: ${SHIMMER}; }
.dp-word.sweep::after { opacity: 1; animation: dp-shimmer 1.2s ease-in-out 1; }
.dp-badges { margin-left: auto; display: flex; align-items: center; gap: 12px; font-size: 11px; }
.dp-badge.warn { color: #e0b85a; }
.dp-badge.error { color: #e56a58; }
.dp-badge .num { display: inline-block; }
.dp-log { position: relative; display: grid; grid-template-columns: 16px 1fr auto; gap: 8px; align-items: start; padding: 7px 16px; border-bottom: 1px solid rgba(59,56,46,.6); line-height: 1.45; animation: dp-slide-in 280ms cubic-bezier(.2,.8,.2,1); }
.dp-glyph { text-align: center; }
.dp-log.log .dp-glyph { color: #a49d87; }
.dp-log.info .dp-glyph { color: #94cc0a; }
.dp-log.warn .dp-glyph { color: #e0b85a; }
.dp-log.error .dp-glyph { color: #e56a58; }
.dp-msg { white-space: pre-wrap; word-break: break-word; color: #ede6d4; }
.dp-log.warn .dp-msg { color: #f0d79a; }
.dp-log.error .dp-msg { color: #f3a497; }
.dp-time { font-size: 10px; color: #a49d87; white-space: nowrap; padding-top: 2px; }
.dp-log.warn { background: rgba(224,184,90,.07); box-shadow: inset 3px 0 0 #e0b85a; }
.dp-log.error { background: rgba(229,106,88,.09); box-shadow: inset 3px 0 0 #e56a58; }
.dp-prompt { font-size: 14px; font-weight: 700; line-height: 1; color: #94cc0a; }
.dp-foot { flex: 0 0 auto; height: 26px; padding: 0 6px 0 14px; border-top: 1px solid #3b382e; background: rgba(20,19,16,.55); display: flex; align-items: center; justify-content: space-between; }
.dp-sculpture { margin: 0; flex: none; width: 26px; height: 26px; --color-inkmark: #94cc0a; --color-inkfg: #ede6d4; --color-inkfg2: #a49d87; }
.dp-sculpture [data-scene-stage] { width: 100%; height: 100%; }
.dp-sculpture canvas { display: block; width: 100%; height: 100%; }
.dp-sculpture [data-scene-controls] { display: none !important; }
`;

  const el = (tag, cls, parent) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (parent) parent.appendChild(node);
    return node;
  };
  const text = (parent, cls, s) => {
    const node = el('div', cls, parent);
    node.textContent = s;
    return node;
  };
  const scrollBottom = (body) => { body.scrollTo({ top: body.scrollHeight, behavior: 'smooth' }); };
  const emptyState = (s) => text(null, 'dp-empty', s);
  const hideEmpty = (body) => {
    const node = body.querySelector('.dp-empty');
    if (!node) return;
    node.classList.add('out');
    setTimeout(() => node.remove(), EMPTY_OUT_MS);
  };
  const stamp = (t) => {
    const d = new Date(t);
    const p = (n, w) => String(n).padStart(w, '0');
    return `${p(d.getHours(), 2)}:${p(d.getMinutes(), 2)}:${p(d.getSeconds(), 2)}.${p(d.getMilliseconds(), 3)}`;
  };
  const tone = (status) => (status >= 400 ? 'neg' : status >= 300 ? 'warn' : 'pos');

  // HyperFrames badge-pop: the first value of a counter scales in and bumps, every later value only bumps.
  const badgeBump = (node) => {
    node.animate(
      [{ transform: 'scale(1)' }, { transform: 'scale(1.18)' }, { transform: 'scale(1)' }],
      { duration: BUMP_MS, easing: 'ease-in-out' }
    );
  };
  const badgePop = (node) => {
    node.animate(
      [{ transform: 'scale(0)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }],
      { duration: POP_MS, easing: POP_EASE }
    );
    setTimeout(() => badgeBump(node), POP_MS);
  };
  // One flash on a row that carries a result worth noticing: from a strong tint to the row's own background.
  const errorPulse = (node, from, to) => {
    node.animate(
      [{ backgroundColor: from }, { backgroundColor: to }],
      { duration: ERROR_PULSE_MS, easing: 'ease-out', fill: 'forwards' }
    );
  };

  let built = false;
  let dead = false;
  let sculpted = false;
  let dom = null;
  let counters = null;
  const netRows = [];
  const logRows = [];
  let netCount = 0, netBad = 0, warnCount = 0, errCount = 0, maxDur = 0;

  const setCount = (c, v) => {
    c.num.textContent = String(v);
    if (c.wrap) c.wrap.hidden = false;
    if (c.popped) badgeBump(c.num);
    else { c.popped = true; badgePop(c.num); }
  };

  // --- Network panel -----------------------------------------------------------------------------------------

  const netAdd = (method, path, t0) => {
    const rec = { method, path, t0, state: 'pending', status: 0, statusText: '', ms: 0, row: null, pill: null, durEl: null, fallEl: null, shown: 0, held: false };
    netRows.push(rec);
    netCount += 1;
    if (built) netPaint(rec);
    return rec;
  };
  const netPaint = (rec) => {
    if (rec.row) return;
    const row = el('div', 'dp-row pending', dom.netBody);
    rec.row = row;
    rec.shown = performance.now();
    text(row, 'dp-method ' + (rec.method === 'GET' ? 'get' : 'other'), rec.method);
    text(row, 'dp-path', rec.path);
    rec.pill = text(row, 'dp-status wait', '···');
    rec.durEl = el('div', 'dp-dur', row);
    rec.fallEl = el('div', 'dp-fall', row);
    hideEmpty(dom.netBody);
    scrollBottom(dom.netBody);
    setCount(counters.net, netCount);
    if (rec.state !== 'pending') netResult(rec);
  };
  const netResult = (rec) => {
    if (rec.held || !rec.row) return;
    rec.held = true;
    // The result shows no earlier than HOLD_MS after the row appeared, so the pending state (the method, the
    // path, the ··· and the shimmer) stays readable in a video. The duration shown is the measured one.
    const wait = Math.max(0, HOLD_MS - (performance.now() - rec.shown));
    setTimeout(() => {
      if (!rec.row.isConnected) return;   // clear() took the row away while the hold was running
      const t = rec.state === 'failed' ? 'neg' : tone(rec.status);
      rec.row.classList.remove('pending');
      rec.pill.className = 'dp-status ' + t;
      rec.pill.textContent = rec.state === 'failed' ? '(failed)' : String(rec.status);
      rec.pill.title = rec.statusText;   // the row has no column for the reason phrase, the pill carries it
      badgePop(rec.pill);
      rec.durEl.textContent = rec.ms + ' ms';
      maxDur = Math.max(maxDur, rec.ms);
      rec.fallEl.className = 'dp-fall ' + t;
      const share = maxDur > 0 ? rec.ms / maxDur : 0.08;   // a failed request measures 0 ms, so it needs a floor of its own
      rec.fallEl.style.width = (Math.max(0.08, share) * 100).toFixed(2) + '%';
      if (t === 'neg') {
        rec.row.classList.add('bad');
        errorPulse(rec.row, 'rgba(229,106,88,.22)', 'rgba(229,106,88,.08)');
        netBad += 1;
        setCount(counters.bad, netBad);
      }
    }, wait);
  };
  const netDone = (rec, res) => {
    rec.state = 'done';
    rec.status = res.status;
    rec.statusText = res.statusText;
    rec.ms = Math.round(performance.now() - rec.t0);
    netResult(rec);
  };
  const netFail = (rec) => {
    rec.state = 'failed';
    rec.ms = Math.round(performance.now() - rec.t0);
    netResult(rec);
  };

  // --- Console panel -----------------------------------------------------------------------------------------

  const logAdd = (level, s) => {
    const rec = { level, text: s, stamp: stamp(Date.now()), row: null };
    logRows.push(rec);
    if (level === 'warn') warnCount += 1;
    if (level === 'error') errCount += 1;
    if (built) logPaint(rec);
    return rec;
  };
  const logPaint = (rec) => {
    if (rec.row) return;
    const row = el('div', 'dp-log ' + rec.level, dom.conBody);
    rec.row = row;
    text(row, 'dp-glyph', GLYPH[rec.level]);
    text(row, 'dp-msg', rec.text);
    text(row, 'dp-time', rec.stamp);
    hideEmpty(dom.conBody);
    scrollBottom(dom.conBody);
    if (rec.level === 'warn') setCount(counters.warn, warnCount);
    if (rec.level === 'error') {
      setCount(counters.err, errCount);
      errorPulse(row, 'rgba(229,106,88,.22)', 'rgba(229,106,88,.09)');
    }
  };

  // --- The DOM -----------------------------------------------------------------------------------------------

  const counter = (parent, cls, prefix, suffix) => {
    const wrap = el('span', cls ? 'dp-count ' + cls : 'dp-count', parent);
    if (prefix) wrap.appendChild(document.createTextNode(prefix));
    const num = el('span', 'num', wrap);
    if (suffix) wrap.appendChild(document.createTextNode(suffix));
    return { num, wrap, popped: false };
  };
  const badge = (parent, cls, glyph) => {
    const wrap = el('span', 'dp-badge ' + cls, parent);
    wrap.appendChild(document.createTextNode(glyph + ' '));
    const num = el('span', 'num', wrap);
    wrap.hidden = true;
    return { num, wrap, popped: false };
  };
  const footer = (panel) => {
    const foot = el('div', 'dp-foot', panel);
    const word = el('span', 'dp-word', foot);
    word.appendChild(document.createTextNode('MI működik'));
    el('span', 'u', word).textContent = '_';
    const fig = el('figure', 'dp-sculpture', foot);
    fig.setAttribute('aria-hidden', 'true');
    const stage = el('div', '', fig);
    stage.setAttribute('data-scene-stage', '');
    el('canvas', '', stage).setAttribute('data-scene-canvas', '');
    const controls = el('div', '', fig);
    controls.setAttribute('data-scene-controls', '');
    controls.hidden = true;
    const toggle = el('button', '', controls);
    toggle.type = 'button';
    toggle.setAttribute('data-motion-toggle', '');
    toggle.dataset.play = '';
    toggle.dataset.pause = '';
    el('span', '', toggle).textContent = 'Ⅱ';
    el('span', 'scene-count', controls);
    el('span', '', controls).setAttribute('data-scene-note', '');
    return { word, fig };
  };

  const build = () => {
    const style = document.createElement('style');
    style.textContent = CSS;
    document.head.appendChild(style);

    const root = el('div', 'dp-root', document.body);
    root.setAttribute('data-demo-panels', '');

    const netPanel = el('div', 'dp-panel dp-net', root);
    el('div', 'dp-accent', netPanel);
    const netHead = el('div', 'dp-head', netPanel);
    el('div', 'dp-dot', netHead);
    text(netHead, 'dp-title', 'Network');
    const netCounters = el('div', 'dp-counters', netHead);
    const netReq = counter(netCounters, '', null, ' kérés');
    const netBadPart = counter(netCounters, 'bad', ' · ', ' hiba');
    netBadPart.wrap.hidden = true;
    const netBody = el('div', 'dp-body', netPanel);
    netBody.appendChild(emptyState(EMPTY_NET));
    const netFoot = footer(netPanel);

    const conPanel = el('div', 'dp-panel dp-con', root);
    el('div', 'dp-accent', conPanel);
    const conHead = el('div', 'dp-head', conPanel);
    text(conHead, 'dp-prompt', '›');
    text(conHead, 'dp-title', 'Console');
    const badges = el('div', 'dp-badges', conHead);
    const warnBadge = badge(badges, 'warn', '▲');
    const errBadge = badge(badges, 'error', '✕');
    const conBody = el('div', 'dp-body', conPanel);
    conBody.appendChild(emptyState(EMPTY_CON));
    const conFoot = footer(conPanel);

    counters = { net: netReq, bad: netBadPart, warn: warnBadge, err: errBadge };
    dom = { root, style, netPanel, conPanel, netBody, conBody, word: netFoot.word, conWord: conFoot.word };
    built = true;

    for (const rec of netRows) netPaint(rec);
    for (const rec of logRows) logPaint(rec);

    const figs = [netFoot.fig, conFoot.fig];
    if (!BASE) { for (const f of figs) f.hidden = true; return; }
    Promise.resolve()
      .then(() => import(new URL('vendor/work-sculpture.js', BASE).href))
      .then(({ mountSculpture }) => {
        if (dead) return;
        sculpted = true;
        for (const f of figs) mountSculpture(f);
      })
      .catch(() => { for (const f of figs) f.hidden = true; }); // no base URL, or a module the page blocks: the wordmark stays alone
  };

  const clear = () => {
    netRows.length = 0;
    logRows.length = 0;
    netCount = 0;
    netBad = 0;
    warnCount = 0;
    errCount = 0;
    maxDur = 0;
    if (!dom) return;
    dom.netBody.replaceChildren(emptyState(EMPTY_NET));
    dom.conBody.replaceChildren(emptyState(EMPTY_CON));
    for (const c of [counters.net, counters.bad, counters.warn, counters.err]) {
      c.num.textContent = '0';
      c.popped = false;
    }
    // The request count is on at install, so it stays on at 0; only the badges and the error part of the count are
    // hidden again, the way build() leaves them.
    for (const c of [counters.bad, counters.warn, counters.err]) if (c.wrap) c.wrap.hidden = true;
  };

  const later = (ms) => new Promise((res) => setTimeout(res, ms));
  // show() and hide() both take time, so each one carries a number and every timer and every await it starts belongs
  // to that number alone: a later show() or hide() cancels the rest of an earlier one.
  let gen = 0;
  // The panels install hidden, so the head of a recording stays still and trim can cut it; show() brings them in.
  const show = async () => {
    if (!dom || dead) return;
    const my = ++gen;
    const { root, netPanel, conPanel, word, conWord } = dom;
    root.style.visibility = 'visible';
    root.style.opacity = '1';
    await new Promise((res) => requestAnimationFrame(res));
    if (my !== gen || dead) return;
    netPanel.classList.add('in');
    setTimeout(() => { if (my === gen && !dead) conPanel.classList.add('in'); }, PANEL_STAGGER_MS);
    setTimeout(() => {
      if (my !== gen || dead) return;
      word.classList.add('sweep');
      conWord.classList.add('sweep');
    }, PANEL_IN_MS + PANEL_STAGGER_MS + SWEEP_DELAY_MS);
    await later(PANEL_IN_MS + PANEL_STAGGER_MS);
  };
  const hide = async () => {
    if (!dom || dead) return;
    const my = ++gen;
    const { root, netPanel, conPanel, word, conWord } = dom;
    root.style.opacity = '0';
    await later(HIDE_MS);
    if (my !== gen || dead) return;
    root.style.visibility = 'hidden';
    for (const n of [netPanel, conPanel]) n.classList.remove('in');
    for (const n of [word, conWord]) n.classList.remove('sweep');
  };
  const uninstall = () => {
    if (dead) return;
    dead = true;
    window.fetch = nativeFetch;
    XHR.open = origOpen;
    XHR.send = origSend;
    for (const level of Object.keys(origConsole)) console[level] = origConsole[level];
    window.removeEventListener('error', onError);
    window.removeEventListener('unhandledrejection', onRejection);
    document.removeEventListener('DOMContentLoaded', build);
    if (dom) { dom.root.remove(); dom.style.remove(); }
    // The sculpture module tears itself down on astro:before-swap, so calling its own hook keeps the vendored file a byte copy.
    if (sculpted) document.dispatchEvent(new Event('astro:before-swap'));
    if (window.__demoPanels === api) delete window.__demoPanels;
  };

  // --- Hooks, installed while the file runs -----------------------------------------------------------------

  const nativeFetch = window.fetch;
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const method = String((init && init.method) || (input instanceof Request ? input.method : '') || 'GET').toUpperCase();
    const raw = typeof input === 'string' ? input : (input && input.url) || String(input);
    const url = new URL(raw, location.href);
    if (ownScript(url)) return origFetch(input, init);
    const rec = netAdd(method, url.pathname + url.search, performance.now());
    try {
      const res = await origFetch(input, init);
      netDone(rec, res);
      return res;
    } catch (err) {
      netFail(rec);
      throw err;
    }
  };

  // XMLHttpRequest: the method and URL come from open(), the result from loadend; status 0 is a failed request.
  const XHR = XMLHttpRequest.prototype;
  const origOpen = XHR.open, origSend = XHR.send;
  const xhrInfo = new WeakMap();
  XHR.open = function (method, url, ...rest) {
    xhrInfo.set(this, { method: String(method || 'GET').toUpperCase(), url: String(url) });
    return origOpen.call(this, method, url, ...rest);
  };
  XHR.send = function (...args) {
    const info = xhrInfo.get(this);
    if (info) {
      const url = new URL(info.url, location.href);
      if (!ownScript(url)) {
        const rec = netAdd(info.method, url.pathname + url.search, performance.now());
        this.addEventListener('loadend', () => {
          if (this.status === 0) netFail(rec);
          else netDone(rec, { status: this.status, statusText: this.statusText });
        }, { once: true });
      }
    }
    return origSend.apply(this, args);
  };

  const one = (x) => {
    if (typeof x === 'string') return x;
    let s;
    try { s = JSON.stringify(x); } catch (e) { s = undefined; }
    return s === undefined ? String(x) : s;
  };
  const origConsole = { log: console.log, info: console.info, warn: console.warn, error: console.error };
  for (const level of ['log', 'info', 'warn', 'error']) {
    console[level] = function (...args) {
      origConsole[level].apply(console, args);
      logAdd(level, args.map(one).join(' '));
    };
  }

  const onError = (ev) => logAdd('error', 'Uncaught ' + ev.message);
  const onRejection = (ev) => {
    const reason = ev.reason;
    logAdd('error', 'Uncaught (in promise) ' + (reason && reason.message ? reason.message : String(reason)));
  };
  window.addEventListener('error', onError);
  window.addEventListener('unhandledrejection', onRejection);

  const counts = () => ({ net: netRows.length, log: logRows.length });
  const api = { version: VERSION, show, hide, clear, counts, uninstall };
  window.__demoPanels = api;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build, { once: true });
  else build();
  return { installed: true, version: VERSION, reused: false };
}
