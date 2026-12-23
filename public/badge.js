// Fills in the badge line, copies it, and opens the person's README on GitHub.
(() => {
  const line = document.getElementById('snippet'), input = document.getElementById('user');
  const status = document.getElementById('status'), open = document.getElementById('open'), base = location.origin;
  const name = () => {
    const typed = input.value.trim().replace(/^@/, '');
    return /^[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?$/i.test(typed) ? typed : '';
  };
  const fill = () => {
    const user = name() || 'YOUR_USERNAME';
    line.textContent = `[![Verified Activity](${base}/badge/${user}.svg)](${base}/report/${user})`;
  };
  const copy = async () => {
    if (input && !name()) { status.textContent = 'Enter your GitHub username first.'; input.focus(); return false; }
    try { await navigator.clipboard.writeText(line.textContent); status.textContent = 'Copied.'; return true; }
    catch { status.textContent = 'Copying was blocked. Select the line and copy it by hand.'; line.closest('details')?.setAttribute('open', ''); return false; }
  };
  if (input) { input.addEventListener('input', fill); fill(); }   // fill again in case the browser restored the name
  document.getElementById('copy').addEventListener('click', copy);
  // Someone went to GitHub to finish a step. When they come back, see whether it's done.
  if (document.querySelector('[data-recheck]')) {
    let left = false;
    document.addEventListener('visibilitychange', () => { if (document.hidden) left = true; else if (left) location.reload(); });
  }
  open?.addEventListener('click', async () => {
    if (await copy()) location.href = open.dataset.edit || `https://github.com/${name()}/${name()}/edit/main/README.md`;
  });
})();
