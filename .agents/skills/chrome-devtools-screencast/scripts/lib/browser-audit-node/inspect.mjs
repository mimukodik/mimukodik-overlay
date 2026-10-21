// packages/browser-audit-node/src/inspect.ts
import { assessBrowser, assessEmbed } from "./assessment.mjs";
import { truthy, object, finite, wait } from "./data.mjs";
import { nestedClient } from "./cdp.mjs";
import { page } from "./program.mjs";
async function inspect(client, record, url) {
  await client.send("Page.enable");
  await client.send("Page.navigate", { url });
  let before = {};
  for (let n = 0; n < 50; n++) {
    before = object(await page(client, "native"));
    if (truthy(before["ready"]) && truthy(before["title"]) && finite(before["duration"]) && before["duration"] > 0)
      break;
    await wait(200);
  }
  await page(client, "play");
  let after = before;
  for (let n = 0; n < 20; n++) {
    await wait(200);
    after = object(await page(client, "native"));
    if (after["time"] !== before["time"] && !truthy(after["paused"])) break;
  }
  return assessBrowser(record, before, after);
}
async function inspectEmbed(parent, root, rawRecord, row) {
  const record = object(rawRecord), target = object(row);
  await page(parent, "open-audit", { id: record["id"], url: target["url"] });
  let child;
  try {
    if (typeof target["url"] !== "string")
      throw new TypeError("Missing embed URL");
    child = await nestedClient(root, target["url"], parent);
    let before = {};
    for (let n = 0; n < 40; n++) {
      before = object(await page(child, "embedded", record));
      if (truthy(
        record["source_id"] === "animate-css" ? before["named"] : before["panels"]
      ))
        break;
      await wait(200);
    }
    await wait(1200);
    await page(child, "animate", record);
    await wait(20);
    before = object(await page(child, "embedded", record));
    await wait(180);
    let after = object(await page(child, "embedded", record)), finding = assessEmbed(record, before, after);
    for (let n = 0; n < 4 && finding["status"] !== "verified"; n++) {
      await wait(450);
      after = object(await page(child, "embedded", record));
      finding = assessEmbed(record, before, after);
    }
    return { ...finding, url: target["url"] };
  } finally {
    await child?.close();
    await page(parent, "close");
  }
}
export {
  inspect,
  inspectEmbed
};
