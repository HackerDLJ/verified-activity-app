// Makes the README frame as tall as what's inside it. Nothing inside the frame can run scripts.
(() => {
  const frame = document.getElementById('readme');
  const fit = () => {
    const page = frame.contentDocument?.body;
    if (!page) return;
    if (!page.children.length) { frame.closest('.profile').hidden = true; return; }
    const tall = Math.ceil(page.getBoundingClientRect().height);
    frame.style.height = `${Math.min(8000, tall)}px`;
    frame.contentDocument.documentElement.style.overflow = tall > 8000 ? '' : 'hidden';   // no second scrollbar
  };
  const start = () => { fit(); if (frame.contentDocument?.body) new ResizeObserver(fit).observe(frame.contentDocument.body); };
  frame.addEventListener('load', start);
  if (frame.contentDocument?.readyState === 'complete' && frame.contentDocument.URL !== 'about:blank') start();
})();
