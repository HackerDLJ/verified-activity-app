// The opening burst, the word drawn on the grid, and a faint living background.
(() => {
  const root = document.documentElement, reveal = () => root.classList.remove('intro');
  const canvas = document.getElementById('field'), ctx = canvas?.getContext('2d');
  if (!ctx) return reveal();
  const word = document.querySelector('.word'), rows = word ? word.dataset.rows.split(',') : [];
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const EMPTY = '#10151b', GREENS = ['#0e4429', '#006d32', '#26a641', '#39d353', '#4ae168'];
  const TONES = {green: ['#26a641', '#39d353', '#2ea043', '#4ae168'], amber: ['#9e6a03', '#d29922', '#bb8009', '#e3b341'],
    red: ['#da3633', '#f85149', '#c93c37', '#ff7b72']};
  const bright = TONES[word?.dataset.tone] || TONES.green;
  const SWEEP = 1150, SHOW = 900;          // ms: centre to edge, and when the page appears
  let W, H, step, size, x0, y0, cols, lines, wordCol, wordRow, frame = 0, last = 0, born = 0, lit = false, burst = [], live = new Map();
  let intro = root.classList.contains('intro');

  const cell = (c, r, colour, alpha = 1) => {
    const x = x0 + c * step, y = y0 + r * step;
    ctx.fillStyle = EMPTY; ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(x, y, size, size, size * .22) : ctx.rect(x, y, size, size);
    ctx.fill();
    if (colour && alpha > 0) { ctx.globalAlpha = Math.min(1, alpha); ctx.fillStyle = colour; ctx.fill(); ctx.globalAlpha = 1; }
  };
  const shade = (c, r) => bright[(c * 7 + r * 5 + c * r) % 4];
  const inWord = (c, r) => rows[r - wordRow]?.[c - wordCol] === '1';
  const nearWord = (c, r) => word && r >= wordRow - 1 && r <= wordRow + 7 && c >= wordCol - 1 && c <= wordCol + rows[0].length;
  const pick = a => a[Math.random() * a.length | 0];
  // The quiet background only lives at the sides, away from the text.
  const chance = c => { const away = Math.abs(x0 + c * step - W / 2); return away < 470 ? 0 : .3 + .7 * (away - 470) / (W / 2 - 469); };

  function layout() {
    root.classList.add('field-on');
    if (word) {
      const free = word.parentElement.clientWidth - (+word.dataset.reserve || 0), fit = free / rows[0].length;
      step = Math.min(+word.dataset.max || 18, fit); if (step >= 10) step = Math.floor(step);
      word.style.width = `${rows[0].length * step}px`; word.style.height = `${7 * step}px`;
    } else step = 18;
    size = step * .8;
    const box = canvas.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
    W = box.width; H = box.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const at = word?.getBoundingClientRect(), left = at ? Math.round(at.left - box.left) : 0, top = at ? Math.round(at.top - box.top) : 0;
    wordCol = Math.ceil(left / step); wordRow = Math.ceil(top / step);   // every square, word included, shares one grid
    x0 = left - wordCol * step; y0 = top - wordRow * step;
    cols = Math.ceil((W - x0) / step); lines = Math.ceil((H - y0) / step);
    live.clear();
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) cell(c, r);
  }
  function plan() {                       // which squares the burst lights, and when
    burst = [];
    const cx = W / 2, cy = Math.min(H, innerHeight) / 2, far = Math.hypot(cx, cy);
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) {
      const d = Math.min(1, Math.hypot(x0 + (c + .5) * step - cx, y0 + (r + .5) * step - cy) / far);
      if (Math.random() > .34 + .3 * (1 - d)) continue;
      burst.push({c, r, at: SWEEP * (1 - Math.sqrt(1 - d * .97)) + Math.random() * 130, life: 420 + d * 950 + Math.random() * 260, colour: pick(GREENS)});
    }
  }
  function drawWord(age) {
    for (let r = 0; r < 7; r++) for (let c = 0; c < rows[0].length; c++) if (rows[r][c] === '1') {
      const t = Math.min(1, Math.max(0, (age - c * 18) / 380));
      if (t) cell(wordCol + c, wordRow + r, shade(wordCol + c, wordRow + r), t);
    }
  }
  function tick(now) {
    frame = requestAnimationFrame(tick);
    born ||= now;
    const age = now - born, dt = Math.min(60, now - last); last = now;
    if (burst.length) burst = burst.filter(s => {
      const t = age - s.at;
      if (t < 0) return true;
      const done = t >= s.life || (word && age > SHOW && inWord(s.c, s.r));
      if (done) { if (!inWord(s.c, s.r)) cell(s.c, s.r); return false; }
      const up = Math.min(1, t / 110), down = 1 - Math.max(0, t - 110) / (s.life - 110);
      cell(s.c, s.r, s.colour, up * down * down * (3 - 2 * down));
      return true;
    });
    if (intro && age > SHOW) { intro = false; reveal(); }
    const since = age - (root.dataset.played ? SHOW : 0);
    if (word && !lit && since > 0) { lit = since > 1700; drawWord(since); }
    if (burst.length) return;
    const want = cols * lines * .018;     // then only a faint shimmer
    for (let n = Math.max(1, dt / 16) * 3; n > 0 && live.size < want; n--) {
      const c = Math.random() * cols | 0, r = Math.random() * lines | 0, key = r * cols + c;
      if (Math.random() < chance(c) && !live.has(key) && !nearWord(c, r)) live.set(key, {c, r, start: now, time: 4000 + Math.random() * 4000, colour: pick(GREENS)});
    }
    for (const [key, s] of live) {
      const t = (now - s.start) / s.time;
      if (t >= 1) { cell(s.c, s.r); live.delete(key); } else cell(s.c, s.r, s.colour, Math.sin(Math.max(0, t) * Math.PI) * .3);
    }
  }
  function start() {
    cancelAnimationFrame(frame); frame = 0; layout(); burst = []; born = 0; lit = false; last = performance.now();
    if (still.matches || document.hidden) { intro = false; reveal(); if (word) drawWord(1e6); return; }
    if (intro) { root.dataset.played = '1'; plan(); }
    frame = requestAnimationFrame(tick);
  }
  const skip = () => { if (intro) { intro = false; reveal(); } };
  addEventListener('keydown', skip); addEventListener('pointerdown', skip);
  document.addEventListener('visibilitychange', () => {
    cancelAnimationFrame(frame); frame = 0;
    if (!document.hidden && !still.matches) born ? (last = performance.now(), frame = requestAnimationFrame(tick)) : start();
  });
  let width = innerWidth, timer;
  addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => { if (innerWidth !== width) { width = innerWidth; delete root.dataset.played; start(); } }, 150); });
  still.addEventListener('change', start);
  start();
})();
