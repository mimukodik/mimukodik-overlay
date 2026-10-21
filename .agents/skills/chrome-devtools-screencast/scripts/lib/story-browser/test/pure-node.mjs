// packages/story-browser/test/pure-node.ts
import {
  validate,
  decodeSteps,
  optionsOf
} from "../validation.mjs";
import {
  FLOAT_MS,
  FLOAT_PX,
  END_HOLD_MS,
  FINAL_HOLD_MS,
  TYPE_MS_PER_CHAR
} from "../../effects-browser/intro-timing.mjs";
import { deepStrictEqual } from "node:assert/strict";
if ("window" in globalThis || "document" in globalThis)
  throw new Error("Pure child acquired browser globals");
if (validate([{ wait: 1 }]).steps !== 1 || decodeSteps([{ waitFor: "#x" }]).length !== 1 || optionsOf().endWait !== 3700)
  throw new Error("Pure validator positive control failed");
var message = "";
try {
  validate([{ wait: -1 }]);
} catch (error) {
  message = error instanceof Error ? error.message : String(error);
}
if (message !== "storyboard step 0: wait needs a number >= 0")
  throw new Error("Pure validator invalid control failed: " + message);
deepStrictEqual(
  { FLOAT_MS, FLOAT_PX, END_HOLD_MS, FINAL_HOLD_MS, TYPE_MS_PER_CHAR },
  {
    FLOAT_MS: 4e3,
    FLOAT_PX: 8,
    END_HOLD_MS: 2e3,
    FINAL_HOLD_MS: 1600,
    TYPE_MS_PER_CHAR: 28
  }
);
console.log(
  JSON.stringify({
    node: process.versions.node,
    domAbsent: true,
    validatorPositive: true,
    validatorIndexedError: message,
    timing: {
      FLOAT_MS,
      FLOAT_PX,
      END_HOLD_MS,
      FINAL_HOLD_MS,
      TYPE_MS_PER_CHAR
    }
  })
);
