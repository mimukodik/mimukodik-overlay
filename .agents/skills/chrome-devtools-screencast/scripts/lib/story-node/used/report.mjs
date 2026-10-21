// packages/story-node/src/used/report.ts
import path from "node:path";
import {
  at,
  encoded,
  fail,
  isObject,
  message,
  obj,
  record,
  str
} from "../data.mjs";
import { readJSON } from "./publication.mjs";
import { requestOf } from "./packet.mjs";
import { readUsedStory } from "./snapshot.mjs";
import { takeOf } from "./take.mjs";
import { verifyReceipt } from "./receipts.mjs";
import { payloadOf } from "./decoders.mjs";
import { checkNavigation, checkPage } from "./checks.mjs";
import { description, trustedRows } from "./descriptions.mjs";
import { reduceTrusted } from "./trusted-report.mjs";
function reportUsedStory(snapshotPath, evidence = [], request, { video = {} } = {}) {
  const loaded = readUsedStory(snapshotPath), q = requestOf(request ?? loaded.request);
  if (!Object.values(q).some(Boolean))
    return { ok: true, status: "not-requested" };
  const v = obj(video, "$.video", ["finishing", "qa"], []);
  for (const [k, value] of Object.entries(v))
    if (!["passed", "failed", "not-checked", "unknown"].includes(String(value)))
      fail(`$.video.${k}`, "invalid state");
  if (!Array.isArray(evidence)) fail("$.evidence", "must be array");
  const s = { ...loaded, steps: loaded.steps ?? [] }, states = s.steps.map(() => "unknown"), errors = [];
  let status = "unverified", next = 0, pending, priorCapture, t;
  const seen = /* @__PURE__ */ new Set();
  try {
    t = takeOf(s);
  } catch (error) {
    errors.push({ error: message(error).slice(0, 1e3), path: "take.json" });
  }
  const trusted = s.route === "trusted" && loaded.storyError === void 0 ? trustedRows(s, t) : null;
  if (loaded.storyError === void 0 && t !== void 0)
    evidenceLoop: for (const item of evidence) {
      let p = "evidence";
      try {
        p = str(item, "$.evidence");
        const e = record(readJSON(p), p), id = encoded(e);
        if (seen.has(id)) continue;
        seen.add(id);
        if (e["schema_version"] !== 1 || e["takeId"] !== s.takeId || e["contentId"] !== s.contentId)
          fail(p, "foreign evidence");
        switch (e["kind"]) {
          case "segment": {
            if (e["segmentStart"] !== next || pending !== void 0)
              fail(p, "reordered/skipped segment");
            const captureReceipt = str(e["captureReceipt"], p), pageReceipt = str(e["pageReceipt"], p), startReceipt = str(e["startReceipt"], p), r = verifyReceipt(s, captureReceipt, t), page = verifyReceipt(s, pageReceipt, t), start = verifyReceipt(s, startReceipt, t);
            if (start.callId !== "start" || startReceipt !== t.startReceipt || r.role !== "capture" || r.segmentStart !== next || r.previousReceipt !== pageReceipt || e["previousSegmentReceipt"] !== priorCapture)
              fail(p, "segment membership/chain mismatch");
            checkPage(s, t, page, next);
            if (next !== 0 && e["continuationReceipt"] !== path.join(
              path.dirname(snapshotPath),
              `continuation-${String(next)}.json`
            ))
              fail(p, "continuation reference missing");
            const payload = payloadOf(r), pagePayload = payloadOf(page);
            if (payload["takeId"] !== s.takeId || payload["contentId"] !== s.contentId || payload["pageId"] !== s.execution.pageId || payload["rawPath"] !== t.rawPath || payload["origin"] !== s.execution.origin || payload["url"] !== pagePayload["url"] || payload["segmentStart"] !== next || payload["route"] !== s.route || payload["kind"] !== (next === 0 ? "run" : "resume"))
              fail(p, "capture envelope binding mismatch");
            priorCapture = captureReceipt;
            if (Boolean(payload["error"])) {
              const er = record(payload["error"], p), errorMessage = String(er["message"]), name = String(er["name"]), match = errorMessage.match(
                /^storyboard step (\d+) \(([^)]+)\): /
              );
              if (name === "TypeError" && /^storyboard(?: step \d+:|:)/.test(errorMessage)) {
                for (let i = next; i < states.length; i++)
                  states[i] = "not-run";
                status = "error";
              } else if (match !== null && Number(match[1]) < states.length - next && description(at(s.steps, next + Number(match[1])), 0, []).action === match[2]) {
                const failed = next + Number(match[1]);
                for (let i = next; i < failed; i++) states[i] = "completed";
                states[failed] = "failed";
                for (let i = failed + 1; i < states.length; i++)
                  states[i] = "not-run";
                status = "error";
              } else status = "unverified";
              errors.push({ error: errorMessage, name });
              break evidenceLoop;
            }
            const rvalue = isObject(payload["result"]) ? payload["result"] : void 0, nav = s.steps.findIndex((x, i) => i >= next && "navigate" in x);
            if (rvalue?.["navigated"] !== void 0) {
              checkNavigation(s, r);
              for (let i = next; i < nav; i++) states[i] = "completed";
              states[nav] = "pending";
              pending = { index: nav, capture: captureReceipt, start: next };
              status = nav > 0 ? "partial" : "unverified";
            } else if (rvalue?.["done"] === true && rvalue["steps"] === states.length - next && nav === -1 && (typeof rvalue["steps"] === "number" && rvalue["steps"] > 0 || next === states.length && states.every((x) => x === "completed"))) {
              for (let i = next; i < states.length; i++)
                states[i] = "completed";
              next = states.length;
              status = "complete";
            } else fail(p, "done/count does not prove remaining source");
            break;
          }
          case "continuation": {
            if (pending === void 0 || e["segmentStart"] !== pending.index + 1 || e["previousSegmentStart"] !== pending.start || e["captureReceipt"] !== pending.capture || e["startReceipt"] !== t.startReceipt)
              fail(p, "continuation chain mismatch");
            const page = verifyReceipt(s, str(e["pageReceipt"], p), t), start = pending.index + 1;
            checkPage(s, t, page, start);
            if (page.previousReceipt !== e["captureReceipt"])
              fail(p, "page check does not follow navigation");
            states[pending.index] = "completed";
            next = start;
            pending = void 0;
            status = next === states.length ? "complete" : "partial";
            break;
          }
          case "trusted": {
            if (s.route !== "trusted" || next !== 0 || s.execution.trustedPlan === void 0 || trusted === null)
              fail(p, "wrong trusted route");
            status = reduceTrusted(s, t, e, p, trusted, errors);
            break;
          }
          case "interrupted": {
            const r = verifyReceipt(
              s,
              str(e["resultReceipt"], p),
              t,
              /* @__PURE__ */ new Set(),
              true
            );
            if (trusted !== null) {
              const row = r.callId === "end" ? trusted.at(-1) : r.role === "trusted" && r.operationIndex !== void 0 ? trusted[r.operationIndex] : void 0;
              if (row !== void 0 && r.status === "error") {
                row.state = "failed";
                row.verification = r.callId.startsWith("check-") ? "failed-check" : "tool-error";
              }
              for (const x of trusted)
                if (!["completed", "failed"].includes(x.state)) {
                  x.state = "interrupted";
                  x.verification = "interrupted";
                }
            }
            status = "interrupted";
            errors.push({ error: String(e["reason"]) });
            break evidenceLoop;
          }
          default:
            fail(p, "unknown evidence kind");
        }
      } catch (error) {
        errors.push({ path: p, error: message(error).slice(0, 1e3) });
        status = "unverified";
        break;
      }
    }
  if (loaded.storyError !== void 0) {
    errors.push(loaded.storyError);
    status = "unverified";
  }
  const result = {
    ok: true,
    status,
    video: {
      finishing: typeof v["finishing"] === "string" ? v["finishing"] : "unknown",
      qa: typeof v["qa"] === "string" ? v["qa"] : "unknown"
    },
    ...errors.length > 0 ? { errors } : {}
  };
  if (q.name) result.identity = { ...s.identity, contentId: s.contentId };
  if (q.file)
    result.file = loaded.storyError === void 0 ? { status: "available", path: s.storyPath, contentId: s.contentId } : { status: "unavailable", error: loaded.storyError.error };
  if (q.steps)
    result.steps = loaded.storyError === void 0 ? trusted ?? s.steps.map((step, index) => ({
      index,
      ...description(step, index, s.descriptions),
      state: states[index] ?? "unknown"
    })) : { status: "unavailable", error: loaded.storyError.error };
  return result;
}
export {
  reportUsedStory
};
