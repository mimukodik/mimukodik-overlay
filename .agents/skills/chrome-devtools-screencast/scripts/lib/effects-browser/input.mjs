// packages/effects-browser/src/input.ts
var pageText = (value) => String(value);
function truthyProperty(value, key) {
  const hasValue = Boolean(value);
  return hasValue ? Reflect.get(Object(value), key, value) : void 0;
}
function pageURL(value, base) {
  const result = Reflect.construct(URL, [value, base]);
  if (!(result instanceof URL))
    throw new TypeError("URL constructor returned no URL");
  return result;
}
export {
  pageText,
  pageURL,
  truthyProperty
};
