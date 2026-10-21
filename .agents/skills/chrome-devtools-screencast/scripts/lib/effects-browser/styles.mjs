// packages/effects-browser/src/styles.ts
import {
  SIZE,
  TIP_X,
  TIP_Y,
  RIPPLE_MS,
  FADE_MS,
  KARAOKE_OFF,
  KARAOKE_FADE_MS,
  KARAOKE_ON
} from "./constants.mjs";
var overlayCSS = `
[data-demo-cursor]{pointer-events:none}
.demo-cursor{position:fixed;left:0;top:0;width:${String(SIZE)}px;height:${String(SIZE)}px;z-index:2147483000;transition:none;transform-origin:${String(TIP_X)}px ${String(TIP_Y)}px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))}
.demo-cursor svg{display:block}
.demo-ripple{position:fixed;z-index:2147482999;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #fff;background:rgba(37,99,235,.22);box-shadow:0 0 0 3px rgba(37,99,235,.95),inset 0 0 0 3px rgba(37,99,235,.95);box-sizing:border-box;animation:demo-ripple ${String(RIPPLE_MS)}ms ease-out forwards}
@keyframes demo-ripple{from{transform:scale(.3);opacity:1}to{transform:scale(1.5);opacity:0}}
.demo-toast{position:fixed;left:50%;bottom:32px;transform:translateX(-50%);width:max-content;max-width:80vw;background:#111c;color:#fff;font:18px/1.4 system-ui;padding:10px 18px;border-radius:10px;z-index:2147483001;transition:opacity ${String(FADE_MS)}ms}
.demo-pill{position:fixed;left:50%;bottom:clamp(20px,5vh,56px);transform:translateX(-50%);width:max-content;max-width:80vw;box-sizing:border-box;background:#e7e5e7;color:#1C1E1D;border-radius:22px;padding:.6em 1.6em;box-shadow:0 2px 8px rgba(0,0,0,.12);font:700 clamp(18px,2.2vw,34px)/1.25 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;text-align:center;z-index:2147483001;transition:opacity ${String(FADE_MS)}ms}
.demo-kw{color:${KARAOKE_OFF};transition:color ${String(KARAOKE_FADE_MS)}ms linear}
.demo-kw.on{color:${KARAOKE_ON}}
.demo-toast .demo-kw.on{color:#fff}
.demo-keys{position:fixed;z-index:2147483001;display:flex;align-items:center;gap:.36em;font:700 clamp(18px,1.6vw,30px)/1 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;white-space:nowrap;transition:opacity ${String(FADE_MS)}ms;transform-origin:left top}
.demo-cap{position:relative;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-width:1.9em;height:1.9em;padding:0 .55em;color:#1C1E1D;background:linear-gradient(180deg,#ffffff 0%,#eceae4 100%);border:1px solid rgba(0,0,0,.18);border-radius:.32em;box-shadow:0 .22em 0 #b9b5aa,0 .5em 1.2em rgba(0,0,0,.28),inset 0 1px 0 #fff}
.demo-cap-ring{position:absolute;left:50%;top:50%;width:100%;height:100%;box-sizing:border-box;border:2px solid rgba(37,99,235,.95);border-radius:.4em;transform:translate(-50%,-50%) scale(1);opacity:0;pointer-events:none}
.demo-hl{position:fixed;z-index:2147482990;pointer-events:none}
.demo-callout{position:fixed;width:0;height:0;z-index:2147482998;pointer-events:none}
.demo-co-boil{position:absolute;left:0;top:0;width:0;height:0}
.demo-callout svg{position:absolute;left:0;top:0;display:block;overflow:visible;filter:drop-shadow(0 1px 2px rgba(0,0,0,.35))}
.demo-co-label{position:absolute;white-space:nowrap;font:700 clamp(28px,2.4vw,40px)/1.1 'Caveat','Segoe Print','Bradley Hand','Comic Sans MS',cursive,system-ui;background:rgba(17,17,17,.78);padding:.04em .32em .1em;border-radius:8px;text-shadow:0 1px 3px rgba(0,0,0,.6),0 0 12px rgba(0,0,0,.4)}`;
var cursorStyles = {
  mac: {
    d: "M4 2L4 19L8.6 14.7L12 22L15 20.6L11.5 13.4L18 13.4Z",
    fill: "#000",
    stroke: "#fff",
    "stroke-width": "1.2"
  },
  current: {
    d: "M4 2l16 9-7 2-3 7z",
    fill: "#fff",
    stroke: "#111",
    "stroke-width": "1.4"
  }
};
export {
  cursorStyles,
  overlayCSS
};
