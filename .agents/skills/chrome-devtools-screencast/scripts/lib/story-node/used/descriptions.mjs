// packages/story-node/src/used/descriptions.ts
import { actionOf } from "../../story-browser/validation.mjs";
import { isObject } from "../data.mjs";
function description(step, index, descriptions) {
  const action = actionOf(step), entry = Object.entries(step).find(([k]) => k === action), v = entry?.[1], opts = Object.fromEntries(
    Object.entries(step).filter(([k]) => k !== action)
  );
  const detail = Object.keys(opts).length > 0 ? `; options ${JSON.stringify(opts)}` : "", show = JSON.stringify(v), mode = isObject(v) ? v["mode"] : void 0;
  const names = {
    intro: `Play ${typeof mode === "string" ? mode : "full"} intro ${show}`,
    end: `Show end card ${show}`,
    caption: v === null ? "Remove caption" : `Show caption ${show}`,
    move: `Move cursor to ${show}`,
    click: `Synthetic click ${show}`,
    select: `Select supplied text within ${show}`,
    highlight: `Highlight supplied text within ${show}`,
    circle: `Circle ${show}`,
    clear: `Clear ${String(v)}`,
    type: `Type supplied text into ${show}`,
    key: `Show visual keycap ${show} (no app keypress)`,
    wait: `Wait ${String(v)} ms`,
    waitFor: `Wait for DOM presence ${show}`,
    scroll: `Reveal ${show} with native scroll`,
    scrollBy: `Scroll contents of ${show}`,
    js: descriptions.find((x) => x.index === index)?.text ?? "Custom JavaScript step",
    navigate: `Navigate to ${show}`,
    panels: `${v === "show" ? "Show" : v === "hide" ? "Hide" : "Clear"} Network and Console panels`
  };
  return { action, text: (names[action] ?? "") + detail };
}
function trustedRows(s, t) {
  const plan = s.execution.trustedPlan;
  if (plan === void 0) return [];
  return [
    ...plan.actions.map((a, index) => ({
      index,
      action: "trusted",
      sourceIndex: a.sourceIndex,
      ...s.steps[a.sourceIndex] === void 0 ? {} : { sourceStep: s.steps[a.sourceIndex] },
      tool: a.tool,
      args: a.args,
      expected: a.expected,
      text: `Call ${a.tool} with ${JSON.stringify(a.args)}; Prepared expectation (not inferred app effect): ${a.expected}`,
      state: "unknown",
      verification: "missing-evidence"
    })),
    {
      index: plan.actions.length,
      action: "end",
      sourceIndex: null,
      ...s.execution.evidencePacket === null || s.execution.evidencePacket === void 0 ? {} : { tool: s.execution.evidencePacket.evaluateTool },
      args: t?.calls["end"]?.args ?? {
        function: plan.end.function,
        pageId: s.execution.pageId
      },
      text: `Run prepared end function; approved hold ${String(plan.end.holdMs)} ms`,
      state: "unknown",
      verification: "missing-evidence"
    }
  ];
}
export {
  description,
  trustedRows
};
