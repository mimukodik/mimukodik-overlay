// packages/media-node/src/ranges.ts
import { fixed } from "../contracts/rational.mjs";
import { HOLD_MARGIN } from "./constants.mjs";
function num(value) {
  return fixed(value, 3);
}
function longFreezes(freezes, maxHold) {
  return freezes.filter(([s, e]) => e - s > maxHold + HOLD_MARGIN);
}
function cutRanges(freezes, maxHold) {
  return freezes.filter(([s, e]) => e > s + maxHold).map(([s, e]) => [s + maxHold, e]);
}
function mergeRanges(ranges) {
  const sorted = ranges.filter(([a, b]) => b > a).map(([a, b]) => [Number(num(a)), Number(num(b))]).sort(([a, b], [c, d]) => {
    const start = a - c;
    return start === 0 || Number.isNaN(start) ? b - d : start;
  });
  const merged = [];
  for (const [a, b] of sorted) {
    const last = merged.at(-1);
    if (last !== void 0 && a <= last[1])
      merged[merged.length - 1] = [last[0], Math.max(last[1], b)];
    else merged.push([a, b]);
  }
  return merged;
}
function buildSelectExpr(ranges) {
  const terms = mergeRanges(ranges).map(
    ([a, b]) => `gte(t,${num(a)})*lt(t,${num(b)})`
  );
  return terms.length === 0 ? "1" : `not(${terms.join("+")})`;
}
function freezeDicts(freezes) {
  return freezes.map(([s, e]) => ({
    start: Number(num(s)),
    end: Number(num(e)),
    duration: Number(num(e - s))
  }));
}
export {
  buildSelectExpr,
  cutRanges,
  freezeDicts,
  longFreezes,
  mergeRanges,
  num
};
