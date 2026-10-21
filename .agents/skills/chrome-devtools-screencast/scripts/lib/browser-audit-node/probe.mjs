// packages/browser-audit-node/src/probe.ts
import { truthy } from "./data.mjs";
import { rgba, blend, evaluateColor } from "./colors.mjs";
function probe(doc) {
  const results = [], view = doc.defaultView;
  if (view === null) throw new Error("Document has no window");
  const win = view;
  function colors(element, color, exterior, pseudo) {
    const ancestry = [];
    for (let node = element; node !== null; node = node.parentElement)
      ancestry.unshift(node);
    let background = [255, 255, 255];
    const layers = [];
    for (const node of ancestry) {
      const style = win.getComputedStyle(node), before = background;
      if (!exterior || node !== element)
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
  function check(element, color, type, nontext = false, exterior = false, pseudo) {
    const style = pseudo ?? win.getComputedStyle(element), { foreground, background } = colors(element, color, exterior, pseudo), size = Number.parseFloat(style.fontSize), parsedWeight = Number(style.fontWeight), weight = truthy(parsedWeight) ? parsedWeight : 400;
    results.push({
      selector: element.tagName.toLowerCase() + "." + element.className.replaceAll(/\s+/gu, "."),
      type,
      foreground,
      background,
      font_size: size,
      font_weight: weight,
      ...evaluateColor(foreground, background, size, weight, nontext)
    });
  }
  for (const element of doc.querySelectorAll("body *")) {
    const style = win.getComputedStyle(element);
    if (element.getClientRects().length === 0 || style.visibility === "hidden" || element.closest("[inert]") !== null || element.closest("script,style,noscript") !== null || "disabled" in element && truthy(element.disabled))
      continue;
    if ([...element.childNodes].some(
      (node) => node.nodeType === 3 && truthy(node.textContent?.trim())
    ))
      check(element, style.color, "text");
    if (element.matches("input[placeholder]")) {
      const placeholder = win.getComputedStyle(element, "::placeholder");
      check(
        element,
        placeholder.color,
        "placeholder",
        false,
        false,
        placeholder
      );
    }
    if (element.matches("input[type=checkbox]:checked")) {
      const mark = win.getComputedStyle(element, "::after");
      check(element, mark.borderRightColor, "checkbox-mark", true, false, mark);
      check(element, style.backgroundColor, "checkbox-fill", true, true);
    }
    if (element.matches("button,input") && Number.parseFloat(style.borderTopWidth) > 0 && style.borderTopStyle !== "none") {
      check(element, style.borderTopColor, "control-border-inner", true);
      check(element, style.borderTopColor, "control-border-outer", true, true);
    }
    if (Number.parseFloat(style.outlineWidth) > 0 && style.outlineStyle !== "none")
      check(element, style.outlineColor, "focus-outline", true, true);
    if (style.boxShadow !== "none" && element.matches(".selected,.active")) {
      const color = style.boxShadow.match(/rgba?\([^)]+\)/u)?.[0];
      if (color !== void 0)
        check(element, color, "selected-indicator", true);
    }
  }
  return results;
}
export {
  probe
};
