// packages/story-node/src/compiler/authoring.ts
import { decodeSteps, actionOf } from "../../story-browser/validation.mjs";
import { at, canonical, fail, message, record, str } from "../data.mjs";
import { admit, element } from "./validation.mjs";
import {
  keyFunction,
  observationFunction,
  preflightFunction,
  runFunction
} from "./encoder.mjs";
import { artifactGuard } from "./artifact-guard.mjs";
var TIMING = Object.freeze({
  caption: 2600,
  read: 1800,
  endWait: 3700
});
function compile(value) {
  const input = admit(value), bug = input.type === "bug", mode = bug ? "problem" : "solution";
  const storyboard = [
    {
      intro: {
        mode,
        issue: input.id,
        title: input.opening.title,
        [mode]: input.opening.text
      }
    }
  ];
  const pill = (text) => {
    storyboard.push({ caption: text, ms: TIMING.caption, style: "pill" });
  };
  const explanation = (text) => {
    pill(text);
    storyboard.push({ wait: TIMING.read });
  };
  if (!bug) explanation(str(input.goal, "$.goal"));
  explanation(input.starting.text);
  const keyboard = [], nav = [];
  for (const [i, a] of input.actions.entries()) {
    const p = `$.actions[${String(i)}]`, kind = actionOf(a.step);
    if (kind === "click")
      for (const id of ["click.ripple", "sound.click"]) element(id, id, p);
    if (kind === "panels")
      for (const id of ["panel.network", "panel.console"]) element(id, id, p);
    if ("caption" in a.source) pill(a.source["caption"]);
    const compiledIndex = storyboard.length;
    storyboard.push(structuredClone(a.step));
    if (kind === "navigate")
      nav.push({ actionIndex: i, url: a.step["navigate"], compiledIndex });
    if (kind === "key") {
      element("keyboard.keycaps", "keyboard.keycaps", p);
      element("sound.keypress", "sound.keypress", p);
      if (a.trusted !== void 0) {
        keyboard.push({
          actionIndex: i,
          compiledIndex,
          trusted: structuredClone(a.trusted)
        });
        continue;
      }
      const effect = a.effect, check = a.effectCheck;
      if (effect === void 0 || check === void 0)
        fail(p, "missing admitted key effect");
      const effectNav = effect.filter(
        (s) => Object.hasOwn(s, "navigate")
      ).length;
      for (const [j, s] of effect.entries()) {
        const n = storyboard.length;
        storyboard.push(structuredClone(s));
        if (actionOf(s) === "navigate")
          nav.push({
            actionIndex: i,
            ...effectNav > 1 ? { effectIndex: j } : {},
            url: s["navigate"],
            compiledIndex: n
          });
      }
      storyboard.push({
        js: keyFunction({ selector: check.selector, text: check.text }, i)
      });
      keyboard.push({
        actionIndex: i,
        compiledIndex,
        effect: structuredClone(effect),
        effectCheck: structuredClone(check)
      });
    }
  }
  if (bug) {
    pill(str(input.actual, "$.actual"));
    storyboard.push(
      {
        circle: input.emphasis.selector,
        label: str(input.emphasis.label, "$.emphasis.label")
      },
      { wait: TIMING.read }
    );
    explanation(str(input.expected, "$.expected"));
  } else {
    pill(str(input.result, "$.result"));
    storyboard.push(
      {
        highlight: input.emphasis.selector,
        text: str(input.emphasis.text, "$.emphasis.text")
      },
      { wait: TIMING.read }
    );
  }
  storyboard.push({ clear: "all" }, { end: { text: input.ending.text } });
  const runOptions = { endWait: TIMING.endWait };
  if (nav.length > 0) {
    const n = input.navigation;
    if (n === void 0) fail("$.navigation", "must be an object");
    if (n.destinations.length !== nav.length)
      fail(
        "$.navigation.destinations",
        "requires one ordered entry per navigate step"
      );
    let segmentStart = 0;
    for (const [i, d] of n.destinations.entries()) {
      const p = `$.navigation.destinations[${String(i)}]`, current = at(nav, i);
      if (d.actionIndex !== current.actionIndex || d.effectIndex !== current.effectIndex)
        fail(p, "navigation indices must match operations in order");
      if (d.url !== current.url)
        fail(`${p}.url`, "must exactly match navigate URL");
      current.returnIndex = current.compiledIndex - segmentStart;
      current.remaining = storyboard.length - current.compiledIndex - 1;
      current.saved = {
        steps: structuredClone(storyboard.slice(current.compiledIndex + 1)),
        opts: runOptions
      };
      segmentStart = current.compiledIndex + 1;
    }
  } else if (input.navigation !== void 0)
    fail("$.navigation", "only valid with navigate operations");
  try {
    decodeSteps(storyboard);
  } catch (error) {
    fail("$.storyboard", message(error));
  }
  const requiresTrustedPacket = keyboard.some((k) => k.trusted !== void 0);
  const outcomeChecks = [
    {
      selector: input.emphasis.selector,
      ...bug ? {} : { contains: str(input.emphasis.text, "$.emphasis.text") }
    }
  ];
  for (const k of keyboard)
    if (k.effectCheck !== void 0)
      outcomeChecks.push({
        selector: k.effectCheck.selector,
        text: k.effectCheck.text
      });
  const artifact = {
    schema_version: 1,
    type: input.type,
    id: input.id,
    storyboard,
    preparation: {
      ...structuredClone(record(value, "$")),
      keyboard,
      navigation: nav.length > 0 ? {
        origin: str(input.navigation?.origin, "$.navigation.origin"),
        destinations: nav
      } : null,
      requiresTrustedPacket
    },
    runOptions,
    preflightFunction: preflightFunction(
      input.starting.checks,
      input.navigation?.origin,
      requiresTrustedPacket
    ),
    outcomeFunction: observationFunction(outcomeChecks),
    runFunction: runFunction(storyboard, runOptions, requiresTrustedPacket)
  };
  const result = canonical(artifact);
  if (!artifactGuard(result)) fail("artifact", "invalid generated artifact");
  return result;
}
function example(type) {
  if (type !== "bug" && type !== "feature")
    fail("$.type", "must be bug or feature");
  const bug = type === "bug";
  return {
    schema_version: 1,
    type,
    id: "TODO recording ID",
    opening: {
      element: bug ? "opening.problem" : "opening.solution",
      title: "TODO title",
      text: "TODO opening sentence"
    },
    starting: {
      text: "TODO starting explanation",
      checks: [
        { selector: "TODO verified selector", text: "TODO exact initial text" }
      ]
    },
    ...bug ? { actual: "TODO actual error", expected: "TODO expected behavior" } : { goal: "TODO user goal", result: "TODO visible result" },
    actions: [
      {
        caption: "TODO action explanation",
        step: { click: "TODO verified app button" }
      }
    ],
    emphasis: bug ? {
      element: "callout.circle",
      selector: "TODO error target",
      label: "TODO difference label"
    } : {
      element: "highlight.marker",
      selector: "TODO result target",
      text: "TODO exact result phrase"
    },
    ending: { element: "ending.default", text: "TODO ending sentence" }
  };
}
export {
  TIMING,
  compile,
  example
};
