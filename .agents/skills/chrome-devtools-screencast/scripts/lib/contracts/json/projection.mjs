// packages/contracts/src/json/projection.ts
import { isNumberToken } from "../numbers.mjs";
import { isOriginalJsonValue } from "./value.mjs";
import {
  isOriginalText,
  joinOriginalText,
  originalFieldPath,
  originalTextUtf8
} from "./text.mjs";
function projectOriginalJsonUtf8(input, path = "$") {
  if (!isOriginalJsonValue(input))
    return {
      ok: false,
      error: { path, message: "invalid lossless JSON value" }
    };
  function project(value, here) {
    if (isOriginalText(value)) {
      const text = originalTextUtf8(value);
      return text.ok ? text : {
        ok: false,
        error: { path: here, message: "expected valid UTF8 string" }
      };
    }
    if (value === null || typeof value === "boolean")
      return { ok: true, value };
    if (isNumberToken(value)) {
      switch (value.kind) {
        case "integer":
          return { ok: true, value: { kind: "integer", value: value.value } };
        case "float":
          return { ok: true, value: { kind: "float", value: value.value } };
      }
    }
    if (isObject(value)) {
      const output = /* @__PURE__ */ new Map();
      for (const [key, item] of value) {
        const child = originalFieldPath(here, key), text = originalTextUtf8(key);
        if (!text.ok)
          return {
            ok: false,
            error: { path: child, message: "expected valid UTF8 string" }
          };
        const result = project(item, child);
        if (!result.ok) return result;
        output.set(text.value, result.value);
      }
      return { ok: true, value: output };
    }
    if (isArray(value)) {
      const output = [];
      for (const item of value) {
        const result = project(
          item,
          joinOriginalText([here, `[${String(output.length)}]`])
        );
        if (!result.ok) return result;
        output.push(result.value);
      }
      return { ok: true, value: output };
    }
    return {
      ok: false,
      error: { path: here, message: "invalid lossless JSON container" }
    };
  }
  return project(input, path);
}
function isArray(value) {
  return Array.isArray(value);
}
function isObject(value) {
  return value instanceof Map;
}
export {
  projectOriginalJsonUtf8
};
