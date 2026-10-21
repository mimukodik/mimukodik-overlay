// packages/media-node/src/event-placement.ts
import { CLICK_LEAD, CLICK_TAIL, CLICK_MIN_CUT } from "./constants.mjs";
import { deltaSeconds, eventOrder } from "./events.mjs";
function cutFrames(cut, inputFrames, fps) {
  return Math.min(Math.ceil(cut.end * fps), inputFrames) - Math.ceil(cut.start * fps);
}
function mapThrough(time, passes, fps) {
  let t = time;
  for (const pass of passes) {
    const inputFrames = Math.round(pass.input_duration * fps);
    let removed = 0;
    for (const cut of [...pass.cuts].toSorted((a, b) => {
      const start = a.start - b.start;
      return start === 0 || Number.isNaN(start) ? a.end - b.end : start;
    })) {
      if (t < cut.start) break;
      if (t < cut.end) return null;
      removed += cutFrames(cut, inputFrames, fps);
    }
    t -= removed / fps;
  }
  return t;
}
function placeEvents(log, step, passes, duration, keyMinGap, fps, options = {}) {
  const counts = {
    in_cut: 0,
    out_of_range: 0,
    key_gap: 0,
    ignored: 0
  };
  const placed = [];
  let lastKey;
  for (const [eventIndex, ev] of log.events.map((event, index) => [index, event]).toSorted((a, b) => eventOrder(a[1], b[1]))) {
    options.checkpoint?.();
    if (ev.kind !== "key" && ev.kind !== "click") {
      counts.ignored++;
      continue;
    }
    const source = ev.video_t ?? step + deltaSeconds(ev.t_ms, log.sync.t_ms);
    const t = mapThrough(source, passes, fps);
    if (t === null) {
      counts.in_cut++;
      continue;
    }
    if (t < 0 || t >= duration) {
      counts.out_of_range++;
      continue;
    }
    if (ev.kind === "key") {
      if (lastKey !== void 0 && t - lastKey < keyMinGap) {
        counts.key_gap++;
        continue;
      }
      lastKey = t;
    }
    placed.push({ t, kind: ev.kind, line: ev.kind === "key" ? ev.line : null });
    options.eventIndices?.push(eventIndex);
  }
  return [placed, counts];
}
function clickWindows(log, step) {
  const windows = [];
  let arrive;
  for (const ev of [...log.events].toSorted(eventOrder)) {
    const t = step + deltaSeconds(ev.t_ms, log.sync.t_ms);
    if (ev.kind === "arrive") arrive = t;
    else if (ev.kind === "click") {
      if (arrive !== void 0 && t - CLICK_TAIL - (arrive + CLICK_LEAD) >= CLICK_MIN_CUT)
        windows.push([arrive + CLICK_LEAD, t - CLICK_TAIL]);
      arrive = void 0;
    }
  }
  return windows;
}
function headCut(step, keep) {
  const end = step - keep;
  return end >= CLICK_MIN_CUT ? [[0, end]] : [];
}
function endCut(log, step, hold, duration) {
  const last = [...log.events].toSorted(eventOrder).filter((e) => e.kind === "end").at(-1);
  if (last === void 0) return [];
  const start = step + deltaSeconds(last.t_ms, log.sync.t_ms) + hold;
  return duration - start >= CLICK_MIN_CUT ? [[start, duration]] : [];
}
function stillParts(windows, freezes, minimum) {
  const result = [];
  for (const [a, b] of windows)
    for (const [s, e] of freezes) {
      const lo = Math.max(a, s), hi = Math.min(b, e);
      if (hi - lo >= minimum) result.push([lo, hi]);
    }
  return result;
}
function endTime(log, step, passes, fps) {
  const end = [...log.events].toSorted(eventOrder).filter((e) => e.kind === "end").at(-1);
  return end === void 0 ? null : mapThrough(step + deltaSeconds(end.t_ms, log.sync.t_ms), passes, fps);
}
export {
  clickWindows,
  endCut,
  endTime,
  headCut,
  mapThrough,
  placeEvents,
  stillParts
};
