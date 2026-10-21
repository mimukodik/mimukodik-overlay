// packages/catalog-browser/src/programs/config.ts
import { object } from "../../contracts/catalog.mjs";
function config(doc) {
  const text = doc.currentScript?.previousElementSibling?.textContent;
  const value = JSON.parse(text ?? "null");
  if (!object(value)) throw new Error("Invalid preview configuration");
  return value;
}
export {
  config
};
