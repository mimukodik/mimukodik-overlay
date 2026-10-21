// packages/contracts/src/json/value.ts
import { isNumberToken } from "../numbers.mjs";
import { isOriginalText } from "./text.mjs";
function jsonValueGuard(isText) {
  return (candidate) => {
    const active = /* @__PURE__ */ new Set();
    function visit(value) {
      if (value === null || isText(value) || typeof value === "boolean" || isNumberToken(value))
        return true;
      if (active.has(value)) return false;
      active.add(value);
      try {
        if (Array.isArray(value)) {
          for (const item of value) if (!visit(item)) return false;
          return true;
        }
        if (value instanceof Map) {
          for (const [key, item] of value)
            if (!isText(key) || !visit(item)) return false;
          return true;
        }
        return false;
      } finally {
        active.delete(value);
      }
    }
    try {
      return visit(candidate);
    } catch (error) {
      if (error instanceof RangeError) return false;
      throw error;
    }
  };
}
var isJsonValue = jsonValueGuard(
  (value) => typeof value === "string"
);
var isOriginalJsonValue = jsonValueGuard(isOriginalText);
export {
  isJsonValue,
  isOriginalJsonValue,
  jsonValueGuard
};
