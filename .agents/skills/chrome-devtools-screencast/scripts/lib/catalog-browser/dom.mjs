// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}

// packages/catalog-browser/src/dom.ts
import { stringValue } from "../contracts/catalog.mjs";
function element(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className !== void 0 && truthy(className)) node.className = className;
  if (text !== void 0)
    node.textContent = text === null ? null : stringValue(text);
  return node;
}
function required(value, message = "Missing required catalog node") {
  if (value === null || value === void 0) throw new Error(message);
  return value;
}
function externalLink(doc, parent, label, url) {
  const link = element(doc, "a", "external-link", label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  parent.append(link);
}
export {
  element,
  externalLink,
  required
};
