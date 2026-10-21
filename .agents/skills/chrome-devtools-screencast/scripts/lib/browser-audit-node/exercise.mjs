// packages/browser-audit-node/src/exercise.ts
import { coverage } from "./coverage.mjs";
import { truthy, object, text, finite, wait } from "./data.mjs";
async function exercise(evaluate, send, sample) {
  const payload = object(await evaluate("payload")), plan = coverage(payload["records"], payload["revisions"]), skipped = [];
  for (const modality of ["image", "video", "native", "foreign"])
    if (plan.previews.every((preview) => preview.modality !== modality))
      skipped.push({
        state: "modal-" + modality,
        reason: "No available current verified " + modality + " target."
      });
  const controls = [
    ["search", ".search"],
    ["language-hu", '.language[data-language="hu"]'],
    ["language-en", '.language[data-language="en"]'],
    ["view-grid", '.view-button[data-view="grid"]'],
    ["view-list", '.view-button[data-view="list"]'],
    ["reset", ".reset-label input"],
    ["navigation", ".nav-item"],
    ["navigation-source", ".source-tree .nav-item"],
    ["tree-summary", ".tree > summary"],
    ["source-summary", ".source-tree > summary"],
    ["original-summary", ".original > summary"],
    ["preview", ".preview-button"],
    ["copy", ".copy"],
    ["external-link", ".external-link"]
  ];
  async function interact(prefix, name, selector) {
    const raw = await evaluate("box", { selector });
    if (raw === null) {
      skipped.push({
        state: prefix + "-" + name,
        reason: "No visible " + name + " target in generated selection.",
        selector
      });
      return;
    }
    const box = object(raw);
    if (!truthy(box["width"]) || !truthy(box["height"])) {
      skipped.push({
        state: prefix + "-" + name,
        reason: "No visible " + name + " target in generated selection.",
        selector
      });
      return;
    }
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: 0, y: 0 });
    await send("Input.dispatchKeyEvent", {
      type: "keyDown",
      key: "Tab",
      code: "Tab",
      windowsVirtualKeyCode: 9
    });
    await send("Input.dispatchKeyEvent", {
      type: "keyUp",
      key: "Tab",
      code: "Tab",
      windowsVirtualKeyCode: 9
    });
    if (!truthy(await evaluate("focus", { selector })))
      throw new Error("audit focus target not observed: " + name);
    await sample(prefix + "-" + name + "-focus", { selector, focus: true });
    await evaluate("blur");
    const hover = object(await evaluate("box", { selector }));
    if (!finite(hover["x"]) || !finite(hover["y"]) || !finite(hover["width"]) || !finite(hover["height"]))
      throw new Error("Invalid observed hover geometry");
    await send("Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x: hover["x"] + hover["width"] / 2,
      y: hover["y"] + hover["height"] / 2
    });
    if (!truthy(await evaluate("hover", { selector })))
      throw new Error("audit hover target not observed: " + name);
    await sample(prefix + "-" + name + "-hover", { selector, hover: true });
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: 0, y: 0 });
  }
  const action = async (name, value) => evaluate("action", { name, value });
  for (const lang of ["hu", "en"])
    for (const view of ["grid", "list"]) {
      const prefix = lang + "-" + view;
      await action("reset", false);
      await action("language", lang);
      await action("view", view);
      await action("query", "");
      await action("category", "all");
      await sample(prefix + "-default");
      for (const row of plan.samples) {
        await action("category", "all");
        await action("query", row.query);
        await sample(prefix + "-" + row.name);
      }
      await action("query", "");
      await action("category", "all");
      for (const [name, selector] of controls)
        await interact(prefix, name, selector);
      const opened = await evaluate("originals");
      if (truthy(opened))
        await sample(prefix + "-original-opened", {
          selector: ".original",
          opened
        });
      else
        skipped.push({
          state: prefix + "-original-opened",
          reason: "No original descriptions in generated selection."
        });
      await action("category", plan.category);
      await action("reset", true);
      await sample(prefix + "-selected");
      for (const [name, selector] of [
        ["navigation", ".nav-item.selected"],
        ["language", ".language.active"],
        ["view", ".view-button.active"],
        ["reset", ".reset-label input"]
      ])
        await interact(prefix + "-selected", name, selector);
      for (const preview of plan.previews) {
        const name = prefix + "-modal-" + preview.modality;
        await action("reset", false);
        await action("category", "all");
        await action("query", preview.id.split(":").at(-1));
        await evaluate("preview", { id: preview.id, index: preview.index });
        await sample(name + "-opened");
        let observed = "loading";
        for (let n = 0; n < 80; n++) {
          observed = text(await evaluate("state"));
          if (observed !== "loading") break;
          await wait(200);
        }
        await sample(name + "-" + observed);
        if (!["ready", "external"].includes(observed))
          skipped.push({
            state: name + "-ready",
            reason: "Observed " + observed + "; live readiness was not established.",
            target: preview.url
          });
        await interact(name, "close", ".modal-close");
        await evaluate("close");
        await sample(name + "-focus-return");
      }
    }
  return skipped;
}
export {
  exercise
};
