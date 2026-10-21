// packages/effects-browser/src/intro-styles.ts
var CSS = `
.di-host{all:initial;position:fixed;inset:0;z-index:2147482990;pointer-events:none;display:flex;align-items:center;justify-content:center}
.di-scrim{position:absolute;inset:0;background:rgba(1,4,9,.55)}
.di-drift{position:relative}
.di-card{box-sizing:border-box;width:min(820px,88vw);padding:18px 0 14px;background:#0d1117;color:#e6edf3;border:1px solid #30363d;border-radius:14px;box-shadow:0 16px 48px rgba(0,0,0,.5);font:500 clamp(16px,1.35vw,24px)/1.55 ui-monospace,'SF Mono',SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace,'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji';text-align:left;overflow:hidden}
.di-end{box-sizing:border-box;max-width:88vw;padding:.45em 1.1em;background:#cf222e;color:#fff;border-radius:18px;box-shadow:0 16px 48px rgba(0,0,0,.5);font:800 clamp(32px,4vw,72px)/1.2 system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif,'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji';text-align:center;letter-spacing:-.01em}
.di-head{padding:0 22px 10px;color:#8b949e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.di-line{display:grid;grid-template-columns:2.2em 1fr;align-items:start;box-sizing:border-box;padding:4px 22px 4px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.di-sign{text-align:center}
.di-text{position:relative}
.di-body{display:block}
.di-del{background:rgba(248,81,73,.15)}
.di-del .di-sign{color:#f85149}
.di-del .di-text{color:#ffa198}
.di-add{background:rgba(46,160,67,.15)}
.di-add .di-sign{color:#3fb950}
.di-add .di-text{color:#aff5b4}
.di-strike{position:absolute;height:2px;background:#f85149;transform:scaleX(0);transform-origin:left center}
.di-hl{display:inline;background:linear-gradient(#fff06a,#fff06a) no-repeat 0 60%/0% 82%;border-radius:3px;padding:0 .12em;margin:0 -.12em}
.di-g{color:inherit}
.di-cur{background:#aff5b4;color:transparent}
.di-del .di-cur{background:#ffa198}
.di-todo{color:transparent}
`;
export {
  CSS
};
