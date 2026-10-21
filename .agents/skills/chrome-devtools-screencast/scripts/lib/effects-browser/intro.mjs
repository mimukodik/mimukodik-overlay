// packages/effects-browser/src/intro-play.ts
import { isRecord } from "../contracts/core.mjs";
import { required as required2 } from "./dom.mjs";
import { saveLog, epochMs, logEvent } from "./events.mjs";
import {
  ENTER_MS,
  DEL_AT,
  PROBLEM_HOLD_MS,
  STRIKE_MS,
  STRIKE_STAGGER_MS,
  DIM_OPACITY,
  ADD_GAP_MS,
  ADD_EXPAND_MS,
  TYPE_MS_PER_CHAR,
  TYPE_MAX_MS,
  HL_GAP_MS,
  HL_MS,
  FINAL_HOLD_MS,
  EXIT_MS,
  FLOAT_PX,
  FLOAT_MS,
  EMOJI_DEFAULT
} from "./intro-timing.mjs";

// packages/effects-browser/src/intro-card.ts
import { required } from "./dom.mjs";

// packages/effects-browser/src/intro-dom.ts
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

// packages/effects-browser/src/intro-card.ts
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

// packages/effects-browser/src/intro-play.ts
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
    const slot = (v, name, required4) => {
      if (required4 && (typeof v !== "string" || v.trim() === "")) {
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
    const t0 = performance.now();
    document.documentElement.appendChild(host);
    const addH = full ? required2(addLine).getBoundingClientRect().height : 0;
    const rows = full ? strikeLines(required2(delText), required2(delBody)) : [];
    const strikes = rows.map((r) => {
      const st = mk("di-strike");
      st.style.left = String(r.left) + "px";
      st.style.width = String(r.width) + "px";
      st.style.top = String(r.top) + "px";
      required2(delText).appendChild(st);
      return st;
    });
    if (full) {
      required2(addLine).style.height = "0px";
      required2(addLine).style.overflow = "hidden";
      required2(addLine).style.opacity = "0";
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
    state.live = sess;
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
        required2(strikes[i]),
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
      anim(required2(delBody), [{ opacity: 1 }, { opacity: DIM_OPACITY }], {
        duration: strikeMs,
        delay: strikeAt,
        fill: "both"
      });
    const expand = full ? anim(
      required2(addLine),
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
      { duration: exitMs, delay: exitAt, easing: "ease-in", fill: "forwards" }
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
          required2(lineSpans[i]).className = i < n ? "di-g" : i === n ? "di-g di-cur" : "di-g di-todo";
        }
      };
      const typed = (index) => {
        const root = document.documentElement;
        const vw = root.clientWidth, vh = root.clientHeight;
        const r = required2(lineSpans[index]).getBoundingClientRect();
        if (!(vw > 0) || !(vh > 0) || !(r.width > 0) || !(r.height > 0))
          return { line };
        return {
          line,
          vw,
          vh,
          glyph: { x: r.left, y: r.top, w: r.width, h: r.height, index }
        };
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
            if (!/^\s+$/.test(required2(lineChars[i])))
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
              required2(addLine).style.height = "auto";
              required2(addLine).style.overflow = "visible";
              required2(addLine).style.opacity = "1";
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
          required2(finish)({
            played: true,
            ms: Math.round(performance.now() - t0)
          });
        },
        Math.max(0, exitAt + exitMs - (performance.now() - t0))
      )
    );
    return p;
  };
}

// packages/effects-browser/src/intro.ts
import { isRecord as isRecord2 } from "../contracts/core.mjs";
import { required as required3 } from "./dom.mjs";
import { eventLog, logEvent as logEvent2 } from "./events.mjs";
import { CSS } from "./intro-styles.mjs";
import {
  END_ENTER_MS,
  END_HOLD_MS,
  FLOAT_PX as FLOAT_PX2,
  FLOAT_MS as FLOAT_MS2
} from "./intro-timing.mjs";
var VERSION = "1.4.0";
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
    const opts = isRecord2(input) ? input : {};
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
      if (!state.dead && state.live === sess) logEvent2("end", ts);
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
        { transform: "translateY(" + String(-FLOAT_PX2) + "px)" }
      ],
      {
        duration: FLOAT_MS2 / 2,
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
          required3(finish)({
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
export {
  installIntro as default
};
