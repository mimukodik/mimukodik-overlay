"use strict";
(() => {
  // tooling/skill/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  // tooling/skill/contracts/src/coercion/index.ts
  function isFunction(value) {
    return typeof value === "function";
  }
  function nativeFunction(source, key) {
    const value = Reflect.get(source, key);
    if (!isFunction(value)) throw new TypeError("Native function unavailable");
    return value;
  }
  var apply = nativeFunction(Function.prototype, "apply");
  var concat = nativeFunction(String.prototype, "concat");
  var callableMarker = new Error("owned callable probe");
  var probeArguments = {
    get length() {
      throw callableMarker;
    }
  };
  function callable(value) {
    try {
      Reflect.apply(apply, value, [void 0, probeArguments]);
    } catch (error) {
      return error === callableMarker;
    }
    return false;
  }
  function reference(value) {
    return Object(value) === value;
  }
  function templateText(value) {
    const result = Reflect.apply(concat, "", [value]);
    if (typeof result !== "string")
      throw new TypeError("Native text function returned no string");
    return result;
  }
  function unavailable() {
    templateText(/* @__PURE__ */ Object.create(null));
    throw new TypeError("Native conversion unexpectedly accepted no primitive");
  }
  function concatenationText(value) {
    if (!reference(value)) return templateText(value);
    const hook = Reflect.get(value, Symbol.toPrimitive);
    if (hook !== void 0 && hook !== null) {
      if (!callable(hook)) {
        return templateText(
          new Proxy(value, {
            get(target, key, receiver) {
              return key === Symbol.toPrimitive ? hook : Reflect.get(target, key, receiver);
            }
          })
        );
      }
      const result = Reflect.apply(hook, value, ["default"]);
      return reference(result) ? unavailable() : templateText(result);
    }
    for (const key of ["valueOf", "toString"]) {
      const method = Reflect.get(value, key);
      if (callable(method)) {
        const result = Reflect.apply(method, value, []);
        if (!reference(result)) return templateText(result);
      }
    }
    return unavailable();
  }

  // tooling/skill/fixture-browser/src/test-page.ts
  function element(id) {
    const el = document.getElementById(id);
    if (!el) throw new Error("Fixture element is missing: " + id);
    return el;
  }
  function errorMessage(error) {
    if (error === null || error === void 0)
      throw new TypeError("Fixture request rejected without an error value");
    return templateText(Reflect.get(Object(error), "message", error));
  }
  function cart(value) {
    return isRecord(value) && Array.isArray(value["items"]) && typeof value["total"] === "number" && Number.isFinite(value["total"]);
  }
  var log = element("log");
  var add = (event) => {
    const target = event.target;
    const id = target ? Reflect.get(target, "id") : void 0;
    const nodeName = Boolean(id) || !target ? void 0 : Reflect.get(target, "nodeName");
    const lowerName = () => {
      const value = target ? Reflect.get(target, "nodeName") : void 0;
      const method = Reflect.get(Object(value), "toLowerCase", value);
      return Reflect.apply(Reflect.apply, Reflect, [method, value, []]);
    };
    const name = Boolean(id) ? "#" + concatenationText(target ? Reflect.get(target, "id") : void 0) : Boolean(nodeName) ? templateText(lowerName()) : "document";
    log.appendChild(
      document.createTextNode(
        `${(/* @__PURE__ */ new Date()).toISOString().slice(11, 23)}  ${event.type.padEnd(11)} target=${name}  isTrusted=${String(event.isTrusted)}
`
      )
    );
    log.scrollTop = log.scrollHeight;
  };
  for (const type of ["pointerdown", "click", "keydown"])
    document.addEventListener(type, add, true);
  for (const id of ["btn-light", "btn-dark"]) {
    const button = element(id);
    let count = 0;
    button.addEventListener("click", () => {
      count++;
      button.textContent = "Kattint\xE1s: " + String(count);
    });
  }
  var inner = element("btn-inner");
  inner.addEventListener("click", () => {
    inner.textContent = "Bels\u0151 gomb: kattintva";
  });
  var bottom = element("btn-bottom");
  bottom.addEventListener("click", () => {
    bottom.textContent = "Alul kattintva";
  });
  element("btn-cart").addEventListener("click", () => {
    (async () => {
      try {
        const response = await fetch("demo-api/kosar.json");
        const data = await response.json();
        if (!cart(data)) throw new Error("Invalid cart response");
        console.info(
          `Kos\xE1r bet\xF6ltve: ${String(data.items.length)} t\xE9tel, ${String(data.total)} Ft`
        );
      } catch (error) {
        console.error(`A k\xE9r\xE9s nem ment el: ${errorMessage(error)}`);
      }
    })().catch((error) => {
      globalThis.reportError(error);
    });
  });
  element("btn-coupon").addEventListener("click", () => {
    (async () => {
      try {
        const response = await fetch("demo-api/kupon/NYAR25.json");
        if (!response.ok)
          console.warn(
            `A NYAR25 kupon nem tal\xE1lhat\xF3 (${String(response.status)})`
          );
      } catch (error) {
        console.error(`A k\xE9r\xE9s nem ment el: ${errorMessage(error)}`);
      }
    })().catch((error) => {
      globalThis.reportError(error);
    });
  });
  element("btn-pay").addEventListener("click", () => {
    (async () => {
      try {
        const response = await fetch("demo-api/fizetes", {
          method: "POST",
          body: JSON.stringify({ osszeg: 12990 })
        });
        if (!response.ok)
          console.error(
            `Fizet\xE9s sikertelen: ${String(response.status)} ${response.statusText}`
          );
      } catch (error) {
        console.error(`A k\xE9r\xE9s nem ment el: ${errorMessage(error)}`);
      }
    })().catch((error) => {
      globalThis.reportError(error);
    });
  });
  console.log("Pr\xF3baoldal bet\xF6ltve");
})();
