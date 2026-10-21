/** Diagnostic: execute immutable main and ported intro bytes under identical real-page scheduling. */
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

  // packages/story-browser/test/intro-compare.ts
  var intro_compare_exports = {};
  __export(intro_compare_exports, {
    default: () => compare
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

  // packages/story-browser/test/intro-compare.ts
  async function compare(input) {
    if (!isRecord(input) || typeof input["legacy"] !== "string" || typeof input["ported"] !== "string")
      throw new TypeError("Need legacy and ported URLs");
    const results = [];
    for (const lane of ["legacy", "ported"]) {
      const url = input[lane];
      if (typeof url !== "string") throw new TypeError("Missing URL");
      const source = await (await fetch(url, { cache: "no-store" })).text();
      window.__demoIntro?.uninstall();
      const fn = (0, eval)("(" + source + ")");
      if (typeof fn !== "function") throw new TypeError("Bad callable");
      Reflect.apply(fn, void 0, []);
      for (const options of [
        { speed: 10, hold: 0, repeat: 0 },
        { speed: 10, hold: 0, repeat: 1 },
        { speed: 1, hold: 200, repeat: 0 }
      ])
        for (const mode of ["full", "problem", "solution"]) {
          const intro = window.__demoIntro;
          if (intro === void 0) throw new Error("Missing intro");
          const started = performance.now();
          const result = await intro.play({
            issue: "U2",
            mode,
            problem: "a b",
            solution: "c d",
            speed: options.speed,
            hold: options.hold
          });
          const log = window.__demoEvents;
          if (!isEventLog(log)) throw new Error("Bad log");
          results.push({
            lane,
            mode,
            ...options,
            result,
            elapsed: performance.now() - started,
            sync: log.sync,
            voices: log.events.filter((event2) => event2.kind === "key").map((event2) => event2.line),
            visibility: document.visibilityState,
            hidden: document.hidden
          });
        }
    }
    return { results };
  }
  return __toCommonJS(intro_compare_exports);
})();
return Factory.default(...args);
})();
}
