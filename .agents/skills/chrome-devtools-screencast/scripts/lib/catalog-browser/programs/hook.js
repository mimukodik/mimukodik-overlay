/** Runs inside the owned native preview; only the two original keys are relayed. */
"use strict";
(() => {
  // packages/contracts/src/catalog/browser.ts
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

  // packages/catalog-browser/src/programs/hook.ts
  var token = config(document)["token"];
  document.addEventListener(
    "keydown",
    (event) => {
      if (event.key !== "Escape" && event.key !== "Tab") return;
      event.preventDefault();
      parent.postMessage(
        { type: "catalog-preview-key", token, key: event.key },
        "*"
      );
    },
    true
  );
})();
