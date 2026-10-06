() => {
  /*
   * storyboard 1.1.4: a whole screencast demo as one JSON step list, played by ONE evaluate_script call.
   * Why: a demo recorded through MCP costs a tool call per move, click, caption and pause, and every pause
   * between two calls stays in the video. Here the demo is one array of steps and one call, so the recording has
   * no gaps between calls and making the video costs almost no tokens.
   *
   * Install: paste this whole file's content as the `function` parameter of evaluate_script (one call). It returns
   *   { installed: true, version: '1.1.4', reused: false }   (reused: true when the same version is already there).
   * An older version found on the page (window.__demoStory) is uninstalled first.
   * Installing touches window only: no document, sessionStorage, requestAnimationFrame or performance at install
   * time, all of them inside the functions, so node can install this file in a test with
   * globalThis.window = globalThis.
   *
   * API (window.__demoStory):
   *   __demoStory.version;                                                          // '1.1.4'
   *   __demoStory.validate(steps);                                                 // sync, pure: { ok: true, steps: n }
   *   await __demoStory.run(steps, { endWait });                                   // opts.endWait is ms >= 0, default 3700
   *   __demoStory.pending();                                                        // sync, steps a navigate saved
   *   await __demoStory.resume();                                                  // plays those steps with their opts
   *   __demoStory.uninstall();                                                     // sync, deletes window.__demoStory
   *
   * run() validates first, then plays the steps in order. It resolves { done: true, steps: n, ms, clicks, keys }
   * when every step has played, or { navigated: <url>, at: <i>, remaining: <k> } on a navigate step. A step that
   * throws rejects with Error('storyboard step <i> (<action>): <message>') and leaves the page as it is; when the
   * page has no helper the message is 'storyboard: <action> needs overlay.js installed' or
   * 'storyboard: <action> needs intro.js installed'. validate() throws TypeError('storyboard: steps must be a
   * non-empty array') for a bad steps argument, TypeError('storyboard step <i>: <reason>') for one bad step
   * (<i> is 0-based).
   *
   * Steps: every step is a plain object with exactly one action key; the other keys are that action's options.
   * C is window.__demoCursor (overlay.js) and I is window.__demoIntro (intro.js).
   *   { intro: { mode ('full' | 'problem' | 'solution', default 'full'), issue, ... } }
   *                                            -> await I.play(value); required problem/solution follows mode
   *   { end: {...} }                            -> I.end(value), then hold until endWait ms is up, measured from
   *                                                 the moment before I.end was called (the end card stays on screen)
   *   { caption: 'text' | null, ms, style, karaoke, msPerWord }
   *                                            -> await C.caption(value, opts); null removes the caption
   *   { move: '<sel>', at, ms, scroll }         -> await C.moveTo(value, opts)
   *   { click: '<sel>', after }                 -> await C.click(value, opts); counts one click
   *   { select: '<sel>', text (required), ms }   -> await C.selectText({ within: value, text, ms })
   *   { highlight: '<sel>', text (required), color, height, origin, ms, blend }
   *                                            -> await C.highlight(value, text, rest)
   *   { circle: '<sel>', label, labelAt, seed, pad, color, ms, boil }
   *                                            -> await C.circle(value, opts)
   *   { clear: 'circles' | 'highlights' | 'caption' | 'all' }
   *                                            -> clearCircles(), clearHighlights(), caption(null), or all three
   *   { type: '<sel>', text (required), msPerChar (default 75),
   *     voice ('problem' | 'solution', default 'solution'), sound (default true) }
   *                                            -> focuses the element and types the text (see below)
   *   { key: 'Enter', ms }                       -> await C.key(value, opts); a visual keycap, no real keypress
   *   { wait: 500 }                              -> sleep; a number >= 0
   *   { waitFor: '<sel>', timeout (default 3000) }
   *                                            -> waits for DOM presence, including a hidden match (see below)
   *   { scroll: '<sel>', block (default 'center') }
   *                                            -> el.scrollIntoView({ behavior: 'smooth', block }), sleep 600
   *   { scrollBy: '<container>', y (required), ms (default 600) }
   *                                            -> animate that node's contents by signed CSS px, then await its final write
   *   { js: 'return 1 + 1' }                     -> await new (Object.getPrototypeOf(async function () {}).constructor)(value)()
   *   { navigate: '<url>' }                      -> see the navigation flow below
   *   { panels: 'show' | 'hide' | 'clear' }      -> await window.__demoPanels.show(), hide() or clear() (panels.js);
   *                                                 the panels install hidden, and a navigation hides them again
   * An unknown key, a missing required option, a wrong type or two action keys in one step is a validation error,
   * and so is any string in a step that still contains TODO: that fails with 'storyboard step <i>: replace the TODO
   * placeholder in <key>', so a half-written template never plays. An intro whose highlight is not a substring of its
   *   solution is one too ('storyboard step <i>: intro highlight must be a substring of solution'), the same thing
   *   intro.js throws at play time.
   *
   * waitFor: timeout is a finite number >= 0, in ms. Query immediately; a present node resolves without a pause,
   *   even when timeout is 0. If absent, poll every 50 ms, capped by the remaining monotonic deadline. A scheduled
   *   wake at or beyond the deadline rejects before querying, with 'waitFor <selector> timed out' inside run()'s
   *   indexed runtime error. timeout 0 with no match rejects after the one query. Invalid CSS rejects promptly with
   *   the same runtime wrapper; validate() checks only value types and never queries the page. Presence implies
   *   neither visibility, enabled state nor finished network work. Select the replacement input, not its old wrapper:
   *   [{ click: '#activate', after: 0 }, { waitFor: '#cell input' }, { type: '#cell input', text: '42' }]
   *   Fixed wait steps still provide deliberate pacing.
   *
   * scrollBy: y is finite; ms is finite >= 0. Capture the node, start scrollTop/Left and requested startTop + y once.
   *   Each frame clamps the request and interpolated position to the current max(0, scrollHeight - clientHeight),
   *   using elapsed monotonic time and cosine easing, with scrollTo({ top, left: initialLeft, behavior: 'instant' }).
   *   The final current clamp is written before the next step. ms 0, y 0, no overflow or an already-clamped endpoint
   *   resolve without an animation delay. Detachment or lookup/layout/write/RAF errors reject at the indexed step;
   *   a replacement match is never used. Normal downward scrollers only; app resets and scroll-snap may override
   *   positions. `scroll` reveals a descendant through its ancestors, or the container itself, not its contents;
   *   its 600 ms sleep is pacing, not a native completion guarantee.
   *
   * type: document.querySelector the selector (no match throws 'no element matches <selector>'), focus it, then
   *   walk the text with Intl.Segmenter at granularity 'grapheme'. Every grapheme goes in with
   *   document.execCommand('insertText', false, g), which fires `input` on an <input> and on a contenteditable;
   *   when it returns false the value is set through the native value setter and an InputEvent is dispatched by
   *   hand; on a contenteditable the grapheme is appended as text and the same InputEvent is dispatched by hand;
   *   any other element throws 'type: <selector> is not editable'. When sound is on and the grapheme is not
   *   whitespace, a 'key' event is logged in the next painted frame (the step waits for it), and the step then
   *   sleeps msPerChar ms.
   *
   * Navigation: a navigate step saves { steps: <the steps after this one>, opts } as JSON in
   *   sessionStorage['__demoStory'], starts the navigation in a 50 ms timeout and resolves at once, so the
   *   evaluate_script call returns before the page unloads. The chrome-devtools MCP's navigate_page initScript runs
   *   only on that navigation and not on a later in-page navigation, so after a navigate step the model runs the
   *   one-call installer again on the new page; the installer calls pending() and resume(), and the storyboard
   *   goes on from the step after the navigate.
   *
   * Event log: the page keeps window.__demoEvents = { clock: 'epoch_ms', sync: { kind: 'step', t_ms } | null,
   *   events: [{ t_ms, kind, line? }] }, read back out of sessionStorage['__demoEvents'] when the window has lost
   *   it and created here as { clock: 'epoch_ms', sync: null, events: [] } when sessionStorage has none either, and
   *   mirrored to sessionStorage['__demoEvents'] after every push, the way overlay.js (line 103) and intro.js (line
   *   142) do, so a same-origin navigation keeps the log. t_ms is performance.timeOrigin plus the
   *   requestAnimationFrame timestamp of the frame in which the change is painted, rounded to 0.1 ms. This file
   *   writes 'key' (a grapheme was typed, with line: 'problem' or 'solution', so trim.py sound gives each line its
   *   own voice). overlay.js writes 'click', 'arrive' and 'key', intro.js writes the sync mark and 'key'. Save the log
   *   before screencast_stop with evaluate_script, function () => window.__demoEvents and filePath <the events
   *   file>, and trim.py sound mixes the sounds in from it.
   *
   * The one-call installer, for a page whose Content Security Policy allows eval and the fetch: run this as one
   *   evaluate_script call after `trim.py serve`, which serves the skill's scripts/ directory on that address. It
   *   installs overlay.js, intro.js, this file and panels.js (each called with { base }; panels.js loads its footer
   *   module from there) and resumes the steps a navigate saved. A page whose CSP forbids eval or the fetch needs
   *   the four files pasted instead, panels.js called with { base }.
   *   async () => { const base = 'http://127.0.0.1:8765/'; const load = async (f) => (0, eval)('(' + await (await fetch(base + f, { cache: 'no-store' })).text() + ')')({ base }); const r = { overlay: await load('overlay.js'), intro: await load('intro.js'), story: await load('storyboard.js'), panels: await load('panels.js') }; if (window.__demoStory.pending()) r.resumed = await window.__demoStory.resume(); return r; }
   */
  const VERSION = '1.1.4';
  const END_WAIT_MS = 3700; // the end card holds this long from the moment end() is called: the user asked for 3 s
  const TYPE_MS_PER_CHAR = 75, SCROLL_MS = 600, NAVIGATE_MS = 50;
  const WAIT_FOR_TIMEOUT_MS = 3000, WAIT_FOR_POLL_MS = 50;
  const STEPS_KEY = '__demoStory', EVENTS_KEY = '__demoEvents';

  const prev = window.__demoStory;
  if (prev && prev.version === VERSION) return { installed: true, version: VERSION, reused: true };
  if (prev && typeof prev.uninstall === 'function') prev.uninstall();

  // Value types. Every type carries the words validate() puts in a message, so a bad step names what was wrong.
  const T = {
    selector: { name: 'a non-empty string selector', ok: (v) => typeof v === 'string' && v !== '' },
    string: { name: 'a string', ok: (v) => typeof v === 'string' },
    label: { name: 'a string label', ok: (v) => typeof v === 'string' },
    text: { name: 'a non-empty string', ok: (v) => typeof v === 'string' && v !== '' },
    anyText: { name: 'a string', ok: (v) => typeof v === 'string' },
    caption: { name: 'a string or null', ok: (v) => v === null || typeof v === 'string' },
    object: { name: 'an object', ok: (v) => !!v && typeof v === 'object' && !Array.isArray(v) },
    number: { name: 'a finite number', ok: (v) => typeof v === 'number' && Number.isFinite(v) },
    ms: { name: 'a number >= 0', ok: (v) => typeof v === 'number' && Number.isFinite(v) && v >= 0 },
    bool: { name: 'true or false', ok: (v) => typeof v === 'boolean' },
    at: { name: 'an [x, y] pair', ok: (v) => Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === 'number') },
    voice: { name: "'problem' or 'solution'", ok: (v) => v === 'problem' || v === 'solution' },
    what: { name: "'circles', 'highlights', 'caption' or 'all'", ok: (v) => v === 'circles' || v === 'highlights' || v === 'caption' || v === 'all' },
    boil: { name: 'a boolean', ok: (v) => typeof v === 'boolean' },
    panels: { name: "'show', 'hide' or 'clear'", ok: (v) => v === 'show' || v === 'hide' || v === 'clear' },
  };

  // The whole step vocabulary: one action key per step, its other keys are the options it lists here.
  const ACTIONS = {
    intro: { value: T.object, opts: {} },
    end: { value: T.object, opts: {} },
    caption: { value: T.caption, opts: { ms: T.ms, style: T.string, karaoke: T.bool, msPerWord: T.number } },
    move: { value: T.selector, opts: { at: T.at, ms: T.ms, scroll: T.bool } },
    click: { value: T.selector, opts: { after: T.ms } },
    select: { value: T.selector, needs: ['text'], opts: { text: T.text, ms: T.ms } },
    highlight: { value: T.selector, needs: ['text'], opts: { text: T.text, color: T.string, height: T.number, origin: T.string, ms: T.ms, blend: T.string } },
    circle: { value: T.selector, opts: { label: T.label, labelAt: T.string, seed: T.number, pad: T.number, color: T.string, ms: T.ms, boil: T.boil } },
    clear: { value: T.what, opts: {} },
    type: { value: T.selector, needs: ['text'], opts: { text: T.anyText, msPerChar: T.number, voice: T.voice, sound: T.bool } },
    key: { value: T.string, opts: { ms: T.ms } },
    wait: { value: T.ms, opts: {} },
    waitFor: { value: T.selector, opts: { timeout: T.ms } },
    scroll: { value: T.selector, opts: { block: T.string } },
    scrollBy: { value: T.selector, needs: ['y'], opts: { y: T.number, ms: T.ms } },
    js: { value: T.string, opts: {} },
    navigate: { value: T.string, opts: {} },
    panels: { value: T.panels, opts: {} },
  };

  const now = () => performance.now();
  const sleep = (ms) => new Promise((res) => setTimeout(res, ms));
  const actionOf = (step) => Object.keys(step).find((k) => k in ACTIONS);
  const message = (e) => (e && typeof e.message === 'string' && e.message ? e.message : String(e));
  const pick = (step, keys) => {
    const out = {};
    for (const k of keys) if (step[k] !== undefined) out[k] = step[k];
    return out;
  };
  const cursorFor = (action) => {
    const C = window.__demoCursor;
    if (!C) throw new Error('storyboard: ' + action + ' needs overlay.js installed');
    return C;
  };
  const introFor = (action) => {
    const I = window.__demoIntro;
    if (!I) throw new Error('storyboard: ' + action + ' needs intro.js installed');
    return I;
  };

  // Event log (see the header). Same shape as overlay.js and intro.js use, mirrored the same way, and read back out
  // of sessionStorage the same way when a navigation has left a fresh window behind.
  const eventLog = () => {
    let ev = window.__demoEvents;
    if (!ev || typeof ev !== 'object' || !Array.isArray(ev.events)) {
      ev = null;
      try { ev = JSON.parse(sessionStorage.getItem(EVENTS_KEY) || 'null'); } catch (_) { ev = null; }
      if (!ev || typeof ev !== 'object' || !Array.isArray(ev.events)) ev = { clock: 'epoch_ms', sync: null, events: [] };
      window.__demoEvents = ev;
    }
    return ev;
  };
  const pushEvent = (e) => {
    const ev = eventLog();
    ev.events.push(e);
    try { sessionStorage.setItem(EVENTS_KEY, JSON.stringify(ev)); } catch (_) { /* storage blocked */ }
  };
  const logKey = (voice) => new Promise((res) => requestAnimationFrame((ts) => {
    pushEvent({ t_ms: Math.round((performance.timeOrigin + ts) * 10) / 10, kind: 'key', line: voice });
    res();
  }));

  const optionsOf = (opts) => {
    const o = opts == null ? {} : opts;
    if (typeof o !== 'object') throw new TypeError('storyboard: opts must be an object');
    const endWait = o.endWait === undefined ? END_WAIT_MS : o.endWait;
    if (typeof endWait !== 'number' || !Number.isFinite(endWait) || endWait < 0) {
      throw new TypeError('storyboard: opts.endWait must be a number >= 0');
    }
    return { endWait };
  };

  // TODO guard for templates (see the header): every string in the step is checked, at any depth, because the intro
  // and end payloads are nested objects and a half-written template is exactly what must never play. The message
  // names the step's own top-level key that holds the offending string, so a TODO inside `intro` reports `in intro`.
  // Plain objects and arrays are walked; functions and other non-objects are not, and `seen` stops a cyclic step
  // (the array comes straight from the model) from looping.
  const hasTodo = (v, seen) => {
    if (typeof v === 'string') return v.indexOf('TODO') !== -1;
    if (!v || typeof v !== 'object') return false;
    if (seen.indexOf(v) !== -1) return false;
    seen.push(v);
    if (Array.isArray(v)) return v.some((x) => hasTodo(x, seen));
    return Object.keys(v).some((k) => hasTodo(v[k], seen));
  };

  function validate(steps) {
    if (!Array.isArray(steps) || steps.length === 0) throw new TypeError('storyboard: steps must be a non-empty array');
    for (let i = 0; i < steps.length; i++) {
      const step = steps[i];
      if (!step || typeof step !== 'object' || Array.isArray(step)) throw new TypeError('storyboard step ' + i + ': a step must be a plain object');
      const keys = Object.keys(step);
      for (const k of keys) {
        if (hasTodo(step[k], [])) {
          throw new TypeError('storyboard step ' + i + ': replace the TODO placeholder in ' + k);
        }
      }
      const action = keys.find((k) => k in ACTIONS);
      if (action === undefined) throw new TypeError('storyboard step ' + i + ': unknown action ' + JSON.stringify(keys[0]));
      const spec = ACTIONS[action];
      // The action is the first action key in step order; every other key is one of its options. `scroll` is both an
      // action and a `move` option, so it only counts as a second action when it is not an option of this one.
      const others = keys.filter((k) => k !== action);
      if (others.some((k) => k in ACTIONS && !spec.opts[k])) {
        throw new TypeError('storyboard step ' + i + ': two actions in one step (' + [action].concat(others.filter((k) => k in ACTIONS)).join(', ') + ')');
      }
      if (!spec.value.ok(step[action])) throw new TypeError('storyboard step ' + i + ': ' + action + ' needs ' + spec.value.name);
      for (const k of spec.needs || []) {
        if (step[k] === undefined) throw new TypeError('storyboard step ' + i + ': ' + action + ' needs a ' + k);
      }
      for (const k of others) {
        const type = spec.opts[k];
        if (!type) throw new TypeError('storyboard step ' + i + ': unknown option ' + JSON.stringify(k) + ' for ' + action);
        if (!type.ok(step[k])) throw new TypeError('storyboard step ' + i + ': ' + k + ' must be ' + type.name);
      }
      // intro.js takes the intro payload whole and throws on a highlight that is not in its solution, so the check
      // belongs here too: a storyboard that passes validate() can then always play.
      if (action === 'intro') {
        const p = step.intro;
        const mode = p.mode === undefined ? 'full' : p.mode;
        const fail = (reason) => { throw new TypeError('storyboard step ' + i + ': intro ' + reason); };
        if (!['full', 'problem', 'solution'].includes(mode)) fail("mode must be 'full', 'problem' or 'solution'");
        for (const key of ['issue'].concat(mode === 'full' ? ['problem', 'solution'] : [mode])) {
          if (typeof p[key] !== 'string' || p[key].trim() === '') fail(key + ' must be a non-empty string');
        }
        if (p.speed !== undefined && (typeof p.speed !== 'number' || !Number.isFinite(p.speed) || p.speed <= 0)) fail('speed must be a finite number > 0');
        if (p.hold !== undefined && !T.ms.ok(p.hold)) fail('hold must be a finite number >= 0');
        if ('metric' in p) fail('metric is not supported');
        if (mode === 'problem') {
          if (p.highlight !== undefined) fail('highlight is not allowed in problem mode');
        }
        if (typeof p.solution === 'string' && typeof p.highlight === 'string' && p.solution.indexOf(p.highlight) < 0) {
          throw new TypeError('storyboard step ' + i + ': intro highlight must be a substring of solution');
        }
      }
    }
    return { ok: true, steps: steps.length };
  }

  // One step of typing: the page sees a real `input` event per grapheme, so React and plain listeners both work.
  async function typeInto(step, tally) {
    const el = document.querySelector(step.type);
    if (!el) throw new Error('no element matches ' + step.type);
    el.focus();
    const perChar = step.msPerChar === undefined ? TYPE_MS_PER_CHAR : step.msPerChar;
    const voice = step.voice === undefined ? 'solution' : step.voice;
    const sound = step.sound === undefined ? true : step.sound;
    const seg = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
    for (const part of seg.segment(step.text)) {
      const g = part.segment;
      if (!document.execCommand('insertText', false, g)) {
        const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
        if (desc && desc.set) desc.set.call(el, el.value + g);
        else if (el.isContentEditable) el.append(g); // a contenteditable has no value: the grapheme is appended as text
        else throw new Error('type: ' + step.type + ' is not editable');
        el.dispatchEvent(new InputEvent('input', { bubbles: true, data: g, inputType: 'insertText' }));
      }
      if (sound && g.trim() !== '') { await logKey(voice); tally.keys++; }
      await sleep(perChar);
    }
  }

  async function waitFor(step) {
    const timeout = step.timeout === undefined ? WAIT_FOR_TIMEOUT_MS : step.timeout;
    const deadline = now() + timeout;
    if (document.querySelector(step.waitFor)) return;
    while (true) {
      const remaining = deadline - now();
      if (remaining <= 0) throw new Error('waitFor ' + step.waitFor + ' timed out');
      await sleep(Math.min(WAIT_FOR_POLL_MS, remaining));
      // A delayed timer must not accept a node that became present after the allowed deadline.
      if (now() >= deadline) throw new Error('waitFor ' + step.waitFor + ' timed out');
      if (document.querySelector(step.waitFor)) return;
    }
  }

  async function scrollBy(step) {
    const el = document.querySelector(step.scrollBy);
    if (!el) throw new Error('no element matches ' + step.scrollBy);
    const connected = () => {
      if (!el.isConnected) throw new Error('scrollBy ' + step.scrollBy + ' detached');
    };
    connected();
    const start = el.scrollTop, left = el.scrollLeft, requested = start + step.y;
    const ms = step.ms === undefined ? SCROLL_MS : step.ms;
    const clamp = (v, max) => Math.min(max, Math.max(0, v));
    const initialMax = Math.max(0, el.scrollHeight - el.clientHeight);
    const immediate = ms === 0 || step.y === 0 || initialMax === 0 || clamp(requested, initialMax) === start;
    const started = now();
    return new Promise((resolve, reject) => {
      const tick = () => {
        try {
          connected();
          const max = Math.max(0, el.scrollHeight - el.clientHeight);
          const destination = clamp(requested, max);
          const t = immediate ? 1 : Math.min(1, Math.max(0, (now() - started) / ms));
          const eased = 0.5 - Math.cos(t * Math.PI) / 2;
          const top = t >= 1 ? destination : clamp(start + (destination - start) * eased, max);
          connected();
          el.scrollTo({ top, left, behavior: 'instant' });
          if (t >= 1) resolve();
          else requestAnimationFrame(tick);
        } catch (e) { reject(e); }
      };
      tick();
    });
  }

  async function play(action, step, options, tally) {
    switch (action) {
      case 'intro':
        await introFor(action).play(step.intro);
        return;
      case 'end': {
        const I = introFor(action), t = now();
        await I.end(step.end);
        await sleep(Math.max(0, options.endWait - (now() - t)));
        return;
      }
      case 'caption':
        await cursorFor(action).caption(step.caption, pick(step, ['ms', 'style', 'karaoke', 'msPerWord']));
        return;
      case 'move':
        await cursorFor(action).moveTo(step.move, pick(step, ['at', 'ms', 'scroll']));
        return;
      case 'click':
        await cursorFor(action).click(step.click, pick(step, ['after']));
        tally.clicks++;
        return;
      case 'select':
        await cursorFor(action).selectText({ within: step.select, text: step.text, ms: step.ms });
        return;
      case 'highlight':
        await cursorFor(action).highlight(step.highlight, step.text, pick(step, ['color', 'height', 'origin', 'ms', 'blend']));
        return;
      case 'circle':
        await cursorFor(action).circle(step.circle, pick(step, ['label', 'labelAt', 'seed', 'pad', 'color', 'ms', 'boil']));
        return;
      case 'clear': {
        const C = cursorFor(action);
        if (step.clear === 'circles') C.clearCircles();
        else if (step.clear === 'highlights') C.clearHighlights();
        else if (step.clear === 'caption') await C.caption(null);
        else { C.clearCircles(); C.clearHighlights(); await C.caption(null); }
        return;
      }
      case 'type':
        await typeInto(step, tally);
        return;
      case 'key':
        await cursorFor(action).key(step.key, pick(step, ['ms']));
        return;
      case 'wait':
        await sleep(step.wait);
        return;
      case 'waitFor':
        await waitFor(step);
        return;
      case 'scroll': {
        const el = document.querySelector(step.scroll);
        if (!el) throw new Error('no element matches ' + step.scroll);
        el.scrollIntoView({ behavior: 'smooth', block: step.block === undefined ? 'center' : step.block });
        await sleep(SCROLL_MS);
        return;
      }
      case 'scrollBy':
        await scrollBy(step);
        return;
      case 'js':
        await new (Object.getPrototypeOf(async function () {}).constructor)(step.js)();
        return;
      case 'panels': {
        const P = window.__demoPanels;
        if (!P) throw new Error('storyboard: panels needs panels.js installed');
        await P[step.panels]();
        return;
      }
      default:
        throw new Error('unknown action ' + action);
    }
  }

  async function run(steps, opts) {
    const info = validate(steps);
    const options = optionsOf(opts);
    const started = now();
    const tally = { clicks: 0, keys: 0 };
    for (let i = 0; i < steps.length; i++) {
      const step = steps[i];
      const action = actionOf(step);
      if (action === 'navigate') {
        const rest = steps.slice(i + 1);
        try { sessionStorage.setItem(STEPS_KEY, JSON.stringify({ steps: rest, opts: options })); } catch (_) { /* storage blocked */ }
        setTimeout(() => { location.href = step.navigate; }, NAVIGATE_MS); // the call returns before the page goes
        return { navigated: step.navigate, at: i, remaining: rest.length };
      }
      try {
        await play(action, step, options, tally);
      } catch (e) {
        throw new Error('storyboard step ' + i + ' (' + action + '): ' + message(e));
      }
    }
    return { done: true, steps: info.steps, ms: Math.round(now() - started), clicks: tally.clicks, keys: tally.keys };
  }

  function pending() {
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(STEPS_KEY) || 'null'); } catch (_) { saved = null; }
    return saved && Array.isArray(saved.steps) ? saved.steps.length : 0;
  }

  async function resume() {
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(STEPS_KEY) || 'null'); } catch (_) { saved = null; }
    const nothing = { done: true, steps: 0, ms: 0, clicks: 0, keys: 0 };
    if (!saved || !Array.isArray(saved.steps) || saved.steps.length === 0) return nothing;
    try { sessionStorage.removeItem(STEPS_KEY); } catch (_) { /* storage blocked */ }
    return run(saved.steps, saved.opts || {});
  }

  const uninstall = () => { if (window.__demoStory === api) delete window.__demoStory; };

  const api = { version: VERSION, validate, run, pending, resume, uninstall };
  window.__demoStory = api;
  return { installed: true, version: VERSION, reused: false };
}
