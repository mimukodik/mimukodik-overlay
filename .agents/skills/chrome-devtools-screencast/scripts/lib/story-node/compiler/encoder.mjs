// packages/story-node/src/compiler/encoder.ts
import {
  outcomeProgram,
  keyProgram,
  preflightProgram,
  runProgram
} from "./artifact-program.mjs";
import { syntaxExpression, syntaxStatement } from "./syntax-printer.mjs";
function observationFunction(checks) {
  return syntaxExpression(outcomeProgram(checks));
}
function keyFunction(check, index) {
  return keyProgram(check, index).map(syntaxStatement).join(" ");
}
function preflightFunction(checks, origin, trusted) {
  return syntaxExpression(preflightProgram(checks, origin, trusted));
}
function runFunction(steps, options, trusted) {
  return syntaxExpression(runProgram(steps, options, trusted));
}
export {
  keyFunction,
  observationFunction,
  preflightFunction,
  runFunction
};
