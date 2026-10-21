// packages/contracts/src/coercion/index.ts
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
export {
  concatenationText as default,
  templateText
};
