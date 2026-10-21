// packages/catalog-browser/src/truthiness.ts
function truthy(value) {
  const result = Boolean(value);
  return result;
}

// packages/catalog-browser/src/preview/modal.ts
import {
  stringValue,
  property,
  validPlayback
} from "../../contracts/catalog.mjs";
import { labels } from "../labels.mjs";
import { element } from "../dom.mjs";
import { previewBound } from "./binding.mjs";
import { nativeHTML } from "./native.mjs";
function previews(doc, shell, payload, language) {
  let currentModal = null;
  return async function openPreview(record, link, trigger) {
    currentModal?.close();
    const t = labels[language()], dialog = element(doc, "dialog", "preview-dialog");
    dialog.setAttribute("aria-labelledby", "preview-heading");
    const bar = element(doc, "div", "modal-header"), heading = element(doc, "h2", "", record.title);
    heading.id = "preview-heading";
    const close = element(doc, "button", "modal-close", t.close);
    close.type = "button";
    bar.append(heading, close);
    const content = element(doc, "div", "modal-content"), status = element(doc, "p", "modal-status", t.loading);
    status.setAttribute("role", "status");
    content.append(status);
    dialog.append(bar, content);
    doc.body.append(dialog);
    let frame = null, media = null;
    const lifecycle = { disposed: false, failed: false };
    const controller = new AbortController();
    const cleanup = () => {
      if (lifecycle.disposed) return;
      lifecycle.disposed = true;
      controller.abort();
      clearTimeout(lifecycle.timeout);
      globalThis.removeEventListener("message", onMessage);
      frame?.remove();
      if (media !== null) {
        media.pause();
        media.removeAttribute("src");
        media.load();
      }
      dialog.remove();
      shell.inert = false;
      trigger?.focus();
      currentModal = null;
    };
    const finish = () => {
      if (dialog.open) dialog.close();
      cleanup();
    };
    currentModal = { close: finish };
    close.addEventListener("click", finish);
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish();
    });
    dialog.addEventListener("close", cleanup);
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        finish();
      }
      if (event.key !== "Tab") return;
      const controls = [
        close,
        ...content.querySelectorAll("button,a,input,video,iframe")
      ].filter((node) => !truthy(property(node, "disabled")));
      const first = controls[0], last = controls.at(-1);
      if (event.shiftKey && doc.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && doc.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    });
    const fail = () => {
      if (lifecycle.disposed || lifecycle.failed) return;
      lifecycle.failed = true;
      controller.abort();
      clearTimeout(lifecycle.timeout);
      status.textContent = t.blocked;
      status.dataset["state"] = "blocked";
      dialog.dataset["previewState"] = "blocked";
      frame?.remove();
    };
    function onMessage(event) {
      if (lifecycle.disposed || lifecycle.failed || frame === null || event.source !== frame.contentWindow || property(event.data, "type") !== "catalog-preview-status")
        return;
      const proof = property(event.data, "proof");
      if (property(event.data, "key") === "Escape") {
        finish();
        return;
      }
      if (property(event.data, "key") === "Tab") {
        close.focus();
        return;
      }
      if (!validPlayback(proof)) return;
      status.textContent = "";
      status.dataset["state"] = "ready";
      clearTimeout(lifecycle.timeout);
      dialog.dataset["previewState"] = "ready";
      dialog.dataset["proof"] = JSON.stringify(proof);
    }
    shell.inert = true;
    dialog.showModal();
    close.focus();
    lifecycle.timeout = setTimeout(fail, 15e3);
    let bound = false;
    try {
      bound = await previewBound(record, link, payload.revisions);
    } catch {
    }
    if (lifecycle.disposed || lifecycle.failed) return;
    if (!bound) {
      fail();
      return;
    }
    if (link.kind === "image") {
      const image = element(doc, "img", "modal-image");
      image.alt = record.title;
      image.addEventListener("load", () => {
        if (lifecycle.disposed || lifecycle.failed || !(image.naturalWidth > 0))
          return;
        status.textContent = "";
        status.dataset["state"] = "ready";
        dialog.dataset["previewState"] = "ready";
        clearTimeout(lifecycle.timeout);
      });
      image.addEventListener("error", fail);
      image.src = String(link.url);
      content.append(image);
      return;
    }
    if (link.kind === "video") {
      const video = element(doc, "video", "modal-video");
      media = video;
      video.controls = true;
      video.setAttribute("aria-label", record.title);
      video.addEventListener("loadeddata", () => {
        if (lifecycle.disposed || lifecycle.failed) return;
        status.textContent = "";
        status.dataset["state"] = "ready";
        dialog.dataset["previewState"] = "ready";
        clearTimeout(lifecycle.timeout);
      });
      video.addEventListener("error", fail);
      video.src = String(link.url);
      content.append(video);
      return;
    }
    frame = element(doc, "iframe", "modal-frame");
    frame.title = record.title;
    frame.setAttribute("sandbox", "allow-scripts");
    content.append(frame);
    const payloadURL = property(link.browser, "payload");
    if (record.source_id === "hyperframes" && truthy(payloadURL)) {
      const url = new URL(
        stringValue(payloadURL),
        "https://hyperframes.heygen.com"
      );
      if (url.origin !== "https://hyperframes.heygen.com" || !url.pathname.endsWith("/" + record.name + ".json")) {
        fail();
        return;
      }
      globalThis.addEventListener("message", onMessage);
      const ownedFrame = frame;
      void globalThis.fetch(url.href, { signal: controller.signal }).then((response) => {
        if (!response.ok) throw new Error("preview HTTP error");
        const data = response.json();
        return data;
      }).then((data) => {
        if (lifecycle.disposed || lifecycle.failed) return;
        const html = property(data, "html");
        if (typeof html !== "string" || html.length > 2 * 1024 * 1024)
          throw new Error("invalid preview payload");
        const token = globalThis.crypto.randomUUID();
        ownedFrame.srcdoc = nativeHTML(html, token);
      }).catch(fail);
    } else if (property(link.embed, "status") === "verified") {
      clearTimeout(lifecycle.timeout);
      frame.setAttribute("sandbox", "allow-scripts allow-same-origin");
      status.textContent = t.external + (link.kind === "picker" ? " " + t.pickerHelp + record.name : "");
      status.dataset["state"] = "external";
      dialog.dataset["previewState"] = "external";
      frame.src = String(link.url);
    } else fail();
  };
}
export {
  previews
};
