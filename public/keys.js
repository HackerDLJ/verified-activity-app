// The sound of the keyboard at the foot of the page. It plays only when a key is clicked.
// Real key presses, cut from "Keyboard sound satisfying" by yzaak on Pixabay: five going down, then five coming back up.
(() => {
  const keys = [...document.querySelectorAll('.keys a')], Context = window.AudioContext || window.webkitAudioContext;
  if (!keys.length || !Context || !window.AudioBuffer || !window.IntersectionObserver) return;
  const RATE = 44100, DOWN = 4851, UP = 3087, HEADER = 44;     // the file is plain 16-bit sound, so these are lengths in samples
  const sounds = [];
  let context, rest = 0, asked = false;

  async function load() {
    if (asked) return;
    asked = true;
    try {
      const answer = await fetch('/art/keys.wav?v=1');
      if (!answer.ok) return;
      const data = new Int16Array((await answer.arrayBuffer()).slice(HEADER));
      const part = (from, length) => {
        const buffer = new AudioBuffer({length, sampleRate: RATE, numberOfChannels: 1}), out = buffer.getChannelData(0);
        for (let i = 0; i < length; i++) out[i] = data[from + i] / 32768;
        return buffer;
      };
      for (let i = 0; i < 5; i++) sounds.push({down: part(i * DOWN, DOWN), up: part(5 * DOWN + i * UP, UP)});
    } catch { /* the keys still work without their sound */ }
  }
  // Fetched when the keyboard comes into view, so it's ready before the first click and costs nothing otherwise.
  const watch = new IntersectionObserver(seen => { if (seen.some(s => s.isIntersecting)) { watch.disconnect(); load(); } });
  watch.observe(keys[0]);

  function play(i, way, later = 0) {
    const sound = sounds[i % 5];
    if (!sound) return;
    context ||= new Context({latencyHint: 'interactive'});
    if (context.state !== 'running') context.resume();
    const source = context.createBufferSource();
    source.buffer = sound[way];
    source.playbackRate.value = .98 + Math.random() * .04;      // never exactly the same twice
    source.connect(context.destination);
    source.start(context.currentTime + later);
    clearTimeout(rest); rest = setTimeout(() => context.suspend(), 8000);
  }
  let held = -1, heard = false;
  keys.forEach((key, i) => {
    key.addEventListener('pointerdown', e => {
      heard = false;
      if (e.pointerType !== 'mouse' || e.button) return;        // a finger may only be scrolling, so that waits for the click
      held = i; heard = true; play(i, 'down');
    });
    key.addEventListener('click', () => { if (!heard) { play(i, 'down'); play(i, 'up', .1); } heard = false; });
  });
  const release = () => { if (held >= 0) play(held, 'up'); held = -1; };
  for (const name of ['pointerup', 'pointercancel', 'dragend']) addEventListener(name, release);
})();
