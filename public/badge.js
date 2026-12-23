// Fills in the badge line and copies it.
(() => {
  const line = document.getElementById('snippet'), input = document.getElementById('user');
  const status = document.getElementById('status'), base = location.origin;
  input?.addEventListener('input', () => {
    const typed = input.value.trim().replace(/^@/, '');
    const user = /^[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?$/i.test(typed) ? typed : 'YOUR_USERNAME';
    line.textContent = `[![Verified Activity](${base}/badge/${user}.svg)](${base}/report/${user})`;
  });
  document.getElementById('copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(line.textContent); status.textContent = 'Copied. Paste it into your profile README.'; }
    catch { status.textContent = 'Copying was blocked. Select the line above and copy it by hand.'; }
  });
})();
