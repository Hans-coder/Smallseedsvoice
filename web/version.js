(async () => {
  let label = '版本資訊暫不可用';
  try {
    const response = await fetch('version.json', { cache: 'no-store' });
    if (!response.ok) throw new Error(`Version request failed: ${response.status}`);
    const data = await response.json();
    if (!/^\d+\.\d+\.\d+(?:-[\w.]+)?$/.test(data.version || '')) {
      throw new Error('Invalid version');
    }
    label = `v${data.version}`;
  } catch (error) {
    console.warn('Unable to load version', error);
  }
  document.querySelectorAll('[data-app-version]').forEach(element => {
    element.textContent = label;
  });
})();
