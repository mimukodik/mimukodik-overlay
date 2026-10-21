// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}
function fallback(value, other) {
  return truthy(value) ? value : other();
}

// packages/catalog-browser/src/view.ts
import { stringValue } from "../contracts/catalog.mjs";
import { element, required } from "./dom.mjs";
import { labels, label } from "./labels.mjs";
import { createState, transition } from "./model.mjs";
import { tree, select, route, groupLabel } from "./selection.mjs";
import { previews } from "./preview/modal.mjs";
import { navigation } from "./navigation.mjs";
import { card } from "./cards.mjs";
function mount(doc, payload) {
  let state = createState();
  const action = (type, value) => {
    state = transition(state, { type, value });
    render();
  };
  const shell = required(doc.getElementById("app")), header = element(doc, "header", "header"), brand = element(doc, "div", "brand");
  const title = element(doc, "h1"), subtitle = element(doc, "p");
  brand.append(title, subtitle);
  const searchWrap = element(doc, "div", "search-wrap"), search = element(doc, "input", "search");
  search.type = "search";
  search.addEventListener("input", () => {
    action("query", search.value);
  });
  const options = element(doc, "div", "search-options"), resetLabel = element(doc, "label", "reset-label"), reset = element(doc, "input");
  reset.type = "checkbox";
  reset.addEventListener("change", () => {
    action("reset", reset.checked);
  });
  const resetText = element(doc, "span");
  resetLabel.append(reset, resetText);
  options.append(resetLabel);
  searchWrap.append(search, options);
  const language = element(doc, "div", "languages");
  for (const lang of ["hu", "en"]) {
    const button = element(doc, "button", "language", lang.toUpperCase());
    button.type = "button";
    button.addEventListener("click", () => {
      action("language", lang);
    });
    button.dataset["language"] = lang;
    language.append(button);
  }
  header.append(brand, searchWrap, language);
  const layout = element(doc, "div", "layout"), sidebar = element(doc, "aside", "sidebar"), nav = element(doc, "nav");
  sidebar.append(nav);
  const main = element(doc, "main", "main"), toolbar = element(doc, "div", "toolbar"), heading = element(doc, "h2"), count = element(doc, "span", "count"), views = element(doc, "div", "views");
  for (const view of ["grid", "list"]) {
    const button = element(doc, "button", "view-button");
    button.type = "button";
    button.dataset["view"] = view;
    button.addEventListener("click", () => {
      action("view", view);
    });
    views.append(button);
  }
  toolbar.append(heading, count, views);
  const policy = element(doc, "p", "policy"), results = element(doc, "div", "results");
  main.append(toolbar, policy, results);
  layout.append(sidebar, main);
  shell.append(header, layout);
  const navModel = tree(payload.records, payload.sources), openGroups = /* @__PURE__ */ new Set(["highlight", "highlight/hyperframes"]), open = previews(doc, shell, payload, () => state.lang);
  function render() {
    const t = labels[state.lang];
    results.classList.toggle("list-view", state.view === "list");
    for (const button of views.children) {
      const view = required(button.getAttribute("data-view"));
      button.textContent = label(state.lang, view) ?? null;
      button.classList.toggle("active", view === state.view);
      button.setAttribute("aria-pressed", String(view === state.view));
    }
    doc.documentElement.lang = state.lang;
    doc.title = t.title;
    title.textContent = t.title;
    subtitle.textContent = t.subtitle;
    search.placeholder = t.search;
    search.setAttribute("aria-label", t.searchLabel);
    search.value = state.query === null ? "" : stringValue(state.query);
    reset.checked = state.resetOnNavigate;
    resetText.textContent = t.reset;
    policy.textContent = t.policy;
    for (const button of language.children) {
      const active = button.getAttribute("data-language") === state.lang;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    language.setAttribute("aria-label", t.language);
    navigation(doc, nav, navModel, openGroups, payload, state, action);
    const selected = select(payload.records, state), [role, source, group] = route(state.category);
    heading.textContent = state.category === "all" ? t.all : group === void 0 || group === "" ? source === void 0 || source === "" ? label(
      state.lang,
      role === "title" ? "titleRole" : role ?? ""
    ) ?? null : required(payload.sources.find((item) => item.id === source)).name : groupLabel(group, state.lang);
    count.textContent = String(selected.total) + " " + t.results;
    results.replaceChildren();
    if (!truthy(selected.total))
      results.append(element(doc, "p", "empty", t.empty));
    for (const record of selected.records)
      results.append(card(doc, record, payload, state, open));
  }
  render();
  return {
    getState: () => ({ ...state }),
    action,
    openPreview: (id, index = 0) => {
      const record = payload.records.find((row) => row.id === id);
      if (record === void 0) throw new Error("unknown preview record");
      const link = fallback(record.visual_links, () => []).filter(
        (item) => item.status === "verified"
      )[index];
      if (link === void 0) throw new Error("no verified preview");
      return open(record, link, results.querySelector("button"));
    }
  };
}
export {
  mount
};
