/** Owned actual-Chrome observations; fixture player is explicitly a substituted external dependency. */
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

  // packages/catalog-browser/test/chrome/chrome-observer.ts
  var chrome_observer_exports = {};
  __export(chrome_observer_exports, {
    default: () => observe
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
  function object(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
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

  // packages/catalog-browser/test/chrome/chrome-observer.ts
  async function observe() {
    const viewer = globalThis.catalogViewer;
    if (viewer === void 0) throw new Error("Missing auto-mounted catalog");
    const checks = [];
    const check = (name, actual, expected) => {
      checks.push({ name, actual, expected });
      if (JSON.stringify(actual) !== JSON.stringify(expected))
        throw new Error("Chrome observer failed: " + name);
    };
    for (const language of ["hu", "en"])
      for (const view of ["grid", "list"]) {
        viewer.action("language", language);
        viewer.action("view", view);
        check(
          language + "/" + view + "/491",
          document.querySelectorAll("article").length,
          491
        );
        check(
          language + "/" + view + "/no eager media",
          document.querySelectorAll("iframe,img,video,dialog").length,
          0
        );
      }
    viewer.action("query", "kiemeles");
    viewer.action("category", "caption");
    const ids = [...document.querySelectorAll("article code")].map(
      (node) => node.textContent
    );
    check("caption selection nonempty", ids.length > 0, true);
    viewer.action("language", "hu");
    check("query retained", viewer.getState().query, "kiemeles");
    viewer.action("reset", true);
    viewer.action("category", "highlight");
    check("changed category clears", viewer.getState().query, "");
    viewer.action("category", "all");
    viewer.action("reset", false);
    const links = [...document.querySelectorAll("a")], failures = links.flatMap(
      (link, index) => link.target === "_blank" && link.rel === "noopener noreferrer" ? [] : [{ index, href: link.href, target: link.target, rel: link.rel }]
    );
    const externalLinks = {
      count: links.length,
      failureCount: failures.length,
      failures: failures.slice(0, 10)
    };
    if (truthy(failures.length)) throw new Error(JSON.stringify(externalLinks));
    check(
      "every external target safe",
      links.every((link) => link.target === "_blank"),
      true
    );
    check(
      "every external relation safe",
      links.every((link) => link.rel === "noopener noreferrer"),
      true
    );
    const fetchOriginal = globalThis.fetch;
    globalThis.fetch = () => Promise.resolve(
      new Response(
        JSON.stringify({ html: "<head></head><p>Owned payload fixture</p>" }),
        { status: 200 }
      )
    );
    try {
      await viewer.openPreview("hyperframes:block:ai-chat-reveal");
      const dialog = required(document.querySelector("dialog")), frame = required(dialog.querySelector("iframe"));
      check("native sandbox", frame.getAttribute("sandbox"), "allow-scripts");
      check("native inert", document.getElementById("app")?.inert, true);
      check(
        "native close focused",
        document.activeElement?.className,
        "modal-close"
      );
      await new Promise((resolve, reject) => {
        const start = performance.now();
        const timer = setInterval(() => {
          if (dialog.dataset["previewState"] === "ready") {
            clearInterval(timer);
            resolve();
          } else if (performance.now() - start > 5e3) {
            clearInterval(timer);
            reject(new Error("Owned fixture player handshake not ready"));
          }
        }, 25);
      });
      check(
        "native measured proof",
        validPlayback(
          JSON.parse(fallback(dialog.dataset["proof"], () => "null"))
        ),
        true
      );
      check(
        "native exact pinned player",
        required(globalThis.catalogFixtureAssigned?.at(-1)).includes(
          "@hyperframes/player@0.8.114/dist/hyperframes-player.global.js"
        ),
        true
      );
      const close = required(
        dialog.querySelector(".modal-close")
      );
      close.click();
      check(
        "native removed",
        document.querySelectorAll("iframe,dialog").length,
        0
      );
      check("inert restored", document.getElementById("app")?.inert, false);
    } finally {
      globalThis.fetch = fetchOriginal;
    }
    await viewer.openPreview("motion-primitives:react:animated-background");
    const external = required(document.querySelector("dialog"));
    check(
      "foreign remains unconfirmed",
      external.dataset["previewState"],
      "external"
    );
    required(external.querySelector(".modal-close")).click();
    check(
      "foreign disposed",
      document.querySelectorAll("dialog,iframe").length,
      0
    );
    const data = JSON.parse(
      required(document.getElementById("catalog-data")).textContent
    );
    check(
      "payload retained records",
      Array.isArray(property(data, "records")) ? property(property(data, "records"), "length") : null,
      491
    );
    check("source extensions preserved", object(data), true);
    return {
      checks,
      externalLinks,
      assignedSrcdoc: globalThis.catalogFixtureAssigned?.slice(),
      actualBrowser: true,
      externalPlayer: "deterministic typed fixture substituted for pinned requested CDN bytes",
      upstreamAudit: false
    };
  }
  return __toCommonJS(chrome_observer_exports);
})();
return Factory.default(...args);
})();
}
