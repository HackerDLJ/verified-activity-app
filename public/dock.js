// The row of links on the home page swells under the pointer and hops when clicked. Without this file they're still links.
// Rewritten for this site from the idea and spring settings of the Dock in React Bits (reactbits.dev).
(() => {
  const dock = document.getElementById('dock');
  if (!dock || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const MASS = .1, STIFF = 150, DAMP = 12, REACH = 170, HOP = .4, HOP_TIME = .38;
  const css = name => parseFloat(getComputedStyle(dock).getPropertyValue(name));
  const items = [...dock.querySelectorAll('a')].map(link => ({link, tile: link.querySelector('.tile'), size: css('--base'), speed: 0, lift: 0, rise: 0, launch: 0, fall: 0, hopping: false}));
  let at = null, focused = -1, frame = 0, last = 0;

  function tick(now) {
    frame = 0;
    const base = css('--base'), peak = css('--peak'), gap = css('--gap');
    const time = Math.min(1 / 30, Math.max(.001, (now - last) / 1000)), steps = Math.ceil(time * 240), h = time / steps;
    last = now;
    const box = dock.getBoundingClientRect(), middle = box.left + box.width / 2;
    const rest = items.map((_, i) => (i - (items.length - 1) / 2) * (base + gap));
    const focus = at !== null ? at - middle : focused >= 0 ? rest[focused] : null;
    let moving = false;
    items.forEach((item, i) => {
      const away = focus === null ? 1 : Math.abs(focus - rest[i]) / REACH;
      const goal = base + (peak - base) * (away < 1 ? Math.cos(away * Math.PI / 2) ** 2 : 0);
      const k = STIFF / MASS, c = DAMP / MASS;
      for (let n = 0; n < steps; n++) {
        item.speed = (item.speed + h * k * (goal - item.size)) / (1 + h * c + h * h * k);
        item.size += item.speed * h;
        if (!item.hopping) continue;
        item.rise -= item.fall * h; item.lift += item.rise * h;
        if (item.lift > 0) continue;
        item.lift = 0; item.rise *= -.36;                       // a small second bounce, then still
        if (item.rise < item.launch * .2) { item.rise = 0; item.hopping = false; }
      }
      if (Math.abs(item.speed) < .01 && Math.abs(goal - item.size) < .01) { item.size = goal; item.speed = 0; } else moving = true;
      moving ||= item.hopping;
      item.link.style.width = item.link.style.height = `${item.size}px`;
      item.tile.style.transform = `translateY(${-item.lift}px) scale(${item.size / base})`;
    });
    if (moving) frame = requestAnimationFrame(tick);
  }
  const wake = () => { if (!frame) { last = performance.now(); frame = requestAnimationFrame(tick); } };
  dock.addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { at = e.clientX; wake(); } });
  dock.addEventListener('pointerleave', () => { at = null; wake(); });
  items.forEach((item, i) => {
    item.link.addEventListener('focus', () => { if (item.link.matches(':focus-visible')) { focused = i; wake(); } });
    item.link.addEventListener('blur', () => { focused = -1; wake(); });
    item.link.addEventListener('click', () => {
      if (item.hopping) return;
      const height = item.size * HOP;
      item.fall = 8 * height / HOP_TIME ** 2; item.launch = item.rise = item.fall * HOP_TIME / 2; item.hopping = true;
      wake();
    });
  });
  addEventListener('resize', wake);
})();
