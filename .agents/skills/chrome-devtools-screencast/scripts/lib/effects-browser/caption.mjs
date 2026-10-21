// packages/effects-browser/src/caption.ts
import { isLooseNull } from "./dom.mjs";
import { pageText } from "./input.mjs";
import {
  FADE_MS,
  KARAOKE_WORD_MS,
  KEY_GAP_PX,
  KEY_POP_MS,
  KEY_STAGGER_MS,
  KEY_PRESS_MS,
  KEY_RING_MS,
  KEY_MS
} from "./constants.mjs";
function createCaptions(s) {
  const {
    ensure,
    drop,
    wait,
    mk,
    put,
    slots,
    clamp,
    anim,
    after,
    raf,
    logEvent
  } = s;
  const caption = async (text, opts = {}) => {
    ensure();
    if (isLooseNull(text)) {
      drop("cap", true);
      return wait(FADE_MS);
    }
    const st = opts.style ?? "pill";
    if (st !== "pill" && st !== "dark")
      throw new Error(
        `demo-cursor: caption style must be 'pill' or 'dark', got ${JSON.stringify(st)}`
      );
    const el = mk(st === "dark" ? "demo-toast" : "demo-pill");
    const spans = [];
    if (opts.karaoke === true) {
      for (const [i, word] of pageText(text).split(/\s+/).filter(Boolean).entries()) {
        const s2 = document.createElement("span");
        s2.className = "demo-kw";
        s2.textContent = word;
        if (i !== 0) el.appendChild(document.createTextNode(" "));
        el.appendChild(s2);
        spans.push(s2);
      }
    }
    if (spans.length === 0) el.textContent = pageText(text);
    el.style.opacity = "0";
    put("cap", el, opts.ms);
    el.getBoundingClientRect();
    el.style.opacity = "1";
    await wait(FADE_MS);
    const per = opts.msPerWord ?? KARAOKE_WORD_MS / s.speed;
    for (const s2 of spans) {
      if (slots.cap === null || slots.cap.el !== el) return;
      s2.classList.add("on");
      await wait(per);
    }
  };
  const showKey = (label, ms, nearFocus) => {
    const group = mk("demo-keys");
    const caps = pageText(label).split(" ").filter(Boolean).map((part) => {
      const cap = mk("demo-cap", "span");
      cap.textContent = part;
      const rings = [
        mk("demo-cap-ring", "span"),
        mk("demo-cap-ring", "span")
      ];
      for (const r of rings) cap.appendChild(r);
      group.appendChild(cap);
      return { cap, rings };
    });
    let left = s.x + 22, top = s.y + 30;
    const f = nearFocus ? document.activeElement : null;
    if (f !== null && f !== document.body && f !== document.documentElement && typeof f.getBoundingClientRect === "function") {
      const r = f.getBoundingClientRect();
      if (Math.abs(r.width) > 0 || Math.abs(r.height) > 0) {
        left = r.left;
        top = r.bottom + KEY_GAP_PX;
      }
    }
    group.style.left = String(left) + "px";
    group.style.top = String(top) + "px";
    put("key", group, ms);
    {
      const w = group.offsetWidth, h = group.offsetHeight;
      group.style.left = String(clamp(left, 4, innerWidth - w - 4)) + "px";
      group.style.top = String(clamp(top, 4, innerHeight - h - 4)) + "px";
    }
    const REST = "0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff";
    const DOWN = "0 .06em 0 #b9b5aa,0 .2em .5em rgba(0,0,0,.22),inset 0 1px 0 #fff";
    anim(
      group,
      [
        { opacity: 0, transform: "scale(.6)" },
        { opacity: 1, transform: "scale(1.08)", offset: 0.62 },
        { opacity: 1, transform: "scale(1)" }
      ],
      {
        duration: KEY_POP_MS,
        easing: "cubic-bezier(.2,.8,.2,1)",
        fill: "backwards"
      }
    );
    let keySoundAt = 0;
    for (const [i, { cap, rings }] of caps.entries()) {
      const delay = KEY_POP_MS * 0.5 + i * KEY_STAGGER_MS;
      anim(
        cap,
        [
          { transform: "translateY(0)", boxShadow: REST },
          { transform: "translateY(.16em)", boxShadow: DOWN, offset: 0.45 },
          { transform: "translateY(0)", boxShadow: REST }
        ],
        { duration: KEY_PRESS_MS, delay, easing: "ease-out", fill: "both" }
      );
      const ringDelay = delay + KEY_PRESS_MS * 0.45;
      for (const [k, ring] of rings.entries()) {
        anim(
          ring,
          [
            { opacity: 0.95, transform: "translate(-50%,-50%) scale(1)" },
            {
              opacity: 0,
              transform: "translate(-50%,-50%) scale(" + String(k === 0 ? 1.55 : 1.9) + ")"
            }
          ],
          {
            duration: KEY_RING_MS,
            delay: ringDelay + k * 90,
            easing: "cubic-bezier(.2,.8,.2,1)",
            fill: "both"
          }
        );
      }
      if (i === caps.length - 1) keySoundAt = ringDelay;
    }
    if (caps.length !== 0)
      after(Math.round(keySoundAt), () => {
        raf((ts) => {
          logEvent("key", ts, { line: "solution" });
        });
      });
  };
  const key = async (label, opts = {}) => {
    ensure();
    showKey(label, opts.ms ?? KEY_MS, false);
    await wait(KEY_POP_MS);
  };
  return { caption, key, showKey };
}
export {
  createCaptions
};
