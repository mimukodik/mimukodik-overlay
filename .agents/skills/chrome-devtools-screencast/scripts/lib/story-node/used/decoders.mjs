// packages/story-node/src/used/decoders.ts
import { hasText, at, fail, isObject, message, record, same } from "../data.mjs";
import { absolute, readJSON } from "./publication.mjs";
import { packet } from "./calls.mjs";
function extraction(raw, decoder, savedPath) {
  if (!isObject(raw) || !Array.isArray(raw["content"]) || raw["isError"] === true)
    fail("toolResult", "tool returned error/missing content");
  const first = raw["content"][0];
  if (raw["content"].length !== 1 || !isObject(first) || first["type"] !== "text" || typeof first["text"] !== "string")
    fail("toolResult", "requires one unmixed text payload");
  const text = first["text"];
  if (hasText(savedPath)) return readJSON(savedPath);
  if (decoder === "single-text") return { text };
  if (decoder === "native-start" || decoder === "native-stop") {
    const pattern = decoder === "native-start" ? /^Screencast recording started\. The recording will be saved to (.+)\. Use screencast_stop to stop recording\.$/ : /^The screencast recording has been stopped and saved to (.+)\.$/;
    const m2 = text.match(pattern);
    if (m2 === null) fail("toolResult", "unrecognized positive native receipt");
    return { rawPath: absolute(m2[1], "rawPath") };
  }
  const m = text.match(
    /^Script ran on page and returned:\n```json\n([\s\S]+)\n```(?:\n(Page navigated to [^\r\n]+\.))?$/
  );
  if (m === null)
    fail("toolResult", "unrecognized complete evaluate JSON fence");
  let payload;
  try {
    payload = JSON.parse(at(m, 1));
  } catch (error) {
    fail("toolResult", "invalid JSON payload: " + message(error));
  }
  if (m[2] !== void 0) {
    const result = isObject(payload) ? payload["result"] : void 0;
    if (!isObject(payload) || Object.hasOwn(payload, "error") || !isObject(result) || typeof result["navigated"] !== "string" || m[2] !== `Page navigated to ${result["navigated"]}.`)
      fail(
        "toolResult",
        "navigation confirmation differs from positive JSON result"
      );
  }
  return payload;
}
function decodeCall(s, call, raw, savedPath) {
  const p = packet(s), checks = call.checkIds.map((id) => {
    const c = p.receipts.find((x) => x.id === id);
    if (c === void 0) fail("checks", "missing prepared check");
    return c;
  });
  if (checks.length === 0) fail("checks", "no prepared checks for role");
  if (new Set(checks.map((x) => x.decoder)).size !== 1)
    fail("checks", "conflicting decoders");
  if (hasText(savedPath) && checks.every(
    (c) => c.checks.every(
      (a) => !(a.source === "rawTool" && typeof a.equals === "string" && a.equals.includes(savedPath))
    )
  ))
    fail(
      "checks",
      "file-write receipt must identify exact prepared destination"
    );
  const payload = extraction(raw, at(checks, 0).decoder, savedPath);
  const observed = checks.map((c) => ({
    id: c.id,
    ok: c.checks.every((a) => {
      let value = a.source === "payload" ? payload : a.source === "rawTool" ? raw : call.args;
      for (const key of a.path) {
        if (!indexable(value) || !Object.hasOwn(value, key)) return false;
        value = value[String(key)];
      }
      return same(value, a.equals);
    })
  }));
  if (observed.some((x) => !x.ok))
    fail("checks", "actual receipt assertions failed");
  return { payload, checks: observed };
}
function payloadOf(r, p = "payload") {
  return record(r.payload, p);
}
function indexable(v) {
  return v !== null && typeof v === "object";
}
export {
  decodeCall,
  extraction,
  payloadOf
};
