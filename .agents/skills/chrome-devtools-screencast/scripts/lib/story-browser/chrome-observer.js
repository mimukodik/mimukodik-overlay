/** Finite real-Chrome installed-artifact observer. Start and resume straddle a real same-tab navigation. */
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

  // packages/story-browser/test/chrome-observer.ts
  var chrome_observer_exports = {};
  __export(chrome_observer_exports, {
    default: () => observe
  });

  // packages/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  // packages/effects-browser/src/events.ts
  var isPlainNumber = (value) => typeof value === "number" && Number.isFinite(value);
  var GLYPH_FIELDS = ["x", "y", "w", "h", "index"];
  var allPlain = (value, fields) => fields.every((k) => isPlainNumber(value[k]));
  function event(value) {
    if (!isRecord(value) || !isPlainNumber(value["t_ms"]) || typeof value["kind"] !== "string" || !(value["line"] === void 0 || value["line"] === "problem" || value["line"] === "solution") || ["x", "y", "vw", "vh"].some(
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

  // packages/story-browser/test/chrome-observer.ts
  async function observe(input) {
    if (!isRecord(input) || typeof input["base"] !== "string" || input["phase"] !== "start" && input["phase"] !== "resume")
      throw new TypeError("Observer requires base and phase");
    const base = new URL(input["base"]), phase = input["phase"], observations = [], artifacts = {};
    const pin = async (path, source) => {
      artifacts[path] = Array.from(
        new Uint8Array(
          await crypto.subtle.digest("SHA-256", new TextEncoder().encode(source))
        ),
        (byte) => byte.toString(16).padStart(2, "0")
      ).join("");
    };
    for (const path of [
      "scripts/fixtures/test-page.js",
      "scripts/lib/story-browser/chrome-observer.js"
    ]) {
      const response = await fetch(new URL(path, base), { cache: "no-store" });
      if (!response.ok) throw new Error("Missing observed artifact " + path);
      await pin(path, await response.text());
    }
    const check = (label, actual, expected) => {
      observations.push({ label, actual, expected });
      if (JSON.stringify(actual) !== JSON.stringify(expected))
        throw new Error(
          "Browser observer mismatch: " + label + ": " + JSON.stringify(actual)
        );
    };
    for (const name of ["overlay", "intro", "storyboard", "panels"]) {
      const response = await fetch(new URL("scripts/" + name + ".js", base), {
        cache: "no-store"
      });
      if (!response.ok) throw new Error("Missing emitted helper " + name);
      const source = await response.text();
      await pin("scripts/" + name + ".js", source);
      const fn = (0, eval)("(" + source + ")");
      if (typeof fn !== "function")
        throw new TypeError("Not a callable helper " + name);
      const installed = Reflect.apply(fn, void 0, [
        { base: new URL("scripts/", base).href }
      ]);
      if (!isRecord(installed)) throw new Error("Bad install receipt");
      check("installed-" + name, installed["installed"], true);
    }
    const cursor = window.__demoCursor, intro = window.__demoIntro, story = window.__demoStory, panels = window.__demoPanels;
    if (cursor === void 0 || intro === void 0 || story === void 0 || panels === void 0)
      throw new Error("Missing installed API");
    if (phase === "resume") {
      const raw = JSON.parse(
        sessionStorage.getItem("__u2Before") ?? "null"
      );
      if (!isEventLog(raw)) throw new Error("Missing before-navigation log");
      check("pending-destination-suffix", story.pending(), 4);
      const resumed = await story.resume();
      check("resumed-steps", "done" in resumed ? resumed.steps : null, 4);
      check(
        "suffix-value",
        document.querySelector("#field")?.value,
        "xy"
      );
      check("suffix-once", document.body.dataset["u2suffix"], "1");
      check("pending-cleared", story.pending(), 0);
      await story.resume();
      check("suffix-not-replayed", document.body.dataset["u2suffix"], "1");
      const log2 = window.__demoEvents;
      if (!isEventLog(log2)) throw new Error("Bad destination log");
      check("sync-epoch-preserved", log2.sync, raw.sync);
      check(
        "preceding-events-preserved",
        log2.events.slice(0, raw.events.length),
        raw.events
      );
      check(
        "destination-click-added",
        log2.events.filter((event2) => event2.kind === "click").length,
        raw.events.filter((event2) => event2.kind === "click").length + 1
      );
      await panels.show();
      await intro.end({ text: "U2 browser parity", hold: 0 });
      return {
        phase,
        observations,
        artifacts,
        navigation: true,
        pageURL: location.href,
        events: log2,
        render: {
          panels: document.querySelectorAll(".dp-panel").length,
          end: document.querySelector(".di-end")?.textContent
        }
      };
    }
    check(
      "fixture-script-counter",
      document.querySelector("#btn-light")?.textContent,
      "Kattint\xE1s: 0"
    );
    const initial = cursor.position();
    cursor.setStyle("current");
    check(
      "current-svg",
      document.querySelector(".demo-cursor path")?.getAttribute("d"),
      "M4 2l16 9-7 2-3 7z"
    );
    cursor.setStyle("mac");
    check("style-keeps-position", cursor.position(), initial);
    for (const mode of ["full", "problem", "solution"]) {
      await intro.play({
        issue: "U2",
        mode,
        problem: "a b",
        solution: "c d",
        hold: 200,
        speed: 1
      });
      const log2 = window.__demoEvents;
      if (!isEventLog(log2)) throw new Error("Missing intro log");
      check(
        "intro-" + mode + "-voices",
        log2.events.filter((event2) => event2.kind === "key").map((event2) => event2.line),
        mode === "full" ? ["problem", "problem", "solution", "solution"] : [mode, mode]
      );
      check(
        "intro-" + mode + "-cleanup",
        document.querySelectorAll(".di-host").length,
        0
      );
      check("intro-" + mode + "-sync", log2.sync?.kind, "step");
    }
    cursor.setSpeed(100);
    await cursor.click("#btn-light", { ms: 0, after: 0 });
    check(
      "synthetic-click-event",
      document.querySelector("#btn-light")?.textContent,
      "Kattint\xE1s: 1"
    );
    await cursor.caption("one two", { karaoke: true, msPerWord: 0 });
    check("caption-live", document.querySelectorAll(".demo-kw.on").length, 2);
    await cursor.key("\u2318 Enter", { ms: 100 });
    await cursor.caption(42, { karaoke: true, msPerWord: 0 });
    check(
      "direct-caption-coercion",
      document.querySelector(".demo-kw")?.textContent,
      "42"
    );
    await cursor.key(17, { ms: 1e3 });
    check(
      "direct-key-coercion",
      document.querySelector(".demo-cap")?.textContent,
      "17"
    );
    const highlight = await cursor.highlight(
      "#p-light",
      "\xE1rv\xEDzt\u0171r\u0151 t\xFCk\xF6rf\xFAr\xF3g\xE9p",
      { ms: 1 }
    ), circle = await cursor.circle("#btn-light", { ms: 1, boil: true });
    check(
      "highlight-live",
      document.querySelectorAll(".demo-hl").length > 0,
      true
    );
    check("circle-live", document.querySelectorAll(".demo-callout").length, 1);
    cursor.clearHighlight(highlight);
    cursor.clearCircle(circle);
    await cursor.caption(null);
    const beforeTop = document.scrollingElement?.scrollTop;
    await story.run([{ scrollBy: "#scroller", y: 400, ms: 60 }]);
    check("inner-scroll", document.querySelector("#scroller")?.scrollTop, 400);
    check(
      "document-scroll-preserved",
      document.scrollingElement?.scrollTop,
      beforeTop
    );
    await story.run([
      {
        js: 'setTimeout(() => { const n = document.createElement("input"); n.id = "u2late"; document.body.append(n); }, 80)'
      },
      { waitFor: "#u2late", timeout: 1e3 },
      { type: "#u2late", text: "42", msPerChar: 0 }
    ]);
    check(
      "waitFor-types-replacement",
      document.querySelector("#u2late")?.value,
      "42"
    );
    const editable = document.createElement("div");
    editable.id = "u2editable";
    editable.contentEditable = "true";
    document.body.append(editable);
    await story.run([
      { type: "#u2editable", text: "\xE1r\u{1F9ED}", msPerChar: 0, sound: false }
    ]);
    check("native-contenteditable", editable.textContent, "\xE1r\u{1F9ED}");
    editable.remove();
    let message = "";
    try {
      await story.run([
        { waitFor: "#u2absent", timeout: 0 },
        { js: 'document.body.dataset.u2bad = "yes"' }
      ]);
    } catch (error) {
      message = error instanceof Error ? error.message : String(error);
    }
    check(
      "waitFor-indexed-error",
      message,
      "storyboard step 0 (waitFor): waitFor #u2absent timed out"
    );
    check("failed-suffix-stopped", document.body.dataset["u2bad"] ?? null, null);
    await panels.show();
    await fetch(new URL("assets/demo-api/kosar.json", base));
    console.warn("U2 observed console");
    check("network-hook", panels.counts().net > 0, true);
    check("console-hook", panels.counts().log > 0, true);
    await panels.hide();
    await panels.show();
    panels.clear();
    check("panels-cleared", panels.counts(), { net: 0, log: 0 });
    const waiting = cursor.sleep(5e3).then(
      () => "resolved",
      (error) => error instanceof Error ? error.message : String(error)
    );
    cursor.uninstall();
    check("uninstall-rejects-waiter", await waiting, "demo-cursor: uninstalled");
    check(
      "overlay-nodes-removed",
      document.querySelectorAll("[data-demo-cursor]").length,
      0
    );
    const overlaySource = await (await fetch(new URL("scripts/overlay.js", base))).text(), overlay = (0, eval)("(" + overlaySource + ")");
    if (typeof overlay !== "function") throw new TypeError("Missing overlay");
    Reflect.apply(overlay, void 0, []);
    check(
      "reinstall-single-cursor",
      document.querySelectorAll(".demo-cursor").length,
      1
    );
    const log = window.__demoEvents;
    if (!isEventLog(log)) throw new Error("Missing navigation log");
    sessionStorage.setItem("__u2Before", JSON.stringify(log));
    const destination = new URL("assets/test-page.html?u2=destination", base).href;
    const navigated = await story.run([
      { navigate: destination },
      { waitFor: "#field" },
      { click: "#btn-light", after: 0 },
      { type: "#field", text: "xy", msPerChar: 0 },
      {
        js: "document.body.dataset.u2suffix = String(Number(document.body.dataset.u2suffix || 0) + 1)"
      }
    ]);
    check(
      "navigate-receipt",
      "navigated" in navigated ? navigated.remaining : null,
      4
    );
    return {
      phase,
      observations,
      artifacts,
      navigation: navigated,
      pageURL: location.href,
      events: log,
      initialPosition: initial,
      documentScrollBefore: beforeTop,
      precedingEvents: log.events.length
    };
  }
  return __toCommonJS(chrome_observer_exports);
})();
return Factory.default(...args);
})();
}
