/*
 * intro 1.5.0: a problem, solution or combined intro card for a screencast, drawn in the DOM of the page being recorded.
 * Why: a demo video has to say what the issue was and what the fix is before the live app is recorded, but a
 * screencast can only be started once and cannot be edited afterwards. This card is injected with one
 * evaluate_script call, it is on screen while the screencast records, and it removes itself when it is done.
 * In full mode the red - line is typed, struck through and dimmed, then the green + solution opens and types.
 * Problem mode types only the red line, with no strike, dimming or solution; solution mode types only green.
 * Both single-line modes hold and leave after typing, and all modes retain the float, sync mark and key voices.
 *
 * Install: paste this whole file's content as the `function` parameter of evaluate_script (one call). It returns
 *   { installed: true, version: '1.5.0', reused: false }   (reused: true when the same version is already there).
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
 *     leadIn    number, optional   ms of still page before the card appears, default 1000; not divided by speed
 *   });
 *   opts.metric is not supported; problem mode rejects opts.highlight, even an empty string.
 *   It resolves { played: true, ms } after the card has left and its host has been removed. A play() or end() call while
 *   another card is still showing removes that card's host at once and resolves its play() with { played: false, ms };
 *   uninstall() does the same. An intro whose card has not appeared yet is cancelled the same way: its
 *   pending start is dropped and its play() resolves with { played: false, ms }.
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
 *   so trim.mjs sound gives each line its own voice, and with that grapheme's measured cell as
 *   glyph: { x, y, w, h, index } plus the viewport's vw/vh (the client viewport) and iw/ih (the layout viewport
 *   with scrollbars), so trim.mjs sound can find the frame the grapheme is first painted in; the cell is left off
 *   when the page has no layout to measure), 'end' (the end
 *   card's first painted frame, which `trim.mjs trim --events` uses to cut the tail) and the sync mark: the scrim
 *   no longer fades in but snaps on
 *   in one frame, which gives the raw video a hard luminance step. overlay.js writes
 *   'click', 'arrive' and 'key'. play() starts a fresh log, and a recording starts with the intro. Save the log before
 *   screencast_stop with evaluate_script, function () => window.__demoEvents and filePath <the events file> (the
 *   tool writes the object as JSON; the file has to be inside the MCP's workspace roots); trim.mjs sound mixes the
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

  // tooling/skill/effects-browser/src/intro.ts
  var intro_exports = {};
  __export(intro_exports, {
    default: () => installIntro
  });

  // tooling/skill/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  // tooling/skill/effects-browser/src/dom.ts
  function required(value, message = "demo: required DOM value is missing") {
    if (value === null || value === void 0) throw new Error(message);
    return value;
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

  // tooling/skill/effects-browser/src/intro-timing.ts
  var INTRO_LEAD_IN_MS = 1e3;
  var ENTER_MS = 400;
  var DEL_AT = 450;
  var PROBLEM_HOLD_MS = 1300;
  var STRIKE_MS = 280;
  var STRIKE_STAGGER_MS = 80;
  var DIM_OPACITY = 0.55;
  var ADD_GAP_MS = 120;
  var ADD_EXPAND_MS = 300;
  var TYPE_MS_PER_CHAR = 28;
  var TYPE_MAX_MS = 2200;
  var HL_GAP_MS = 150;
  var HL_MS = 550;
  var FINAL_HOLD_MS = 1600;
  var EXIT_MS = 450;
  var END_ENTER_MS = 350;
  var END_HOLD_MS = 2e3;
  var FLOAT_PX = 8;
  var FLOAT_MS = 4e3;
  var EMOJI_DEFAULT = { header: "\u{1F4CB}", problem: "\u{1F41B}", solution: "\u2705" };

  // tooling/skill/effects-browser/src/intro-dom.ts
  var mk = (cls, tag = "div") => {
    const el = document.createElement(tag);
    el.className = cls;
    el.setAttribute("data-demo-intro", "");
    return el;
  };
  var addNode = (parent, s) => {
    parent.appendChild(document.createTextNode(s));
  };
  var graphemes = (s) => {
    return "Segmenter" in Intl ? Array.from(
      new Intl.Segmenter(void 0, { granularity: "grapheme" }).segment(s),
      (x) => x.segment
    ) : Array.from(s);
  };
  var strikeLines = (cell, body) => {
    const range = document.createRange();
    range.selectNodeContents(body);
    const rows = [];
    for (const r of Array.from(range.getClientRects())) {
      const last = rows.at(-1);
      if (last !== void 0 && Math.abs(r.top - last.top) < 2) {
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
      top: r.top - box.top + r.height / 2 - 1
    }));
  };

  // tooling/skill/effects-browser/src/intro-card.ts
  function createIntroCard({
    hasProblem,
    hasSolution,
    problem,
    solution,
    highlight,
    issue,
    title,
    emo
  }) {
    const host = mk("di-host");
    const scrim = mk("di-scrim");
    const drift = mk("di-drift");
    const card = mk("di-card");
    const head = mk("di-head");
    const delLine = hasProblem ? mk("di-line di-del") : null;
    const delSign = hasProblem ? mk("di-sign", "span") : null;
    const delText = hasProblem ? mk("di-text") : null;
    const delBody = hasProblem ? mk("di-body", "span") : null;
    const addLine = hasSolution ? mk("di-line di-add") : null;
    const addSign = hasSolution ? mk("di-sign", "span") : null;
    const addText = hasSolution ? mk("di-text") : null;
    const delChars = hasProblem ? graphemes(problem) : [];
    const delSpans = [];
    const chars = hasSolution ? graphemes(solution) : [];
    const spans = [];
    let hlEl = null;
    addNode(
      head,
      "@@ " + (emo("header") === "" ? "" : emo("header") + " ") + issue + (title === "" ? "" : " \xB7 " + title) + " @@"
    );
    if (hasProblem) {
      required(delSign).textContent = "\u2212";
      if (emo("problem") !== "") {
        const e = mk("di-emo", "span");
        e.textContent = emo("problem") + " ";
        required(delBody).appendChild(e);
      }
      delSpans.push(
        ...delChars.map((g, i) => {
          const el = mk("di-g", "span");
          el.textContent = g;
          el.className = i === 0 ? "di-g di-cur" : "di-g di-todo";
          return el;
        })
      );
      for (const el of delSpans) required(delBody).appendChild(el);
      required(delText).appendChild(required(delBody));
      required(delLine).appendChild(required(delSign));
      required(delLine).appendChild(required(delText));
    }
    if (hasSolution) {
      required(addSign).textContent = "+";
      if (emo("solution") !== "") {
        const e = mk("di-emo", "span");
        e.textContent = emo("solution") + " ";
        required(addText).appendChild(e);
      }
      const segs = [];
      let pos = 0;
      for (const g of chars) {
        segs.push({ from: pos, to: pos + g.length });
        pos += g.length;
      }
      spans.push(
        ...chars.map((g, i) => {
          const el = mk("di-g", "span");
          el.textContent = g;
          el.className = i === 0 ? "di-g di-cur" : "di-g di-todo";
          return el;
        })
      );
      const at = highlight === "" ? -1 : solution.indexOf(highlight);
      const to = at < 0 ? -1 : at + highlight.length;
      let gFrom = -1, gTo = -1;
      for (let i = 0; i < segs.length; i++) {
        if (required(segs[i]).from >= at && required(segs[i]).to <= to) {
          if (gFrom < 0) gFrom = i;
          gTo = i;
        }
      }
      for (let i = 0; i < spans.length; i++) {
        if (i === gFrom) {
          hlEl = mk("di-hl", "span");
          required(addText).appendChild(required(hlEl));
        }
        if (i >= gFrom && i <= gTo)
          required(hlEl).appendChild(required(spans[i]));
        else required(addText).appendChild(required(spans[i]));
      }
      required(addLine).appendChild(required(addSign));
      required(addLine).appendChild(required(addText));
    }
    card.appendChild(head);
    if (delLine !== null) card.appendChild(required(delLine));
    if (addLine !== null) card.appendChild(required(addLine));
    drift.appendChild(card);
    host.appendChild(scrim);
    host.appendChild(drift);
    return {
      host,
      scrim,
      drift,
      card,
      delLine,
      delText,
      delBody,
      addLine,
      delChars,
      delSpans,
      chars,
      spans,
      hlEl
    };
  }

  // tooling/skill/effects-browser/src/intro-play.ts
  function createPlay(state) {
    return (input) => {
      if (state.dead) throw new Error("demo-intro: uninstalled");
      const candidate = input === void 0 ? {} : input;
      if (!isRecord(candidate))
        throw new TypeError("play: opts must be an object");
      const opts = candidate;
      const mode = opts["mode"] === void 0 ? "full" : opts["mode"];
      if (mode !== "full" && mode !== "problem" && mode !== "solution")
        throw new TypeError(
          "play: opts.mode must be 'full', 'problem' or 'solution'"
        );
      const hasSolution = mode !== "problem";
      if (!hasSolution && opts["highlight"] !== void 0)
        throw new TypeError(
          "play: opts.highlight is not allowed in problem mode"
        );
      if ("metric" in opts)
        throw new TypeError("play: opts.metric is not supported");
      const full = mode === "full", hasProblem = mode !== "solution";
      const slot = (v, name, required2) => {
        if (required2 && (typeof v !== "string" || v.trim() === "")) {
          throw new TypeError(
            "play: opts." + name + " must be a non-empty string"
          );
        }
        return typeof v === "string" ? v.normalize("NFC") : "";
      };
      const issue = slot(opts["issue"], "issue", true);
      const title = slot(opts["title"], "title", false);
      const problem = hasProblem ? slot(opts["problem"], "problem", true) : "";
      const solution = hasSolution ? slot(opts["solution"], "solution", true) : "";
      const speed = opts["speed"] === void 0 ? 1 : opts["speed"];
      if (typeof speed !== "number" || !Number.isFinite(speed) || !(speed > 0))
        throw new TypeError("play: opts.speed must be a number > 0");
      const hold = opts["hold"] === void 0 ? FINAL_HOLD_MS : opts["hold"];
      if (typeof hold !== "number" || !Number.isFinite(hold) || hold < 0)
        throw new TypeError("play: opts.hold must be a number >= 0");
      const leadIn = opts["leadIn"] === void 0 ? INTRO_LEAD_IN_MS : opts["leadIn"];
      if (typeof leadIn !== "number" || !Number.isFinite(leadIn) || leadIn < 0)
        throw new TypeError("play: opts.leadIn must be a number >= 0");
      const highlight = slot(opts["highlight"], "highlight", false);
      if (highlight !== "" && !solution.includes(highlight))
        throw new Error("highlight must be a substring of solution");
      const emoji = Object.assign(
        {},
        EMOJI_DEFAULT,
        opts["emoji"]
      );
      const emo = (k) => typeof emoji[k] === "string" ? emoji[k] : "";
      const sc = (ms) => ms / speed;
      state.clearLive();
      const ev = { clock: "epoch_ms", sync: null, events: [] };
      window.__demoEvents = ev;
      saveLog(ev);
      const {
        promise: p,
        resolve: done,
        reject: fail
      } = Promise.withResolvers();
      const sess = {
        host: null,
        anims: [],
        raf: 0,
        syncRaf: 0,
        timers: [],
        done,
        t0: performance.now()
      };
      state.live = sess;
      const start = () => {
        if (state.dead || state.live !== sess) return;
        sess.t0 = performance.now();
        const t0 = sess.t0;
        const {
          host,
          scrim,
          drift,
          card,
          delText,
          delBody,
          addLine,
          delChars,
          delSpans,
          chars,
          spans,
          hlEl
        } = createIntroCard({
          hasProblem,
          hasSolution,
          problem,
          solution,
          highlight,
          issue,
          title,
          emo
        });
        sess.host = host;
        document.documentElement.appendChild(host);
        const addH = full ? required(addLine).getBoundingClientRect().height : 0;
        const rows = full ? strikeLines(required(delText), required(delBody)) : [];
        const strikes = rows.map((r) => {
          const st = mk("di-strike");
          st.style.left = String(r.left) + "px";
          st.style.width = String(r.width) + "px";
          st.style.top = String(r.top) + "px";
          required(delText).appendChild(st);
          return st;
        });
        if (full) {
          required(addLine).style.height = "0px";
          required(addLine).style.overflow = "hidden";
          required(addLine).style.opacity = "0";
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
        const hlEnd = hlEl === null ? typedAt : hlAt + sc(HL_MS);
        const exitAt = hlEnd + sc(hold);
        const exitMs = sc(EXIT_MS);
        sess.syncRaf = requestAnimationFrame((ts) => {
          sess.syncRaf = 0;
          if (state.live !== sess) return;
          ev.sync = { kind: "step", t_ms: epochMs(ts) };
          saveLog(ev);
        });
        const anim = (el, frames, options) => {
          const a = el.animate(frames, options);
          sess.anims.push(a);
          return a;
        };
        anim(
          card,
          [
            { opacity: 0, transform: "translateY(16px)" },
            { opacity: 1, transform: "translateY(0)" }
          ],
          { duration: enter, easing: "cubic-bezier(.2,.8,.2,1)", fill: "both" }
        );
        for (let i = 0; i < strikes.length; i++) {
          anim(
            required(strikes[i]),
            [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }],
            {
              duration: strikeMs,
              delay: strikeAt + i * stagger,
              easing: "ease-in-out",
              fill: "both"
            }
          );
        }
        if (full)
          anim(required(delBody), [{ opacity: 1 }, { opacity: DIM_OPACITY }], {
            duration: strikeMs,
            delay: strikeAt,
            fill: "both"
          });
        const expand = full ? anim(
          required(addLine),
          [
            { height: "0px", opacity: 0 },
            { height: String(addH) + "px", opacity: 1 }
          ],
          {
            duration: addExpand,
            delay: addAt,
            easing: "ease-out",
            fill: "both"
          }
        ) : null;
        if (hlEl !== null) {
          anim(
            hlEl,
            [{ backgroundSize: "0% 82%" }, { backgroundSize: "100% 82%" }],
            {
              duration: sc(HL_MS),
              delay: hlAt,
              easing: "cubic-bezier(.33,1,.68,1)",
              fill: "both"
            }
          );
          anim(hlEl, [{ color: "#aff5b4" }, { color: "#0d1117" }], {
            duration: sc(HL_MS),
            delay: hlAt,
            fill: "both"
          });
        }
        anim(
          drift,
          [
            { transform: "translateY(0)" },
            { transform: "translateY(" + String(-FLOAT_PX) + "px)" }
          ],
          {
            duration: FLOAT_MS / 2,
            delay: enter,
            easing: "ease-in-out",
            direction: "alternate",
            iterations: Infinity
          }
        );
        anim(
          card,
          [
            { opacity: 1, transform: "translateY(0)" },
            { opacity: 0, transform: "translateY(12px)" }
          ],
          {
            duration: exitMs,
            delay: exitAt,
            easing: "ease-in",
            fill: "forwards"
          }
        );
        anim(scrim, [{ opacity: 1 }, { opacity: 0 }], {
          duration: exitMs,
          delay: exitAt,
          easing: "ease-in",
          fill: "forwards"
        });
        const typeLine = (lineSpans, lineChars, startAbs, msPer, line) => {
          let n0 = 0;
          const paint = (from, n) => {
            const end = Math.min(lineSpans.length - 1, n + 1);
            for (let i = Math.max(0, from - 1); i <= end; i++) {
              required(lineSpans[i]).className = i < n ? "di-g" : i === n ? "di-g di-cur" : "di-g di-todo";
            }
          };
          const typed = (index) => {
            const root = document.documentElement;
            const vw = root.clientWidth, vh = root.clientHeight;
            const iw = innerWidth, ih = innerHeight, dpr = devicePixelRatio;
            const r = required(lineSpans[index]).getBoundingClientRect();
            if (!(vw > 0) || !(vh > 0) || !(r.width > 0) || !(r.height > 0))
              return { line };
            const glyph = { x: r.left, y: r.top, w: r.width, h: r.height, index };
            return iw > 0 && ih > 0 ? { line, vw, vh, iw, ih, dpr, glyph } : { line, vw, vh, dpr, glyph };
          };
          const step = (ts) => {
            if (state.dead || state.live !== sess) return;
            const n = Math.min(
              lineSpans.length,
              Math.floor((performance.now() - startAbs) / msPer)
            );
            if (n !== n0) {
              paint(n0, n);
              for (let i = n0; i < n; i++)
                if (!/^\s+$/.test(required(lineChars[i])))
                  logEvent("key", ts, typed(i));
              n0 = n;
            }
            if (n >= lineSpans.length) return;
            sess.raf = requestAnimationFrame(step);
          };
          return step;
        };
        const delTick = typeLine(
          delSpans,
          delChars,
          t0 + delAt,
          delMsPerChar,
          "problem"
        );
        const tick = typeLine(spans, chars, t0 + typeAt, msPerChar, "solution");
        if (hasProblem)
          sess.timers.push(
            setTimeout(
              () => {
                if (state.dead || state.live !== sess) return;
                sess.raf = requestAnimationFrame(delTick);
              },
              Math.max(0, delAt - (performance.now() - t0))
            )
          );
        if (hasSolution)
          sess.timers.push(
            setTimeout(
              () => {
                if (state.dead || state.live !== sess) return;
                if (expand !== null) {
                  try {
                    expand.cancel();
                  } catch {
                  }
                  const at2 = sess.anims.indexOf(expand);
                  if (at2 !== -1) sess.anims.splice(at2, 1);
                  required(addLine).style.height = "auto";
                  required(addLine).style.overflow = "visible";
                  required(addLine).style.opacity = "1";
                }
                sess.raf = requestAnimationFrame(tick);
              },
              Math.max(0, typeAt - (performance.now() - t0))
            )
          );
        sess.timers.push(
          setTimeout(
            () => {
              if (state.dead || state.live !== sess) return;
              const finish = sess.done;
              sess.done = null;
              state.clearLive();
              required(finish)({
                played: true,
                ms: Math.round(performance.now() - t0)
              });
            },
            Math.max(0, exitAt + exitMs - (performance.now() - t0))
          )
        );
      };
      if (leadIn > 0)
        sess.timers.push(
          setTimeout(() => {
            try {
              start();
            } catch (error) {
              if (state.live === sess) {
                sess.done = null;
                state.clearLive();
              }
              fail(error);
            }
          }, leadIn)
        );
      else start();
      return p;
    };
  }

  // tooling/skill/effects-browser/src/intro-styles.ts
  var CSS = `
.di-host{all:initial;position:fixed;inset:0;z-index:2147482990;pointer-events:none;display:flex;align-items:center;justify-content:center}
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

  // tooling/skill/effects-browser/src/intro.ts
  var VERSION = "1.5.0";
  function installIntro() {
    const prev = window.__demoIntro;
    if (prev?.version === VERSION)
      return { installed: true, version: VERSION, reused: true };
    const hasPrevious = Boolean(prev);
    if (hasPrevious && typeof prev?.uninstall === "function") prev.uninstall();
    const state = {
      live: null,
      dead: false,
      clearLive: () => {
        clearLive();
      }
    };
    const clearLive = () => {
      if (state.live === null) return;
      const s = state.live;
      state.live = null;
      for (const a of s.anims) {
        try {
          a.cancel();
        } catch {
        }
      }
      s.anims.length = 0;
      if (Math.abs(s.raf) > 0) cancelAnimationFrame(s.raf);
      if (Math.abs(s.syncRaf) > 0) cancelAnimationFrame(s.syncRaf);
      s.raf = 0;
      for (const h of s.timers) clearTimeout(h);
      s.timers.length = 0;
      if (s.host !== null && s.host.parentNode !== null)
        s.host.parentNode.removeChild(s.host);
      s.host = null;
      const finish = s.done;
      s.done = null;
      if (finish !== null)
        finish({ played: false, ms: Math.round(performance.now() - s.t0) });
    };
    const play = createPlay(state);
    const end = (input) => {
      if (state.dead) throw new Error("demo-intro: uninstalled");
      const opts = isRecord(input) ? input : {};
      const slot = (v, name) => {
        if (typeof v !== "string" || v.trim() === "")
          throw new TypeError(
            "end: opts." + name + " must be a non-empty string"
          );
        return v.normalize("NFC");
      };
      const text = opts["text"] === void 0 ? "V\xE9ge a vide\xF3nak" : slot(opts["text"], "text");
      const speed = opts["speed"] === void 0 ? 1 : opts["speed"];
      if (typeof speed !== "number" || !Number.isFinite(speed) || !(speed > 0))
        throw new TypeError("end: opts.speed must be a number > 0");
      const hold = opts["hold"] === void 0 ? END_HOLD_MS : opts["hold"];
      if (typeof hold !== "number" || !Number.isFinite(hold) || hold < 0)
        throw new TypeError("end: opts.hold must be a number >= 0");
      const sc = (ms) => ms / speed;
      clearLive();
      const host = mk("di-host");
      const scrim = mk("di-scrim");
      const drift = mk("di-drift");
      const box = mk("di-end");
      box.textContent = text;
      drift.appendChild(box);
      host.appendChild(scrim);
      host.appendChild(drift);
      const t0 = performance.now();
      document.documentElement.appendChild(host);
      const { promise: p, resolve: done } = Promise.withResolvers();
      const sess = {
        host,
        anims: [],
        raf: 0,
        syncRaf: 0,
        timers: [],
        done,
        t0
      };
      sess.done = done;
      state.live = sess;
      sess.syncRaf = requestAnimationFrame((ts) => {
        sess.syncRaf = 0;
        if (!state.dead && state.live === sess) logEvent("end", ts);
      });
      const anim = (el, frames, options) => {
        const a = el.animate(frames, options);
        sess.anims.push(a);
        return a;
      };
      const enter = sc(END_ENTER_MS);
      const shownAt = enter + sc(hold);
      anim(scrim, [{ opacity: 0 }, { opacity: 1 }], {
        duration: enter,
        easing: "ease-out",
        fill: "both"
      });
      anim(
        box,
        [
          { opacity: 0, transform: "scale(.92)" },
          { opacity: 1, transform: "scale(1)" }
        ],
        { duration: enter, easing: "cubic-bezier(.2,.8,.2,1)", fill: "both" }
      );
      anim(
        drift,
        [
          { transform: "translateY(0)" },
          { transform: "translateY(" + String(-FLOAT_PX) + "px)" }
        ],
        {
          duration: FLOAT_MS / 2,
          easing: "ease-in-out",
          direction: "alternate",
          iterations: Infinity
        }
      );
      sess.timers.push(
        setTimeout(
          () => {
            if (state.dead || state.live !== sess) return;
            const finish = sess.done;
            sess.done = null;
            required(finish)({
              shown: true,
              ms: Math.round(performance.now() - t0)
            });
          },
          Math.max(0, shownAt - (performance.now() - t0))
        )
      );
      return p;
    };
    const uninstall = () => {
      state.dead = true;
      clearLive();
      for (const n of document.querySelectorAll("[data-demo-intro]")) n.remove();
      if (window.__demoIntro === api) delete window.__demoIntro;
    };
    const style = mk("", "style");
    style.removeAttribute("class");
    style.textContent = CSS;
    const head = () => document.head;
    (head() ?? document.documentElement).appendChild(style);
    const api = { version: VERSION, play, end, uninstall };
    window.__demoIntro = api;
    eventLog();
    return { installed: true, version: VERSION, reused: false };
  }
  return __toCommonJS(intro_exports);
})();
return Factory.default(...args);
})();
}
