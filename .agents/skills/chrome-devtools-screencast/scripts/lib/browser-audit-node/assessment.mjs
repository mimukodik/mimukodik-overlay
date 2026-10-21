// packages/browser-audit-node/src/assessment.ts
import { truthy, object, text, list, finite, fallback } from "./data.mjs";
function assessBrowser(raw, first, second) {
  const record = object(raw), before = object(first), after = object(second);
  const title = text(before["title"]), name = text(record["name"]);
  const exactTitle = title.toLowerCase().includes(text(record["title"]).toLowerCase()) || title.toLowerCase().includes(name.replaceAll("-", " "));
  const identity = typeof before["payload"] === "string" && before["payload"].includes("/" + name + ".json");
  const ready = truthy(before["ready"]) && finite(before["duration"]) && before["duration"] > 0 && finite(before["time"]) && finite(after["time"]);
  const advancing = after["time"] !== before["time"] && !truthy(after["paused"]);
  return exactTitle && identity && ready && advancing ? {
    status: "verified",
    evidence: "Browser: exact item title/payload, ready player, positive duration and advancing playback.",
    browser: {
      title,
      payload: before["payload"],
      duration: before["duration"],
      first_time: before["time"],
      second_time: after["time"]
    }
  } : {
    status: "unverified",
    evidence: "Browser did not establish matching ready animation playback.",
    browser: { title, identity, ready, advancing }
  };
}
function assessEmbed(raw, first, second) {
  const record = object(raw), before = object(first), after = object(second), target = record["catalog_url"];
  const bound = typeof target === "string" && typeof before["url"] === "string" && typeof after["url"] === "string" && before["url"].split("#", 1)[0] === target.split("#", 1)[0] && after["url"].split("#", 1)[0] === target.split("#", 1)[0];
  const css = record["source_id"] === "animate-css", name = text(record["name"]);
  const matching = css ? before["named"] === name : typeof before["heading"] === "string" && before["heading"].toLowerCase().replaceAll("-", " ").includes(name.replaceAll("-", " "));
  const content = css ? before["named"] === name : finite(before["panels"]) && before["panels"] > 0;
  const oldAnimations = list(before["animations"] ?? []).map(object), newAnimations = list(after["animations"] ?? []).map(object);
  const animationsMoving = newAnimations.some(
    (a) => (!css || a["name"] === name) && finite(a["time"]) && oldAnimations.some(
      (b) => b["name"] === a["name"] && finite(b["time"]) && b["time"] !== a["time"]
    )
  );
  const moving = css ? animationsMoving : before["signature"] !== after["signature"] || animationsMoving;
  const verified = bound && matching && content && moving;
  return {
    status: verified ? "verified" : "unverified",
    method: "iframe",
    evidence: verified ? "Owned file:// modal: nested exact item content and observed animation after source interaction." : "Nested modal did not establish matching moving example.",
    proof: {
      title: before["title"],
      url: before["url"],
      heading: fallback(before["heading"], ""),
      named: fallback(before["named"], ""),
      example_panels: fallback(before["panels"], 0),
      moving
    }
  };
}
export {
  assessBrowser,
  assessEmbed
};
