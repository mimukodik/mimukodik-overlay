// packages/catalog-browser/src/ordering.ts
function compareText(left, right) {
  if (left === right) return 0;
  if (left === void 0) return 1;
  if (right === void 0) return -1;
  return left < right ? -1 : 1;
}

// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}
function fallback(value, other) {
  return truthy(value) ? value : other();
}

// packages/catalog-browser/src/selection.ts
import {
  property,
  joinText
} from "../contracts/catalog.mjs";
import { HF_GROUPS, translatedGroups, label } from "./labels.mjs";
var normalize = (value) => String(value).normalize("NFD").replaceAll(/[\u{0300}-\u{036F}]/gu, "").toLowerCase();
function integrationState(record) {
  return record.usage.some((use) => use.relationship === "adapted") ? "adapted" : truthy(record.usage.length) ? "inspired" : "none";
}
function category(record) {
  if (record.source_id === "animate-css") {
    const path = record.source_url.match(/\/source\/([^/]+)\//);
    return path?.[1] ? path[1].replaceAll("_", "-") : record.tags.find((tag) => truthy(translatedGroups[tag]));
  }
  if (record.source_id === "motion-primitives") return record.name;
  const kinds = {
    block: "blocks",
    component: "components",
    example: "examples"
  };
  return fallback(
    HF_GROUPS.find((tag) => record.tags.includes(tag)),
    () => kinds[record.kind]
  );
}
function route(value) {
  const split = property(value, "split");
  if (typeof split !== "function")
    throw new TypeError("state.category.split is not a function");
  const parts = Reflect.apply(split, value, ["/"]);
  if (!Array.isArray(parts)) throw new TypeError("Invalid route split result");
  const strings = parts.every((part) => typeof part === "string");
  if (!strings) throw new TypeError("Invalid route split result");
  return parts;
}
function select(records, state) {
  const terms = normalize(state.query).trim().split(/\s+/).filter(Boolean);
  const rows = records.filter((record) => {
    if (!truthy(record.available)) return false;
    if (state.category !== "all") {
      const [role = "", source, group] = route(state.category);
      if (!record.video_roles.includes(role) || truthy(source) && record.source_id !== source || truthy(group) && category(record) !== group)
        return false;
    }
    const haystack = normalize(
      joinText(
        [
          record.title,
          record.name,
          record.description,
          record.video_reason,
          fallback(record.localization?.["hu"]?.description, () => ""),
          fallback(record.localization?.["en"]?.description, () => ""),
          ...record.tags,
          ...record.video_roles,
          ...record.video_roles.map(
            (role) => fallback(
              label("hu", role === "title" ? "titleRole" : role),
              () => role
            )
          )
        ],
        " "
      )
    );
    return terms.every((term) => haystack.includes(term));
  }).sort(
    (a, b) => fallback(
      a.title.localeCompare(b.title, "en"),
      () => a.id.localeCompare(b.id, "en")
    )
  );
  return { total: rows.length, records: rows };
}
function groupLabel(group, lang) {
  const translated = translatedGroups[group];
  return translated === void 0 || !truthy(translated) ? fallback(
    label(lang, group),
    () => group.replaceAll("-", " ").replaceAll(/\b\w/g, (char) => char.toUpperCase())
  ) : translated[lang === "hu" ? 1 : 0];
}
function tree(records, sources) {
  const roles = [
    "caption",
    "title",
    "opening",
    "background",
    "transition",
    "highlight",
    "callout",
    "data",
    "overlay",
    "cursor",
    "scene"
  ];
  return roles.filter(
    (role) => records.some(
      (record) => truthy(record.available) && record.video_roles.includes(role)
    )
  ).map((role) => ({
    id: role,
    count: records.filter(
      (record) => truthy(record.available) && record.video_roles.includes(role)
    ).length,
    sources: sources.filter(
      (source) => records.some(
        (record) => truthy(record.available) && record.video_roles.includes(role) && record.source_id === source.id
      )
    ).map((source) => ({
      id: role + "/" + source.id,
      name: source.name,
      groups: [
        ...new Set(
          records.filter(
            (record) => truthy(record.available) && record.video_roles.includes(role) && record.source_id === source.id
          ).map(category)
        )
      ].toSorted(compareText).map((group) => ({
        id: role + "/" + source.id + "/" + String(group),
        group,
        count: records.filter(
          (record) => truthy(record.available) && record.video_roles.includes(role) && record.source_id === source.id && category(record) === group
        ).length
      }))
    }))
  }));
}
export {
  category,
  groupLabel,
  integrationState,
  normalize,
  route,
  select,
  tree
};
