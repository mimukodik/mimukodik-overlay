// packages/story-browser/src/validation.ts
import { isRecord, decode } from "../contracts/core.mjs";
function requiredSpec(action) {
  const spec = ACTIONS[action];
  if (!spec) throw new Error("Unknown storyboard action");
  return spec;
}
var T = {
  selector: {
    name: "a non-empty string selector",
    ok: (v) => typeof v === "string" && v !== ""
  },
  string: { name: "a string", ok: (v) => typeof v === "string" },
  label: { name: "a string label", ok: (v) => typeof v === "string" },
  text: {
    name: "a non-empty string",
    ok: (v) => typeof v === "string" && v !== ""
  },
  anyText: { name: "a string", ok: (v) => typeof v === "string" },
  caption: {
    name: "a string or null",
    ok: (v) => v === null || typeof v === "string"
  },
  object: {
    name: "an object",
    ok: (v) => v !== null && typeof v === "object" && !Array.isArray(v)
  },
  number: {
    name: "a finite number",
    ok: (v) => typeof v === "number" && Number.isFinite(v)
  },
  ms: {
    name: "a number >= 0",
    ok: (v) => typeof v === "number" && Number.isFinite(v) && v >= 0
  },
  bool: { name: "true or false", ok: (v) => typeof v === "boolean" },
  at: {
    name: "an [x, y] pair",
    ok: (v) => Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === "number")
  },
  voice: {
    name: "'problem' or 'solution'",
    ok: (v) => v === "problem" || v === "solution"
  },
  what: {
    name: "'circles', 'highlights', 'caption' or 'all'",
    ok: (v) => v === "circles" || v === "highlights" || v === "caption" || v === "all"
  },
  boil: { name: "a boolean", ok: (v) => typeof v === "boolean" },
  panels: {
    name: "'show', 'hide' or 'clear'",
    ok: (v) => v === "show" || v === "hide" || v === "clear"
  }
};
var ACTIONS = {
  intro: { value: T.object, opts: {} },
  end: { value: T.object, opts: {} },
  caption: {
    value: T.caption,
    opts: { ms: T.ms, style: T.string, karaoke: T.bool, msPerWord: T.number }
  },
  move: { value: T.selector, opts: { at: T.at, ms: T.ms, scroll: T.bool } },
  click: { value: T.selector, opts: { after: T.ms } },
  select: {
    value: T.selector,
    needs: ["text"],
    opts: { text: T.text, ms: T.ms }
  },
  highlight: {
    value: T.selector,
    needs: ["text"],
    opts: {
      text: T.text,
      color: T.string,
      height: T.number,
      origin: T.string,
      ms: T.ms,
      blend: T.string
    }
  },
  circle: {
    value: T.selector,
    opts: {
      label: T.label,
      labelAt: T.string,
      seed: T.number,
      pad: T.number,
      color: T.string,
      ms: T.ms,
      boil: T.boil
    }
  },
  clear: { value: T.what, opts: {} },
  type: {
    value: T.selector,
    needs: ["text"],
    opts: {
      text: T.anyText,
      msPerChar: T.number,
      voice: T.voice,
      sound: T.bool
    }
  },
  key: { value: T.string, opts: { ms: T.ms } },
  wait: { value: T.ms, opts: {} },
  waitFor: { value: T.selector, opts: { timeout: T.ms } },
  scroll: { value: T.selector, opts: { block: T.string } },
  scrollBy: {
    value: T.selector,
    needs: ["y"],
    opts: { y: T.number, ms: T.ms }
  },
  js: { value: T.string, opts: {} },
  navigate: { value: T.string, opts: {} },
  panels: { value: T.panels, opts: {} }
};
var hasTodo = (v, seen) => {
  if (typeof v === "string") return v.indexOf("TODO") !== -1;
  if (v === null || typeof v !== "object") return false;
  if (seen.indexOf(v) !== -1) return false;
  seen.push(v);
  return Array.isArray(v) ? v.some((x) => hasTodo(x, seen)) : Object.keys(v).some((k) => isRecord(v) && hasTodo(v[k], seen));
};
function checkSteps(steps) {
  if (!Array.isArray(steps) || steps.length === 0)
    throw new TypeError("storyboard: steps must be a non-empty array");
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    if (!isRecord(step))
      throw new TypeError(
        "storyboard step " + String(i) + ": a step must be a plain object"
      );
    const keys = Object.keys(step);
    for (const k of keys) {
      if (hasTodo(step[k], [])) {
        throw new TypeError(
          "storyboard step " + String(i) + ": replace the TODO placeholder in " + k
        );
      }
    }
    const action = keys.find((k) => k in ACTIONS);
    if (action === void 0)
      throw new TypeError(
        "storyboard step " + String(i) + ": unknown action " + JSON.stringify(keys[0])
      );
    const spec = requiredSpec(action);
    const others = keys.filter((k) => k !== action);
    if (others.some((k) => k in ACTIONS && !spec.opts[k])) {
      throw new TypeError(
        "storyboard step " + String(i) + ": two actions in one step (" + [action].concat(others.filter((k) => k in ACTIONS)).join(", ") + ")"
      );
    }
    if (!spec.value.ok(step[action]))
      throw new TypeError(
        "storyboard step " + String(i) + ": " + action + " needs " + spec.value.name
      );
    for (const k of spec.needs || []) {
      if (step[k] === void 0)
        throw new TypeError(
          "storyboard step " + String(i) + ": " + action + " needs a " + k
        );
    }
    for (const k of others) {
      const type = spec.opts[k];
      if (!type)
        throw new TypeError(
          "storyboard step " + String(i) + ": unknown option " + JSON.stringify(k) + " for " + action
        );
      if (!type.ok(step[k]))
        throw new TypeError(
          "storyboard step " + String(i) + ": " + k + " must be " + type.name
        );
    }
    if (action === "intro") {
      const p = step["intro"];
      if (!isRecord(p))
        throw new TypeError("storyboard: intro must be an object");
      const mode = p["mode"] === void 0 ? "full" : p["mode"];
      const fail = (reason) => {
        throw new TypeError(
          "storyboard step " + String(i) + ": intro " + reason
        );
      };
      if (mode !== "full" && mode !== "problem" && mode !== "solution")
        fail("mode must be 'full', 'problem' or 'solution'");
      for (const key of ["issue"].concat(
        mode === "full" ? ["problem", "solution"] : [typeof mode === "string" ? mode : "full"]
      )) {
        if (typeof p[key] !== "string" || p[key].trim() === "")
          fail(key + " must be a non-empty string");
      }
      if (p["speed"] !== void 0 && (typeof p["speed"] !== "number" || !Number.isFinite(p["speed"]) || p["speed"] <= 0))
        fail("speed must be a finite number > 0");
      if (p["hold"] !== void 0 && !T.ms.ok(p["hold"]))
        fail("hold must be a finite number >= 0");
      if ("metric" in p) fail("metric is not supported");
      if (mode === "problem" && p["highlight"] !== void 0)
        fail("highlight is not allowed in problem mode");
      if (typeof p["solution"] === "string" && typeof p["highlight"] === "string" && p["solution"].indexOf(p["highlight"]) < 0) {
        throw new TypeError(
          "storyboard step " + String(i) + ": intro highlight must be a substring of solution"
        );
      }
    }
  }
  return;
}
var stepsGuard = (value) => {
  checkSteps(value);
  return true;
};
function decodeSteps(value) {
  const result = decode(value, stepsGuard);
  if (!result.ok) throw new TypeError(result.error);
  return result.value;
}
function validate(value) {
  return { ok: true, steps: decodeSteps(value).length };
}
var isLooseNull = (value) => value === null || typeof value === "undefined";
function optionsOf(value) {
  const opts = isLooseNull(value) ? {} : value;
  if (typeof opts !== "object" || opts === null)
    throw new TypeError("storyboard: opts must be an object");
  const read = () => Reflect.get(opts, "endWait");
  const endWait = read() === void 0 ? 3700 : read();
  if (typeof endWait !== "number" || !Number.isFinite(endWait) || endWait < 0)
    throw new TypeError("storyboard: opts.endWait must be a number >= 0");
  return { endWait };
}
function actionOf(step) {
  const action = Object.keys(step).find((key) => key in ACTIONS);
  if (action === void 0) throw new Error("Unknown storyboard action");
  return action;
}
export {
  ACTIONS,
  actionOf,
  decodeSteps,
  optionsOf,
  validate
};
