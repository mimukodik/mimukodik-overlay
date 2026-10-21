/** Zero-argument actual-browser screenshot preparation. */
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

  // packages/catalog-browser/test/chrome/screenshot-en-list.ts
  var screenshot_en_list_exports = {};
  __export(screenshot_en_list_exports, {
    default: () => enList
  });

  // packages/catalog-browser/test/chrome/screenshot-state.ts
  function prepare(language = "hu", view = "grid") {
    if (language !== "hu" && language !== "en" || view !== "grid" && view !== "list")
      throw new Error("Invalid screenshot state");
    const viewer = globalThis.catalogViewer;
    if (viewer === void 0) throw new Error("Missing viewer");
    viewer.action("reset", false);
    viewer.action("query", "");
    viewer.action("category", "all");
    viewer.action("language", language);
    viewer.action("view", view);
    globalThis.scrollTo({ top: 0, left: 0, behavior: "instant" });
    return {
      state: viewer.getState(),
      records: document.querySelectorAll("article").length,
      lang: document.documentElement.lang,
      title: document.title,
      viewport: { width: innerWidth, height: innerHeight },
      scroll: { x: scrollX, y: scrollY }
    };
  }

  // packages/catalog-browser/test/chrome/screenshot-en-list.ts
  function enList() {
    return prepare("en", "list");
  }
  return __toCommonJS(screenshot_en_list_exports);
})();
return Factory.default(...args);
})();
}
