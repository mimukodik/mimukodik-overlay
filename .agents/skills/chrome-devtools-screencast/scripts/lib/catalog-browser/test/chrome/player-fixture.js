/** Deterministic test dependency substituted only for the requested pinned CDN player bytes. */
"use strict";
(() => {
  // packages/catalog-browser/test/chrome/player-fixture.ts
  var FixturePlayer = class extends HTMLElement {
    ready = true;
    duration = 4;
    currentTime = 0;
    timer;
    play() {
      if (this.timer === void 0)
        this.timer = setInterval(() => {
          this.currentTime += 0.1;
        }, 50);
    }
    disconnectedCallback() {
      clearInterval(this.timer);
    }
    connectedCallback() {
      this.textContent = "Owned player fixture";
      this.style.cssText = "display:block;padding:20px;color:white";
    }
  };
  customElements.define("hyperframes-player", FixturePlayer);
})();
