/** (operation, data) => observed JSON. Owned audit-only page callable. */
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

  // packages/browser-audit-node/src/page/api.ts
  var api_exports = {};
  __export(api_exports, {
    default: () => page
  });

  // packages/contracts/src/core/index.ts
  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  // packages/browser-audit-node/src/data.ts
  function object(value) {
    if (!isRecord(value)) throw new TypeError("Expected object");
    return value;
  }
  function text(value) {
    if (typeof value !== "string") throw new TypeError("Expected string");
    return value;
  }
  function list(value) {
    if (!Array.isArray(value)) throw new TypeError("Expected array");
    return value;
  }
  var fallback = (value, otherwise) => truthy(value) ? value : otherwise;
  function truthy(value) {
    const result = Boolean(value);
    return result;
  }

  // packages/browser-audit-node/src/colors.ts
  function rgba(value) {
    const match = value.match(/rgba?\(([^)]+)\)/u), body = match?.[1];
    if (body === void 0)
      throw new Error("unsupported computed color: " + value);
    const parts = body.split(/[\s,/]+/u).filter(Boolean).map(Number);
    const [r, g, b, a = 1] = parts;
    if (r === void 0 || g === void 0 || b === void 0 || parts.some((n) => !Number.isFinite(n)))
      throw new Error("invalid color");
    return [r, g, b, a];
  }
  function blend(foreground, background, alpha = foreground[3] ?? 1) {
    return [
      foreground[0] * alpha + background[0] * (1 - alpha),
      foreground[1] * alpha + background[1] * (1 - alpha),
      foreground[2] * alpha + background[2] * (1 - alpha)
    ];
  }
  function luminance(rgb) {
    const channel = (value) => {
      const n = value / 255;
      return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
    };
    return channel(rgb[0]) * 0.2126 + channel(rgb[1]) * 0.7152 + channel(rgb[2]) * 0.0722;
  }
  function contrast(a, b) {
    const x = luminance(a), y = luminance(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  }
  function threshold(size, weight, nontext = false) {
    return nontext ? 3 : size >= 24 || size >= 14 * 96 / 72 && weight >= 700 ? 4.5 : 7;
  }
  function evaluateColor(foreground, background, size = 14, weight = 400, nontext = false) {
    const ratio = contrast(foreground, background), required = threshold(size, weight, nontext);
    return { ratio, required, pass: ratio >= required };
  }

  // packages/browser-audit-node/src/probe.ts
  function probe(doc) {
    const results = [], view = doc.defaultView;
    if (view === null) throw new Error("Document has no window");
    const win = view;
    function colors(element2, color, exterior, pseudo) {
      const ancestry = [];
      for (let node = element2; node !== null; node = node.parentElement)
        ancestry.unshift(node);
      let background = [255, 255, 255];
      const layers = [];
      for (const node of ancestry) {
        const style = win.getComputedStyle(node), before = background;
        if (!exterior || node !== element2)
          background = blend(rgba(style.backgroundColor), background);
        const opacity = Number(style.opacity);
        if (opacity < 1) layers.push({ opacity, before });
      }
      const pseudoOpacity = pseudo === void 0 ? 1 : Number(pseudo.opacity), surface = pseudo === void 0 ? background : blend(rgba(pseudo.backgroundColor), background);
      let foreground = blend(rgba(color), surface);
      if (pseudo !== void 0) {
        foreground = blend(foreground, background, pseudoOpacity);
        background = blend(surface, background, pseudoOpacity);
      }
      for (const layer of layers.toReversed()) {
        foreground = blend(foreground, layer.before, layer.opacity);
        background = blend(background, layer.before, layer.opacity);
      }
      return { foreground, background };
    }
    function check(element2, color, type, nontext = false, exterior = false, pseudo) {
      const style = pseudo ?? win.getComputedStyle(element2), { foreground, background } = colors(element2, color, exterior, pseudo), size = Number.parseFloat(style.fontSize), parsedWeight = Number(style.fontWeight), weight = truthy(parsedWeight) ? parsedWeight : 400;
      results.push({
        selector: element2.tagName.toLowerCase() + "." + element2.className.replaceAll(/\s+/gu, "."),
        type,
        foreground,
        background,
        font_size: size,
        font_weight: weight,
        ...evaluateColor(foreground, background, size, weight, nontext)
      });
    }
    for (const element2 of doc.querySelectorAll("body *")) {
      const style = win.getComputedStyle(element2);
      if (element2.getClientRects().length === 0 || style.visibility === "hidden" || element2.closest("[inert]") !== null || element2.closest("script,style,noscript") !== null || "disabled" in element2 && truthy(element2.disabled))
        continue;
      if ([...element2.childNodes].some(
        (node) => node.nodeType === 3 && truthy(node.textContent?.trim())
      ))
        check(element2, style.color, "text");
      if (element2.matches("input[placeholder]")) {
        const placeholder = win.getComputedStyle(element2, "::placeholder");
        check(
          element2,
          placeholder.color,
          "placeholder",
          false,
          false,
          placeholder
        );
      }
      if (element2.matches("input[type=checkbox]:checked")) {
        const mark = win.getComputedStyle(element2, "::after");
        check(element2, mark.borderRightColor, "checkbox-mark", true, false, mark);
        check(element2, style.backgroundColor, "checkbox-fill", true, true);
      }
      if (element2.matches("button,input") && Number.parseFloat(style.borderTopWidth) > 0 && style.borderTopStyle !== "none") {
        check(element2, style.borderTopColor, "control-border-inner", true);
        check(element2, style.borderTopColor, "control-border-outer", true, true);
      }
      if (Number.parseFloat(style.outlineWidth) > 0 && style.outlineStyle !== "none")
        check(element2, style.outlineColor, "focus-outline", true, true);
      if (style.boxShadow !== "none" && element2.matches(".selected,.active")) {
        const color = style.boxShadow.match(/rgba?\([^)]+\)/u)?.[0];
        if (color !== void 0)
          check(element2, color, "selected-indicator", true);
      }
    }
    return results;
  }

  // packages/browser-audit-node/src/page/observations.ts
  function player() {
    const frame = [...document.querySelectorAll("iframe")].find(
      (element2) => truthy(element2.getAttribute("srcdoc")?.includes("hyperframes-player"))
    );
    try {
      return frame?.contentDocument?.querySelector("hyperframes-player") ?? null;
    } catch {
      return null;
    }
  }
  function field(value, key) {
    if (value === null) return void 0;
    const result = Reflect.get(value, key);
    return result;
  }
  function nativeObservation() {
    const frame = [...document.querySelectorAll("iframe")].find(
      (element2) => truthy(element2.getAttribute("srcdoc")?.includes("hyperframes-player"))
    ), p = player();
    return {
      title: document.title,
      url: location.href,
      payload: frame?.getAttribute("srcdoc")?.match(/var PAYLOAD = "([^"]+)"/u)?.[1] ?? "",
      ready: truthy(field(p, "ready")),
      duration: fallback(field(p, "duration"), 0),
      time: fallback(field(p, "currentTime"), 0),
      paused: field(p, "paused") ?? true
    };
  }
  function play() {
    const p = player(), fn = field(p, "play");
    if (typeof fn === "function") Reflect.apply(fn, p, []);
  }
  function panels() {
    return [
      ...document.querySelectorAll('[role="tabpanel"][data-state="active"]')
    ].filter(
      (panel) => panel.parentElement?.querySelector('[role="tab"][data-state="active"]')?.textContent.trim() === "Preview"
    );
  }
  function embeddedObservation(raw) {
    const name = text(object(raw)["name"]), targets = panels(), named = document.querySelector('[data-animation="' + name + '"]');
    return {
      title: document.title,
      url: location.href,
      heading: [...document.querySelectorAll("h1")].map((heading) => heading.textContent).join(" "),
      named: fallback(named?.getAttribute("data-animation"), ""),
      panels: targets.length,
      signature: targets.map(
        (panel) => [panel, ...panel.querySelectorAll("*")].slice(0, 300).map((element2) => {
          const style = getComputedStyle(element2);
          return [
            element2.childElementCount > 0 ? null : element2.textContent,
            style.transform,
            style.opacity,
            style.filter,
            style.backgroundPosition
          ].join("|");
        }).join(";")
      ).join("").slice(0, 2e5),
      animations: document.getAnimations().map((animation) => ({
        name: fallback(field(animation, "animationName"), ""),
        time: animation.currentTime
      }))
    };
  }
  function animate(raw) {
    const record = object(raw);
    if (record["source_id"] === "animate-css") {
      const target = document.querySelector(
        '[data-animation="' + text(record["name"]) + '"] .animation-item--title'
      );
      if (!(target instanceof HTMLElement))
        throw new Error("Missing animation item");
      target.click();
      return;
    }
    for (const panel of panels()) {
      const button = [...panel.querySelectorAll("button")].find(
        (element2) => truthy(element2.textContent.trim()) && !truthy(element2.getAttribute("aria-label"))
      );
      button?.click();
      for (const node of [panel, ...panel.querySelectorAll("button,span")].slice(
        0,
        30
      )) {
        node.dispatchEvent(
          new MouseEvent("mouseover", {
            bubbles: true,
            clientX: 100,
            clientY: 100
          })
        );
        node.dispatchEvent(
          new PointerEvent("pointermove", {
            bubbles: true,
            clientX: 100,
            clientY: 100
          })
        );
      }
    }
  }

  // packages/browser-audit-node/src/audit-probe.ts
  function invoke(target, method, args = []) {
    const receiver = object(target), fn = receiver[method];
    if (typeof fn !== "function")
      throw new TypeError("Missing DOM method: " + method);
    const result = Reflect.apply(fn, target, args);
    return result;
  }
  function installAuditProbe(doc, raw) {
    const bindings = list(raw).map(object), data = object(invoke(doc, "getElementById", ["catalog-data"])), shell = object(invoke(doc, "getElementById", ["app"]));
    const payloadValue = JSON.parse(text(data["textContent"])), payload = object(payloadValue), records = list(payload["records"]).map(object), revisions = object(payload["revisions"]);
    let current;
    const close = () => {
      if (current !== void 0) invoke(current, "remove");
      current = void 0;
      shell["inert"] = false;
    };
    const open = async (id, url) => {
      close();
      const binding = bindings.find(
        (row) => row["id"] === id && row["url"] === url
      ), record = records.find((row) => row["id"] === id);
      if (binding === void 0 || record === void 0 || record["source_id"] !== binding["source_id"] || record["id"] !== String(record["source_id"]) + ":" + String(record["kind"]) + ":" + String(record["name"]) || revisions[text(record["source_id"])] !== binding["revision"] || record["catalog_url"] !== binding["url"])
        throw new Error("audit target not bound");
      const bytes = new TextEncoder().encode(
        JSON.stringify([record["catalog_url"] ?? null, record["preview_urls"]])
      );
      const digest = [
        ...new Uint8Array(
          await globalThis.crypto.subtle.digest("SHA-256", bytes)
        )
      ].map((byte) => byte.toString(16).padStart(2, "0")).join("");
      if (digest !== binding["target_fingerprint"])
        throw new Error("audit target fingerprint changed");
      const create = (tag) => object(invoke(doc, "createElement", [tag]));
      const dialog = create("dialog");
      dialog["className"] = "preview-dialog";
      const frame = create("iframe");
      frame["className"] = "modal-frame";
      frame["title"] = text(record["title"]);
      invoke(frame, "setAttribute", [
        "sandbox",
        "allow-scripts allow-same-origin"
      ]);
      const content = create("div");
      content["className"] = "modal-content";
      const button = create("button");
      button["className"] = "modal-close";
      button["textContent"] = "Close audit probe";
      invoke(button, "addEventListener", ["click", close]);
      invoke(dialog, "addEventListener", [
        "cancel",
        (event) => {
          invoke(event, "preventDefault");
          close();
        }
      ]);
      invoke(dialog, "append", [button, content]);
      invoke(content, "append", [frame]);
      invoke(object(doc)["body"], "append", [dialog]);
      current = dialog;
      shell["inert"] = true;
      invoke(dialog, "showModal");
      frame["src"] = text(binding["url"]);
      return {
        id: binding["id"],
        source_id: binding["source_id"],
        revision: binding["revision"],
        target_fingerprint: binding["target_fingerprint"],
        url: frame["src"]
      };
    };
    return { open, close };
  }

  // packages/browser-audit-node/src/page/api.ts
  function global(name) {
    const value = Reflect.get(globalThis, name);
    return value;
  }
  function invoke2(target, method, args) {
    const fn = object(target)[method];
    if (typeof fn !== "function")
      throw new Error("Missing page method: " + method);
    const value = Reflect.apply(fn, target, args);
    return value;
  }
  function element(raw) {
    const target = document.querySelector(text(object(raw)["selector"]));
    return target instanceof HTMLElement ? target : null;
  }
  function page(operation, data) {
    switch (operation) {
      case "loaded":
        return truthy(global("catalogViewer"));
      case "payload": {
        const value = JSON.parse(
          document.getElementById("catalog-data")?.textContent ?? "null"
        );
        return value;
      }
      case "probe":
        return document.fonts.ready.then(() => probe(document));
      case "native":
        return nativeObservation();
      case "play":
        play();
        return null;
      case "embedded":
        return embeddedObservation(data);
      case "animate":
        animate(data);
        return null;
      case "action": {
        const row = object(data);
        return invoke2(global("catalogViewer"), "action", [
          text(row["name"]),
          row["value"]
        ]);
      }
      case "preview": {
        const row = object(data);
        return invoke2(global("catalogViewer"), "openPreview", [
          text(row["id"]),
          row["index"]
        ]);
      }
      case "box": {
        const node = element(data);
        if (node === null) return null;
        for (let parent = node.parentElement; parent !== null; parent = parent.parentElement)
          if (parent instanceof HTMLDetailsElement) parent.open = true;
        node.scrollIntoView({ block: "center" });
        return node.getBoundingClientRect().toJSON();
      }
      case "focus": {
        const node = element(data);
        node?.focus();
        return document.activeElement === node;
      }
      case "blur":
        if (document.activeElement instanceof HTMLElement)
          document.activeElement.blur();
        return null;
      case "hover":
        return element(data)?.matches(":hover") ?? false;
      case "originals": {
        const targets = [...document.querySelectorAll(".original")];
        for (const node of targets)
          if (node instanceof HTMLDetailsElement) node.open = true;
        return targets.length;
      }
      case "state": {
        const dialog = document.querySelector("dialog"), status = document.querySelector(".modal-status");
        const preview = dialog?.dataset["previewState"];
        if (truthy(preview)) return preview;
        const statusValue = status instanceof HTMLElement ? status.dataset["state"] : void 0;
        return truthy(statusValue) ? statusValue : "loading";
      }
      case "close": {
        const button = document.querySelector(".modal-close");
        if (button instanceof HTMLElement) button.click();
        return null;
      }
      case "install-audit": {
        const api = installAuditProbe(document, list(data));
        Reflect.set(globalThis, "catalogAuditProbe", api);
        return true;
      }
      case "open-audit": {
        const row = object(data);
        return invoke2(global("catalogAuditProbe"), "open", [
          text(row["id"]),
          text(row["url"])
        ]);
      }
      default:
        throw new Error("Unknown audit operation: " + operation);
    }
  }
  return __toCommonJS(api_exports);
})();
return Factory.default(...args);
})();
}
