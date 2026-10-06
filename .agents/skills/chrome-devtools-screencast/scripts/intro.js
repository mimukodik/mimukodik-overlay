() => {
  /*
   * intro 1.4.0: a problem, solution or combined intro card for a screencast, drawn in the DOM of the page being recorded.
   * Why: a demo video has to say what the issue was and what the fix is before the live app is recorded, but a
   * screencast can only be started once and cannot be edited afterwards. This card is injected with one
   * evaluate_script call, it is on screen while the screencast records, and it removes itself when it is done.
   * In full mode the red - line is typed, struck through and dimmed, then the green + solution opens and types.
   * Problem mode types only the red line, with no strike, dimming or solution; solution mode types only green.
   * Both single-line modes hold and leave after typing, and all modes retain the float, sync mark and key voices.
   *
   * Install: paste this whole file's content as the `function` parameter of evaluate_script (one call). It returns
   *   { installed: true, version: '1.4.0', reused: false }   (reused: true when the same version is already there).
   * An older version found on the page (window.__demoIntro) is uninstalled first.
   * A full page reload or navigation removes the card and window.__demoIntro: install again afterwards.
   *
   * API (window.__demoIntro):
   *   await __demoIntro.play({
   *     issue     string, required   the ticket key, e.g. 'MIM-123'
   *     title     string, optional   the milestone or a short title, e.g. 'Demo prep'
   *     mode      string, optional   'full' (default), 'problem' or 'solution'
   *     problem   string, required in full/problem mode   the red - line: the problem this demo is about
   *     solution  string, required in full/solution mode  the green + line: what the change does about it
   *     highlight string, optional   only in full/solution mode; a substring of solution, or play() throws; a marker draws behind its
   *                                 first occurrence and wraps with the text when it runs past one line
   *     emoji     object, optional   merged over { header: '📋', problem: '🐛', solution: '✅' };
   *                                 an empty string drops that emoji and the space after it
   *     speed     number, optional   > 0, default 1; every duration of the card is divided by it
   *     hold      number, optional   ms after typing/marker completes, default 1600, divided by speed
   *   });
   *   opts.metric is not supported; problem mode rejects opts.highlight, even an empty string.
   *   It resolves { played: true, ms } after the card has left and its host has been removed. A play() or end() call while
   *   another card is still showing removes that card's host at once and resolves its play() with { played: false, ms };
   *   uninstall() does the same.
   *   await __demoIntro.end({
   *     text     string, optional   the red end card's text, default 'Vége a videónak'
   *     speed    number, optional   > 0, default 1; every duration of the card is divided by it
   *     hold     number, optional   ms the card stays on screen after it pops in, default 2000, divided by speed
   *   });
   *   It resolves { shown: true, ms } after the card has popped in and held. The card STAYS on screen after that, so
   *   the recording can end on it; the next play()/end() or uninstall() takes it off the page. Both cards float,
   *   bobbing 8 px every 4 s with no tilt, so a recording is never still while a card shows.
   *   Call end() last and stop the screencast after it resolves; the card stays until uninstall().
   *   __demoIntro.uninstall();   // sync: cancels the card, removes every [data-demo-intro] element
   *
   * Event log: the page keeps window.__demoEvents = { clock: 'epoch_ms', sync: { kind: 'step', t_ms } | null,
   *   events: [{ t_ms, kind, line? }] }, mirrored to sessionStorage['__demoEvents'] so a same-origin reload keeps it.
   *   t_ms is performance.timeOrigin plus the requestAnimationFrame timestamp of the frame in which the change is
   *   painted, rounded to 0.1 ms. This file writes 'key' (a grapheme was typed, with line: 'problem' or 'solution'
   *   so trim.py sound gives each line its own voice), 'end' (the end card's first painted frame, which
   *   `trim.py trim --events` uses to cut the tail) and the sync mark: the scrim no longer fades in but snaps on
   *   in one frame, which gives the raw video a hard luminance step. overlay.js writes
   *   'click', 'arrive' and 'key'. play() starts a fresh log, and a recording starts with the intro. Save the log before
   *   screencast_stop with evaluate_script, function () => window.__demoEvents and filePath <the events file> (the
   *   tool writes the object as JSON; the file has to be inside the MCP's workspace roots); trim.py sound mixes the
   *   sounds in from it.
   *
   * Example (a second evaluate_script call):
   *   async () => await window.__demoIntro.play({
   *     issue: 'MIM-123', title: 'Demo prep',
   *     problem: 'the cart total is recomputed on every keystroke',
   *     solution: 'the cart total is computed once per cart change',
   *     highlight: 'computed once per cart change' })
   *
   * Every card element carries [data-demo-intro], is a child of <html>, and has pointer-events none and z-index
   * 2147482990. The overlay.js cursor (2147483000) and its captions (2147483001) draw above it, so run the intro
   * before the first cursor move and await it: the card has to be gone before the app is recorded.
   *
   * Idea inspired by the HyperFrames code-diff block (https://hyperframes.heygen.com/catalog/blocks/code-diff) and strikethrough-replace component (https://hyperframes.heygen.com/catalog/components/strikethrough-replace). No HyperFrames code is copied.
   */
  const VERSION = '1.4.0';
  // Timings follow the HyperFrames catalog's pacing (strike 0.28 s, marker 0.55 s); the orchestrator chose the holds for reading, not from a measurement.
  const ENTER_MS = 400;      // scrim + card in
  const DEL_AT = 450;        // problem line starts typing
  const PROBLEM_HOLD_MS = 1300; // after the problem line is typed, before its strike
  const STRIKE_MS = 280, STRIKE_STAGGER_MS = 80, DIM_OPACITY = 0.55;
  const ADD_GAP_MS = 120, ADD_EXPAND_MS = 300; // after the strike ends
  const TYPE_MS_PER_CHAR = 28, TYPE_MAX_MS = 2200; // longer text types faster: msPerChar = TYPE_MAX_MS / graphemeCount
  const HL_GAP_MS = 150, HL_MS = 550;
  const FINAL_HOLD_MS = 1600, EXIT_MS = 450;
  const END_ENTER_MS = 350, END_HOLD_MS = 2000; // the end card's pop-in and its minimum time on screen
  const FLOAT_PX = 8, FLOAT_MS = 4000; // both cards bob up and down by FLOAT_PX, one full cycle per FLOAT_MS, never tilted
  const Z = 2147482990; // below overlay.js (cursor 2147483000, captions 2147483001)
  const EMOJI_DEFAULT = { header: '📋', problem: '🐛', solution: '✅' };

  const prev = window.__demoIntro;
  if (prev && prev.version === VERSION) return { installed: true, version: VERSION, reused: true };
  if (prev && typeof prev.uninstall === 'function') prev.uninstall();

  const CSS = `
.di-host{all:initial;position:fixed;inset:0;z-index:${Z};pointer-events:none;display:flex;align-items:center;justify-content:center}
.di-scrim{position:absolute;inset:0;background:rgba(1,4,9,.55)}
.di-drift{position:relative}
.di-card{box-sizing:border-box;width:min(820px,88vw);padding:18px 0 14px;background:#0d1117;color:#e6edf3;border:1px solid #30363d;border-radius:14px;box-shadow:0 16px 48px rgba(0,0,0,.5);font:500 clamp(16px,1.35vw,24px)/1.55 ui-monospace,'SF Mono',SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace,'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji';text-align:left;overflow:hidden}
.di-end{box-sizing:border-box;max-width:88vw;padding:.45em 1.1em;background:#cf222e;color:#fff;border-radius:18px;box-shadow:0 16px 48px rgba(0,0,0,.5);font:800 clamp(32px,4vw,72px)/1.2 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif,'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji';text-align:center;letter-spacing:-.01em}
.di-head{padding:0 22px 10px;color:#8b949e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.di-line{display:grid;grid-template-columns:2.2em 1fr;align-items:start;box-sizing:border-box;padding:4px 22px 4px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.di-sign{text-align:center}
.di-text{position:relative}
.di-body{display:block}
.di-del{background:rgba(248,81,73,.15)}
.di-del .di-sign{color:#f85149}
.di-del .di-text{color:#ffa198}
.di-add{background:rgba(46,160,67,.15)}
.di-add .di-sign{color:#3fb950}
.di-add .di-text{color:#aff5b4}
.di-strike{position:absolute;height:2px;background:#f85149;transform:scaleX(0);transform-origin:left center}
.di-hl{display:inline;background:linear-gradient(#fff06a,#fff06a) no-repeat 0 60%/0% 82%;border-radius:3px;padding:0 .12em;margin:0 -.12em}
.di-g{color:inherit}
.di-cur{background:#aff5b4;color:transparent}
.di-del .di-cur{background:#ffa198}
.di-todo{color:transparent}
`;
  let live = null; // the card that is on screen right now: { host, anims, raf, timers, done }
  let dead = false;

  const mk = (cls, tag = 'div') => {
    const el = document.createElement(tag);
    el.className = cls;
    el.setAttribute('data-demo-intro', '');
    return el;
  };
  const addNode = (parent, s) => { parent.appendChild(document.createTextNode(s)); };
  const graphemes = (s) => {
    if (typeof Intl !== 'undefined' && Intl.Segmenter) {
      return Array.from(new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(s), (x) => x.segment);
    }
    return Array.from(s);
  };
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
  const logEvent = (kind, ts, line) => { const ev = eventLog(); const e = { t_ms: epochMs(ts), kind }; if (line) e.line = line; ev.events.push(e); saveLog(ev); };

  // Cancels the running card, if any, and takes its host off the page at once.
  const clearLive = () => {
    if (!live) return;
    const s = live;
    live = null;
    for (const a of s.anims) { try { a.cancel(); } catch (_) { /* already gone */ } }
    s.anims.length = 0;
    if (s.raf) cancelAnimationFrame(s.raf);
    if (s.syncRaf) cancelAnimationFrame(s.syncRaf);
    s.raf = 0;
    for (const h of s.timers) clearTimeout(h);
    s.timers.length = 0;
    if (s.host && s.host.parentNode) s.host.parentNode.removeChild(s.host);
    s.host = null;
    // A card taken off before its end (a second play(), end() or uninstall()) still settles its promise.
    const finish = s.done;
    s.done = null;
    if (finish) finish({ played: false, ms: Math.round(performance.now() - s.t0) });
  };

  // One line per visual row of the problem text: the rects of a Range over its text node, rows whose top differs by
  // under 2px merged, each as offsets from the .di-text box the strike elements are placed in.
  const strikeLines = (cell, body) => {
    const range = document.createRange();
    range.selectNodeContents(body);
    const rows = [];
    for (const r of Array.from(range.getClientRects())) {
      const last = rows[rows.length - 1];
      if (last && Math.abs(r.top - last.top) < 2) {
        last.left = Math.min(last.left, r.left);
        last.right = Math.max(last.right, r.right);
        last.height = Math.max(last.height, r.height);
      } else {
        rows.push({ left: r.left, right: r.right, top: r.top, height: r.height });
      }
    }
    const box = cell.getBoundingClientRect();
    return rows.map((r) => ({
      left: r.left - box.left,
      width: r.right - r.left,
      top: r.top - box.top + r.height / 2 - 1,
    }));
  };

  const play = (opts) => {
    if (dead) throw new Error('demo-intro: uninstalled');
    opts = opts === undefined ? {} : opts;
    if (!opts || typeof opts !== 'object' || Array.isArray(opts)) throw new TypeError('play: opts must be an object');
    const mode = opts.mode === undefined ? 'full' : opts.mode;
    if (!['full', 'problem', 'solution'].includes(mode)) throw new TypeError("play: opts.mode must be 'full', 'problem' or 'solution'");
    const full = mode === 'full', hasProblem = mode !== 'solution', hasSolution = mode !== 'problem';
    if (!hasSolution && opts.highlight !== undefined) throw new TypeError('play: opts.highlight is not allowed in problem mode');
    if ('metric' in opts) throw new TypeError('play: opts.metric is not supported');
    const slot = (v, name, required) => {
      if (required && (typeof v !== 'string' || v.trim() === '')) {
        throw new TypeError('play: opts.' + name + ' must be a non-empty string');
      }
      return typeof v === 'string' ? v.normalize('NFC') : '';
    };
    const issue = slot(opts.issue, 'issue', true);
    const title = slot(opts.title, 'title', false);
    const problem = hasProblem ? slot(opts.problem, 'problem', true) : '';
    const solution = hasSolution ? slot(opts.solution, 'solution', true) : '';
    const speed = opts.speed === undefined ? 1 : opts.speed;
    if (typeof speed !== 'number' || !isFinite(speed) || !(speed > 0)) throw new TypeError('play: opts.speed must be a number > 0');
    const hold = opts.hold === undefined ? FINAL_HOLD_MS : opts.hold;
    if (typeof hold !== 'number' || !isFinite(hold) || hold < 0) throw new TypeError('play: opts.hold must be a number >= 0');
    const highlight = slot(opts.highlight, 'highlight', false);
    if (highlight && solution.indexOf(highlight) < 0) throw new Error('highlight must be a substring of solution');
    const emoji = Object.assign({}, EMOJI_DEFAULT, opts.emoji);
    const emo = (k) => (typeof emoji[k] === 'string' ? emoji[k] : '');
    const sc = (ms) => ms / speed; // every duration and every delay goes through here

    clearLive(); // a second play() takes the first card off the page at once

    // A recording starts with the intro: start a fresh event log for trim.py sound.
    const ev = { clock: 'epoch_ms', sync: null, events: [] };
    window.__demoEvents = ev;
    saveLog(ev);

    const host = mk('di-host');
    const scrim = mk('di-scrim');
    const drift = mk('di-drift');
    const card = mk('di-card');
    const head = mk('di-head');
    const delLine = hasProblem ? mk('di-line di-del') : null;
    const delSign = hasProblem ? mk('di-sign', 'span') : null;
    const delText = hasProblem ? mk('di-text') : null;
    const delBody = hasProblem ? mk('di-body', 'span') : null;
    const addLine = hasSolution ? mk('di-line di-add') : null;
    const addSign = hasSolution ? mk('di-sign', 'span') : null;
    const addText = hasSolution ? mk('di-text') : null;
    const delChars = hasProblem ? graphemes(problem) : [];
    const delSpans = [];
    const chars = hasSolution ? graphemes(solution) : [];
    const spans = [];
    let hlEl = null;

    addNode(head, '@@ ' + (emo('header') ? emo('header') + ' ' : '') + issue + (title ? ' · ' + title : '') + ' @@');

    if (hasProblem) {
      delSign.textContent = '−'; // U+2212
      if (emo('problem')) {
        const e = mk('di-emo', 'span');
        e.textContent = emo('problem') + ' ';
        delBody.appendChild(e);
      }
      // One span per grapheme, as on the + line below: the problem line is typed too.
      delSpans.push(...delChars.map((g, i) => {
        const el = mk('di-g', 'span');
        el.textContent = g;
        el.className = i === 0 ? 'di-g di-cur' : 'di-g di-todo';
        return el;
      }));
      for (const el of delSpans) delBody.appendChild(el);
      delText.appendChild(delBody);
      delLine.appendChild(delSign);
      delLine.appendChild(delText);
    }
    if (hasSolution) {
      addSign.textContent = '+';
      if (emo('solution')) {
        const e = mk('di-emo', 'span');
        e.textContent = emo('solution') + ' ';
        addText.appendChild(e);
      }
      // One span per grapheme, all of them in the DOM from the first frame: the line height and every line break are
      // fixed before the first keystroke, and typing only ever changes a className.
      const segs = [];
      let pos = 0;
      for (const g of chars) { segs.push({ from: pos, to: pos + g.length }); pos += g.length; }
      spans.push(...chars.map((g, i) => {
        const el = mk('di-g', 'span');
        el.textContent = g;
        el.className = i === 0 ? 'di-g di-cur' : 'di-g di-todo';
        return el;
      }));
      const at = highlight ? solution.indexOf(highlight) : -1;
      const to = at < 0 ? -1 : at + highlight.length;
      let gFrom = -1, gTo = -1;
      for (let i = 0; i < segs.length; i++) {
        if (segs[i].from >= at && segs[i].to <= to) { if (gFrom < 0) gFrom = i; gTo = i; }
      }
      for (let i = 0; i < spans.length; i++) {
        if (i === gFrom) { hlEl = mk('di-hl', 'span'); addText.appendChild(hlEl); }
        if (i >= gFrom && i <= gTo) hlEl.appendChild(spans[i]);
        else addText.appendChild(spans[i]);
      }
      addLine.appendChild(addSign);
      addLine.appendChild(addText);
    }

    card.appendChild(head);
    if (delLine) card.appendChild(delLine);
    if (addLine) card.appendChild(addLine);
    drift.appendChild(card);
    host.appendChild(scrim);
    host.appendChild(drift);

    const t0 = performance.now();
    document.documentElement.appendChild(host);

    // Measure with the card in its final state, then collapse the + line and lay the strikes out.
    const addH = full ? addLine.getBoundingClientRect().height : 0;
    const rows = full ? strikeLines(delText, delBody) : [];
    const strikes = rows.map((r) => {
      const st = mk('di-strike');
      st.style.left = r.left + 'px';
      st.style.width = r.width + 'px';
      st.style.top = r.top + 'px';
      delText.appendChild(st);
      return st;
    });
    if (full) {
      addLine.style.height = '0px';
      addLine.style.overflow = 'hidden';
      addLine.style.opacity = '0';
    }

    const msPerChar = Math.min(TYPE_MS_PER_CHAR, TYPE_MAX_MS / spans.length) / speed;
    const delMsPerChar = Math.min(TYPE_MS_PER_CHAR, TYPE_MAX_MS / delSpans.length) / speed;
    const enter = sc(ENTER_MS);
    const delAt = sc(DEL_AT);
    const strikeAt = delAt + delSpans.length * delMsPerChar + sc(PROBLEM_HOLD_MS);
    const strikeMs = sc(STRIKE_MS);
    const stagger = sc(STRIKE_STAGGER_MS);
    const addAt = strikeAt + strikeMs + Math.max(0, strikes.length - 1) * stagger + sc(ADD_GAP_MS);
    const addExpand = sc(ADD_EXPAND_MS);
    const typeAt = full ? addAt + addExpand : delAt;
    const typedAt = hasSolution ? typeAt + spans.length * msPerChar : delAt + delSpans.length * delMsPerChar;
    const hlAt = typedAt + sc(HL_GAP_MS);
    const hlEnd = hlEl ? hlAt + sc(HL_MS) : typedAt;
    const exitAt = hlEnd + sc(hold);
    const exitMs = sc(EXIT_MS);

    let done;
    const p = new Promise((res) => { done = res; });
    const sess = { host, anims: [], raf: 0, timers: [], done, t0 };
    live = sess;
    // Sync mark for trim.py sound: the scrim snaps on in one frame (no fade), so the raw video has a hard
    // luminance step; the epoch time of the frame it is painted in anchors every logged event.
    sess.syncRaf = requestAnimationFrame((ts) => {
      sess.syncRaf = 0;
      if (live !== sess) return;
      ev.sync = { kind: 'step', t_ms: epochMs(ts) };
      saveLog(ev);
    });
    const anim = (el, frames, options) => {
      const a = el.animate(frames, options);
      sess.anims.push(a);
      return a;
    };

    anim(card, [{ opacity: 0, transform: 'translateY(16px)' }, { opacity: 1, transform: 'translateY(0)' }], { duration: enter, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' });
    for (let i = 0; i < strikes.length; i++) {
      anim(strikes[i], [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: strikeMs, delay: strikeAt + i * stagger, easing: 'ease-in-out', fill: 'both' });
    }
    if (full) anim(delBody, [{ opacity: 1 }, { opacity: DIM_OPACITY }], { duration: strikeMs, delay: strikeAt, fill: 'both' });
    const expand = full ? anim(addLine, [{ height: '0px', opacity: 0 }, { height: addH + 'px', opacity: 1 }], { duration: addExpand, delay: addAt, easing: 'ease-out', fill: 'both' }) : null;
    if (hlEl) {
      anim(hlEl, [{ backgroundSize: '0% 82%' }, { backgroundSize: '100% 82%' }], { duration: sc(HL_MS), delay: hlAt, easing: 'cubic-bezier(.33,1,.68,1)', fill: 'both' });
      anim(hlEl, [{ color: '#aff5b4' }, { color: '#0d1117' }], { duration: sc(HL_MS), delay: hlAt, fill: 'both' });
    }
    anim(drift, [{ transform: 'translateY(0)' }, { transform: 'translateY(' + -FLOAT_PX + 'px)' }], { duration: FLOAT_MS / 2, delay: enter, easing: 'ease-in-out', direction: 'alternate', iterations: Infinity });
    anim(card, [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: 'translateY(12px)' }], { duration: exitMs, delay: exitAt, easing: 'ease-in', fill: 'forwards' });
    anim(scrim, [{ opacity: 1 }, { opacity: 0 }], { duration: exitMs, delay: exitAt, easing: 'ease-in', fill: 'forwards' });

    // Typing: one rAF loop per line, no incremental state. n is read from the wall clock, so a dropped frame only
    // skips a frame of the animation, it never desynchronises it.
    const typeLine = (lineSpans, lineChars, startAbs, msPer, line) => {
      let n0 = 0;
      // Rewrites every span from the last painted position to one past the new one, so a skipped frame (n jumping
      // by more than 1) ends in the same state as single steps: typed, caret on n, the rest still to type.
      const paint = (from, n) => {
        const end = Math.min(lineSpans.length - 1, n + 1);
        for (let i = Math.max(0, from - 1); i <= end; i++) {
          lineSpans[i].className = i < n ? 'di-g' : i === n ? 'di-g di-cur' : 'di-g di-todo';
        }
      };
      const step = (ts) => {
        if (dead || live !== sess) return;
        const n = Math.min(lineSpans.length, Math.floor((performance.now() - startAbs) / msPer));
        if (n !== n0) {
          paint(n0, n);
          // one key event per typed grapheme, tagged with its line
          for (let i = n0; i < n; i++) if (!/^\s+$/.test(lineChars[i])) logEvent('key', ts, line);
          n0 = n;
        }
        if (n >= lineSpans.length) return; // the caret is gone with the last class change
        sess.raf = requestAnimationFrame(step);
      };
      return step;
    };
    const delTick = typeLine(delSpans, delChars, t0 + delAt, delMsPerChar, 'problem');
    const tick = typeLine(spans, chars, t0 + typeAt, msPerChar, 'solution');
    if (hasProblem) sess.timers.push(setTimeout(() => {
      if (dead || live !== sess) return;
      sess.raf = requestAnimationFrame(delTick);
    }, Math.max(0, delAt - (performance.now() - t0))));
    if (hasSolution) sess.timers.push(setTimeout(() => {
      if (dead || live !== sess) return;
      // The + line has opened: drop the clipping, or the marker band would be cut at the line's edge.
      if (expand) {
        try { expand.cancel(); } catch (_) { /* already gone */ }
        const at2 = sess.anims.indexOf(expand);
        if (at2 >= 0) sess.anims.splice(at2, 1);
        addLine.style.height = 'auto';
        addLine.style.overflow = 'visible';
        addLine.style.opacity = '1'; // cancelling the expand also removes its opacity animation
      }
      sess.raf = requestAnimationFrame(tick);
    }, Math.max(0, typeAt - (performance.now() - t0))));
    sess.timers.push(setTimeout(() => {
      if (dead || live !== sess) return;
      const finish = sess.done;
      sess.done = null; // so clearLive does not settle it as replaced
      clearLive();
      finish({ played: true, ms: Math.round(performance.now() - t0) });
    }, Math.max(0, exitAt + exitMs - (performance.now() - t0))));
    return p;
  };

  // The red end card: the same host, scrim and drift as play, but it STAYS on screen when its promise resolves, so
  // the recording can end on it.
  const end = (opts) => {
    if (dead) throw new Error('demo-intro: uninstalled');
    opts = opts || {};
    const slot = (v, name) => {
      if (typeof v !== 'string' || v.trim() === '') throw new TypeError('end: opts.' + name + ' must be a non-empty string');
      return v.normalize('NFC');
    };
    const text = opts.text === undefined ? 'Vége a videónak' : slot(opts.text, 'text');
    const speed = opts.speed === undefined ? 1 : opts.speed;
    if (typeof speed !== 'number' || !isFinite(speed) || !(speed > 0)) throw new TypeError('end: opts.speed must be a number > 0');
    const hold = opts.hold === undefined ? END_HOLD_MS : opts.hold;
    if (typeof hold !== 'number' || !isFinite(hold) || hold < 0) throw new TypeError('end: opts.hold must be a number >= 0');
    const sc = (ms) => ms / speed;

    clearLive();

    const host = mk('di-host');
    const scrim = mk('di-scrim');
    const drift = mk('di-drift');
    const box = mk('di-end');
    box.textContent = text;
    drift.appendChild(box);
    host.appendChild(scrim);
    host.appendChild(drift);

    const t0 = performance.now();
    document.documentElement.appendChild(host);

    let done;
    const p = new Promise((res) => { done = res; });
    const sess = { host, anims: [], raf: 0, timers: [], done: null, t0 };
    sess.done = done; // so a card taken off before it is shown settles this promise too
    live = sess;
    sess.syncRaf = requestAnimationFrame((ts) => { sess.syncRaf = 0; if (!dead && live === sess) logEvent('end', ts); });
    const anim = (el, frames, options) => {
      const a = el.animate(frames, options);
      sess.anims.push(a);
      return a;
    };
    const enter = sc(END_ENTER_MS);
    const shownAt = enter + sc(hold); // when the promise resolves; the card stays after that

    anim(scrim, [{ opacity: 0 }, { opacity: 1 }], { duration: enter, easing: 'ease-out', fill: 'both' });
    anim(box, [{ opacity: 0, transform: 'scale(.92)' }, { opacity: 1, transform: 'scale(1)' }], { duration: enter, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' });
    anim(drift, [{ transform: 'translateY(0)' }, { transform: 'translateY(' + -FLOAT_PX + 'px)' }], { duration: FLOAT_MS / 2, easing: 'ease-in-out', direction: 'alternate', iterations: Infinity });

    sess.timers.push(setTimeout(() => {
      if (dead || live !== sess) return;
      const finish = sess.done;
      sess.done = null; // already settled: a later clearLive must not settle it again
      finish({ shown: true, ms: Math.round(performance.now() - t0) });
    }, Math.max(0, shownAt - (performance.now() - t0))));
    return p;
  };

  const uninstall = () => {
    dead = true;
    clearLive();
    for (const n of Array.prototype.slice.call(document.querySelectorAll('[data-demo-intro]'))) n.remove();
    if (window.__demoIntro === api) delete window.__demoIntro;
  };

  const style = mk('', 'style');
  style.removeAttribute('class');
  style.textContent = CSS;
  (document.head || document.documentElement).appendChild(style);

  const api = { version: VERSION, play, end, uninstall };
  window.__demoIntro = api;
  eventLog();
  return { installed: true, version: VERSION, reused: false };
}
