(() => {
  const link = document.querySelector('[data-latest-link]');
  const status = document.querySelector('[data-latest-status]');
  const canonical = document.querySelector('link[rel="canonical"]');

  const findLatest = async () => {
    try {
      const response = await fetch('archive.html', { cache: 'no-store' });
      if (!response.ok) {
        return null;
      }

      const archive = await response.text();
      const dates = [...archive.matchAll(/href=["'](\d{4}-\d{2}-\d{2}\.html)["']/g)]
        .map((match) => match[1])
        .sort()
        .reverse();
      return dates[0] ?? null;
    } catch {
      return null;
    }
  };

  findLatest().then((latest) => {
    if (!latest) {
      if (status) status.textContent = '暂时没有找到可用归档，请打开归档列表。';
      return;
    }

    const date = latest.slice(0, 10);
    if (link) {
      link.href = latest;
      link.textContent = `打开最新可用归档（${date}）`;
    }
    if (status) status.textContent = `已找到最新可用归档：${date}。`;
    if (canonical) canonical.href = latest;
    window.location.replace(latest);
  });
})();
