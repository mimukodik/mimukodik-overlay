/** Self-contained iframe player polling and token relay; external runtime remains pinned. */
"use strict";
(() => {
  // packages/catalog-browser/src/truthiness.ts
  function truthy(value) {
    const result = Boolean(value);
    return result;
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

  // packages/catalog-browser/src/programs/config.ts
  function config(doc) {
    const text = doc.currentScript?.previousElementSibling?.textContent;
    const value = JSON.parse(text ?? "null");
    if (!object(value)) throw new Error("Invalid preview configuration");
    return value;
  }

  // packages/catalog-browser/src/programs/player.ts
  var values = config(document);
  var token = values["token"];
  var relay = (key) => {
    parent.postMessage({ type: "catalog-preview-status", key }, "*");
  };
  document.addEventListener(
    "keydown",
    (event) => {
      if (event.key !== "Escape" && event.key !== "Tab") return;
      event.preventDefault();
      relay(event.key);
    },
    true
  );
  window.addEventListener("message", (event) => {
    if (property(event.data, "type") === "catalog-preview-key" && property(event.data, "token") === token)
      relay(property(event.data, "key"));
  });
  var player = document.querySelector("hyperframes-player");
  if (!(player instanceof HTMLElement))
    throw new TypeError("Missing hyperframes-player");
  var previewHTML = values["html"];
  if (typeof previewHTML !== "string")
    throw new TypeError("Missing preview HTML");
  player.setAttribute("srcdoc", previewHTML);
  var first = null;
  var tries = 0;
  var timer = setInterval(() => {
    if (truthy(property(player, "ready"))) {
      const play = property(player, "play");
      if (typeof play !== "function")
        throw new TypeError("p.play is not a function");
      Reflect.apply(play, player, []);
      if (first === null) first = property(player, "currentTime");
      else if (property(player, "currentTime") !== first) {
        parent.postMessage(
          {
            type: "catalog-preview-status",
            proof: {
              ready: true,
              duration: property(player, "duration"),
              first_time: first,
              second_time: property(player, "currentTime")
            }
          },
          "*"
        );
        clearInterval(timer);
      }
    }
    if (++tries > 100) clearInterval(timer);
  }, 100);
})();
