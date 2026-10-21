// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}

// packages/catalog-browser/src/navigation.ts
import { element } from "./dom.mjs";
import { label, labels } from "./labels.mjs";
import { groupLabel } from "./selection.mjs";
function navigation(doc, nav, model, openGroups, payload, state, action) {
  const t = labels[state.lang];
  nav.setAttribute("aria-label", t.nav);
  nav.replaceChildren(element(doc, "h2", "nav-title", t.categories));
  const all = element(
    doc,
    "button",
    "nav-item",
    t.all + " \xB7 " + String(
      payload.records.filter((record) => truthy(record.available)).length
    )
  );
  all.classList.toggle("selected", state.category === "all");
  all.addEventListener("click", () => {
    action("category", "all");
  });
  nav.append(all);
  for (const role of model) {
    const details = element(doc, "details", "tree");
    details.open = openGroups.has(role.id);
    const summary = element(
      doc,
      "summary",
      "tree-heading",
      String(label(state.lang, role.id === "title" ? "titleRole" : role.id)) + " \xB7 " + String(role.count)
    );
    details.append(summary);
    details.addEventListener("toggle", () => {
      if (details.open) openGroups.add(role.id);
      else openGroups.delete(role.id);
    });
    const browse = element(doc, "button", "nav-item", t.browse);
    browse.classList.toggle("selected", state.category === role.id);
    browse.dataset["category"] = role.id;
    browse.addEventListener("click", () => {
      action("category", role.id);
    });
    details.append(browse);
    for (const source of role.sources) {
      const subtree = element(doc, "details", "source-tree");
      subtree.open = openGroups.has(source.id);
      const heading = element(doc, "summary", "tree-heading", source.name);
      subtree.append(heading);
      subtree.addEventListener("toggle", () => {
        if (subtree.open) openGroups.add(source.id);
        else openGroups.delete(source.id);
      });
      const sourceBrowse = element(doc, "button", "nav-item child", t.browse);
      sourceBrowse.classList.toggle("selected", state.category === source.id);
      sourceBrowse.dataset["category"] = source.id;
      sourceBrowse.addEventListener("click", () => {
        action("category", source.id);
      });
      subtree.append(sourceBrowse);
      for (const group of source.groups) {
        const button = element(
          doc,
          "button",
          "nav-item child",
          groupLabel(String(group.group), state.lang) + " \xB7 " + String(group.count)
        );
        button.dataset["category"] = group.id;
        button.classList.toggle("selected", state.category === group.id);
        button.addEventListener("click", () => {
          action("category", group.id);
        });
        subtree.append(button);
      }
      details.append(subtree);
    }
    nav.append(details);
  }
}
export {
  navigation
};
