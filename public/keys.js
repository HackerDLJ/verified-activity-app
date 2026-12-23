// The sound of the keyboard at the foot of the page: a deep, soft knock as a key goes down and a lighter one as it comes back.
// It's worked out here rather than recorded, so there is no sound file to load, and it plays only when a key is clicked.
(() => {
  const keys = [...document.querySelectorAll('.keys a')], Context = window.AudioContext || window.webkitAudioContext;
  if (!keys.length || !Context || !window.AudioBuffer) return;
  const RATE = 44100;
  // How a cap, its plate and the case ring when struck: pitch in hertz, how loud, and how long it lasts in milliseconds.
  const DOWN = [[158, .5, 17], [214, .7, 19], [297, .85, 16], [384, 1, 13], [473, .8, 11.5], [611, .75, 9.5], [798, .62, 7.5], [1090, .5, 5.8],
    [1480, .42, 4.4], [2130, .32, 3.2], [3050, .22, 2.3], [4300, .13, 1.6]];
  const UP = [[455, .45, 8], [690, .7, 7.5], [980, .75, 6], [1420, .6, 4.6], [2080, .45, 3.3], [3150, .28, 2.2], [4900, .13, 1.4]];

  function strike(out, start, modes, loud, pitch, grit, seed) {
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const parts = modes.map(([hertz, level, ms]) => ({step: 2 * Math.PI * hertz * pitch * (.97 + .06 * random()) / RATE, level: level * loud, fade: Math.exp(-1000 / ms / RATE)}));
    let soft = 0, body = 0, brush = grit * loud, thud = 1.6 * loud;
    const brushFade = Math.exp(-1 / (RATE * .0035)), thudFade = Math.exp(-1 / (RATE * .011));
    for (let i = 0, n = Math.round(start * RATE); n + i < out.length; i++) {
      let v = 0;
      for (const p of parts) { v += p.level * Math.sin(p.step * i); p.level *= p.fade; }
      const hiss = random() * 2 - 1;
      soft += .34 * (hiss - soft); body += .075 * (hiss - body);                // plastic brushing plastic, and the dull thud under it
      v += soft * brush + body * thud; brush *= brushFade; thud *= thudFade;
      out[n + i] += v * Math.min(1, i / 22);                                    // half a millisecond to rise, so it never cracks
    }
  }
  function sound(seconds, volume, ...strikes) {
    const buffer = new AudioBuffer({length: Math.round(seconds * RATE), sampleRate: RATE, numberOfChannels: 1}), out = buffer.getChannelData(0);
    for (const s of strikes) strike(out, ...s);
    let peak = 0;
    for (const v of out) peak = Math.max(peak, Math.abs(v));
    const tail = RATE * .02;
    for (let i = 0; i < out.length; i++) out[i] = Math.tanh(out[i] / peak * 1.25) / Math.tanh(1.25) * volume * Math.min(1, (out.length - 1 - i) / tail);
    return buffer;
  }
  let context, rest = 0;
  // Every key is tuned a little differently, as on a real board.
  const sounds = [], TUNING = [1, .955, 1.03, .98, 1.065];
  const make = i => sounds[i] ||= {
    down: sound(.15, .55, [0, UP, .12, TUNING[i % 5], .5, 9101 + i * 77], [.005, DOWN, 1, TUNING[i % 5], 1.7, 1709 + i * 131]),
    up: sound(.08, .2, [0, UP, 1, TUNING[i % 5], 1.3, 5303 + i * 97]),
  };
  function play(i, way, later = 0) {
    const {[way]: buffer} = make(i);
    context ||= new Context({latencyHint: 'interactive'});
    if (context.state !== 'running') context.resume();
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.playbackRate.value = .985 + Math.random() * .03;                     // never exactly the same twice
    source.connect(context.destination);
    source.start(context.currentTime + later);
    clearTimeout(rest); rest = setTimeout(() => context.suspend(), 8000);
  }
  let held = -1, heard = false;
  keys.forEach((key, i) => {
    key.addEventListener('pointerenter', () => make(i), {once: true});
    key.addEventListener('pointerdown', e => {
      heard = false;
      if (e.pointerType !== 'mouse' || e.button) return;                        // a finger may only be scrolling, so that waits for the click
      held = i; heard = true; play(i, 'down');
    });
    key.addEventListener('click', () => { if (!heard) { play(i, 'down'); play(i, 'up', .085); } heard = false; });
  });
  const release = () => { if (held >= 0) play(held, 'up'); held = -1; };
  for (const name of ['pointerup', 'pointercancel', 'dragend']) addEventListener(name, release);
})();
