// A living contribution graph behind the page. Decorative only.
(() => {
  const canvas = document.getElementById('field');
  const ctx = canvas?.getContext('2d');
  if (!ctx) return;
  const word = document.querySelector('[data-word]');
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const EMPTY = '#141a21', DIM = ['#0e4429', '#006d32', '#26a641'], BRIGHT = ['#26a641', '#39d353', '#2ea043', '#4ae168'];
  const FONT = {V: '1000110001100011000101010 0101000100', E: '11111100001000011110100001000011111',
    R: '11110100011000111110101001001010001', I: '111010010010010010111', F: '11111100001000011110100001000010000',
    D: '11110100011000110001100011000111110'};
  const rows = Array(7).fill('');
  for (const ch of word?.dataset.word || '') {
    const bits = FONT[ch].replace(' ', ''), w = bits.length / 7;
    for (let r = 0; r < 7; r++) rows[r] += (rows[r] ? '0' : '') + bits.slice(r * w, r * w + w);
  }
  let W, H, step, size, x0, y0, cols, lines, wordCol, wordRow, live = new Map(), frame = 0, last = 0;

  const cell = (c, r, colour, alpha = 1) => {
    const x = x0 + c * step, y = y0 + r * step;
    ctx.fillStyle = EMPTY;
    ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, y, size, size, size * .22) : ctx.rect(x, y, size, size); ctx.fill();
    if (colour) { ctx.globalAlpha = alpha; ctx.fillStyle = colour; ctx.fill(); ctx.globalAlpha = 1; }
  };
  const inWord = (c, r) => rows[r - wordRow]?.[c - wordCol] === '1';
  const nearWord = (c, r) => word && r >= wordRow - 1 && r <= wordRow + 7 && c >= wordCol - 2 && c <= wordCol + rows[0].length + 1;
  // How likely a square is to glow: busy at the sides, calm behind the text.
  const chance = c => {
    const away = Math.abs(x0 + c * step - W / 2), calm = word ? 350 : 470;
    return away < calm ? 0 : Math.min(1, .25 + (away - calm) / (W / 2 - calm + 1));
  };
  const pick = a => a[Math.random() * a.length | 0];
  const glow = (c, r, now, peak = 1, time = 2600 + Math.random() * 3800) => {
    const key = r * cols + c;
    if (c < 0 || r < 0 || c >= cols || r >= lines || live.has(key) || nearWord(c, r)) return;
    live.set(key, {c, r, start: now, time, peak, colour: pick(DIM)});
  };

  function layout() {
    const box = canvas.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
    W = box.width; H = box.height;
    canvas.width = W * dpr; canvas.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const span = rows[0].length || 47;
    step = Math.min(18, Math.floor((Math.min(W, 1180) - 32) / span * 10) / 10); size = step * .8;
    const left = (W - span * step + step - size) / 2;
    wordCol = Math.ceil(left / step); x0 = left - wordCol * step;
    if (word) word.style.height = `${7 * step}px`;
    const top = word ? word.getBoundingClientRect().top - box.top : 0;
    wordRow = Math.ceil(top / step); y0 = top - wordRow * step;
    cols = Math.ceil((W - x0) / step); lines = Math.ceil((H - y0) / step);
    live.clear();
    ctx.clearRect(0, 0, W, H);
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) cell(c, r);
  }
  const shade = (c, r) => BRIGHT[(c * 7 + r * 5 + c * r) % 4];
  function settle() {                     // the finished picture, with no movement
    for (let r = 0; r < lines; r++) for (let c = 0; c < cols; c++) {
      if (word && inWord(c, r)) cell(c, r, shade(c, r));
      else if (!nearWord(c, r) && Math.random() < chance(c) * .22) cell(c, r, pick(DIM));
    }
  }
  let born = 0, lit = false;
  function tick(now) {
    frame = requestAnimationFrame(tick);
    born ||= now;
    if (word && !lit) {                   // the word lights up from left to right
      lit = now - born > 2000;            // always draws the finished word once, however slow the frames
      for (let r = 0; r < 7; r++) for (let c = 0; c < rows[0].length; c++) if (rows[r][c] === '1') {
        const t = Math.min(1, Math.max(0, (now - born - c * 26) / 420));
        if (t) cell(wordCol + c, wordRow + r, shade(wordCol + c, wordRow + r), t);
      }
    }
    const want = cols * lines * .05, dt = Math.min(60, now - last); last = now;
    for (let n = Math.max(1, dt / 16) * 6; n > 0 && live.size < want; n--) {
      const c = Math.random() * cols | 0;
      if (Math.random() < chance(c)) glow(c, Math.random() * lines | 0, now);
    }
    for (const [key, s] of live) {
      const t = (now - s.start) / s.time;
      if (t >= 1) { cell(s.c, s.r); live.delete(key); } else cell(s.c, s.r, s.colour, Math.sin(Math.max(0, t) * Math.PI) ** .7 * s.peak);
    }
  }
  function start() {
    cancelAnimationFrame(frame); frame = 0; layout();
    if (still.matches) return settle();
    born = 0; lit = false; last = performance.now();
    if (document.hidden) settle();        // opened in a background tab
    else frame = requestAnimationFrame(tick);
  }
  addEventListener('pointermove', e => {
    if (!frame || e.pointerType === 'touch') return;
    const box = canvas.getBoundingClientRect(), now = performance.now();
    const c = Math.floor((e.clientX - box.left - x0) / step), r = Math.floor((e.clientY - box.top - y0) / step);
    glow(c, r, now, .9, 1100);
    glow(c + (Math.random() * 5 | 0) - 2, r + (Math.random() * 5 | 0) - 2, now, .55, 1300);
  }, {passive: true});
  document.addEventListener('visibilitychange', () => {
    cancelAnimationFrame(frame); frame = 0;
    if (!document.hidden && !still.matches) born ? (last = performance.now(), frame = requestAnimationFrame(tick)) : start();
  });
  let width = 0, timer;
  addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => { if (innerWidth !== width) { width = innerWidth; start(); } }, 150); });
  still.addEventListener('change', start);
  width = innerWidth;
  (document.fonts?.ready || Promise.resolve()).then(start);
})();
