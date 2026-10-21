/** Untouched production path: actual official payload and actual pinned CDN runtime, no fixture. */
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

  // packages/catalog-browser/test/chrome/actual-player-observer.ts
  var actual_player_observer_exports = {};
  __export(actual_player_observer_exports, {
    default: () => observeActual
  });

  // packages/catalog-browser/src/truthiness.ts
  function truthy(value) {
    const result = Boolean(value);
    return result;
  }
  function fallback(value, other) {
    return truthy(value) ? value : other();
  }

  // packages/contracts/src/catalog/browser.ts
  function property(value, key) {
    if (value === null || value === void 0) return void 0;
    const result = Reflect.get(Object(value), key);
    return result;
  }
  function validPlayback(value) {
    return property(value, "ready") === true && ["duration", "first_time", "second_time"].every(
      (key) => typeof property(value, key) === "number" && Number.isFinite(property(value, key))
    ) && Number(property(value, "duration")) > 0 && property(value, "first_time") !== property(value, "second_time");
  }

  // packages/catalog-browser/src/dom.ts
  function required(value, message = "Missing required catalog node") {
    if (value === null || value === void 0) throw new Error(message);
    return value;
  }

  // packages/catalog-browser/test/chrome/actual-player-observer.ts
  async function observeActual() {
    const viewer = globalThis.catalogViewer;
    if (viewer === void 0) throw new Error("Missing ordinary viewer");
    const started = performance.now(), before = new Set(
      performance.getEntriesByType("resource").map((entry) => entry.name)
    );
    try {
      await viewer.openPreview("hyperframes:block:ai-chat-reveal");
      const dialog = required(document.querySelector("dialog"));
      await new Promise((resolve) => {
        const timer = setInterval(() => {
          if (dialog.dataset["previewState"] !== "ready" && dialog.dataset["previewState"] !== "blocked" && !(performance.now() - started >= 15500))
            return;
          clearInterval(timer);
          resolve();
        }, 50);
      });
      const state = dialog.dataset["previewState"] ?? "loading", proof = JSON.parse(
        fallback(dialog.dataset["proof"], () => "null")
      ), frame = dialog.querySelector("iframe");
      return {
        kind: "actual-production-dependency-path",
        fixture: false,
        state,
        validMeasuredPlayback: validPlayback(proof),
        proof,
        elapsedMs: performance.now() - started,
        requestedNativePayload: performance.getEntriesByType("resource").map((entry) => entry.name).filter((name) => !before.has(name)),
        pinnedPlayerDeclaration: frame?.srcdoc.includes(
          "@hyperframes/player@0.8.114/dist/hyperframes-player.global.js"
        ) ?? false,
        iframeSandbox: frame?.getAttribute("sandbox"),
        status: dialog.querySelector(".modal-status")?.textContent,
        dependencyAcceptance: state === "ready" && validPlayback(proof)
      };
    } finally {
      document.querySelector(".modal-close")?.click();
    }
  }
  return __toCommonJS(actual_player_observer_exports);
})();
return Factory.default(...args);
})();
}
