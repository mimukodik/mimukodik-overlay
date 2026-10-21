// packages/catalog-node/src/json-order.ts
var inputOrder = /* @__PURE__ */ new WeakMap();
function rememberOrder(value, keys) {
  inputOrder.set(value, keys);
}
function orderedKeys(value) {
  const original = inputOrder.get(value) ?? [];
  return [
    ...original.filter((key) => Object.hasOwn(value, key)),
    ...Object.keys(value).filter((key) => !original.includes(key))
  ];
}
function omitOwn(value, omitted) {
  const keys = orderedKeys(value).filter((key) => !omitted.includes(key));
  const result = Object.fromEntries(keys.map((key) => [key, value[key]]));
  rememberOrder(result, keys);
  return result;
}
export {
  omitOwn,
  orderedKeys,
  rememberOrder
};
