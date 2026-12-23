// Makes the README frame as tall as what's inside it. Nothing inside the frame can run scripts.
(() => {
  const frame = document.getElementById('readme');
  const fit = () => {
    const page = frame.contentDocument?.body;
    if (!page) return;
    if (!page.children.length) { frame.closest('.profile').hidden = true; return; }
    frame.style.height = `${Math.min(8000, Math.ceil(page.getBoundingClientRect().height))}px`;
  };
  const start = () => { fit(); if (frame.contentDocument?.body) new ResizeObserver(fit).observe(frame.contentDocument.body); };
  frame.addEventListener('load', start);
  if (frame.contentDocument?.readyState === 'complete' && frame.contentDocument.URL !== 'about:blank') start();
})();
