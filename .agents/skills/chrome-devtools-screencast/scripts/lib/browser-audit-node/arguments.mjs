// packages/browser-audit-node/src/arguments.ts
function argumentsOf(args, keys, required2) {
  const values = /* @__PURE__ */ new Map();
  for (let n = 0; n < args.length; n += 2) {
    const key = args[n], value = args[n + 1];
    if (key === void 0 || !keys.includes(key) || value === void 0 || value === "")
      throw new Error("invalid arguments");
    values.set(key.slice(2), value);
  }
  for (const key of required2)
    if (!values.has(key)) throw new Error("missing --" + key);
  return values;
}
function required(values, key) {
  const value = values.get(key);
  if (value === void 0) throw new Error("missing --" + key);
  return value;
}
function endpointOf(value) {
  const endpoint = new URL(value);
  if (endpoint.protocol !== "http:" || !["127.0.0.1", "localhost", "[::1]"].includes(endpoint.hostname))
    throw new Error("endpoint must be a local owned Chrome");
  return endpoint;
}
export {
  argumentsOf,
  endpointOf,
  required
};
