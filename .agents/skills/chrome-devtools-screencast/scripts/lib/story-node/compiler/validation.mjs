// packages/story-node/src/compiler/validation.ts
import vm from "node:vm";
import fs from "node:fs";
import path from "node:path";
import { SKILL } from "../paths.mjs";
import { decodeSteps, actionOf } from "../../story-browser/validation.mjs";
import {
  hasText,
  at,
  fail,
  interpolate,
  integer,
  isObject,
  list,
  message,
  obj,
  str,
  todo,
  url
} from "../data.mjs";
var OPS = /* @__PURE__ */ new Set([
  "move",
  "click",
  "type",
  "wait",
  "waitFor",
  "scroll",
  "scrollBy",
  "js",
  "key",
  "panels",
  "navigate"
]);
function palette() {
  const raw = JSON.parse(
    fs.readFileSync(path.join(SKILL, "assets/ui-elements.json"), "utf8")
  );
  const c = obj(raw, "catalog", Object.keys(isObject(raw) ? raw : {}), []);
  const values = c["elements"];
  if (!Array.isArray(values)) fail("catalog.elements", "must be array");
  return new Map(
    values.map((value) => {
      const e = obj(
        value,
        "element",
        Object.keys(isObject(value) ? value : {}),
        []
      );
      return [str(e["id"], "element.id"), str(e["status"], "element.status")];
    })
  );
}
var PALETTE = palette();
var parseScript = (source) => new vm.Script(source);
function element(v, expected, p) {
  const s = str(v, p);
  const status = PALETTE.get(s);
  if (!hasText(status)) fail(p, "unknown element");
  if (status !== "available") fail(p, "element is planned");
  if (s !== expected) fail(p, `requires ${expected}`);
}
function operation(v, p, allowKey = true) {
  if (!isObject(v)) fail(p, "must be a step object");
  let step;
  try {
    step = at(decodeSteps([v]), 0);
  } catch (error) {
    fail(p, message(error));
  }
  const action2 = actionOf(step);
  if (!OPS.has(action2) || !allowKey && action2 === "key")
    fail(p, "requires an operational step; nested key/intro/end is forbidden");
  if (typeof v[action2] === "string") str(v[action2], `${p}.${action2}`);
  if (action2 === "js") {
    try {
      parseScript(`(async () => {${interpolate(step["js"])}
})`);
    } catch (error) {
      fail(`${p}.js`, message(error));
    }
  }
  return step;
}
function checks(value, p) {
  return list(value, p).map((v, i) => {
    const q = `${p}[${String(i)}]`, c = obj(v, q, ["selector", "present", "text", "value"], ["selector"]);
    str(c["selector"], `${q}.selector`);
    if (["present", "text", "value"].every((k) => !Object.hasOwn(c, k)))
      fail(q, "needs presence, text or value assertion");
    if ("present" in c && typeof c["present"] !== "boolean")
      fail(`${q}.present`, "must be boolean");
    if ("text" in c) str(c["text"], `${q}.text`);
    if ("value" in c && typeof c["value"] !== "string")
      fail(`${q}.value`, "must be a string");
    if (c["present"] === false && ("text" in c || "value" in c))
      fail(q, "absent check cannot assert text or value");
    return c;
  });
}
function trusted(v, p) {
  const c = obj(v, p, ["evidence", "plan"]), evidence = str(c["evidence"], `${p}.evidence`), plan = obj(c["plan"], `${p}.plan`, ["actions", "end"]);
  const actions = list(plan["actions"], `${p}.plan.actions`).map((v2, i) => {
    const q = `${p}.plan.actions[${String(i)}]`, a = obj(v2, q, ["tool", "args", "expected"]);
    const args = obj(
      a["args"],
      `${q}.args`,
      Object.keys(isObject(a["args"]) ? a["args"] : {}),
      []
    );
    return {
      tool: str(a["tool"], `${q}.tool`),
      args,
      expected: str(a["expected"], `${q}.expected`)
    };
  });
  const e = obj(plan["end"], `${p}.plan.end`, ["function", "holdMs"]), fn = str(e["function"], `${p}.plan.end.function`);
  if (typeof e["holdMs"] !== "number" || !Number.isFinite(e["holdMs"]) || e["holdMs"] < 3700)
    fail(`${p}.plan.end.holdMs`, "requires separately verified hold >=3700 ms");
  return {
    evidence,
    plan: { actions, end: { function: fn, holdMs: e["holdMs"] } }
  };
}
function action(v, i) {
  const p = `$.actions[${String(i)}]`, a = obj(
    v,
    p,
    ["step", "caption", "effect", "effectCheck", "trusted"],
    ["step"]
  );
  if ("caption" in a) str(a["caption"], `${p}.caption`);
  const step = operation(a["step"], `${p}.step`), kind = actionOf(step);
  if (kind !== "key" && ["effect", "effectCheck", "trusted"].some((k) => k in a))
    fail(p, "key preparation fields require a key step");
  const base = { step, source: a };
  if (kind !== "key") return base;
  const hasEffect = "effect" in a || "effectCheck" in a;
  if (hasEffect === "trusted" in a)
    fail(p, "key needs exactly effect plus effectCheck OR trusted preparation");
  if ("trusted" in a)
    return { ...base, trusted: trusted(a["trusted"], `${p}.trusted`) };
  const effect = list(a["effect"], `${p}.effect`), c = obj(a["effectCheck"], `${p}.effectCheck`, [
    "selector",
    "text",
    "evidence"
  ]);
  const effectCheck = {
    selector: str(c["selector"], `${p}.effectCheck.selector`),
    text: str(c["text"], `${p}.effectCheck.text`),
    evidence: str(c["evidence"], `${p}.effectCheck.evidence`)
  };
  return {
    ...base,
    effect: effect.map(
      (s, j) => operation(s, `${p}.effect[${String(j)}]`, false)
    ),
    effectCheck
  };
}
function admit(input) {
  todo(input);
  const c = obj(
    input,
    "$",
    [
      "schema_version",
      "type",
      "id",
      "opening",
      "starting",
      "actions",
      "emphasis",
      "ending",
      "actual",
      "expected",
      "goal",
      "result",
      "navigation"
    ],
    [
      "schema_version",
      "type",
      "id",
      "opening",
      "starting",
      "actions",
      "emphasis",
      "ending"
    ]
  );
  if (c["schema_version"] !== 1) fail("$.schema_version", "must be 1");
  const type = c["type"];
  if (type !== "bug" && type !== "feature")
    fail("$.type", "must be bug or feature");
  const bug = type === "bug", mode = bug ? "problem" : "solution";
  for (const k of bug ? ["goal", "result"] : ["actual", "expected"])
    if (k in c) fail(`$.${k}`, "field belongs to the other story type");
  for (const k of bug ? ["actual", "expected"] : ["goal", "result"])
    str(c[k], `$.${k}`);
  const id = str(c["id"], "$.id"), o = obj(c["opening"], "$.opening", ["element", "title", "text"]);
  element(o["element"], `opening.${mode}`, "$.opening.element");
  const opening = {
    element: str(o["element"], "$.opening.element"),
    title: str(o["title"], "$.opening.title"),
    text: str(o["text"], "$.opening.text")
  };
  const s = obj(c["starting"], "$.starting", ["text", "checks"]), starting = {
    text: str(s["text"], "$.starting.text"),
    checks: checks(s["checks"], "$.starting.checks")
  };
  const e = obj(c["emphasis"], "$.emphasis", [
    "element",
    "selector",
    bug ? "label" : "text"
  ]);
  element(
    e["element"],
    bug ? "callout.circle" : "highlight.marker",
    "$.emphasis.element"
  );
  const emphasis = {
    element: str(e["element"], "$.emphasis.element"),
    selector: str(e["selector"], "$.emphasis.selector"),
    ...bug ? { label: str(e["label"], "$.emphasis.label") } : { text: str(e["text"], "$.emphasis.text") }
  };
  const end = obj(c["ending"], "$.ending", ["element", "text"]);
  element(end["element"], "ending.default", "$.ending.element");
  const ending = {
    element: str(end["element"], "$.ending.element"),
    text: str(end["text"], "$.ending.text")
  };
  for (const id2 of ["caption.pill", "cursor.mac", "sound.typing"])
    element(id2, id2, `$.recipe.${id2}`);
  const actions = list(c["actions"], "$.actions").map(action);
  const hasNavigation = actions.some(
    (a) => (Object.hasOwn(a.step, "navigate") || a.effect?.some((s2) => Object.hasOwn(s2, "navigate"))) ?? false
  );
  if (!hasNavigation) {
    const navigation2 = c["navigation"];
    if (navigation2 !== null && navigation2 !== void 0)
      fail("$.navigation", "only valid with navigate operations");
  }
  let navigation;
  if (c["navigation"] !== void 0 && c["navigation"] !== null) {
    const n = obj(c["navigation"], "$.navigation", ["origin", "destinations"]), origin = str(n["origin"], "$.navigation.origin");
    if (url(origin, "$.navigation.origin").origin !== origin)
      fail("$.navigation.origin", "must be the exact origin without a path");
    const destinations = list(
      n["destinations"],
      "$.navigation.destinations"
    ).map((v, i) => {
      const p = `$.navigation.destinations[${String(i)}]`, d = obj(
        v,
        p,
        ["actionIndex", "effectIndex", "url"],
        ["actionIndex", "url"]
      );
      const actionIndex = integer(d["actionIndex"], `${p}.actionIndex`), target = str(d["url"], `${p}.url`);
      if (url(target, `${p}.url`).origin !== origin)
        fail(`${p}.url`, "cross-origin navigation is forbidden");
      return {
        actionIndex,
        ..."effectIndex" in d ? { effectIndex: integer(d["effectIndex"], `${p}.effectIndex`) } : {},
        url: target
      };
    });
    navigation = { origin, destinations };
  }
  return {
    schema_version: 1,
    type,
    id,
    opening,
    starting,
    emphasis,
    ending,
    actions,
    ...bug ? {
      actual: str(c["actual"], "$.actual"),
      expected: str(c["expected"], "$.expected")
    } : {
      goal: str(c["goal"], "$.goal"),
      result: str(c["result"], "$.result")
    },
    ...navigation === void 0 ? {} : { navigation }
  };
}
export {
  admit,
  element,
  operation
};
