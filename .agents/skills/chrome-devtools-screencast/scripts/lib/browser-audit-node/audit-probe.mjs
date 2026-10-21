// packages/browser-audit-node/src/audit-probe.ts
import { object, text, list } from "./data.mjs";
function invoke(target, method, args = []) {
  const receiver = object(target), fn = receiver[method];
  if (typeof fn !== "function")
    throw new TypeError("Missing DOM method: " + method);
  const result = Reflect.apply(fn, target, args);
  return result;
}
function installAuditProbe(doc, raw) {
  const bindings = list(raw).map(object), data = object(invoke(doc, "getElementById", ["catalog-data"])), shell = object(invoke(doc, "getElementById", ["app"]));
  const payloadValue = JSON.parse(text(data["textContent"])), payload = object(payloadValue), records = list(payload["records"]).map(object), revisions = object(payload["revisions"]);
  let current;
  const close = () => {
    if (current !== void 0) invoke(current, "remove");
    current = void 0;
    shell["inert"] = false;
  };
  const open = async (id, url) => {
    close();
    const binding = bindings.find(
      (row) => row["id"] === id && row["url"] === url
    ), record = records.find((row) => row["id"] === id);
    if (binding === void 0 || record === void 0 || record["source_id"] !== binding["source_id"] || record["id"] !== String(record["source_id"]) + ":" + String(record["kind"]) + ":" + String(record["name"]) || revisions[text(record["source_id"])] !== binding["revision"] || record["catalog_url"] !== binding["url"])
      throw new Error("audit target not bound");
    const bytes = new TextEncoder().encode(
      JSON.stringify([record["catalog_url"] ?? null, record["preview_urls"]])
    );
    const digest = [
      ...new Uint8Array(
        await globalThis.crypto.subtle.digest("SHA-256", bytes)
      )
    ].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    if (digest !== binding["target_fingerprint"])
      throw new Error("audit target fingerprint changed");
    const create = (tag) => object(invoke(doc, "createElement", [tag]));
    const dialog = create("dialog");
    dialog["className"] = "preview-dialog";
    const frame = create("iframe");
    frame["className"] = "modal-frame";
    frame["title"] = text(record["title"]);
    invoke(frame, "setAttribute", [
      "sandbox",
      "allow-scripts allow-same-origin"
    ]);
    const content = create("div");
    content["className"] = "modal-content";
    const button = create("button");
    button["className"] = "modal-close";
    button["textContent"] = "Close audit probe";
    invoke(button, "addEventListener", ["click", close]);
    invoke(dialog, "addEventListener", [
      "cancel",
      (event) => {
        invoke(event, "preventDefault");
        close();
      }
    ]);
    invoke(dialog, "append", [button, content]);
    invoke(content, "append", [frame]);
    invoke(object(doc)["body"], "append", [dialog]);
    current = dialog;
    shell["inert"] = true;
    invoke(dialog, "showModal");
    frame["src"] = text(binding["url"]);
    return {
      id: binding["id"],
      source_id: binding["source_id"],
      revision: binding["revision"],
      target_fingerprint: binding["target_fingerprint"],
      url: frame["src"]
    };
  };
  return { open, close };
}
export {
  installAuditProbe
};
