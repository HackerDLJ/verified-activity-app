// Runs before the page paints. Plays the opening on arrival and on reload, not between pages of the site.
(() => {
  const root = document.documentElement, reload = performance.getEntriesByType('navigation')[0]?.type === 'reload';
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || document.hidden) return;
  if (document.referrer.startsWith(location.origin + '/') && !reload) return;
  root.classList.add('intro');
  setTimeout(() => root.classList.remove('intro'), 3000);
})();
