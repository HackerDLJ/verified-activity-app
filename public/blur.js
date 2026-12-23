// While you scroll, the page melts softly into the top and bottom of the window. At either end that side is clear again.
// Rewritten for this site from GradualBlur in React Bits (reactbits.dev), made there by Ansh, github.com/ansh-dhanani.
(() => {
  if (matchMedia('(prefers-reduced-transparency: reduce)').matches) return;
  const LAYERS = 4, MOST = 18, clamp = n => Math.min(Math.max(n, 0), 1);
  const level = t => MOST * (2 ** (4 * t) - 1) / 15;              // starts gently and doubles towards the edge
  const smooth = t => t * t * t * (t * (t * 6 - 15) + 10);
  const edges = ['top', 'bottom'].map(side => {
    const band = document.createElement('div');
    band.className = `melt melt-${side}`; band.setAttribute('aria-hidden', 'true');
    const paint = (mask, name, value) => {
      const layer = band.appendChild(document.createElement('div'));
      for (const p of ['mask-image', '-webkit-mask-image']) layer.style.setProperty(p, `linear-gradient(to ${side}, ${mask})`);
      for (const n of [].concat(name)) layer.style.setProperty(n, value);
    };
    for (let i = 0; i < LAYERS; i++) {
      const radius = Math.sqrt(level((i + 1) / LAYERS) ** 2 - level(i / LAYERS) ** 2);
      paint(`transparent ${i / LAYERS * 100}%, #000 ${(i + 1) / LAYERS * 100}%`, ['-webkit-backdrop-filter', 'backdrop-filter'],
        `blur(calc(${radius.toFixed(2)}px * var(--reveal, 0)))`);
    }
    paint(Array.from({length: 9}, (_, k) => `rgba(0,0,0,${smooth(k / 8).toFixed(3)}) ${k / 8 * 100}%`).join(', '), 'background', 'rgba(13, 17, 23, .7)');
    band.lastChild.style.opacity = 'var(--reveal, 0)';
    document.body.append(band);
    return {side, band, was: -1};
  });
  // On a device that can't keep up, the blur goes and only the fade stays.
  let last = 0, gaps = [];
  const keepUp = now => {
    const gap = now - last; last = now;
    if (!gaps || gap > 250) return;                              // a pause between two scrolls, not a slow frame
    if (gaps.push(gap) < 24) return;
    if (gaps.sort((a, b) => a - b)[12] > 40) {
      for (const {band} of edges) while (band.children.length > 1) band.firstChild.remove();
      gaps = null;
    } else gaps = [];
  };
  let frame = 0;
  const update = now => {
    frame = 0;
    if (now) keepUp(now);
    const above = scrollY, below = document.documentElement.scrollHeight - innerHeight - scrollY;
    for (const edge of edges) {
      const reach = edge.band.offsetHeight || 80;
      // The bottom also waits for the first bit of scrolling, so nothing on the opening screen is ever blurred.
      const reveal = +clamp((edge.side === 'top' ? above : Math.min(above, below)) / reach).toFixed(3);
      if (reveal === edge.was) continue;
      edge.was = reveal;
      edge.band.style.setProperty('--reveal', reveal);
      edge.band.style.visibility = reveal ? 'visible' : 'hidden';  // costs nothing while it isn't needed
    }
  };
  const ask = () => { frame ||= requestAnimationFrame(update); };
  addEventListener('scroll', ask, {passive: true});
  addEventListener('resize', ask);
  new ResizeObserver(ask).observe(document.body);
  update();
})();
