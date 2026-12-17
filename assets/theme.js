// Shared theme preference, applied before paint on every page.
(() => {
  const key = 'jarcode-theme',
    root = document.documentElement,
    local = location.protocol === 'file:',
    media = matchMedia('(prefers-color-scheme: dark)');
  const valid = (x) => x === 'dark' || x === 'light';
  let memory;
  function saved() {
    if (local) {
      const q = new URL(location.href).searchParams.get('theme');
      if (valid(q)) return q;
    }
    try {
      const v = localStorage.getItem(key);
      if (valid(v)) return v;
    } catch {}
    if (!local) {
      const v = document.cookie.match(/(?:^|;\s*)jarcode-theme=(dark|light)(?:;|$)/)?.[1];
      if (valid(v)) return v;
    }
    return memory;
  }
  function apply() {
    root.dataset.theme = saved() || (media.matches ? 'dark' : 'light');
  }
  function links() {
    if (!local) return;
    for (const a of document.querySelectorAll('a[href]')) {
      const raw = a.getAttribute('href');
      if (raw.startsWith('#')) continue;
      const u = new URL(raw, location.href);
      if (u.protocol === 'file:' && /\.html?$/i.test(u.pathname)) {
        u.searchParams.set('theme', root.dataset.theme);
        a.href = u.href;
      }
    }
  }
  function set(value) {
    if (!valid(value)) return;
    memory = value;
    try {
      localStorage.setItem(key, value);
    } catch {}
    if (local) {
      const u = new URL(location.href);
      u.searchParams.set('theme', value);
      try {
        history.replaceState(history.state, '', u.href);
      } catch {}
    } else {
      document.cookie =
        key +
        '=' +
        value +
        '; Path=/; Max-Age=31536000; SameSite=Lax' +
        (location.protocol === 'https:' ? '; Secure' : '');
    }
    root.dataset.theme = value;
    links();
  }
  window.jarcodeTheme = { apply, set, saved, links, media };
  apply();
})();
