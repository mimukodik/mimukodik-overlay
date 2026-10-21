"use strict";
(() => {
  // typed-program:catalog-program:fixture-player
  var catalog_program_fixture_player_default = '/** Deterministic test dependency substituted only for the requested pinned CDN player bytes. */\n"use strict";\n(() => {\n  // packages/catalog-browser/test/chrome/player-fixture.ts\n  var FixturePlayer = class extends HTMLElement {\n    ready = true;\n    duration = 4;\n    currentTime = 0;\n    timer;\n    play() {\n      if (this.timer === void 0)\n        this.timer = setInterval(() => {\n          this.currentTime += 0.1;\n        }, 50);\n    }\n    disconnectedCallback() {\n      clearInterval(this.timer);\n    }\n    connectedCallback() {\n      this.textContent = "Owned player fixture";\n      this.style.cssText = "display:block;padding:20px;color:white";\n    }\n  };\n  customElements.define("hyperframes-player", FixturePlayer);\n})();\n';

  // packages/catalog-browser/test/chrome/fixture-adapter.ts
  var descriptor = Object.getOwnPropertyDescriptor(
    HTMLIFrameElement.prototype,
    "srcdoc"
  );
  var setter = descriptor === void 0 ? void 0 : Reflect.get(descriptor, "set");
  if (descriptor === void 0 || typeof setter !== "function")
    throw new Error("Missing native srcdoc setter");
  var pinned = '<script src="https://cdn.jsdelivr.net/npm/@hyperframes/player@0.8.114/dist/hyperframes-player.global.js"><\/script>';
  var assigned = [];
  globalThis.catalogFixtureAssigned = assigned;
  Object.defineProperty(HTMLIFrameElement.prototype, "srcdoc", {
    ...descriptor,
    set(value) {
      assigned.push(value);
      const html = value.replace(pinned, "<script>" + catalog_program_fixture_player_default + "<\/script>");
      Reflect.apply(setter, this, [html]);
    }
  });
})();
