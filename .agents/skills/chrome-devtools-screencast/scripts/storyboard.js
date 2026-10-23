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
 *   writes 'key' (a grapheme was typed, with line: 'problem' or 'solution', so trim.mjs sound gives each line its
 *   own voice). overlay.js writes 'click', 'arrive' and 'key', intro.js writes the sync mark and 'key'. Save the log
 *   before screencast_stop with evaluate_script, function () => window.__demoEvents and filePath <the events
 *   file>, and trim.mjs sound mixes the sounds in from it.
 *
 * The one-call installer, for a page whose Content Security Policy allows eval and the fetch: run this as one
 *   evaluate_script call after `trim.mjs serve`, which serves the skill's scripts/ directory on that address. It
 *   installs overlay.js, intro.js, this file and panels.js (each called with { base }; panels.js loads its footer
 *   module from there) and resumes the steps a navigate saved. A page whose CSP forbids eval or the fetch needs
 *   the four files pasted instead, panels.js called with { base }.
 *   async () => { const base = 'http://127.0.0.1:8765/'; const load = async (f) => (0, eval)('(' + await (await fetch(base + f, { cache: 'no-store' })).text() + ')')({ base }); const r = { overlay: await load('overlay.js'), intro: await load('intro.js'), story: await load('storyboard.js'), panels: await load('panels.js') }; if (window.__demoStory.pending()) r.resumed = await window.__demoStory.resume(); return r; }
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

  // tooling/skill/story-browser/src/installer.ts
  var installer_exports = {};
  __export(installer_exports, {
    default: () => installStory
  });

  // tooling/skill/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }
  function decode(candidate, guard) {
    return guard(candidate) ? { ok: true, value: candidate } : { ok: false, error: "Input does not satisfy the required structure" };
  }

  // tooling/skill/story-browser/src/validation.ts
  function requiredSpec(action) {
    const spec = ACTIONS[action];
    if (!spec) throw new Error("Unknown storyboard action");
    return spec;
  }
  var T = {
    selector: {
      name: "a non-empty string selector",
      ok: (v) => typeof v === "string" && v !== ""
    },
    string: { name: "a string", ok: (v) => typeof v === "string" },
    label: { name: "a string label", ok: (v) => typeof v === "string" },
    text: {
      name: "a non-empty string",
      ok: (v) => typeof v === "string" && v !== ""
    },
    anyText: { name: "a string", ok: (v) => typeof v === "string" },
    caption: {
      name: "a string or null",
      ok: (v) => v === null || typeof v === "string"
    },
    object: {
      name: "an object",
      ok: (v) => v !== null && typeof v === "object" && !Array.isArray(v)
    },
    number: {
      name: "a finite number",
      ok: (v) => typeof v === "number" && Number.isFinite(v)
    },
    ms: {
      name: "a number >= 0",
      ok: (v) => typeof v === "number" && Number.isFinite(v) && v >= 0
    },
    bool: { name: "true or false", ok: (v) => typeof v === "boolean" },
    at: {
      name: "an [x, y] pair",
      ok: (v) => Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === "number")
    },
    voice: {
      name: "'problem' or 'solution'",
      ok: (v) => v === "problem" || v === "solution"
    },
    what: {
      name: "'circles', 'highlights', 'caption' or 'all'",
      ok: (v) => v === "circles" || v === "highlights" || v === "caption" || v === "all"
    },
    boil: { name: "a boolean", ok: (v) => typeof v === "boolean" },
    panels: {
      name: "'show', 'hide' or 'clear'",
      ok: (v) => v === "show" || v === "hide" || v === "clear"
    }
  };
  var ACTIONS = {
    intro: { value: T.object, opts: {} },
    end: { value: T.object, opts: {} },
    caption: {
      value: T.caption,
      opts: { ms: T.ms, style: T.string, karaoke: T.bool, msPerWord: T.number }
    },
    move: { value: T.selector, opts: { at: T.at, ms: T.ms, scroll: T.bool } },
    click: { value: T.selector, opts: { after: T.ms } },
    select: {
      value: T.selector,
      needs: ["text"],
      opts: { text: T.text, ms: T.ms }
    },
    highlight: {
      value: T.selector,
      needs: ["text"],
      opts: {
        text: T.text,
        color: T.string,
        height: T.number,
        origin: T.string,
        ms: T.ms,
        blend: T.string
      }
    },
    circle: {
      value: T.selector,
      opts: {
        label: T.label,
        labelAt: T.string,
        seed: T.number,
        pad: T.number,
        color: T.string,
        ms: T.ms,
        boil: T.boil
      }
    },
    clear: { value: T.what, opts: {} },
    type: {
      value: T.selector,
      needs: ["text"],
      opts: {
        text: T.anyText,
        msPerChar: T.number,
        voice: T.voice,
        sound: T.bool
      }
    },
    key: { value: T.string, opts: { ms: T.ms } },
    wait: { value: T.ms, opts: {} },
    waitFor: { value: T.selector, opts: { timeout: T.ms } },
    scroll: { value: T.selector, opts: { block: T.string } },
    scrollBy: {
      value: T.selector,
      needs: ["y"],
      opts: { y: T.number, ms: T.ms }
    },
    js: { value: T.string, opts: {} },
    navigate: { value: T.string, opts: {} },
    panels: { value: T.panels, opts: {} }
  };
  var hasTodo = (v, seen) => {
    if (typeof v === "string") return v.indexOf("TODO") !== -1;
    if (v === null || typeof v !== "object") return false;
    if (seen.indexOf(v) !== -1) return false;
    seen.push(v);
    return Array.isArray(v) ? v.some((x) => hasTodo(x, seen)) : Object.keys(v).some((k) => isRecord(v) && hasTodo(v[k], seen));
  };
  function checkSteps(steps) {
    if (!Array.isArray(steps) || steps.length === 0)
      throw new TypeError("storyboard: steps must be a non-empty array");
    for (let i = 0; i < steps.length; i++) {
      const step = steps[i];
      if (!isRecord(step))
        throw new TypeError(
          "storyboard step " + String(i) + ": a step must be a plain object"
        );
      const keys = Object.keys(step);
      for (const k of keys) {
        if (hasTodo(step[k], [])) {
          throw new TypeError(
            "storyboard step " + String(i) + ": replace the TODO placeholder in " + k
          );
        }
      }
      const action = keys.find((k) => k in ACTIONS);
      if (action === void 0)
        throw new TypeError(
          "storyboard step " + String(i) + ": unknown action " + JSON.stringify(keys[0])
        );
      const spec = requiredSpec(action);
      const others = keys.filter((k) => k !== action);
      if (others.some((k) => k in ACTIONS && !spec.opts[k])) {
        throw new TypeError(
          "storyboard step " + String(i) + ": two actions in one step (" + [action].concat(others.filter((k) => k in ACTIONS)).join(", ") + ")"
        );
      }
      if (!spec.value.ok(step[action]))
        throw new TypeError(
          "storyboard step " + String(i) + ": " + action + " needs " + spec.value.name
        );
      for (const k of spec.needs || []) {
        if (step[k] === void 0)
          throw new TypeError(
            "storyboard step " + String(i) + ": " + action + " needs a " + k
          );
      }
      for (const k of others) {
        const type = spec.opts[k];
        if (!type)
          throw new TypeError(
            "storyboard step " + String(i) + ": unknown option " + JSON.stringify(k) + " for " + action
          );
        if (!type.ok(step[k]))
          throw new TypeError(
            "storyboard step " + String(i) + ": " + k + " must be " + type.name
          );
      }
      if (action === "intro") {
        const p = step["intro"];
        if (!isRecord(p))
          throw new TypeError("storyboard: intro must be an object");
        const mode = p["mode"] === void 0 ? "full" : p["mode"];
        const fail = (reason) => {
          throw new TypeError(
            "storyboard step " + String(i) + ": intro " + reason
          );
        };
        if (mode !== "full" && mode !== "problem" && mode !== "solution")
          fail("mode must be 'full', 'problem' or 'solution'");
        for (const key of ["issue"].concat(
          mode === "full" ? ["problem", "solution"] : [typeof mode === "string" ? mode : "full"]
        )) {
          if (typeof p[key] !== "string" || p[key].trim() === "")
            fail(key + " must be a non-empty string");
        }
        if (p["speed"] !== void 0 && (typeof p["speed"] !== "number" || !Number.isFinite(p["speed"]) || p["speed"] <= 0))
          fail("speed must be a finite number > 0");
        if (p["hold"] !== void 0 && !T.ms.ok(p["hold"]))
          fail("hold must be a finite number >= 0");
        if ("metric" in p) fail("metric is not supported");
        if (mode === "problem" && p["highlight"] !== void 0)
          fail("highlight is not allowed in problem mode");
        if (typeof p["solution"] === "string" && typeof p["highlight"] === "string" && p["solution"].indexOf(p["highlight"]) < 0) {
          throw new TypeError(
            "storyboard step " + String(i) + ": intro highlight must be a substring of solution"
          );
        }
      }
    }
    return;
  }
  var stepsGuard = (value) => {
    checkSteps(value);
    return true;
  };
  function decodeSteps(value) {
    const result = decode(value, stepsGuard);
    if (!result.ok) throw new TypeError(result.error);
    return result.value;
  }
  function validate(value) {
    return { ok: true, steps: decodeSteps(value).length };
  }
  var isLooseNull = (value) => value === null || typeof value === "undefined";
  function optionsOf(value) {
    const opts = isLooseNull(value) ? {} : value;
    if (typeof opts !== "object" || opts === null)
      throw new TypeError("storyboard: opts must be an object");
    const read = () => Reflect.get(opts, "endWait");
    const endWait = read() === void 0 ? 3700 : read();
    if (typeof endWait !== "number" || !Number.isFinite(endWait) || endWait < 0)
      throw new TypeError("storyboard: opts.endWait must be a number >= 0");
    return { endWait };
  }
  function actionOf(step) {
    const action = Object.keys(step).find((key) => key in ACTIONS);
    if (action === void 0) throw new Error("Unknown storyboard action");
    return action;
  }

  // tooling/skill/story-browser/src/runtime-log.ts
  function log(value) {
    return isRecord(value) && Array.isArray(value["events"]);
  }
  function logKey(voice, ts) {
    let events = window.__demoEvents;
    if (!log(events)) {
      try {
        const saved = JSON.parse(
          sessionStorage.getItem("__demoEvents") || "null"
        );
        events = saved;
      } catch {
        events = null;
      }
      if (!log(events)) events = { clock: "epoch_ms", sync: null, events: [] };
      window.__demoEvents = events;
    }
    if (!log(events)) throw new Error("Missing event array");
    events.events.push({
      t_ms: Math.round((performance.timeOrigin + ts) * 10) / 10,
      kind: "key",
      line: voice
    });
    try {
      sessionStorage.setItem("__demoEvents", JSON.stringify(events));
    } catch {
    }
  }

  // tooling/skill/contracts/src/coercion/index.ts
  function isFunction(value) {
    return typeof value === "function";
  }
  function nativeFunction(source, key) {
    const value = Reflect.get(source, key);
    if (!isFunction(value)) throw new TypeError("Native function unavailable");
    return value;
  }
  var apply = nativeFunction(Function.prototype, "apply");
  var concat = nativeFunction(String.prototype, "concat");
  var callableMarker = new Error("owned callable probe");
  var probeArguments = {
    get length() {
      throw callableMarker;
    }
  };
  function callable(value) {
    try {
      Reflect.apply(apply, value, [void 0, probeArguments]);
    } catch (error) {
      return error === callableMarker;
    }
    return false;
  }
  function reference(value) {
    return Object(value) === value;
  }
  function templateText(value) {
    const result = Reflect.apply(concat, "", [value]);
    if (typeof result !== "string")
      throw new TypeError("Native text function returned no string");
    return result;
  }
  function unavailable() {
    templateText(/* @__PURE__ */ Object.create(null));
    throw new TypeError("Native conversion unexpectedly accepted no primitive");
  }
  function concatenationText(value) {
    if (!reference(value)) return templateText(value);
    const hook = Reflect.get(value, Symbol.toPrimitive);
    if (hook !== void 0 && hook !== null) {
      if (!callable(hook)) {
        return templateText(
          new Proxy(value, {
            get(target, key, receiver) {
              return key === Symbol.toPrimitive ? hook : Reflect.get(target, key, receiver);
            }
          })
        );
      }
      const result = Reflect.apply(hook, value, ["default"]);
      return reference(result) ? unavailable() : templateText(result);
    }
    for (const key of ["valueOf", "toString"]) {
      const method = Reflect.get(value, key);
      if (callable(method)) {
        const result = Reflect.apply(method, value, []);
        if (!reference(result)) return templateText(result);
      }
    }
    return unavailable();
  }

  // tooling/skill/story-browser/src/runtime-input.ts
  function call(method, receiver, args) {
    const result = Reflect.apply(Reflect.apply, Reflect, [
      method,
      receiver,
      args
    ]);
    return result;
  }
  function field(value, key) {
    if (value === null || value === void 0)
      throw new TypeError("Cannot read properties of " + String(value));
    return Reflect.get(Object(value), key, value);
  }
  function number(value) {
    const result = call(Math.max, Math, [value]);
    if (typeof result !== "number")
      throw new TypeError("Native number operation returned no number");
    return result;
  }
  var reference2 = (value) => Object(value) === value;
  function primitive(value) {
    if (reference2(value)) {
      const hook = field(value, Symbol.toPrimitive);
      if (hook === void 0 || hook === null) {
        for (const key of ["valueOf", "toString"]) {
          const method = field(value, key);
          if (typeof method === "function") {
            const result = call(method, value, []);
            if (!reference2(result)) return primitive(result);
          }
        }
      } else {
        const result = call(hook, value, ["default"]);
        if (!reference2(result)) return primitive(result);
      }
      concatenationText(/* @__PURE__ */ Object.create(null));
      throw new TypeError("Native conversion unexpectedly returned");
    }
    if (value === null || value === void 0 || typeof value === "string" || typeof value === "number" || typeof value === "bigint" || typeof value === "boolean" || typeof value === "symbol")
      return value;
    throw new TypeError("Primitive unavailable");
  }
  function add(left, value) {
    const right = primitive(value);
    return typeof right === "string" ? String(left) + right : left + number(right);
  }
  var sleep = (ms) => new Promise((resolve) => {
    call(setTimeout, globalThis, [resolve, ms]);
  });

  // tooling/skill/story-browser/src/actions.ts
  async function typeInto(step, tally) {
    const el = call(field(document, "querySelector"), document, [step["type"]]);
    if (!Boolean(el))
      throw new Error("no element matches " + concatenationText(step["type"]));
    const focus = field(el, "focus");
    call(focus, el, []);
    const perChar = step["msPerChar"] === void 0 ? 75 : step["msPerChar"], voice = step["voice"] === void 0 ? "solution" : step["voice"], sound = step["sound"] === void 0 ? true : step["sound"];
    const segmenter = new Intl.Segmenter(void 0, { granularity: "grapheme" });
    for (const part of segmenter.segment(templateText(step["text"]))) {
      const g = part.segment;
      if (!document.execCommand("insertText", false, g)) {
        const prototype = Object.getPrototypeOf(Object(el));
        const desc = typeof prototype === "object" && prototype !== null ? Object.getOwnPropertyDescriptor(prototype, "value") : void 0;
        const setter = desc ? Reflect.get(desc, "set") : void 0;
        if (typeof setter === "function")
          Reflect.apply(setter, el, [concatenationText(field(el, "value")) + g]);
        else if (Boolean(field(el, "isContentEditable")))
          call(field(el, "append"), el, [g]);
        else
          throw new Error(
            "type: " + concatenationText(step["type"]) + " is not editable"
          );
        call(field(el, "dispatchEvent"), el, [
          new InputEvent("input", {
            bubbles: true,
            data: g,
            inputType: "insertText"
          })
        ]);
      }
      if (Boolean(sound) && g.trim() !== "") {
        await new Promise(
          (resolve) => requestAnimationFrame((ts) => {
            logKey(voice, ts);
            resolve();
          })
        );
        tally.keys++;
      }
      await sleep(perChar);
    }
  }
  async function waitFor(step) {
    const timeout = step["timeout"] === void 0 ? 3e3 : step["timeout"], deadline = add(performance.now(), timeout);
    if (Boolean(call(field(document, "querySelector"), document, [step["waitFor"]])))
      return;
    for (; ; ) {
      const remaining = number(deadline) - performance.now();
      if (remaining <= 0)
        throw new Error(
          "waitFor " + concatenationText(step["waitFor"]) + " timed out"
        );
      await sleep(Math.min(50, remaining));
      if (performance.now() >= number(deadline))
        throw new Error(
          "waitFor " + concatenationText(step["waitFor"]) + " timed out"
        );
      if (Boolean(
        call(field(document, "querySelector"), document, [step["waitFor"]])
      ))
        return;
    }
  }
  async function scrollBy(step) {
    const el = call(field(document, "querySelector"), document, [
      step["scrollBy"]
    ]);
    if (!Boolean(el))
      throw new Error(
        "no element matches " + concatenationText(step["scrollBy"])
      );
    const connected = () => {
      if (!Boolean(field(el, "isConnected")))
        throw new Error(
          "scrollBy " + concatenationText(step["scrollBy"]) + " detached"
        );
    };
    connected();
    const start = number(field(el, "scrollTop")), left = field(el, "scrollLeft"), requested = add(start, step["y"]), ms = step["ms"] === void 0 ? 600 : step["ms"];
    const clamp = (v, max) => Math.min(max, Math.max(0, v));
    const initialMax = Math.max(
      0,
      number(field(el, "scrollHeight")) - number(field(el, "clientHeight"))
    ), immediate = ms === 0 || step["y"] === 0 || initialMax === 0 || clamp(number(requested), initialMax) === start, started = performance.now();
    return new Promise((resolve, reject) => {
      const tick = () => {
        try {
          connected();
          const max = Math.max(
            0,
            number(field(el, "scrollHeight")) - number(field(el, "clientHeight"))
          ), destination = clamp(number(requested), max);
          const t = immediate ? 1 : Math.min(
            1,
            Math.max(0, (performance.now() - started) / number(ms))
          ), eased = 0.5 - Math.cos(t * Math.PI) / 2;
          const top = t >= 1 ? destination : clamp(start + (destination - start) * eased, max);
          connected();
          call(field(el, "scrollTo"), el, [{ top, left, behavior: "instant" }]);
          if (t >= 1) resolve();
          else requestAnimationFrame(tick);
        } catch (error) {
          call(reject, void 0, [error]);
        }
      };
      tick();
    });
  }

  // tooling/skill/story-browser/src/playback.ts
  var cursorFor = (action) => {
    const cursor = window.__demoCursor;
    if (!cursor)
      throw new Error("storyboard: " + action + " needs overlay.js installed");
    return cursor;
  };
  var introFor = (action) => {
    const intro = window.__demoIntro;
    if (!intro)
      throw new Error("storyboard: " + action + " needs intro.js installed");
    return intro;
  };
  function pick(step, keys) {
    const output = {};
    for (const key of keys) if (step[key] !== void 0) output[key] = step[key];
    return output;
  }
  async function play(action, step, options, tally) {
    switch (action) {
      case "intro":
        await introFor(action).play(step["intro"]);
        return;
      case "end": {
        const intro = introFor(action), started = performance.now();
        await intro.end(step["end"]);
        await sleep(Math.max(0, options.endWait - (performance.now() - started)));
        return;
      }
      case "caption": {
        const c = cursorFor(action);
        await call(field(c, "caption"), c, [
          step["caption"],
          pick(step, ["ms", "style", "karaoke", "msPerWord"])
        ]);
        return;
      }
      case "move": {
        const c = cursorFor(action);
        await call(field(c, "moveTo"), c, [
          step["move"],
          pick(step, ["at", "ms", "scroll"])
        ]);
        return;
      }
      case "click": {
        const c = cursorFor(action);
        await call(field(c, "click"), c, [step["click"], pick(step, ["after"])]);
        tally.clicks++;
        return;
      }
      case "select": {
        const c = cursorFor(action);
        await call(field(c, "selectText"), c, [
          { within: step["select"], text: step["text"], ms: step["ms"] }
        ]);
        return;
      }
      case "highlight": {
        const c = cursorFor(action);
        await call(field(c, "highlight"), c, [
          step["highlight"],
          step["text"],
          pick(step, ["color", "height", "origin", "ms", "blend"])
        ]);
        return;
      }
      case "circle": {
        const c = cursorFor(action);
        await call(field(c, "circle"), c, [
          step["circle"],
          pick(step, ["label", "labelAt", "seed", "pad", "color", "ms", "boil"])
        ]);
        return;
      }
      case "clear": {
        const c = cursorFor(action);
        if (step["clear"] === "circles") c.clearCircles();
        else if (step["clear"] === "highlights") c.clearHighlights();
        else if (step["clear"] === "caption") await c.caption(null);
        else {
          c.clearCircles();
          c.clearHighlights();
          await c.caption(null);
        }
        return;
      }
      case "type":
        await typeInto(step, tally);
        return;
      case "key": {
        const c = cursorFor(action);
        await call(field(c, "key"), c, [step["key"], pick(step, ["ms"])]);
        return;
      }
      case "wait":
        await sleep(step["wait"]);
        return;
      case "waitFor":
        await waitFor(step);
        return;
      case "scroll": {
        const el = call(field(document, "querySelector"), document, [
          step["scroll"]
        ]);
        if (!Boolean(el))
          throw new Error(
            "no element matches " + concatenationText(step["scroll"])
          );
        call(field(el, "scrollIntoView"), el, [
          {
            behavior: "smooth",
            block: step["block"] === void 0 ? "center" : step["block"]
          }
        ]);
        await sleep(600);
        return;
      }
      case "scrollBy":
        await scrollBy(step);
        return;
      case "js": {
        const prototype = Object.getPrototypeOf(async function() {
        });
        const constructor = field(prototype, "constructor");
        const fn = Reflect.apply(Reflect.construct, Reflect, [
          constructor,
          [step["js"]]
        ]);
        await call(fn, void 0, []);
        return;
      }
      case "panels": {
        const panels = window.__demoPanels;
        if (!panels)
          throw new Error("storyboard: panels needs panels.js installed");
        const key = step["panels"];
        await call(
          field(panels, typeof key === "symbol" ? key : templateText(key)),
          panels,
          []
        );
        return;
      }
      default:
        throw new Error("unknown action " + action);
    }
  }

  // tooling/skill/story-browser/src/storage.ts
  var optionsOrEmpty = (value) => Boolean(value) ? value : {};
  function readSaved() {
    let value = null;
    try {
      value = JSON.parse(sessionStorage.getItem("__demoStory") || "null");
    } catch {
    }
    if (!isRecord(value) || !Array.isArray(value["steps"])) return null;
    return {
      steps: value["steps"],
      opts: optionsOrEmpty(value["opts"])
    };
  }
  function saveSuffix(steps, opts) {
    try {
      sessionStorage.setItem("__demoStory", JSON.stringify({ steps, opts }));
    } catch {
    }
  }
  function clearSaved() {
    try {
      sessionStorage.removeItem("__demoStory");
    } catch {
    }
  }

  // tooling/skill/story-browser/src/installer.ts
  var VERSION = "1.1.4";
  var message = (value) => {
    const field2 = () => Boolean(value) ? Reflect.get(Object(value), "message", value) : void 0;
    return typeof field2() === "string" && Boolean(field2()) ? concatenationText(field2()) : String(value);
  };
  function installStory() {
    const previous = window.__demoStory;
    if (previous?.version === VERSION)
      return { installed: true, version: VERSION, reused: true };
    if (previous && typeof previous.uninstall === "function")
      previous.uninstall();
    async function run(input, opts) {
      const steps = decodeSteps(input), options = optionsOf(opts), started = performance.now(), tally = { clicks: 0, keys: 0 };
      for (const [i, step] of steps.entries()) {
        const action = actionOf(step);
        if (action === "navigate") {
          const rest = steps.slice(i + 1);
          saveSuffix(rest, options);
          setTimeout(() => {
            Reflect.set(location, "href", step["navigate"]);
          }, 50);
          return { navigated: step["navigate"], at: i, remaining: rest.length };
        }
        try {
          await play(action, step, options, tally);
        } catch (error) {
          throw new Error(
            "storyboard step " + String(i) + " (" + action + "): " + message(error),
            { cause: error }
          );
        }
      }
      return {
        done: true,
        steps: steps.length,
        ms: Math.round(performance.now() - started),
        clicks: tally.clicks,
        keys: tally.keys
      };
    }
    const pending = () => readSaved()?.steps.length ?? 0;
    const resume = async () => {
      const saved = readSaved(), nothing = { done: true, steps: 0, ms: 0, clicks: 0, keys: 0 };
      if (!saved || saved.steps.length === 0) return nothing;
      clearSaved();
      return run(saved.steps, saved.opts);
    };
    const uninstall = () => {
      if (window.__demoStory === api) delete window.__demoStory;
    };
    const api = {
      version: VERSION,
      validate,
      run,
      pending,
      resume,
      uninstall
    };
    window.__demoStory = api;
    return { installed: true, version: VERSION, reused: false };
  }
  return __toCommonJS(installer_exports);
})();
return Factory.default(...args);
})();
}
