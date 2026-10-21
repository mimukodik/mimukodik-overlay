// packages/story-node/src/used/functions.ts
import { hasText, at } from "../data.mjs";
import {
  pageProgram,
  envelopeProgram,
  trustedCheckProgram
} from "../compiler/used-program.mjs";
import { syntaxExpression } from "../compiler/syntax-printer.mjs";
function expectedPending(s, start) {
  return start === 0 ? null : { steps: s.steps.slice(start), opts: s.effectiveOptions };
}
function pageFunction(s, start, rawPath) {
  const previous = start === 0 || Number.isNaN(start) ? null : at(s.steps, start - 1), destination = previous !== null && "navigate" in previous ? previous["navigate"] : null;
  return syntaxExpression(
    pageProgram({
      takeId: s.takeId,
      contentId: s.contentId,
      pageId: s.execution.pageId,
      origin: s.execution.origin,
      rawPath: hasText(rawPath) ? rawPath : null,
      segmentStart: start,
      destination,
      pending: expectedPending(s, start)
    })
  );
}
function envelopeFunction(s, start, rawPath, installer = false) {
  const context = {
    schema_version: 1,
    kind: start === 0 || Number.isNaN(start) ? "run" : "resume",
    takeId: s.takeId,
    contentId: s.contentId,
    pageId: s.execution.pageId,
    rawPath,
    route: s.route,
    segmentStart: start
  };
  return syntaxExpression(
    envelopeProgram({
      context,
      start,
      steps: s.steps,
      originalOptions: s.originalOptions,
      trusted: s.route === "trusted",
      ...installer && hasText(s.execution.scriptBase) ? { scriptBase: s.execution.scriptBase } : {}
    })
  );
}
function checkerFunction(takeId, contentId, index, supplied) {
  return syntaxExpression(
    trustedCheckProgram(takeId, contentId, index, supplied)
  );
}
export {
  checkerFunction,
  envelopeFunction,
  expectedPending,
  pageFunction
};
