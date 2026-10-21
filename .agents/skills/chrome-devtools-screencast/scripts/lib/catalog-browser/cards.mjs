// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}
function fallback(value, other) {
  return truthy(value) ? value : other();
}

// packages/catalog-browser/src/cards.ts
import { stringValue } from "../contracts/catalog.mjs";
import {
  property
} from "../contracts/catalog.mjs";
import { element, externalLink, required } from "./dom.mjs";
import { labels, label } from "./labels.mjs";
import { integrationState } from "./selection.mjs";
function card(doc, record, payload, state, open) {
  const t = labels[state.lang], source = required(
    payload.sources.find((item) => item.id === record.source_id)
  ), card2 = element(doc, "article", "card");
  const integration = integrationState(record), top = element(doc, "div", "card-top");
  const badge = element(
    doc,
    "span",
    "badge" + (integration === "adapted" ? " implemented" : ""),
    t[integration === "adapted" ? "implemented" : integration === "inspired" ? "inspired" : "candidate"]
  );
  top.append(element(doc, "span", "source-name", source.name), badge);
  const title = element(doc, "h3", "", record.title), roles = element(doc, "div", "roles");
  for (const role of record.video_roles)
    roles.append(
      element(
        doc,
        "span",
        "role",
        fallback(
          label(state.lang, role === "title" ? "titleRole" : role),
          () => role
        )
      )
    );
  const kinds = {
    "adapt-live": "adapt",
    "css-live": "css",
    "port-react": "react"
  };
  roles.append(
    element(
      doc,
      "span",
      "badge compatibility-badge",
      label(state.lang, kinds[record.compatibility] ?? "undefined")
    )
  );
  const desc = element(
    doc,
    "p",
    "description",
    state.lang === "en" ? record.description : fallback(record.localization?.["hu"]?.description, () => t.missing)
  );
  const origin = element(doc, "details", "original");
  origin.append(
    element(doc, "summary", "", t.original),
    element(doc, "p", "", record.description)
  );
  const links = element(doc, "div", "links"), seen = /* @__PURE__ */ new Set();
  const verified = fallback(record.visual_links, () => []).filter((link) => {
    if (link.status !== "verified" || link.revision !== payload.revisions[record.source_id])
      return false;
    const nativePayload = property(link.browser, "payload"), key = link.kind === "demo" && truthy(nativePayload) ? "demo:" + stringValue(nativePayload) : link.url;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  for (const link of verified) {
    const button = element(
      doc,
      "button",
      "preview-button",
      t[link.kind === "image" ? "poster" : link.kind === "picker" ? "picker" : "demo"]
    );
    button.type = "button";
    button.addEventListener("click", () => {
      open(record, link, button).catch((error) => {
        globalThis.reportError(error);
      });
    });
    links.append(button);
  }
  if (verified.every((link) => link.kind === "image"))
    links.append(element(doc, "span", "unverified", t.unavailable));
  externalLink(doc, links, t.source, record.source_url);
  externalLink(doc, links, t.metadata, record.metadata_url);
  externalLink(
    doc,
    links,
    t.license + " \xB7 " + source.license.id,
    "https://raw.githubusercontent.com/" + source.repository + "/" + String(payload.revisions[source.id]) + "/" + source.license_path
  );
  const selection = element(doc, "div", "selection");
  selection.append(
    element(doc, "small", "", t.selection),
    element(doc, "code", "", record.id)
  );
  const copy = element(doc, "button", "copy", t.copy);
  copy.addEventListener("click", () => {
    (async () => {
      try {
        await globalThis.navigator.clipboard.writeText(record.id);
        copy.textContent = t.copied;
      } catch {
        const range = doc.createRange();
        range.selectNodeContents(required(selection.querySelector("code")));
        const sel = required(globalThis.getSelection());
        sel.removeAllRanges();
        sel.addRange(range);
      }
    })().catch((error) => {
      globalThis.reportError(error);
    });
  });
  selection.append(copy);
  card2.append(top, title, roles, desc, origin, links, selection);
  if (truthy(record.usage.length))
    card2.append(
      element(
        doc,
        "p",
        "usage",
        t.used + ": " + record.usage.map(
          (use) => String(use.file.split("/").pop()) + " / " + String(use.function)
        ).join(" \xB7 ")
      )
    );
  return card2;
}
export {
  card
};
