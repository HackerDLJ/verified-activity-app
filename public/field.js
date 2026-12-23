// The opening burst, the word drawn on the grid, and a calm glow of green squares around the page.
(() => {
  const root = document.documentElement, reveal = () => root.classList.remove('intro');
  const canvas = document.getElementById('field'), ctx = canvas?.getContext('2d');
  if (!ctx) return reveal();
  const word = document.querySelector('.word'), rows = word ? word.dataset.rows.split(',') : [];
  const still = matchMedia('(prefers-reduced-motion: reduce)'), narrow = matchMedia('(max-width: 1120px)');
  const EMPTY = '#10151b', GREENS = ['#0e4429', '#006d32', '#26a641', '#39d353', '#4ae168'];
  const TONES = {green: ['#26a641', '#39d353', '#2ea043', '#4ae168'], amber: ['#9e6a03', '#d29922', '#bb8009', '#e3b341'],
    red: ['#da3633', '#f85149', '#c93c37', '#ff7b72']};
  const bright = TONES[word?.dataset.tone] || TONES.green;
  const SWEEP = 1150, SHOW = 900;          // ms: centre to edge, and when the page appears
  const PAGE = 440;                        // half the text column, which the side lights never enter
  let W, H, step, size, x0, y0, cols, lines, wordCol, wordRow, frame = 0, tall = 0, born = 0, lit = false, burst = [], edges = [], drawn = 0, calm = 0;
  let intro = root.classList.contains('intro');

  const cell = (c, r, colour, alpha = 1) => {
    const x = x0 + c * step, y = y0 + r * step;
    ctx.clearRect(x - .5, y - .5, size + 1, size + 1);   // otherwise soft corners leave a faint outline behind
    ctx.fillStyle = EMPTY; ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(x, y, size, size, size * .22) : ctx.rect(x, y, size, size);
    ctx.fill();
    if (colour && alpha > 0) { ctx.globalAlpha = Math.min(1, alpha); ctx.fillStyle = colour; ctx.fill(); ctx.globalAlpha = 1; }
  };
  const shade = (c, r) => bright[(c * 7 + r * 5 + c * r) % 4];
  const inWord = (c, r) => rows[r - wordRow]?.[c - wordCol] === '1';
  const nearWord = (c, r) => word && r >= wordRow - 1 && r <= wordRow + 7 && c >= wordCol - 1 && c <= wordCol + rows[0].length;
  const pick = a => a[Math.random() * a.length | 0];
  const noise = (a, b) => { const n = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return n - Math.floor(n); };

  // Which squares can glow. Wide screens have a band down each side that thins out before the text starts.
  // Narrower ones have no room there, so the bands run along the top and bottom of the page instead.
  function findEdges() {
    edges = [];
    const slim = narrow.matches, room = Math.min(240, W / 2 - PAGE - 48);
    for (let c = 0; c < cols; c++) for (let r = 0; r < lines; r++) {
      const x = x0 + c * step, y = y0 + r * step, under = H - y - size;
      const gap = Math.max(0, slim ? Math.min(y, under) : Math.min(x, W - x - size));
      const reach = !slim ? room : under < y ? 116 : 70;
      if (gap + size > reach || nearWord(c, r)) continue;
      const along = slim ? Math.abs(x + size / 2 - W / 2) : y;      // the same on both sides of the middle
      edges.push({c, r, gap, reach, along, grain: noise(Math.round(gap / step) + 1, Math.round(along / step) + 1), was: -1});
    }
  }
  // A slow wave moves along each band. Squares are fullest at the edge and dissolve towards the page.
  function glow(seconds, strength) {
    for (const s of edges) {
      const wave = .5 + .3 * Math.sin(s.along / 120 - seconds * .32) + .2 * Math.sin(s.along / 53 + seconds * .21);
      const near = 1 - s.gap / (s.reach * (.5 + .5 * wave));
      const on = near > 0 && s.grain < .12 + near * .62 ? Math.min(1, near * 1.25) * (.45 + .75 * s.grain) * .42 : 0;
      const level = Math.round(on * strength * 40);
      if (level === s.was) continue;
      s.was = level;
      cell(s.c, s.r, GREENS[1 + Math.min(3, Math.floor((near * .6 + s.grain * .5) * 3.4))], level / 40);
    }
  }

  function layout() {
    root.classList.add('field-on');
    if (word) {
      const free = word.parentElement.clientWidth - (+word.dataset.reserve || 0), fit = free / rows[0].length;
      step = Math.min(+word.dataset.max || 18, narrow.matches ? 14 : 24, fit); if (step >= 10) step = Math.floor(step);
      word.style.width = `${rows[0].length * step}px`; word.style.height = `${7 * step}px`;
    } else step = innerWidth <= 600 ? 10 : narrow.matches ? 13 : 18;
    size = step * .8;
    canvas.style.height = `${Math.min(6000, Math.max(innerHeight, document.body.offsetHeight))}px`;
    const box = canvas.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
    W = box.width; H = box.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const at = word?.getBoundingClientRect(), left = at ? Math.round(at.left - box.left) : 0, top = at ? Math.round(at.top - box.top) : 0;
    wordCol = Math.ceil(left / step); wordRow = Math.ceil(top / step);   // every square, word included, shares one grid
    x0 = left - wordCol * step; y0 = top - wordRow * step;
    cols = Math.ceil((W - x0) / step); lines = Math.ceil((H - y0) / step);
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) cell(c, r);
    findEdges();
  }
  function plan() {                       // which squares the burst lights, and when
    burst = [];
    const cx = W / 2, cy = Math.min(H, innerHeight) / 2, far = Math.hypot(cx, cy);
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) {
      if (y0 + r * step > innerHeight) break;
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
    const age = now - born;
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
    if (now - drawn < 50) return;         // twenty steps a second is plenty for something this slow
    calm ||= now; drawn = now;
    glow(now / 1000, Math.min(1, (now - calm) / 1800));
  }
  function start() {
    cancelAnimationFrame(frame); frame = 0; layout(); burst = []; born = 0; lit = false; calm = 0; tall = document.body.offsetHeight;
    if (still.matches || document.hidden) { intro = false; reveal(); if (word) drawWord(1e6); glow(0, 1); return; }
    if (intro) { root.dataset.played = '1'; plan(); }
    frame = requestAnimationFrame(tick);
  }
  const skip = () => { if (intro) { intro = false; reveal(); } };
  addEventListener('keydown', skip); addEventListener('pointerdown', skip);
  document.addEventListener('visibilitychange', () => {
    cancelAnimationFrame(frame); frame = 0;
    if (!document.hidden && !still.matches) born ? frame = requestAnimationFrame(tick) : start();
  });
  let width = innerWidth, timer;
  addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => { if (innerWidth !== width) { width = innerWidth; delete root.dataset.played; start(); } }, 150); });
  still.addEventListener('change', start);
  start();
  new ResizeObserver(() => {             // the page grew or shrank, for example when a section was opened
    if (intro || Math.abs(document.body.offsetHeight - tall) < 2) return;
    tall = document.body.offsetHeight; burst = []; layout();
    if (word && (lit || still.matches)) drawWord(1e6);
    if (still.matches) glow(0, 1); else glow(performance.now() / 1000, calm ? 1 : 0);
  }).observe(document.body);
})();
