// packages/catalog-browser/src/model.ts
function createState() {
  return {
    query: "",
    category: "all",
    lang: "hu",
    resetOnNavigate: false,
    view: "grid"
  };
}
function transition(state, action) {
  const next = { ...state };
  if (action.type === "query") next.query = action.value;
  if (action.type === "language" && (action.value === "hu" || action.value === "en"))
    next.lang = action.value;
  if (action.type === "view" && (action.value === "grid" || action.value === "list"))
    next.view = action.value;
  if (action.type === "reset") next.resetOnNavigate = Boolean(action.value);
  if (action.type === "category" && action.value !== state.category) {
    next.category = action.value;
    if (state.resetOnNavigate) next.query = "";
  }
  return next;
}
export {
  createState,
  transition
};
