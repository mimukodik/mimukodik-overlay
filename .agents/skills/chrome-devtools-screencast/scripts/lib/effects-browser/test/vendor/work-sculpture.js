// packages/effects-browser/test/fixtures/sculpture.ts
var figures = /* @__PURE__ */ new Set();
function teardown() {
  for (const figure of figures) figure.dataset["closed"] = "true";
}
function mountSculpture(figure) {
  figures.add(figure);
  figure.dataset["mounted"] = "true";
  document.addEventListener("astro:before-swap", teardown);
}
export {
  mountSculpture
};
