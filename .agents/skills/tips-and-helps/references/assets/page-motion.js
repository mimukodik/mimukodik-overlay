export function createPageMotion({ root, ctl, bat, motionAllowed = () => !matchMedia('(prefers-reduced-motion: reduce)').matches }) {
  const sleep = (ms) => (ms > 0 ? new Promise((r) => setTimeout(r, ms)) : Promise.resolve());
  function showImmediately() {
    root.classList.remove('bd-wait');
    root.classList.add('bolt-motion-off');
    ctl.root.classList.remove('sm--motion');
  }

  function batSwarm(n = 18) {
    const bar = ctl && ctl.q('bar'); if (!motionAllowed() || !bar || !document.body.animate) return;
    const r = bar.getBoundingClientRect(), spd = 1, W = innerWidth;
    const layer = document.createElement('div'); layer.className = 'sm-batlayer'; layer.setAttribute('aria-hidden', 'true');
    layer.style.cssText = 'position:fixed;left:0;top:0;width:100%;height:100%;overflow:hidden;pointer-events:none;z-index:2147481400';
    document.body.appendChild(layer);
    let end = 0;
    for (let i = 0; i < n; i++) {
      const el = document.createElement('div'); el.className = 'sm-batfx'; el.innerHTML = bat();
      const sz = 32 + Math.random() * 30; el.style.width = sz + 'px'; el.style.height = sz / 2 + 'px'; el.style.opacity = '0';
      layer.appendChild(el);
      const sx = r.left + r.width * (0.12 + Math.random() * 0.76) - sz / 2, sy = r.top + r.height * (0.2 + Math.random() * 0.5);
      const ex = sx + (Math.random() - 0.5) * W * 0.95, ey = -90 - Math.random() * 80, ph = Math.random() * 6.28, amp = 28 + Math.random() * 46, flip = Math.random() < 0.5 ? -1 : 1;
      const frames = [0, 0.14, 0.3, 0.5, 0.72, 1].map((t) => ({
        transform: `translate(${(sx + (ex - sx) * t + Math.sin(t * 9 + ph) * amp).toFixed(1)}px, ${(sy + (ey - sy) * Math.pow(t, 0.85) + Math.cos(t * 11 + ph) * amp * 0.45).toFixed(1)}px) scaleX(${(Math.sin(t * 9 + ph) > 0 ? 1 : -1) * flip * (1 + t * 0.5)}) scaleY(${1 + t * 0.5})`,
        opacity: t === 0 ? 0 : t > 0.88 ? 0.0 : 1, offset: t,
      }));
      const dur = (2300 + Math.random() * 1500) / spd, delay = (i * 75 + Math.random() * 200) / spd;
      el.animate(frames, { duration: dur, delay, easing: 'ease-in', fill: 'both' });
      end = Math.max(end, dur + delay);
    }
    setTimeout(() => layer.remove(), end + 600);
  }

  async function loadHalloween() {
    if (!motionAllowed() || !document.body.animate) {
      showImmediately(); return;
    }
    root.classList.remove('bolt-motion-off');
    root.classList.add('bd-wait');
    root.style.setProperty('--bd-t', '1100ms');
    const barHost = [...ctl.screen.children].find((k) => k.classList.contains('sm-bar-host'));
    const pop = barHost && barHost.animate([{ opacity: 0, transform: 'translateY(18px) scale(.97)' }, { opacity: 1, transform: 'none' }], { duration: 620, delay: 640, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' });
    await sleep(1000);
    root.classList.remove('bd-wait');
    await sleep(650);
    const glow = getComputedStyle(ctl.root).getPropertyValue('--pm-frame').trim() || '#8b5cf6';
    const b = ctl.q('bar'); if (b) b.animate([{ boxShadow: '0 0 0 0 ' + glow + '99' }, { boxShadow: '0 0 0 16px ' + glow + '00' }], { duration: 900, easing: 'ease-out' });
    batSwarm();
    await sleep(950);
    if (pop) pop.cancel();
  }

  return { loadHalloween, batSwarm, showImmediately };
}
